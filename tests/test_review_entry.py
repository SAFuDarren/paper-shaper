"""Regression tests for routing a draft review to its applicable standards."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "framework.py"
SYNTHETIC_DRAFT = r"""\documentclass{article}
\title{A synthetic finite-case result}
\begin{document}
\begin{abstract}The bound holds for every input.\end{abstract}
\section{Results}
Four synthetic input cases were checked. See Section~\ref{sec:missing}.
\end{document}
"""


class ReviewEntryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.draft = self.root / "main.tex"
        self.draft.write_bytes(SYNTHETIC_DRAFT.encode("utf-8"))

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)],
                                capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return result.stdout or result.stderr

    def audit(self, *args, code=0):
        return self.cli("audit", self.root, "--existing", "--entry", "main.tex", *args, code=code)

    def plan(self, *args):
        return json.loads(self.cli("plan-task", "--task", "review", "--goal", "Review the draft", *args))

    def test_read_only_profile_reuses_scans_and_selects_principles(self):
        scope = ("--contribution", "theory", "--domain", "physics-math")
        report = json.loads(self.audit("--review", *scope))
        scan = json.loads(self.audit("--hygiene", "--ladder", "--wording"))
        unscoped_review = json.loads(self.audit("--review"))
        unscoped_review.pop("review_brief")
        self.assertEqual(unscoped_review, scan)
        brief = report["review_brief"]
        self.assertEqual(report["hygiene"], scan["hygiene"])
        self.assertEqual(scan["hygiene"]["unresolved_refs"][0]["key"], "sec:missing")
        self.assertEqual(scan["ladder"]["metrics"]["skim_positions"]["skim_path_profile"], "empirical")
        self.assertEqual(report["ladder"]["metrics"]["skim_positions"]["skim_path_profile"], "theory")
        mixed = json.loads(self.audit("--review", *scope, "--contribution", "empirical"))
        self.assertEqual(mixed["ladder"]["metrics"]["skim_positions"]["skim_path_profile"], "mixed")
        plan = self.plan(*scope)
        self.assertEqual(brief["principles"], plan["principles"])
        self.assertEqual(brief["review_steps"], plan["review_steps"])
        self.assertEqual(self.draft.read_bytes(), SYNTHETIC_DRAFT.encode("utf-8"))
        self.assertEqual({p.name for p in self.root.iterdir()}, {"main.tex"})

    def test_guidance_stays_scoped_for_other_document_formats(self):
        general = {p["id"] for p in self.plan()["principles"]}
        self.assertTrue({"contribution", "argument", "narrative", "results", "strengthening",
                         "frontmatter", "figures"} <= general)
        empirical = {p["id"] for p in self.plan("--contribution", "empirical",
                                              "--domain", "cs-ai-systems")["principles"]}
        self.assertEqual(empirical - general, {"empirical", "cs-ai-systems"})
        self.assertTrue(general < empirical)
        self.assertFalse({"theory", "physics-math"} & empirical)

    def test_markdown_keeps_review_guidance_in_the_output(self):
        report = self.audit("--review", "--render-md")
        self.assertIn("## Review brief", report)
        brief = self.plan()
        self.assertIn(brief["review_steps"][0], report)
        self.assertIn(brief["review_steps"][-1], report)
        self.assertIn("A review may have no material findings.", brief["review_steps"][-1])
        self.assertIn(brief["principles"][0]["text"], report)

    def test_review_goal_infers_scope_without_overriding_a_whole_manuscript_request(self):
        goals = (
            ("请看引言，写法符合规范吗？", "intro"),
            ("Can you check whether our introduction sets up the problem?", "intro"),
            ("Review only the results; do not edit the manuscript.", "results"),
            ("只审阅结果，不改稿。", "results"),
            ("先看引言再看全文。", None),
            ("Check the abstract, then review the whole manuscript.", None),
            ("看看我的文章有什么问题。", None),
        )
        for goal, section in goals:
            with self.subTest(goal=goal):
                options = ("--goal", goal, "--compact")
                audit = json.loads(self.audit("--review", *options))["review_brief"]
                plan = json.loads(self.cli("plan-task", "--task", "review", *options))
                self.assertEqual(audit["goal"], goal)
                self.assertEqual(audit.get("section"), section)
                self.assertEqual(audit["review_steps"], plan["review_steps"])
                if section == "intro":
                    self.assertIn("intro", audit["editorial_checks"])
                    self.assertNotIn("story", audit["editorial_checks"])
                else:
                    self.assertIn("story", audit["editorial_checks"])
                self.assertFalse({"display", "supplement"} & audit["editorial_checks"].keys())
        self.assertIn(goals[0][0], self.audit("--review", "--goal", goals[0][0], "--render-md"))
        self.assertEqual(self.draft.read_bytes(), SYNTHETIC_DRAFT.encode("utf-8"))

    def test_requests_for_displays_and_supplements_work_without_a_structural_scan(self):
        for goal in ("只看这张热图的图注。", "Review only the heatmap caption."):
            with self.subTest(goal=goal):
                plan = json.loads(self.cli("plan-task", "--task", "review", "--goal", goal))
                self.assertEqual(plan["section"], "caption")
                self.assertEqual(set(plan["editorial_checks"]), {"appraise", "display", "display-heatmap"})
        for goal in ("帮我通读全文，把图表、热图和附录也检查一下。",
                     "Review the manuscript, including figures, heatmaps, and appendices."):
            with self.subTest(goal=goal):
                plan = json.loads(self.cli("plan-task", "--task", "review", "--goal", goal))
                self.assertNotIn("section", plan)
                self.assertTrue({"story", "display", "display-heatmap", "supplement"}
                                <= plan["editorial_checks"].keys())
        excepted = json.loads(self.cli("plan-task", "--task", "review", "--goal",
                                       "Review the manuscript. Do not review the appendix or figures."))
        self.assertFalse({"display", "supplement"} & excepted["editorial_checks"].keys())

    def test_organization_focus_loads_reading_order_standards_and_excludes_unrelated_checks(self):
        goals = ("请检查整篇叙事和段落组织，我的主线哪里断了？",
                 "结果顺序感觉不对，检查前后衔接和证据安排。",
                 "Check whether the evidence appears in the right order.")
        for goal in goals:
            with self.subTest(goal=goal):
                focused = json.loads(self.audit("--review", "--goal", goal, "--compact"))["review_brief"]
                self.assertEqual(set(focused["editorial_checks"]), {"story", "prose"})
                self.assertEqual([item["id"] for item in focused["principles"]],
                                 ["argument", "narrative", "reader-model"])
        for goal in ("全面审稿，包括叙事和段落组织。", "Review the narrative review of blood flow results."):
            with self.subTest(goal=goal):
                broad = json.loads(self.audit("--review", "--goal", goal))["review_brief"]
                self.assertTrue({"appraise", "focus", "story", "prose", "adverse", "credit"}
                                <= broad["editorial_checks"].keys())

    def test_scoped_revision_can_plan_without_applying_whole_manuscript_passes(self):
        plan = json.loads(self.cli("plan-task", "--task", "revise", "--goal", "Revise the introduction for clarity."))
        self.assertIn("return it unchanged", plan["next"])
        entry = ("revise-draft", self.root, "--entry", self.draft.name)
        passes = self.root / "passes.json"
        draft = self.draft.read_text(encoding="utf-8")
        passes.write_text(json.dumps({"sentences": {"text": draft.replace("checked", "evaluated")}}),
                          encoding="utf-8")
        target = self.root / "preview"
        scopes = (
            (("--goal", "Revise only the abstract."), "section", "abstract"),
            (("--goal", "只修改摘要。"), "section", "abstract"),
            (("--section", "intro"), "section", "intro"),
            (("--goal", "Revise the title and abstract."), "sections", ["title", "abstract"]),
        )
        for options, key, expected in scopes:
            with self.subTest(options=options):
                planned = json.loads(self.cli(*entry, *options))
                self.assertEqual(planned[key], expected)
                blocked = json.loads(self.cli(*entry, *options, "--passes", passes, "--out-dir", target, code=2))
                self.assertIn("plan-task --task revise", blocked["error"])
                self.assertFalse(target.exists())
        self.assertEqual(self.draft.read_text(encoding="utf-8"), draft)

    def test_intake_from_goal_precedes_resolution_of_audit_and_revision_paths(self):
        missing = self.root / "absent"
        goal = "A colleague forwarded an unpublished manuscript. Is the argument clear?"
        aud = json.loads(self.cli("audit", missing, "--existing", "--review",
                                  "--entry", "main.tex", "--goal", goal, code=1))
        revision = json.loads(self.cli("revise-draft", missing, "--entry", "main.tex",
                                       "--goal", goal, code=1))
        for result in (aud, revision):
            self.assertEqual(result["task"], "review-intake")
            self.assertEqual(result["manuscript_access"], "blocked")
        self.assertFalse(missing.exists())
        own = json.loads(self.audit("--review", "--goal", "Review my own unpublished draft."))
        self.assertIn("review_brief", own)
        self.assertNotIn("review_intake", own)

    def test_flags_fail_closed_and_legacy_audit_stays_explicit(self):
        flags = json.loads(self.audit(code=2))
        self.assertIn("at least one check flag", flags["error"])
        scope = json.loads(self.audit("--hygiene", "--domain", "physics-math", code=2))
        self.assertIn("--review", scope["error"])
        goal = json.loads(self.audit("--hygiene", "--goal", "Review the order", code=2))
        self.assertIn("--goal requires --review", goal["error"])
        workflow = json.loads(self.cli("audit", self.root, "--review", code=2))
        self.assertIn("--existing", workflow["error"])
        invalid_domain = json.loads(self.audit("--review", "--domain", "unlisted", code=2))
        self.assertIn("unknown --domain", invalid_domain["error"])
