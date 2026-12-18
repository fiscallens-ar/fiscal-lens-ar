"""Tests for scripts/fetch_bills.py, with LegiScan and Gemini faked out.

Run from the repository root:
    python -m unittest discover -s tests -v

No network and no API keys: every request goes to the fakes below. If the
`requests` package isn't installed, a small stand-in is used, because these
tests never send a real request.
"""
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

try:
    import requests  # noqa: F401
except ImportError:  # pragma: no cover - depends on the machine
    stub = types.ModuleType("requests")

    class RequestException(Exception):
        pass

    class Timeout(RequestException):
        pass

    class ConnectionError(RequestException):  # noqa: A001 - mirrors requests' name
        pass

    class HTTPError(RequestException):
        pass

    stub.RequestException = RequestException
    stub.Timeout = Timeout
    stub.ConnectionError = ConnectionError
    stub.HTTPError = HTTPError
    stub.get = stub.post = lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("no network in tests"))
    sys.modules["requests"] = stub

import fetch_bills  # noqa: E402

SESSION = {"session_id": 2100, "state_id": 4, "year_start": 2027, "special": 0,
           "session_name": "2027 Regular Session", "prefile": 1, "sine_die": 0}
SPECIAL = {"session_id": 2200, "state_id": 4, "year_start": 2027, "special": 1,
           "session_name": "2027 First Extraordinary Session"}


def master_entry(number, change_hash, last_action_date="2026-12-01"):
    return {"bill_id": 1000 + int("".join(c for c in number if c.isdigit())), "number": number,
            "change_hash": change_hash, "last_action_date": last_action_date,
            "title": f"Title of {number}", "description": f"An act about {number}."}


def bill_detail(number, status=1):
    return {"status": "OK", "bill": {
        "bill_number": number, "title": f"Title of {number}", "description": f"An act about {number}.",
        "status": status, "sponsors": [{"name": "A Sponsor"}],
        "state_link": f"https://arkleg.state.ar.us/Bills/Detail?id={number.lower()}&ddBienniumSession=2027%2F2027R",
    }}


class FakeLegiScan:
    """Answers fetch_bills.legiscan(op, key, **params) from canned data."""

    def __init__(self, sessions, master, failing=(), rate_limited=()):
        self.sessions, self.master = sessions, master
        self.failing, self.rate_limited = set(failing), set(rate_limited)
        self.calls = []

    def __call__(self, op, key, **params):
        self.calls.append((op, params))
        if op == "getSessionList":
            return {"status": "OK", "sessions": self.sessions}
        if op == "getMasterList":
            if isinstance(self.master, Exception):
                raise self.master
            return {"status": "OK", "masterlist": self.master}
        if op == "getBill":
            number = next(m["number"] for m in self.master.values() if m.get("bill_id") == params["id"])
            if number in self.rate_limited:
                raise fetch_bills.LegiScanError("LegiScan getBill failed after 3 attempts (HTTP 429)", rate_limited=True)
            if number in self.failing:
                raise fetch_bills.LegiScanError("LegiScan getBill failed after 3 attempts (Timeout)")
            return bill_detail(number)
        raise AssertionError(op)

    def bill_fetches(self):
        return [params["id"] for op, params in self.calls if op == "getBill"]


def good_summary(title, description, bill_id, key, excerpt=""):
    return {"category": "Education", "what_it_does": f"Would change {bill_id}. It does a thing.",
            "supporters_argue": "Some support it.", "critics_argue": "Some oppose it."}


class SyncTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = Path(self.tmp.name)
        self.data, self.meta = folder / "bills.json", folder / "meta.json"
        for name, value in (("DATA_PATH", self.data), ("META_PATH", self.meta)):
            patcher = mock.patch.object(fetch_bills, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        sleeper = mock.patch.object(fetch_bills.time, "sleep", lambda seconds: None)
        sleeper.start()
        self.addCleanup(sleeper.stop)

    def run_sync(self, fake, summarize=good_summary, now="2027-01-05T12:00:00Z", **options):
        with mock.patch.object(fetch_bills, "legiscan", fake), \
                mock.patch.object(fetch_bills, "make_llm_summary", side_effect=summarize):
            return fetch_bills.sync("legiscan-key", "llm-key", now=now, pause_seconds=0, **options)

    def bills(self):
        return {b["bill_id"]: b for b in json.loads(self.data.read_text(encoding="utf-8"))}

    def meta_json(self):
        return json.loads(self.meta.read_text(encoding="utf-8"))


class SessionSelectionTest(unittest.TestCase):
    """Roadmap A01."""

    def test_a_special_session_listed_first_is_skipped(self):
        self.assertEqual(fetch_bills.select_regular_session([SPECIAL, SESSION])["session_id"], 2100)

    def test_a_session_named_extraordinary_is_skipped_even_without_the_flag(self):
        unflagged = dict(SPECIAL, special=0)
        self.assertEqual(fetch_bills.select_regular_session([unflagged, SESSION])["session_id"], 2100)

    def test_other_years_and_states_are_ignored(self):
        self.assertIsNone(fetch_bills.select_regular_session([dict(SESSION, year_start=2025), dict(SESSION, state_id=5)]))

    def test_two_regular_candidates_stop_the_run(self):
        with self.assertRaises(fetch_bills.SessionError):
            fetch_bills.select_regular_session([SESSION, dict(SESSION, session_id=2101)])


class AmbiguousSessionSyncTest(SyncTestCase):
    def test_an_ambiguous_session_leaves_the_published_files_alone(self):
        self.data.write_text("[]\n", encoding="utf-8")
        fake = FakeLegiScan([SESSION, dict(SESSION, session_id=2101)], {})
        with self.assertRaises(fetch_bills.SessionError):
            self.run_sync(fake)
        self.assertEqual(self.data.read_text(encoding="utf-8"), "[]\n")
        self.assertFalse(self.meta.exists())


class StatusTest(unittest.TestCase):
    """Roadmap C04."""

    def test_known_codes_map_to_names(self):
        self.assertEqual(fetch_bills.map_status(1), ("Introduced", None))
        self.assertEqual(fetch_bills.map_status("4"), ("Passed", None))

    def test_missing_and_new_codes_are_unconfirmed_not_introduced(self):
        self.assertEqual(fetch_bills.map_status(None), ("Unconfirmed", "missing"))
        self.assertEqual(fetch_bills.map_status(0), ("Unconfirmed", "0"))
        self.assertEqual(fetch_bills.map_status(9), ("Unconfirmed", "9"))


class FiscalGuessTest(unittest.TestCase):
    """Roadmap D01."""

    def test_the_model_is_not_asked_for_a_fiscal_note(self):
        prompt = fetch_bills._build_summary_prompt("HB1", "A title", "A description", "")
        self.assertNotIn("fiscal_note", prompt)
        self.assertNotIn("No fiscal note filed", prompt)
        self.assertNotIn("fiscal_note", fetch_bills.SUMMARY_KEYS)

    def test_old_fiscal_placeholders_are_dropped(self):
        record = fetch_bills.migrate_record({"bill_id": "HB1", "fiscal_note": "No fiscal note filed"})
        self.assertNotIn("fiscal_note", record)


class PendingSummaryTest(SyncTestCase):
    """Roadmap A04: one failed summary among three bills."""

    def test_a_failed_summary_is_published_as_pending_and_retried_without_a_bill_change(self):
        master = {str(i): master_entry(n, f"hash-{n}") for i, n in enumerate(["HB1", "HB2", "HB3"])}
        fake = FakeLegiScan([SESSION], master)

        def flaky(title, description, bill_id, key, excerpt=""):
            return None if bill_id == "HB2" else good_summary(title, description, bill_id, key)

        self.run_sync(fake, summarize=flaky)
        bills = self.bills()
        self.assertEqual(set(bills), {"HB1", "HB2", "HB3"})
        for ok_id in ("HB1", "HB3"):
            self.assertNotIn("summary_status", bills[ok_id])
            self.assertTrue(bills[ok_id]["what_it_does"].startswith("Would change"))
        pending = bills["HB2"]
        self.assertEqual(pending["summary_status"], "pending")
        self.assertEqual(pending["what_it_does"], "")
        self.assertEqual(pending["category"], "Uncategorized")
        self.assertTrue(pending["official_url"].startswith("https://arkleg.state.ar.us/"))
        self.assertNotIn("Supporters emphasize", json.dumps(bills))

        # Next run: nothing changed upstream, the model works again.
        fake2 = FakeLegiScan([SESSION], master)
        self.run_sync(fake2, now="2027-01-05T18:00:00Z")
        filled = self.bills()["HB2"]
        self.assertNotIn("summary_status", filled)
        self.assertTrue(filled["what_it_does"].startswith("Would change HB2"))
        self.assertEqual(filled["category"], "Education")
        self.assertEqual(fake2.bill_fetches(), [], "retrying a summary must not spend LegiScan calls")


class CheckClockTest(SyncTestCase):
    """Roadmap A08."""

    def test_a_no_change_run_advances_last_checked_but_not_last_changed(self):
        master = {"0": master_entry("HB1", "h1")}
        self.run_sync(FakeLegiScan([SESSION], master), now="2027-01-05T12:00:00Z")
        before = self.data.read_bytes()
        self.run_sync(FakeLegiScan([SESSION], master), now="2027-01-05T18:00:00Z")
        meta = self.meta_json()
        self.assertEqual(meta["last_checked"], "2027-01-05T18:00:00Z")
        self.assertEqual(meta["last_changed"], "2027-01-05T12:00:00Z")
        self.assertEqual(self.data.read_bytes(), before, "no bill changed, so bills.json must be byte-identical")
        self.assertEqual(meta["session"]["id"], 2100)

    def test_a_failed_run_leaves_the_clock_and_the_data_alone(self):
        master = {"0": master_entry("HB1", "h1")}
        self.run_sync(FakeLegiScan([SESSION], master), now="2027-01-05T12:00:00Z")
        data_before, meta_before = self.data.read_bytes(), self.meta.read_bytes()
        broken = FakeLegiScan([SESSION], fetch_bills.LegiScanError("LegiScan getMasterList failed after 3 attempts (HTTP 503)"))
        with self.assertRaises(fetch_bills.LegiScanError):
            self.run_sync(broken, now="2027-01-05T18:00:00Z")
        self.assertEqual(self.data.read_bytes(), data_before)
        self.assertEqual(self.meta.read_bytes(), meta_before)

    def test_an_empty_or_invalid_master_list_cannot_overwrite_the_snapshot(self):
        master = {"0": master_entry("HB1", "h1")}
        self.run_sync(FakeLegiScan([SESSION], master))
        data_before, meta_before = self.data.read_bytes(), self.meta.read_bytes()
        result = self.run_sync(FakeLegiScan([SESSION], {"session": {"session_id": 2100}}), now="2027-01-06T00:00:00Z")
        self.assertFalse(result["written"])
        self.assertEqual((self.data.read_bytes(), self.meta.read_bytes()), (data_before, meta_before))
        fake = FakeLegiScan([SESSION], {})
        fake.master = ["not", "a", "dict"]
        with self.assertRaises(fetch_bills.LegiScanError):
            self.run_sync(fake, now="2027-01-06T06:00:00Z")
        self.assertEqual((self.data.read_bytes(), self.meta.read_bytes()), (data_before, meta_before))


class IsolationAndBudgetTest(SyncTestCase):
    """Roadmap L01, plus the per-run LegiScan budget."""

    def seed(self):
        master = {"0": master_entry("HB1", "old1"), "1": master_entry("HB2", "old2")}
        self.run_sync(FakeLegiScan([SESSION], master), now="2027-01-05T12:00:00Z")
        return {"0": master_entry("HB1", "new1", "2027-01-06"), "1": master_entry("HB2", "new2", "2027-01-06")}

    def test_a_timeout_keeps_the_prior_record_marked_stale_and_lets_others_through(self):
        changed = self.seed()
        result = self.run_sync(FakeLegiScan([SESSION], changed, failing={"HB1"}), now="2027-01-06T12:00:00Z")
        bills = self.bills()
        self.assertEqual(result["failed"], ["HB1"])
        self.assertEqual(bills["HB1"]["change_hash"], "old1", "the old hash makes the next run retry it")
        self.assertEqual(bills["HB1"]["stale_since"], "2027-01-06T12:00:00Z")
        self.assertEqual(bills["HB2"]["change_hash"], "new2")
        self.assertNotIn("stale_since", bills["HB2"])

        self.run_sync(FakeLegiScan([SESSION], changed), now="2027-01-06T18:00:00Z")
        self.assertNotIn("stale_since", self.bills()["HB1"], "a later success clears the stale mark")

    def test_rate_limiting_stops_further_detail_calls_for_the_run(self):
        changed = self.seed()
        fake = FakeLegiScan([SESSION], changed, rate_limited={"HB1"})
        result = self.run_sync(fake, now="2027-01-06T12:00:00Z")
        self.assertTrue(result["rate_limited"])
        self.assertEqual(len(fake.bill_fetches()), 1, "after a 429, no more getBill calls this run")
        self.assertEqual(self.bills()["HB2"]["change_hash"], "old2")
        self.assertEqual(result["deferred"], ["HB2"])

    def test_the_budget_defers_extra_bills_to_the_next_run(self):
        changed = self.seed()
        fake = FakeLegiScan([SESSION], changed)
        result = self.run_sync(fake, now="2027-01-06T12:00:00Z", max_detail_calls=1)
        self.assertEqual(len(fake.bill_fetches()), 1)
        self.assertEqual(result["deferred"], ["HB2"])
        self.assertEqual(self.bills()["HB2"]["change_hash"], "old2")
        self.assertEqual(self.meta_json()["deferred_to_next_run"], 1)


class LatestActionTest(SyncTestCase):
    """Roadmap C01: the official wording of the latest action, and where it happened."""

    REFERRAL = "Read first time, rules suspended, read second time, referred to REVENUE &amp; TAXATION- HOUSE"
    REFERRAL_CLEAN = "Read first time, rules suspended, read second time, referred to REVENUE & TAXATION- HOUSE"

    def with_history(self, fake, history):
        def answer(op, key, **params):
            payload = fake(op, key, **params)
            if op == "getBill":
                payload["bill"]["history"] = history
            return payload
        answer.bill_fetches = fake.bill_fetches
        return answer

    def test_the_action_and_its_chamber_are_kept_when_the_history_agrees(self):
        master = {"0": dict(master_entry("HB1", "h1"), last_action=self.REFERRAL)}
        history = [
            {"date": "2026-12-01", "action": "Filed", "chamber": "H"},
            {"date": "2026-12-01", "action": self.REFERRAL, "chamber": "H"},
        ]
        self.run_sync(self.with_history(FakeLegiScan([SESSION], master), history))
        record = self.bills()["HB1"]
        self.assertEqual(record["last_action"], self.REFERRAL_CLEAN)
        self.assertEqual(record["last_action_chamber"], "House")

    def test_no_chamber_is_guessed_when_the_history_disagrees(self):
        master = {"0": dict(master_entry("SB2", "h1"), last_action="Filed")}
        history = [{"date": "2026-11-30", "action": "Filed", "chamber": "S"}]  # another day
        self.run_sync(self.with_history(FakeLegiScan([SESSION], master), history))
        record = self.bills()["SB2"]
        self.assertEqual(record["last_action"], "Filed")
        self.assertNotIn("last_action_chamber", record)

    def test_older_records_get_the_wording_without_spending_a_request(self):
        master = {"0": master_entry("HB1", "h1")}
        self.run_sync(FakeLegiScan([SESSION], master), now="2027-01-05T12:00:00Z")
        self.assertNotIn("last_action", self.bills()["HB1"])
        with_action = {"0": dict(master_entry("HB1", "h1"), last_action="  Filed\n")}
        fake = FakeLegiScan([SESSION], with_action)
        self.run_sync(fake, now="2027-01-05T18:00:00Z")
        record = self.bills()["HB1"]
        self.assertEqual(record["last_action"], "Filed")
        self.assertEqual(fake.bill_fetches(), [], "filling in the wording must not spend LegiScan calls")

    def test_a_record_that_could_not_be_refreshed_keeps_its_old_action(self):
        master = {"0": dict(master_entry("HB1", "h1"), last_action="Filed")}
        self.run_sync(FakeLegiScan([SESSION], master), now="2027-01-05T12:00:00Z")
        moved = {"0": dict(master_entry("HB1", "h2", "2027-01-12"), last_action=self.REFERRAL)}
        self.run_sync(FakeLegiScan([SESSION], moved, failing={"HB1"}), now="2027-01-12T12:00:00Z")
        record = self.bills()["HB1"]
        self.assertEqual((record["last_action"], record["last_action_date"]), ("Filed", "2026-12-01"),
                         "the wording and the date must describe the same action")

    def test_wording_is_tidied_but_never_reworded(self):
        self.assertEqual(fetch_bills.clean_action("  Do  Pass &amp;\n amended "), "Do Pass & amended")
        self.assertEqual(len(fetch_bills.clean_action("x" * 500)), fetch_bills.ACTION_MAX_LENGTH)
        self.assertEqual(fetch_bills.clean_action(None), "")


class LegiScanRequestTest(unittest.TestCase):
    def test_errors_never_include_the_api_key(self):
        secret = "SECRET-KEY-123"

        def broken_get(url, params=None, timeout=None):
            raise fetch_bills.requests.ConnectionError(f"failed for url: {url}?key={params['key']}&op={params['op']}")

        with mock.patch.object(fetch_bills.requests, "get", broken_get), \
                mock.patch.object(fetch_bills.time, "sleep", lambda seconds: None):
            with self.assertRaises(fetch_bills.LegiScanError) as caught:
                fetch_bills.legiscan("getBill", secret, id=1)
        self.assertNotIn(secret, str(caught.exception))

    def test_a_server_error_is_retried_then_reported(self):
        responses = [types.SimpleNamespace(status_code=503), types.SimpleNamespace(status_code=503),
                     types.SimpleNamespace(status_code=200, json=lambda: {"status": "OK", "bill": {}})]
        with mock.patch.object(fetch_bills.requests, "get", lambda *a, **k: responses.pop(0)), \
                mock.patch.object(fetch_bills.time, "sleep", lambda seconds: None):
            self.assertEqual(fetch_bills.legiscan("getBill", "k", id=1)["status"], "OK")

    def test_repeated_429_is_flagged_as_rate_limited(self):
        with mock.patch.object(fetch_bills.requests, "get", lambda *a, **k: types.SimpleNamespace(status_code=429)), \
                mock.patch.object(fetch_bills.time, "sleep", lambda seconds: None):
            with self.assertRaises(fetch_bills.LegiScanError) as caught:
                fetch_bills.legiscan("getBill", "k", id=1)
        self.assertTrue(caught.exception.rate_limited)


class UnconfirmedStatusSyncTest(SyncTestCase):
    def test_an_unknown_upstream_status_is_published_as_unconfirmed_with_the_raw_value(self):
        master = {"0": master_entry("HB1", "h1")}
        fake = FakeLegiScan([SESSION], master)
        original = fake.__call__

        def with_odd_status(op, key, **params):
            payload = original(op, key, **params)
            if op == "getBill":
                payload["bill"]["status"] = 0
            return payload

        self.run_sync(with_odd_status)
        record = self.bills()["HB1"]
        self.assertEqual((record["status"], record["status_raw"]), ("Unconfirmed", "0"))


if __name__ == "__main__":
    unittest.main()
