"""The custom 404 page (roadmap J12). GitHub Pages serves it at any missing address, at any depth, so every link on it
must reach a real page wherever it's served, with scripts on or off."""

import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://fiscallens-ar.github.io/fiscal-lens-ar/"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.robots = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])
        if tag == "meta" and attrs.get("name") == "robots":
            self.robots = attrs.get("content")


class NotFoundPageTest(unittest.TestCase):
    def setUp(self):
        self.page = Page()
        self.page.feed((ROOT / "404.html").read_text(encoding="utf-8"))

    def test_every_link_reaches_a_real_page_from_any_missing_address(self):
        # Two depths under the production path, and the site served at a root. Resolved without the <base> the
        # page's script adds, as with scripts off; with them on it changes nothing, since no link is relative.
        missing = [f"{SITE}some/missing/link", f"{SITE}a/b/c/d/old.html", "http://127.0.0.1:8000/some/missing/link"]
        self.assertGreaterEqual(len(self.page.links), 5)
        for address in missing:
            for href in self.page.links:
                url = urljoin(address, href)
                if url.startswith(SITE):
                    path = urlsplit(url).path[len(urlsplit(SITE).path):] or "index.html"
                    self.assertTrue((ROOT / path).is_file(), f"{href} from {address} goes to {url}, which isn't a page")
                else:
                    self.assertFalse(urlsplit(url).netloc in ("127.0.0.1:8000", "fiscallens-ar.github.io"), f"{href} from {address} goes to {url}")

    def test_it_offers_the_list_the_guide_and_the_plain_list_and_stays_out_of_search_results(self):
        for page in ("", "guide.html", "data/bills.html"):
            self.assertIn(SITE + page, self.page.links)
        self.assertEqual(self.page.robots, "noindex")


if __name__ == "__main__":
    unittest.main()
