"""Existing-draft top-down four-pass revision orchestrator (#61)."""

from difflib import unified_diff
import json
from pathlib import Path

import edit_scope
import ladder_scan as ls
import selfcheck
import craft_checklists
import venue_conventions
import decision_cards
import workflow_state as core

PASS_ORDER = ("skeleton", "displays", "paragraphs", "sentences")
PASS_BY_CHECK_PREFIX = (
    ("check:l2.cross_layer_consistency", "skeleton"),
    ("check:l2.early_skim_placement", "skeleton"),
    ("check:l1.section_share", "skeleton"),
    ("check:l3.forward_refs", "skeleton"),
    ("check:retelling.", "skeleton"),
    ("check:display.", "displays"),
    ("check:counter.tiny_table", "displays"),
    ("check:counter.floats_per_page", "displays"),
    ("check:l1.duplicate_carrier", "displays"),
    ("check:l2.informative_caption_lead", "displays"),
    ("check:l3.numbers_in_prose", "displays"),
    ("check:l3.paragraph_length", "paragraphs"),
    ("check:l3.unanchored_prose_run", "paragraphs"),
    ("check:l3.list_", "paragraphs"),
    ("check:l3.display_math_run", "paragraphs"),
    ("check:l3.distant_premise", "paragraphs"),
    ("check:l3.new_symbols_per_section", "paragraphs"),
    ("check:counter.short_para_run", "paragraphs"),
    ("check:l2.result_para_lead", "paragraphs"),
    ("check:lint.", "sentences"),
)


def classify_pass(check_id):
    for prefix, target_pass in PASS_BY_CHECK_PREFIX:
        if check_id.startswith(prefix):
            return target_pass
    return "sentences"


def propose_candidates(ladder_report):
    """Build concrete L0 and L1 candidate summaries from the extracted draft ladder (#64)."""
    side = (ladder_report or {}).get("ladder", {}).get("claim_layers_side_by_side", {})
    title = side.get("title") or ""
    abstract = side.get("abstract") or ""
    first_abs = ls._split_sentences(abstract)[0] if abstract else ""
    conc = side.get("conclusion") or ""
    first_conc = ls._split_sentences(conc)[0] if conc else ""
    l0_candidates = []
    for cid, label, text in (
        ("l0_title", "From title", title),
        ("l0_abstract", "From abstract lead", first_abs),
        ("l0_conclusion", "From conclusion lead", first_conc),
    ):
        if text and text not in {c["text"] for c in l0_candidates}:
            l0_candidates.append({"id": cid, "label": label, "text": text})
    displays_list = [
        {"id": d.get("label") or f"{d['kind']}_{d['order_index']}", "kind": d["kind"],
         "lead": d.get("caption_first_sentence")}
        for d in (ladder_report or {}).get("ladder", {}).get("displays", [])
        if not d.get("in_appendix")
    ][:4]
    sections = [
        {"title": s["title"], "share": s.get("share")}
        for s in (ladder_report or {}).get("metrics", {}).get("sections", [])
        if not s.get("in_appendix")
    ]
    return {
        "l0_candidates": l0_candidates,
        "l1_whiteboard_candidate": {
            "displays": displays_list,
            "sections": sections,
            "main_theorems": side.get("main_theorems", [])[:4],
        },
    }


def _compact_ladder(ladder_report):
    metrics = (ladder_report or {}).get("metrics") or {}
    return {
        "total_findings": (ladder_report or {}).get("total_findings", len((ladder_report or {}).get("findings", []))),
        "skim_positions": metrics.get("skim_positions"),
        "totals": metrics.get("totals"),
    }


def _compact_selfcheck(sc):
    return {
        "passed": sc.get("passed"),
        "total_findings": sc.get("total_findings"),
        "blocking_count": len(sc.get("blocking") or []),
        "residual_count": len(sc.get("residuals") or []),
        "report_sha256": sc.get("report_sha256"),
    }


