"""Existing-draft top-down four-pass revision orchestrator (#61)."""

from difflib import unified_diff
from pathlib import Path

import manuscript_audit as ma
import edit_scope
import editorial
import ladder_scan as ls
import planning_tasks
import selfcheck
import craft_checklists
import venue_conventions
import decision_cards
import workflow_state as core

REFERENCES = Path(__file__).resolve().parents[1] / "references"
DEFAULT_GOAL = "Revise the existing manuscript in four scoped passes."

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
    first_abs = ls.reader_text(abstract, lead=True)
    conc = side.get("conclusion") or ""
    first_conc = ls.reader_text(conc, lead=True)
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


def draft_identity(draft):
    # A standalone source retains its historical content digest.
    digest = draft["entry_sha256"] if len(draft["files"]) == 1 and draft["complete"] else draft["source_sha256"]
    return {"draft_sha256": digest, "entry_sha256": draft["entry_sha256"], "draft": draft}


def _compact_selfcheck(sc):
    return {
        "passed": sc.get("passed"),
        "total_findings": sc.get("total_findings"),
        "blocking_count": len(sc.get("blocking") or []),
        "residual_count": len(sc.get("residuals") or []),
        "report_sha256": sc.get("report_sha256"),
    }


def revision_context(goal, section, contributions, domains, reader_scan, draft, files, record=None):
    import review_trace

    features = editorial.manuscript_features(reader_scan["ladder"])
    cues = {} if contributions else review_trace.infer(files, draft["entry"], reader_scan["ladder"])
    plan = planning_tasks.packet(REFERENCES, "revise", DEFAULT_GOAL if goal is None else goal, contributions,
                                 domains=domains, compact=True, section=section, features=features, inferred=cues)
    context = {key: plan[key] for key in ("goal", "section", "sections", "contributions", "domains",
                                          "deliverable", "repair_check", "editorial_checks", "research_next") if key in plan}
    lenses = set(plan["contributions"]) | set(plan.get("domains", ()))
    if lenses:
        context["principles"] = [row for row in plan["principles"] if row["id"] in lenses]
    trace = review_trace.verify(plan, draft, files, cues, record, revision=True)
    return {"verification": trace, "semantic_review_status": trace["semantic_review_status"], **context}


def validate_pass_request(context, passes_spec):
    if not passes_spec:
        return
    if context.get("deliverable") in {"outline", "approach"}:
        raise ValueError("Use revision planning without --passes for an outline or advice.")
    if context.get("section") or context.get("sections"):
        raise ValueError("Use plan-task --task revise for scoped text, --draft-file for readback, "
                         "and check-edit with explicit bounds for any manuscript change. "
                         "--passes applies to full-manuscript previews.")


def preview_destination(out_path, root, entry, checked_tex_files):
    """Keep a revised preview separate from every source file this run inspected."""
    dest = out_path / Path(entry).name
    if dest.resolve() in {core.file_path(root, path) for path in [entry, *checked_tex_files]}:
        raise ValueError("--out-dir must keep the revised preview separate from its original manuscript")
    out_path.mkdir(parents=True, exist_ok=True)
    return dest


def mechanical_plan(findings, decisions, conventions):
    plan = {name: [] for name in PASS_ORDER}
    if decisions is not None:
        plan["skeleton"].extend(decision_cards.plan_items(decisions, conventions))
    for finding in findings:
        plan[classify_pass(finding["check_id"])].append({
            key: finding[key] for key in ("check_id", "severity", "location", "message")
        })
    return plan


def pass_text(spec):
    if isinstance(spec, dict):
        if "text" in spec:
            return spec["text"]
        if "path" in spec:
            spec = spec["path"]
    return Path(str(spec)).read_text(encoding="utf-8-sig")


def scan_revision(root, entry, files, aux_path, terms, severity, conventions):
    ladder = ls.scan(root, [entry], files=files, aux_path=aux_path, all_findings=True,
                     thresholds=venue_conventions.effects(conventions)["thresholds"] or None)
    report = selfcheck.run_checks(root, [entry], files=files, aux_path=aux_path, terms=terms,
                                  severity_threshold=severity, conventions=conventions, ladder_report=ladder)
    return ladder, report


