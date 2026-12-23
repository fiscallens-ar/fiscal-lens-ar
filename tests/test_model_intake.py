"""A14. A malformed or unsupported model answer becomes pending for its own bill only."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fetch_bills as fixtures  # same offline provider and isolated files
import fetch_bills
import validate_bills

GOOD = {"category": "Taxes & Economy", "what_it_does": "Would raise the minimum wage. It rises to $15.00 an hour in 2028.",
        "supporters_argue": "Supporters say pay hasn't kept up.", "critics_argue": "Critics worry about small employers."}
TEXT = "The minimum wage shall be fifteen dollars ($15.00) per hour, and Act 1008 of 2025 is amended."


def answer(fields):
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(fields)}]}}]}


def summarize(fields, excerpt=TEXT, title="To raise the minimum wage"):
    with mock.patch.object(fetch_bills, "_call_gemini_with_retry", return_value=answer(fields)):
        return fetch_bills.make_llm_summary(title, "An act about wages.", "HB1008", "key", excerpt)


class IntakeTest(unittest.TestCase):
    def test_each_malformed_answer_is_refused(self):
        missing = {key: value for key, value in GOOD.items() if key != "critics_argue"}
        for case, fields in [
            ("an array category", {**GOOD, "category": ["Taxes & Economy", "Business"]}),
            ("a missing key", missing),
            ("whitespace", {**GOOD, "supporters_argue": "  \n "}),
            ("an overlong answer", {**GOOD, "what_it_does": "Would do a thing. " * 50}),
            ("an invented fiscal figure", {**GOOD, "critics_argue": "Critics say it would cost the state $5 million a year."}),
        ]:
            with self.subTest(case=case):
                self.assertIsNone(summarize(fields))

    def test_figures_and_numbers_the_sources_give_survive(self):
        self.assertEqual(summarize(GOOD)["what_it_does"], GOOD["what_it_does"])
        cited = {**GOOD, "what_it_does": "Would amend Act 1008 of 2025 for HB1008. It sets $15 an hour."}
        self.assertEqual(summarize(cited)["what_it_does"], cited["what_it_does"])  # $15 is the bill's $15.00
        scaled = {**GOOD, "what_it_does": "Would give each county $2 million. It starts in 2027."}
        self.assertIsNotNone(summarize(scaled, excerpt="two million dollars ($2,000,000) to each county"))
        self.assertIsNone(summarize(scaled, excerpt=""))  # a title and description that don't say it can't support it
        self.assertEqual(summarize({**GOOD, "category": "Not a topic"})["category"], fetch_bills.UNCATEGORIZED)

    def test_the_validator_holds_the_same_length_limit(self):
        bill = {"bill_id": "HB1008", "title": "To raise the minimum wage", "status": "Introduced", "category": "Education",
                "what_it_does": "x" * (validate_bills.SUMMARY_MAX_LENGTH + 1)}
        errors, _ = validate_bills.validate([bill])
        self.assertIn(f"HB1008: what_it_does is longer than {validate_bills.SUMMARY_MAX_LENGTH} characters", errors)


class IntakeSyncTest(fixtures.SyncTestCase):
    def test_only_the_bad_answer_is_pending_and_a_later_valid_answer_lands(self):
        listed = {"0": fixtures.master_entry("HB1", "h1"), "1": fixtures.master_entry("HB2", "h2")}
        fake = fixtures.FakeLegiScan([fixtures.SESSION], listed)
        valid = {**GOOD, "what_it_does": "Would change the rules. It applies to everyone."}
        replies = {"HB1": answer({**valid, "category": ["Business"]}), "HB2": answer(valid)}
        with mock.patch.object(fetch_bills, "legiscan", fake), \
                mock.patch.object(fetch_bills, "_call_gemini_with_retry", side_effect=lambda prompt, key, bill_id: replies[bill_id]):
            fetch_bills.sync("test", "test", pause_seconds=0)
            bills = self.bills()
            self.assertEqual(bills["HB1"]["summary_status"], "pending")  # the run went on past it
            self.assertEqual(bills["HB2"]["what_it_does"], valid["what_it_does"])
            self.assertEqual(validate_bills.validate(list(bills.values()))[0], [])

            replies["HB1"] = answer(valid)
            fetch_bills.sync("test", "test", pause_seconds=0)  # pending summaries retry without a bill change
            self.assertNotIn("summary_status", self.bills()["HB1"])
            self.assertEqual(self.bills()["HB1"]["category"], "Taxes & Economy")


if __name__ == "__main__":
    unittest.main()