def run_revise_draft(source_root, entry, *, aux_path=None, terms=None, passes_spec=None,
                     out_dir=None, severity_threshold="medium", conventions=None, decisions=None,
                     compact=False):
    """Run existing-draft ladder extraction, candidate proposal, and four scoped revision passes."""
    root = Path(source_root).resolve()
    entry_path = core.file_path(root, entry)
    if not entry_path.is_file():
        raise ValueError("draft entry is missing: " + entry)

    values = venue_conventions.resolve(conventions)
    initial_ladder = ls.scan(root, [entry], aux_path=aux_path, all_findings=True,
                             thresholds=venue_conventions.effects(values)["thresholds"] or None)
    candidates = propose_candidates(initial_ladder)
    initial_sc = selfcheck.run_checks(
        root, [entry], aux_path=aux_path, terms=terms, severity_threshold=severity_threshold,
        conventions=values,
    )
    repair_plan = {p: [] for p in PASS_ORDER}
    checklists = craft_checklists.for_passes(values)
    if decisions is not None:
        repair_plan["skeleton"].extend(decision_cards.plan_items(decisions, values))
    for f in initial_sc["findings"]:
        repair_plan[classify_pass(f["check_id"])].append({
            "check_id": f["check_id"],
            "severity": f["severity"],
            "location": f["location"],
            "message": f["message"],
        })

    if not passes_spec:
        plan_out = {
            "version": "1",
            "mode": "plan_four_passes",
            "entry": entry,
            "candidates": candidates,
            "repair_plan": repair_plan,
            "pass_checklists": checklists,
            "passes": [],
            "remaining_items": initial_sc["residuals"],
            "selfcheck_passed": initial_sc["passed"],
            "ok": True,
        }
        if compact:
            plan_out["compact"] = True
            plan_out["ladder_summary"] = _compact_ladder(initial_ladder)
            plan_out["selfcheck_summary"] = _compact_selfcheck(initial_sc)
        else:
            plan_out["ladder"] = initial_ladder
            plan_out["initial_selfcheck"] = initial_sc
        return plan_out

    # Execute and verify each declared pass sequentially on an isolated copy (or out_dir)
    current_text = entry_path.read_text(encoding="utf-8-sig")
    prev_sc = initial_sc
    pass_results = []
    out_path = Path(out_dir).resolve() if out_dir else None
    if out_path:
        out_path.mkdir(parents=True, exist_ok=True)

    import tempfile
    with tempfile.TemporaryDirectory(prefix="ps-revise-draft-") as scratch:
        work_root = Path(scratch)
        # Copy all files from source_root so relative \input/\includegraphics resolve identically
        import shutil
        shutil.copytree(root, work_root, dirs_exist_ok=True)
        work_entry = core.file_path(work_root, entry)

        for idx, pname in enumerate(PASS_ORDER, 1):
            if pname not in passes_spec:
                continue
            spec_val = passes_spec[pname]
            if isinstance(spec_val, dict) and "text" in spec_val:
                next_text = spec_val["text"]
            elif isinstance(spec_val, dict) and "path" in spec_val:
                next_text = Path(spec_val["path"]).read_text(encoding="utf-8-sig")
            else:
                next_text = Path(str(spec_val)).read_text(encoding="utf-8-sig")

            pass_check = edit_scope.check_pass(current_text, next_text, pname)
            diff_text = "".join(unified_diff(
                current_text.splitlines(keepends=True),
                next_text.splitlines(keepends=True),
                fromfile=f"{entry} (before {pname})",
                tofile=f"{entry} (after {pname})",
            ))
            work_entry.write_text(next_text, encoding="utf-8")
            sc_after = selfcheck.run_checks(
                work_root, [entry], aux_path=aux_path, terms=terms, severity_threshold=severity_threshold,
                conventions=values,
            )
            gaming = selfcheck.check_metric_gaming(prev_sc["findings"], sc_after["findings"],
                                                   before_report=prev_sc, after_report=sc_after)
            pass_ok = (not pass_check["failures"]) and (not gaming["gamed"])
            pass_rec = {
                "pass_index": idx,
                "pass": pname,
                "craft_checklist": checklists[pname],
                "ok": pass_ok,
                "check_edit": pass_check,
                "metric_gaming": gaming,
                "diff": diff_text,
                "before_findings": prev_sc["total_findings"],
                "after_findings": sc_after["total_findings"],
                "selfcheck_passed": sc_after["passed"],
            }
            pass_results.append(pass_rec)
            if out_path:
                (out_path / f"pass_{idx}_{pname}.diff").write_text(diff_text, encoding="utf-8")
            if pass_ok:
                current_text = next_text
                prev_sc = sc_after
            else:
                # Roll back rejected pass in scratch workspace
                work_entry.write_text(current_text, encoding="utf-8")

        if out_path:
            dest = out_path / Path(entry).name
            dest.write_text(current_text, encoding="utf-8")

    all_passes_ok = all(p["ok"] for p in pass_results)
    out = {
        "version": "1",
        "mode": "four_pass_executed",
        "entry": entry,
        "candidates": candidates,
        "repair_plan": repair_plan,
        "passes": pass_results,
        "revised_source": current_text,
        "remaining_items": prev_sc["residuals"],
        "ok": all_passes_ok and prev_sc["passed"],
    }
    if compact:
        out["compact"] = True
        out["ladder_summary"] = _compact_ladder(initial_ladder)
        out["initial_selfcheck"] = _compact_selfcheck(initial_sc)
        out["final_selfcheck"] = _compact_selfcheck(prev_sc)
    else:
        out["ladder"] = initial_ladder
        out["initial_selfcheck"] = initial_sc
        out["final_selfcheck"] = prev_sc
    return out