def run_revise_draft(source_root, entry, *, aux_path=None, terms=None, passes_spec=None,
                     out_dir=None, severity_threshold="medium", conventions=None, decisions=None,
                     compact=False, goal=None, section=None, contributions=(), domains=(), readback=None):
    """Run existing-draft ladder extraction, candidate proposal, and four scoped revision passes."""
    root = Path(source_root).resolve()
    entry_path = core.file_path(root, entry)
    if not entry_path.is_file():
        raise ValueError("draft entry is missing: " + entry)

    values = venue_conventions.resolve(conventions)
    files = ma.Files(root)
    initial_ladder, initial_sc = scan_revision(root, entry, files, aux_path, terms, severity_threshold, values)
    candidates = propose_candidates(initial_ladder)
    context = revision_context(goal, section, contributions, domains, initial_ladder, initial_sc["draft"], files,
                               None if passes_spec else readback)
    context.update(semantic_readback=planning_tasks.SEMANTIC_READBACK + " Compare each candidate against its "
                   "preceding accepted text. Use check-edit to verify approved bounds, then reread the "
                   "accepted passages and trace any changed claims to their sources.")
    validate_pass_request(context, passes_spec)
    context.update(draft_identity(initial_sc["draft"]))
    repair_plan = mechanical_plan(initial_sc["findings"], decisions, values)
    checklists = craft_checklists.for_passes(values)

    if not passes_spec:
        plan_out = {
            **context,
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
    current_text = files.read(entry)
    accepted_reader = initial_ladder
    prev_sc = initial_sc
    pass_results = []
    out_path = Path(out_dir).resolve() if out_dir else None
    dest = preview_destination(out_path, root, entry, initial_ladder["checked_tex_files"]) if out_path else None
    current_checks = context.get("editorial_checks", {})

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
            next_text = pass_text(passes_spec[pname])
            pass_check = edit_scope.check_pass(current_text, next_text, pname)
            diff_text = "".join(unified_diff(
                current_text.splitlines(keepends=True),
                next_text.splitlines(keepends=True),
                fromfile=f"{entry} (before {pname})",
                tofile=f"{entry} (after {pname})",
            ))
            previous_bytes = work_entry.read_bytes()
            work_entry.write_bytes(next_text.encode("utf-8"))
            candidate_files = ma.Files(work_root)
            reader_scan, sc_after = scan_revision(work_root, entry, candidate_files, aux_path, terms,
                                                  severity_threshold, values)
            updated = revision_context(goal, section, contributions, domains, reader_scan, sc_after["draft"], candidate_files)
            candidate_checks = updated.get("editorial_checks", {})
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
                "candidate_sha256": draft_identity(sc_after["draft"])["draft_sha256"],
                "semantic_review_status": "pending",
            }
            if candidate_checks != current_checks:
                pass_rec["editorial_checks"] = candidate_checks
            pass_results.append(pass_rec)
            if pass_ok:
                current_text = next_text
                prev_sc = sc_after
                accepted_reader, files, context = reader_scan, candidate_files, updated
                current_checks = candidate_checks
            else:
                # Roll back rejected pass in scratch workspace
                work_entry.write_bytes(previous_bytes)

        if readback is not None:
            context = revision_context(goal, section, contributions, domains, accepted_reader, prev_sc["draft"],
                                       files, readback)
        context["semantic_readback"] = planning_tasks.SEMANTIC_READBACK
        if dest:
            for row in pass_results:
                diff = out_path / f"pass_{row['pass_index']}_{row['pass']}.diff"
                diff.write_text(row["diff"], encoding="utf-8")
            dest.write_bytes(work_entry.read_bytes())

    all_passes_ok = all(p["ok"] for p in pass_results)
    out = {
        **context,
        **draft_identity(prev_sc["draft"]),
        "editorial_checks": current_checks,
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
