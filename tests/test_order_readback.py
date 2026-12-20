"""Ground editorial order checks in two texts with the same words."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from framework_cli_fixture import run_framework


class OrderReadback(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = self.root / "anchors.json"
        self.claim = "The latter measure exceeds the threshold."
        self.premise = "We record the mean and the maximum."
        self.reason = "The shift uses one shared instrument."
        self.rule = {"dependencies": [["mean and the maximum", "latter measure"]],
                     "preserve": ["one shared instrument"]}
        self.old = self.root / "old.md"
        self.new = self.root / "new.md"
        self.old.write_text(" ".join((self.reason, self.claim, self.premise)), encoding="utf-8")
        self.new.write_text(" ".join((self.reason, self.premise, self.claim)), encoding="utf-8")

    def check(self, *args, code=0, rule=None):
        self.spec.write_text(json.dumps(self.rule if rule is None else rule), encoding="utf-8")
        result = run_framework("check-edit", self.root, "--readback", self.spec, *args)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return json.loads(result.stdout or result.stderr)

    def test_same_line_same_words_different_order(self):
        self.assertEqual(sorted(self.old.read_text().split()), sorted(self.new.read_text().split()))
        good = self.check("--before", "new.md")
        self.assertEqual(good["readback"]["before"]["order"], ["in_order"])
        self.assertEqual(good["source_order_action"], "retain_order")
        bad = self.check("--before", "old.md", code=1)
        self.assertEqual(bad["readback"]["before"]["order"], ["reversed"])
        self.assertEqual(bad["source_order_action"], "check_for_earlier_support")
        fixed = self.check("--before", "old.md", "--after", "new.md")
        self.assertEqual(fixed["readback"]["before"], bad["readback"]["before"])
        self.assertEqual(fixed["readback"]["after"], good["readback"]["before"])
        self.assertEqual(fixed["semantic_review_status"], "pending")
        self.assertNotIn("shared instrument", json.dumps(fixed))
        self.check("--before", "new.md", "--after", "old.md", code=1)

    def test_lost_rationale_or_ambiguous_evidence_never_clears(self):
        self.new.write_text(self.premise + "\n" + self.claim, encoding="utf-8")
        lost = self.check("--before", "old.md", "--after", "new.md", code=1)
        self.assertEqual(lost["readback"]["after"]["missing"], [1])
        self.new.write_text(self.reason + self.premise * 2 + self.claim, encoding="utf-8")
        ambiguous = self.check("--before", "old.md", "--after", "new.md", code=1)
        self.assertEqual(ambiguous["readback"]["after"]["order"], ["unverified"])
        self.check("--before", "old.md", "--after", "new.md", code=1,
                   rule={"dependencies": [["measure", "latter measure"]]})
        self.check("--before", "old.md", "--after", "new.md", code=1,
                   rule={"preserve": [self.reason + self.premise]})

    def test_rephrasing_and_existing_bounds(self):
        self.new.write_text(self.new.read_text().replace("latter measure", "maximum value"), encoding="utf-8")
        rule = {"dependencies": [{"before": self.rule["dependencies"][0],
                                  "after": ["mean and the maximum", "maximum value"]}]}
        self.check("--before", "old.md", "--after", "new.md", rule=rule)
        self.check("--before", "old.md", "--after", "new.md", "--forbid-text", "maximum", code=1, rule=rule)
        self.check("--before", "old.md", "--lines", "1:1", code=2)
        for invalid in ({}, {"preserve": [" "]}, {"dependency": [["a", "b"]]},
                        {"dependencies": ["ab"]}, {"dependencies": [["same", "same"]]}):
            self.check("--before", "old.md", rule=invalid, code=2)

    def test_review_and_revision_offer_the_same_check_before_background(self):
        for task, key in (("review", "review_steps"), ("revise", "writer_review")):
            out = run_framework("plan-task", "--task", task, "--section", "results",
                                "--goal", "Check this section.", "--compact")
            packet = json.loads(out.stdout)
            self.assertLess(list(packet).index(key), list(packet).index("principles"))
            self.assertIn("check-edit --readback", str(packet[key]))
        self.check("--before", "old.md", code=2,
                   rule={"dependencies": [{"before": ["one", "two"], "after": "bad"}]})

    def test_conditional_repair_travels_with_the_section_and_preserves_explicit_rewrites(self):
        base = ("plan-task", "--task", "revise", "--compact", "--goal")
        for goal in ("看看这段结果写得如何，有问题再改。", "Revise the results only if necessary."):
            plan = json.loads(run_framework(*base, goal).stdout)
            self.assertEqual(plan["section"], "results")
            self.assertTrue(plan["repair_check"])
            final = json.loads(run_framework(*base, goal, "--draft-file", self.old).stdout)
            self.assertEqual(final["repair_check"], plan["repair_check"])
        explicit = json.loads(run_framework(*base, "Rewrite the results, retaining 'if necessary'.").stdout)
        self.assertNotIn("repair_check", explicit)

    def test_tex_comment_is_not_a_definition(self):
        source = self.root / "paper.tex"
        source.write_text("% " + self.premise + "\n" + self.reason + self.claim + "\n" + self.premise,
                          encoding="utf-8")
        result = self.check("--before", "paper.tex", code=1)
        self.assertEqual(result["readback"]["before"]["order"], ["reversed"])
