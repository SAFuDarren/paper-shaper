"""Generation templates adapted to venue conventions, and their checks (#93)."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "framework.py"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import planning_tasks  # noqa: E402
import selfcheck  # noqa: E402
import template_checks as tc  # noqa: E402
import venue_conventions as vc  # noqa: E402
import writing_templates as wt  # noqa: E402
from workflow_fixtures import WorkflowHarness  # noqa: E402

# A synthetic venue profile whose values differ from every default the templates branch on.
PROFILE = {"version": "1", "conventions": {
    "abstract_shape": {"value": "results_first", "basis": "official"},
    "abstract_numbers": {"value": "none", "basis": "exemplars"},
    "intro_shape": {"value": "results_first", "basis": "exemplars"},
    "related_work_position": {"value": "early", "basis": "official"},
    "paragraph_lines": {"value": "long", "basis": "exemplars"},
    "informal_theorem_in_intro": {"value": "no", "basis": "exemplars"},
}}

INTRO = ("\\section{Introduction}\\label{sec:intro}\n"
         "Synthetic caching is a bounded example problem used only in this fixture paper.\n"
         "We make the following contributions:\n")
THEOREM_CLEAN = (
    "\\section{Analysis}\\label{sec:analysis}\n"
    "This section proves the synthetic bound that the introduction promised.\n\n"
    "Intuitively, the bound holds because each synthetic step can only shrink the fixture, so the total "
    "shrinkage is limited by the starting size.\n"
    "\\begin{theorem}\\label{thm:main}\nFor every synthetic $x$ under Assumption 1, the bound holds.\n\\end{theorem}\n"
    "\\begin{proof}By induction on the fixture size.\\end{proof}\n"
    "The key move is the induction on fixture size, which turns the global bound into a local step.\n")
THEOREM_BARE = (
    "\\section{Analysis}\\label{sec:analysis}\n"
    "\\subsection{Setup}\n"
    "We state the result.\n"
    "\\begin{theorem}\\label{thm:main}\nFor every synthetic $x$ under Assumption 1, the bound holds.\n\\end{theorem}\n"
    "\\begin{proof}Trivial.\\end{proof}\n")
TAIL = ("\\section{Experiments}\\label{sec:exp}\n"
        "This section measures the synthetic fixture on generated data only.\n\n"
        "\\section{Conclusion}\n"
        "The synthetic bound holds for the bounded fixture under the stated assumption.\n")


def draft(items, body=THEOREM_CLEAN, intro=INTRO, env="itemize"):
    listing = "\\begin{%s}\n%s\\end{%s}\n" % (env, "".join("\\item " + i + "\n" for i in items), env) if items else ""
    return ("\\documentclass{article}\n\\begin{document}\n"
            "\\begin{abstract}Synthetic abstract for a fixture.\\end{abstract}\n"
            + intro + listing + body + TAIL + "\\end{document}\n")


REFERENCED = ["We prove a synthetic bound (Theorem~\\ref{thm:main}).",
              "We measure it on generated data (\\cref{sec:exp}).",
              "We isolate the key step (\\autoref{sec:analysis})."]


class TemplateTextTest(unittest.TestCase):
    def plan(self, *args):
        proc = subprocess.run([sys.executable, str(SCRIPT), "plan-task", "--task", "writing",
                               "--goal", "Synthetic writing goal", *args],
                              text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return {row["id"]: row["text"] for row in json.loads(proc.stdout)["templates"]}

    def test_every_template_section_has_template_derivation_source_default_exceptions_and_check(self):
        config = wt.load_config()
        blocks = planning_tasks.read_principles([ROOT / config["reference"]])
        keys = vc.load_config()["keys"]
        for pid in config["templates"]:
            text = blocks[pid]
            for marker in ("Template:", "Derivation:", "Source:", "Default:", "Exceptions:", "Check:"):
                self.assertIn(marker, text, f"{pid} missing {marker}")
            for key, value in re.findall(r"^\s*-\s*\[([a-z_]+)=([a-z_]+)\]", text, re.M):
                self.assertIn(value, keys[key]["values"], f"{pid}: unknown variant {key}={value}")

    def test_plan_task_writing_returns_templates_adapted_to_the_profile(self):
        default = self.plan()
        self.assertEqual(list(default), wt.load_config()["templates"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(json.dumps(PROFILE), encoding="utf-8")
            adapted = self.plan("--conventions", str(path))
        for texts in (default, adapted):
            joined = "\n".join(texts.values())
            self.assertNotRegex(joined, r"\[[a-z_]+=[a-z_]+\]")
            self.assertNotIn("{paragraph_target_lines}", joined)
            self.assertNotIn("{notation_min_uses}", joined)
        self.assertIn("约 8 渲染行，上限 12 行", default["craft-template-paragraph"])
        self.assertIn("约 14 渲染行，上限 20 行", adapted["craft-template-paragraph"])
        self.assertIn("背景一句 → 缺口一句", default["craft-template-abstract"])
        self.assertIn("首句即主结果", adapted["craft-template-abstract"])
        self.assertIn("不放数字", adapted["craft-template-abstract"])
        self.assertNotIn("不放数字", default["craft-template-abstract"])
        self.assertIn("随后接贡献列表", default["craft-template-intro"])
        self.assertIn("首段即主结果", adapted["craft-template-intro"])
        self.assertIn("朴素方法在哪一步失败", adapted["craft-template-intro"])
        self.assertIn("非正式", default["craft-template-theorem"])
        self.assertIn("引言不放非正式定理", adapted["craft-template-theorem"])
        self.assertIn("引言后、技术内容前", adapted["craft-template-related-work"])
        self.assertIn("技术内容后、结论前", default["craft-template-related-work"])
        self.assertIn("出现 3 次", default["craft-template-notation"])

    def test_stage_view_follows_stage_unit_and_profile(self):
        values = vc.resolve(PROFILE)
        self.assertIsNone(wt.packet_view("R05", None, values))
        method = wt.packet_view("R06", {"id": "method", "title": "Method"}, values)
        self.assertEqual(list(method["templates"]), ["ordering", "example"])
        intro = wt.packet_view("R07", {"id": "intro", "title": "Introduction"}, values)
        self.assertEqual(list(intro["templates"])[:3], ["intro", "contributions", "abstract"])
        self.assertIn("首句即主结果", intro["templates"]["abstract"])
        self.assertIn("约 14 渲染行", intro["templates"]["paragraph"])
        self.assertIn("contribution_refs blocks", intro["checks"])


class TemplateChecksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def check(self, source, name="main.tex"):
        (self.root / name).write_text(source, encoding="utf-8")
        return tc.check(self.root, [name])["findings"]

    def ids(self, findings):
        return [f["check_id"] for f in findings]

    def test_clean_control_has_no_findings(self):
        self.assertEqual(self.check(draft(REFERENCED)), [])

    def test_planted_draft_triggers_contribution_and_theorem_checks(self):
        planted = draft([REFERENCED[0], "We evaluate the fixture on generated data."], body=THEOREM_BARE)
        findings = self.check(planted)
        refs = [f for f in findings if f["check_id"] == tc.CONTRIBUTION_REFS]
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0]["severity"], "medium")
        self.assertNotIn("advisory", refs[0])
        self.assertIn("Contribution 2", refs[0]["message"])
        self.assertIn("\\ref", refs[0]["fix_form"])
        self.assertEqual(refs[0]["location"], {"path": "main.tex", "line": 9})
        for cid in (tc.THEOREM_INTUITION, tc.SECTION_PURPOSE):
            family = [f for f in findings if f["check_id"] == cid]
            self.assertEqual(len(family), 1, cid)
            self.assertTrue(family[0]["advisory"])
            self.assertEqual(family[0]["severity"], "low")
            self.assertEqual(family[0]["count"], len(family[0]["locations"]))

    def test_heuristic_findings_are_listed_once_per_family(self):
        two = THEOREM_BARE + THEOREM_BARE.replace("thm:main", "thm:second").replace("sec:analysis", "sec:more")
        findings = [f for f in self.check(draft(REFERENCED, body=two)) if f["check_id"] == tc.THEOREM_INTUITION]
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["count"], 2)

    def test_appendix_theorems_and_included_files_are_handled(self):
        appendix = THEOREM_CLEAN + "\\appendix\n" + THEOREM_BARE.replace("thm:main", "thm:aux")
        self.assertEqual(self.check(draft(REFERENCED, body=appendix)), [])
        (self.root / "intro.tex").write_text(
            INTRO + "\\begin{itemize}\n\\item We prove a synthetic bound.\n\\end{itemize}\n", encoding="utf-8")
        main = draft([], intro="\\input{intro}\n")
        findings = self.check(main)
        self.assertEqual(self.ids(findings), [tc.CONTRIBUTION_REFS])
        self.assertEqual(findings[0]["location"], {"path": "intro.tex", "line": 5})

    def test_contribution_check_precision_on_fixture_set(self):
        """Blocking needs precision >= 0.9 on the shared fixtures: count flagged items that truly lack a pointer."""
        cases = [
            (draft(REFERENCED), 0),
            (draft(["We prove a bound (\\Cref{thm:main}).", "We test it (Section~\\ref{sec:exp})."], env="enumerate"), 0),
            (draft(["Background on caching.", "Prior bounds."],
                   intro=INTRO.replace("We make the following contributions:", "The paper covers two topics:")), 0),
            (draft([], intro=INTRO + "Our contributions are a bound (Theorem~\\ref{thm:main}) and a test.\n"), 0),
            (draft(["We prove a bound.", "We test it.", "We isolate a step (\\ref{sec:analysis})."]), 2),
            (draft(["Our main result is a bound."], intro=INTRO.replace("We make the following contributions:",
                                                                         "Our main results are:")), 1),
            (draft(["我们证明了合成界。"], intro=INTRO.replace("We make the following contributions:", "本文贡献如下：")), 1),
        ]
        flagged = true_positive = 0
        for source, expected in cases:
            found = [f for f in self.check(source) if f["check_id"] == tc.CONTRIBUTION_REFS]
            self.assertEqual(len(found), expected, source)
            flagged += len(found)
            lines = source.splitlines()
            true_positive += sum(1 for f in found
                                 if lines[f["location"]["line"] - 1].startswith("\\item")
                                 and not re.search(r"\\[A-Za-z]*ref\{", lines[f["location"]["line"] - 1]))
        self.assertGreaterEqual(true_positive / flagged, 0.9)

    def test_registry_matches_check_behaviour(self):
        _, specs = tc.load_config()
        self.assertEqual(specs[tc.CONTRIBUTION_REFS]["status"], "implemented")
        self.assertNotIn("advisory", specs[tc.CONTRIBUTION_REFS])
        for cid in (tc.THEOREM_INTUITION, tc.SECTION_PURPOSE):
            self.assertTrue(specs[cid]["advisory"])
            self.assertEqual(specs[cid]["severity"], "low")


class SelfcheckAndAuditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def run_checks(self, source, **kwargs):
        (self.root / "main.tex").write_text(source, encoding="utf-8")
        return selfcheck.run_checks(self.root, ["main.tex"], **kwargs)

    def test_contribution_refs_block_only_under_craft_contract_2(self):
        planted = draft(["We evaluate the fixture on generated data."], body=THEOREM_BARE)
        legacy = self.run_checks(planted)
        self.assertFalse(any(cid.startswith("check:template.") for cid in legacy["counts_by_check"]))
        current = self.run_checks(planted, craft_contract="2", severity_threshold="low")
        blocking = {r["check_id"] for r in current["residuals"]}
        self.assertIn(tc.CONTRIBUTION_REFS, blocking)
        self.assertNotIn(tc.THEOREM_INTUITION, blocking)
        self.assertNotIn(tc.SECTION_PURPOSE, blocking)
        self.assertIn(tc.THEOREM_INTUITION, current["counts_by_check"])
        self.assertFalse(current["passed"])

    def test_clean_control_raises_no_template_findings(self):
        report = self.run_checks(draft(REFERENCED), craft_contract="2")
        self.assertFalse(any(cid.startswith("check:template.") for cid in report["counts_by_check"]))

    def test_existing_draft_audit_reports_template_checks(self):
        (self.root / "main.tex").write_text(draft(["We evaluate the fixture."], body=THEOREM_BARE), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPT), "audit", str(self.root), "--existing", "--entry",
                               "main.tex", "--ladder"], text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        counts = json.loads(proc.stdout)["templates"]["counts_by_check"]
        self.assertEqual(counts, {tc.CONTRIBUTION_REFS: 1, tc.THEOREM_INTUITION: 1, tc.SECTION_PURPOSE: 1})


class TemplatePacketTest(unittest.TestCase):
    def setUp(self):
        self.harness = WorkflowHarness()
        self.harness.setUp()
        self.addCleanup(self.harness.doCleanups)
        self.harness.baseline()

    def set_contract(self):
        state = self.harness.state()
        state["craft_contract"] = "2"
        (self.harness.work / "workflow-state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")

    def test_r06_and_r07_packets_carry_adapted_templates_within_budget(self):
        h = self.harness
        baseline = h.cli("packet")
        self.assertNotIn("writing_templates", baseline)
        self.set_contract()
        r06 = h.cli("packet")
        self.assertLessEqual(r06["chars"], r06["budget_chars"])
        self.assertIn("craft-l2", r06["craft_checklist"]["principles"])
        self.assertEqual(list(r06["writing_templates"]["templates"])[:2], ["intro", "contributions"])
        # Leave room for recovery references without relying on the length of temporary paths.
        tight = h.cli("packet", "--max-chars", str(baseline["chars"] + 440))
        self.assertLessEqual(tight["chars"], tight["budget_chars"])
        self.assertIn("--max-chars", tight["writing_templates"]["omitted"])
        self.assertIn("references/writing-craft.md", tight["craft_checklist"]["more"])

        import workflow_packets
        with mock.patch.object(workflow_packets, "workflow_conventions", return_value=PROFILE):
            adapted = workflow_packets.packet(h.state(), h.work, max_chars=16000)
        self.assertIn("首段即主结果", adapted["writing_templates"]["templates"]["intro"])
        self.assertIn("引言后、技术内容前", adapted["writing_templates"]["templates"]["related-work"])

        h.deliver()
        h.approve()
        h.cli("authorize", "--unit", "intro", "--message-ref", "test-fixture-only",
              "--quote", "Synthetic authorization fixture")
        h.cli("start")
        r07 = h.cli("packet")
        self.assertEqual(r07["node"], "R07:intro")
        self.assertLessEqual(r07["chars"], r07["budget_chars"])
        self.assertIn("abstract", r07["writing_templates"]["templates"])
        self.assertIn("约 8 渲染行", r07["writing_templates"]["templates"]["paragraph"])
        with mock.patch.object(workflow_packets, "workflow_conventions", return_value=PROFILE):
            adapted = workflow_packets.packet(h.state(), h.work, max_chars=16000)
        self.assertIn("首句即主结果", adapted["writing_templates"]["templates"]["abstract"])
        self.assertIn("约 14 渲染行", adapted["writing_templates"]["templates"]["paragraph"])


    def test_packet_rejects_budget_that_cannot_fit_required_guidance(self):
        h = self.harness
        baseline = h.cli("packet")
        self.set_contract()
        error = h.cli("packet", "--max-chars", str(baseline["chars"]), ok=False)
        self.assertIn("required packet exceeds budget", error["error"])
        self.assertIn("--max-chars", error["error"])


if __name__ == "__main__":
    unittest.main()
