"""Manuscript audit dispatch with workflow-derived ledgers."""
from copy import copy
import json
from pathlib import Path
import workflow_state as core
import manuscript_audit
import latex_review
import planning_records
import ladder_scan
import wording_lint
import template_checks
import venue_conventions
import claim_integrity
import planning_tasks
import editorial
import selfcheck
from workflow_base import ROOT, WorkflowError, convention_values, get_node, load
from workflow_records import research_audit_records


def _workflow_internal_ids(state, work):
    ids = []
    for n in state.get("nodes", []):
        if n.get("id"):
            ids.append(n["id"])
        for art in n.get("artifacts", []):
            if art.get("role") == "research_map":
                try:
                    rm = load(core.file_path(work, art["path"]))
                    ids.extend(c["id"] for c in rm.get("claims", []) if isinstance(c, dict) and c.get("id"))
                except (OSError, ValueError, KeyError, TypeError):
                    pass
    return ids


def _workflow_author_preferences(state, work):
    rules = []
    for n in state.get("nodes", []):
        if n.get("status") != "approved":
            continue
        for art in n.get("artifacts", []):
            if art.get("role") == "author_preferences":
                try:
                    data = load(core.file_path(work, art["path"]))
                    rules.extend(data.get("rules", []))
                except (OSError, ValueError, KeyError, TypeError):
                    pass
    if isinstance(state.get("author_preferences"), list):
        rules.extend(state["author_preferences"])
    return {"version": "1", "rules": rules} if rules else None


def _workflow_term_ledger(state, work):
    for n in reversed(state.get("nodes", [])):
        if n.get("status") != "approved":
            continue
        for art in n.get("artifacts", []):
            if art.get("role") == "term_ledger":
                try:
                    return load(core.file_path(work, art["path"]))
                except (OSError, ValueError, KeyError, TypeError):
                    pass
    return None


def _workflow_notation_ledger(state, work):
    for n in reversed(state.get("nodes", [])):
        if n.get("status") != "approved":
            continue
        for art in n.get("artifacts", []):
            if art.get("role") == "notation_ledger":
                try:
                    return load(core.file_path(work, art["path"]))
                except (OSError, ValueError, KeyError, TypeError):
                    pass
    return None


def _compact_ladder(ladder_report):
    if not isinstance(ladder_report, dict):
        return ladder_report
    out = {k: ladder_report[k] for k in ("findings", "total_findings", "truncated") if k in ladder_report}
    metrics = ladder_report.get("metrics") or {}
    out["metrics_summary"] = {k: metrics[k] for k in ("skim_positions", "totals", "counter_metrics") if k in metrics}
    side = (ladder_report.get("ladder") or {}).get("claim_layers_side_by_side")
    if side:
        out["claim_layers_side_by_side"] = side
    return out


def audit_manuscript(state, work, args):
    goal = getattr(args, "goal", None)
    if not args.review:
        if getattr(args, "readback", None):
            raise WorkflowError("--readback requires --review for audit")
        if goal is not None:
            raise WorkflowError("--goal requires --review for audit")
        if args.section:
            raise WorkflowError("--section requires --review for audit")
        if args.domain or args.contribution:
            raise WorkflowError("--domain and --contribution require --review for audit")
        if getattr(args, "compact", False):
            raise WorkflowError("--compact requires --review for audit")
        return _audit_manuscript(state, work, args)
    if not args.existing:
        raise WorkflowError("--review requires --existing")
    import review_trace

    compact = bool(getattr(args, "compact", False))
    scan = copy(args)
    scan.hygiene = scan.ladder = scan.wording = True
    profiles = {"theory", "empirical"}.intersection(args.contribution)
    skim_path = "mixed" if len(profiles) == 2 else next(iter(profiles), "auto")
    files = manuscript_audit.Files(work)
    report = _audit_manuscript(state, work, scan, skim_path=skim_path, files=files)
    cues = {} if args.contribution else review_trace.infer(files, report["draft"]["entry"], report["ladder"]["ladder"])
    features = editorial.manuscript_features(report["ladder"]["ladder"])
    brief = planning_tasks.packet(ROOT / "references", "review",
                                  goal if goal is not None else "Review the existing manuscript",
                                  args.contribution, domains=args.domain, compact=compact,
                                  section=args.section, features=features, inferred=cues)
    verification = review_trace.verify(
        brief, report["draft"], files, cues, review_trace.read_record(args.readback, load),
        findings=report.get("findings", ()))
    if args.previous:
        review_trace.changed(verification, load(args.previous), files, report["draft"])
    if compact and not args.render_md and "ladder" in report:
        report["ladder"] = _compact_ladder(report["ladder"])
        report["compact"] = True
    brief["scope_alerts"] = selfcheck.scope_alerts(report["ladder"])
    return {"review_brief": {"verification": verification, **brief}, **report}


