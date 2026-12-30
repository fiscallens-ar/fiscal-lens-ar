"""Checks a daily sample of the official links FiscalLens shows (roadmap L07). Read-only.

A link passes only if it reaches the right page, not just any page that answers:

- a bill page must be arkleg.state.ar.us's page for that bill in the 2027 regular
  session, not the search page, an empty page for a number that doesn't exist, or
  the same number in another session;
- a bill's text or amendment must be that bill's 2027R document;
- a legislature page linked from the site (guide, About, calendar...) must answer
  without an error on an official site.

Timeouts and server errors are retried. A link that still doesn't answer is listed
as unreachable but never counts as broken, and nothing here changes the published
data: a bill is never hidden or removed because of its link.

    python scripts/check_links.py [--size 25]

Exits 1 when a link is wrong or broken, so the scheduled run fails and GitHub emails
the maintainers. The report goes to stdout and the run's summary page.
"""

import argparse
import datetime
import html
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlparse

SESSION_HEADER = "96th General Assembly - Regular Session, 2027"
ANY_SESSION_HEADER = re.compile(r"\d+(?:st|nd|rd|th) General Assembly - [A-Za-z ]+Session, \d{4}")
ARKLEG_HOSTS = {"arkleg.state.ar.us", "www.arkleg.state.ar.us"}
AGENCY_HOSTS = ARKLEG_HOSTS | {"arkansashouse.org", "www.arkansashouse.org", "senate.arkansas.gov"}
AGENCY_URL = re.compile(r"https://(?:www\.)?(?:arkleg\.state\.ar\.us|arkansashouse\.org|senate\.arkansas\.gov)[^\s\"'<>`)]*")
SITE_FILES = ("index.html", "about.html", "guide.html", "classroom.html", "404.html", "app.js")
RETRY_STATUS = {429, 500, 502, 503, 504}
USER_AGENT = "FiscalLens link check (+https://github.com/fiscallens-ar/fiscal-lens-ar)"


def fetch(url, timeout=30):
    """One GET: (final URL after redirects, HTTP status, content type, first 400 KB of the body)."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.geturl(), response.status, response.headers.get("Content-Type", ""), response.read(400_000)
    except urllib.error.HTTPError as error:  # a 404 is an answer, not a network failure
        return error.geturl() or url, error.code, (error.headers or {}).get("Content-Type", ""), b""


def fetch_with_retries(get, url, waits=(2, 5), sleep=time.sleep):
    """(response, None), or (None, why) when every try timed out or the server kept failing."""
    problem = ""
    for wait in (*waits, None):
        try:
            response = get(url)
        except (OSError, http.client.HTTPException) as error:  # timeouts, dropped or cut-off connections
            problem = type(error).__name__
        else:
            if response[1] not in RETRY_STATUS:
                return response, None
            problem = f"HTTP {response[1]}"
        if wait is not None:
            sleep(wait)
    return None, f"{problem} after {len(waits) + 1} tries"


def page_text(body):
    page = body.decode("utf-8", errors="replace")
    page = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", page)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)))


def bill_page_problem(bill_id, response):
    """None if this is the bill's own page for the 2027 regular session, else what is wrong."""
    final_url, status, _, body = response
    if status != 200:
        return f"HTTP {status}"
    host = urlparse(final_url).hostname
    text = page_text(body)
    if host == "legiscan.com":
        return None if bill_id.lower() in text.lower() and "2027" in text else f"LegiScan's page doesn't name {bill_id} in 2027"
    if host not in ARKLEG_HOSTS:
        return f"ended up off the official site, at {host}"
    if SESSION_HEADER not in text:
        shown = ANY_SESSION_HEADER.search(text)
        return f"wrong session (the page shows {shown.group(0)})" if shown else "the page doesn't show a session"
    if re.search(r"<title>\s*Search Bills", body.decode("utf-8", errors="replace"), re.I):
        return "the search page, not the bill's page"
    if not re.search(r"Bill Number:\s*(?:PDF\s*)?" + re.escape(bill_id) + r"\b", text, re.I):
        return f"not {bill_id}'s page (no 'Bill Number: {bill_id}' on it)"
    return None


