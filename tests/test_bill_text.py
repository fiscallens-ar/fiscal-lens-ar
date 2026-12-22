"""Roadmap A03: the model reads a bill's whole text, or none of it.

tests/fixtures/HB1014.pdf is the filed HB 1014 exactly as LegiScan serves it:
two pages, with struck and underlined wording, and its last section on page 2.
"""
import base64
import hashlib
import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fetch_bills as fixtures  # same offline LegiScan, model and isolated files
import bill_text
import fetch_bills

HB1014 = (Path(__file__).resolve().parent / "fixtures" / "HB1014.pdf").read_bytes()
TEXT = "SECTION 1. Arkansas Code is amended to add a new rule.\nSECTION 2. This act is effective on July 1, 2027."


def envelope(data, mime="text/plain", doc_id=31, bill_id=1001):
    """A getBillText answer and the matching text version from getBill."""
    md5 = hashlib.md5(data).hexdigest()
    document = {"doc_id": doc_id, "bill_id": bill_id, "mime": mime, "text_size": len(data),
                "text_hash": md5, "doc": base64.b64encode(data).decode()}
    return document, {"doc_id": doc_id, "date": "2027-01-12", "type": "Introduced", "text_hash": md5}


@unittest.skipUnless(importlib.util.find_spec("pdfminer"), "pdfminer.six is in requirements.txt")
class PdfTest(unittest.TestCase):
    def test_the_fixture_is_the_document_legiscan_fingerprinted(self):
        self.assertEqual(hashlib.md5(HB1014).hexdigest(), "e3b775759d516d08aedd4c1be692c2ae")

    def test_every_page_is_read_with_removed_and_added_words_marked(self):
        text = bill_text.read_document(*envelope(HB1014, "application/pdf"), 1001)
        self.assertIn("[Page 2]", text)
        self.assertIn("calendar year[deleted], not to exceed three percent (3%)[/deleted].", text)
        self.assertIn("[added]West South Central division of the South region[/added]", text)
        self.assertIn("for tax years beginning on or after January 1, 2027.[/added]", text, "the last provision")

    def test_a_cut_off_pdf_is_refused(self):
        with self.assertRaisesRegex(bill_text.IncompleteText, "incomplete PDF"):
            bill_text.read_document(*envelope(HB1014[:-2000], "application/pdf"), 1001)


class EnvelopeTest(unittest.TestCase):
    def test_a_document_is_read_only_if_it_is_the_version_named(self):
        document, latest = envelope(TEXT.encode())
        self.assertEqual(bill_text.read_document(document, latest, 1001), TEXT)
        for problem, (doc, text_version, bill_id) in {
            "another bill's document": (document, latest, 1002),
            "another version": (document, {**latest, "doc_id": 32}, 1001),
            "a changed file": (document, {**latest, "text_hash": "0" * 32}, 1001),
            "a short download": ({**document, "text_size": len(TEXT) + 1}, latest, 1001),
            "an unknown format": ({**document, "mime": "application/msword"}, latest, 1001),
        }.items():
            with self.subTest(problem), self.assertRaises(bill_text.IncompleteText):
                bill_text.read_document(doc, text_version, bill_id)

    def test_an_unreadable_page_refuses_the_whole_text(self):
        document, latest = envelope(f"{TEXT}\fSECTION 3. (cid:12)(cid:14)".encode())
        with self.assertRaisesRegex(bill_text.IncompleteText, "page 2 has missing or unreadable text"):
            bill_text.read_document(document, latest, 1001)


