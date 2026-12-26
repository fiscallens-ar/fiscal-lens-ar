"""Tests for scripts/check_freshness.py: one alert for a sync gap, closed when the data updates (roadmap L02)."""

import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import check_freshness as freshness  # noqa: E402

NOW = datetime(2027, 1, 20, 18, 0, tzinfo=timezone.utc)


def meta(hours_ago, cadence=6, year=2027):
    return {"last_checked": (NOW - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ"), "cadence_hours": cadence,
            "session": {"id": 2284, "name": "96th General Assembly (2027 Regular)", "year": year}}


class FakeGitHub:
    """Answers the three calls check() makes, keeping the open issues in memory."""

    def __init__(self, issues=()):
        self.issues, self.calls = list(issues), []

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET":
            return [dict(issue) for issue in self.issues]
        if path.endswith("/issues"):
            self.issues.append({"number": 7, "title": body["title"], "body": body["body"]})
        elif method == "PATCH":
            self.issues = [issue for issue in self.issues if not path.endswith(f"/issues/{issue['number']}")]
        return {}

    def writes(self):
        return [(method, path) for method, path, _ in self.calls if method != "GET"]


class StaleReasonTest(unittest.TestCase):
    def test_two_missed_cycles_and_an_hour_of_grace_make_the_data_stale(self):
        self.assertIsNone(freshness.stale_reason(meta(12.9), NOW), "two cycles plus GitHub's usual delay is still fine")
        reason = freshness.stale_reason(meta(13.5), NOW)
        self.assertIn("14 hours ago (2027-01-20 04:30 UTC)", reason)
        self.assertIn("every 6 hours", reason)
        self.assertIsNone(freshness.stale_reason(meta(20, cadence=12), NOW), "the cadence comes from meta.json")

    def test_a_missing_or_unreadable_time_counts_as_stale(self):
        for bad in ({}, {"last_checked": "2027-01-20T17:00:00"}, {"last_checked": "soon"}, [], None):
            self.assertIn("no readable last_checked", freshness.stale_reason(bad, NOW), bad)


    def test_a_clock_ahead_of_this_one_is_believed_only_slightly(self):
        self.assertIsNone(freshness.stale_reason(meta(-0.2), NOW), "12 minutes ahead is ordinary clock skew")
        for hours in (-0.3, -48, -(13 * 365 * 24)):  # 18 minutes, two days, and 2040
            self.assertIn("in the future", freshness.stale_reason(meta(hours), NOW), hours)

    def test_unusable_metadata_never_looks_fresh(self):
        for cadence in (0, -6, 1000, "6", True, None):
            self.assertIn("cadence_hours", freshness.stale_reason(meta(1, cadence=cadence), NOW), cadence)
        for year in (2025, 2040, "2027", None):
            self.assertIn("session", freshness.stale_reason(meta(1, year=year), NOW), year)
        self.assertIn("session", freshness.stale_reason({k: v for k, v in meta(1).items() if k != "session"}, NOW))


class AlertTest(unittest.TestCase):
    def test_a_sync_gap_opens_one_issue_however_long_it_lasts(self):
        github = FakeGitHub()
        self.assertEqual(freshness.check(NOW, meta(14), None, github, "o/r"), "opened")
        self.assertEqual(freshness.check(NOW + timedelta(hours=3), meta(17), None, github, "o/r"), "still open")
        self.assertEqual(github.writes(), [("POST", "/repos/o/r/issues")], "one notification, not one per check")
        body = github.calls[1][2]["body"]
        self.assertIn(freshness.META_URL, body, "the alert names the affected source")
        self.assertIn("Run workflow", body, "and how to recover")

    def test_a_genuine_no_change_run_clears_it(self):
        github = FakeGitHub([{"number": 7, "title": freshness.TITLE}])
        self.assertEqual(freshness.check(NOW, meta(1), None, github, "o/r"), "closed")
        self.assertEqual(github.writes(), [("POST", "/repos/o/r/issues/7/comments"), ("PATCH", "/repos/o/r/issues/7")])
        self.assertEqual(freshness.check(NOW, meta(1), None, github, "o/r"), "fresh")

    def test_a_failed_run_cannot_reset_the_clock(self):
        # A failed sync writes nothing (test_fetch_bills.CheckClockTest), so last_checked stays old and so does the alert.
        github = FakeGitHub([{"number": 7, "title": freshness.TITLE}])
        self.assertEqual(freshness.check(NOW + timedelta(hours=6), meta(20), None, github, "o/r"), "still open")
        self.assertEqual(github.writes(), [])

    def test_broken_metadata_cannot_close_the_alert(self):
        github = FakeGitHub([{"number": 7, "title": freshness.TITLE}])
        for broken in (meta(-48), meta(1, cadence=0), meta(1, year=2025)):
            self.assertEqual(freshness.check(NOW, broken, None, github, "o/r"), "still open", broken)
        self.assertEqual(github.writes(), [])
        self.assertEqual(freshness.check(NOW, meta(1), None, github, "o/r"), "closed", "a real recovery still closes it")

    def test_an_unreadable_live_file_is_an_alert_too(self):
        github = FakeGitHub()
        self.assertEqual(freshness.check(NOW, None, "HTTP 404", github, "o/r"), "opened")
        self.assertIn("couldn't be read: HTTP 404", github.calls[1][2]["body"])

    def test_a_test_alert_opens_even_when_the_data_is_fine(self):
        github = FakeGitHub()
        self.assertEqual(freshness.check(NOW, meta(1), None, github, "o/r", test=True), "opened")
        self.assertIn("test alert", github.calls[1][2]["body"])
        self.assertEqual(freshness.check(NOW, meta(1), None, github, "o/r"), "closed", "the next scheduled check closes it")

    def test_a_pull_request_with_the_same_title_is_not_the_alert(self):
        github = FakeGitHub([{"number": 3, "title": freshness.TITLE, "pull_request": {}}])
        self.assertEqual(freshness.check(NOW, meta(1), None, github, "o/r"), "fresh")


class ReadMetaTest(unittest.TestCase):
    def read(self, *answer):
        return freshness.read_meta(lambda url: answer, waits=(), sleep=lambda seconds: None)

    def test_the_live_file_is_read_or_the_reason_is_given(self):
        self.assertEqual(self.read(freshness.META_URL, 200, "application/json", json.dumps(meta(1)).encode()), (meta(1), None))
        self.assertEqual(self.read(freshness.META_URL, 404, "text/html", b""), (None, "HTTP 404"))
        self.assertEqual(self.read(freshness.META_URL, 200, "text/html", b"<html>"), (None, "it isn't valid JSON"))


if __name__ == "__main__":
    unittest.main()
