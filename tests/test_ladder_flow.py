"""Verify end-to-end ladder-ordered flow, revise-draft, authorize --unit all, and compression-failure routing (#61)."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
CLI = SCRIPTS / "framework.py"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "tests"))

import planning_records as pr


class LadderFlowEndToEndTest(unittest.TestCase):
    def run_cli(self, *args, code=0):
        proc = subprocess.run(
            [sys.executable, "-B", str(CLI), *args],
            cwd=ROOT, capture_output=True, encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "cp1252"}, timeout=30,
        )
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        return json.loads(proc.stdout if proc.stdout.strip() else proc.stderr)

    def test_synthetic_new_project_one_authorization_body_before_intro_and_displays_gate(self):
        from test_framework import FrameworkCLI
        harness = FrameworkCLI("test_legacy_workflow_keeps_its_old_contract_without_rewriting_approvals")
        harness.setUp()
        try:
            # Enable ladder_contract=2 + author_voice=author_drafts
            st = harness.state()
            st["ladder_contract"] = "2"
            st["author_voice"] = "author_drafts"
            (harness.work / "workflow-state.json").write_text(json.dumps(st, indent=2), encoding="utf-8")

            # Advance R01-R04
            for _ in range(4):
                harness.deliver()
                harness.approve()
            r02 = next(n for n in harness.state()["nodes"] if n["id"] == "R02")
            rm_sha = next(a["sha256"] for a in r02["artifacts"] if a["role"] == "research_map")

            # R05 with figure_plan and units [intro, method, results]
            fp_path = harness.work / "drafts" / "fig_plan.json"
            fp_path.parent.mkdir(parents=True, exist_ok=True)
            fp_path.write_text(json.dumps({
                "version": "1", "research_map_sha256": rm_sha,
                "items": [{
                    "id": "fig1", "kind": "figure", "role": "figure", "claim_role": "central",
                    "placement": "main", "size": "full", "style_key": "s1",
                    "claim_ids": ["C1"], "message": "Main bound", "comparison": "Ours vs baseline",
                    "caption_requirements": "Result first", "source": "plot.py",
                }],
            }), encoding="utf-8")
            harness.deliver(
                plans={"A": {"order": "all_plans_first", "units": [
                    {"id": "intro", "title": "Introduction"},
                    {"id": "method", "title": "Method"},
                    {"id": "results", "title": "Results"},
                ]}},
                extra_artifacts=[{"role": "figure_plan", "path": "drafts/fig_plan.json"}],
            )
            harness.approve()

            # Displays-before-prose gate blocks R06:intro start until displays are verified
            harness.cli("start", ok=False)

            # Mark displays verified -> R06 unlocks
            st = harness.state()
            st["displays_verified"] = True
            (harness.work / "workflow-state.json").write_text(json.dumps(st, indent=2), encoding="utf-8")
            harness.finish_plans(["intro", "method", "results"])

            # Single authorization covers all declared units; voice-sensitive intro gets author_drafts
            auth = harness.cli(
                "authorize", "--unit", "all",
                "--message-ref", "msg-all-1", "--quote", "Authorize all units for drafting",
            )
            self.assertEqual(auth["scope"], "all")
            self.assertEqual(auth["authorized_units"], {
                "intro": "author_drafts", "method": "bounded_ai_draft", "results": "bounded_ai_draft",
            })

            # Ladder order puts body units (method, results) BEFORE intro!
            self.assertEqual(harness.cli("status")["current"], "R07:method")
            harness.deliver()
            harness.approve()
            self.assertEqual(harness.cli("status")["current"], "R07:results")
            harness.deliver()
            harness.approve()
            self.assertEqual(harness.cli("status")["current"], "R07:intro")
        finally:
            harness.doCleanups()

    def test_revise_draft_four_passes_and_pass4_rejects_structural_fixes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            draft_dir = root / "draft"
            draft_dir.mkdir()
            long_para = " ".join(f"token{i}" for i in range(150)) + "."

            # Flawed existing draft:
            # - Skeleton defect: conclusion talks about unrelated topic (cross-layer mismatch)
            # - Display defect: missing figure caption
            # - Paragraph defect: text wall (> 12 rendered lines)
            # - Sentence defect: boilerplate "It is worth noting" + unanchored "This shows"
            v0 = (
                "\\documentclass{article}\n"
                "\\title{Bounded Caching Lowers Tail Latency}\n"
                "\\begin{document}\n"
                "\\begin{abstract}Bounded caching lowers tail latency under fixed memory.\\end{abstract}\n"
                "\\section{Introduction}\\label{sec:intro}\n"
                "It is worth noting that bounded caching controls query latency. "
                "This shows consistent gains in Fig.~\\ref{fig:main}.\n\n"
                "\\begin{figure}[t]\\label{fig:main}\\end{figure}\n\n"
                "\\section{Method}\\label{sec:method}\n"
                + long_para + "\n\n"
                "\\section{Conclusion}\\label{sec:conc}\n"
                "Quantum orbitals exhibit spin coupling patterns.\n"
                "\\end{document}\n"
            )
            (draft_dir / "main.tex").write_text(v0, encoding="utf-8")

            # Pass 1 (skeleton): align conclusion with L0
            v1 = v0.replace(
                "Quantum orbitals exhibit spin coupling patterns.",
                "Bounded caching lowers tail latency whenever query locality exceeds the cache horizon.",
            )
            # Pass 2 (displays): add informative caption to Figure 1
            v2 = v1.replace(
                "\\begin{figure}[t]\\label{fig:main}\\end{figure}",
                "\\begin{figure}[t]\\caption{Bounded caching cuts tail latency by 30\\% across all workloads. "
                "Panels compare median and 99th-percentile latency at 64 MB memory.}\\label{fig:main}\\end{figure}",
            )
            # Pass 3 (paragraphs): replace text wall with two balanced paragraphs
            balanced_method = (
                "Each lookup probes the bounded local shard before querying remote storage. "
                "Keeping shard size fixed prevents eviction thrashing under skewed query streams. "
                "The controller tracks hit ratios per key bucket without extra memory allocation.\n\n"
                "Under bounded arrival rates, tail latency stays strictly below the uncached baseline. "
                "The design requires no changes to downstream storage indices or client query syntax. "
                "Detailed memory proofs appear in the companion technical note."
            )
            v3 = v2.replace(long_para, balanced_method)
            # Pass 4 (sentences): polish wording only (remove boilerplate and anchor "This")
            v4 = v3.replace(
                "It is worth noting that bounded caching controls query latency. This shows consistent gains in Fig.~\\ref{fig:main}.",
                "Bounded caching controls query latency across workloads. These measurements demonstrate consistent gains in Fig.~\\ref{fig:main}.",
            )

            passes_dir = root / "passes"
            passes_dir.mkdir()
            for name, content in (("p1.tex", v1), ("p2.tex", v2), ("p3.tex", v3), ("p4.tex", v4)):
                (passes_dir / name).write_text(content, encoding="utf-8")
            passes_spec = root / "passes.json"
            passes_spec.write_text(json.dumps({
                "skeleton": str(passes_dir / "p1.tex"),
                "displays": str(passes_dir / "p2.tex"),
                "paragraphs": str(passes_dir / "p3.tex"),
                "sentences": str(passes_dir / "p4.tex"),
            }), encoding="utf-8")

            out_dir = root / "out"
            rep = self.run_cli(
                "revise-draft", str(draft_dir), "--entry", "main.tex",
                "--passes", str(passes_spec), "--out-dir", str(out_dir),
            )
            self.assertTrue(rep["ok"], rep)
            self.assertEqual(len(rep["passes"]), 4)
            self.assertEqual([p["pass"] for p in rep["passes"]], ["skeleton", "displays", "paragraphs", "sentences"])
            for p in rep["passes"]:
                self.assertTrue(p["ok"], p)
                self.assertTrue(p["diff"].strip())
            self.assertTrue(rep["final_selfcheck"]["passed"])
            self.assertTrue((out_dir / "pass_1_skeleton.diff").is_file())
            self.assertTrue((out_dir / "pass_4_sentences.diff").is_file())
            self.assertTrue((out_dir / "main.tex").is_file())

            # Attempting a structural fix (adding a section or splitting a paragraph) in pass 4 MUST fail!
            (draft_dir / "v2.tex").write_text(v2, encoding="utf-8")
            (draft_dir / "v3.tex").write_text(v3, encoding="utf-8")
            bad_pass4 = self.run_cli(
                "check-edit", str(draft_dir), "--before", "v2.tex", "--after", "v3.tex",
                "--pass", "sentences", code=1,
            )
            self.assertEqual(bad_pass4["record_check"], "FAIL")
            self.assertIn("Pass 4 (sentences)", json.dumps(bad_pass4["failures"]))

    def test_planted_compression_failure_routes_reopen_instead_of_more_prose(self):
        from test_framework import FrameworkCLI
        harness = FrameworkCLI("test_legacy_workflow_keeps_its_old_contract_without_rewriting_approvals")
        harness.setUp()
        try:
            for _ in range(4):
                harness.deliver()
                harness.approve()
            r02 = next(n for n in harness.state()["nodes"] if n["id"] == "R02")
            rm_sha = next(a["sha256"] for a in r02["artifacts"] if a["role"] == "research_map")

            cf_path = harness.work / "drafts" / "cf.json"
            cf_path.parent.mkdir(parents=True, exist_ok=True)
            cf_path.write_text(json.dumps({
                "version": "1", "research_map_sha256": rm_sha,
                "failures": [{
                    "id": "cf1", "target": "l0",
                    "suspected_cause": "Two unrelated claims cannot compress into one L0 sentence.",
                    "reopen_stage": "R04",
                }],
            }), encoding="utf-8")
            harness.deliver(extra_artifacts=[{"role": "compression_failures", "path": "drafts/cf.json"}])
            harness.approve()

            st = harness.cli("status")
            self.assertEqual(st["action"], "reopen_recommended")
            self.assertEqual(st["reopen_stage"], "R04")
            # Downstream start is refused instead of generating more prose
            harness.cli("start", ok=False)
        finally:
            harness.doCleanups()

    def test_r08_readiness_checklist_accepts_optional_readability_and_author_voice_and_skill_budget(self):
        base_items = [
            {"id": "R1", "category": "claims_scope", "question": "Q1", "answer": "yes", "anchor": "Sec 1", "justification": "ok"},
            {"id": "R2", "category": "limitations", "question": "Q2", "answer": "yes", "anchor": "Sec 5", "justification": "ok"},
            {"id": "R3", "category": "reproducibility_stats", "question": "Q3", "answer": "yes", "anchor": "Sec 4", "justification": "ok"},
            {"id": "R4", "category": "code_data_availability", "question": "Q4", "answer": "yes", "anchor": "App A", "justification": "ok"},
            {"id": "R5", "category": "policy_ethics", "question": "Q5", "answer": "na", "justification": "synthetic"},
        ]
        # Legacy 5-category checklist stays valid
        pr.readiness_checklist({"version": "1", "manuscript_sha256": "m" * 64, "venue_context": "V", "items": base_items}, "m" * 64)
        # Extended checklist with readability & author_voice also validates
        ext_items = base_items + [
            {"id": "R6", "category": "readability", "question": "Passes ladder/lint/retelling?", "answer": "yes", "anchor": "Full", "justification": "passed"},
            {"id": "R7", "category": "author_voice", "question": "Matches author voice?", "answer": "yes", "anchor": "Intro", "justification": "confirmed"},
        ]
        res = pr.readiness_checklist({"version": "1", "manuscript_sha256": "m" * 64, "venue_context": "V", "items": ext_items}, "m" * 64)
        self.assertEqual(res["counts"]["yes"], 6)

        # Verify SKILL.md references revise-draft & selfcheck and stays <= 3200 chars
        skill_text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("revise-draft", skill_text)
        self.assertIn("selfcheck", skill_text)
        self.assertLessEqual(len(skill_text), 3200)

        # Verify zero planned checks remain in registry
        reg = json.loads((ROOT / "config" / "reader-checks.json").read_text(encoding="utf-8"))
        self.assertEqual([k for k, v in reg["checks"].items() if v["status"] == "planned"], [])


if __name__ == "__main__":
    unittest.main()
