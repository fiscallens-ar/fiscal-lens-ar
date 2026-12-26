"""A10. Every record a successful check couldn't refresh says so, and since when."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fetch_bills as fixtures  # same offline provider and isolated files
import validate_bills

SESSION = fixtures.SESSION


def entry(number, change_hash, day="2026-12-01"):
    return fixtures.master_entry(number, change_hash, day)


class MissedRecordsTest(fixtures.SyncTestCase):
    def check(self, now, listed, expected, never_fetched=0, **options):
        """One run, then each bill's (stale_since, stale_reason) and the counts every reader sees."""
        self.run_sync(fixtures.FakeLegiScan([SESSION], dict(enumerate(listed)), **options.pop("fake", {})), now=now, **options)
        bills, meta = self.bills(), self.meta_json()
        self.assertEqual({bill_id: (bill.get("stale_since"), bill.get("stale_reason")) for bill_id, bill in bills.items()},
                         expected)
        stale = sum(1 for since, _ in expected.values() if since)
        errors, warnings = validate_bills.validate(list(bills.values()))
        meta_errors, _ = validate_bills.validate_meta(meta, list(bills.values()))
        self.assertEqual((errors, meta_errors), ([], []))
        self.assertEqual((meta["stale_records"], sum("could not be refreshed" in w for w in warnings)), (stale, stale))
        self.assertEqual(meta["never_fetched"], never_fetched)
        return bills, meta

    def test_misses_keep_every_bill_and_its_age_until_recovery(self):
        fresh = (None, None)
        self.check("2027-01-05T00:00:00Z", [entry("HB1", "h1"), entry("HB2", "h2")], {"HB1": fresh, "HB2": fresh})

        # HB2 drops off the master list; HB1 is confirmed unchanged, so it isn't stale.
        t1 = "2027-01-05T06:00:00Z"
        self.check(t1, [entry("HB1", "h1")], {"HB1": fresh, "HB2": (t1, "absent")})

        # Both changed and a new HB3 is listed, but there is no budget: nothing vanishes, HB2 keeps its first time.
        t2 = "2027-01-05T12:00:00Z"
        changed = [entry("HB1", "h1b", "2027-01-05"), entry("HB2", "h2b", "2027-01-05"), entry("HB3", "h3", "2027-01-05")]
        self.check(t2, changed, {"HB1": (t2, "deferred"), "HB2": (t1, "deferred")}, never_fetched=1, max_detail_calls=0)
        self.check("2027-01-05T18:00:00Z", changed, {"HB1": (t2, "deferred"), "HB2": (t1, "deferred")},
                   never_fetched=1, max_detail_calls=0)

        # A 429 on the first request stops the rest of the run; the record says why.
        self.check("2027-01-06T00:00:00Z", changed, {"HB1": (t2, "rate_limited"), "HB2": (t1, "rate_limited")},
                   never_fetched=1, fake={"rate_limited": {"HB1"}})

        # Recovery. Summaries waiting for the model are pending AI work, not stale records.
        bills, meta = self.check("2027-01-06T06:00:00Z", changed, {"HB1": fresh, "HB2": fresh, "HB3": fresh},
                                 max_summary_calls=0)
        self.assertEqual([bills[bill_id]["change_hash"] for bill_id in ("HB1", "HB2", "HB3")], ["h1b", "h2b", "h3"])
        self.assertEqual(meta["pending_summaries"], 1)  # HB3 is new; the other two keep their summaries

        # A bill listed again with the same change_hash is confirmed by the master list alone.
        t6 = "2027-01-06T12:00:00Z"
        self.check(t6, [changed[0], changed[2]], {"HB1": fresh, "HB2": (t6, "absent"), "HB3": fresh})
        self.check("2027-01-06T18:00:00Z", changed, {"HB1": fresh, "HB2": fresh, "HB3": fresh})

    def test_counts_that_disagree_with_the_records_are_refused(self):
        bills = [{"bill_id": "HB1", "stale_since": "2027-01-05T06:00:00Z", "stale_reason": "absent"}]
        meta = {"last_checked": "2027-01-05T06:00:00Z", "last_changed": "2027-01-05T06:00:00Z", "cadence_hours": 6,
                "bill_count": 1, "stale_records": 0, "never_fetched": -1,
                "session": {"id": 2284, "name": "96th General Assembly (2027 Regular)", "year": 2027}}
        errors, _ = validate_bills.validate_meta(meta, bills)
        self.assertEqual(errors, ["meta.json: stale_records 0 does not match the 1 bills marked stale_since",
                                  "meta.json: never_fetched -1 must be a whole number of bills"])
        for record in ({"stale_reason": "absent"}, {"stale_since": "2027-01-05T06:00:00Z", "stale_reason": "lost"}):
            with self.subTest(record=record):
                errors, _ = validate_bills.validate([{**fixtures.bill_detail("HB1")["bill"], "bill_id": "HB1",
                                                      "status": "Introduced", "category": "Education", **record}])
                self.assertTrue(any("stale_reason" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
