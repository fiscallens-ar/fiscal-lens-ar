"""Tests for scripts/fetch_bills.py, with LegiScan and Gemini faked out.

Run from the repository root:
    python -m unittest discover -s tests -v

No network and no API keys: every request goes to the fakes below. If the
`requests` package isn't installed, a small stand-in is used, because these
tests never send a real request.
"""
import base64
import copy
import hashlib
import itertools
import json
import random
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
import validate_bills  # noqa: E402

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

    def __init__(self, sessions, master, failing=(), rate_limited=(), extra=None):
        self.sessions, self.master = sessions, master
        self.failing, self.rate_limited = set(failing), set(rate_limited)
        self.extra = extra or {}  # bill number -> fields added to (or replacing) its getBill answer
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
            entry = next(m for m in self.master.values() if isinstance(m, dict) and m.get("bill_id") == params["id"])
            number = entry["number"]
            if number in self.rate_limited:
                raise fetch_bills.LegiScanError("LegiScan getBill failed after 3 attempts (HTTP 429)", rate_limited=True)
            if number in self.failing:
                raise fetch_bills.LegiScanError("LegiScan getBill failed after 3 attempts (Timeout)")
            payload = bill_detail(number)
            # LegiScan's answer names the bill, its session and its revision, as the master list does.
            payload["bill"].update(bill_id=entry["bill_id"], change_hash=entry.get("change_hash"),
                                   session_id=SESSION["session_id"])
            payload["bill"].update(copy.deepcopy(self.extra.get(number, {})))
            return payload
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
        self.data, self.meta, self.details = folder / "bills.json", folder / "meta.json", folder / "details"
        for name, value in (("DATA_PATH", self.data), ("META_PATH", self.meta), ("DETAILS_DIR", self.details)):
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

    def detail(self, bill_id):
        return json.loads((self.details / f"{bill_id}.json").read_text(encoding="utf-8"))


class ProvenanceTest(SyncTestCase):
    """Roadmap A05: how each summary was made travels with it."""

    def test_a_fresh_summary_records_its_input_model_prompt_and_day(self):
        self.run_sync(FakeLegiScan([SESSION], {"0": master_entry("HB1", "h1")}))
        record = self.bills()["HB1"]
        self.assertEqual({key: record.get(key) for key in fetch_bills.PROVENANCE_KEYS}, {
            "summary_basis": "title_description", "summary_text_id": None, "summary_reader": None,  # no text was tried
            "summary_model": "gemini-3.5-flash-lite",
            "summary_prompt": fetch_bills.PROMPT_REVISION, "summary_generated": "2027-01-05"})

    def test_a_reused_summary_keeps_the_day_it_was_written(self):
        self.run_sync(FakeLegiScan([SESSION], {"0": master_entry("HB1", "h1")}))
        self.run_sync(FakeLegiScan([SESSION], {"0": master_entry("HB1", "h2")}), now="2027-01-09T12:00:00Z")
        self.assertEqual(self.bills()["HB1"]["summary_generated"], "2027-01-05")

    def test_a_pending_update_keeps_the_provenance_of_the_summary_still_shown(self):
        self.run_sync(FakeLegiScan([SESSION], {"0": master_entry("HB1", "h1")}))
        changed = FakeLegiScan([SESSION], {"0": master_entry("HB1", "h2")}, extra={"HB1": {"description": "A new description."}})
        self.run_sync(changed, summarize=lambda *args, **kwargs: None, now="2027-01-09T12:00:00Z")
        record = self.bills()["HB1"]
        self.assertEqual((record["summary_status"], record["summary_generated"], record["summary_basis"]),
                         ("pending", "2027-01-05", "title_description"))

    def test_a_summary_from_the_text_names_the_version_read(self):
        made = fetch_bills.summary_provenance("Section 1. The law is amended.", 4321, "2027-01-05T12:00:00Z")
        self.assertEqual((made["summary_basis"], made["summary_text_id"]), ("bill_text", 4321))
        self.assertNotIn("summary_text_id", fetch_bills.summary_provenance("", 4321, "2027-01-05T12:00:00Z"))

    def test_an_older_summary_is_never_given_a_made_up_provenance(self):
        legacy = {"what_it_does": "Would do a thing.", "supporters_argue": "Yes.", "critics_argue": "No.", "summary_input_hash": "abc"}
        self.assertFalse(set(fetch_bills.reusable_summary(legacy, "abc")) & set(fetch_bills.PROVENANCE_KEYS))
        pending = fetch_bills.apply_summary({"bill_id": "HB1", "summary_basis": "bill_text"}, None, legacy)
        self.assertFalse(set(pending) & set(fetch_bills.PROVENANCE_KEYS))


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
        for malformed in (4.9, 4.0, True, "4.9", "4a", "-4"):  # roadmap C09: never truncated or coerced into a status
            self.assertEqual(fetch_bills.map_status(malformed), ("Unconfirmed", str(malformed)))
        self.assertEqual(fetch_bills.map_status(" 4 "), ("Passed", None))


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

    def test_an_act_number_is_kept_from_the_history(self):
        """Roadmap C08."""
        notice = "Notification that HB1 is now Act 12"
        master = {"0": dict(master_entry("HB1", "h1"), last_action=notice)}
        history = [{"date": "2027-02-01", "action": "Filed", "chamber": "H"}, {"date": "2027-03-01", "action": notice, "chamber": "H"}]
        self.run_sync(self.with_history(FakeLegiScan([SESSION], master), history))
        self.assertEqual(self.bills()["HB1"]["act_number"], 12)

    def test_no_act_number_without_the_notice(self):
        master = {"0": dict(master_entry("SB2", "h1"), last_action="Filed")}
        history = [{"date": "2026-11-30", "action": "Filed", "chamber": "S"}, {"date": "2026-12-01", "action": "To amend Act 5 of 2025", "chamber": "S"}]
        self.run_sync(self.with_history(FakeLegiScan([SESSION], master), history))
        self.assertNotIn("act_number", self.bills()["SB2"])
        for odd in ({"history": {"0": "x"}}, {"history": [None, {"action": "SB2 is now Act 0"}]}, {}):
            self.assertIsNone(fetch_bills.act_number("SB2", odd))

    def test_an_act_number_needs_notices_naming_this_whole_measure_that_agree(self):
        """Roadmap C09: in any order, never from a notice about HB10, a notice naming no measure or two disagreeing."""
        def act(bill_id, *actions):
            history = [{"date": f"2027-03-0{i + 1}", "action": action} for i, action in enumerate(actions)]
            return {fetch_bills.act_number(bill_id, {"history": list(order)}) for order in itertools.permutations(history)}
        self.assertEqual(act("HB1", "Notification that HB10 is now Act 5"), {None}, "HB10's act isn't HB1's")
        self.assertEqual(act("HB10", "Notification that HB10 is now Act 5"), {5})
        self.assertEqual(act("HB1", "Notification that HB2 is now Act 7", "Notification that HB1 is now Act 5", "Notification that HB1 is now Act 5"), {5})
        self.assertEqual(act("HB1", "Notification that HB1 is now Act 5", "Notification that HB1 is now Act 6"), {None})
        self.assertEqual(act("HB1", "This bill is now Act 5"), {None}, "a notice naming no measure stays in the raw history")
        self.assertEqual(act("HJR1001", "Notification that HJR 1001 is now Act 3"), {3})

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


