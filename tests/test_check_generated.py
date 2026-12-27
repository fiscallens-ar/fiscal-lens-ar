"""Tests for scripts/check_generated.py (roadmap L13): generated pages that fell behind their data are caught."""

import contextlib
import io
import json
import shutil
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import build_bill_pages  # noqa: E402
import build_feed  # noqa: E402
import build_text_index  # noqa: E402
import check_generated as check  # noqa: E402

BILLS = ("HB1008", "HB1014", "SB10")


class CheckGeneratedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Three real bills, their details and reviews, with every generated file built from them, and the site's pages."""
        cls.fixture = Path(tempfile.mkdtemp())
        data = cls.fixture / "data"
        (data / "details").mkdir(parents=True)
        bills = [bill for bill in json.loads((REPO / "data" / "bills.json").read_text(encoding="utf-8")) if bill["bill_id"] in BILLS]
        (data / "bills.json").write_text(json.dumps(bills, indent=2), encoding="utf-8")
        shutil.copyfile(REPO / "data" / "meta.json", data / "meta.json")
        reviews = json.loads((REPO / "data" / "reviews.json").read_text(encoding="utf-8"))
        reviews["summaries"] = {bill: review for bill, review in reviews["summaries"].items() if bill in BILLS}
        (data / "reviews.json").write_text(json.dumps(reviews, indent=2), encoding="utf-8")
        for bill in BILLS:
            shutil.copyfile(REPO / "data" / "details" / f"{bill}.json", data / "details" / f"{bill}.json")
        with contextlib.redirect_stdout(io.StringIO()):
            build_text_index.main(data)
            build_feed.main(data)
            build_bill_pages.main(cls.fixture)
        for name in ("index.html", "about.html", "guide.html", "404.html", "app.js"):
            shutil.copyfile(REPO / name, cls.fixture / name)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.fixture)

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()) / "site"
        shutil.copytree(self.fixture, self.root)
        self.addCleanup(shutil.rmtree, self.root.parent)

    def edit(self, name, old, new):
        path = self.root / name
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count(old), 1, f"{old!r} in {name}")
        path.write_text(text.replace(old, new), encoding="utf-8", newline="")

    def files(self):
        return {path.relative_to(self.root).as_posix(): path.read_bytes() for path in self.root.rglob("*") if path.is_file()}

    def test_matching_files_pass_offline_and_nothing_is_written(self):
        before = self.files()
        with mock.patch.object(socket.socket, "connect", side_effect=AssertionError("the check must not use the network")):
            self.assertEqual(check.problems(self.root), [])
            self.assertEqual(check.rebuilt(self.root), check.rebuilt(self.root))
        self.assertEqual(self.files(), before)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(check.main(self.root), 0)
        self.assertIn("Generated files match their data", out.getvalue())

    def test_a_crlf_checkout_matches_too(self):
        for path in self.root.rglob("*"):
            if path.is_file():
                path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.assertEqual(check.problems(self.root), [])

    def test_a_changed_review_names_the_page_and_its_generator(self):
        reviews = json.loads((self.root / "data" / "reviews.json").read_text(encoding="utf-8"))
        checked = next(bill for bill in BILLS if "checked it against the official bill page" in (self.root / "bills" / f"{bill}.html").read_text(encoding="utf-8"))
        reviews["summaries"][checked]["date"] = "2026-12-02"
        (self.root / "data" / "reviews.json").write_text(json.dumps(reviews), encoding="utf-8")
        before = self.files()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(check.main(self.root), 1)
        self.assertEqual(out.getvalue().splitlines(), [f"bills/{checked}.html is missing or out of date: run python scripts/build_bill_pages.py"])
        self.assertEqual(self.files(), before)

    def test_a_page_for_no_bill_is_named(self):
        shutil.copyfile(self.root / "bills" / "SB10.html", self.root / "bills" / "SB9999.html")
        self.assertEqual(check.problems(self.root), ["bills/SB9999.html is for no bill in data/bills.json: delete it"])

    def test_a_missing_page_or_sitemap_entry_names_their_generator(self):
        (self.root / "bills" / "HB1014.html").unlink()
        self.edit("sitemap.xml", "  <url><loc>https://fiscallens-ar.github.io/fiscal-lens-ar/bills/SB10.html</loc>", "  <url><loc>https://fiscallens-ar.github.io/fiscal-lens-ar/bills/SB1.html</loc>")
        self.assertEqual(check.problems(self.root), ["bills/HB1014.html and sitemap.xml are missing or out of date: run python scripts/build_bill_pages.py"])

    def test_changed_data_names_each_generator_behind_it(self):
        bills = json.loads((self.root / "data" / "bills.json").read_text(encoding="utf-8"))
        next(bill for bill in bills if bill["bill_id"] == "SB10")["last_action_date"] = "2026-12-15"
        (self.root / "data" / "bills.json").write_text(json.dumps(bills), encoding="utf-8")
        found = check.problems(self.root)
        self.assertIn("data/bills.html is missing or out of date: run python scripts/build_text_index.py", found)
        self.assertIn("bills/SB10.html and sitemap.xml are missing or out of date: run python scripts/build_bill_pages.py", found)

    def test_a_broken_guide_anchor_is_named_wherever_it_is_linked(self):
        self.edit("guide.html", 'id="committee-visit"', 'id="committee-visits"')
        self.assertEqual(check.problems(self.root), [
            "guide.html links to #committee-visit, but guide.html has no id \"committee-visit\"",
            "app.js links to ./guide.html#committee-visit, but guide.html has no id \"committee-visit\"",
        ])

    def test_a_link_to_a_missing_page_or_a_repeated_id(self):
        self.edit("about.html", "</main>", '<a href="./glossary.html#terms">Terms</a> <span id="privacy"></span></main>')
        self.assertEqual(check.problems(self.root), [
            "about.html repeats the id privacy, so a link to it can land on the wrong one",
            "about.html links to ./glossary.html#terms, but there's no such page",
        ])


if __name__ == "__main__":
    unittest.main()
