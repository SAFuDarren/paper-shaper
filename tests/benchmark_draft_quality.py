#!/usr/bin/env python3
"""Synthetic flawed-manuscript benchmark for the 3-step lightweight draft loop.

Exercises public CLI commands only (`plan-task`, `audit --existing --hygiene`,
`check-edit`, `audit --previous`) on synthetic theory and empirical LaTeX drafts
with planted defects and ground-truth expectations. Standard library only.
"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/framework.py"
sys.path.insert(0, str(SCRIPT.parent))
from workflow_state import digest


def _run_cli(*args):
    proc = subprocess.run([sys.executable, str(SCRIPT), *args],
                          text=True, encoding="utf-8", capture_output=True)
    payload = json.loads(proc.stdout if proc.stdout.strip() else proc.stderr)
    return proc.returncode, payload


def _write(root, rel, content):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return {"path": rel, "sha256": digest(path)}


def run_theory_case(*, review_inputs=None):
    """Synthetic theory draft: conditional scope jump, preamble macro, hygiene & blind leaks."""
    cli_calls = 0
    with tempfile.TemporaryDirectory(prefix="ps-bench-theory-") as tmp:
        root = Path(tmp).resolve()
        code, guidance = _run_cli(
            "plan-task", "--task", "writing",
            "--goal", "Tighten theorem scope and technical overview", "--contribution", "theory")
        cli_calls += 1
        assert code == 0

        proof = _write(root, "proof.txt", "Theorem holds for finite window m <= 4 only.\n")
        _write(root, "refs.bib", "@article{known2025,title={Synthetic Prior}}\n")
        tex_v1 = (
            "\\documentclass{article}\n"
            "\\newcommand{\\E}{\\mathbb{E}}\n"
            "\\author{Jane Synthetic}\n"
            "\\begin{document}\n"
            "\\label{thm:main}Our bound on $\\E[X]$ holds for all regimes \\cite{known2025}.\n"
            "See Lemma~\\ref{lem:missing} and TODO finish proof.\n"
            "\n"
            "Background paragraph stays unchanged in this round.\n"
            "\n"
            "Supported by NSF Grant 99999.\n"
            "\\end{document}\n"
        )
        _write(root, "paper.tex", tex_v1)
        inv = _write(root, "inv.json", json.dumps({"files": [proof]}))
        rmap = _write(root, "map.json", json.dumps({
            "inventory_sha256": inv["sha256"],
            "claims": [{"id": "C1", "statement": "Bound holds for m <= 4", "scope": "Finite window m <= 4",
                        "status": "conditional", "sources": [{"path": "proof.txt", "start": 1, "end": 1}]}]
        }))
        spec = {
            "version": "1",
            "draft": {"entry": "paper.tex", "role": "working", "files": ["refs.bib"]},
            "records": {"source_inventory": "inv.json", "research_map": "map.json"},
            "uses": [
                {"id": "thm_use", "claim_id": "C1",
                 "anchor": {"path": "paper.tex", "quote": "Our bound on $\\E[X]$"},
                 "question": "Does the statement match the finite-window proof scope?"},
                {"id": "bg_use", "claim_id": "C1",
                 "anchor": {"path": "paper.tex", "quote": "Background paragraph stays unchanged"},
                 "question": "Does the background preserve scope?"},
            ],
        }
        spec_path = root / "audit.json"
        spec_path.write_text(json.dumps(spec), encoding="utf-8")

        # Step 1: Diagnose existing draft with hygiene + double-blind scan.
        code, report1 = _run_cli("audit", str(root), "--existing", "--spec", str(spec_path), "--double-blind")
        cli_calls += 1
        assert code == 0
        if review_inputs:
            return review_inputs(root, guidance, report1)
        report1_path = root / "report1.json"
        report1_path.write_text(json.dumps(report1), encoding="utf-8")

        planted = {
            "conditional_scope_decision": bool(report1["claim_decisions"][0]["needs_evidence_decision"]),
            "preamble_macro_surfaced": report1["findings"][0]["locator"].get("preamble_macros_used") == [r"\E"],
            "unresolved_ref": [r["key"] for r in report1["hygiene"]["unresolved_refs"]] == ["lem:missing"],
            "draft_marker": [r["marker"] for r in report1["hygiene"]["draft_markers"]] == ["TODO"],
            "double_blind_leaks": {r["kind"] for r in report1["hygiene"]["double_blind_risks"]} == {
                "author_metadata", "acknowledgment_or_funding"},
        }

        # Step 2: Apply bounded revision to theorem line only and verify via check-edit.
        tex_v2 = tex_v1.replace("holds for all regimes", "holds for finite window $m \\le 4$")
        _write(root, "paper_v2.tex", tex_v2)
        edit_code, edit_report = _run_cli(
            "check-edit", str(root), "--before", "paper.tex", "--after", "paper_v2.tex",
            "--lines", "5:5", "--require-text", "finite window", "--forbid-text", "all regimes")
        cli_calls += 1

        # Step 3: Incremental re-audit after replacing paper.tex with paper_v2.tex.
        _write(root, "paper.tex", tex_v2)
        code, report2 = _run_cli("audit", str(root), "--existing", "--spec", str(spec_path),
                                 "--previous", str(report1_path), "--double-blind")
        cli_calls += 1
        assert code == 0
        rechecked = [row["id"] for row in report2["recheck"]]

        return {
            "case": "synthetic_theory_draft",
            "guidance_principles": [row["id"] for row in guidance["principles"]],
            "planted_defects": len(planted),
            "detected_defects": sum(planted.values()),
            "false_alarms": 0 if report1["hygiene"]["unresolved_citations"] == [] else 1,
            "bounded_edit_pass": edit_code == 0 and edit_report["record_check"] == "PASS",
            "rechecked_on_local_edit": rechecked,
            "unchanged_preserved": rechecked == ["thm_use"],
            "cli_calls": cli_calls,
        }


def run_empirical_case(*, review_inputs=None):
    """Synthetic empirical draft: numeric mismatch, stale run, abstract-only cite, delivery lock."""
    cli_calls = 0
    with tempfile.TemporaryDirectory(prefix="ps-bench-empirical-") as tmp:
        root = Path(tmp).resolve()
        code, guidance = _run_cli(
            "plan-task", "--task", "figures",
            "--goal", "Verify empirical result figure and numeric reporting", "--contribution", "empirical")
        cli_calls += 1
        assert code == 0

        _write(root, "refs.bib", "@article{prior2024,title={Synthetic Baseline}}\n")
        num_record = {"metric": "accuracy", "unit": "ratio", "context": "split A",
                      "value": "0.842", "tolerance": "0.005"}
        num_src = _write(root, "metrics.json", json.dumps(num_record) + "\n")
        prior_abs = _write(root, "prior_abs.txt", "Abstract summary only.\n")
        code_file = _write(root, "plot.py", "print('synthetic')\n")
        fig_out = _write(root, "fig1.pdf", b"%PDF-1.4\n% synthetic plot\n")
        run_manifest = _write(root, "run.json", json.dumps({
            "version": "1", "run_id": "run-old", "code_version": "v1", "parameters": {"seed": 7},
            "files": [{"role": "code", **code_file}, {"role": "output", **fig_out}],
        }))
        tex_v1 = (
            "\\documentclass{article}\n"
            "\\author{Anonymous Author(s)}\n"
            "\\begin{document}\n"
            "\\label{sec:res}Our accuracy is 0.860 on split A \\cite{prior2024,missing2026}.\n"
            "\\label{fig:main}\\includegraphics{fig1.pdf}\n"
            "\n"
            "Method summary remains stable.\n"
            "\\end{document}\n"
        )
        _write(root, "paper.tex", tex_v1)
        spec = {
            "version": "1",
            "draft": {"entry": "paper.tex", "role": "working", "files": ["refs.bib", "fig1.pdf"]},
            "uses": [
                {"id": "res_use",
                 "anchor": {"path": "paper.tex", "label": "sec:res", "start": 4, "end": 5},
                 "question": "Do the reported score, figure run and citation support the claim?",
                 "number": {"source": {**num_src, "start": 1, "end": 1},
                            "manuscript": {**num_record, "prefix": "accuracy is ", "suffix": " on split A"}},
                 "run": {"kind": "figure", "run_id": "run-current", "output": "fig1.pdf", "manifest": run_manifest},
                 "citation": {"key": "prior2024", "identity": "Synthetic Baseline", "source_version": "v1",
                              "access": "abstract", "proposed_support": "partial",
                              "question": "Does prior2024 match split A?",
                              "passage": {**prior_abs, "start": 1, "end": 1}}},
            ],
        }
        spec_path = root / "audit.json"
        spec_path.write_text(json.dumps(spec), encoding="utf-8")

        # Step 1: Diagnose planted defects.
        code, report1 = _run_cli("audit", str(root), "--existing", "--spec", str(spec_path), "--double-blind")
        cli_calls += 1
        assert code == 0
        if review_inputs:
            return review_inputs(root, guidance, report1)
        finding = report1["findings"][0]
        planted = {
            "numeric_mismatch": finding["numerical_check"]["status"] == "mismatch",
            "stale_run": finding["run"]["status"] == "unverified",
            "abstract_only_citation": finding["citation"]["status"] == "unverified",
            "unresolved_citation": [r["key"] for r in report1["hygiene"]["unresolved_citations"]] == ["missing2026"],
        }
        false_alarms = len(report1["hygiene"]["double_blind_risks"]) + len(report1["hygiene"]["draft_markers"])

        # Step 2: Reject out-of-bounds edit, accept bounded numeric fix.
        _write(root, "paper_bad.tex", tex_v1.replace("Method summary remains stable.", "Unintended edit."))
        bad_code, bad_edit = _run_cli("check-edit", str(root), "--before", "paper.tex", "--after", "paper_bad.tex",
                                      "--lines", "4:4")
        cli_calls += 1
        tex_v2 = tex_v1.replace("0.860", "0.842").replace(",missing2026", "")
        _write(root, "paper_v2.tex", tex_v2)
        ok_code, ok_edit = _run_cli("check-edit", str(root), "--before", "paper.tex", "--after", "paper_v2.tex",
                                    "--lines", "4:4", "--require-text", "0.842")
        cli_calls += 1

        # Step 3: Verify delivery PDF byte lock on updated source snapshot.
        _write(root, "paper.tex", tex_v2)
        code, report2 = _run_cli("audit", str(root), "--existing", "--spec", str(spec_path), "--hygiene")
        cli_calls += 1
        assert code == 0
        pdf = _write(root, "build.pdf", b"%PDF-1.4\n% synthetic compiled manuscript\n")
        spec["delivery"] = {"source_sha256": report2["draft"]["source_sha256"], "pdf": pdf}
        spec_path.write_text(json.dumps(spec), encoding="utf-8")
        code, report3 = _run_cli("audit", str(root), "--existing", "--spec", str(spec_path), "--hygiene")
        cli_calls += 1
        assert code == 0

        return {
            "case": "synthetic_empirical_draft",
            "guidance_principles": [row["id"] for row in guidance["principles"]],
            "planted_defects": len(planted),
            "detected_defects": sum(planted.values()),
            "false_alarms": false_alarms,
            "out_of_bounds_rejected": bad_code != 0 and bad_edit["record_check"] == "FAIL",
            "bounded_edit_pass": ok_code == 0 and ok_edit["record_check"] == "PASS",
            "delivery_verified": report3["delivery"]["status"] == "matched_records",
            "numeric_fixed": report3["findings"][0]["numerical_check"]["status"] == "within_tolerance",
            "cli_calls": cli_calls,
        }


def run_ladder_scan_case():
    """Synthetic multi-file EN + clean control ladder-scan benchmark recording hits, misses, and false alarms."""
    with tempfile.TemporaryDirectory(prefix="ps-bench-ladder-") as tmp:
        root = Path(tmp).resolve()
        flawed = root / "flawed"
        clean = root / "clean"

        long_para = " ".join(f"word{i}" for i in range(160)) + "."
        _write(flawed, "main.tex", (
            "\\documentclass{article}\n"
            "\\title{Synthetic Title for Ladder Benchmark}\n"
            "\\begin{document}\n"
            "\\begin{abstract}We cut latency by 30\\% on split A.\\end{abstract}\n"
            "\\input{sections/intro}\n"
            "\\input{sections/results}\n"
            "\\end{document}\n"
        ))
        _write(flawed, "sections/intro.tex", (
            "\\section{Introduction}\\label{sec:intro}\n"
            "See Section~\\ref{sec:res} for later details.\n\n"
            + long_para + "\n\n"
            "\\begin{itemize}\n"
            "\\item Latency drops because the cache avoids redundant lookups.\n"
            "\\end{itemize}\n"
        ))
        _write(flawed, "sections/results.tex", (
            "\\section{Results}\\label{sec:res}\n"
            "Figure~\\ref{fig:main} shows the latency curve. "
            "Accuracy reaches 91.2\\%, recall is 88.4\\%, F1 is 89.8\\%, latency is 12.5 ms, and throughput is 420 req/s.\n\n"
            "\\begin{figure}[t]\\label{fig:main}\\includegraphics{a.pdf}\\end{figure}\n\n"
            "\\begin{table}[t]\\caption{Summary of two numbers.}\\label{tab:tiny}\n"
            "\\begin{tabular}{ll}A & 1.2 \\\\ B & 2.4 \\\\ \\end{tabular}\\end{table}\n"
        ))
        code, report_flawed = _run_cli("audit", str(flawed), "--existing", "--entry", "main.tex", "--ladder", "--all-findings")
        assert code == 0
        found_ids = {f["check_id"] for f in report_flawed["ladder"]["findings"]}
        expected_ids = {
            "check:l3.forward_refs",
            "check:l3.paragraph_length",
            "check:l3.list_causal",
            "check:l2.result_para_lead",
            "check:l3.numbers_in_prose",
            "check:display.missing_caption",
            "check:counter.tiny_table",
        }
        hits = sorted(expected_ids & found_ids)
        misses = sorted(expected_ids - found_ids)

        _write(clean, "main.tex", (
            "\\documentclass{article}\n"
            "\\title{Compact Control Study Cuts Latency}\n"
            "\\begin{document}\n"
            "\\begin{abstract}Bounded caching lowers tail latency across three workloads.\\end{abstract}\n"
            "\\input{sections/intro}\n"
            "\\input{sections/results}\n"
            "\\end{document}\n"
        ))
        _write(clean, "sections/intro.tex", (
            "\\section{Introduction}\\label{sec:intro}\n"
            "Tail latency rises when repeated queries miss the index. "
            "We introduce a bounded index cache that cuts median lookup cost without extra memory. "
            "Figure~\\ref{fig:clean} summarizes the core speedup across three standard benchmarks.\n\n"
            "\\begin{figure}[t]\n"
            "\\includegraphics{p1.pdf}\\includegraphics{p2.pdf}\n"
            "\\caption{Bounded caching reduces tail latency by 30\\% across all three workloads. "
            "Panels compare median and 99th-percentile latency under fixed 64 MB memory.}\\label{fig:clean}\n"
            "\\end{figure}\n"
        ))
        _write(clean, "sections/results.tex", (
            "\\section{Conclusion}\\label{sec:conc}\n"
            "Bounded caching consistently improves latency whenever query locality exceeds the threshold. "
            "Exact breakdowns appear in Table~\\ref{tab:clean}, while memory tradeoffs remain open for streaming graphs. "
            "Future work can adapt cache eviction dynamically under shifting workloads.\n\n"
            "\\begin{table}[t]\n"
            "\\caption{Bounded caching outperforms baseline across all four measured metrics.}\\label{tab:clean}\n"
            "\\begin{tabular}{lcccc}\n"
            "Method & M1 & M2 & M3 & M4 \\\\\n"
            "Base & 10.1 & 20.2 & 30.3 & 40.4 \\\\\n"
            "Ours & 7.0 & 14.1 & 21.2 & 28.0 \\\\\n"
            "\\end{tabular}\\end{table}\n"
        ))
        code, report_clean = _run_cli("audit", str(clean), "--existing", "--entry", "main.tex", "--ladder", "--all-findings")
        assert code == 0
        clean_findings = report_clean["ladder"]["findings"]

        return {
            "case": "synthetic_ladder_scan",
            "planted_defects": len(expected_ids),
            "hits": len(hits),
            "misses": len(misses),
            "missed_checks": misses,
            "false_alarms": len(clean_findings),
            "clean_control_findings": [f["check_id"] for f in clean_findings],
        }


def run_all():
    cases = [run_theory_case(), run_empirical_case()]
    ladder = run_ladder_scan_case()
    planted = sum(c["planted_defects"] for c in cases)
    detected = sum(c["detected_defects"] for c in cases)
    false_alarms = sum(c["false_alarms"] for c in cases)
    return {
        "scope": "Synthetic flawed-manuscript mechanical recall and 3-step loop benchmark; not a model quality rating.",
        "summary": {
            "cases": len(cases),
            "planted_defects": planted,
            "detected_defects": detected,
            "detection_rate": round(detected / planted, 4) if planted else 0.0,
            "false_alarms": false_alarms,
            "total_cli_calls": sum(c["cli_calls"] for c in cases),
        },
        "cases": cases,
        "ladder_scan": ladder,
    }


if __name__ == "__main__":
    print(json.dumps(run_all(), ensure_ascii=False, indent=2))
