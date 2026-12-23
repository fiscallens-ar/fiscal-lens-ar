"""A09. LegiScan's answers must be about the bill, session and revision the master list names."""
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fetch_bills as fixtures  # same offline provider and isolated files
import fetch_bills
import validate_bills

SESSION = fixtures.SESSION
CHANGED_ON = "2027-01-06"


AMENDED = ", as amended"  # a new title: a summary is due, so an accepted answer would reach the model


def master(hb1, hb2, day="2026-12-01"):
    return {"0": fixtures.master_entry("HB1", hb1, day), "1": fixtures.master_entry("HB2", hb2, day)}


def amended(listed):
    return {key: {**entry, "title": entry["title"] + AMENDED} for key, entry in listed.items()}


def answer(number, change_hash, **changes):
    """A getBill answer shaped like the fake provider's, with some fields changed."""
    payload = fixtures.bill_detail(number)
    payload["bill"].update({"bill_id": fixtures.master_entry(number, "")["bill_id"], "change_hash": change_hash,
                            "session_id": SESSION["session_id"], **changes})
    return payload


class Replying(fixtures.FakeLegiScan):
    """The fake provider, with getBill for some bills answering a canned reply instead."""

    def __init__(self, listed, replies, **options):
        super().__init__([SESSION], listed, **options)
        self.replies = replies

    def __call__(self, op, key, **params):
        payload = super().__call__(op, key, **params)
        if op == "getBill":
            number = next(m["number"] for m in self.master.values() if isinstance(m, dict) and m.get("bill_id") == params["id"])
            return self.replies.get(number, payload)
        return payload


class ProviderIdentityTest(fixtures.SyncTestCase):
    def reset(self):
        for path in (self.data, self.meta):
            path.unlink(missing_ok=True)
        shutil.rmtree(self.details, ignore_errors=True)

    def test_an_answer_about_anything_else_keeps_the_last_good_record_until_recovery(self):
        wrong_link = "https://arkleg.state.ar.us/Bills/Detail?id=hb1&ddBienniumSession=2025%2F2025R"
        title = "Title of HB1" + AMENDED
        changed = amended(master("new1", "new2", CHANGED_ON))  # a blank answer would fall back to these titles
        for case, reply in [
            ("swapped bills", answer("HB2", "new2")),
            ("another bill number", answer("HB1", "new1", bill_number="HB10", title=title)),
            ("a blank object", {"status": "OK", "bill": {}}),
            ("another session", answer("HB1", "new1", session_id=1900, title=title)),
            ("a hash changed mid-run", answer("HB1", "newer1", title=title)),
            ("a 2025 link", answer("HB1", "new1", state_link=wrong_link, title=title)),
        ]:
            with self.subTest(case=case):
                self.reset()
                self.run_sync(fixtures.FakeLegiScan([SESSION], master("old1", "old2")))
                kept, kept_details = self.bills()["HB1"], self.detail("HB1")

                summarize, asked = fixtures.summary_counter()
                fake = Replying(changed, {"HB1": reply}, extra={"HB2": {"title": "Title of HB2" + AMENDED}})
                result = self.run_sync(fake, summarize=summarize, now="2027-01-06T12:00:00Z")
                bills = self.bills()
                self.assertEqual(result["failed"], ["HB1"])
                self.assertEqual(bills["HB1"], {**kept, "stale_since": "2027-01-06T12:00:00Z", "stale_reason": "failed"})  # nothing mixed in
                self.assertEqual(self.detail("HB1"), kept_details)
                self.assertEqual([bill_id for bill_id, _ in asked], ["HB2"])  # no model call for the bad answer
                self.assertEqual((bills["HB2"]["change_hash"], bills["HB2"]["title"]), ("new2", "Title of HB2" + AMENDED))
                self.assertEqual(self.meta_json()["stale_records"], 1)
                self.assertEqual(validate_bills.validate(list(bills.values()))[0], [])

                self.run_sync(fixtures.FakeLegiScan([SESSION], changed), now="2027-01-06T18:00:00Z")
                recovered = self.bills()["HB1"]
                self.assertEqual(recovered["change_hash"], "new1")
                self.assertNotIn("stale_since", recovered)
                self.assertEqual(self.meta_json()["stale_records"], 0)

    def test_a_backfill_never_mixes_in_another_bills_facts(self):
        self.run_sync(fixtures.FakeLegiScan([SESSION], master("h1", "h2")))
        kept = self.bills()["HB1"]
        (self.details / "HB1.json").unlink()  # published before detail files existed

        summarize, asked = fixtures.summary_counter()
        result = self.run_sync(Replying(master("h1", "h2"), {"HB1": answer("HB2", "h2")}), summarize=summarize)
        self.assertEqual(self.bills()["HB1"], kept)  # the master list says it hasn't changed, so it isn't stale
        self.assertFalse((self.details / "HB1.json").exists())
        self.assertEqual((result["backfilled"], result["details_missing"], asked), (0, 1, []))

        result = self.run_sync(fixtures.FakeLegiScan([SESSION], master("h1", "h2")))
        self.assertEqual((result["backfilled"], result["details_missing"]), (1, 0))
        self.assertEqual(self.detail("HB1")["bill_id"], "HB1")

    def test_a_bad_master_list_is_refused_as_a_unit(self):
        self.run_sync(fixtures.FakeLegiScan([SESSION], master("h1", "h2")))
        before = [self.data.read_bytes(), self.meta.read_bytes(), sorted(p.read_bytes() for p in self.details.iterdir())]
        hb2 = fixtures.master_entry("HB2", "n2", CHANGED_ON)
        for case, listed in [
            ("another session", {"session": {"session_id": 1900}, **master("n1", "n2", CHANGED_ON)}),
            ("a session without an ID", {"session": {}, **master("n1", "n2", CHANGED_ON)}),
            ("a repeated bill number", {**master("n1", "n2", CHANGED_ON), "2": {**hb2, "number": "HB1", "bill_id": 1099}}),
            ("a repeated LegiScan ID", {"0": fixtures.master_entry("HB1", "n1", CHANGED_ON), "1": {**hb2, "bill_id": 1001}}),
        ]:
            with self.subTest(case=case):
                fake = fixtures.FakeLegiScan([SESSION], listed)
                summarize, asked = fixtures.summary_counter()
                for dry_run in (False, True):
                    with self.assertRaises(fetch_bills.LegiScanError):
                        self.run_sync(fake, summarize=summarize, now="2027-01-06T12:00:00Z", dry_run=dry_run)
                self.assertEqual((fake.bill_fetches(), asked), ([], []))
                self.assertEqual([self.data.read_bytes(), self.meta.read_bytes(),
                                  sorted(p.read_bytes() for p in self.details.iterdir())], before)


if __name__ == "__main__":
    unittest.main()