HOUSE_REFERRAL = "Read first time, rules suspended, read second time, referred to JUDICIARY COMMITTEE- HOUSE"
SENATE_REFERRAL = "Read first time, rules suspended, read second time, referred to JUDICIARY COMMITTEE - SENATE"

# A bill that passed the House and was sent to a Senate committee, shaped like
# LegiScan's getBill answer: two referrals, same-day events, two members with the
# same name, a vote, and links of every kind (some the site must never show).
MOVING_BILL = {
    "pending_committee_id": 2140,
    "committee": {"committee_id": 2140, "chamber": "S", "chamber_id": 2, "name": "Judiciary"},
    "referrals": [
        {"date": "2027-01-12", "committee_id": 2121, "chamber": "H", "chamber_id": 1, "name": "Judiciary"},
        {"date": "2027-02-03", "committee_id": 2140, "chamber": "S", "chamber_id": 2, "name": "Judiciary"},
    ],
    "history": [
        {"date": "2027-01-12", "action": "Filed", "chamber": "H", "chamber_id": 1, "importance": 1},
        {"date": "2027-01-12", "action": HOUSE_REFERRAL, "chamber": "H", "chamber_id": 1, "importance": 0},
        {"date": "2027-02-02", "action": "Read the third time and passed and ordered transmitted to the Senate.", "chamber": "H"},
        {"date": "2027-02-03", "action": "Received from the House.", "chamber": "S"},
        {"date": "2027-02-03", "action": SENATE_REFERRAL, "chamber": "S"},
    ],
    "sponsors": [
        {"people_id": 101, "name": "Jamie Smith", "party": "R", "role": "Rep", "district": "HD-012",
         "sponsor_type_id": 1, "sponsor_order": 1, "committee_sponsor": 0},
        {"people_id": 202, "name": "Jamie Smith", "party": "D", "role": "Sen", "district": "SD-030",
         "sponsor_type_id": 2, "sponsor_order": 2, "committee_sponsor": 0},
        {"people_id": 303, "name": "Joint Budget Committee", "party": "", "role": "", "district": "",
         "sponsor_type_id": 2, "sponsor_order": 3, "committee_sponsor": 1},
    ],
    "texts": [{"doc_id": 1, "date": "2027-01-12", "type": "Introduced", "url": "https://legiscan.com/AR/text/HB1/id/1",
               "state_link": "http://arkleg.state.ar.us/Bills/FTPDocument?path=%2FBills%2F2027R%2FPublic%2FHB1.pdf"}],
    "votes": [{"roll_call_id": 9, "date": "2027-02-02", "desc": "Third Reading", "yea": 90, "nay": 5, "nv": 3,
               "absent": 2, "total": 100, "passed": 1, "chamber": "H",
               "state_link": "https://arkleg.state.ar.us/Bills/Votes?id=HB1&rcs=9", "url": "https://legiscan.com/AR/rollcall/HB1/id/9"}],
    "amendments": [{"amendment_id": 5, "adopted": 0, "chamber": "H", "date": "2027-01-30", "title": "House Amendment No. 1",
                    "description": "", "state_link": "javascript:alert(1)", "url": "https://evil.example/a"}],
    "supplements": [{"supplement_id": 7, "date": "0000-00-00", "type": "Fiscal Note", "title": "Fiscal Impact Statement",
                     "state_link": "https://arkleg.state.ar.us/Bills/FTPDocument?path=%2FBills%2F2027R%2FFiscal%2FHB1.pdf"}],
}


def summary_counter():
    """A fake model that counts how often it is asked."""
    calls = []

    def summarize(title, description, bill_id, key, excerpt=""):
        calls.append((bill_id, title))
        return good_summary(title, description, bill_id, key)
    return summarize, calls


