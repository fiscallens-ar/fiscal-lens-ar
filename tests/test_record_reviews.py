"""Tests for scripts/record_reviews.py (roadmap K06, K09): a person's checks, tied to what they checked against."""

import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import record_reviews  # noqa: E402

CASES = json.loads((Path(__file__).resolve().parent / "fixtures" / "review_cases.json").read_text(encoding="utf-8"))
BILL = {"bill_id": "HB1008", "title": "To Raise The Minimum Wage.", "category": "Taxes & Economy",
        "what_it_does": "Raises the minimum wage.", "supporters_argue": "Higher pay.", "critics_argue": "Higher costs.",
        "summary_input_hash": "aaaa", "summary_text_id": 1, "summary_generated": "2026-12-20"}


class FingerprintTest(unittest.TestCase):
    def test_matches_fingerprint_in_reviews_js(self):
        # tests/ui-tests.html checks that fingerprint() in reviews.js gives these same values.
        self.assertEqual(record_reviews.fingerprint("abc"), "7aigaz")
        self.assertEqual(record_reviews.fingerprint("Taxes & Economy\nWould cut it \u2019now\u2019 \u2014 yes"), "eln323")
        self.assertEqual(record_reviews.fingerprint("a\U0001F600b"), "13waept")
        self.assertEqual(record_reviews.fingerprint("  abc\n"), "7aigaz")
        self.assertEqual(record_reviews.fingerprint(""), "")


class SharedCasesTest(unittest.TestCase):
    """tests/ui-tests.html runs the same cases against reviews.js."""

    def test_evidence_fingerprint_is_pinned(self):
        self.assertEqual(record_reviews.evidence(CASES["bill"], CASES["session"]), CASES["evidence"])

    def test_only_a_current_match_counts_as_a_current_check(self):
        bill, session, day = CASES["bill"], CASES["session"], CASES["date"]
        for case in CASES["cases"]:
            review = ({"date": day, "fingerprint": record_reviews.reviewed_fingerprint(bill)} if case.get("older")
                      else {"date": day, "evidence": record_reviews.evidence(bill, session)})
            got = record_reviews.check_of({**bill, **case.get("change", {})}, {**review, **case.get("review", {})},
                                          case["session"] if "session" in case else session)
            self.assertEqual(got, case["current"], case["name"])


class RecordReviewsTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        (self.root / "data").mkdir()
        bills = [BILL, {"bill_id": "SB2", "what_it_does": ""}, {**BILL, "bill_id": "HB1009"},
                 {**BILL, "bill_id": "HB1010", "summary_status": "pending"}, {**BILL, "bill_id": "HB1011", "summary_hold": "text_versions"},
                 {**BILL, "bill_id": "HB1012", "summary_input_hash": None}]
        (self.root / "data" / "bills.json").write_text(json.dumps(bills), encoding="utf-8")
        self.set_session(2284)

    def tearDown(self):
        self.folder.cleanup()

    def set_session(self, session):
        meta = {"last_checked": "2026-12-23T00:00:00Z", **({"session": {"id": session}} if session else {})}
        (self.root / "data" / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

    def record(self, *args):
        errors = StringIO()
        with redirect_stdout(StringIO()), redirect_stderr(errors):
            try:
                return record_reviews.main(list(args), self.root)
            finally:
                self.errors = errors.getvalue()

    def test_records_the_day_and_the_evidence_and_rebuilds_the_pages(self):
        self.record("HB1008", "--date", "2026-12-21")
        reviews = record_reviews.load(self.root)
        self.assertEqual(reviews, {"HB1008": {"date": "2026-12-21", "evidence": record_reviews.evidence(BILL, 2284)}})
        self.assertEqual(json.loads((self.root / "data" / "reviews.json").read_text(encoding="utf-8"))["version"], 2)
        self.assertEqual(record_reviews.check_of(BILL, reviews["HB1008"], 2284), "current")
        self.assertIn("checked it against the official bill page on Dec 21, 2026",
                      (self.root / "bills" / "HB1008.html").read_text(encoding="utf-8"))
        self.assertNotIn("checked it", (self.root / "bills" / "HB1009.html").read_text(encoding="utf-8"))

    def test_a_new_check_keeps_the_others_and_older_checks_stay_as_they_were(self):
        older = {"date": "2026-12-19", "fingerprint": record_reviews.reviewed_fingerprint(BILL)}
        (self.root / "data" / "reviews.json").write_text(json.dumps({"version": 1, "summaries": {"HB1009": older}}), encoding="utf-8")
        self.record("HB1008", "--date", "2026-12-21")
        self.assertEqual(record_reviews.load(self.root)["HB1009"], older)  # never upgraded or redated
        self.assertEqual(record_reviews.check_of({**BILL, "bill_id": "HB1009"}, older, 2284), "wording")
        self.assertIn("checked this wording on Dec 19, 2026, but that older check didn't record which version",
                      (self.root / "bills" / "HB1009.html").read_text(encoding="utf-8"))

    def test_all_records_every_bill_that_can_be_checked_and_names_the_rest(self):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(StringIO()):
            record_reviews.main(["--all", "--date", "2026-12-22"], self.root)
        self.assertEqual(sorted(record_reviews.load(self.root)), ["HB1008", "HB1009"])
        for bill_id in ("HB1010", "HB1011", "HB1012"):
            self.assertIn(f"Skipped {bill_id}:", out.getvalue())

    def test_recording_a_check_that_cant_stand_fails_and_names_each_bill(self):
        for args, named in ((["SB2"], "SB2 (no summary)"), (["HB9999"], "HB9999 (not in data/bills.json)"),
                            (["HB1008", "HB1010", "HB1011"], "HB1010 (its summary is waiting to be rewritten); HB1011 (its summary is held"),
                            (["HB1012"], "HB1012 (no record of what its summary was written from)"),
                            (["HB1008", "--date", "2026-12-19"], "HB1008 (its summary was written on 2026-12-20, after 2026-12-19)")):
            with self.assertRaises(SystemExit, msg=args):
                self.record(*args)
            self.assertIn(named, self.errors)
        for args in (["HB1008", "--date", "Dec 21"], []):
            with self.assertRaises(SystemExit, msg=args):
                self.record(*args)
        self.set_session(None)
        with self.assertRaises(SystemExit):
            self.record("HB1008")
        self.assertIn("HB1008 (no session in data/meta.json)", self.errors)
        self.assertFalse((self.root / "data" / "reviews.json").exists())

    def test_a_rewritten_part_a_new_version_or_a_bad_date_loses_the_check(self):
        review = {"date": "2026-12-21", "evidence": record_reviews.evidence(BILL, 2284)}
        for field in (*record_reviews.REVIEWED_FIELDS, "title", "summary_input_hash", "summary_text_id"):
            self.assertIsNone(record_reviews.check_of({**BILL, field: "Rewritten."}, review, 2284), field)
        self.assertIsNone(record_reviews.check_of(BILL, {**review, "date": "Dec 21"}, 2284))
        self.assertIsNone(record_reviews.check_of(BILL, None, 2284))


if __name__ == "__main__":
    unittest.main()
