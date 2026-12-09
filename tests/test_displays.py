"""Verify display production, deterministic file checks, visual checks, overview tables, and theorem displays (#62)."""

import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
CLI = SCRIPTS / "framework.py"
sys.path.insert(0, str(SCRIPTS))

import displays
import manuscript_audit as ma
import workflow_state as core


def make_synthetic_png(width, height):
    """Build a minimal valid PNG header + IHDR + pHYs (300 DPI) + IEND using stdlib only."""
    def chunk(tag, payload):
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    # 300 DPI = 11811 pixels per meter
    phys = struct.pack(">IIB", 11811, 11811, 1)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"pHYs", phys) + chunk(b"IEND", b"")


def make_synthetic_pdf(width_pt, height_pt):
    return (
        f"%PDF-1.4\n1 0 obj\n<< /Type /Page /MediaBox [0 0 {width_pt} {height_pt}] >>\nendobj\n%%EOF\n"
    ).encode("ascii")


class DisplaysTest(unittest.TestCase):
    def test_table_spec_generates_booktabs_table_and_detects_planted_source_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            metrics_path = root / "metrics.json"
            metrics_path.write_text(json.dumps({
                "base": {"p99": 18.4, "mem": 64.0},
                "ours": {"p99": 12.1, "mem": 63.5},
            }), encoding="utf-8")
            table_spec = {
                "placement": "main",
                "decimals": 1,
                "highlight_rule": "Bold marks the lowest latency.",
                "columns": [
                    {"id": "p99", "header": "p99 Latency", "unit": "ms", "decimals": 1},
                    {"id": "mem", "header": "Memory", "unit": "MB", "decimals": 1},
                ],
                "rows": [
                    {"id": "r_base", "label": "Baseline", "cells": [
                        {"column_id": "p99", "value": 18.4, "source_path": "metrics.json", "source_key": "base.p99"},
                        {"column_id": "mem", "value": 64.0, "source_path": "metrics.json", "source_key": "base.mem"},
                    ]},
                    {"id": "r_ours", "label": "Ours", "cells": [
                        {"column_id": "p99", "value": 12.1, "source_path": "metrics.json", "source_key": "ours.p99", "highlight": True},
                        {"column_id": "mem", "value": 63.5, "source_path": "metrics.json", "source_key": "ours.mem"},
                    ]},
                ],
            }
            out = displays.generate_overview_table(
                root, table_spec, caption="Bounded caching lowers tail latency across workloads.", label="tab:overview",
            )
            latex = out["latex"]
            self.assertIn("\\toprule", latex)
            self.assertIn("\\midrule", latex)
            self.assertIn("\\bottomrule", latex)
            self.assertNotIn("|", latex)
            self.assertIn("p99 Latency (ms)", latex)
            self.assertIn("Bold marks the lowest latency.", latex)
            self.assertIn("\\textbf{12.1}", latex)

            # Audit every cell through manuscript_audit.existing
            (root / "paper.tex").write_text(
                "\\documentclass{article}\\begin{document}\n" + latex + "\\end{document}\n",
                encoding="utf-8",
            )
            spec = {
                "version": "1",
                "draft": {"entry": "paper.tex", "role": "working", "files": []},
                "uses": [{
                    "id": "overview_table_use",
                    "anchor": {"path": "paper.tex", "label": "tab:overview", "start": 2, "end": 14},
                    "question": "Do all overview table cells match registered sources?",
                    "number": {"cells": out["cell_checks"]},
                }],
            }
            rep1 = ma.existing(root, spec, {"files": []}, {"claims": []})
            self.assertEqual(rep1["findings"][0]["numerical_check"]["status"], "within_tolerance")
            self.assertEqual(rep1["findings"][0]["status"], "mechanical_checks_complete")

            # Plant a change to a source value -> detected as mismatch!
            metrics_path.write_text(json.dumps({
                "base": {"p99": 18.4, "mem": 64.0},
                "ours": {"p99": 15.9, "mem": 63.5},
            }), encoding="utf-8")
            rep2 = ma.existing(root, spec, {"files": []}, {"claims": []})
            self.assertEqual(rep2["findings"][0]["numerical_check"]["status"], "mismatch")
            self.assertEqual(rep2["findings"][0]["status"], "mismatch")

    def test_figure_request_manifest_and_deterministic_file_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_item = {
                "id": "fig_main", "kind": "figure", "role": "figure", "size": "column",
                "style_key": "palette-v1", "message": "Latency drops 30%",
                "comparison": "Ours vs baseline", "caption_requirements": "Result first",
                "panels": [{"id": "a", "fixed": "64MB", "varies": "load"}],
                "axes": [{"label": "p99 latency", "quantity": "latency", "unit": "ms", "notation_symbol": "\\tau"}],
            }
            req = displays.figure_request_payload(plan_item, output_path="figs/good.pdf", data_sources=["metrics.json"])
            self.assertEqual(req["display_id"], "fig_main")
            self.assertEqual(req["axes"][0]["unit"], "ms")

            # Produce synthetic figures: good vector PDF, downscaled vector PDF, raster PNG
            (root / "figs").mkdir()
            (root / "plot.py").write_text("print('plot')\n", encoding="utf-8")
            (root / "figs" / "good.pdf").write_bytes(make_synthetic_pdf(240, 160))
            (root / "figs" / "huge.pdf").write_bytes(make_synthetic_pdf(600, 300))
            (root / "figs" / "raster.png").write_bytes(make_synthetic_png(600, 400))

            manifest = displays.build_run_manifest(
                root, run_id="run-1", code_version="v1", parameters={"seed": 1},
                code_path="plot.py", output_path="figs/good.pdf",
            )
            mf_path = root / "run_fig.json"
            mf_path.write_text(json.dumps(manifest), encoding="utf-8")

            # Verify manifest binds cleanly with manuscript_audit.run_provenance
            (root / "clean.tex").write_text(
                "\\documentclass{article}\\begin{document}\n"
                "\\begin{figure}[t]\\includegraphics[width=\\columnwidth]{figs/good.pdf}\\end{figure}\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            clean_res = displays.check_figure_files(root, ["clean.tex"], manifests=[manifest])
            self.assertEqual(clean_res["findings"], [])
            self.assertEqual(clean_res["inspected"][0]["scale_factor"], 1.0)

            # Flawed tex: raster plot + downscaled PDF (<0.6) + missing file + inconsistent widths
            (root / "flawed.tex").write_text(
                "\\documentclass{article}\\begin{document}\n"
                "\\begin{figure}[t]\\includegraphics[width=\\columnwidth]{figs/huge.pdf}\\end{figure}\n"
                "\\begin{figure}[t]\\includegraphics[width=0.5\\columnwidth]{figs/raster.png}\\end{figure}\n"
                "\\begin{figure}[t]\\includegraphics[width=\\columnwidth]{figs/missing.pdf}\\end{figure}\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            flawed_res = displays.check_figure_files(root, ["flawed.tex"], manifests=[manifest])
            msgs = " | ".join(f["message"] for f in flawed_res["findings"])
            self.assertIn("downscaled", msgs)
            self.assertIn("Raster plot", msgs)
            self.assertIn("600x400 px", msgs)
            self.assertIn("missing", msgs)
            self.assertIn("Inconsistent widths", msgs)

            # Mutate good.pdf to trigger manifest mismatch
            (root / "figs" / "good.pdf").write_bytes(make_synthetic_pdf(240, 170))
            stale_res = displays.check_figure_files(root, ["clean.tex"], manifests=[manifest])
            self.assertTrue(any("manifest" in f["message"] for f in stale_res["findings"]))

    def test_visual_check_mock_runner_under_cp1252_and_theorem_displays(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mock_runner = root / "visual_mock.py"
            mock_runner.write_text(
                "import json, sys\n"
                "req = json.loads(sys.stdin.buffer.read().decode('utf-8'))\n"
                "checks = {\n"
                "  'title_states_result': {'passed': True},\n"
                "  'axes_match_plan_and_body': {'passed': False, 'note': 'Y-axis shows seconds instead of planned ms'},\n"
                "  'panels_show_fixed_and_varies': {'passed': True},\n"
                "  'direct_labels_or_clear_legend': {'passed': True},\n"
                "  'color_matches_style_key': {'passed': True},\n"
                "  'data_density_justifies_space': {'passed': True},\n"
                "  'no_default_plotting_style': {'passed': True},\n"
                "  'text_legible_at_print_size': {'passed': True},\n"
                "  'colorblind_and_greyscale_safe': {'passed': True},\n"
                "}\n"
                "sys.stdout.buffer.write(json.dumps({\n"
                "  'version': '1', 'display_id': req['display_id'], 'image_path': req['output_path'], 'checks': checks\n"
                "}).encode('utf-8'))\n",
                encoding="utf-8",
            )
            plan_item = {"id": "fig_main", "message": "Latency drops", "axes": [{"label": "Latency", "unit": "ms"}]}
            req = displays.figure_request_payload(plan_item, output_path="figs/main.pdf")
            proc = subprocess.run(
                [sys.executable, str(mock_runner)],
                input=json.dumps(req).encode("utf-8"),
                capture_output=True,
                env={**os.environ, "PYTHONIOENCODING": "cp1252"},
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            vc_record = json.loads(proc.stdout.decode("utf-8"))
            findings = displays.visual_check_findings(vc_record, plan_item)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0]["check_id"], "check:display.visual_axes_and_title")
            self.assertIn("seconds instead of planned ms", findings[0]["message"])

            # Invalid visual check (failed criterion without note) rejected
            bad = json.loads(json.dumps(vc_record))
            bad["checks"]["axes_match_plan_and_body"]["note"] = ""
            with self.assertRaises(ValueError):
                displays.validate_visual_check(bad, plan_item)

            # Theory displays check: missing inline premise vs valid inline premise
            (root / "theory.tex").write_text(
                "\\documentclass{article}\\begin{document}\n"
                "\\section{Main Results}\n"
                "\\begin{theorem}\\label{thm:good}Under bounded arrival rate, tail latency remains finite.\\end{theorem}\n"
                "\\begin{theorem}\\label{thm:bad}The estimator converges rapidly.\\end{theorem}\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            thm_res = displays.check_theorem_displays(root, ["theory.tex"])
            self.assertEqual(thm_res["theorems_checked"], 2)
            self.assertEqual(len(thm_res["findings"]), 1)
            self.assertIn("thm:bad", thm_res["findings"][0]["message"])


if __name__ == "__main__":
    unittest.main()
