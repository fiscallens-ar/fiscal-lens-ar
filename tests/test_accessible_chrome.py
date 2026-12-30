"""Two fixes from the second reader red-team pass (roadmap J15, J16)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = [ROOT / name for name in ("index.html", "about.html", "guide.html", "classroom.html", "404.html", "data/bills.html")]
PAGES += sorted((ROOT / "bills").glob("*.html"))


class BrandLabelTest(unittest.TestCase):
    def test_logo_link_name_starts_with_the_words_it_shows(self):
        # WCAG 2.5.3: a voice-control user says what they see, "AR FiscalLens".
        self.assertGreater(len(PAGES), 6)
        for page in PAGES:
            link = re.search(r'<a class="brand"[^>]*aria-label="([^"]+)"[^>]*>(.*?)</a>', page.read_text(encoding="utf-8"), re.S)
            self.assertIsNotNone(link, page.name)
            shown = " ".join(re.sub(r"<[^>]+>", " ", link.group(2)).split())
            self.assertEqual(shown, "AR FiscalLens", page.name)
            self.assertTrue(link.group(1).startswith(shown), f"{page.name}: {link.group(1)!r}")


class ForcedColorsFocusTest(unittest.TestCase):
    def test_search_field_keeps_an_outline_in_forced_colours(self):
        css = (ROOT / "styles.css").read_text(encoding="utf-8")
        blocks = re.findall(r"@media \(forced-colors: active\) \{(.*?)\n\}", css, re.S)
        self.assertTrue(any(re.search(r"\.search-wrap:focus-within\s*\{[^}]*outline:\s*2px solid", block) for block in blocks))


if __name__ == "__main__":
    unittest.main()
