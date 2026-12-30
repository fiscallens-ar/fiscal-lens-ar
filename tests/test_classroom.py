"""The classroom exercise (roadmap J06): two official links, a dated answer key, nothing to sign in to or submit."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "classroom.html").read_text(encoding="utf-8")


class ClassroomExerciseTest(unittest.TestCase):
    def test_links_both_official_bill_pages(self):
        for bill in ("hb1006", "hb1007"):
            self.assertIn(f'href="https://arkleg.state.ar.us/Bills/Detail?id={bill}&amp;chamber=House&amp;ddBienniumSession=2027%2F2027R"', PAGE)

    def test_answer_key_is_dated_and_folded(self):
        key = re.search(r'<details class="answer-key">(.*?)</details>', PAGE, re.S)
        self.assertIsNotNone(key)
        self.assertIn("as filed on November 20, 2026", key.group(1))
        self.assertRegex(key.group(1), r"official\s+pages on December 29, 2026")

    def test_nothing_to_fill_in_online_or_sign_in_to(self):
        for tag in ("<form", "<input", "<textarea", "<select", "<script src"):
            self.assertNotIn(tag, PAGE)

    def test_students_are_never_asked_for_a_position(self):
        exercise = PAGE[PAGE.index('id="exercise"'):PAGE.index('class="answer-key-section"')].lower()
        for word in ("agree", "opinion", "support", "oppose", "favor", "should"):
            self.assertNotIn(word, exercise)

    def test_guide_and_sitemap_lead_to_it(self):
        self.assertIn('href="./classroom.html"', (ROOT / "guide.html").read_text(encoding="utf-8"))
        self.assertIn("classroom.html</loc>", (ROOT / "sitemap.xml").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
