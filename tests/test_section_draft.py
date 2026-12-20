"""Normal stateless writing entry and actual single-section delivery checks."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from framework_cli_fixture import run_framework


GOAL = ("用英文按背景–方法–结果–结论四句写一个摘要，最多65词，"
        "必须包括“paired trials”，不能说“superior”，只交正文。")


class SectionDraft(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.draft = self.root / "单节 text.txt"

    def call(self, goal, *flags, section="abstract", task="writing", code=0):
        cmd = ["plan-task", "--task", task, "--goal", goal, "--compact", *flags]
        if section:
            cmd.extend(["--section", section])
        done = run_framework(*cmd, cwd=self.root)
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

    def test_semantic_readback_reuses_the_same_section_rules_on_matched_prose(self):
        goal = ('Revise only the results. Introduce the sample unit before relying on it. '
                'Use at most 30 words and do not write "causal effect".')
        flags = ("--contribution", "benchmark", "--domain", "cs-ai-systems")
        planned = self.call(goal, *flags, task="revise", section=None)
        definition = "A reset window is a block of ten readings."
        claim = "The error was lower across reset windows."
        self.assertIn("selection", planned["editorial_checks"])
        self.assertIn("cs-ai-systems", [rule["id"] for rule in planned["principles"]])
        receipts = []
        for pair in ((definition, claim), (claim, definition)):
            self.draft.write_text(" ".join(pair), encoding="utf-8")
            receipt = self.call(goal, *flags, "--draft-file", self.draft.name, task="revise", section=None)
            for key in ("goal", "section", "contributions", "domains", "editorial_checks", "principles"):
                self.assertEqual(receipt[key], planned[key], key)
            self.assertEqual(receipt["constraint_status"], "passed")
            self.assertEqual(receipt["writing_requirements"]["checks"]["forbid"], ["causal effect"])
            self.assertEqual(receipt["semantic_review_status"], "pending")
            self.assertTrue(receipt["semantic_readback"])
            receipts.append(receipt)
        self.assertEqual(receipts[0]["constraint_result"], receipts[1]["constraint_result"])
        self.assertNotEqual(receipts[0]["draft_sha256"], receipts[1]["draft_sha256"])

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

    def test_quoted_forbidden_term_does_not_reject_a_requested_revision(self):
        goal = ("帮我把讨论重写一下。给不熟悉方法的读者看，英文一段，最多75词。"
                "讨论正文必须保留“shared records”，不要写“independent validation”。只给正文。"
                "对照测试把同一次观测的拷贝放进训练和测试。我想把这个结果写得更清楚。")
        for section in (None, "discussion"):
            with self.subTest(section=section):
                packet = self.call(goal, task="revise", section=section)
                self.assertEqual(packet["section"], "discussion")
                self.assertNotIn("deliverable", packet)
                self.assertEqual(packet["writing_requirements"]["checks"], {
                    "max_words": 75, "require": ["shared records"], "forbid": ["independent validation"]
                })
                receipt = self.readback("The split contained shared records.", goal, task="revise", section=section)
                self.assertEqual(receipt["constraint_status"], "passed")
        deferred = "先别写。帮我梳理讨论怎么组织。"
        response = self.call(deferred, "--draft-file", self.draft.name, task="revise", section="discussion", code=2)
        self.assertIn("outline or approach", response["error"])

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

    def test_caption_aliases_enforce_only_caption_constraints(self):
        for task in ("writing", "revise"):
            for label in ("caption", "figure caption", "图注", "图例"):
                with self.subTest(task=task, label=label):
                    goal = (f"摘要最多3词。{label} 最多12词，保留“reference sample”。"
                            "热图用灰色表示缺失。")
                    planned = self.call(goal, task=task, section=label)
                    self.assertEqual(planned["writing_requirements"]["checks"],
                                     {"max_words": 12, "require": ["reference sample"]})
                    self.assertIn("display-heatmap", planned["editorial_checks"])

                    invalid = self.readback("signal " * 13, goal, task=task, section=label, code=1)
                    self.assertEqual(invalid["constraint_status"], "revise")
                    failures = invalid["constraint_result"]["failures"]
                    self.assertIn({"max_words": 12, "actual": 13}, failures)
                    self.assertIn({"missing_text": "reference sample"}, failures)

                    valid = self.readback("The heatmap compares each cell with its reference sample.",
                                          goal, task=task, section=label)
                    self.assertEqual(valid["constraint_status"], "passed")
                    self.assertIn("display-heatmap", valid["editorial_checks"])

    def test_prose_bound_to_the_requested_section_enforces_its_wording(self):
        cases = (
            ("abstract", '摘要正文最多6词。摘要正文必须包含“paired shifts”，禁止“significant”。',
             "paired shifts", "significant"),
            ("results", '请写英文结果段，结果段正文必须保留“paired trials”，不能说“superior”。',
             "paired trials", "superior"),
            ("abstract", 'The body of the abstract must include “paired shifts” and exclude “significant”.',
             "paired shifts", "significant"),
        )
        for section, goal, required, forbidden in cases:
            with self.subTest(section=section, goal=goal):
                plan = self.call(goal, section=section)
                checks = plan["writing_requirements"]["checks"]
                self.assertEqual(checks["require"], [required])
                self.assertEqual(checks["forbid"], [forbidden])
                bad = self.readback(f"We report {forbidden} outcomes.", goal, section=section, code=1)
                self.assertEqual(bad["constraint_status"], "revise")
                self.assertIn({"missing_text": required}, bad["constraint_result"]["failures"])
                self.assertIn({"unexpected_text": forbidden}, bad["constraint_result"]["failures"])
                passed = self.readback(f"We used {required}.", goal, section=section)
                self.assertEqual(passed["constraint_status"], "passed")

    def test_bare_body_stays_unverified_and_full_manuscript_body_is_out_of_scope(self):
        for section, goal in (
            ("abstract", '只要一个英文摘要，不超过 62 词，正文必须包含 “paired shifts”，禁止 “significant”。'),
            ("results", '只写一段英文结果，正文必须保留“paired trials”。'),
        ):
            with self.subTest(section=section):
                packet = self.call(goal, section=section)
                spec = packet["writing_requirements"]
                self.assertTrue(spec["unverified"])
                self.assertNotIn("require", spec["checks"])
                receipt = self.readback("The output has neither phrase.", goal, section=section, code=1)
                self.assertEqual(receipt["constraint_status"], "unverified")
        for goal in (
            '只改摘要，正文不要动，摘要正文最多6词。',
            '整篇稿件正文最多1词，摘要正文最多6词，必须保留“paired shifts”。',
            '引言正文必须包含“attribution”。摘要最多6词。',
            'The manuscript body must include “attribution”. The abstract has at most 6 words.',
            'The abstract has at most 6 words. The main body must include “attribution”.',
            'Draft the abstract. The results show a contrast. At most six words.',
        ):
            with self.subTest(goal=goal):
                planned = self.call(goal)
                self.assertEqual(planned["writing_requirements"]["checks"].get("max_words"), 6)
                self.assertFalse(planned["writing_requirements"]["unverified"])
                self.assertNotIn("attribution", planned["writing_requirements"]["checks"].get("require", []))
                self.assertEqual(self.readback("We used paired shifts.", goal)["constraint_status"], "passed")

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
