"""Tests for scripts/check_coverage.py (roadmap A07): FiscalLens's list against the Legislature's own."""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import check_coverage as coverage  # noqa: E402

NOW = datetime(2027, 1, 20, 12, 0, tzinfo=timezone.utc)
# The session picker as the real pages draw it (roadmap A13): the selected session is the evidence a page is 2027's.
PICKER = '<option value="{}" selected="selected">Regular Session</option>'
EMPTY_PAGE = PICKER.format("2027/2027R") + "<h2>Search results for:</h2> No bills found with the search options provided."


def list_page(ids, page=1, pages=1, session="2027/2027R"):
    rows = "".join(f'<a aria-label="{bill_id} Status History" href="/Bills/Detail?id={bill_id}">Status</a>' for bill_id in ids)
    return f"{PICKER.format(session)}<h2>Search results for: Bills Range</h2>{rows}<div>Page {page} of {pages}: </div>"


class Lists:
    """Serves list pages by kind and start, an empty list for any other kind, and records each URL asked for."""

    def __init__(self, pages):
        self.pages, self.urls = pages, []

    def __call__(self, url):
        self.urls.append(url)
        html = next((html for (kind, start), html in self.pages.items() if f"start={start}&type={kind}&" in url), EMPTY_PAGE)
        return url, 200, "text/html", html.encode("utf-8")


def stamp(hours_ago):
    return coverage.stamp(NOW - timedelta(hours=hours_ago))


class ParseTest(unittest.TestCase):
    def test_a_list_page_gives_its_ids_and_page_count(self):
        self.assertEqual(coverage.parse_page(list_page(["HB1004", "HB1005"], 1, 2), "HB"), (["HB1004", "HB1005"], 1, 2))

    def test_an_empty_list_is_empty(self):
        self.assertEqual(coverage.parse_page(EMPTY_PAGE, "SJR"), ([], 1, 1))

    def test_a_page_that_isnt_a_list_stops_the_comparison(self):
        for html, kind in (("<title>Search Bills by Range</title>", "HB"), (list_page(["HJR1001"]), "HR"), ("<h2>Search results for:</h2>", "HB"),
                           (list_page(["HB1004"], session="2025/2025R"), "HB"), (EMPTY_PAGE.replace("2027/2027R", "2025/2025R"), "SMR")):
            with self.assertRaises(coverage.ListError):
                coverage.parse_page(html, kind)


class ReadListsTest(unittest.TestCase):
    def test_every_page_of_every_kind_is_read(self):
        house = [f"HB{1001 + n}" for n in range(25)]
        lists = Lists({("HB", 0): list_page(house[:20], 1, 2), ("HB", 20): list_page(house[20:], 2, 2), ("SB", 0): list_page(["SB2", "SB15"])})
        found = coverage.read_lists(lists)
        self.assertEqual(found["HB"], set(house))
        self.assertEqual(found["SB"], {"SB2", "SB15"})
        self.assertEqual(found["SMR"], set())
        self.assertEqual(len(lists.urls), len(coverage.KINDS) + 1)  # one page each, two for House bills

    def test_only_the_pages_asked_for_count(self):
        house = [f"HB{1001 + n}" for n in range(37)]
        full = {("HB", 0): list_page(house[:20], 1, 2), ("HB", 20): list_page(house[20:], 2, 2)}
        self.assertEqual(coverage.read_lists(Lists(full))["HB"], set(house), "the real shape: 20, then 17 on the last page")
        other = [f"HB{2001 + n}" for n in range(20)]
        broken = {
            "page 1 twice": {("HB", 0): list_page(house[:20], 1, 2), ("HB", 20): list_page(house[:20], 1, 2)},
            "a page that calls itself page 1": {("HB", 0): list_page(house[:20], 1, 2), ("HB", 20): list_page(other, 1, 2)},
            "an overstated total": {("HB", 0): list_page(house[:20], 1, 3), ("HB", 20): list_page(house[20:], 2, 3), ("HB", 40): list_page(other[:5], 3, 3)},
            "an overstated total ending empty": {("HB", 0): list_page(house[:20], 1, 3), ("HB", 20): list_page([f"HB{1101 + n}" for n in range(20)], 2, 3)},
            "a total that shrinks mid-read": {("HB", 0): list_page(house[:20], 1, 3), ("HB", 20): list_page(house[20:], 2, 2)},
            "a measure on two pages": {("HB", 0): list_page(house[:20], 1, 2), ("HB", 20): list_page(house[19:30], 2, 2)},
            "more than a page holds": {("HB", 0): list_page(house[:21], 1, 1)},
        }
        for name, pages in broken.items():
            with self.subTest(name), self.assertRaises(coverage.ListError):
                coverage.read_lists(Lists(pages))
        with self.assertRaisesRegex(coverage.ListError, f"more than the {coverage.MAX_PAGES}"):  # unavailable, never cut short
            coverage.read_lists(Lists({("HB", 0): list_page(house[:20], 1, coverage.MAX_PAGES + 1)}))

    def test_a_redirect_elsewhere_stops_the_comparison(self):
        lists = Lists({("HB", 0): list_page(["HB1004"])})
        def redirected(url):
            return (url.replace("2027%2F2027R", "2025%2F2025R"), *lists(url)[1:])
        with self.assertRaisesRegex(coverage.ListError, "sent on to"):
            coverage.read_lists(redirected)

    def test_a_failed_page_stops_the_comparison(self):
        def missing(url):
            return url, 404, "text/html", b""
        with self.assertRaises(coverage.ListError):
            coverage.read_lists(missing)