class TextLegiScan(fixtures.FakeLegiScan):
    """The fake LegiScan, also answering getBillText."""

    def __init__(self, *args, documents=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.documents = documents or {}

    def __call__(self, op, key, **params):
        if op != "getBillText":
            return super().__call__(op, key, **params)
        self.calls.append((op, params))
        if params["id"] not in self.documents:
            raise fetch_bills.LegiScanError("LegiScan getBillText failed after 3 attempts (Timeout)")
        return {"status": "OK", "text": self.documents[params["id"]]}

    def text_fetches(self):
        return [params["id"] for op, params in self.calls if op == "getBillText"]


class SyncWithTextTest(fixtures.SyncTestCase):
    def reading(self):
        seen = []

        def summarize(title, description, bill_id, key, excerpt=""):
            seen.append(excerpt)
            return fixtures.good_summary(title, description, bill_id, key)
        return summarize, seen

    def test_a_changed_bill_is_summarized_from_its_whole_text(self):
        document, version = envelope(TEXT.encode())
        fake = TextLegiScan([fixtures.SESSION], {"0": fixtures.master_entry("HB1", "h1")},
                            extra={"HB1": {"texts": [version]}}, documents={31: document})
        summarize, seen = self.reading()
        result = self.run_sync(fake, summarize=summarize, include_text=True)
        record = self.bills()["HB1"]
        self.assertEqual(seen, [TEXT])
        self.assertEqual((record["summary_basis"], record["summary_text_id"]), ("bill_text", 31))
        self.assertEqual(result["detail_calls"], 2, "the text is one more request in the LegiScan budget")

    def test_a_text_that_cant_be_read_in_full_is_never_sent(self):
        document, version = envelope(f"{TEXT}\f(cid:12)".encode())
        fake = TextLegiScan([fixtures.SESSION], {"0": fixtures.master_entry("HB1", "h1")},
                            extra={"HB1": {"texts": [version]}}, documents={31: document})
        summarize, seen = self.reading()
        self.run_sync(fake, summarize=summarize, include_text=True)
        record = self.bills()["HB1"]
        self.assertEqual(seen, [""])
        self.assertEqual(record["summary_basis"], "title_description", "labeled as written from the title")
        self.assertNotIn("summary_text_id", record)

    def test_no_text_is_fetched_once_the_legiscan_budget_is_spent(self):
        document, version = envelope(TEXT.encode())
        fake = TextLegiScan([fixtures.SESSION], {"0": fixtures.master_entry("HB1", "h1")},
                            extra={"HB1": {"texts": [version]}}, documents={31: document})
        summarize, seen = self.reading()
        self.run_sync(fake, summarize=summarize, include_text=True, max_detail_calls=1)
        self.assertEqual((fake.text_fetches(), seen), ([], [""]))

    def test_an_older_summary_is_rewritten_from_the_text_its_details_name(self):
        document, version = envelope(TEXT.encode())
        master = {"0": fixtures.master_entry("HB1", "h1")}
        self.run_sync(TextLegiScan([fixtures.SESSION], master, extra={"HB1": {"texts": [version]}}))
        older = {key: value for key, value in self.bills()["HB1"].items() if key not in fetch_bills.PROVENANCE_KEYS}
        self.data.write_text(fetch_bills.serialize([older]), encoding="utf-8")

        fake = TextLegiScan([fixtures.SESSION], master, documents={31: document})
        summarize, seen = self.reading()
        result = self.run_sync(fake, summarize=summarize, include_text=True, now="2027-01-06T12:00:00Z")
        record = self.bills()["HB1"]
        self.assertEqual((seen, result["refreshed"]), ([TEXT], 1))
        self.assertEqual((record["summary_basis"], record["summary_text_id"]), ("bill_text", 31))
        self.assertEqual((fake.bill_fetches(), fake.text_fetches()), ([], [31]), "only the text is requested")

        self.run_sync(fake, summarize=summarize, include_text=True, now="2027-01-06T18:00:00Z")
        self.assertEqual(len(seen), 1, "a summary from the current prompt and text isn't rewritten")

    def test_an_older_summary_waits_for_a_run_that_can_fetch_its_text(self):
        _, version = envelope(TEXT.encode())
        master = {"0": fixtures.master_entry("HB1", "h1")}
        self.run_sync(TextLegiScan([fixtures.SESSION], master, extra={"HB1": {"texts": [version]}}))
        older = {key: value for key, value in self.bills()["HB1"].items() if key not in fetch_bills.PROVENANCE_KEYS}
        self.data.write_text(fetch_bills.serialize([older]), encoding="utf-8")

        summarize, seen = self.reading()
        fake = TextLegiScan([fixtures.SESSION], master)  # every getBillText times out
        self.run_sync(fake, summarize=summarize, include_text=True, now="2027-01-06T12:00:00Z")
        self.run_sync(fake, summarize=summarize, include_text=True, max_detail_calls=0, now="2027-01-06T18:00:00Z")
        self.assertEqual((seen, fake.text_fetches()), ([], [31]), "never rewritten from the title alone instead")
        self.assertEqual(self.bills()["HB1"], older)


if __name__ == "__main__":
    unittest.main()
