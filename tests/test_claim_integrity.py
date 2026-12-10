"""Claim integrity (#94): advisory draft families, record fields and the craft_contract 2 gate.

All drafts and records are synthetic.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent / "scripts"))

import claim_integrity as ci  # noqa: E402
import planning_records as pr  # noqa: E402
import selfcheck  # noqa: E402
from workflow_fixtures import SCRIPT, WorkflowFixtures  # noqa: E402

FLAWED = r"""\documentclass{article}
\begin{document}
\section{Method}
We cache index lookups because repeated queries dominate the workload.

\begin{theorem}\label{thm:main}
Under bounded locality the cache hit rate is at least one half.
\end{theorem}

\begin{proposition}\label{prop:side}
The eviction order is a total order on cached keys.
\end{proposition}

\section{Results}
Theorem~\ref{thm:main} predicts the hit rate observed in Figure~\ref{fig:lat}.
Tail latency falls because the cache keeps hot keys resident.
The improvement over the baseline comes from the locality filter.

\begin{figure}[t]
\caption{Bounded caching lowers tail latency across three workloads.}\label{fig:lat}
\end{figure}
\end{document}
"""

CLEAN = r"""\documentclass{article}
\begin{document}
\section{Method}
We cache index lookups because repeated queries dominate the workload.

\begin{theorem}\label{thm:main}
Under bounded locality the cache hit rate is at least one half.
\end{theorem}

\section{Results}
Theorem~\ref{thm:main} predicts the hit rate observed in Figure~\ref{fig:lat}.
Tail latency falls because the cache keeps hot keys resident, as the residency trace in Figure~\ref{fig:lat} shows.
We hypothesize that the remaining gap is due to cold starts after each phase change.
Removing the locality filter erases the improvement (Table~\ref{tab:abl}), so the gain comes from the filter.
Due to space limits, per-workload numbers appear in the appendix.

