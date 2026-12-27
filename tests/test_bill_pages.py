"""Tests for scripts/build_bill_pages.py (roadmap K07): static pages a crawler reads without JavaScript."""

import json
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_bill_pages as pages  # noqa: E402
import record_reviews  # noqa: E402
from build_text_index import day_text  # noqa: E402


class Head(HTMLParser):
    """Collects what a crawler without JavaScript sees: title, meta tags, links and scripts."""

    def __init__(self):
        super().__init__()
        self.title, self.meta, self.links, self.hrefs, self.scripts, self._in_title = "", {}, {}, [], 0, False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            self.meta[attrs.get("name") or attrs.get("property")] = attrs.get("content")
        elif tag == "link":
            self.links[attrs.get("rel")] = attrs.get("href")
        elif tag == "a":
            self.hrefs.append(attrs.get("href"))
        elif tag == "script":
            self.scripts += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def read(html):
    head = Head()
    head.feed(html)
    return head


BILL = {"bill_id": "HB1008", "title": "To amend the sales tax on groceries", "status": "Introduced",
        "last_action": "Read first time, rules suspended, read second time, referred to REVENUE & TAXATION",
        "last_action_date": "2026-12-01", "last_action_chamber": "House", "sponsors": ["Rep. Example"]}


class BillPageTest(unittest.TestCase):
    def test_crawler_reads_title_status_date_and_source(self):
        html = pages.page(BILL)
        head = read(html)
        self.assertEqual(head.scripts, 0)
        self.assertEqual(head.title, "HB 1008 (Arkansas, 2027): To amend the sales tax on groceries · FiscalLens AR")
        self.assertIn("Introduced", head.meta["description"])
        self.assertIn(day_text("2026-12-01"), head.meta["description"])
        self.assertEqual(head.links["canonical"], pages.SITE + "bills/HB1008.html")
        self.assertEqual(head.meta["og:url"], head.links["canonical"])
        self.assertIn("https://arkleg.state.ar.us/Bills/Detail?id=hb1008&chamber=House&ddBienniumSession=2027%2F2027R", head.hrefs)
        self.assertIn("../?bill=HB1008", head.hrefs)  # the app's existing query-string link
        self.assertIn("House: “Read first time", html)
        self.assertNotRegex(html, r"fonts\.(googleapis|gstatic)\.com")  # its typefaces come with ../styles.css (L14)

    def test_two_bills_have_distinct_previews(self):
        other = {**BILL, "bill_id": "SB9", "title": "To create a rural broadband grant", "status": "Passed",
                 "last_action_date": "2026-12-15"}
        first, second = read(pages.page(BILL)), read(pages.page(other))
        self.assertNotEqual(first.meta["description"], second.meta["description"])
        self.assertNotEqual(first.meta["og:title"], second.meta["og:title"])
        self.assertTrue(second.meta["description"].startswith("SB 9 in the 2027 Arkansas regular session: Passed"))

    def test_previews_lead_with_the_bill_and_a_short_official_subject(self):
        # Roadmap K14: short, long, identical and escaped titles, as link and search previews show them.
        clauses = ("To Create The Jacksyn Act; To Establish Youth Firework Protection Measures In This State; To Increase "
                   "The Age To Purchase Fireworks; And To Require Adult Supervision Of Minors Using Fireworks.")
        one_clause = ("To Amend The Law Regarding The Rights Of Property Owners' Associations And Homeowners' Associations "
                      "In Relation To The Sale Of Tax-delinquent Land.")
        marks = 'To Rename "Big" & <Small> Things & Others Across The State For Fairness & Clarity & Responsibility In Records'
        for bill_id, title, subject in [
            ("HB1008", BILL["title"], BILL["title"]),
            ("HB1006", clauses, "To Create The Jacksyn Act; To Establish Youth Firework Protection Measures In This State"),
            ("HB1004", one_clause, "To Amend The Law Regarding The Rights Of Property Owners' Associations And Homeowners'…"),
            ("SB9", marks, 'To Rename "Big" & <Small> Things & Others Across The State For Fairness & Clarity…'),
        ]:
            with self.subTest(bill_id):
                html = pages.page({**BILL, "bill_id": bill_id, "title": title})
                head, shown = read(html), pages.BILL_ID.sub(r"\1 \2", bill_id)
                self.assertEqual(head.meta["og:title"], f"{shown} (Arkansas, 2027): {subject}")
                self.assertEqual(head.title, f"{shown} (Arkansas, 2027): {subject} · FiscalLens AR")
                self.assertLessEqual(len(subject), 90)
                if subject.endswith("…"):  # cut where a word ends, never inside one
                    self.assertTrue(title.startswith(subject[:-1]) and title[len(subject) - 1] in " ;,&")
                self.assertTrue(head.meta["description"].startswith(f"{shown} in the 2027 Arkansas regular session: "))
                self.assertEqual(head.links["canonical"], f"{pages.SITE}bills/{bill_id}.html")  # no canonical changes
                self.assertIn(f'<p class="about-lead">{pages.text(title)}</p>', html)  # the full legal title stays
                start = html.index("<head>")
                self.assertEqual(re.findall(r"&(?!(?:amp|lt|gt|quot|#x27);)", html[start:html.index("</head>")]), [])
        same = [read(pages.page({**BILL, "bill_id": bill_id, "title": clauses})) for bill_id in ("HB1006", "HB1007")]
        for key in ("og:title", "description"):
            self.assertNotEqual(same[0].meta[key], same[1].meta[key])
        self.assertNotEqual(same[0].title, same[1].title)

    def test_an_act_number_is_in_the_preview_and_the_status_line(self):
        html = pages.page({**BILL, "status": "Passed", "act_number": 12})
        self.assertIn("Passed, Act 12 of 2027", read(html).meta["description"])
        self.assertIn("<strong>Status:</strong> Passed, Act 12 of 2027", html)

    def test_title_is_escaped(self):
        html = pages.page({**BILL, "title": 'Quotes " and <script>alert(1)</script>'})
        self.assertNotIn("<script>", html)
        self.assertEqual(read(html).scripts, 0)
        self.assertIn("&lt;script&gt;", html)

    def test_summary_and_ai_note_only_when_a_summary_exists(self):
        self.assertNotIn("In plain English", pages.page(BILL))
        html = pages.page({**BILL, "what_it_does": "Cuts the state sales tax on groceries."})
        self.assertIn("In plain English", html)
        self.assertIn(pages.text(pages.AI_NOTE), html)
        from_text = pages.page({**BILL, "what_it_does": "Cuts the tax.", "summary_basis": "bill_text"})
        self.assertIn(pages.AI_TEXT_NOTE, from_text)
        self.assertNotIn("title and short official description only", from_text)

    def test_a_changed_or_held_bills_earlier_summary_is_dated_history(self):
        claim = "Would ban purple zebras statewide."
        old = {**BILL, "what_it_does": claim, "summary_status": "pending", "summary_basis": "bill_text",
               "summary_generated": "2026-12-21", "summary_input_hash": "h", "summary_text_id": 3}
        for bill, reason in [(old, pages.PENDING), ({**old, "summary_hold": "text_versions"}, pages.HELD)]:
            with self.subTest(hold=bool(bill.get("summary_hold"))):
                html = pages.page(bill)
                before, _, history = html.partition("<details>")
                self.assertNotIn("zebras", before)  # not as the current answer, nor in the preview
                self.assertIn(pages.text(reason), before)
                self.assertIn("Earlier summary written Dec 21, 2026, from before the bill's latest change", history)
                self.assertIn(claim, history.partition("</details>")[0])
                self.assertNotIn("checked", html)  # no person's check carries over (K09)
                self.assertIn("../?bill=HB1008", read(html).hrefs)  # the source stays usable
        # Once rewritten, the summary is the current answer again.
        self.assertNotIn("<details>", pages.page({key: value for key, value in old.items() if key != "summary_status"}))

    def test_a_checked_summary_names_the_check_and_still_says_ai_wrote_it(self):
        bill = {**BILL, "what_it_does": "Cuts the state sales tax on groceries."}
        review = {"date": "2026-12-21", "evidence": "x"}
        self.assertIn(pages.text(f"{pages.FROM_TITLE} The person who runs FiscalLens checked it against the official bill page "
                                 f"on Dec 21, 2026. {pages.CHECK_IT}"), pages.page(bill, review, "current"))
        self.assertEqual(pages.summary_note({**bill, "summary_basis": "bill_text"}, review, "current"),
                         "Written by AI from the bill's full text. The person who runs FiscalLens checked it against the "
                         "official bill page on Dec 21, 2026. Check the official bill page before relying on it.")
        self.assertEqual(pages.summary_note({**bill, "summary_basis": "bill_text"}, review, "wording"),
                         "Written by AI from the bill's full text. The person who runs FiscalLens checked this wording on "
                         "Dec 21, 2026, but that older check didn't record which version of the bill it was made against. "
                         "Check the official bill page before relying on it.")
        self.assertNotIn("checked it", pages.page(bill))
        self.assertNotIn("checked", pages.page(bill, review))  # a review that isn't current or older adds nothing

    def test_main_marks_only_bills_whose_check_still_stands(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "data").mkdir()
            checked = {**BILL, "what_it_does": "Cuts the tax.", "summary_input_hash": "aaaa"}
            rewritten = {**checked, "bill_id": "SB9", "what_it_does": "Cuts the tax by half."}
            new_text = {**checked, "bill_id": "SB10", "summary_input_hash": "bbbb"}
            older = {**checked, "bill_id": "SB11"}
            (root / "data" / "bills.json").write_text(json.dumps([checked, rewritten, new_text, older]), encoding="utf-8")
            (root / "data" / "meta.json").write_text(json.dumps({"session": {"id": 2284}}), encoding="utf-8")
            review = {"date": "2026-12-21", "evidence": record_reviews.evidence(checked, 2284)}
            wording = {"date": "2026-12-21", "fingerprint": record_reviews.reviewed_fingerprint(checked)}
            (root / "data" / "reviews.json").write_text(json.dumps({"version": 2, "summaries": {
                "HB1008": review, "SB9": review, "SB10": review, "SB11": wording}}), encoding="utf-8")
            pages.main(root)
            page = lambda bill_id: (root / "bills" / f"{bill_id}.html").read_text(encoding="utf-8")  # noqa: E731
            self.assertIn("checked it against the official bill page on Dec 21, 2026", page("HB1008"))
            self.assertNotIn("checked", page("SB9"))
            self.assertNotIn("checked", page("SB10"))  # the same wording, from another version of the text
            self.assertIn("checked this wording on Dec 21, 2026, but that older check", page("SB11"))

    def test_description_is_capped(self):
        text = pages.description({**BILL, "title": "word " * 200}, "HB 1008")
        self.assertLessEqual(len(text), 300)
        self.assertTrue(text.endswith("…"))

    def test_sitemap_lists_pages_with_valid_dates_only(self):
        xml = pages.sitemap([BILL, {**BILL, "bill_id": "SB9", "last_action_date": "soon"}])
        self.assertIn(f"<loc>{pages.SITE}bills/HB1008.html</loc><lastmod>2026-12-01</lastmod>", xml)
        self.assertIn(f"<loc>{pages.SITE}bills/SB9.html</loc></url>", xml)
        self.assertIn(f"<loc>{pages.SITE}</loc>", xml)

    def test_main_writes_a_page_per_bill_and_the_sitemap(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "data").mkdir()
            (root / "data" / "bills.json").write_text(json.dumps([BILL, {**BILL, "bill_id": "../evil"}]), encoding="utf-8")
            pages.main(root)
            self.assertEqual(sorted(path.name for path in (root / "bills").iterdir()), ["HB1008.html"])
            self.assertIn("bills/HB1008.html", (root / "sitemap.xml").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
