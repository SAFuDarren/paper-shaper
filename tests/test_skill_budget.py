"""Guard the maximum size of the entry loaded on every use."""

from pathlib import Path
import unittest


class SkillBudgetTest(unittest.TestCase):
    def test_skill_entry_character_budget(self):
        path = Path(__file__).resolve().parents[1] / "SKILL.md"
        source = path.read_text(encoding="utf-8")
        self.assertLessEqual(len(source), 3200, "Move task-specific instructions into references.")
        self.assertIn("写图注", source.split("---", 2)[1])
        self.assertIn("--section caption", source)