\begin{figure}[t]
\caption{Bounded caching lowers tail latency across three workloads; examples are drawn at random.}\label{fig:lat}
\end{figure}
\begin{table}[t]
\caption{Ablation of the locality filter under an equal tuning budget.}\label{tab:abl}
\end{table}
\appendix
\section{Extra}
\begin{proposition}\label{prop:side}
The eviction order is a total order on cached keys.
\end{proposition}
\end{document}
"""

PLANTED = {"check:integrity.mechanism_unsupported", "check:integrity.unattributed_gain",
           "check:integrity.orphan_theorem"}
SOURCE = {"path": "fixture.tex", "start": 1, "end": 3}
CLAIMS = {"C1": {"id": "C1", "sources": [dict(SOURCE, role="fixture", check="read")]}}
RESEARCH = {"claims": list(CLAIMS.values())}


def draft(text):
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    (root / "main.tex").write_text(text, encoding="utf-8")
    return tmp, root


class DraftScanTest(unittest.TestCase):
    def scan(self, text, **kwargs):
        tmp, root = draft(text)
        self.addCleanup(tmp.cleanup)
        return ci.scan(root, ["main.tex"], **kwargs)

    def test_flawed_draft_gives_one_finding_per_planted_defect_and_clean_control_none(self):
        flawed = self.scan(FLAWED)
        self.assertEqual(sorted(f["check_id"] for f in flawed["findings"]), sorted(PLANTED))
        for finding in flawed["findings"]:
            self.assertTrue(finding["advisory"])
            self.assertEqual(len(finding["instances"]), 1, finding)
            self.assertTrue(finding["fix_form"])
        mechanism = next(f for f in flawed["findings"] if f["check_id"] == "check:integrity.mechanism_unsupported")
        self.assertEqual(mechanism["location"], {"path": "main.tex", "line": 16})
        self.assertIn("hot keys", mechanism["instances"][0]["text"])

        clean = self.scan(CLEAN)
        self.assertEqual(clean["findings"], [])
        # False-alarm rate of the mechanism listing on the clean control: flagged / examined claims.
        examined = clean["examined"]["mechanism"] + clean["examined"]["gain"]
        self.assertEqual(examined, 3)
        self.assertEqual((clean["flagged"]["mechanism"] + clean["flagged"]["gain"]) / examined, 0.0)

    def test_method_section_mechanism_claims_are_not_listed(self):
        report = self.scan(FLAWED.replace("Tail latency falls because the cache keeps hot keys resident.", ""))
        self.assertEqual(report["flagged"]["mechanism"], 0)

    def test_chinese_mechanism_claim_needs_evidence_or_speculation_label(self):
        body = "\\section{实验结果}\n延迟下降是因为缓存保留了热点键。\n"
        self.assertEqual(self.scan(body)["flagged"]["mechanism"], 1)
        self.assertEqual(self.scan(body.replace("是因为", "可能是因为"))["flagged"]["mechanism"], 0)
        self.assertEqual(self.scan(body.replace("。", "（图~\\ref{fig:a}）。"))["flagged"]["mechanism"], 0)

    def test_recorded_theorem_support_decides_orphans_and_informal_labels(self):
        support = [{"id": "thm:main", "placement": "main", "claim_id": "C1", "statement": "informal"}]
        report = self.scan(FLAWED, theorem_support=support)
        by_id = {f["check_id"]: f for f in report["findings"]}
        self.assertEqual([row["label"] for row in by_id["check:integrity.orphan_theorem"]["instances"]], ["prop:side"])
        self.assertIn("check:integrity.informal_label", by_id)
        labelled = FLAWED.replace("\\begin{theorem}\\label", "\\begin{theorem}[Informal]\\label")
        report = self.scan(labelled, theorem_support=support)
        self.assertNotIn("check:integrity.informal_label", {f["check_id"] for f in report["findings"]})

    def test_example_captions_state_how_examples_were_selected(self):
        body = ("\\section{Results}\n\\begin{figure}\\caption{Qualitative examples of repaired outputs.}"
                "\\end{figure}\n")
        self.assertEqual(self.scan(body)["flagged"]["selection"], 1)
        self.assertEqual(self.scan(body.replace("outputs.", "outputs, drawn at random."))["flagged"]["selection"], 0)


class SelfcheckWiringTest(unittest.TestCase):
    def test_listing_is_reported_but_never_blocks(self):
        tmp, root = draft(FLAWED)
        self.addCleanup(tmp.cleanup)
        report = selfcheck.run_checks(root, ["main.tex"], severity_threshold="low")
        listed = {f["check_id"] for f in report["findings"] if f["check_id"].startswith("check:integrity.")}
        self.assertEqual(listed, PLANTED)
        self.assertFalse(listed & {row["check_id"] for row in report["residuals"]})
        blocking = [f for f in report["findings"] if not f.get("advisory") and not f.get("author_approved_residual")]
        self.assertEqual(report["blocking_count"], len(blocking))

    def test_clean_control_adds_no_integrity_findings(self):
        tmp, root = draft(CLEAN)
        self.addCleanup(tmp.cleanup)
        report = selfcheck.run_checks(root, ["main.tex"])
        self.assertFalse([f for f in report["findings"] if f["check_id"].startswith("check:integrity.")])

    def test_existing_draft_audit_lists_the_families(self):
        tmp, root = draft(FLAWED)
        self.addCleanup(tmp.cleanup)
        run = subprocess.run([sys.executable, str(SCRIPT), "audit", str(root), "--existing", "--entry", "main.tex",
                              "--wording"], text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        report = json.loads(run.stdout)["claim_integrity"]
        self.assertTrue(report["advisory"])
        self.assertEqual({f["check_id"] for f in report["findings"]}, PLANTED)


class RecordFieldsTest(unittest.TestCase):
    def component(self, **isolation):
        row = {"id": "K1", "component": "locality filter", "claim_ids": ["C1"]}
        if isolation:
            row["isolation"] = isolation
        return {"components": [row]}

    def test_plan_without_component_claims_needs_no_new_fields(self):
        for plan in ({}, {"components": []}):
            for contract in (None, "2"):
                ci.components(plan, CLAIMS, contract)

    def test_component_claim_without_isolation_is_rejected_only_under_contract_2(self):
        ci.components(self.component(), CLAIMS, None)
        with self.assertRaisesRegex(ValueError, "K1: component claim has no isolation; add isolation with kind"):
            ci.components(self.component(), CLAIMS, "2")

    def test_isolation_kinds_and_equal_tuning_budget(self):
        ci.components(self.component(kind="reason", reason="Component is fixed by the hardware"), CLAIMS, "2")
        ci.components(self.component(kind="ablation", evidence=[SOURCE],
                                     baseline_tuning="Baselines tuned with the same 20-trial budget"), CLAIMS, "2")
        with self.assertRaisesRegex(ValueError, "baseline_tuning"):
            ci.components(self.component(kind="ablation", evidence=[SOURCE]), CLAIMS, "2")
        with self.assertRaisesRegex(ValueError, "absent from the research map"):
            ci.components(self.component(kind="isolated_test", baseline_tuning="Equal",
                                         evidence=[{"path": "other.tex", "start": 1, "end": 2}]), CLAIMS, "2")
        with self.assertRaisesRegex(ValueError, "isolation.kind must be one of"):
            ci.components(self.component(kind="anecdote"), CLAIMS, "2")

    def test_strengthening_validation_passes_the_contract(self):
        plan = {"version": "1", "research_map_sha256": "r", "author_focus_sha256": "f", "gaps": [],
                "ranked_ids": [], **self.component()}
        pr.strengthening(plan, RESEARCH, "r", "f")
        with self.assertRaisesRegex(ValueError, "component claim has no isolation"):
            pr.strengthening(plan, RESEARCH, "r", "f", craft_contract="2")

    def test_theorem_support(self):
        ci.theorem_support([{"id": "thm:a", "placement": "main", "claim_id": "C1"},
                            {"id": "lem:b", "placement": "appendix"}], CLAIMS, "figure_plan")
        with self.assertRaisesRegex(ValueError, "supports no claim; set claim_id .* or set placement to appendix"):
            ci.theorem_support([{"id": "thm:a", "placement": "main"}], CLAIMS, "figure_plan")
        with self.assertRaisesRegex(ValueError, "unknown claim_id"):
            ci.theorem_support([{"id": "thm:a", "placement": "main", "claim_id": "C9"}], CLAIMS, "section_plan")
        with self.assertRaisesRegex(ValueError, "formal or informal"):
            ci.theorem_support([{"id": "thm:a", "placement": "drop", "statement": "sketch"}], CLAIMS, "figure_plan")

    def test_example_selection_and_timing(self):
        ci.display_item({"example_selection": {"method": "random"}, "timing": "pre_specified"}, "F1")
        ci.display_item({"timing": "post_hoc", "caption_requirements": "Label as a post hoc analysis"}, "F1")
        with self.assertRaisesRegex(ValueError, "add \"post hoc\" to caption_requirements"):
            ci.display_item({"timing": "post_hoc", "caption_requirements": "Show the curve"}, "F1")
        with self.assertRaisesRegex(ValueError, "missing criterion"):
            ci.display_item({"example_selection": {"method": "criterion"}}, "F1")

    def test_red_team_role(self):
        ci.red_team(None, RESEARCH)
        with self.assertRaisesRegex(ValueError, "add roles.red_team"):
            ci.red_team(None, RESEARCH, required=True)
        role = {"verdict_summary": "Strongest contrary run narrows the claim", "findings": [],
                "strongest_contrary": {"claim_id": "C1", "result": "No gain on the cold workload",
                                       "bearing": "narrows", "evidence": [SOURCE]}}
        ci.red_team(role, RESEARCH, required=True)
        ci.red_team({**role, "strongest_contrary": {"bearing": "none_found", "searched": "All mapped runs"}}, RESEARCH)
        with self.assertRaisesRegex(ValueError, "absent from the research map"):
            ci.red_team({**role, "strongest_contrary": {**role["strongest_contrary"],
                                                        "evidence": [{"path": "x", "start": 1, "end": 1}]}}, RESEARCH)


class ContractGateWorkflowTest(WorkflowFixtures, unittest.TestCase):
    """R04 through the CLI: contract 2 rejects an unisolated component claim; legacy directories accept it."""

    components = None

    def planning_fixture(self, drafts, result, narrative):
        files = super().planning_fixture(drafts, result, narrative)
        if self.components is not None:
            path = files["strengthening_plan"]
            data = json.loads(path.read_text(encoding="utf-8"))
            data["components"] = self.components
            path.write_text(json.dumps(data), encoding="utf-8")
        return files

    def reach_r04(self, *init_args):
        if init_args:
            self.work = self.root / "contract-2"
            self.cli("init", "--project-root", str(self.root), *init_args)
        for _ in range(3):
            self.deliver()
            self.approve()
        self.assertEqual(self.cli("status")["current"], "R04")

    def test_contract_2_rejects_and_legacy_accepts_component_without_isolation(self):
        self.components = [{"id": "K1", "component": "Synthetic filter", "claim_ids": ["C1"]}]
        self.reach_r04()
        self.assertEqual(self.deliver()["status"], "awaiting_review")

        self.reach_r04("--ladder-v2", "--cadence", "strict")
        raw = self.cli

        def submit_fails(command, *args, ok=True):
            return raw(command, *args, ok=ok and command != "submit")

        with patch.object(self, "cli", side_effect=submit_fails):
            out = self.deliver()
        self.assertIn("component claim has no isolation; add isolation with kind", json.dumps(out))

    def test_contract_2_plan_without_component_claims_needs_no_new_fields(self):
        self.reach_r04("--ladder-v2", "--cadence", "strict")
        self.assertEqual(self.deliver()["status"], "awaiting_review")


if __name__ == "__main__":
    unittest.main()
