"""Verify compression-ladder extraction and reader-cost scan (#58)."""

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

import ladder_scan
import benchmark_draft_quality as bench


def write_files(root, mapping):
    for rel, content in mapping.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


class LadderScanTest(unittest.TestCase):
    def run_cli(self, *args, env_extra=None, code=0):
        env = dict(os.environ)
        if env_extra:
            env.update(env_extra)
        proc = subprocess.run(
            [sys.executable, "-B", str(CLI), *args],
            cwd=ROOT,
            capture_output=True,
            encoding="utf-8",
            env=env,
            timeout=30,
        )
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        return proc.stdout

    def _make_flawed_en_draft(self, root):
        long_para = " ".join(f"token{i}" for i in range(155)) + "."
        unanchored_para = " ".join(f"prose{i}" for i in range(110)) + "."
        macros = "\n".join(f"\\newcommand{{\\sym{chr(65+i)}}}{{\\mathcal{{{chr(65+i)}}}}}" for i in range(9))
        sym_use = " ".join(f"$\\sym{chr(65+i)}$" for i in range(9))

        main_tex = (
            "\\documentclass{article}\n"
            f"{macros}\n"
            "\\title{Synthetic Multi-File Paper for Ladder Scan}\n"
            "\\begin{document}\n"
            "\\begin{abstract}Bounded caching lowers tail latency across three workloads.\\end{abstract}\n"
            "\\input{sections/intro}\n"
            "\\input{sections/method}\n"
            "\\input{sections/results}\n"
            "\\input{sections/conclusion}\n"
            "\\appendix\n"
            "\\input{sections/appendix}\n"
            "\\end{document}\n"
        )
        intro_tex = (
            "\\section{Introduction}\\label{sec:intro}\n"
            "Tail latency remains high in distributed indexes; see Section~\\ref{sec:results} for evaluation.\n\n"
            "\\begin{assumption}\\label{assump:bound}The arrival rate stays below capacity.\\end{assumption}\n\n"
            "\\begin{itemize}\n"
            "\\item First contribution cuts latency because redundant lookups are avoided.\n"
            "\\item Second contribution bounds memory overhead across workloads.\n"
            "\\end{itemize}\n\n"
            "We compare Figure~\\ref{fig:second} before Figure~\\ref{fig:first} and inspect Table~\\ref{tab:wide}.\n"
        )
        method_tex = (
            "\\section{Method}\\label{sec:method}\n"
            f"We introduce symbols {sym_use} to model the index state.\n\n"
            + long_para + "\n\n"
            "\\begin{equation}a = 1\\end{equation}\n"
            "\\begin{equation}b = 2\\end{equation}\n"
            "\\begin{equation}c = 3\\end{equation}\n"
            "\\begin{equation}d = 4\\end{equation}\n\n"
            "Short sentence one.\n\n"
            "Short sentence two.\n\n"
            "Short sentence three.\n\n"
            + unanchored_para + "\n\n"
            + unanchored_para + "\n\n"
            + unanchored_para + "\n\n"
            "\\begin{theorem}\\label{thm:main}Under bounded arrival, tail latency stays finite.\\end{theorem}\n"
        )
        results_tex = (
            "\\section{Results}\\label{sec:results}\n"
            "Figure~\\ref{fig:first} shows that under Assumption~\\ref{assump:bound} "
            "accuracy is 91.2\\%, recall is 88.4\\%, F1 is 89.8\\%, latency is \\SI{12.5}{ms}, and throughput is \\num{420}.\n\n"
            "\\begin{figure}[t]\\label{fig:first}\n"
            "\\includegraphics{only_one.pdf}\n"
            "\\caption{Overview of latency.}\\end{figure}\n\n"
            "\\begin{figure}[t]\\label{fig:second}\n"
            "\\begin{subfigure}{0.45\\linewidth}\\includegraphics{a.pdf}\\label{fig:sub_used}\\end{subfigure}\n"
            "\\begin{subfigure}{0.45\\linewidth}\\includegraphics{b.pdf}\\label{fig:sub_unused}\\end{subfigure}\n"
            "\\caption{Caching reduces latency across workloads. Sentence two adds settings. "
            "Sentence three adds hardware details. Sentence four exceeds the caption budget.}\n"
            "\\end{figure}\n\n"
            "\\begin{figure}[t]\\label{fig:nocap}\\includegraphics{nocap.pdf}\\end{figure}\n\n"
            "\\begin{table}[t]\\label{tab:tiny}\\caption{Tiny comparison holds two values.}\n"
            "\\begin{tabular}{ll}Base & 91.2\\% \\\\ Ours & 88.4\\% \\\\ \\end{tabular}\\end{table}\n\n"
            "\\begin{table}[t]\\label{tab:wide}\\caption{Oversized main table exceeds rows and columns.}\n"
            "\\begin{tabular}{lcccccc}\n"
            "M & C1 & C2 & C3 & C4 & C5 & C6 \\\\\n"
            "R1 & 1.1 & 2.2 & 3.3 & 4.4 & 5.5 & 6.6 \\\\\n"
            "R2 & 1.2 & 2.3 & 3.4 & 4.5 & 5.6 & 6.7 \\\\\n"
            "R3 & 1.3 & 2.4 & 3.5 & 4.6 & 5.7 & 6.8 \\\\\n"
            "R4 & 1.4 & 2.5 & 3.6 & 4.7 & 5.8 & 6.9 \\\\\n"
            "R5 & 1.5 & 2.6 & 3.7 & 4.8 & 5.9 & 7.0 \\\\\n"
            "R6 & 1.6 & 2.7 & 3.8 & 4.9 & 6.0 & 7.1 \\\\\n"
            "R7 & 1.7 & 2.8 & 3.9 & 5.0 & 6.1 & 7.2 \\\\\n"
            "R8 & 1.8 & 2.9 & 4.0 & 5.1 & 6.2 & 7.3 \\\\\n"
            "\\end{tabular}\\end{table}\n\n"
            "Subpanel~\\ref{fig:sub_used} confirms the bound.\n"
        )
        conclusion_tex = (
            "\\section{Conclusion}\\label{sec:conc}\n"
            "\\begin{itemize}\n"
            "\\item Point one covers bounded caching latency.\n"
            "\\item Point two covers memory stability under load.\n"
            "\\item Point three covers open streaming workloads.\n"
            "\\item Point four covers adaptive eviction tuning.\n"
            "\\end{itemize}\n"
        )
        appendix_tex = (
            "\\section{Proofs}\\label{sec:app}\n"
            "Appendix prose should not trigger main-text limits even with 1.1, 2.2, 3.3, 4.4, 5.5, 6.6.\n"
        )
        aux_text = (
            "\\newlabel{sec:intro}{{1}{1}{Introduction}{section.1}{}}\n"
            "\\newlabel{assump:bound}{{1}{1}}\n"
            "\\newlabel{sec:method}{{2}{2}{Method}{section.2}{}}\n"
            "\\newlabel{thm:main}{{1}{3}}\n"
            "\\newlabel{sec:results}{{3}{5}{Results}{section.3}{}}\n"
            "\\newlabel{fig:first}{{1}{5}}\n"
            "\\newlabel{fig:second}{{2}{5}}\n"
            "\\newlabel{fig:nocap}{{3}{5}}\n"
            "\\newlabel{tab:tiny}{{1}{5}}\n"
            "\\newlabel{tab:wide}{{2}{6}}\n"
            "\\newlabel{sec:conc}{{4}{7}{Conclusion}{section.4}{}}\n"
            "\\newlabel{sec:app}{{A}{8}{Proofs}{section.A}{}}\n"
        )
        build_log = "This is pdfTeX\n[1] [2] [3] [4] [5] [6] [7] [8]\nOutput written on main.pdf (8 pages, 120000 bytes).\n"
        write_files(root, {
            "main.tex": main_tex,
            "sections/intro.tex": intro_tex,
            "sections/method.tex": method_tex,
            "sections/results.tex": results_tex,
            "sections/conclusion.tex": conclusion_tex,
            "sections/appendix.tex": appendix_tex,
            "main.aux": aux_text,
            "main.log": build_log,
        })

    def test_flawed_en_multifile_locates_every_metric_and_uses_aux_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_flawed_en_draft(root)
            report = ladder_scan.scan(
                root, ["main.tex"],
                aux_path="main.aux",
                build_log_path="main.log",
                attention_budget={"Introduction": 0.2, "Method": 0.2, "Results": 0.4, "Conclusion": 0.2},
                all_findings=True,
            )
            self.assertEqual(report["position_source"], "aux")
            self.assertEqual(
                report["checked_tex_files"],
                ["main.tex", "sections/intro.tex", "sections/method.tex",
                 "sections/results.tex", "sections/conclusion.tex", "sections/appendix.tex"],
            )

            # Verify ladder extraction & side-by-side claim layers
            ladder = report["ladder"]
            self.assertEqual(ladder["title"]["text"], "Synthetic Multi-File Paper for Ladder Scan")
            self.assertIn("tail latency", ladder["abstract"]["text"])
            self.assertEqual(len(ladder["contributions"]), 2)
            self.assertEqual(len(ladder["theorems"]), 1)
            self.assertTrue(ladder["lead_sentences"])
            self.assertIsNotNone(ladder["conclusion"])
            side = ladder["claim_layers_side_by_side"]
            self.assertEqual(side["title"], ladder["title"]["text"])
            self.assertTrue(side["display_leads"])
            self.assertTrue(side["main_theorems"])

            # Verify every single #58 finding check is triggered
            found = {f["check_id"] for f in report["findings"]}
            expected = {
                "check:l1.section_share",
                "check:l1.duplicate_carrier",
                "check:l2.informative_caption_lead",
                "check:l2.early_skim_placement",
                "check:l2.result_para_lead",
                "check:l3.paragraph_length",
                "check:l3.unanchored_prose_run",
                "check:l3.numbers_in_prose",
                "check:l3.forward_refs",
                "check:l3.distant_premise",
                "check:l3.new_symbols_per_section",
                "check:l3.display_math_run",
                "check:l3.list_share",
                "check:l3.list_causal",
                "check:display.missing_caption",
                "check:display.numbering_order",
                "check:display.unreferenced_subfigures",
                "check:display.sparse_single_panel",
                "check:display.float_distance",
                "check:display.caption_length",
                "check:display.table_size",
                "check:counter.short_para_run",
                "check:counter.tiny_table",
                "check:counter.floats_per_page",
            }
            missing = sorted(expected - found)
            self.assertEqual(missing, [], f"missed checks: {missing}")

            # Verify page-based metrics when .aux + log are supplied
            self.assertEqual(report["metrics"]["skim_positions"]["total_pages"], 8)
            self.assertFalse(report["metrics"]["skim_positions"]["first_main_display"]["on_skim_path"])
            sec_by_title = {s["title"]: s for s in report["metrics"]["sections"]}
            self.assertIn("page_share", sec_by_title["Method"])

            # Verify every finding carries rule, layer, cost_quantity, location, fix_form
            for f in report["findings"]:
                self.assertTrue(f["rule"])
                self.assertIn(f["layer"], {"L1", "L2", "L3"})
                self.assertIn(f["cost_quantity"], {"layered_access", "momentary_load", "attention_and_trust", "fidelity"})
                self.assertTrue(f["fix_form"])
                self.assertIn("path", f["location"])

            # Without .aux, position_source falls back to estimated_source_order
            no_aux = ladder_scan.scan(root, ["main.tex"], all_findings=True)
            self.assertEqual(no_aux["position_source"], "estimated_source_order")
            no_aux_ids = {f["check_id"] for f in no_aux["findings"]}
            self.assertIn("check:l3.distant_premise", no_aux_ids)
            self.assertIn("check:display.float_distance", no_aux_ids)
            self.assertNotIn("check:counter.floats_per_page", no_aux_ids)

    def test_cjk_multifile_fixture_and_cp1252_utf8_stability(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            long_cjk = "有界索引缓存机制能够在固定内存约束下稳定降低分布式检索系统的尾部延迟表现。" * 10
            write_files(root, {
                "main.tex": (
                    "\\documentclass{article}\n"
                    "\\title{有界索引缓存显著降低尾部延迟}\n"
                    "\\begin{document}\n"
                    "\\begin{abstract}本文提出有界缓存策略，在三种负载下降低尾延迟。\\end{abstract}\n"
                    "\\input{sections/intro}\n"
                    "\\input{sections/results}\n"
                    "\\end{document}\n"
                ),
                "sections/intro.tex": (
                    "\\section{引言}\\label{sec:intro}\n"
                    + long_cjk + "\n\n"
                    "\\begin{itemize}\n"
                    "\\item 延迟下降因为缓存消除了重复检索开销。\n"
                    "\\end{itemize}\n"
                ),
                "sections/results.tex": (
                    "\\section{实验与结论}\\label{sec:res}\n"
                    "图~\\ref{fig:cjk}展示了主要对比，准确率 91.2\\%，召回率 88.4\\%，F1 为 89.8\\%，延迟 12.5 毫秒，吞吐 420 次。\n\n"
                    "\\begin{figure}[t]\\label{fig:cjk}\n"
                    "\\includegraphics{cjk.pdf}\n"
                    "\\caption{关于延迟的示意图。}\\end{figure}\n\n"
                    "\\begin{table}[t]\\label{tab:cjk}\\caption{对比结果给出核心指标。}\n"
                    "\\begin{tabular}{ll}基线 & 91.2\\% \\\\ 本文 & 88.4\\% \\\\ \\end{tabular}\\end{table}\n"
                ),
            })

            json_out = self.run_cli(
                "audit", str(root), "--existing", "--entry", "main.tex", "--ladder", "--all-findings",
                env_extra={"PYTHONIOENCODING": "cp1252"},
            )
            payload = json.loads(json_out)
            found = {f["check_id"] for f in payload["ladder"]["findings"]}
            for cid in (
                "check:l3.paragraph_length",
                "check:l3.list_causal",
                "check:l2.result_para_lead",
                "check:l3.numbers_in_prose",
                "check:l1.duplicate_carrier",
                "check:l2.informative_caption_lead",
                "check:counter.tiny_table",
            ):
                self.assertIn(cid, found, f"missing CJK check {cid}")

            md_out = self.run_cli(
                "audit", str(root), "--existing", "--entry", "main.tex", "--ladder", "--render-md",
                env_extra={"PYTHONIOENCODING": "cp1252"},
            )
            self.assertIn("有界索引缓存显著降低尾部延迟", md_out)
            self.assertIn("Claim-carrying layers (side by side)", md_out)

    def test_clean_controls_have_zero_false_alarms(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            en = root / "en"
            zh = root / "zh"
            write_files(en, {
                "main.tex": (
                    "\\documentclass{article}\n"
                    "\\title{Bounded Caching Reduces Tail Latency Across Workloads}\n"
                    "\\begin{document}\n"
                    "\\begin{abstract}Bounded caching cuts tail latency without raising peak memory.\\end{abstract}\n"
                    "\\input{sections/intro}\n"
                    "\\input{sections/conclusion}\n"
                    "\\end{document}\n"
                ),
                "sections/intro.tex": (
                    "\\section{Introduction}\\label{sec:intro}\n"
                    "Distributed lookups stall when hot keys miss local memory. "
                    "We introduce bounded caching to keep lookup cost predictable under fixed memory budgets. "
                    "Our main comparison in Fig.~\\ref{fig:clean} establishes consistent latency gains.\n\n"
                    "\\begin{figure}[t]\\label{fig:clean}\n"
                    "\\includegraphics{a.pdf}\\includegraphics{b.pdf}\n"
                    "\\caption{Bounded caching cuts tail latency by 30\\% across all three workloads. "
                    "Panels show median and 99th-percentile latency at 64 MB memory.}\n"
                    "\\end{figure}\n"
                ),
                "sections/conclusion.tex": (
                    "\\section{Conclusion}\\label{sec:conc}\n"
                    "Bounded caching improves query latency whenever workload locality exceeds the cache horizon. "
                    "Table~\\ref{tab:clean} reports the exact figures while dynamic eviction remains open for streaming graphs. "
                    "These boundaries define where the method applies reliably in practice.\n\n"
                    "\\begin{table}[t]\\label{tab:clean}\n"
                    "\\caption{Bounded caching outperforms baseline across all four workload metrics.}\n"
                    "\\begin{tabular}{lcccc}\n"
                    "Method & M1 & M2 & M3 & M4 \\\\\n"
                    "Base & 10.1 & 20.2 & 30.3 & 40.4 \\\\\n"
                    "Ours & 7.0 & 14.1 & 21.2 & 28.0 \\\\\n"
                    "\\end{tabular}\\end{table}\n"
                ),
            })
            write_files(zh, {
                "main.tex": (
                    "\\documentclass{article}\n"
                    "\\title{有界缓存稳定降低多负载尾延迟}\n"
                    "\\begin{document}\n"
                    "\\begin{abstract}有界缓存策略在固定内存约束下稳定降低尾部延迟。\\end{abstract}\n"
                    "\\section{引言}\\label{sec:intro}\n"
                    "热点查询反复未命中会放大尾部延迟。本文提出有界缓存策略，在固定内存下控制检索开销。主要增益见图~\\ref{fig:ok}。\n\n"
                    "\\begin{figure}[t]\\label{fig:ok}\n"
                    "\\includegraphics{a.pdf}\\includegraphics{b.pdf}\n"
                    "\\caption{有界缓存在三类负载下均显著降低尾部延迟。左右子图分别对比中位延迟与九九分位延迟。}\n"
                    "\\end{figure}\n\n"
                    "\\section{结论}\\label{sec:conc}\n"
                    "当查询局部性超过阈值时，有界缓存可稳定改善尾延迟。精确对比见表~\\ref{tab:ok}，流式图负载的动态淘汰留待后续研究。\n\n"
                    "\\begin{table}[t]\\label{tab:ok}\n"
                    "\\caption{有界缓存在四项指标上均优于基线方法。}\n"
                    "\\begin{tabular}{lcccc}\n"
                    "方法 & M1 & M2 & M3 & M4 \\\\\n"
                    "基线 & 10.1 & 20.2 & 30.3 & 40.4 \\\\\n"
                    "本文 & 7.0 & 14.1 & 21.2 & 28.0 \\\\\n"
                    "\\end{tabular}\\end{table}\n"
                    "\\end{document}\n"
                ),
            })
            en_report = ladder_scan.scan(en, ["main.tex"], all_findings=True)
            zh_report = ladder_scan.scan(zh, ["main.tex"], all_findings=True)
            self.assertEqual(en_report["findings"], [])
            self.assertEqual(zh_report["findings"], [])

    def test_top_n_truncation_and_hygiene_status_unaffected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_flawed_en_draft(root)
            hyg_only = json.loads(self.run_cli("audit", str(root), "--existing", "--entry", "main.tex", "--hygiene"))
            both = json.loads(self.run_cli("audit", str(root), "--existing", "--entry", "main.tex", "--hygiene", "--ladder", "--aux", "main.aux"))
            all_rep = json.loads(self.run_cli("audit", str(root), "--existing", "--entry", "main.tex", "--ladder", "--aux", "main.aux", "--all-findings"))

            # Advisory report must not mutate hygiene status
            self.assertEqual(both["hygiene"]["status"], hyg_only["hygiene"]["status"])
            self.assertTrue(both["ladder"]["advisory"])

            # Default shows top 10; --all-findings shows full list
            self.assertEqual(both["ladder"]["metrics"]["shown_findings"], 10)
            self.assertTrue(both["ladder"]["metrics"]["truncated"])
            self.assertGreater(all_rep["ladder"]["metrics"]["total_findings"], 10)
            self.assertEqual(len(all_rep["ladder"]["findings"]), all_rep["ladder"]["metrics"]["total_findings"])
            self.assertFalse(all_rep["ladder"]["metrics"]["truncated"])

            md = self.run_cli("audit", str(root), "--existing", "--entry", "main.tex", "--ladder", "--aux", "main.aux", "--render-md")
            self.assertIn("--all-findings", md)

    def test_workflow_mode_supports_ladder_flag(self):
        from test_framework import FrameworkCLI
        harness = FrameworkCLI("test_legacy_workflow_keeps_its_old_contract_without_rewriting_approvals")
        harness.setUp()
        try:
            for _ in range(2):
                harness.deliver()
                harness.approve()
            tex = (
                "\\documentclass{article}\n"
                "\\title{Workflow Draft}\\begin{document}\n"
                "\\section{Introduction}\\label{sec:intro}\n"
                "See Section~\\ref{sec:res}.\n"
                "\\section{Results}\\label{sec:res}\n"
                "Figure~\\ref{fig:w} shows results.\n"
                "\\begin{figure}[t]\\label{fig:w}\\includegraphics{w.pdf}\\end{figure}\n"
                "\\end{document}\n"
            )
            proj_root = Path(harness.state()["project_root"])
            (proj_root / "draft.tex").write_text(tex, encoding="utf-8")
            spec_path = harness.work / "audit_spec.json"
            spec_path.write_text(json.dumps({
                "version": "1",
                "draft": {"entry": "draft.tex", "role": "working", "files": []},
                "uses": [{
                    "id": "u1",
                    "anchor": {"path": "draft.tex", "quote": "See Section"},
                    "question": "Check workflow ladder scan",
                }],
            }), encoding="utf-8")
            out = harness.cli("audit", "--spec", str(spec_path), "--ladder", "--all-findings")
            self.assertIn("ladder", out)
            ids = {f["check_id"] for f in out["ladder"]["findings"]}
            self.assertIn("check:display.missing_caption", ids)
            self.assertIn("check:l2.result_para_lead", ids)
        finally:
            harness.doCleanups()

    def test_draft_quality_benchmark_records_ladder_hits_misses_and_false_alarms(self):
        report = bench.run_all()
        ladder = report["ladder_scan"]
        self.assertEqual(ladder["misses"], 0, f"missed: {ladder['missed_checks']}")
        self.assertEqual(ladder["hits"], ladder["planted_defects"])
        self.assertEqual(ladder["false_alarms"], 0, f"false alarms: {ladder['clean_control_findings']}")


if __name__ == "__main__":
    unittest.main()
