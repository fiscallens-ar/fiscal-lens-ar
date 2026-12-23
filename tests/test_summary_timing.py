"""B09. A proposal to declare an emergency does not establish its start date."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fetch_bills as fixtures  # same offline provider and isolated files
import build_bill_pages
import fetch_bills
import record_reviews
import validate_bills


TITLE = "To Create The Bring It Home Fund; And To Declare An Emergency."
SAFE = "Would establish a fund for counties. The proposal includes an emergency clause."
UNSUPPORTED = "It declares an emergency to enact the measures immediately."


def model_response(text):
    summary = {**fixtures.good_summary(TITLE, "", "SB6", ""), "what_it_does": text}
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(summary)}]}}]}


class SummaryTimingTest(fixtures.SyncTestCase):
    def test_retry_rejects_timing_preserves_the_title_then_recovers(self):
        entry = {**fixtures.master_entry("SB6", "h1"), "title": TITLE}
        fake = fixtures.FakeLegiScan([fixtures.SESSION], {"0": entry}, extra={"SB6": {"title": TITLE}})
        responses = [model_response("Would take effect immediately upon enactment."),
                     model_response(UNSUPPORTED), model_response(SAFE)]
        with mock.patch.object(fetch_bills, "legiscan", fake), \
                mock.patch.object(fetch_bills, "_call_gemini_with_retry", side_effect=responses) as model:
            for attempt in ("initial", "retry"):
                with self.subTest(attempt=attempt):
                    fetch_bills.sync("test", "test")
                    pending = self.bills()["SB6"]
                    self.assertEqual(pending["title"], TITLE)
                    self.assertEqual(pending["summary_status"], "pending")
                    self.assertEqual(pending["what_it_does"], "")
                    self.assertNotIn("immediately", build_bill_pages.page(pending))

            fetch_bills.sync("test", "test")  # pending summaries retry without a legislative change
            recovered = self.bills()["SB6"]
            self.assertEqual(recovered["what_it_does"], SAFE)
            self.assertNotIn("summary_status", recovered)
            self.assertEqual(validate_bills.validate([recovered]), ([], []))
            old = {**recovered, "what_it_does": UNSUPPORTED}
            checks = {"SB6": {"date": "2026-12-21", "fingerprint": record_reviews.reviewed_fingerprint(old)}}
            kind = record_reviews.check_of(recovered, checks["SB6"], 2284)
            self.assertIsNone(kind)  # the check was of other words: it never moves to these
            self.assertNotIn("checked", build_bill_pages.page(recovered, checks["SB6"], kind))

            self.assertFalse(fetch_bills.sync("test", "test")["changed"])
            self.assertEqual(self.bills()["SB6"], recovered)
            self.assertEqual(model.call_count, 3)
            self.assertEqual(len(fake.bill_fetches()), 1)

    def test_validation_rejects_timing_in_title_based_copy_and_warns_about_older_copy(self):
        made = {"summary_basis": "title_description", "summary_model": "gemini-3.5-flash-lite",
                "summary_prompt": "b15920ae", "summary_generated": "2026-12-22"}
        bill = {"bill_id": "SB6", "title": TITLE, "status": "Introduced", "category": "Taxes & Economy",
                "official_url": fixtures.bill_detail("SB6")["bill"]["state_link"], "what_it_does": SAFE, **made}
        for field, text, extra in [
            ("what_it_does", UNSUPPORTED, {}),
            ("what_it_does", "Would take effect immediately upon enactment.", {}),
            ("what_it_does", "It goes into effect right away.", {"summary_status": "pending"}),
            ("supporters_argue", "The measure would be effective upon approval.", {}),
            ("critics_argue", "It could IMMEDIATELY\ntake effect.", {}),
            ("plain_title", "Makes implementation start immediately", {}),
        ]:
            with self.subTest(field=field, text=text):
                errors, _ = validate_bills.validate([{**bill, **extra, field: text}])
                self.assertEqual(errors, [f"SB6: {field} makes an unsupported immediate-start claim"])

        # A summary too old to say how it was made can't be fixed by hand. The bot rewrites it, so it warns.
        older = {key: value for key, value in bill.items() if key not in made}
        errors, warnings = validate_bills.validate([{**older, "what_it_does": UNSUPPORTED}])
        self.assertEqual(errors, [])
        self.assertIn("SB6: what_it_does makes an unsupported immediate-start claim", warnings)
        # The bill's own text can state when it takes effect.
        from_text = {**bill, "summary_basis": "bill_text", "summary_text_id": 3, "what_it_does": UNSUPPORTED}
        self.assertEqual(validate_bills.validate([from_text])[0], [])

    def test_emergencies_and_unrelated_urgency_are_allowed(self):
        for text in [SAFE, "Would pay for emergency care.", "Would give counties immediate relief.",
                     "Would require employers to report emergencies immediately."]:
            with self.subTest(text=text):
                self.assertIsNone(validate_bills.unsupported_timing_field({"what_it_does": text}))


if __name__ == "__main__":
    unittest.main()
