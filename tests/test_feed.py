"""Tests for scripts/build_feed.py, the Atom feed of bill activity (roadmap I06)."""

import copy
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_feed  # noqa: E402

ATOM = "{http://www.w3.org/2005/Atom}"
BILLS = [
    {"bill_id": "HB1008", "title": "To Raise The Minimum Wage & Index It <Annually>", "what_it_does": "Would raise the wage."},
    {"bill_id": "SB9", "title": "To Amend The Law\x0b Concerning Schools.", "what_it_does": "Would change schools."},
]
DETAILS = {
    "HB1008": {
        "bill_id": "HB1008",
        "history": [
            {"date": "2026-11-20", "action": "Filed", "chamber": "House"},
            {"date": "2026-12-01", "action": "Placed on the calendar", "chamber": "House"},
            {"date": "2026-12-01", "action": "Placed on the calendar", "chamber": "House"},
        ],
        "texts": [
            {"date": "2026-11-20", "type": "Introduced", "doc_id": 10},
            {"date": "2026-12-01", "type": "Amended", "doc_id": 11},
        ],
    },
    "SB9": {"bill_id": "SB9", "history": [{"date": "2026-11-30", "action": "Filed", "chamber": "Senate"}], "texts": []},
}


def parse(feed):
    root = ET.fromstring(feed.encode("utf-8"))
    entries = [{
        "id": entry.findtext(f"{ATOM}id"), "title": entry.findtext(f"{ATOM}title"),
        "updated": entry.findtext(f"{ATOM}updated"), "kind": entry.find(f"{ATOM}category").get("term"),
        "link": entry.find(f"{ATOM}link[@rel='alternate']").get("href"),
    } for entry in root.findall(f"{ATOM}entry")]
    return root, entries


