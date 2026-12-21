"""Tests for scripts/check_links.py, the official link check (roadmap L07). No network."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_links as links  # noqa: E402

GOOD = "https://arkleg.state.ar.us/Bills/Detail?id=hb1008&chamber=House&ddBienniumSession=2027%2F2027R"


def arkleg_page(title, session="96th General Assembly - Regular Session, 2027", content=""):
    return (f"<html><head><title>{title} - Arkansas State Legislature</title></head><body>"
            f"<div>Arkansas State Legislature {session}</div>{content}</body></html>").encode()


def ok(body, url=GOOD, content_type="text/html"):
    return (url, 200, content_type, body)


class BillPageTest(unittest.TestCase):
    def test_the_bills_own_2027_page_passes(self):
        page = arkleg_page("HB1008 Bill Information", content="<b>Bill Number:</b> <a>PDF</a> HB1008 <b>Status:</b> Filed")
        self.assertIsNone(links.bill_page_problem("HB1008", ok(page)))

    def test_a_search_page_an_empty_page_and_another_session_are_flagged(self):
        search = arkleg_page("Search Bills", content="Advanced Search")
        empty = arkleg_page("SB9999 Bill Information")
        old = arkleg_page("SB9 Bill Information", "95th General Assembly - Regular Session, 2025", "Bill Number: PDF SB9")
        self.assertEqual(links.bill_page_problem("HB1008", ok(search)), "the search page, not the bill's page")
        self.assertEqual(links.bill_page_problem("SB9999", ok(empty)), "not SB9999's page (no 'Bill Number: SB9999' on it)")
        self.assertEqual(links.bill_page_problem("SB9", ok(old)), "wrong session (the page shows 95th General Assembly - Regular Session, 2025)")
        self.assertEqual(links.bill_page_problem("SB9", ("https://example.com/", 200, "text/html", b"")), "ended up off the official site, at example.com")
        self.assertEqual(links.bill_page_problem("SB9", (GOOD, 404, "text/html", b"")), "HTTP 404")

    def test_one_bills_number_inside_another_doesnt_count(self):
        page = arkleg_page("HB10081 Bill Information", content="Bill Number: PDF HB10081")
        self.assertIsNotNone(links.bill_page_problem("HB1008", ok(page)))


class DocumentTest(unittest.TestCase):
    PDF = "https://arkleg.state.ar.us/Home/FTPDocument?path=%2FBills%2F2027R%2FPublic%2FHB1008.pdf"

    def test_the_bills_2027_pdf_passes_and_others_are_flagged(self):
        self.assertIsNone(links.document_problem("HB1008", ok(b"%PDF-1.7", self.PDF, "application/pdf")))
        old = self.PDF.replace("2027R", "2025R")
        self.assertEqual(links.document_problem("HB1008", ok(b"%PDF-1.7", old, "application/pdf")), "not a 2027 regular session document")
        other = self.PDF.replace("HB1008", "HB1009")
        self.assertEqual(links.document_problem("HB1008", ok(b"%PDF-1.7", other, "application/pdf")), "not a document of HB1008")
        self.assertEqual(links.document_problem("HB1008", ok(b"<html>", self.PDF, "text/html")), "not a PDF")


class RetryTest(unittest.TestCase):
    def test_a_timeout_is_tried_again(self):
        answers = [TimeoutError(), TimeoutError(), ok(b"fine")]

        def get(url):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        waits = []
        response, failure = links.fetch_with_retries(get, GOOD, sleep=waits.append)
        self.assertEqual((response[1], failure, waits), (200, None, [2, 5]))

    def test_a_link_that_never_answers_is_unreachable_not_broken(self):
        def get(url):
            raise TimeoutError()

        response, failure = links.fetch_with_retries(get, GOOD, sleep=lambda seconds: None)
        self.assertEqual((response, failure), (None, "TimeoutError after 3 tries"))


class RunTest(unittest.TestCase):
    def test_a_run_flags_wrong_pages_lists_silent_ones_and_never_touches_the_data(self):
        bills = [
            {"bill_id": "HB1008", "official_url": GOOD},
            {"bill_id": "SB9", "official_url": GOOD.replace("hb1008", "sb9").replace("House", "Senate")},
            {"bill_id": "SB10", "official_url": GOOD.replace("hb1008", "sb10").replace("House", "Senate")},
        ]
        pages = {
            GOOD: ok(arkleg_page("HB1008 Bill Information", content="Bill Number: PDF HB1008")),
            bills[1]["official_url"]: ok(arkleg_page("Search Bills")),
            "https://senate.arkansas.gov/staff/": ("https://senate.arkansas.gov/staff/", 404, "text/html", b""),
        }

        def get(url):
            if url in pages:
                return pages[url]
            raise TimeoutError()  # SB10's page never answers

        with tempfile.TemporaryDirectory() as folder:
            site = Path(folder)
            (site / "guide.html").write_text('<a href="https://senate.arkansas.gov/staff/">staff</a>', encoding="utf-8")
            data = site / "bills.json"
            data.write_text(json.dumps(bills), encoding="utf-8")
            before = data.read_bytes()
            results = links.run(json.loads(before), site / "details", site, get=get, size=10, sleep=lambda seconds: None)
            self.assertEqual(data.read_bytes(), before, "the check never writes the data")
        problems = {(kind, label): problem for kind, label, url, problem in results}
        self.assertIsNone(problems[("bill page", "HB1008")])
        self.assertEqual(problems[("bill page", "SB9")], "the search page, not the bill's page")
        self.assertTrue(problems[("bill page", "SB10")].startswith("unreachable"))
        self.assertEqual(problems[("legislature page", "site link")], "HTTP 404")
        text, code = links.report(results)
        self.assertEqual(code, 1)
        self.assertIn("4 links checked: 1 fine, 2 wrong or broken, 1 didn't answer", text)
        self.assertEqual(links.report([r for r in results if r[1] in ("HB1008", "SB10")])[1], 0, "silence alone doesn't fail the run")


class InputsTest(unittest.TestCase):
    def test_site_links_skip_templates_and_unescape(self):
        with tempfile.TemporaryDirectory() as folder:
            site = Path(folder)
            (site / "app.js").write_text('const A = "https://arkleg.state.ar.us/Calendars";\n'
                                         'const B = `https://arkleg.state.ar.us/Bills/Detail?id=${id}`;', encoding="utf-8")
            (site / "guide.html").write_text('<a href="https://arkleg.state.ar.us/Home/FTPDocument?path=%2Fa&amp;b=1">x</a>.', encoding="utf-8")
            self.assertEqual(links.agency_urls(site), ["https://arkleg.state.ar.us/Calendars",
                                                       "https://arkleg.state.ar.us/Home/FTPDocument?path=%2Fa&b=1"])

    def test_the_daily_sample_comes_round_to_every_bill(self):
        items = list(range(10))
        seen = set()
        for day in range(4):
            seen.update(links.sample(items, 3, day))
        self.assertEqual(seen, set(items))
        self.assertEqual(links.sample(items[:2], 3, 5), [0, 1])

    def test_latest_documents_reads_the_newest_text_and_amendment(self):
        with tempfile.TemporaryDirectory() as folder:
            details = Path(folder)
            (details / "HB1008.json").write_text(json.dumps({
                "texts": [{"date": "2026-12-10", "url": "new"}, {"date": "2026-11-20", "url": "old"}],
                "amendments": [{"date": "", "url": "a1"}]}), encoding="utf-8")
            self.assertEqual(links.latest_documents(details, "HB1008"), ["new", "a1"])
            self.assertEqual(links.latest_documents(details, "SB9"), [], "no detail file yet")


if __name__ == "__main__":
    unittest.main()
