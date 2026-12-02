"""Guard the maximum size of the entry loaded on every use."""

from pathlib import Path
import unittest


class SkillBudgetTest(unittest.TestCase):
    def test_skill_entry_character_budget(self):
        path = Path(__file__).resolve().parents[1] / "SKILL.md"
        self.assertLessEqual(len(path.read_text(encoding="utf-8")), 3200,
                             "Move task-specific instructions into references.")
