"""The home-screen icon (roadmap I12): a 180x180 opaque PNG that every reader page links."""
import re
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TouchIconTest(unittest.TestCase):
    def test_icon_is_an_opaque_180_pixel_png(self):
        data = (ROOT / "apple-touch-icon.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        # Colour type 2 is RGB with no alpha channel: iPhones paint transparent pixels black.
        self.assertEqual(struct.unpack(">IIBB", data[16:26]), (180, 180, 8, 2))

    def test_every_reader_page_links_it(self):
        pages = [ROOT / name for name in ("index.html", "about.html", "guide.html", "classroom.html", "404.html")]
        pages += sorted((ROOT / "bills").glob("*.html"))
        self.assertGreater(len(pages), 4)
        for page in pages:
            self.assertRegex(page.read_text(encoding="utf-8"),
                             re.compile(r'<link rel="apple-touch-icon" href="(?:\./|\.\./)?apple-touch-icon\.png">'), page.name)


if __name__ == "__main__":
    unittest.main()
