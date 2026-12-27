"""Tests for scripts/build_text_index.py, the no-JavaScript list of bills (roadmap J08)."""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_text_index as index  # noqa: E402


def utc(*parts):
    return datetime(*parts, tzinfo=timezone.utc)


class ArkansasTimeTest(unittest.TestCase):
    def test_daylight_time_starts_and_ends_at_2_am_local(self):
        cases = [
            (utc(2027, 3, 14, 7, 59), "01:59", "CST"),  # second Sunday of March 2027
            (utc(2027, 3, 14, 8, 0), "03:00", "CDT"),
            (utc(2026, 11, 1, 6, 59), "01:59", "CDT"),  # first Sunday of November 2026
            (utc(2026, 11, 1, 7, 0), "01:00", "CST"),
            (utc(2026, 12, 20, 17, 20), "11:20", "CST"),
            (utc(2027, 7, 4, 17, 0), "12:00", "CDT"),
        ]
        for moment, clock, zone in cases:
            local, name = index.arkansas_time(moment)
            self.assertEqual((f"{local:%H:%M}", name), (clock, zone), moment)

    def test_checked_text(self):
        self.assertEqual(index.checked_text("2026-12-20T17:20:25Z"), "Data checked Dec 20, 2026, 11:20 AM CST.")
        self.assertEqual(index.checked_text("2027-01-11T05:05:00Z"), "Data checked Jan 10, 2027, 11:05 PM CST.")
        self.assertEqual(index.checked_text(None), "When this data was last checked isn't recorded yet.")


class BuildTest(unittest.TestCase):
    BILLS = [
        {"bill_id": "SB10", "title": "Ten", "status": "Introduced", "last_action_date": "2026-12-02",
         "official_url": "https://arkleg.state.ar.us/Bills/Detail?id=sb10&chamber=Senate&ddBienniumSession=2027%2F2027R"},
        {"bill_id": "SB9", "title": "To Amend <b>The</b> Law & More", "status": "Unconfirmed", "last_action_date": "2026-11-20",
         "official_url": "javascript:alert(1)"},
        {"bill_id": "HB1001", "title": "One", "status": None, "last_action_date": ""},
    ]

    def setUp(self):
        self.page = index.build(self.BILLS, {"last_checked": "2026-12-20T17:20:25Z"})

    def test_lists_bills_by_number_not_by_text(self):
        positions = [self.page.index(f'id="{bill_id}"') for bill_id in ("HB1001", "SB9", "SB10")]
        self.assertEqual(positions, sorted(positions))

    def test_each_bill_links_to_its_official_page_in_the_2027_session(self):
        self.assertIn('<li id="SB9"><a href="https://arkleg.state.ar.us/Bills/Detail?id=sb9&amp;chamber=Senate&amp;ddBienniumSession=2027%2F2027R">SB 9</a>',
                      self.page, "an unsafe link is replaced by the page built from the number")
        self.assertNotIn("javascript:", self.page)
        self.assertIn("SB 10</a> · Introduced · last action Dec 2, 2026", self.page)

    def test_text_is_escaped_and_odd_values_are_said_plainly(self):
        self.assertIn("To Amend &lt;b&gt;The&lt;/b&gt; Law &amp; More", self.page)
        self.assertIn("SB 9</a> · Status unconfirmed", self.page)
        self.assertIn("HB 1001</a> · Status unknown · last action date not recorded", self.page)

    def test_has_the_check_time_the_state_lookup_and_no_scripts(self):
        self.assertIn("Data checked Dec 20, 2026, 11:20 AM CST. 3 bills.", " ".join(self.page.split()))
        self.assertIn('<form class="state-lookup" action="https://arkleg.state.ar.us/Bills/Detail" method="get">', self.page)
        self.assertIn('name="ddBienniumSession" value="2027/2027R"', self.page)
        self.assertNotIn("<script", self.page.lower())
        self.assertNotRegex(self.page, r"fonts\.(googleapis|gstatic)\.com")  # its typefaces come with ../styles.css (L14)

    def test_main_writes_the_page_from_the_data_files(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            (data / "bills.json").write_text(json.dumps(self.BILLS), encoding="utf-8")
            index.main(data)  # no meta.json yet
            page = (data / "bills.html").read_text(encoding="utf-8")
            self.assertIn("isn't recorded yet", page)
            self.assertIn('id="SB10"', page)
            self.assertEqual(sorted(path.name for path in data.iterdir()), ["bills.html", "bills.json"])


if __name__ == "__main__":
    unittest.main()
