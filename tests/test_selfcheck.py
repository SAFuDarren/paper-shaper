"""Verify selfcheck loop, blinded cold-reader request, retelling, no-metric-gaming, and submit gate (#63)."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "tests"))

import ladder_scan as ls
import selfcheck


class SelfCheckTest(unittest.TestCase):
    def test_blinded_request_omits_all_inherited_project_context(self):
        from test_framework import FrameworkCLI
        harness = FrameworkCLI("test_legacy_workflow_keeps_its_old_contract_without_rewriting_approvals")
        harness.setUp()
        try:
            # Advance through R01-R03 so R04 has rich inherited context & author_focus
            for _ in range(3):
                harness.deliver()
                harness.approve()
            harness.cli("start")
            proj_root = Path(harness.state()["project_root"])
            (proj_root / "skim_excerpt.tex").write_text("Bounded caching lowers tail latency.\n", encoding="utf-8")
            harness.cli("attach", "--path", "skim_excerpt.tex", "--material-id", "skim", "--start", "1", "--end", "1")

            blind_pkt = harness.cli(
                "request", "--capability", "cold-reader",
                "--goal", "Cold-reader skim-path retelling of L0 claim",
                "--material-id", "skim",
                "--output-role", "supporting_note",
                "--output", "notes/retell.json",
                "--blind",
                "--image", "figs/main.pdf",
            )
            self.assertTrue(blind_pkt["blind"])
            self.assertEqual([m["id"] for m in blind_pkt["materials"]], ["skim"])
            self.assertEqual(blind_pkt["display_images"], ["figs/main.pdf"])
            for forbidden in (
                "approved_context", "author_focus", "selected_narrative", "selected_paper_plan",
                "selected_ladder", "writing_guides", "author_preferences", "revision_context",
                "related_texts", "capabilities",
            ):
                self.assertNotIn(forbidden, blind_pkt)
        finally:
            harness.doCleanups()

    def test_retelling_mock_runner_cp1252_and_cross_layer_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "draft.tex").write_text(
                "\\documentclass{article}\n"
                "\\title{Bounded Caching Reduces Tail Latency}\n"
                "\\begin{document}\n"
                "\\begin{abstract}Bounded caching lowers tail latency under fixed memory.\\end{abstract}\n"
                "\\section{Introduction}\\label{sec:intro}\n"
                "Bounded caching controls query latency without extra memory.\n"
                "\\section{Conclusion}\\label{sec:conc}\n"
                "Quantum chemistry orbitals exhibit unrelated spin coupling patterns.\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            lad = ls.scan(root, ["draft.tex"], all_findings=True)
            consistency = selfcheck.check_cross_layer_consistency(
                lad, l0_claim="Bounded caching lowers tail latency.", central_concept="bounded caching",
            )
            self.assertEqual(len(consistency), 1)
            self.assertEqual(consistency[0]["check_id"], "check:l2.cross_layer_consistency")
            self.assertEqual(consistency[0]["location"]["layer"], "conclusion")

            packets = selfcheck.build_retelling_packets(lad, display_images=["figs/main.pdf"])
            self.assertTrue(packets["skim_path"]["blind"])
            self.assertEqual(packets["displays_only"]["display_images"], ["figs/main.pdf"])

            # Run mock cold-reader under CP1252 returning a planted mismatch
            mock = root / "cold_reader_mock.py"
            mock.write_text(
                "import json, sys\n"
                "pkt = json.loads(sys.stdin.buffer.read().decode('utf-8'))\n"
                "assert pkt['skim_path']['blind'] is True\n"
                "out = {\n"
                "  'version': '1',\n"
                "  'readings': {\n"
                "    'skim_path': {\n"
                "      'problem': 'Tail latency spikes',\n"
                "      'claim': 'Quantum spin coupling',\n"
                "      'evidence': 'Unclear from conclusion',\n"
                "      'matches_l0': False,\n"
                "      'mismatch_reason': 'Conclusion switches topic to quantum chemistry',\n"
                "      'quoted_passages': ['Quantum chemistry orbitals'],\n"
                "    },\n"
                "    'displays_only': {\n"
                "      'problem': 'Latency',\n"
                "      'claim': 'Bounded caching cuts latency',\n"
                "      'evidence': 'Main display',\n"
                "      'matches_l0': True,\n"
                "      'quoted_passages': ['Bounded caching'],\n"
                "    },\n"
                "    'l0_chain': {\n"
                "      'hop1_retelling': 'A cache lowers latency but conclusion discusses chemistry.',\n"
                "      'hop2_one_sentence': 'A mixed note on caching and chemistry.',\n"
                "      'matches_l0': False,\n"
                "      'mismatch_reason': 'Two-hop retelling lost the single L0 hook',\n"
                "      'quoted_passages': ['A mixed note on caching and chemistry.'],\n"
                "    },\n"
                "  },\n"
                "}\n"
                "sys.stdout.buffer.write(json.dumps(out).encode('utf-8'))\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, str(mock)],
                input=json.dumps(packets).encode("utf-8"),
                capture_output=True,
                env={**os.environ, "PYTHONIOENCODING": "cp1252"},
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            retell = json.loads(proc.stdout.decode("utf-8"))
            rep = selfcheck.run_checks(
                root, ["draft.tex"],
                l0_claim="Bounded caching lowers tail latency.",
                retelling=retell,
            )
            self.assertFalse(rep["passed"])
            found_ids = {f["check_id"] for f in rep["findings"]}
            self.assertIn("check:retelling.skim_path", found_ids)
            self.assertIn("check:retelling.l0_chain", found_ids)
            self.assertTrue(any(r["reopen_stage"] == "R04" for r in rep["reopen_recommended"]))

    def test_loop_rejects_metric_gaming_and_accepts_balanced_fix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            draft = root / "draft.tex"
            text_wall = " ".join(f"word{i}" for i in range(155)) + "."
            chopped = "Short sentence one.\n\nShort sentence two.\n\nShort sentence three.\n"
            balanced = (
                "Distributed lookups stall when hot keys miss local memory and traverse remote nodes. "
                "We introduce a bounded index cache that stabilizes lookup latency under fixed memory budgets. "
                "Every query checks the local shard before falling back to remote storage.\n\n"
                "Across three standard benchmarks, bounded caching keeps tail latency predictable without memory spikes. "
                "Exact breakdowns appear in the companion overview table while eviction tuning remains open for streaming graphs. "
                "These findings define the operating envelope of the cache.\n"
            )

            def write_version(body):
                draft.write_text(
                    "\\documentclass{article}\\title{Bounded Caching Controls Tail Latency}\n"
                    "\\begin{document}\\begin{abstract}Bounded caching lowers tail latency.\\end{abstract}\n"
                    "\\section{Introduction}\\label{sec:intro}\n" + body + "\n\\end{document}\n",
                    encoding="utf-8",
                )

            write_version(text_wall)

            def check_fn(_rnd):
                return selfcheck.run_checks(root, ["draft.tex"], l0_claim="Bounded caching lowers tail latency.")

            def revise_fn(rnd, _current):
                if rnd == 1:
                    # Round 1 tries metric gaming: splits text wall into fragmented 1-sentence paragraphs
                    write_version(chopped)
                else:
                    # Round 2 performs a clean, balanced split with no counter-findings
                    write_version(balanced)

            outcome = selfcheck.run_loop(check_fn, revise_fn, max_rounds=3)
            self.assertEqual(len(outcome["rejected_metric_gaming"]), 1)
            self.assertEqual(outcome["rejected_metric_gaming"][0]["round"], 1)
            self.assertEqual(
                outcome["rejected_metric_gaming"][0]["gaming"][0]["introduced_counter"],
                "check:counter.short_para_run",
            )
            self.assertTrue(outcome["passed"])
            self.assertGreater(outcome["before_findings_count"], outcome["after_findings_count"])
            self.assertEqual(outcome["after_findings_count"], 0)

    def test_submit_enforces_selfcheck_digest_and_residuals_and_renders_summary(self):
        from test_framework import FrameworkCLI
        harness = FrameworkCLI("test_legacy_workflow_keeps_its_old_contract_without_rewriting_approvals")
        harness.setUp()
        try:
            for _ in range(3):
                harness.deliver()
                harness.approve()
            # Enable v2 selfcheck requirement on this workflow
            st = harness.state()
            st["selfcheck_contract"] = "2"
            (harness.work / "workflow-state.json").write_text(json.dumps(st, indent=2), encoding="utf-8")

            harness.cli("start")
            proj_root = Path(harness.state()["project_root"])
            (proj_root / "clean.tex").write_text(
                "\\documentclass{article}\\title{Bounded Caching}\n"
                "\\begin{document}\\begin{abstract}Bounded caching cuts latency.\\end{abstract}\n"
                "\\section{Introduction}\\label{sec:intro}\n"
                "Bounded caching keeps tail latency low across benchmarks. "
                "Fixed memory budgets avoid eviction churn under load. "
                "The cache applies directly to distributed indexes.\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            sc = harness.cli("selfcheck", "--draft", "clean.tex", "--out", "r04_selfcheck.json")
            self.assertTrue(sc["passed"])
            self.assertTrue(sc["report_sha256"])

            # Verify failed report without residual reasons is refused
            bad_sc = dict(sc)
            bad_sc["passed"] = False
            bad_sc["residuals"] = [{"check_id": "check:l3.paragraph_length", "severity": "high", "reason": ""}]
            with self.assertRaisesRegex(ValueError, "non-empty reason"):
                selfcheck.validate_delivery_selfcheck(bad_sc)

            # Verify digest mismatch is refused
            with self.assertRaisesRegex(ValueError, "digest"):
                selfcheck.validate_delivery_selfcheck(sc, expected_sha256="0" * 64)

            # Verify real CLI submit refuses delivery without selfcheck_report when selfcheck_contract == "2"
            r04_dir = harness.work / "r04_sc"
            r04_dir.mkdir(parents=True, exist_ok=True)
            # Re-use harness deliver manifest shape by checking validate_result refusal directly
            res_missing = r04_dir / "res_missing.json"
            res_missing.write_text(json.dumps({
                "node": "R04", "summary": "Missing selfcheck report",
                "artifacts": [{"role": "mainline_options", "path": "r04_sc/missing.json"}],
                "choices": [{"id": "mainline", "prompt": "Pick", "options": [{"id": "M1", "label": "M1"}]}],
                "self_check": {"performed": True, "summary": "Ran manual check"},
                "blocking_issues": [], "open_items": [],
            }), encoding="utf-8")
            val_fail = harness.cli("validate", "--result", str(res_missing), ok=False)
            self.assertFalse(val_fail["ok"])

            # Verify render_summary produces one-screen summary
            summary_md = selfcheck.render_summary(sc)
            self.assertIn("## Self-check summary", summary_md)
            self.assertIn("PASS", summary_md)
        finally:
            harness.doCleanups()


if __name__ == "__main__":
    unittest.main()