class BillDetailsTest(SyncTestCase):
    """Roadmaps C03, G01 and H02: what getBill already says is kept, checked and published."""

    def run_moving_bill(self):
        master = {"0": dict(master_entry("HB1", "h-moving", "2027-02-03"), last_action=SENATE_REFERRAL)}
        self.run_sync(FakeLegiScan([SESSION], master, extra={"HB1": MOVING_BILL}))
        return self.bills()["HB1"], self.detail("HB1")

    def test_the_short_facts_go_in_the_list_and_the_rest_in_a_detail_file(self):
        record, detail = self.run_moving_bill()
        self.assertEqual(record["committee"], {"id": 2140, "name": "Judiciary", "chamber": "Senate"})
        self.assertEqual([(ref.get("id"), ref["type"]) for ref in record["sponsor_refs"]],
                         [(101, "primary"), (202, "cosponsor"), (303, "cosponsor")])
        self.assertEqual(record["sponsors"], ["Jamie Smith", "Jamie Smith", "Joint Budget Committee"])
        self.assertEqual(record["sponsor_refs"][2], {"id": 303, "name": "Joint Budget Committee", "type": "cosponsor", "committee": True})
        self.assertEqual((detail["version"], detail["bill_id"], detail["change_hash"]), (3, "HB1", "h-moving"))
        self.assertEqual(detail["omitted"], {}, "nothing left out of a short record")
        self.assertEqual(detail["fetched"], "2027-01-05T12:00:00Z")
        self.assertNotIn("history", record, "the full history stays out of bills.json")

    def test_a_bill_moving_between_chambers_keeps_both_referrals_and_same_day_order(self):
        record, detail = self.run_moving_bill()
        self.assertEqual([(e["date"], e.get("chamber"), e["action"]) for e in detail["history"]], [
            ("2027-01-12", "House", "Filed"),
            ("2027-01-12", "House", HOUSE_REFERRAL),
            ("2027-02-02", "House", "Read the third time and passed and ordered transmitted to the Senate."),
            ("2027-02-03", "Senate", "Received from the House."),
            ("2027-02-03", "Senate", SENATE_REFERRAL),
        ])
        self.assertEqual([(r["chamber"], r["name"]) for r in detail["referrals"]], [("House", "Judiciary"), ("Senate", "Judiciary")])
        latest = detail["history"][-1]
        self.assertEqual((latest["date"], latest["action"], latest["chamber"]),
                         (record["last_action_date"], record["last_action"], record["last_action_chamber"]),
                         "the latest entry agrees with the card")

    def test_only_official_links_are_kept_and_votes_keep_their_own_result(self):
        _, detail = self.run_moving_bill()
        self.assertEqual(detail["texts"], [{"date": "2027-01-12", "type": "Introduced", "doc_id": 1,
                                            "url": "https://arkleg.state.ar.us/Bills/FTPDocument?path=%2FBills%2F2027R%2FPublic%2FHB1.pdf"}])
        self.assertEqual(detail["amendments"], [{"date": "2027-01-30", "title": "House Amendment No. 1", "chamber": "House", "adopted": False, "id": 5}],
                         "a javascript: link and another site's link are both dropped")
        self.assertEqual(detail["votes"], [{"date": "2027-02-02", "description": "Third Reading", "chamber": "House", "yea": 90, "nay": 5,
                                            "not_voting": 3, "absent": 2, "total": 100, "passed": True,
                                            "url": "https://arkleg.state.ar.us/Bills/Votes?id=HB1&rcs=9", "id": 9}])
        self.assertEqual(detail["supplements"][0].get("date"), None, "an impossible date (0000-00-00) is left out")
        self.assertEqual(detail["supplements"][0]["type"], "Fiscal Note")
        self.assertEqual(detail["supplements"][0]["id"], 7, "LegiScan's own ID for each row is kept (C11)")

    def test_what_the_sync_writes_passes_the_publishing_check(self):
        self.run_moving_bill()
        bills = json.loads(self.data.read_text(encoding="utf-8"))
        details, load_errors = validate_bills.load_details(self.details)
        self.assertEqual(validate_bills.validate(bills)[0], [])
        self.assertEqual(load_errors + validate_bills.validate_details(details, bills)[0], [])
        self.assertEqual(validate_bills.validate_details(details, bills)[1], [])
        self.assertEqual(validate_bills.validate_meta(self.meta_json(), bills)[0], [])
        self.assertEqual(self.meta_json()["details_missing"], 0)

    def test_a_record_that_could_not_be_refreshed_keeps_its_details_in_step(self):
        self.run_moving_bill()
        moved = {"0": dict(master_entry("HB1", "h-later", "2027-02-10"), last_action="Do pass")}
        self.run_sync(FakeLegiScan([SESSION], moved, failing={"HB1"}), now="2027-02-10T12:00:00Z")
        self.assertEqual((self.bills()["HB1"]["change_hash"], self.detail("HB1")["change_hash"]), ("h-moving", "h-moving"))


class LatestTextTest(unittest.TestCase):
    """Roadmap A02: the latest official text comes from its date and ID, never its place in the list."""

    TEXTS = [
        {"doc_id": 11, "date": "2027-01-12", "type": "Introduced", "text_hash": "a" * 32},
        {"doc_id": 25, "date": "2027-02-01", "type": "Amended", "text_hash": "b" * 32},
        {"doc_id": 31, "date": "2027-02-01", "type": "Engrossed", "text_hash": "c" * 32},
        {"doc_id": 18, "date": "2027-01-20", "type": "Amended", "text_hash": "d" * 32},
    ]

    def test_only_a_later_date_puts_one_version_after_another(self):
        """Roadmap A12: LegiScan doesn't promise its document IDs run in order, so they prove nothing on their own."""
        for order in itertools.permutations(self.TEXTS):
            self.assertIsNone(fetch_bills.latest_text(list(order)), "two versions dated Feb 1: no evidence which is later")
        enrolled = {"doc_id": 7, "date": "2027-02-03", "type": "Enrolled", "text_hash": "e" * 32}
        for order in itertools.permutations([*self.TEXTS, enrolled]):
            self.assertEqual(fetch_bills.latest_text(list(order)), enrolled, "a later date is the evidence, even with a lower ID")

    def test_conflicting_metadata_names_no_latest_text(self):
        undated = [*self.TEXTS, {"doc_id": 40, "type": "Enrolled"}]
        tie_without_id = [self.TEXTS[0], {"date": "2027-01-12", "type": "Amended"}]
        one_id_two_documents = [*self.TEXTS, {"doc_id": 11, "date": "2027-03-01", "type": "Enrolled"}]
        for texts in (undated, tie_without_id, one_id_two_documents, []):
            self.assertIsNone(fetch_bills.latest_text(texts), texts)
        self.assertEqual(fetch_bills.latest_text([self.TEXTS[0], self.TEXTS[0]]), self.TEXTS[0], "an identical duplicate counts once")
        self.assertEqual(fetch_bills.latest_text([{"date": "2027-01-12", "type": "Draft"}])["type"], "Draft",
                         "a single version needs no ID")

    def test_every_listed_version_counts_before_one_is_named_the_latest(self):
        """Roadmap A12: chosen from all of LegiScan's list, never the 60 a details file keeps or only the labeled ones."""
        def listing(*extra):
            sixty = [{"doc_id": 100 + day, "date": f"2027-{1 + day // 28:02d}-{1 + day % 28:02d}", "type": "Amended",
                      "text_hash": f"{day:032x}"} for day in range(60)]
            return [*sixty, *extra]
        newest = listing()[-1]
        unlabeled = {"doc_id": 900, "date": "2027-04-01", "text_hash": "f" * 32}
        cases = {
            "an undated 61st version": (listing({"doc_id": 901, "type": "Enrolled"}), None),
            "a newest version without a type": (listing(unlabeled), unlabeled),
            "identical duplicates of the newest": (listing(newest, newest), newest),
            "different versions on the newest day": (listing({**newest, "doc_id": 902, "text_hash": "a" * 32}), None),
        }
        for name, (texts, expected) in cases.items():
            for seed in range(6):
                shuffled = copy.deepcopy(texts)
                random.Random(seed).shuffle(shuffled)
                with self.subTest(name, seed=seed):
                    details = fetch_bills.bill_details("HB1", {"texts": shuffled}, "h", "2027-04-02T00:00:00Z")
                    self.assertEqual(details["latest_text"], expected)
                    self.assertEqual(len(details["texts"]), 60, "the file still keeps the newest 60")
                    self.assertEqual(validate_bills.detail_entry_problems("texts", details["texts"][-1]), [])

    def test_details_keep_each_versions_id_and_fingerprint(self):
        bill = {"texts": [
            {"doc_id": 31, "date": "2027-02-01", "type": "Engrossed", "text_hash": "C" * 32},
            {"doc_id": 11, "date": "2027-01-12", "type": "Introduced", "text_hash": "not-a-hash"},
        ]}
        details = fetch_bills.bill_details("HB1", bill, "h", "2027-02-02T00:00:00Z")
        self.assertEqual([(text["doc_id"], text.get("text_hash")) for text in details["texts"]], [(11, None), (31, "c" * 32)])
        self.assertEqual(details["latest_text"]["doc_id"], 31)

    def test_the_text_read_is_the_latest_version_and_none_is_read_without_one(self):
        asked, data = [], b"SECTION 1. The whole text."
        document = {"doc_id": 31, "bill_id": 1001, "mime": "text/plain", "text_size": len(data),
                    "text_hash": hashlib.md5(data).hexdigest(), "doc": base64.b64encode(data).decode()}

        def fake(op, key, **params):
            asked.append((op, params.get("id")))
            return {"status": "OK", "text": document}
        dated_apart = [text for text in self.TEXTS if text["doc_id"] != 25]  # 31 is the only version dated Feb 1
        latest = {**fetch_bills.latest_text(dated_apart), "text_hash": document["text_hash"]}
        undecided = fetch_bills.latest_text([*self.TEXTS, {"doc_id": 40, "type": "Enrolled"}])
        with mock.patch.object(fetch_bills, "legiscan", fake):
            self.assertEqual(fetch_bills.read_bill_text("key", latest, 1001, "HB1"), "SECTION 1. The whole text.")
            self.assertEqual(fetch_bills.read_bill_text("key", undecided, 1001, "HB1"), "")
        self.assertEqual(asked, [("getBillText", 31)], "no version is fetched when none can be called the latest")


