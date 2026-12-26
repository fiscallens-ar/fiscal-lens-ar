#!/usr/bin/env python3
"""Opens one GitHub issue when the live data stops updating, and closes it once it updates again (roadmap L02).

    GITHUB_TOKEN=... GITHUB_REPOSITORY=owner/repo python scripts/check_freshness.py [--test]

It reads data/meta.json from the live site, as readers get it, so a sync that
stopped and a site that stopped publishing both show. `last_checked` moves only
when a sync succeeds, no-change runs included, so a failed run can't reset this
clock. A last_checked in the future (beyond validate_bills.CLOCK_SKEW), an
unusable cadence or another session is broken metadata: it alerts, and it
never closes an alert (roadmap L12). The alert goes up after two missed cycles plus an hour for GitHub's
schedule delays, and only once: while its issue is open, later checks add
nothing. `--test` opens the issue even when the data is fine, to try the
notification; the next scheduled check closes it.
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

from check_coverage import parse_time
from check_links import fetch, fetch_with_retries
from validate_bills import CLOCK_SKEW, SESSION_YEAR

META_URL = "https://fiscallens-ar.github.io/fiscal-lens-ar/data/meta.json"
API = "https://api.github.com"
TITLE = "FiscalLens data hasn't updated"
GRACE_HOURS = 1
TEST_NOTE = ("This is a test alert, started by hand from the Actions tab. The data itself is fine, "
             "and the next scheduled check closes this issue.")


def stale_reason(meta, now):
    """Why the live data counts as stale or broken, or None while it's fresh."""
    checked = parse_time(meta.get("last_checked")) if isinstance(meta, dict) else None
    if checked is None:
        return "The live data/meta.json has no readable last_checked time."
    if checked > now + CLOCK_SKEW:
        return (f"The live data/meta.json says it was last checked at {checked.astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC, "
                "which is in the future, so its clock can't be trusted.")
    cadence = meta.get("cadence_hours")
    if not (isinstance(cadence, (int, float)) and not isinstance(cadence, bool) and 0 < cadence <= 48):
        return f"The live data/meta.json gives cadence_hours as {cadence!r}, not a number of hours up to 48."
    year = meta["session"].get("year") if isinstance(meta.get("session"), dict) else None
    if type(year) is not int or year != SESSION_YEAR:
        return f"The live data/meta.json is for the {year!r} session, not the {SESSION_YEAR} one this site follows."
    age = (now - checked).total_seconds() / 3600
    if age <= 2 * cadence + GRACE_HOURS:
        return None
    return (f"The last successful check was {age:.0f} hours ago ({checked.astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC). "
            f"The bot is meant to check every {cadence:g} hours.")


def read_meta(get=fetch, **retry):
    """(meta, None) from the live site, or (None, why it couldn't be read)."""
    response, problem = fetch_with_retries(get, META_URL, **retry)
    if problem:
        return None, problem
    status, body = response[1], response[3]
    if status != 200:
        return None, f"HTTP {status}"
    try:
        return json.loads(body.decode("utf-8")), None
    except ValueError:  # covers bad UTF-8 and bad JSON
        return None, "it isn't valid JSON"


def alert_body(reason):
    return f"""**What's affected:** the bill data readers see. This checks the live site's [data/meta.json]({META_URL}), which updates after every successful run of "Update Arkansas legislative bills" (`.github/workflows/update_bills.yml`), the job that reads LegiScan.

**Why this opened:** {reason}

**To recover:**
1. Open the Actions tab and look at the latest "Update Arkansas legislative bills" run.
2. If it failed at "Fetch and summarize bills", its log says why. An expired or over-quota `LEGISCAN_API_KEY` or `LLM_API_KEY` is the usual cause: fix it under Settings → Secrets and variables → Actions, then press "Run workflow".
3. If it failed at "Validate bill data before publishing", the new data was refused and the site kept its last good copy. The log names the problem.
4. If no run has started for hours, GitHub has delayed or paused the schedule: start one with "Run workflow".
5. If the runs succeed but this stays open, the site isn't publishing: check Settings → Pages and the latest publishing run.

This issue closes itself at the first check after the data updates. It comes from `.github/workflows/check_freshness.yml` (`scripts/check_freshness.py`)."""


def check(now, meta, problem, api, repo, test=False):
    """Opens, keeps or closes the alert issue. Returns "opened", "closed", "still open" or "fresh"."""
    reason = f"The live data/meta.json couldn't be read: {problem}." if problem else stale_reason(meta, now)
    if not reason and test:
        reason = TEST_NOTE
    # shortcut: reads the first 100 open issues only; page through them if the repo ever has more open
    issues = api("GET", f"/repos/{repo}/issues?state=open&per_page=100")
    alert = next((issue for issue in issues if "pull_request" not in issue and issue.get("title") == TITLE), None)
    if reason and not alert:
        api("POST", f"/repos/{repo}/issues", {"title": TITLE, "body": alert_body(reason)})
        return "opened"
    if alert and not reason:
        number = alert["number"]
        api("POST", f"/repos/{repo}/issues/{number}/comments",
            {"body": f"The data is updating again: its last successful check was {meta['last_checked']}. Closing."})
        api("PATCH", f"/repos/{repo}/issues/{number}", {"state": "closed", "state_reason": "completed"})
        return "closed"
    return "still open" if alert else "fresh"


def github_api(token, method, path, body=None):
    request = urllib.request.Request(
        API + path, method=method, data=None if body is None else json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "fiscallens-freshness-check"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read() or b"null")


def main(argv):
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        print("Set GITHUB_TOKEN and GITHUB_REPOSITORY.", file=sys.stderr)
        return 2
    meta, problem = read_meta()
    result = check(datetime.now(timezone.utc), meta, problem,
                   lambda method, path, body=None: github_api(token, method, path, body), repo, test="--test" in argv)
    print(f"Live data check: {result}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