class CompareTest(unittest.TestCase):
    def test_missing_delayed_and_extra_read_apart(self):
        previous = {"delayed": [{"bill_id": "HB3", "first_seen": stamp(72)}]}
        result = coverage.compare({"HB1", "HB2", "HB9", "SB1"}, {"HB": {"HB1", "HB2", "HB3", "HB4"}, "SB": {"SB1"}, "HR": set()}, previous, NOW)
        self.assertEqual(result["missing"], [{"bill_id": "HB3", "first_seen": stamp(72)}])  # first seen 3 days ago
        self.assertEqual(result["delayed"], [{"bill_id": "HB4", "first_seen": stamp(0)}])  # new today: ordinary lag
        self.assertEqual(result["extra"], ["HB9"])
        self.assertEqual(result["counts"], {"HB": {"state": 4, "here": 3}, "SB": {"state": 1, "here": 1}})

    def test_a_measure_that_arrives_leaves_the_findings(self):
        previous = {"delayed": [{"bill_id": "SB14", "first_seen": stamp(10)}]}
        result = coverage.compare({"SB14"}, {"SB": {"SB14"}}, previous, NOW)
        self.assertEqual((result["delayed"], result["missing"], result["extra"]), ([], [], []))


class MainTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        (self.root / "data").mkdir()
        (self.root / "data" / "bills.json").write_text(json.dumps([{"bill_id": "HB1004"}, {"bill_id": "SB2"}]), encoding="utf-8")
        self.path = self.root / "data" / "coverage.json"

    def tearDown(self):
        self.folder.cleanup()

    def run_main(self, lists, argv=()):
        return coverage.main(list(argv), root=self.root, get=lists, now=NOW)

    def test_first_comparison_is_written(self):
        result = self.run_main(Lists({("HB", 0): list_page(["HB1004"]), ("SB", 0): list_page(["SB2", "SB14"])}))
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["checked"], stamp(0))
        self.assertEqual(result["kinds"], list(coverage.KINDS), "it says which kinds it read in full")
        self.assertEqual(result["delayed"], [{"bill_id": "SB14", "first_seen": stamp(0)}])
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), result)

    def test_runs_once_a_day_unless_forced(self):
        self.path.write_text(json.dumps({**coverage.EMPTY, "checked": stamp(2), "status": "ok"}), encoding="utf-8")
        lists = Lists({})
        self.assertEqual(self.run_main(lists)["checked"], stamp(2))
        self.assertEqual(lists.urls, [])
        forced = self.run_main(Lists({("HB", 0): list_page(["HB1004"]), ("SB", 0): list_page(["SB2"])}), ["--force"])
        self.assertEqual((forced["checked"], forced["status"]), (stamp(0), "ok"))

    def test_unreadable_lists_keep_the_last_comparison(self):
        last = {**coverage.EMPTY, "checked": stamp(30), "status": "ok", "delayed": [{"bill_id": "SB14", "first_seen": stamp(30)}]}
        self.path.write_text(json.dumps(last), encoding="utf-8")
        result = self.run_main(Lists({("HB", 0): "<title>Down for maintenance</title>"}))
        self.assertEqual(result, {**last, "status": "unavailable", "attempted": stamp(0)})
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), result)

    def test_only_a_complete_traversal_moves_checked_and_first_seen_times_survive_an_outage(self):
        self.run_main(Lists({("HB", 0): list_page(["HB1004"]), ("SB", 0): list_page(["SB2", "SB14"])}))
        half = Lists({("HB", 0): list_page([f"HB{1001 + n}" for n in range(20)], 1, 2), ("SB", 0): list_page(["SB2", "SB14"])})
        broken = coverage.main(["--force"], root=self.root, get=half, now=NOW + timedelta(hours=24))
        self.assertEqual((broken["status"], broken["checked"], broken["delayed"]), ("unavailable", stamp(0), [{"bill_id": "SB14", "first_seen": stamp(0)}]))
        later = coverage.main(["--force"], root=self.root, get=Lists({("HB", 0): list_page(["HB1004"]), ("SB", 0): list_page(["SB2", "SB14"])}),
                              now=NOW + timedelta(hours=50))
        self.assertEqual((later["status"], later["delayed"], later["missing"]), ("ok", [], [{"bill_id": "SB14", "first_seen": stamp(0)}]),
                         "first seen before the outage, so missing after 48 hours")

    def test_lists_that_all_come_back_empty_count_as_unreadable(self):
        result = self.run_main(Lists({}))
        self.assertEqual((result["status"], result["extra"]), ("unavailable", []))

    def test_unreadable_lists_on_the_first_try_find_nothing(self):
        result = self.run_main(Lists({("HB", 0): "<title>Down for maintenance</title>"}))
        self.assertEqual((result["status"], result["checked"], result["delayed"], result["missing"], result["extra"]), ("unavailable", None, [], [], []))


if __name__ == "__main__":
    unittest.main()