CONFLICTING_TEXTS = {"texts": [{"doc_id": 1, "date": "2027-01-12", "type": "Introduced"}, {"date": "2027-01-12", "type": "Amended"}]}


class TextHoldTest(SyncTestCase):
    """Roadmap A02: versions that can't be put in order hold the summary, with no AI call."""

    def test_conflicting_versions_hold_the_summary_until_the_bill_changes(self):
        master = {"0": master_entry("HB1", "h1")}
        self.run_sync(FakeLegiScan([SESSION], master))
        written = self.bills()["HB1"]["what_it_does"]
        summarize, calls = summary_counter()
        master["0"] = master_entry("HB1", "h2", "2027-01-12")
        for now in ("2027-01-12T12:00:00Z", "2027-01-12T18:00:00Z"):
            self.run_sync(FakeLegiScan([SESSION], master, extra={"HB1": CONFLICTING_TEXTS}), summarize=summarize, now=now)
        held = self.bills()["HB1"]
        self.assertEqual((held["summary_status"], held["summary_hold"], held["what_it_does"]), ("pending", "text_versions", written))
        self.assertEqual(calls, [], "a held summary is not retried while the bill stays the same")
        self.assertIsNone(self.detail("HB1")["latest_text"])
        self.assertEqual(validate_bills.validate(json.loads(self.data.read_text(encoding="utf-8")))[0], [])

        master["0"] = master_entry("HB1", "h3", "2027-01-13")
        ordered = {"texts": CONFLICTING_TEXTS["texts"][:1]}
        self.run_sync(FakeLegiScan([SESSION], master, extra={"HB1": ordered}), summarize=summarize, now="2027-01-13T12:00:00Z")
        fresh = self.bills()["HB1"]
        self.assertEqual((len(calls), "summary_hold" in fresh, "summary_status" in fresh), (1, False, False))
        self.assertEqual(self.detail("HB1")["latest_text"]["doc_id"], 1)

    def test_a_backfilled_record_with_conflicting_versions_is_held_without_an_ai_call(self):
        master = {"0": master_entry("HB1", "h1")}
        self.run_sync(FakeLegiScan([SESSION], master))
        (self.details / "HB1.json").unlink()
        summarize, calls = summary_counter()
        result = self.run_sync(FakeLegiScan([SESSION], master, extra={"HB1": CONFLICTING_TEXTS}), summarize=summarize,
                               now="2027-01-06T00:00:00Z")
        held = self.bills()["HB1"]
        self.assertEqual((result["backfilled"], calls, held["summary_status"], held["summary_hold"]), (1, [], "pending", "text_versions"))
        self.assertTrue(held["what_it_does"].startswith("Would change HB1"), "the earlier summary stays")

    def test_an_outdated_summary_its_backfill_holds_costs_no_call_and_leaves_its_slot(self):
        """Roadmap A11: whether a summary is written is decided on the record as the backfill left it."""
        master = {"0": master_entry("HB1", "h1"), "1": master_entry("HB2", "h1")}
        self.run_sync(FakeLegiScan([SESSION], master))
        older = [{**bill, "summary_prompt": "00000000"} for bill in self.bills().values()]  # an earlier prompt
        self.data.write_text(fetch_bills.serialize(older), encoding="utf-8")
        (self.details / "HB1.json").write_text(json.dumps({**self.detail("HB1"), "version": 1}), encoding="utf-8")
        summarize, calls = summary_counter()
        result = self.run_sync(FakeLegiScan([SESSION], master, extra={"HB1": CONFLICTING_TEXTS}), summarize=summarize,
                               max_summary_calls=1, now="2027-01-06T00:00:00Z")
        held, sibling = self.bills()["HB1"], self.bills()["HB2"]
        self.assertEqual([bill_id for bill_id, _ in calls], ["HB2"], "the held bill costs nothing and HB2 gets the one slot")
        self.assertEqual((result["backfilled"], held["summary_status"], held["summary_hold"]), (1, "pending", "text_versions"))
        self.assertEqual((result["refreshed"], sibling["summary_prompt"]), (1, fetch_bills.PROMPT_REVISION))
        self.assertEqual(validate_bills.validate(json.loads(self.data.read_text(encoding="utf-8")))[0], [])

        self.run_sync(FakeLegiScan([SESSION], master, extra={"HB1": CONFLICTING_TEXTS}), summarize=summarize,
                      now="2027-01-06T06:00:00Z")
        self.assertEqual(len(calls), 1, "still held while the bill stays the same")
        master["0"] = master_entry("HB1", "h2", "2027-01-13")  # the bill changes and its versions can be ordered
        self.run_sync(FakeLegiScan([SESSION], master, extra={"HB1": {"texts": CONFLICTING_TEXTS["texts"][:1]}}),
                      summarize=summarize, now="2027-01-13T12:00:00Z")
        fresh = self.bills()["HB1"]
        self.assertEqual(([bill_id for bill_id, _ in calls], "summary_hold" in fresh, "summary_status" in fresh),
                         (["HB2", "HB1"], False, False))

    def test_a_pending_summary_waits_for_its_backfill_before_it_is_retried(self):
        """Roadmap A11, for retries: a failed summary whose backfill now holds it isn't sent again."""
        master = {"0": master_entry("HB1", "h1")}
        self.run_sync(FakeLegiScan([SESSION], master), summarize=lambda *args, **kwargs: None)
        self.assertEqual(self.bills()["HB1"]["summary_status"], "pending")
        (self.details / "HB1.json").unlink()
        summarize, calls = summary_counter()
        self.run_sync(FakeLegiScan([SESSION], master, extra={"HB1": CONFLICTING_TEXTS}), summarize=summarize,
                      now="2027-01-06T00:00:00Z")
        self.assertEqual((calls, self.bills()["HB1"]["summary_hold"]), ([], "text_versions"))
        (self.details / "HB1.json").unlink()
        self.run_sync(FakeLegiScan([SESSION], master), summarize=summarize, now="2027-01-06T06:00:00Z")
        retried = self.bills()["HB1"]
        self.assertEqual((len(calls), "summary_hold" in retried, "summary_status" in retried), (1, False, False),
                         "once its backfill finds the versions in order, the summary is retried in the same run")


