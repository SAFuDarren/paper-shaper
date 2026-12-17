"""Public CLI regressions for enforceable first-draft requirements (#127)."""

import json
import unittest

import test_first_draft as fixtures


class DraftConstraints(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.FirstDraft()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.brief = self.fixture.brief()
        self.fixture.paper.write_text(fixtures.PAPER, encoding="utf-8")

    def spec(self, goal):
        return {**self.brief, "goal": goal}

    def test_fresh_and_existing_briefs_enforce_english_and_chinese_goals(self):
        for goal in ("Write the abstract in at most six words.", "摘要不超过 6 个单词",
                     "摘要最多6词", "Limit the abstract to 6 words"):
            with self.subTest(goal=goal):
                template = self.fixture.cli("--source", "notes.md", "--goal", goal)["template"]
                self.assertEqual(template["abstract_checks"], {"max_words": 6})
                brief = self.spec(goal)
                args = ("--entry", "preview.tex")
                out = self.fixture.check(brief, *args)
                compact = self.fixture.check(brief, *args, "--compact")
                self.assertEqual(out["abstract_result"]["failures"], [{"max_words": 6, "actual": 7}])
                self.assertEqual(compact["abstract_requirements"], out["abstract_requirements"])
                self.assertEqual(compact["abstract_result"], out["abstract_result"])
                self.assertEqual(self.readback(brief, compact)["action"], "revise")

    def test_limits_are_scoped_and_requested_literals_survive_compaction(self):
        goal = ("Limit the title to 2 words. Abstract at most one hundred and twenty words and title at most six words."
                " 摘要不超过五十个字符；摘要必须保留“fixed distribution”；摘要不得使用“Calibration”。")
        brief = self.spec(goal)
        brief["abstract_checks"] = {"max_words": 100, "require": ["reduces"]}
        result = self.fixture.check(brief, "--entry", "preview.tex", "--compact")
        self.assertEqual(result["abstract_checks"], {"max_words": 100, "max_chars": 50,
                         "require": ["reduces", "fixed distribution"], "forbid": ["Calibration"]})
        self.assertEqual(result["action"], "revise")
        self.assertIn({"unexpected_text": "Calibration"}, result["abstract_result"]["failures"])
        self.assertIn({"max_chars": 50, "actual": 51}, result["abstract_result"]["failures"])
        for other in ("Title at most six words.", "正文最多6词", "Abstract: avoid overexplaining the method.",
                      "The abstract does not need to include 'optional text'."):
            with self.subTest(goal=other):
                result = self.fixture.check(self.spec(other), "--entry", "preview.tex")
                self.assertNotIn("abstract_requirements", result)
                self.assertEqual(result["action"], "read_back")

    def test_sentence_breaks_preserve_abstract_context(self):
        for goal, expected in (
            ("摘要最多 120 词。必须包含‘fixed window’。不要使用‘universal’。",
             {"max_words": 120, "require": ["fixed window"], "forbid": ["universal"]}),
            ("An abstract of at most 120 words. Do not include 'first'.",
             {"max_words": 120, "forbid": ["first"]}),
            ("摘要 120词内。标题不要超过8词。", {"max_words": 120}),
            ("摘要不要超过120词。", {"max_words": 120}),
        ):
            with self.subTest(goal=goal):
                self.assertEqual(self.fixture.check(self.spec(goal))["abstract_checks"], expected)

    def test_ambiguous_constraint_remains_unverified_until_resolved(self):
        goal = "Write an abstract between six and eight words."
        spec = self.spec(goal)
        out = self.fixture.check(spec, "--entry", "preview.tex")
        unmatched, = out["abstract_requirements"]["unverified"]
        self.assertEqual(self.readback(spec, out)["action"], "revise")
        spec["abstract_check_resolutions"] = {unmatched: {"basis": "The requested range is inclusive.",
                                                           "checks": {"min_words": 6, "max_words": 8}}}
        repaired = self.fixture.check(spec, "--entry", "preview.tex")
        self.assertEqual(repaired["abstract_requirements"]["unverified"], [])
        self.assertEqual(self.readback(spec, repaired)["action"], "deliver_preview")
        spec["abstract_checks"] = {"max_words": 5}
        conflicting = self.fixture.check(spec, "--entry", "preview.tex")
        self.assertEqual(conflicting["abstract_requirements"]["conflicts"], ["words"])
        self.assertEqual(self.readback(spec, conflicting)["action"], "revise")

    def readback(self, brief, packet, code=0):
        record = packet["readback_template"]
        record["readings"]["skim_path"].update(problem="Error", claim="Fixed only", evidence="Theorem",
                                               matches_l0=True, quoted_passages=["fixed distribution"])
        record["judgments"][0].update(support="supported", reason="Reviewed theorem condition")
        record["goal_check"].update(met=True, basis="Intentionally positive synthetic self-assessment.")
        path = self.fixture.root / "review.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        return self.fixture.check(brief, "--entry", "preview.tex", "--readback", path, "--compact", code=code)


if __name__ == "__main__":
    unittest.main()
