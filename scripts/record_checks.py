#!/usr/bin/env python3
"""Records the checks the person who runs FiscalLens ticks in the site's editor mode (open it with ?editor=1).

Editor mode opens a GitHub issue titled "Record summary checks" with one line per ticked bill: its ID and the
fingerprint of what was checked (the evidence record_reviews.py records). .github/workflows/record_checks.yml runs

    python scripts/record_checks.py collect RESULTS.json   # record the checks in open issues, rebuild bills/*.html
    python scripts/record_checks.py reply RESULTS.json     # after the push: answer and close those issues

A bill is recorded only while it still reads exactly as it did when ticked, so a summary rewritten in between is
never credited to a person. Only issues from people with write access to the repository count; others are left alone.
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import record_reviews

ROOT = Path(".")
TITLE = "Record summary checks"  # the title app.js gives the issue (CHECKS_ISSUE_TITLE)
LINE = re.compile(r"^\s*([A-Z]{2,4}\d{1,5})\s+([0-9a-z]{1,7})\s*$")


def github(method, path, body=None):
    """One call to this repository's GitHub API with the workflow's token."""
    request = urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}", method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}",
                                              "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read() or b"null")


def parse(body):
    """The (bill ID, fingerprint) lines of an issue."""
    return [match.groups() for match in map(LINE.match, str(body or "").splitlines()) if match]


def decide(checks, by_id, session, reviews, day):
    """Which ticked bills can be recorded now, and why each of the rest can't."""
    recorded, refused = [], []
    for bill_id, ticked in checks:
        bill = by_id.get(bill_id)
        reason = "it isn't in data/bills.json" if bill is None else record_reviews.unchecked_reason(bill, session)
        if not reason:
            now = record_reviews.evidence(bill, session)
            written = bill.get("summary_generated")
            if now != ticked:
                reason = "it changed after you ticked it, so read it again and tick it again"
            elif reviews.get(bill_id, {}).get("evidence") == now:
                reason = f"this check was already recorded on {reviews[bill_id].get('date')}"
            elif record_reviews.is_day(written) and day < written:
                reason = f"its summary was written on {written}, after {day}"
        if reason:
            refused.append([bill_id, reason])
        else:
            recorded.append(bill_id)
            reviews[bill_id] = {"date": day, "evidence": now}
    return recorded, refused


def can_write(api, login):
    try:
        return api("GET", f"/collaborators/{login}/permission").get("permission") in ("admin", "write")
    except urllib.error.HTTPError as error:
        if error.code == 404:  # not a collaborator
            return False
        raise


def collect(results_path, root=ROOT, api=github, day=None):
    day = day or date.today().isoformat()  # UTC on the runner, like summary_generated
    by_id = {bill["bill_id"]: bill for bill in json.loads((root / "data" / "bills.json").read_text(encoding="utf-8"))
             if isinstance(bill, dict) and bill.get("bill_id")}
    session, reviews = record_reviews.session_of(root), record_reviews.load(root)
    writers, results = {}, []
    # shortcut: reads the first 100 open issues; page through them if the repository ever has more open at once.
    for issue in api("GET", "/issues?state=open&per_page=100"):
        if "pull_request" in issue or not str(issue.get("title") or "").strip().startswith(TITLE):
            continue
        login = issue["user"]["login"]
        if login not in writers:
            writers[login] = can_write(api, login)
        if writers[login]:
            recorded, refused = decide(parse(issue.get("body")), by_id, session, reviews, day)
            results.append({"number": issue["number"], "recorded": recorded, "refused": refused})
    if any(result["recorded"] for result in results):
        record_reviews.save(reviews, root)
        import build_bill_pages  # here, not at the top: it imports record_reviews

        build_bill_pages.main(root)
    Path(results_path).write_text(json.dumps(results), encoding="utf-8")
    print(f"Recorded {sum(len(result['recorded']) for result in results)} checks from {len(results)} issues.")
    return results


def reply(results_path, api=github):
    for result in json.loads(Path(results_path).read_text(encoding="utf-8")):
        lines = [f"Recorded: {', '.join(result['recorded'])}. The site shows {'it' if len(result['recorded']) == 1 else 'them'} "
                 "as checked by a person once it republishes, in a few minutes."] if result["recorded"] else []
        lines += [f"Not recorded: {bill_id}, because {why}." for bill_id, why in result["refused"]]
        api("POST", f"/issues/{result['number']}/comments", {"body": "\n\n".join(lines or ["No bill lines were found, so nothing was recorded."])})
        api("PATCH", f"/issues/{result['number']}", {"state": "closed", "state_reason": "completed"})


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("collect", "reply"):
        sys.exit(__doc__)
    if sys.argv[1] == "collect":
        collect(sys.argv[2])
    else:
        reply(sys.argv[2])