class CommitteeTest(unittest.TestCase):
    """Roadmap G01: which committee has the bill now, as LegiScan reports it."""

    def test_reading_the_current_committee(self):
        current = fetch_bills.current_committee
        self.assertEqual(current(MOVING_BILL), {"id": 2140, "name": "Judiciary", "chamber": "Senate"})
        self.assertIsNone(current(dict(MOVING_BILL, pending_committee_id=0)), "reported out, or never referred")
        self.assertIsNone(current({"committee": []}), "LegiScan sends [] when there is no committee")
        self.assertEqual(current({"committee": {"committee_id": 7, "name": "EDUCATION", "chamber": "H"}}),
                         {"id": 7, "name": "EDUCATION", "chamber": "House"}, "no pending_committee_id: the committee object is used")
        self.assertEqual(current({"pending_committee_id": 99, "committee": []}), {"id": 99},
                         "a committee LegiScan doesn't name stays explicit, not guessed")

    def test_a_re_referral_moves_the_current_committee_and_keeps_the_old_one_in_history(self):
        re_referred = dict(MOVING_BILL, pending_committee_id=2121, committee=[])
        self.assertEqual(fetch_bills.current_committee(re_referred), {"id": 2121, "name": "Judiciary", "chamber": "House"})
        self.assertEqual(len(fetch_bills.referral_entries(re_referred)), 2)


class SponsorTest(unittest.TestCase):
    """Roadmap H02."""

    def test_two_members_with_the_same_name_stay_distinct(self):
        refs = fetch_bills.sponsor_entries(MOVING_BILL)
        smiths = [ref for ref in refs if ref["name"] == "Jamie Smith"]
        self.assertEqual([(ref["id"], ref["district"], ref["party"]) for ref in smiths], [(101, "HD-012", "R"), (202, "SD-030", "D")])

    def test_missing_or_odd_sponsors_are_left_out_not_invented(self):
        refs = fetch_bills.sponsor_entries({"sponsors": [None, {"name": ""}, {"name": "O&#39;Neal", "sponsor_type_id": 9, "people_id": -4}]})
        self.assertEqual(refs, [{"name": "O'Neal", "type": "sponsor"}])
        self.assertEqual(fetch_bills.sponsor_entries({"sponsors": []}), [])
        self.assertEqual(fetch_bills.sponsor_entries({}), [])


