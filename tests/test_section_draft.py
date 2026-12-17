"""Normal stateless writing entry and actual single-section delivery checks."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "scripts" / "framework.py"
GOAL = ("用英文按背景–方法–结果–结论四句写一个摘要，最多65词，"
        "必须包括“paired trials”，不能说“superior”，只交正文。")


class SectionDraft(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.draft = self.root / "单节 text.txt"

    def call(self, goal, *flags, section="abstract", task="writing", code=0):
        cmd = [sys.executable, "-B", str(CLI), "plan-task", "--task", task, "--goal", goal, "--compact", *flags]
        if section:
            cmd.extend(["--section", section])
        done = subprocess.run(cmd, cwd=self.root, capture_output=True, text=True, encoding="utf-8", timeout=45)
        self.assertEqual(done.returncode, code, done.stderr or done.stdout)
        return json.loads(done.stderr if code == 2 else done.stdout)

    def readback(self, text, goal=GOAL, **kwargs):
        self.draft.write_text(text, encoding="utf-8")
        return self.call(goal, "--draft-file", self.draft.name, **kwargs)

    def test_goal_constraints_and_two_actual_draft_results_are_scoped(self):
        checks = {"max_words": 65, "require": ["paired trials"], "forbid": ["superior"]}
        for series in ("背景–方法–结果–结论", "目的→设计→发现→意义", "问题/假设/方法/讨论"):
            with self.subTest(series=series):
                planned = self.call(GOAL.replace("背景–方法–结果–结论", series))
                self.assertEqual(planned["writing_requirements"]["checks"], checks)
                self.assertEqual(planned["writing_requirements"]["unverified"], [])
                self.assertIn("templates", planned)

        invalid = self.readback("superior " * 66, code=1)
        self.assertEqual(invalid["constraint_status"], "revise")
        failed = invalid["constraint_result"]["failures"]
        self.assertIn({"max_words": 65, "actual": 66}, failed)
        self.assertIn({"missing_text": "paired trials"}, failed)
        self.assertIn({"unexpected_text": "superior"}, failed)
        text = "Editors designed paired trials. The tests measured calibration. Paired settings limited drift. Results varied."
        passed = self.readback(text)
        self.assertEqual(passed["constraint_status"], "passed")
        self.assertTrue(passed["writer_review_required"])
        self.assertEqual(passed["draft_sha256"], hashlib.sha256(self.draft.read_bytes()).hexdigest())
        self.assertNotIn(text, json.dumps(passed, ensure_ascii=False))
        self.assertNotIn("templates", passed)
        self.assertEqual(list(self.root.iterdir()), [self.draft])

    def test_inferred_scope_is_identical_for_planning_and_readback(self):
        for task, goal in (
            ("writing", GOAL),
            ("revise", 'Rewrite only the abstract. Keep "paired trials" and use at most 65 words.'),
        ):
            with self.subTest(task=task):
                planned = self.call(goal, task=task, section=None)
                self.assertEqual(planned["section"], "abstract")
                failed = self.readback("No required wording.", goal, task=task, section=None, code=1)
                self.assertEqual(failed["constraint_status"], "revise")
                self.assertEqual(failed["constraint_result"]["failures"], [{"missing_text": "paired trials"}])
                passed = self.readback("The approach used paired trials.", goal, task=task, section=None)
                self.assertEqual(passed["constraint_status"], "passed")
                self.assertEqual(passed["writing_requirements"]["checks"], planned["writing_requirements"]["checks"])
        for goal in ("Give me an outline for the methods section.", "先别写，讨论一下怎么安排。"):
            with self.subTest(goal=goal):
                response = self.call(goal, "--draft-file", self.draft.name, section=None, code=2)
                self.assertIn("outline or approach", response["error"])
        for goal in ("Write the abstract and introduction.", "Write a complete manuscript.",
                     "Draft a systematic review, at most 1000 words."):
            with self.subTest(goal=goal):
                response = self.call(goal, "--draft-file", self.draft.name, section=None, code=2)
                self.assertIn("single section", response["error"])

    def test_limits_for_each_title_are_not_applied_to_combined_titles(self):
        text = "Sampling shifts calibration for city stations. Blocked splits reveal drift in forecasts."
        for goal in (
            "帮我想三个英文标题，每个不超过十个词。",
            "Draft a title. Each candidate must have at most 10 words.",
        ):
            with self.subTest(goal=goal):
                plan = self.call(goal, section="title")
                self.assertEqual(plan["writing_requirements"]["checks"], {})
                self.assertTrue(plan["writing_requirements"]["unverified"])
                result = self.readback(text, goal, section="title", code=1)
                self.assertEqual(result["constraint_status"], "unverified")
                self.assertEqual(result["constraint_result"]["failures"], [])

    def test_other_sections_do_not_inherit_abstract_limits_or_vice_versa(self):
        for goal in (
            "Please write the article. Limit the title to six words and include an abstract.",
            "Write the methods and include an abstract. Limit the methods to eighty words.",
            "先写一个摘要，标题不超过六词。",
        ):
            with self.subTest(goal=goal):
                self.assertNotIn("writing_requirements", self.call(goal))
        goal = "摘要最多80词，标题最多6词，必须包含“误差”。"
        abstract = self.call(goal)
        title = self.call(goal, section="title")
        self.assertEqual(abstract["writing_requirements"]["checks"], {"max_words": 80})
        self.assertEqual(title["writing_requirements"]["checks"], {"max_words": 6, "require": ["误差"]})
        other_terms = self.call('Do not mention "superiority" in the discussion. Keep the abstract at most 65 words.')
        self.assertEqual(other_terms["writing_requirements"]["checks"], {"max_words": 65})
        other_terms_zh = self.call('不要在讨论里说“因果”。摘要最多65词。')
        self.assertEqual(other_terms_zh["writing_requirements"]["checks"], {"max_words": 65})
        mixed = self.call("Write a title and abstract together in at most fifty words.")
        self.assertEqual(mixed["writing_requirements"]["checks"], {})
        self.assertTrue(mixed["writing_requirements"]["unverified"])

    def test_revision_uses_same_requested_constraints(self):
        goal = "Modify the abstract. Retain \"paired trials\" and use at most 4 words."
        normal = self.readback("Use paired trials.", goal)
        revise = self.readback("Use paired trials.", goal, task="revise")
        self.assertEqual(revise["writing_requirements"], normal["writing_requirements"])
        self.assertEqual(revise["constraint_result"], normal["constraint_result"])
        after = self.readback("Use an independent control here.", goal, task="revise", code=1)
        self.assertEqual(after["constraint_status"], "revise")

    def test_unicode_counts_han_and_nonspace_characters_separately(self):
        text = "甲 乙。ABC"
        result = self.readback(text, "摘要最多6字符，至少2个汉字。")
        self.assertEqual(result["constraint_result"]["chars"], 6)
        self.assertEqual(result["constraint_result"]["han_chars"], 2)
        self.assertEqual(result["constraint_status"], "passed")
        too_short = self.readback(text, "摘要至少3个汉字。", code=1)
        self.assertEqual(too_short["constraint_result"]["failures"], [{"min_han_chars": 3, "actual": 2}])
        unknown = self.readback("两组处理均有效", "摘要最多10词。", code=1)
        self.assertEqual(unknown["constraint_status"], "unverified")
        self.assertIn("CJK word segmentation", unknown["constraint_result"]["failures"][0]["unverified"])

    def test_forbidden_list_and_unknown_required_alternatives(self):
        goal = '摘要最多 50 words，不要提到“new”或“better”。'
        planned = self.call(goal)
        self.assertEqual(planned["writing_requirements"]["checks"],
                         {"max_words": 50, "forbid": ["new", "better"]})
        self.assertEqual(self.readback("We prefer a better explanation.", goal, code=1)["constraint_status"], "revise")
        alt = self.readback("Use paired trials.", 'Abstract must include "paired trials" or "control".', code=1)
        self.assertEqual(alt["constraint_status"], "unverified")
        self.assertTrue(alt["writing_requirements"]["unverified"])

    def test_adjective_and_explicit_exact_and_maximum_are_distinct(self):
        uncertain = self.readback("Two words.", "Write a 55-word abstract for mathematicians.", code=1)
        self.assertEqual(uncertain["constraint_status"], "unverified")
        self.assertEqual(uncertain["writing_requirements"]["checks"], {})
        exact = self.readback("Two words.", "Write an abstract in exactly 3 words.", code=1)
        self.assertEqual(exact["constraint_result"]["failures"], [{"min_words": 3, "actual": 2}])
        limited = self.readback("Two words.", "Respect the 55-word limit for the abstract.")
        self.assertEqual(limited["writing_requirements"]["checks"], {"max_words": 55})
        self.assertNotIn("verification", limited["writing_requirements"])
        title = self.call('写一个标题，别用“创新”。', section="title")
        self.assertEqual(title["writing_requirements"]["checks"], {"forbid": ["创新"]})
        listed = self.call('Write the title. Include "calibration", "error", and "bounds".', section="title")
        self.assertEqual(listed["writing_requirements"]["checks"],
                         {"require": ["calibration", "error", "bounds"]})

    def test_no_mechanical_requirements_and_markup_leave_writer_review(self):
        self.assertNotIn("writing_requirements", self.call("Explain the result clearly."))
        self.assertEqual(self.readback("Trial data.", "Explain the result clearly.")["constraint_status"],
                         "not_requested")
        self.draft = self.root / "draft.md"
        markdown = self.readback("# Abstract\n**paired trials**", GOAL, code=1)
        self.assertEqual(markdown["constraint_status"], "unverified")
        self.assertNotIn("constraint_result", markdown)
        self.assertEqual(self.readback("We tested paired trials on an independent cohort.")["constraint_status"],
                         "passed")
        message = self.call(GOAL, "--draft-file", self.draft.name, "--publication-task", "outreach", code=2)
        self.assertIn("without publication", message["error"])


if __name__ == "__main__":
    unittest.main()
