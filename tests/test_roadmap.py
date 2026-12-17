"""Tests use disposable copies and never change the working checklist."""
import tempfile
import unittest
from pathlib import Path

from scripts.roadmap import ROADMAP, parse, select, set_done, summary


class RoadmapTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "roadmap.md"
        self.data = ROADMAP.read_bytes().replace(b"- [x]", b"- [ ]").replace(b"- [X]", b"- [ ]")
        self.path.write_bytes(self.data)
        self.tasks = parse(self.data)

    def test_plan_and_prerequisites(self):
        self.assertGreaterEqual(len(self.tasks), 50)
        self.assertEqual(len(self.tasks), self.data.count(b"- [ ] **"))
        self.assertEqual([t.priority for t in select(self.tasks)], list(range(1, len(self.tasks) + 1)))
        for task in self.tasks.values():
            self.assertTrue(task.description and task.check)
            self.assertLess(task.low, task.high)
            for key in task.needs:
                self.assertLess(self.tasks[key].priority, task.priority)

    def test_check_and_reopen_only_changes_mark(self):
        original = self.data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        self.path.write_bytes(original)
        set_done(self.path, "A01", True)
        set_done(self.path, "A01", True)
        self.assertEqual(self.path.read_bytes(), original.replace(b"[ ] **A01", b"[x] **A01"))
        self.assertEqual(summary(parse(self.path.read_bytes()))[1], 1 / len(self.tasks))
        set_done(self.path, "A01", False)
        self.assertEqual(self.path.read_bytes(), original)

    def test_save_preserves_other_changes_and_rejects_stale_task(self):
        set_done(self.path, "A01", True)
        set_done(self.path, "A02", True, self.tasks["A02"])
        self.assertEqual(len(select(parse(self.path.read_bytes()), status="Complete")), 2)
        with self.assertRaises(ValueError):
            set_done(self.path, "A01", True, self.tasks["A01"])
        with self.assertRaises(ValueError):
            set_done(self.path, "Z00", True)

    def test_reject_malformed_input(self):
        for invalid in (b"", self.data.replace(b"**A01**", b"**A02**"),
                        self.data.replace(b"  - **Complete when**", b"Unclear", 1)):
            self.path.write_bytes(invalid)
            with self.assertRaises(ValueError):
                set_done(self.path, "A01", True)
            self.assertEqual(self.path.read_bytes(), invalid)

    def test_search_sort_and_ready(self):
        self.assertEqual(select(self.tasks, "sb9 before")[0].id, "B01")
        self.assertNotIn(self.tasks["A02"], select(self.tasks, status="Ready"))
        set_done(self.path, "A01", True)
        self.assertIn(self.tasks["A02"], select(parse(self.path.read_bytes()), status="Ready"))
        by_cost = select(self.tasks, order="Fewest tokens")
        self.assertEqual([t.high for t in by_cost], sorted(t.high for t in by_cost))
        by_level = select(self.tasks, order="Hardest first")
        self.assertEqual([t.difficulty for t in by_level], sorted((t.difficulty for t in by_level), reverse=True))


if __name__ == "__main__":
    unittest.main()