class OddDetailValuesTest(unittest.TestCase):
    def test_unreadable_history_entries_are_skipped(self):
        history = fetch_bills.history_entries({"history": [
            {"date": "0000-00-00", "action": "Filed"}, {"date": "2027-01-12", "action": ""}, "not an entry",
            {"date": "2027-01-13", "action": "Placed on the agenda", "chamber": "J"},
            {"date": "2027-01-12", "action": "Filed", "chamber": "h"},
        ]})
        self.assertEqual(history, [{"date": "2027-01-12", "action": "Filed", "chamber": "House"},
                                   {"date": "2027-01-13", "action": "Placed on the agenda"}])
        self.assertEqual(fetch_bills.history_entries({"history": {"0": {}}}), [])

    def test_a_long_record_says_what_its_detail_file_leaves_out(self):
        """Roadmap C11: 401 actions, 121 roll calls and an action without a date."""
        from datetime import date, timedelta
        days = [(date(2027, 1, 12) + timedelta(days=n // 2)).isoformat() for n in range(401)]  # two a day
        history = [{"date": day, "action": f"Action {n}", "chamber": "H"} for n, day in enumerate(days)]
        history.insert(200, {"date": "0000-00-00", "action": "Placed on the calendar"})
        votes = [{"roll_call_id": 1000 + n, "date": days[n * 3], "desc": f"Motion {n}", "yea": 50, "nay": 40, "total": 100}
                 for n in range(121)]
        bill = {"history": history, "votes": votes, "texts": [{"doc_id": 1, "date": "2027-01-01", "type": "Introduced"}]}
        details = fetch_bills.bill_details("HB1", bill, "h", "2027-06-01T00:00:00Z")
        self.assertEqual(details["omitted"], {"history": {"older": 1, "unreadable": 1}, "votes": {"older": 1}})
        self.assertEqual((len(details["history"]), len(details["votes"])), (400, 120))
        self.assertEqual(details["history"][-1]["action"], "Action 400", "the newest action stays")
        self.assertEqual(details["history"][0]["action"], "Action 1", "only the oldest one goes")
        self.assertEqual((details["votes"][0]["id"], details["votes"][-1]["id"]), (1001, 1120))
        self.assertEqual(len(details["history"]) + sum(details["omitted"]["history"].values()), len(history), "totals reconcile")
        text = json.dumps(details, indent=2) + "\n"  # as write_details writes it
        self.assertLess(len(text.encode("utf-8")), validate_bills.DETAIL_MAX_BYTES)
        self.assertEqual(validate_bills.validate_details({"HB1": details}), ([], []))
        self.assertEqual(fetch_bills.omissions({"history": {"0": {}}}, {"history": []}), {}, "an unreadable shape counts nothing")

    def test_links_are_official_https_or_nothing(self):
        link = fetch_bills.official_link
        self.assertEqual(link({"state_link": "http://www.arkleg.state.ar.us/x?y=1"}), "https://www.arkleg.state.ar.us/x?y=1")
        self.assertEqual(link({"state_link": "https://user:pw@arkleg.state.ar.us:8443/x"}), "https://arkleg.state.ar.us/x")
        for bad in ("javascript:alert(1)", "https://arkleg.state.ar.us.evil.example/", "ftp://arkleg.state.ar.us/x", "", None):
            self.assertIsNone(link({"state_link": bad}), bad)
        self.assertEqual(link({"state_link": "https://evil.example/", "url": "https://legiscan.com/AR/bill/HB1/2027"}),
                         "https://legiscan.com/AR/bill/HB1/2027", "LegiScan's own page is the fallback")

    def test_the_bill_page_link_is_upgraded_or_rebuilt(self):
        self.assertEqual(fetch_bills.official_url({"state_link": "http://arkleg.state.ar.us/Bills/Detail?id=HB1", "number": "HB1"}),
                         "https://arkleg.state.ar.us/Bills/Detail?id=HB1")
        self.assertTrue(fetch_bills.official_url({"state_link": "https://example.com/", "number": "SB2"})
                        .startswith("https://arkleg.state.ar.us/Bills/Detail?id=sb2&chamber=Senate"))

    def test_vote_counts_must_be_whole_numbers(self):
        votes = fetch_bills.vote_entries({"votes": [{"date": "2027-02-02", "desc": "Do Pass", "yea": "7", "nay": -1, "nv": None}]})
        self.assertEqual(votes, [{"date": "2027-02-02", "description": "Do Pass", "yea": 7}])

    def test_outcomes_are_documented_flags_and_counts_are_never_rounded(self):
        # LegiScan documents passed and adopted as 0 or 1. Anything else is unknown and left out, never a rejection (roadmap H09).
        cases = [(1, True), (0, False), ("1", True), (" 0 ", False), (None, None), (True, None), (False, None), ("yes", None),
                 (2, None), (0.5, None), (1.0, None), (..., None)]
        for value, expected in cases:
            vote = fetch_bills.vote_entries({"votes": [{"date": "2027-02-02", "desc": "Do Pass", **({} if value is ... else {"passed": value})}]})[0]
            amendment = fetch_bills.document_entries({"amendments": [{"date": "2027-01-30", "title": "House Amendment No. 1",
                                                                      **({} if value is ... else {"adopted": value})}]}, "amendments", ("title", "description"))[0]
            self.assertEqual((vote.get("passed", "absent"), amendment.get("adopted", "absent")),
                             (expected, expected) if expected is not None else ("absent", "absent"), value)
        votes = fetch_bills.vote_entries({"votes": [{"date": "2027-02-02", "desc": "Do Pass", "yea": 9.7, "nay": 4.0, "nv": float("inf"), "absent": 0, "total": 7}]})
        self.assertEqual(votes, [{"date": "2027-02-02", "description": "Do Pass", "nay": 4, "absent": 0, "total": 7}],
                         "a fraction is left out, not rounded down; zero is kept; no result is worked out from the counts")


class SummaryWalkthroughTest(unittest.TestCase):
    """about.html#how-summaries-are-made describes this importer (roadmap K02); keep the two in step."""

    def test_the_walkthrough_matches_what_the_model_is_sent_and_told(self):
        workflow = (ROOT / ".github" / "workflows" / "update_bills.yml").read_text(encoding="utf-8")
        self.assertIn('FETCH_BILL_TEXT: "1"', workflow, "the About page says the AI reads each bill's full text when it can")
        prompt = fetch_bills._build_summary_prompt("HB1", "Title", "Description", "")
        self.assertIn("Never estimate costs or savings", prompt)
        self.assertEqual(len(fetch_bills.CATEGORIES), 7, "the walkthrough says the topic is one of seven")
        about = (ROOT / "about.html").read_text(encoding="utf-8")
        for claim in ("and its full text", "about every six hours", "one of seven", "No person reads a summary"):
            self.assertIn(claim, " ".join(about.split()))


class SummaryReuseTest(SyncTestCase):
    """A bill that moved but reads the same keeps its summary: no new AI call."""

    def test_a_bill_that_moved_keeps_its_summary_without_an_ai_call(self):
        summarize, calls = summary_counter()
        self.run_sync(FakeLegiScan([SESSION], {"0": master_entry("HB1", "h1")}), summarize=summarize)
        first = self.bills()["HB1"]
        self.assertEqual(len(calls), 1)
        self.assertTrue(first["summary_input_hash"])

        moved = {"0": dict(master_entry("HB1", "h2", "2027-01-20"), last_action="Do pass")}
        result = self.run_sync(FakeLegiScan([SESSION], moved), summarize=summarize, now="2027-01-20T12:00:00Z")
        second = self.bills()["HB1"]
        self.assertEqual(len(calls), 1, "the title and description are the same, so the model isn't asked again")
        self.assertEqual((result["reused"], result["summary_calls"]), (1, 0))
        self.assertEqual(second["what_it_does"], first["what_it_does"])
        self.assertEqual((second["change_hash"], second["last_action_date"]), ("h2", "2027-01-20"), "the facts are still refreshed")

        amended = {"0": dict(master_entry("HB1", "h3", "2027-01-25"), last_action="Amended")}
        fake = FakeLegiScan([SESSION], amended, extra={"HB1": {"title": "An Amended Title"}})
        self.run_sync(fake, summarize=summarize, now="2027-01-25T12:00:00Z")
        self.assertEqual(len(calls), 2, "a new title is a new question")
        self.assertNotEqual(self.bills()["HB1"]["summary_input_hash"], first["summary_input_hash"])

    def test_the_fingerprint_covers_the_prompt_and_the_model(self):
        base = fetch_bills.summary_input_hash("HB1", "Title", "Description")
        self.assertEqual(base, fetch_bills.summary_input_hash("HB1", "Title", "Description"))
        self.assertNotEqual(base, fetch_bills.summary_input_hash("HB1", "Title", "Description", "excerpt"))
        with mock.patch.object(fetch_bills, "GEMINI_API_URL", "https://example.invalid/other-model"):
            self.assertNotEqual(base, fetch_bills.summary_input_hash("HB1", "Title", "Description"))

    def test_a_pending_summary_is_never_reused(self):
        self.assertIsNone(fetch_bills.reusable_summary({"summary_input_hash": "x", "summary_status": "pending",
                                                        "what_it_does": "a", "supporters_argue": "b", "critics_argue": "c"}, "x"))

    def test_an_empty_summary_budget_publishes_fresh_facts_and_waits(self):
        master = {"0": master_entry("HB1", "h1"), "1": master_entry("HB2", "h1")}
        self.run_sync(FakeLegiScan([SESSION], master))
        earlier = self.bills()["HB2"]["what_it_does"]
        changed = {"0": master_entry("HB1", "h2", "2027-01-20"), "1": master_entry("HB2", "h2", "2027-01-20")}
        fake = FakeLegiScan([SESSION], changed, extra={"HB1": {"title": "New 1"}, "HB2": {"title": "New 2", "status": 2}})
        result = self.run_sync(fake, now="2027-01-20T12:00:00Z", max_summary_calls=1)
        hb2 = self.bills()["HB2"]
        self.assertEqual(result["summary_waiting"], ["HB2"])
        self.assertEqual((hb2["status"], hb2["change_hash"], hb2["summary_status"]), ("Engrossed", "h2", "pending"),
                         "the new status is published at once; only the summary waits")
        self.assertEqual(hb2["what_it_does"], earlier, "the earlier summary stays, marked as due for an update")
        self.assertNotIn("summary_input_hash", hb2)
        self.assertEqual(self.meta_json()["deferred_to_next_run"], 1)

        retry = FakeLegiScan([SESSION], changed)
        self.run_sync(retry, now="2027-01-20T18:00:00Z")
        self.assertNotIn("summary_status", self.bills()["HB2"])
        self.assertEqual(retry.bill_fetches(), [], "the retry spends no LegiScan request")


class SummaryRefreshTest(SyncTestCase):
    """Roadmap A06: only summaries that need work are rewritten, a bounded batch at a time."""

    @staticmethod
    def master(*numbers):
        return {str(i): master_entry(number, "h1") for i, number in enumerate(numbers)}

    def written_with_an_earlier_prompt(self, master, **options):
        with mock.patch.object(fetch_bills, "PROMPT_REVISION", "00000000"):
            self.run_sync(FakeLegiScan([SESSION], master), **options)

    def test_an_earlier_prompt_is_rewritten_a_bounded_batch_at_a_time_without_duplicates(self):
        master = self.master("HB1", "HB2", "HB3")
        self.written_with_an_earlier_prompt(master)
        summarize, calls = summary_counter()
        fake = FakeLegiScan([SESSION], master)
        first = self.run_sync(fake, summarize=summarize, now="2027-01-06T12:00:00Z", max_summary_calls=2)
        self.assertEqual(([bill_id for bill_id, _ in calls], first["refreshed"]), (["HB1", "HB2"], 2))
        bills = self.bills()
        self.assertEqual((bills["HB1"]["summary_prompt"], bills["HB1"]["summary_generated"]),
                         (fetch_bills.PROMPT_REVISION, "2027-01-06"))
        self.assertEqual(bills["HB3"]["summary_prompt"], "00000000")
        self.assertNotIn("summary_status", bills["HB3"], "waiting for the budget isn't pending: the bill didn't change")

        self.run_sync(fake, summarize=summarize, now="2027-01-06T18:00:00Z", max_summary_calls=2)
        self.assertEqual([bill_id for bill_id, _ in calls], ["HB1", "HB2", "HB3"], "the next run resumes with HB3 alone")
        self.run_sync(fake, summarize=summarize, now="2027-01-07T00:00:00Z", max_summary_calls=2)
        self.assertEqual(len(calls), 3, "nothing is left to rewrite")
        self.assertEqual(fake.bill_fetches(), [], "and no LegiScan request was spent")

    def test_changed_bills_go_before_rewrites(self):
        self.written_with_an_earlier_prompt(self.master("HB1", "HB2"))
        summarize, calls = summary_counter()
        changed = {"0": master_entry("HB1", "h1"), "1": master_entry("HB2", "h2", "2027-01-20")}
        fake = FakeLegiScan([SESSION], changed, extra={"HB2": {"title": "A New Title"}})
        self.run_sync(fake, summarize=summarize, now="2027-01-20T12:00:00Z", max_summary_calls=1)
        self.assertEqual(calls, [("HB2", "A New Title")])
        self.assertEqual(self.bills()["HB1"]["summary_prompt"], "00000000", "HB1 waits for the next run")

    def test_a_failed_rewrite_keeps_the_earlier_summary_without_marking_it_pending(self):
        self.written_with_an_earlier_prompt(self.master("HB1"))
        before = self.bills()["HB1"]
        self.run_sync(FakeLegiScan([SESSION], self.master("HB1")), summarize=lambda *args, **kwargs: None,
                      now="2027-01-06T12:00:00Z")
        self.assertEqual(self.bills()["HB1"], before)

    def test_a_summary_too_old_to_say_how_it_was_written_is_rewritten(self):
        self.run_sync(FakeLegiScan([SESSION], self.master("HB1")))
        legacy = [{key: value for key, value in bill.items() if key not in fetch_bills.PROVENANCE_KEYS}
                  for bill in self.bills().values()]
        self.data.write_text(json.dumps(legacy), encoding="utf-8")
        summarize, calls = summary_counter()
        fake = FakeLegiScan([SESSION], self.master("HB1"))
        self.run_sync(fake, summarize=summarize, now="2027-01-06T12:00:00Z")
        self.assertEqual(calls, [("HB1", "Title of HB1")])
        self.assertEqual(self.bills()["HB1"]["summary_prompt"], fetch_bills.PROMPT_REVISION)
        self.assertEqual(fake.bill_fetches(), [], "no LegiScan request without bill text")

    def test_a_new_model_counts_as_outdated_but_pending_and_full_text_summaries_wait(self):
        record = {"summary_basis": "title_description", "summary_prompt": fetch_bills.PROMPT_REVISION,
                  "summary_model": fetch_bills.SUMMARY_MODEL}
        self.assertFalse(fetch_bills.outdated_summary(record))
        older = {**record, "summary_model": "gemini-1.0-pro"}
        self.assertTrue(fetch_bills.outdated_summary(older))
        self.assertFalse(fetch_bills.outdated_summary({**older, "summary_status": "pending"}))
        self.assertFalse(fetch_bills.outdated_summary({**older, "summary_basis": "bill_text"}))
        self.assertTrue(fetch_bills.outdated_summary({**older, "summary_basis": "bill_text"}, include_text=True),
                        "while bill text is read, a full-text summary can be rewritten too")
        self.assertTrue(fetch_bills.outdated_summary({"what_it_does": "An older summary."}), "one too old to say counts")

    def test_a_dry_run_lists_what_the_next_run_would_write_and_spends_nothing(self):
        self.written_with_an_earlier_prompt(self.master("HB1", "HB2"))
        self.run_sync(FakeLegiScan([SESSION], self.master("HB1", "HB2", "HB3", "HB4")), max_summary_calls=1)
        self.assertEqual(self.bills()["HB4"]["summary_status"], "pending")
        data, meta = self.data.read_bytes(), self.meta.read_bytes()

        master = {**self.master("HB1", "HB2"), "2": dict(master_entry("HB3", "h2"), title="A New Title"),
                  "3": master_entry("HB4", "h1"), "4": master_entry("HB5", "h1")}
        fake = FakeLegiScan([SESSION], master)

        def no_model(*args, **kwargs):
            raise AssertionError("a dry run never asks the model")
        plan = self.run_sync(fake, summarize=no_model, dry_run=True, max_summary_calls=3)
        self.assertEqual(plan["due"], ["HB3", "HB4", "HB5", "HB1", "HB2"], "changed bills in list order, rewrites last")
        self.assertEqual((plan["batch"], plan["waiting"]), (["HB3", "HB4", "HB5"], ["HB1", "HB2"]))
        prompts = [("HB3", "A New Title"), ("HB4", "Title of HB4"), ("HB5", "Title of HB5")]
        self.assertEqual(plan["tokens"], sum(-(-len(fetch_bills._build_summary_prompt(
            bill_id, title, f"An act about {bill_id}.", "")) // 4) for bill_id, title in prompts))
        self.assertEqual(fake.bill_fetches(), [])
        self.assertEqual((self.data.read_bytes(), self.meta.read_bytes()), (data, meta), "nothing is written")

    def test_a_dry_run_needs_no_model_key(self):
        with mock.patch.dict(fetch_bills.os.environ, {"LEGISCAN_API_KEY": "k"}, clear=True), \
                mock.patch.object(fetch_bills.sys, "argv", ["fetch_bills.py", "--dry-run"]), \
                mock.patch.object(fetch_bills, "sync") as sync:
            fetch_bills.main()
        self.assertEqual(sync.call_args.args, ("k", None))
        self.assertTrue(sync.call_args.kwargs["dry_run"])


class BackfillTest(SyncTestCase):
    """Bills published before detail files existed get one, without an AI call."""

    def seed_old_records(self, numbers):
        master = {str(i): master_entry(number, f"h-{number}") for i, number in enumerate(numbers)}
        self.run_sync(FakeLegiScan([SESSION], master))
        old = [{k: v for k, v in bill.items() if k not in ("committee", "sponsor_refs")}
               for bill in json.loads(self.data.read_text(encoding="utf-8"))]
        self.data.write_text(json.dumps(old, indent=2) + "\n", encoding="utf-8")
        for path in self.details.glob("*.json"):
            path.unlink()
        return master

    def test_older_records_get_details_without_an_ai_call(self):
        master = self.seed_old_records(["HB1", "HB2"])
        before = self.bills()
        summarize, calls = summary_counter()
        fake = FakeLegiScan([SESSION], master, extra={"HB1": MOVING_BILL})
        result = self.run_sync(fake, summarize=summarize, now="2027-01-06T00:00:00Z")
        after = self.bills()
        self.assertEqual((len(calls), result["backfilled"], len(fake.bill_fetches())), (0, 2, 2))
        self.assertEqual(after["HB1"]["committee"]["name"], "Judiciary")
        self.assertIsNone(after["HB2"]["committee"], "checked: not in a committee")
        for bill_id in ("HB1", "HB2"):
            self.assertEqual(after[bill_id]["what_it_does"], before[bill_id]["what_it_does"])
            self.assertEqual(self.detail(bill_id)["change_hash"], after[bill_id]["change_hash"])
        settled = self.data.read_bytes()
        again = FakeLegiScan([SESSION], master)
        self.run_sync(again, now="2027-01-06T06:00:00Z")
        self.assertEqual(again.bill_fetches(), [], "once every bill has its file, nothing more is fetched")
        self.assertEqual(self.data.read_bytes(), settled)

    def test_changed_bills_go_first_and_the_budget_holds(self):
        master = self.seed_old_records(["HB1", "HB2"])
        master["0"] = master_entry("HB1", "h-new", "2027-01-20")
        fake = FakeLegiScan([SESSION], master)
        result = self.run_sync(fake, now="2027-01-20T12:00:00Z", max_detail_calls=1)
        self.assertEqual((result["backfilled"], len(fake.bill_fetches())), (0, 1))
        self.assertEqual(self.bills()["HB1"]["change_hash"], "h-new")
        self.assertEqual(self.meta_json()["details_missing"], 1)
        self.run_sync(FakeLegiScan([SESSION], master), now="2027-01-20T18:00:00Z")
        self.assertEqual(self.meta_json()["details_missing"], 0)

    def test_a_detail_file_for_another_version_is_fetched_again(self):
        master = {"0": master_entry("HB1", "h1")}
        self.run_sync(FakeLegiScan([SESSION], master))
        path = self.details / "HB1.json"
        path.write_text(json.dumps(dict(self.detail("HB1"), change_hash="someone-elses")), encoding="utf-8")
        fake = FakeLegiScan([SESSION], master)
        self.run_sync(fake, now="2027-01-06T00:00:00Z")
        self.assertEqual((len(fake.bill_fetches()), self.detail("HB1")["change_hash"]), (1, "h1"))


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
