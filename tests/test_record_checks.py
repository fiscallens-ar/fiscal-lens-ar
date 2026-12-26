"""Tests for scripts/record_checks.py: checks ticked in editor mode, recorded from a GitHub issue only while they still match."""

import json
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import record_checks  # noqa: E402
import record_reviews  # noqa: E402

BILL = {"bill_id": "HB1008", "title": "To Raise The Minimum Wage.", "category": "Taxes & Economy",
        "what_it_does": "Raises the minimum wage.", "supporters_argue": "Higher pay.", "critics_argue": "Higher costs.",
        "summary_input_hash": "aaaa", "summary_text_id": 1, "summary_generated": "2026-12-20"}
PENDING = {**BILL, "bill_id": "HB1010", "summary_status": "pending"}


class FakeGitHub:
    """The few API calls record_checks.py makes, answered from memory and logged."""

    def __init__(self, issues, permissions):
        self.issues, self.permissions, self.calls = issues, permissions, []

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path.startswith("/issues?"):
            return self.issues
        if path.startswith("/collaborators/"):
            login = path.split("/")[2]
            if login not in self.permissions:
                raise urllib.error.HTTPError(path, 404, "Not Found", {}, None)
            if self.permissions[login] == "error":
                raise urllib.error.HTTPError(path, 403, "Forbidden", {}, None)
            return {"permission": self.permissions[login]}
        return {}


def issue(number, body, login="owner", title=record_checks.TITLE):
    return {"number": number, "title": title, "body": body, "user": {"login": login}}


class RecordChecksTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        (self.root / "data").mkdir()
        (self.root / "data" / "bills.json").write_text(json.dumps([BILL, {**BILL, "bill_id": "HB1009"}, PENDING]), encoding="utf-8")
        (self.root / "data" / "meta.json").write_text(json.dumps({"session": {"id": 2284}}), encoding="utf-8")
        self.results = self.root / "results.json"
        self.evidence = record_reviews.evidence(BILL, 2284)

    def tearDown(self):
        self.folder.cleanup()

    def collect(self, api):
        with redirect_stdout(StringIO()):
            return record_checks.collect(self.results, self.root, api, day="2026-12-26")

    def test_records_a_ticked_bill_that_still_matches_then_answers_and_closes_the_issue(self):
        api = FakeGitHub([issue(7, f"I checked these.\n\nHB1008 {self.evidence}\n")], {"owner": "admin"})
        self.assertEqual(self.collect(api), [{"number": 7, "recorded": ["HB1008"], "refused": []}])
        self.assertEqual(record_reviews.load(self.root), {"HB1008": {"date": "2026-12-26", "evidence": self.evidence}})
        self.assertIn("checked it against the official bill page on Dec 26, 2026", (self.root / "bills" / "HB1008.html").read_text(encoding="utf-8"))
        self.assertNotIn("checked it", (self.root / "bills" / "HB1009.html").read_text(encoding="utf-8"))
        record_checks.reply(self.results, api)
        self.assertEqual(api.calls[-2:], [
            ("POST", "/issues/7/comments", {"body": "Recorded: HB1008. The site shows it as checked by a person once it republishes, in a few minutes."}),
            ("PATCH", "/issues/7", {"state": "closed", "state_reason": "completed"})])

    def test_a_bill_that_changed_after_it_was_ticked_or_cant_be_checked_is_never_recorded(self):
        earlier = record_reviews.evidence({**BILL, "what_it_does": "An earlier summary."}, 2284)
        body = f"HB1008 {earlier}\nHB1010 {record_reviews.evidence(PENDING, 2284)}\nHB9999 abc\nhb1009 {self.evidence}"
        api = FakeGitHub([issue(8, body)], {"owner": "write"})
        self.assertEqual(self.collect(api), [{"number": 8, "recorded": [], "refused": [
            ["HB1008", "it changed after you ticked it, so read it again and tick it again"],
            ["HB1010", "its summary is waiting to be rewritten"], ["HB9999", "it isn't in data/bills.json"]]}])
        self.assertFalse((self.root / "data" / "reviews.json").exists())
        self.assertFalse((self.root / "bills").exists())
        record_checks.reply(self.results, api)
        self.assertTrue(api.calls[-2][2]["body"].startswith("Not recorded: HB1008, because it changed after you ticked it"))
        self.assertEqual(api.calls[-1], ("PATCH", "/issues/8", {"state": "closed", "state_reason": "completed"}))

    def test_only_people_with_write_access_count_and_other_issues_are_left_alone(self):
        line = f"HB1008 {self.evidence}"
        issues = [issue(1, line, login="stranger"), issue(2, line, login="reader"), issue(3, line, title="Problem with HB1008"),
                  {**issue(4, line), "pull_request": {}}]
        api = FakeGitHub(issues, {"reader": "read", "owner": "admin"})
        self.assertEqual(self.collect(api), [])
        self.assertFalse((self.root / "data" / "reviews.json").exists())
        calls = len(api.calls)
        record_checks.reply(self.results, api)
        self.assertEqual(len(api.calls), calls)  # nothing answered or closed

    def test_the_same_check_in_two_issues_is_recorded_once(self):
        api = FakeGitHub([issue(5, f"HB1008 {self.evidence}"), issue(6, f"HB1008 {self.evidence}")], {"owner": "admin"})
        self.assertEqual(self.collect(api), [{"number": 5, "recorded": ["HB1008"], "refused": []},
                                             {"number": 6, "recorded": [], "refused": [["HB1008", "this check was already recorded on 2026-12-26"]]}])

    def test_a_permission_error_other_than_not_found_stops_the_run_and_leaves_the_issue_open(self):
        api = FakeGitHub([issue(9, f"HB1008 {self.evidence}")], {"owner": "error"})
        with self.assertRaises(urllib.error.HTTPError):
            self.collect(api)
        self.assertFalse((self.root / "data" / "reviews.json").exists())


if __name__ == "__main__":
    unittest.main()
