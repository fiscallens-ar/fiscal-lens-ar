"""Tests for scripts/record_reviews.py (roadmap K06): a person's checks, tied to the exact text they checked."""

import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import record_reviews  # noqa: E402

BILL = {"bill_id": "HB1008", "category": "Taxes & Economy", "what_it_does": "Raises the minimum wage.",
        "supporters_argue": "Higher pay.", "critics_argue": "Higher costs."}


class FingerprintTest(unittest.TestCase):
    def test_matches_fingerprint_in_app_js(self):
        # tests/ui-tests.html checks that fingerprint() in app.js gives these same values.
        self.assertEqual(record_reviews.fingerprint("abc"), "7aigaz")
        self.assertEqual(record_reviews.fingerprint("Taxes & Economy\nWould cut it \u2019now\u2019 \u2014 yes"), "eln323")
        self.assertEqual(record_reviews.fingerprint("a\U0001F600b"), "13waept")
        self.assertEqual(record_reviews.fingerprint("  abc\n"), "7aigaz")
        self.assertEqual(record_reviews.fingerprint(""), "")


class RecordReviewsTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        (self.root / "data").mkdir()
        bills = [BILL, {"bill_id": "SB2", "what_it_does": ""}, {**BILL, "bill_id": "HB1009"}]
        (self.root / "data" / "bills.json").write_text(json.dumps(bills), encoding="utf-8")

    def tearDown(self):
        self.folder.cleanup()

    def record(self, *args):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return record_reviews.main(list(args), self.root)

    def test_records_the_day_and_what_the_bill_read(self):
        self.record("HB1008", "--date", "2026-12-21")
        reviews = record_reviews.load(self.root)
        self.assertEqual(reviews, {"HB1008": {"date": "2026-12-21", "fingerprint": record_reviews.reviewed_fingerprint(BILL)}})
        self.assertEqual(record_reviews.matching(BILL, reviews), reviews["HB1008"])

    def test_a_new_check_keeps_the_others_and_all_skips_bills_without_a_summary(self):
        self.record("HB1009", "--date", "2026-12-20")
        self.record("HB1008", "--date", "2026-12-21")
        self.assertEqual({bill: review["date"] for bill, review in record_reviews.load(self.root).items()},
                         {"HB1008": "2026-12-21", "HB1009": "2026-12-20"})
        self.record("--all", "--date", "2026-12-22")
        self.assertEqual(sorted(record_reviews.load(self.root)), ["HB1008", "HB1009"])

    def test_refuses_a_bill_without_a_summary_an_unknown_bill_or_a_bad_date(self):
        for args in (["SB2"], ["HB9999"], ["HB1008", "--date", "Dec 21"], []):
            with self.assertRaises(SystemExit, msg=args):
                self.record(*args)
        self.assertFalse((self.root / "data" / "reviews.json").exists())

    def test_a_rewritten_part_or_a_bad_date_loses_the_check(self):
        reviews = {"HB1008": {"date": "2026-12-21", "fingerprint": record_reviews.reviewed_fingerprint(BILL)}}
        for field in record_reviews.REVIEWED_FIELDS:
            self.assertIsNone(record_reviews.matching({**BILL, field: "Rewritten."}, reviews), field)
        self.assertIsNone(record_reviews.matching(BILL, {"HB1008": {**reviews["HB1008"], "date": "Dec 21"}}))
        self.assertIsNone(record_reviews.matching(BILL, {}))


if __name__ == "__main__":
    unittest.main()
