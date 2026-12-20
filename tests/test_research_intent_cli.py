"""Exercise the ordinary research decision and verification entry points."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from framework_cli_fixture import CLI, run_framework


class ResearchIntentCLI(unittest.TestCase):
    def packet(self, task, goal, *selectors):
        completed = run_framework("plan-task", "--task", task, "--goal", goal, "--compact", *selectors)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        return json.loads(completed.stdout)

    def test_ordinary_topic_requests_prioritize_evidence_before_manuscript_shaping(self):
        for task, goal in (
            ("contribution", "我们只有两周，这个方向值得往下做吗？"),
            ("shaping", "Should I pursue this study idea?"),
            ("contribution", "想知道先做哪个更好，两个方向如何取舍？"),
        ):
            with self.subTest(task=task, goal=goal):
                packet = self.packet(task, goal)
                self.assertEqual(packet["scope"], "single_task")
                self.assertNotIn("shaping_steps", packet)
                checks = packet["editorial_checks"]
                self.assertIn("topic-choice", checks)
                self.assertIn("credit", checks)
                for term in ("importance and feasibility", "which to check first", "when to stop"):
                    self.assertIn(term, packet["research_next"])
                self.assertTrue(any(term in checks["credit"] for term in ("检索过窄", "检索覆盖不足", "覆盖不足")))
        draft = self.packet("shaping", "已有草稿，请看看这个选题怎么成文。")
        self.assertEqual(draft["scope"], "stateless_shaping")
        self.assertIn("shaping_steps", draft)

    def test_verification_requests_select_relevant_checks_without_contribution_metadata(self):
        for task, goal, expected in (
            ("contribution", "数据把原假设否定了，应该调整方向还是先重测？", {"pivot"}),
            ("diagnose", "要做什么才能区分，两个解释都能说得通？", {"mechanism", "compare"}),
            ("diagnose", "两种机制都能预测总量上升，我该测什么才能把它们分开？", {"mechanism", "compare"}),
            ("diagnose", "今天借独立计数区分实际负载变化和传感器漂移，再按观测给出建议。",
             {"mechanism", "compare"}),
            ("strengthening", "Use an independent measurement to distinguish a real change from a recording error.",
             {"mechanism", "compare"}),
            ("diagnose", "这个反常现象下一步到底怎么验证？", {"invest"}),
            ("strengthening", "数据采集前帮我做实验设计并确定主终点。", {"analysis-plan"}),
            ("diagnose", "对验证集反复调参后，怎样安排独立复验？", {"selection"}),
            ("diagnose", "反复试几组参数挑最好，分数能算最终的评估吗？", {"selection"}),
            ("diagnose", "We picked the best of 40 models using one validation set. How can we trust the score?",
             {"selection"}),
            ("strengthening", "We need to rerun the analysis from the published fixture.", {"reuse"}),
            ("diagnose", "搬到目标设置时，别处的定理是否仍成立？", {"transfer"}),
            ("diagnose", "原来的证明放到连续时间下还能成立吗？", {"transfer"}),
            ("diagnose", "这个结论换到在线场景还能用吗？", {"transfer"}),
            ("results", "没有检测到效应，这个阴性结果能说明什么？", {"refute"}),
            ("review", "作者把单篇研究说成领域共识，我该怎样判断？", {"evidence-scope"}),
        ):
            with self.subTest(task=task, goal=goal):
                packet = self.packet(task, goal)
                self.assertEqual(packet["contributions"], [])
                self.assertTrue(expected <= packet["editorial_checks"].keys())
                self.assertIn("research_next", packet)
                self.assertNotEqual(packet.get("deliverable"), "draft")

    def test_scope_keeps_the_existing_proof_lens_and_ignores_unrelated_requests(self):
        discussion = self.packet("writing", "写讨论时，一个研究能否说达成共识？")
        self.assertEqual(discussion["section"], "discussion")
        self.assertEqual(discussion["deliverable"], "approach")
        self.assertIn("evidence-scope", discussion["editorial_checks"])
        self.assertNotIn("topic-choice", discussion["editorial_checks"])
        self.assertTrue(discussion["next"].startswith("Answer the evidence-scope question"))
        prose = self.packet("writing", "请写一段讨论，准确说明单篇研究不能代表领域共识。", "--section", "discussion")
        self.assertIn("evidence-scope", prose["editorial_checks"])
        self.assertNotIn("deliverable", prose)
        theory = self.packet("diagnose", "核跨域归约的前提和反例。", "--contribution", "theory")
        self.assertIn("proof", theory["editorial_checks"])
        self.assertNotIn("transfer", theory["editorial_checks"])
        self.assertIn("research_next", theory)
        verification = self.packet("diagnose", "这个反常现象下一步到底怎么验证？")
        self.assertNotIn("mechanism", verification["editorial_checks"])
        review = self.packet("review", "帮我核一下引文定位。")
        self.assertNotIn("research_next", review)
        self.assertEqual(set(review["editorial_checks"]),
                         {"appraise", "focus", "story", "prose", "adverse", "credit"})

    def test_title_and_abstract_share_only_the_two_templates_with_separate_limits(self):
        goal = "请起草标题和摘要，标题最多10词，摘要最多60词。"
        pair = self.packet("writing", goal)
        self.assertEqual(pair["sections"], ["title", "abstract"])
        self.assertNotIn("section", pair)
        self.assertNotIn("writing_requirements", pair)
        self.assertEqual(set(pair["editorial_checks"]), {"title", "abstract"})
        self.assertEqual([template["id"] for template in pair["templates"]],
                         ["craft-template-title", "craft-template-abstract"])
        title = self.packet("writing", goal, "--section", "title")
        abstract = self.packet("writing", goal, "--section", "abstract")
        self.assertEqual(title["writing_requirements"]["checks"], {"max_words": 10})
        self.assertEqual(abstract["writing_requirements"]["checks"], {"max_words": 60})
        for request in (
            "根据合成结果帮我写论文标题和摘要。",
            "只需要把题名和摘要一起起草。",
        ):
            with self.subTest(request=request):
                packet = self.packet("writing", request)
                self.assertEqual(packet["sections"], ["title", "abstract"])
                self.assertEqual(len(packet["templates"]), 2)
        for request in ("写一篇论文，标题和摘要必须齐全。", "帮我写标题、摘要和方法。"):
            with self.subTest(request=request):
                self.assertNotIn("sections", self.packet("writing", request))
        with tempfile.TemporaryDirectory() as directory:
            draft = Path(directory) / "synthetic.txt"
            draft.write_text("One two three four five six seven eight nine ten eleven.\n", encoding="utf-8")
            call = ("plan-task", "--task", "writing", "--goal", goal, "--draft-file", draft, "--compact")
            unscoped = run_framework(*call, cwd=directory)
            self.assertEqual(unscoped.returncode, 2, unscoped.stdout)
            self.assertIn("single section", unscoped.stderr)
            for unit, code, status in (("title", 1, "revise"), ("abstract", 0, "passed")):
                with self.subTest(unit=unit):
                    scoped = run_framework(*call, "--section", unit, cwd=directory)
                    self.assertEqual(scoped.returncode, code, scoped.stderr)
                    self.assertEqual(json.loads(scoped.stdout)["constraint_status"], status)

    def test_topic_selection_runs_through_a_fresh_cli_process(self):
        process = subprocess.run(
            [sys.executable, "-B", str(CLI), "plan-task", "--task", "shaping", "--compact",
             "--goal", "想比较哪个研究方向值得先做，资源不足时要如何停手？"],
            check=True, capture_output=True, encoding="utf-8", timeout=30,
        )
        packet = json.loads(process.stdout)
        self.assertIn("topic-choice", packet["editorial_checks"])
        self.assertNotIn("shaping_steps", packet)
        self.assertIn("Recommend which", packet["research_next"])
