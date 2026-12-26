"""Compares FiscalLens's measures with the Legislature's own lists (roadmap A07).

LegiScan's copy can trail arkleg.state.ar.us, so once a day the sync reads the
Legislature's list of each kind of measure in the 2027 regular session (20 to a
page) and writes data/coverage.json:

  checked    when the lists were last read in full (UTC), or null before the first time
  kinds      the kinds of measure that comparison read, every page of each
  status     "ok", or "unavailable" when the latest try couldn't read them: the findings
             are then the last good ones, never a guess from a broken page
  attempted  when the latest try ran
  counts     for each kind of measure, how many the state lists and how many are here
  delayed    listed by the state, not here yet, first seen less than LAG_HOURS ago:
             the ordinary lag before LegiScan has a new filing
  missing    listed by the state and still not here after LAG_HOURS
  extra      here but not on the state's list

A page counts only when it is the one asked for (roadmap A13): the same address
after any redirect, the 2027 regular session selected, its own page number, and
the same page count and a full 20 measures on every page but the last. A list
longer than MAX_PAGES, or pages that disagree, make the whole try unavailable.

Usage: python scripts/check_coverage.py [--force]   (--force compares even if it did today)
"""

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from check_links import fetch, fetch_with_retries

ROOT = Path(__file__).resolve().parent.parent
KINDS = ("HB", "SB", "HJR", "SJR", "HCR", "SCR", "HR", "SR", "HMR", "SMR")
LIST_URL = "https://arkleg.state.ar.us/Bills/ViewBills?start={start}&type={kind}&ddBienniumSession=2027%2F2027R"
PAGE_SIZE = 20
MAX_PAGES = 200  # 4,000 of one kind, far more than a session files; a longer list is unavailable, not cut short
SESSION_MARK = '<option value="2027/2027R" selected'  # the session picker on every list page, empty ones too
LAG_HOURS = 48
MIN_HOURS = 20  # once a day is enough, and spares the Legislature's site
BILL_ID = re.compile(r"^([A-Z]{2,4})(\d{1,5})$")
EMPTY = {"version": 1, "session": "2027R", "checked": None, "kinds": [], "status": "unavailable", "attempted": None,
         "lag_hours": LAG_HOURS, "counts": {}, "delayed": [], "missing": [], "extra": []}


class ListError(Exception):
    """A list that didn't read as one: the comparison stops instead of counting a broken page as empty."""


def stamp(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(value):
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else None  # a time without a zone can't be compared


def order(bill_id):
    match = BILL_ID.match(bill_id)
    return (match.group(1), int(match.group(2)))


def parse_page(html, kind):
    """(IDs on one list page, its page number, how many pages the list has)."""
    if "Search results for:" not in html:
        raise ListError(f"{kind}: not a list page")
    if SESSION_MARK not in html:
        raise ListError(f"{kind}: the page isn't for the 2027 regular session")
    if "No bills found with the search options provided" in html:
        return [], 1, 1
    ids = list(dict.fromkeys(re.findall(r'aria-label="([A-Z]+\d+) Status History"', html)))
    pages = re.search(r"Page (\d+) of (\d+)", html)
    if not ids or not pages or any(not re.fullmatch(rf"{kind}\d{{1,5}}", bill_id) for bill_id in ids):
        raise ListError(f"{kind}: the list didn't read as expected")
    return ids, int(pages.group(1)), int(pages.group(2))


def read_lists(get=fetch):
    """Every kind's IDs on the Legislature's lists, every page of each read and agreeing, or a ListError."""
    found = {}
    for kind in KINDS:
        ids, pages, page = [], 1, 0
        while page < pages:
            url = LIST_URL.format(start=page * PAGE_SIZE, kind=kind)
            response, problem = fetch_with_retries(get, url)
            if problem or response[1] != 200:
                raise ListError(f"{kind}, page {page + 1}: {problem or f'HTTP {response[1]}'}")
            if response[0] != url:
                raise ListError(f"{kind}, page {page + 1}: sent on to {response[0]}")
            more, number, total = parse_page(response[3].decode("utf-8", "replace"), kind)
            if total > MAX_PAGES:
                raise ListError(f"{kind}: {total} pages, more than the {MAX_PAGES} this reads")
            if number != page + 1 or (page and total != pages) or len(more) > PAGE_SIZE \
                    or (number < total and len(more) != PAGE_SIZE) or set(more) & set(ids):
                raise ListError(f"{kind}, page {page + 1}: the pages don't agree (it says page {number} of {total}, with {len(more)} measures)")
            ids += more
            pages = total
            page += 1
        found[kind] = set(ids)
    return found


def compare(here, state, previous, now):
    """Counts and findings; each absent measure keeps when it was first seen, so lag and gaps read apart."""
    first_seen = {entry.get("bill_id"): entry.get("first_seen")
                  for entry in previous.get("delayed", []) + previous.get("missing", []) if isinstance(entry, dict)}
    listed = set().union(*state.values())
    result = {"counts": {}, "delayed": [], "missing": [], "extra": sorted(here - listed, key=order)}
    for kind, ids in state.items():
        mine = {bill_id for bill_id in here if BILL_ID.match(bill_id).group(1) == kind}
        if ids or mine:
            result["counts"][kind] = {"state": len(ids), "here": len(mine)}
    for bill_id in sorted(listed - here, key=order):
        seen = parse_time(first_seen.get(bill_id)) or now
        late = now - seen >= timedelta(hours=LAG_HOURS)
        result["missing" if late else "delayed"].append({"bill_id": bill_id, "first_seen": stamp(seen)})
    return result


def write(path, data):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    temporary.replace(path)


def main(argv=None, root=ROOT, get=fetch, now=None):
    args = sys.argv[1:] if argv is None else argv
    now = now or datetime.now(timezone.utc).replace(microsecond=0)
    path = root / "data" / "coverage.json"
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    previous = previous if isinstance(previous, dict) else {}
    checked = parse_time(previous.get("checked"))
    if "--force" not in args and checked and now - checked < timedelta(hours=MIN_HOURS):
        print(f"Coverage was compared at {previous['checked']}; the next comparison is due after {MIN_HOURS} hours.")
        return previous
    bills = json.loads((root / "data" / "bills.json").read_text(encoding="utf-8"))
    here = {bill["bill_id"] for bill in bills if isinstance(bill, dict) and BILL_ID.match(str(bill.get("bill_id", "")))}
    try:
        state = read_lists(get)
        if here and not any(state.values()):
            raise ListError("every list came back empty")  # a site problem, not 50 extra measures
    except ListError as error:
        result = {**EMPTY, **previous, "status": "unavailable", "attempted": stamp(now)}
        print(f"Couldn't read the Legislature's lists ({error}); keeping the last comparison.")
    else:
        result = {**EMPTY, "checked": stamp(now), "kinds": list(state), "status": "ok", "attempted": stamp(now), **compare(here, state, previous, now)}
        print(f"Compared {len(here)} measures with the Legislature's lists: {len(result['delayed'])} delayed, "
              f"{len(result['missing'])} missing, {len(result['extra'])} extra.")
    write(path, result)
    return result


if __name__ == "__main__":
    main()
