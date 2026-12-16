"""Tests for scripts/validate_bills.py.

Run from the repository root:
    python -m unittest discover -s tests -v
"""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate_bills  # noqa: E402  (import after the path tweak above)

GOOD_BILL = {
    "bill_id": "HB1008",
    "title": "To Amend The Minimum Wage Act Of The State Of Arkansas.",
    "category": "Taxes & Economy",
    "status": "Introduced",
    "sponsors": ["Lincoln Barnett"],
    "last_action_date": "2026-11-20",
    "what_it_does": "A summary.",
    "supporters_argue": "Text.",
    "critics_argue": "Text.",
    "fiscal_note": "No fiscal note filed",
    "official_url": "https://arkleg.state.ar.us/Bills/Detail?id=hb1008&chamber=House&ddBienniumSession=2027%2F2027R",
    "calculator_id": None,
    "change_hash": "abc123",
}


def bill(**changes):
    record = copy.deepcopy(GOOD_BILL)
    record.update(changes)
    return record


class ValidateBillsTest(unittest.TestCase):
    def assert_error(self, bills, fragment, previous=None):
        errors, _ = validate_bills.validate(bills, previous)
        self.assertTrue(
            any(fragment in message for message in errors),
            f"expected an error containing {fragment!r}, got {errors}",
        )

    def test_the_committed_data_file_is_valid(self):
        data = json.loads((ROOT / "data" / "bills.json").read_text(encoding="utf-8"))
        errors, _ = validate_bills.validate(data)
        self.assertEqual(errors, [])

    def test_a_good_record_passes(self):
        errors, warnings = validate_bills.validate([bill()])
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_empty_list_is_rejected(self):
        self.assert_error([], "empty")

    def test_top_level_must_be_a_list(self):
        self.assert_error({"bills": []}, "JSON array")

    def test_duplicate_ids_are_rejected(self):
        self.assert_error([bill(), bill()], "duplicate")

    def test_javascript_url_is_rejected(self):
        self.assert_error([bill(official_url="javascript:alert(1)")], "official_url")

    def test_plain_http_url_is_rejected(self):
        self.assert_error([bill(official_url="http://arkleg.state.ar.us/x")], "official_url")

    def test_lookalike_host_is_rejected(self):
        self.assert_error([bill(official_url="https://arkleg.state.ar.us.evil.example/")], "official_url")

    def test_missing_title_is_rejected(self):
        self.assert_error([bill(title="  ")], "'title'")

    def test_bad_bill_id_is_rejected(self):
        self.assert_error([bill(bill_id="HB 1008")], "does not look like")

    def test_bad_date_is_rejected(self):
        self.assert_error([bill(last_action_date="11/20/2026")], "YYYY-MM-DD")

    def test_empty_date_is_allowed(self):
        errors, _ = validate_bills.validate([bill(last_action_date="")])
        self.assertEqual(errors, [])

    def test_non_string_summary_is_rejected(self):
        self.assert_error([bill(what_it_does=["not", "text"])], "'what_it_does'")

    def test_sponsors_must_be_names(self):
        self.assert_error([bill(sponsors="Lincoln Barnett")], "sponsors")

    def test_losing_a_published_bill_is_rejected(self):
        previous = [bill(), bill(bill_id="HB1014")]
        self.assert_error([bill()], "missing now: HB1014", previous=previous)

    def test_new_bills_are_fine(self):
        errors, _ = validate_bills.validate([bill(), bill(bill_id="SB10")], previous=[bill()])
        self.assertEqual(errors, [])

    def test_unknown_status_only_warns(self):
        errors, warnings = validate_bills.validate([bill(status="Sent to Governor")])
        self.assertEqual(errors, [])
        self.assertTrue(any("unfamiliar status" in message for message in warnings))

    def test_missing_summary_only_warns(self):
        errors, warnings = validate_bills.validate([bill(what_it_does="")])
        self.assertEqual(errors, [])
        self.assertTrue(any("no summary" in message for message in warnings))

    def test_command_line_exit_codes(self):
        good = ROOT / "data" / "bills.json"
        self.assertEqual(validate_bills.main([str(good)]), 0)
        self.assertEqual(validate_bills.main([str(good), "--previous", str(good)]), 0)


if __name__ == "__main__":
    unittest.main()