def _audit_manuscript(state, work, args, *, skim_path="auto", files=None):
    override = load(args.conventions) if getattr(args, "conventions", None) else None
    if override is not None:
        venue_conventions.validate(override)
    values = convention_values(state, work, override) if state is not None else venue_conventions.resolve(override)
    if args.spec and args.entry:
        raise WorkflowError("use either --spec or --entry, not both")
    if args.max_pages is not None and not args.build_log:
        raise WorkflowError("--max-pages requires --build-log")
    if not args.spec:
        if not args.existing or not args.entry:
            raise WorkflowError("audit requires --spec, or --existing with --entry for mechanical checks")
        if (args.previous and not args.review) or (args.render_md and not args.ladder):
            raise WorkflowError("--previous requires --spec or --review; --render-md requires --spec or --ladder")
        if not (args.hygiene or args.double_blind or args.notation or args.build_log or args.ladder or args.wording):
            raise WorkflowError("--entry requires at least one check flag (--hygiene, --double-blind, --notation, --build-log, --ladder, or --wording)")
        if not work.is_dir():
            raise WorkflowError("draft needs an existing source directory")
        entry = args.entry
        if Path(entry).suffix.lower() != ".tex":
            raise WorkflowError("draft entry must be a LaTeX file")
        files = files or manuscript_audit.Files(work)
        entry_sha = files.fingerprint(entry)
        if entry_sha is None:
            raise WorkflowError("draft entry is missing: " + entry)
        report = {
            "version": "1",
            "mode": "mechanical_only",
            "record_versions": {},
        }
        ledger = None
        if args.hygiene or args.double_blind or args.notation:
            report["hygiene"] = manuscript_audit.hygiene(work, [entry], (), double_blind=args.double_blind, files=files)
            if args.notation:
                ledger = json.loads(files.read(args.notation))
                expected = ledger.get("research_map_sha256")
                if not core.nonempty(expected):
                    raise WorkflowError("notation ledger needs a research_map_sha256")
                planning_records.notation_ledger(ledger, expected)
                report["notation"] = latex_review.notation(files, report["hygiene"]["checked_tex_files"], ledger)
        if args.build_log:
            report["build_log"] = latex_review.build_log(work, args.build_log, args.max_pages)
        if args.ladder:
            report["ladder"] = ladder_scan.scan(
                work, [entry], aux_path=args.aux, build_log_path=args.build_log,
                notation_ledger=ledger, all_findings=args.all_findings, files=files, skim_path=skim_path,
                thresholds=venue_conventions.effects(values)["thresholds"] or None,
            )
            report["templates"] = template_checks.check(work, [entry], files=files)
        if args.wording:
            terms_data = load(args.terms) if args.terms else None
            report["wording"] = venue_conventions.apply_to_report(wording_lint.lint(
                work, [entry], terms=terms_data, notation_ledger=ledger, files=files,
                thresholds=venue_conventions.effects(values)["thresholds"] or None, conventions=values,
            ), values)
            report["claim_integrity"] = claim_integrity.scan(work, [entry], files=files)
        report["draft"] = manuscript_audit.source_snapshot(files, [entry], report.get("hygiene"))
        return report
    spec = load(args.spec)
    roles = ("source_inventory", "research_map")
    if args.existing:
        records = spec.get("records")
        if records is None:
            inventory, mapped, versions = {"files": []}, {"claims": []}, {}
        else:
            paths = {role: core.file_path(work, records[role]) for role in roles}
            inventory, mapped, versions = research_audit_records(paths)
        files = files or manuscript_audit.Files(work)
        report = manuscript_audit.existing(work, spec, inventory, mapped, files=files, double_blind=args.double_blind,
                                           include_scan=args.hygiene or args.double_blind or args.notation)
    else:
        # Use the registered inventory even when a changed source made normal status fail.
        node = get_node(state, "R02")
        if node["status"] not in {"approved", "awaiting_review"}:
            raise WorkflowError("audit needs an existing versioned R02 research delivery")
        artifacts = {a["role"]: a for a in node["artifacts"]}
        paths = {role: core.file_path(work, artifacts[role]["path"]) for role in roles}
        inventory, mapped, versions = research_audit_records(paths, {role: artifacts[role]["sha256"] for role in roles})
        report = manuscript_audit.audit(state["project_root"], inventory, mapped, spec)
    report["record_versions"] = versions
    if mapped["claims"]:
        report["claim_decisions"] = manuscript_audit.decision_summary(mapped, report)
    scan_root = work if args.existing else state["project_root"]
    ledger = None
    tex_paths = []
    if args.hygiene or args.double_blind or args.notation or args.ladder or args.wording:
        files = files or manuscript_audit.Files(scan_root)
        all_paths = []
        draft_entry = spec.get("draft", {}).get("entry") if isinstance(spec.get("draft"), dict) else None
        if isinstance(draft_entry, str) and draft_entry:
            all_paths.append(draft_entry)
        if args.existing:
            all_paths.extend(report.get("draft", {}).get("files", {}).keys())
        else:
            all_paths.extend(row["path"] for row in inventory.get("files", []))
            for use in spec.get("uses", []):
                all_paths.append(use["anchor"]["path"])
                all_paths.extend(item["path"] for item in use.get("context", []))
        seen_paths = []
        for p in all_paths:
            if p not in seen_paths:
                seen_paths.append(p)
        tex_paths = [p for p in seen_paths if Path(p).suffix.lower() == ".tex"]
        bib_paths = [p for p in seen_paths if Path(p).suffix.lower() == ".bib"]
        if args.hygiene or args.double_blind or args.notation:
            if "hygiene" not in report:
                report["hygiene"] = manuscript_audit.hygiene(scan_root, tex_paths, bib_paths,
                                                             double_blind=args.double_blind, files=files)
            if args.notation:
                ledger = json.loads(files.read(args.notation))
                expected = versions.get("research_map", ledger.get("research_map_sha256"))
                if not core.nonempty(expected):
                    raise WorkflowError("notation ledger needs a research_map_sha256")
                planning_records.notation_ledger(ledger, expected)
                report["notation"] = latex_review.notation(files, report["hygiene"]["checked_tex_files"], ledger)
    if args.build_log:
        report["build_log"] = latex_review.build_log(scan_root, args.build_log, args.max_pages)
    if args.ladder:
        report["ladder"] = ladder_scan.scan(
            scan_root, tex_paths, aux_path=args.aux, build_log_path=args.build_log,
            notation_ledger=ledger, all_findings=args.all_findings, files=files, skim_path=skim_path,
            thresholds=venue_conventions.effects(values)["thresholds"] or None,
        )
        report["templates"] = template_checks.check(scan_root, tex_paths, files=files)
    if args.wording:
        terms_data = load(args.terms) if args.terms else None
        prefs_data = None
        wf_ids = None
        if not args.existing and state is not None:
            wf_ids = _workflow_internal_ids(state, work)
            prefs_data = _workflow_author_preferences(state, work)
            if terms_data is None:
                terms_data = _workflow_term_ledger(state, work)
            if ledger is None:
                ledger = _workflow_notation_ledger(state, work)
        report["wording"] = venue_conventions.apply_to_report(wording_lint.lint(
            scan_root, tex_paths, terms=terms_data, notation_ledger=ledger,
            author_preferences=prefs_data, workflow_ids=wf_ids, files=files,
            thresholds=venue_conventions.effects(values)["thresholds"] or None, conventions=values,
        ), values)
        report["claim_integrity"] = claim_integrity.scan(scan_root, tex_paths, files=files, theorem_support=(
            None if args.existing or state is None else claim_integrity.approved_theorem_support(state, work)))
    if args.previous:
        manuscript_audit.compare(report, load(args.previous))
    return report
