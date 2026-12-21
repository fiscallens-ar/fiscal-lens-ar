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
EMPTY_PAGE = "<h2>Search results for:</h2> No bills found with the search options provided."


def list_page(ids, page=1, pages=1):
    rows = "".join(f'<a aria-label="{bill_id} Status History" href="/Bills/Detail?id={bill_id}">Status</a>' for bill_id in ids)
    return f"<h2>Search results for: Bills Range</h2>{rows}<div>Page {page} of {pages}: </div>"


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
        self.assertEqual(coverage.parse_page(list_page(["HB1004", "HB1005"], 1, 2), "HB"), (["HB1004", "HB1005"], 2))

    def test_an_empty_list_is_empty(self):
        self.assertEqual(coverage.parse_page(EMPTY_PAGE, "SJR"), ([], 1))

    def test_a_page_that_isnt_a_list_stops_the_comparison(self):
        for html, kind in (("<title>Search Bills by Range</title>", "HB"), (list_page(["HJR1001"]), "HR"), ("<h2>Search results for:</h2>", "HB")):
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

    def test_lists_that_all_come_back_empty_count_as_unreadable(self):
        result = self.run_main(Lists({}))
        self.assertEqual((result["status"], result["extra"]), ("unavailable", []))

    def test_unreadable_lists_on_the_first_try_find_nothing(self):
        result = self.run_main(Lists({("HB", 0): "<title>Down for maintenance</title>"}))
        self.assertEqual((result["status"], result["checked"], result["delayed"], result["missing"], result["extra"]), ("unavailable", None, [], [], []))


if __name__ == "__main__":
    unittest.main()