class FeedTest(unittest.TestCase):
    def build(self, bills=BILLS, details=DETAILS):
        return build_feed.build(bills, details)

    def test_it_is_an_atom_feed_a_reader_can_use(self):
        root, entries = parse(self.build())
        self.assertEqual(root.tag, f"{ATOM}feed")
        for field in ("id", "title", "updated"):
            self.assertTrue(root.findtext(f"{ATOM}{field}"), field)
        self.assertEqual(root.findtext(f"{ATOM}author/{ATOM}name"), "FiscalLens AR")
        self.assertEqual(root.find(f"{ATOM}link[@rel='self']").get("href"), build_feed.SITE + "data/feed.xml")
        self.assertEqual(root.findtext(f"{ATOM}updated"), "2026-12-01T12:00:00Z", "the newest event, not the build time")
        for entry in entries:
            self.assertRegex(entry["updated"], r"^\d{4}-\d{2}-\d{2}T12:00:00Z$")
            self.assertTrue(entry["link"].startswith(build_feed.SITE + "?bill="), entry)

    def test_filings_new_text_versions_and_actions_are_separate_entries_newest_first(self):
        _, entries = parse(self.build())
        self.assertEqual([(e["kind"], e["title"]) for e in entries], [
            ("text", "HB 1008: new text version (Amended)"),
            ("action", "HB 1008 · House: Placed on the calendar"),
            ("action", "HB 1008 · House: Placed on the calendar"),
            ("filed", "SB 9 filed"),
            ("filed", "HB 1008 filed"),
        ])
        self.assertEqual(entries[0]["link"], build_feed.SITE + "?bill=HB1008")
        self.assertEqual(len({e["id"] for e in entries}), len(entries), "the same action twice on one day is two entries")

    def test_running_again_on_the_same_data_writes_the_same_file(self):
        self.assertEqual(self.build(), self.build())

    def test_rewriting_a_summary_adds_no_activity(self):
        rewritten = [dict(bill, what_it_does="A new summary.", supporters_argue="New.", category="Education") for bill in BILLS]
        self.assertEqual(self.build(rewritten), self.build())

    def test_a_new_action_adds_one_entry_and_keeps_the_others(self):
        _, before = parse(self.build())
        details = copy.deepcopy(DETAILS)
        details["SB9"]["history"].append({"date": "2026-12-05", "action": "Referred to Education", "chamber": "Senate"})
        _, after = parse(self.build(details=details))
        self.assertEqual(len(after), len(before) + 1)
        self.assertTrue({e["id"] for e in before} <= {e["id"] for e in after})
        self.assertEqual(after[0]["title"], "SB 9 · Senate: Referred to Education")

    def test_text_events_come_from_each_versions_type_and_identity(self):
        """Roadmap I10: no invented filing, no dropped amendment, the same IDs in any order and none twice."""
        def ids(details):
            root, entries = parse(build_feed.build(BILLS, details))
            self.assertEqual(len({e["id"] for e in entries}), len(entries), "no ID twice")
            return [(e["kind"], e["title"], e["id"]) for e in entries if e["kind"] == "text"]
        details = copy.deepcopy(DETAILS)
        details["SB9"]["texts"] = [{"date": "2026-12-04", "type": "Amended", "doc_id": 21}]  # its only version listed
        lone = ids(details)
        self.assertIn("SB 9: new text version (Amended)", [title for _, title, _ in lone], "a lone amendment is kept")
        details["HB1008"]["texts"] = [{"date": "2026-12-01", "type": "Amended", "doc_id": 11},  # reordered, same day
                                      {"date": "2026-12-01", "type": "Introduced", "doc_id": 12},
                                      {"date": "2026-12-01", "type": "Amended", "doc_id": 11}]  # listed twice
        reordered = ids(details)
        details["HB1008"]["texts"] = details["HB1008"]["texts"][::-1]
        self.assertEqual(ids(details), reordered, "the same entries and IDs in any order")
        self.assertEqual([title for _, title, _ in reordered], ["SB 9: new text version (Amended)", "HB 1008: new text version (Amended)"])
        self.assertEqual(reordered[1][2], [e for e in lone if e[1].startswith("HB")][0][2], "doc 11 keeps its ID")
        details["SB9"] = {"bill_id": "SB9", "history": [], "texts": [{"date": "2026-11-30", "type": "Draft", "doc_id": 30}]}
        _, entries = parse(build_feed.build(BILLS, details))
        self.assertFalse([e for e in entries if e["link"].endswith("=SB9")], "a filed text alone invents no event")

    def test_two_real_actions_on_one_day_keep_their_ids_when_reordered(self):
        details = copy.deepcopy(DETAILS)
        details["SB9"]["history"] += [{"date": "2026-12-05", "action": "Read the first time", "chamber": "Senate"},
                                      {"date": "2026-12-05", "action": "Referred to Education", "chamber": "Senate"}]
        _, entries = parse(build_feed.build(BILLS, details))
        details["SB9"]["history"][1:] = details["SB9"]["history"][:0:-1]
        _, swapped = parse(build_feed.build(BILLS, details))
        self.assertEqual(sorted(e["id"] for e in entries), sorted(e["id"] for e in swapped))
        self.assertEqual(sum(e["link"].endswith("=SB9") and e["kind"] == "action" for e in entries), 2)

    def test_a_details_file_for_another_revision_adds_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            (data / "details").mkdir()
            bills = [dict(bill, change_hash="now") for bill in BILLS]
            (data / "bills.json").write_text(json.dumps(bills), encoding="utf-8")
            for bill_id, details in DETAILS.items():
                revision = "older" if bill_id == "HB1008" else "now"
                (data / "details" / f"{bill_id}.json").write_text(json.dumps(dict(details, change_hash=revision)), encoding="utf-8")
            build_feed.main(data)
            _, entries = parse((data / "feed.xml").read_text(encoding="utf-8"))
        self.assertEqual([e["title"] for e in entries], ["SB 9 filed"])

    def test_odd_characters_are_escaped_or_dropped(self):
        feed = self.build()
        self.assertIn("&amp; Index It &lt;Annually&gt;.", feed)
        self.assertNotIn("\x0b", feed)
        parse(feed)  # still well-formed

    def test_main_writes_the_feed_from_the_data_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            (data / "details").mkdir()
            (data / "bills.json").write_text(json.dumps(BILLS), encoding="utf-8")
            for bill_id, details in DETAILS.items():
                (data / "details" / f"{bill_id}.json").write_text(json.dumps(details), encoding="utf-8")
            build_feed.main(data)
            written = (data / "feed.xml").read_text(encoding="utf-8")
        self.assertEqual(written, self.build())


if __name__ == "__main__":
    unittest.main()
