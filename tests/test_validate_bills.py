"""Tests for scripts/validate_bills.py.

Run from the repository root:
    python -m unittest discover -s tests -v
"""
import copy
import datetime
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

    def test_a_latest_action_with_its_chamber_passes(self):
        """Roadmap C01."""
        errors, _ = validate_bills.validate([bill(last_action="Filed", last_action_chamber="House")])
        self.assertEqual(errors, [])

    def test_the_action_chamber_must_be_house_or_senate(self):
        self.assert_error([bill(last_action="Filed", last_action_chamber="H")], "last_action_chamber")

    def test_an_act_number_must_be_a_whole_number(self):
        """Roadmap C08."""
        errors, _ = validate_bills.validate([bill(act_number=12)])
        self.assertEqual(errors, [])
        for value in (0, 10000, "12", True, 1.5):
            self.assert_error([bill(act_number=value)], "act_number")

    def test_how_a_summary_was_made_is_checked(self):
        """Roadmap A05."""
        good = dict(summary_basis="bill_text", summary_text_id=4321, summary_model="gemini-3.5-flash-lite",
                    summary_prompt="0a1b2c3d", summary_generated="2027-01-05")
        errors, _ = validate_bills.validate([bill(**good)])
        self.assertEqual(errors, [])
        for field, value in (("summary_basis", "vibes"), ("summary_text_id", 0), ("summary_model", "Gemini Pro!"),
                             ("summary_prompt", "XYZ"), ("summary_generated", "Jan 5")):
            self.assert_error([bill(**{**good, field: value})], field)
        self.assert_error([bill(summary_basis="title_description", summary_text_id=4321)], "summary_text_id")
        self.assertEqual(validate_bills.validate([bill(summary_basis="title_description", summary_reader=2)])[0], [])

    def test_an_unlabeled_text_version_is_kept_if_something_identifies_it(self):
        """Roadmap A12: shown as an unlabeled version rather than dropped."""
        self.assertEqual(validate_bills.detail_entry_problems("texts", {"date": "2027-01-12", "doc_id": 9}), [])
        self.assertEqual(validate_bills.detail_entry_problems("texts", {"chamber": "House"}), ["needs a type, a date, a doc_id or a url"])
        self.assertEqual(validate_bills.detail_entry_problems("amendments", {"date": "2027-01-12"}), ["needs a type or a title"])
        for value, basis in ((0, "title_description"), (True, "title_description"), (2, "bill_text")):
            self.assert_error([bill(summary_basis=basis, summary_reader=value)], "summary_reader")

    def test_a_chamber_without_an_action_is_rejected(self):
        self.assert_error([bill(last_action_chamber="Senate")], "last_action is missing")

    def test_an_overlong_action_is_rejected(self):
        self.assert_error([bill(last_action="x" * 301)], "longer than 300")

    def test_a_non_text_action_is_rejected(self):
        self.assert_error([bill(last_action=["Filed"])], "'last_action' must be a string")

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

    def test_unconfirmed_status_is_reported_with_the_raw_value(self):
        errors, warnings = validate_bills.validate([bill(status="Unconfirmed", status_raw="0")])
        self.assertEqual(errors, [])
        self.assertTrue(any("status unconfirmed" in message and "'0'" in message for message in warnings), warnings)

    def test_pending_summary_only_warns(self):
        errors, warnings = validate_bills.validate(
            [bill(what_it_does="", category="Uncategorized", summary_status="pending")])
        self.assertEqual(errors, [])
        self.assertTrue(any("summary pending" in message for message in warnings), warnings)
        self.assertFalse(any("unfamiliar category" in message for message in warnings), warnings)

    def test_unknown_summary_status_is_rejected(self):
        errors, _ = validate_bills.validate([bill(summary_status="done")])
        self.assertTrue(any("summary_status" in message for message in errors))

    def test_stale_since_must_be_a_utc_timestamp(self):
        errors, warnings = validate_bills.validate([bill(stale_since="2027-01-06T12:00:00Z")])
        self.assertEqual(errors, [])
        self.assertTrue(any("could not be refreshed" in message for message in warnings))
        errors, _ = validate_bills.validate([bill(stale_since="yesterday")])
        self.assertTrue(any("stale_since" in message for message in errors))

    def test_meta_file_checks(self):
        meta = {"last_checked": "2027-01-05T18:00:00Z", "last_changed": "2027-01-05T12:00:00Z",
                "cadence_hours": 6, "bill_count": 1, "session": {"id": 2284, "name": "96th General Assembly (2027 Regular)", "year": 2027}}
        self.assertEqual(validate_bills.validate_meta(meta, [bill()]), ([], []))
        errors, _ = validate_bills.validate_meta(dict(meta, last_checked="Jan 5"), [bill()])
        self.assertTrue(any("last_checked" in message for message in errors))
        errors, _ = validate_bills.validate_meta(dict(meta, last_changed="2027-01-06T00:00:00Z"), [bill()])
        self.assertTrue(any("later than" in message for message in errors))
        errors, _ = validate_bills.validate_meta(meta, [bill(), bill(bill_id="SB10")])
        self.assertTrue(any("bill_count" in message for message in errors))

    def test_meta_counts_session_and_clock_must_hold_up(self):
        meta = {"last_checked": "2027-01-05T18:00:00Z", "last_changed": "2027-01-05T12:00:00Z", "cadence_hours": 6, "bill_count": 2,
                "pending_summaries": 1, "stale_records": 0, "never_fetched": 0, "deferred_to_next_run": 0, "details_missing": 0,
                "session": {"id": 2284, "name": "96th General Assembly (2027 Regular)", "year": 2027, "prefile": True, "sine_die": False}}
        bills = [bill(), bill(bill_id="SB10", summary_status="pending")]
        now = datetime.datetime(2027, 1, 5, 18, 0, tzinfo=datetime.timezone.utc)
        self.assertEqual(validate_bills.validate_meta(meta, bills, now=now)[0], [])
        self.assertEqual(validate_bills.validate_meta(dict(meta, last_checked="2027-01-05T18:14:00Z"), bills, now=now)[0], [], "slight skew")
        cases = {
            "is in the future": dict(meta, last_checked="2040-01-05T18:00:00Z"),
            "pending_summaries 0 does not match the 1": dict(meta, pending_summaries=0),
            "stale_records 2 does not match the 0": dict(meta, stale_records=2),
            "deferred_to_next_run -1 must be a whole number": dict(meta, deferred_to_next_run=-1),
            "details_missing 1.5 must be a whole number": dict(meta, details_missing=1.5),
            "session must be the 2027 regular session": dict(meta, session=dict(meta["session"], year=2025)),
            "cadence_hours": dict(meta, cadence_hours=0),
            "prefile and sine_die must be true or false": dict(meta, session=dict(meta["session"], sine_die="no")),
        }
        for fragment, broken in cases.items():
            errors = validate_bills.validate_meta(broken, bills, now=now)[0]
            self.assertTrue(any(fragment in message for message in errors), f"{fragment!r} not in {errors}")
        for missing in ({k: v for k, v in meta.items() if k != "session"}, dict(meta, session={"id": 2284, "name": "x", "year": "2027"})):
            self.assertTrue(any("session must be" in message for message in validate_bills.validate_meta(missing, bills)[0]))

    def test_the_session_year_matches_the_importer(self):
        source = (ROOT / "scripts" / "fetch_bills.py").read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertIn(f"\nSESSION_YEAR = {validate_bills.SESSION_YEAR}\n", source)

    def test_command_line_exit_codes(self):
        good = ROOT / "data" / "bills.json"
        self.assertEqual(validate_bills.main([str(good)]), 0)
        self.assertEqual(validate_bills.main([str(good), "--previous", str(good)]), 0)
        self.assertEqual(validate_bills.main([str(good), "--meta", str(ROOT / "data" / "meta.json")]), 0)
        self.assertEqual(validate_bills.main([str(good), "--details", str(ROOT / "data" / "details")]), 0,
                         "the details folder may not exist yet, or holds only valid files")

    # --- Committee and sponsors (roadmaps G01, H02) --------------------------
    REFS = [{"id": 101, "name": "Lincoln Barnett", "type": "primary", "party": "R", "district": "HD-064"}]

    def test_a_committee_and_sponsor_refs_pass(self):
        for committee in (None, {"id": 2121, "name": "Public Health, Welfare and Labor", "chamber": "House"}, {"id": 99}):
            errors, _ = validate_bills.validate([bill(committee=committee, sponsor_refs=self.REFS, summary_input_hash="0123abcd")])
            self.assertEqual(errors, [], committee)

    def test_a_committee_needs_a_name_or_id_and_a_real_chamber(self):
        self.assert_error([bill(committee={"name": " "})], "committee name")
        self.assert_error([bill(committee={"chamber": "House"})], "needs a name or an id")
        self.assert_error([bill(committee={"name": "Rules", "chamber": "Joint"})], "chamber 'Joint'")
        self.assert_error([bill(committee="Rules")], "committee must be an object")

    def test_sponsor_refs_must_match_the_names_and_use_known_roles(self):
        self.assert_error([bill(sponsor_refs=[dict(self.REFS[0], name="Someone Else")])], "don't match")
        self.assert_error([bill(sponsor_refs=[dict(self.REFS[0], type="lead")])], "type 'lead'")
        self.assert_error([bill(sponsor_refs=[dict(self.REFS[0], id=0)])], "positive whole number")
        self.assert_error([bill(sponsor_refs=[{"type": "primary"}])], "needs a name")
        self.assert_error([bill(sponsor_refs="Lincoln Barnett")], "sponsor_refs must be a list")

    def test_the_summary_fingerprint_must_be_text(self):
        self.assert_error([bill(summary_input_hash=123)], "'summary_input_hash' must be a string")

    # --- Detail files (roadmap C03) --------------------------------------------
    DETAIL = {
        "version": 1, "bill_id": "HB1008", "change_hash": "abc123", "fetched": "2027-01-05T12:00:00Z",
        "history": [{"date": "2026-11-20", "action": "Filed", "chamber": "House"}],
        "referrals": [{"date": "2027-01-12", "id": 2121, "name": "Public Health, Welfare and Labor", "chamber": "House"}],
        "texts": [{"date": "2026-11-20", "type": "Introduced", "url": "https://arkleg.state.ar.us/Bills/FTPDocument?path=x"}],
        "amendments": [{"date": "2027-01-30", "title": "House Amendment No. 1", "chamber": "House", "adopted": False}],
        "votes": [{"date": "2027-02-02", "description": "Do Pass", "chamber": "House", "yea": 15, "nay": 2, "passed": True}],
        "supplements": [{"type": "Fiscal Note", "title": "Fiscal Impact Statement"}],
    }

    def detail_problems(self, **changes):
        detail = copy.deepcopy(self.DETAIL)
        detail.update(changes)
        return validate_bills.validate_details({"HB1008": detail}, [bill()])

    def test_a_good_detail_file_passes(self):
        self.assertEqual(self.detail_problems(), ([], []))

    def test_a_version_2_file_names_its_latest_text_or_null(self):
        text = dict(self.DETAIL["texts"][0], doc_id=5, text_hash="0" * 32)
        self.assertEqual(self.detail_problems(version=2, texts=[text], latest_text=text), ([], []))
        self.assertEqual(self.detail_problems(version=2, latest_text=None), ([], []))

    def test_a_version_3_file_says_what_it_leaves_out(self):
        self.assertEqual(self.detail_problems(version=3, omitted={}), ([], []))
        self.assertEqual(self.detail_problems(version=3, omitted={"history": {"older": 1, "unreadable": 2}, "votes": {"older": 1}}), ([], []))
        votes = [dict(self.DETAIL["votes"][0], id=9)]
        self.assertEqual(self.detail_problems(version=3, votes=votes), ([], []), "LegiScan's roll call ID is kept")
        for bad in ([], {"history": 1}, {"history": {}}, {"history": {"older": 0}}, {"history": {"newer": 1}},
                    {"history": {"older": True}}, {"sponsors": {"older": 1}}):
            errors, _ = self.detail_problems(version=3, omitted=bad)
            self.assertTrue(any("omitted must give lists" in message for message in errors), (bad, errors))
        errors, _ = self.detail_problems(votes=[dict(self.DETAIL["votes"][0], id=0)])
        self.assertTrue(any("votes[0] id must be a positive whole number" in message for message in errors), errors)

    def test_a_held_summary_must_be_pending(self):
        errors, warnings = validate_bills.validate([bill(summary_status="pending", summary_hold="text_versions")])
        self.assertEqual(errors, [])
        self.assertTrue(any("on hold" in message for message in warnings), warnings)
        for changes in ({"summary_hold": "text_versions"}, {"summary_status": "pending", "summary_hold": "other"}):
            self.assertTrue(any("summary_hold" in message for message in validate_bills.validate([bill(**changes)])[0]), changes)

    def test_detail_files_are_checked_entry_by_entry(self):
        cases = {
            "doesn't match the file name": {"bill_id": "HB1009"},
            "needs a YYYY-MM-DD date": {"history": [{"date": "Jan 5", "action": "Filed"}]},
            "needs an action": {"history": [{"date": "2026-11-20", "action": "x" * 301}]},
            "url must be an https link": {"texts": [{"type": "Introduced", "url": "http://arkleg.state.ar.us/x"}]},
            "yea must be a whole number": {"votes": [{"date": "2027-02-02", "description": "Do Pass", "yea": -1}]},
            "passed must be true or false": {"votes": [{"date": "2027-02-02", "description": "Do Pass", "passed": 1}]},
            "needs a type or a title": {"supplements": [{"date": "2027-01-01"}]},
            "'history' must be a list": {"history": {"0": "Filed"}},
            "chamber 'Joint'": {"referrals": [{"name": "Rules", "chamber": "Joint"}]},
            "doc_id must be a positive whole number": {"texts": [{"type": "Introduced", "doc_id": 0}]},
            "text_hash must be 32 lowercase hex digits": {"texts": [{"type": "Introduced", "text_hash": "ABC"}]},
            "latest_text must be one of the listed texts": {"latest_text": {"type": "Engrossed"}},
        }
        for fragment, changes in cases.items():
            errors, _ = self.detail_problems(**changes)
            self.assertTrue(any(fragment in message for message in errors), f"{fragment!r} not in {errors}")

    def test_counts_over_their_total_warn_and_partial_counts_dont(self):
        vote = {"date": "2027-02-02", "description": "Do Pass"}
        errors, warnings = self.detail_problems(votes=[dict(vote, yea=9, nay=4, total=7)])
        self.assertEqual(errors, [], "LegiScan's numbers warn; they don't stop the site from publishing")
        self.assertTrue(any("votes[0] counts add up to more than its total of 7" in message for message in warnings), warnings)
        for fine in (dict(vote, yea=9, total=100), dict(vote, yea=9, nay=4), dict(vote, yea=60, nay=40, total=100),
                     dict(vote, yea=0, nay=0, not_voting=0, absent=0, total=0)):
            self.assertEqual(self.detail_problems(votes=[fine]), ([], []), fine)

    def test_a_detail_file_for_another_version_or_a_missing_bill_only_warns(self):
        errors, warnings = self.detail_problems(change_hash="older")
        self.assertEqual(errors, [])
        self.assertTrue(any("change_hash differs" in message for message in warnings), warnings)
        errors, warnings = validate_bills.validate_details({"SB99": dict(self.DETAIL, bill_id="SB99")}, [bill()])
        self.assertEqual(errors, [])
        self.assertTrue(any("no SB99 in the data file" in message for message in warnings), warnings)

    def test_detail_files_on_disk(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            data, folder = Path(root) / "bills.json", Path(root) / "details"
            self.assertEqual(validate_bills.load_details(folder), ({}, []))
            folder.mkdir()
            (folder / "HB1008.json").write_text(json.dumps(self.DETAIL), encoding="utf-8")
            (folder / "HB1009.json").write_text("{not json", encoding="utf-8")
            details, errors = validate_bills.load_details(folder)
            self.assertEqual(list(details), ["HB1008"])
            self.assertTrue(any("HB1009.json: not valid JSON" in message for message in errors), errors)
            data.write_text(json.dumps([bill()]), encoding="utf-8")
            self.assertEqual(validate_bills.main([str(data), "--details", str(folder)]), 1)
            (folder / "HB1009.json").unlink()
            self.assertEqual(validate_bills.main([str(data), "--details", str(folder)]), 0)
            (folder / "notes.json").write_text("{}", encoding="utf-8")
            self.assertEqual(validate_bills.main([str(data), "--details", str(folder)]), 1, "a stray file is reported")


if __name__ == "__main__":
    unittest.main()