def document_problem(bill_id, response):
    """None if this is one of the bill's 2027R documents, else what is wrong."""
    final_url, status, content_type, body = response
    if status != 200:
        return f"HTTP {status}"
    host = urlparse(final_url).hostname
    if host == "legiscan.com":
        return None if bill_id.lower() in page_text(body).lower() else f"LegiScan's page doesn't name {bill_id}"
    if host not in ARKLEG_HOSTS:
        return f"ended up off the official site, at {host}"
    path = unquote(final_url).upper()
    if "/2027R/" not in path:
        return "not a 2027 regular session document"
    if not re.search(r"\b" + re.escape(bill_id.upper()) + r"\b", path):
        return f"not a document of {bill_id}"
    if not body.startswith(b"%PDF") and "pdf" not in content_type.lower():
        return "not a PDF"
    return None


def agency_problem(response):
    final_url, status, _, _ = response
    if status != 200:
        return f"HTTP {status}"
    host = urlparse(final_url).hostname
    return None if host in AGENCY_HOSTS else f"ended up off the official sites, at {host}"


def agency_urls(site_root):
    """Every legislature link written into the site's own pages, minus templates filled in by app.js."""
    found = set()
    for name in SITE_FILES:
        path = site_root / name
        if path.exists():
            for url in AGENCY_URL.findall(path.read_text(encoding="utf-8")):
                if "{" not in url and "$" not in url:
                    found.add(html.unescape(url).rstrip(".,;"))
    return sorted(found)


def sample(items, size, day):
    """`size` items, starting further along each day, so every item comes round in turn."""
    if len(items) <= size:
        return list(items)
    start = (day * size) % len(items)
    return [items[(start + offset) % len(items)] for offset in range(size)]


def latest_documents(details_dir, bill_id):
    """The newest text and amendment URLs from the bill's detail file, if it has one yet."""
    try:
        details = json.loads((details_dir / f"{bill_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    urls = []
    for field in ("texts", "amendments"):
        entries = [entry for entry in details.get(field) or [] if isinstance(entry, dict) and entry.get("url")]
        if entries:
            urls.append(max(entries, key=lambda entry: str(entry.get("date") or ""))["url"])
    return urls


def run(bills, details_dir, site_root, get=fetch, size=25, day=None, sleep=time.sleep, pause=1.0):
    """[(kind, label, url, problem)]: problem is None (fine), "unreachable: ..." or what is wrong."""
    day = datetime.date.today().toordinal() if day is None else day
    listed = sorted((bill for bill in bills if isinstance(bill, dict) and bill.get("bill_id")), key=lambda bill: bill["bill_id"])
    checks = []
    for bill in sample(listed, size, day):
        bill_id = bill["bill_id"]
        checks.append(("bill page", bill_id, bill.get("official_url"), lambda response, b=bill_id: bill_page_problem(b, response)))
        for url in latest_documents(details_dir, bill_id):
            checks.append(("document", bill_id, url, lambda response, b=bill_id: document_problem(b, response)))
    checks += [("legislature page", "site link", url, agency_problem) for url in agency_urls(site_root)]

    results = []
    for position, (kind, label, url, judge) in enumerate(checks):
        if position:
            sleep(pause)  # one request at a time, a second apart: these are the state's servers
        if not url:
            results.append((kind, label, "", "no link recorded"))
            continue
        response, failure = fetch_with_retries(get, url, sleep=sleep)
        results.append((kind, label, url, f"unreachable: {failure}" if failure else judge(response)))
    return results


def report(results):
    """(Markdown report, exit code): 1 when any link is wrong or broken, 0 when the rest only didn't answer."""
    broken = [r for r in results if r[3] and not r[3].startswith("unreachable")]
    unreachable = [r for r in results if r[3] and r[3].startswith("unreachable")]
    lines = [f"## Official link check, {datetime.date.today().isoformat()}", "",
             f"{len(results)} links checked: {len(results) - len(broken) - len(unreachable)} fine, "
             f"{len(broken)} wrong or broken, {len(unreachable)} didn't answer (tried again tomorrow).", ""]
    for title, rows in (("Wrong or broken", broken), ("Didn't answer", unreachable)):
        if rows:
            lines += [f"### {title}", ""] + [f"- {kind} {label}: {problem}. {url}" for kind, label, url, problem in rows] + [""]
    if broken:
        lines.append("Fix the link in the data or the page; bills stay listed whatever this check finds.")
    return "\n".join(lines) + "\n", 1 if broken else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--size", type=int, default=25, help="bills to check today (default 25)")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    bills = json.loads((root / "data" / "bills.json").read_text(encoding="utf-8"))
    text, code = report(run(bills, root / "data" / "details", root, size=args.size))
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
