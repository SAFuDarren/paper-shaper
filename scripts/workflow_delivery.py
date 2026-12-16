"""Delivery preflight, self-check binding and prepared drafts."""
import json
from pathlib import Path
import re
import sys
import workflow_state as core
import edit_scope
import planning_records
import artifact_templates
import rebuttal_audit
import claim_integrity
import selfcheck
import venue_conventions
import prepare as draft_prepare
import decision_cards
from workflow_base import WorkflowError, author_focus, choice_schema, convention_values, frozen_artifacts, get_node, load, nodes, plans_from, required_outputs, value_choices, write
from workflow_records import research_delivery
from workflow_routing import ensure, next_id
from workflow_packets import form, packet, selected_mainline_context
from workflow_audit import _workflow_author_preferences, _workflow_internal_ids, _workflow_notation_ledger, _workflow_term_ledger


def _check_selfcheck_binding(state, node, check, by_role, *, bind=False):
    if "selfcheck_report" in by_role:
        sc_rep = load(by_role["selfcheck_report"])
        selfcheck.validate_delivery_selfcheck(sc_rep, expected_sha256=check.get("report_sha256"))
        if bind:
            check["report_sha256"] = sc_rep["report_sha256"]
    elif check.get("report_sha256"):
        raise WorkflowError("self_check.report_sha256 requires a selfcheck_report artifact")
    elif state.get("selfcheck_contract") == "2" and node["round"] in {"R04", "R05", "R06", "R07", "R08"}:
        raise WorkflowError("selfcheck_report artifact is required before submitting " + node["id"])


def build_selfcheck(state, work, node, scan_root, tex_paths, *, aux=None, visual_checks=None,
                    retelling=None, severity="medium", conventions=None, residual_reasons=None):
    ladder_ctx = selected_mainline_context(state, work).get("selected_ladder") or {}
    comp_fail = None
    for art in node.get("artifacts", []):
        if art.get("role") == "compression_failures":
            comp_fail = load(core.file_path(work, art["path"]))
    return selfcheck.run_checks(
        scan_root, tex_paths,
        aux_path=aux,
        notation_ledger=_workflow_notation_ledger(state, work),
        terms=_workflow_term_ledger(state, work),
        author_preferences=_workflow_author_preferences(state, work),
        workflow_ids=_workflow_internal_ids(state, work),
        l0_claim=ladder_ctx.get("l0"),
        central_concept=ladder_ctx.get("central_concept"),
        visual_checks=visual_checks,
        retelling=retelling,
        compression_failures=comp_fail,
        severity_threshold=severity,
        conventions=convention_values(state, work, conventions),
        theorem_support=claim_integrity.approved_theorem_support(state, work),
        craft_contract=state.get("craft_contract"),
        residual_reasons=residual_reasons,
    )


def run_selfcheck_cmd(state, work, args):
    ensure(state, work)
    nid = args.node or next_id(state)
    node = nodes(state).get(nid) if nid else None
    if node is None:
        raise WorkflowError("selfcheck needs an active or specified workflow node")
    visual_checks = load(args.visual_checks) if args.visual_checks else None
    if isinstance(visual_checks, dict):
        visual_checks = [visual_checks]
    retelling = load(args.retelling) if args.retelling else None
    report = build_selfcheck(state, work, node, Path(state["project_root"]),
                             [args.draft] if args.draft else [], aux=args.aux,
                             visual_checks=visual_checks, retelling=retelling, severity=args.severity,
                             conventions=load(args.conventions) if getattr(args, "conventions", None) else None,
                             residual_reasons=load(args.residual_reasons) if getattr(args, "residual_reasons", None) else None)
    report["node"] = nid
    if args.out:
        dest = core.file_path(work, args.out)
        dest.parent.mkdir(parents=True, exist_ok=True)
        write(dest, report)
    return report


# Hash fields that point at another artifact of the same delivery; the controller fills them (#78).
SAME_DELIVERY_HASHES = {"research_map_sha256": "research_map", "manuscript_sha256": "manuscript"}


SELFCHECK_STAGES = {"R04", "R05", "R06", "R07", "R08"}


def needs_generated_selfcheck(state, node, artifacts):
    return (state.get("selfcheck_contract") == "2" and node["round"] in SELFCHECK_STAGES
            and not any(isinstance(a, dict) and a.get("role") == "selfcheck_report" for a in artifacts or []))


def fill_same_delivery_hashes(work, result):
    """Fill null top-level hash fields from sibling artifacts of this delivery; rewrites only draft files."""
    rows = [a for a in result.get("artifacts") or [] if isinstance(a, dict) and isinstance(a.get("path"), str)]
    paths = {}
    for row in rows:
        try:
            paths[row.get("role")] = core.file_path(work, row["path"])
        except ValueError:
            continue
    filled = []
    for row in rows:
        path = paths.get(row.get("role"))
        if path is None or path.suffix.lower() != ".json" or not path.is_file():
            continue
        try:
            data = load(path)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        changed = False
        for field, role in SAME_DELIVERY_HASHES.items():
            source = paths.get(role)
            if field in data and data[field] is None and source is not None and source.is_file() and source != path:
                data[field] = core.digest(source)
                filled.append({"path": row["path"], "field": field, "from_role": role})
                changed = True
        if changed:
            write(path, data)
    return filled


def generate_selfcheck(state, work, node, result, manifest):
    """Run the deliverable self-check and add its report to the result manifest (#78)."""
    tex = [a["path"] for a in result["artifacts"]
           if a.get("role") in {"text_or_feedback", "manuscript"} and str(a.get("path", "")).lower().endswith(".tex")]
    try:
        report = build_selfcheck(state, work, node, work, tex,
                                 residual_reasons=(result.get("self_check") or {}).get("residual_reasons"))
    except ValueError as exc:
        raise WorkflowError("self_check." + str(exc)) from exc
    report["node"] = node["id"]
    rel = (draft_prepare.draft_dir(node["id"]) / "selfcheck_report.json").as_posix()
    write(core.file_path(work, rel), report)
    result["artifacts"].append({"role": "selfcheck_report", "path": rel})
    write(manifest, result)
    return {"path": rel, "passed": report["passed"], "blocking_count": report["blocking_count"]}


def validate_result(state, work, result_path):
    """Read-only preflight check for a candidate stage result manifest."""
    ensure(state, work)
    nid = next_id(state)
    if nid is None:
        raise WorkflowError("workflow is complete for the current mode; nothing to validate")
    node = get_node(state, nid)
    result = load(result_path)
    errors = []
    if not isinstance(result, dict):
        return {"ok": False, "node": nid, "ready_to_submit": False,
                "errors": ["result manifest must be a JSON object"]}
    filled = fill_same_delivery_hashes(work, result)
    generated_selfcheck = needs_generated_selfcheck(state, node, result.get("artifacts"))
    if result.get("node") != nid or not core.nonempty(result.get("summary")) or len(result["summary"]) > 600:
        errors.append("result needs matching node and a 1..600 character factual summary")
    check = result.get("self_check")
    if not isinstance(check, dict) or check.get("performed") is not True or not core.nonempty(check.get("summary")):
        errors.append("record actual self-check before submitting")
    for field in ["blocking_issues", "open_items"]:
        if not isinstance(result.get(field), list):
            errors.append(field + " must be a list")
    try:
        choice_schema(result.get("choices"), node["round"], state)
    except (WorkflowError, ValueError, KeyError, TypeError) as exc:
        errors.append(str(exc))
    artifacts = result.get("artifacts")
    sources, artifacts_ok = [], False
    if not isinstance(artifacts, list) or any(not isinstance(a, dict) for a in artifacts):
        errors.append("artifacts must be a list")
    else:
        roles = [a.get("role") for a in artifacts]
        if len(roles) != len(set(roles)):
            errors.append("duplicate output roles")
        for role in roles:
            if not isinstance(role, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", role):
                errors.append("invalid artifact role: " + str(role))
        missing = set(required_outputs(state, node["round"])) - set(roles)
        if missing:
            errors.append("missing required output roles: " + ", ".join(sorted(missing)))
        for row in artifacts:
            try:
                path = core.file_path(work, row["path"])
                if not path.is_file():
                    errors.append("artifact does not exist: " + str(row.get("path")))
                else:
                    sources.append((row, path))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append("artifact " + str(row.get("role")) + ": " + str(exc))
        artifacts_ok = not missing and len(sources) == len(artifacts) and len(roles) == len(set(roles))
    if node["status"] == "working":
        try:
            packet(state, work, node["packet_budget"])
        except (WorkflowError, OSError, ValueError) as exc:
            errors.append(str(exc))
        if any(core.digest(core.file_path(state["project_root"], i["path"])) != i["sha256"] for i in node["inputs"]):
            errors.append("registered input changed during task; reopen before submission")
    comparison_hashes = {}
    record_checks = {}
    if artifacts_ok:
        by_role = {a["role"]: p for a, p in sources}
        if node["round"] == "R02" and "prior_comparisons" in by_role and "research_map" in by_role:
            try:
                rm_hash = core.digest(by_role["research_map"])
                prior = load(by_role["prior_comparisons"])
                for row in prior.get("comparisons", []):
                    if isinstance(row, dict) and core.nonempty(row.get("id")):
                        comparison_hashes[row["id"]] = planning_records.comparison_review_sha256(rm_hash, row)
            except (OSError, ValueError, KeyError, TypeError):
                pass
        scoped_edit = node.get("bounded_edit")
        if scoped_edit:
            try:
                baseline = edit_scope.approved_baseline(state, work, scoped_edit)
                target = by_role[scoped_edit["role"]]
                report = edit_scope.scoped(baseline, target, scoped_edit, scoped_edit["sha256"])
                if report["failures"]:
                    errors.append("bounded edit failed: " + json.dumps(report, ensure_ascii=False))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append(str(exc))
        try:
            record_checks = research_delivery(state, work, node["round"], artifacts,
                                              require_plan=node["round"] == "R04")
        except (WorkflowError, OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(str(exc))
        if node["round"] == "R02" and state.get("value_contract") == "1":
            try:
                value_choices(result["choices"], work, artifacts)
            except (WorkflowError, OSError, ValueError, KeyError, TypeError, StopIteration) as exc:
                errors.append(str(exc))
        options = record_checks.get("mainline_ids")
        if options is not None:
            try:
                chosen = next(c for c in result["choices"] if c["id"] == "mainline")
                if {o["id"] for o in chosen["options"]} != options:
                    errors.append("mainline choice IDs differ from checked options")
            except (KeyError, TypeError, StopIteration) as exc:
                errors.append("mainline choice missing: " + str(exc))
        if node["round"] == "R05":
            try:
                plans_from(by_role["unit_plan"], result["choices"])
            except (WorkflowError, OSError, ValueError, KeyError, TypeError) as exc:
                errors.append(str(exc))
        if isinstance(check, dict) and not generated_selfcheck:
            try:
                _check_selfcheck_binding(state, node, check, by_role)
            except (WorkflowError, OSError, ValueError, KeyError, TypeError) as exc:
                errors.append(str(exc))
    output = {"ok": not errors, "node": nid, "status": node["status"],
              "ready_to_submit": node["status"] == "working" and not errors,
              "errors": list(dict.fromkeys(errors))}
    if filled:
        output["filled_hashes"] = filled
    if generated_selfcheck:
        output["selfcheck"] = "submit generates and binds selfcheck_report"
    if comparison_hashes:
        output["comparison_review_hashes"] = comparison_hashes
    if "readiness_summary" in record_checks:
        output["readiness_summary"] = record_checks["readiness_summary"]
    return output


def template_content(state, work, role):
    """JSON starter for ROLE with every frozen hash, focus and architecture ID filled in."""
    ensure(state, work)
    dependencies = {"R01": {"goal_brief"}, "R02": {"source_inventory", "research_map"},
                        "R03": {"target_requirements", "exemplar_analysis"}, "R08": {"manuscript"}}
    rows = {name: row for nid, owned_roles in dependencies.items()
            for name, row in frozen_artifacts(state, nid).items() if name in owned_roles}
    if role == "research_map" and "source_inventory" in rows:
        from research_map import template
        return template(core.file_path(work, rows["source_inventory"]["path"]))
    hashes = {name: row["sha256"] for name, row in rows.items()}
    if "manuscript" in rows and role == "rebuttal":
        final = nodes(state)["R08"]
        hashes["delivery_id"] = ((final.get("approval") or {}).get("delivery_id")
                                 or core.snapshot(state, "R08"))
    architecture = next((choice for choice in nodes(state)["R05"]["choices"]
                         if choice["id"] == "architecture"), {})
    ids = [option["id"] for option in architecture.get("options", [])]
    content = artifact_templates.skeleton(role, hashes, author_focus(state, work), ids)
    if role == "mock_review" and state.get("craft_contract") == "2" and next_id(state) == "R08":
        content["roles"]["red_team"] = claim_integrity.red_team_skeleton()
    if role == "mainline_options" and state.get("craft_contract") == "2" and "research_map" in rows:
        research = load(core.file_path(work, rows["research_map"]["path"]))
        content = decision_cards.prepare_mainlines(content, research, author_focus(state, work))
    return content


def attach_card_choices(state, work, node, result, manifest):
    """Derive the author choices for R04 decision cards into the result manifest (#91)."""
    if node["round"] != "R04" or state.get("craft_contract") != "2" or not isinstance(result.get("choices"), list):
        return
    path = next((a.get("path") for a in result["artifacts"] if a.get("role") == "mainline_options"), None)
    try:
        data = load(core.file_path(work, path))
        decision_cards.validate_mainlines(data, convention_values(state, work))
    except (OSError, ValueError, KeyError, TypeError):
        return  # preflight reports the unreadable record or the card error with its fix
    before = result.get("choices")
    decision_cards.attach_choices(result, data)
    if result["choices"] != before:
        write(manifest, result)


# Roles produced by a generator the agent runs inside the stage, not by a JSON starter.
GENERATED_ROLES = {"source_inventory", "research_map"}


def prepare_drafts(state, work, nid):
    """Write drafts/<node>/ for the current working node (#77)."""
    result = form(state, work)
    templates, hints = {}, {}
    for artifact in result["artifacts"]:
        role = artifact["role"]
        if role in GENERATED_ROLES or role not in artifact_templates.ROLES:
            templates[role] = None
        else:
            templates[role] = template_content(state, work, role)
    report = draft_prepare.prepare(work, nid, result, templates)
    tool = str(Path(__file__).resolve().with_name("research_map.py"))
    folder = work / report["draft_folder"]
    for item in report["to_fill"]:
        if item["role"] == "source_inventory":
            item["command"] = [sys.executable, tool, "index", "--root", state["project_root"],
                               "--scope", "<project-relative scope>", "--out", str(folder / "source_inventory.json")]
            item["action"] = "index the project sources, then write research_map from the inventory"
        elif item["role"] == "research_map":
            item["path"] = (Path(report["draft_folder"]) / "research_map.json").as_posix()
            item["command"] = [sys.executable, tool, "template", str(folder / "source_inventory.json"),
                               "--out", str(folder / "research_map.json")]
            item["action"] = "create from the inventory, then fill claims and links"
    if any(i["role"] == "research_map" for i in report["to_fill"]):
        manifest = work / report["result"]
        data = load(manifest)
        for artifact in data["artifacts"]:
            if artifact["role"] in GENERATED_ROLES:
                artifact["path"] = (Path(report["draft_folder"]) / (artifact["role"] + ".json")).as_posix()
        write(manifest, data)
    return report


def template_artifact(state, work, args):
    if state is None:
        if args.role not in {"audit_existing", "rebuttal_existing"} or not work.is_dir():
            raise WorkflowError("template needs an existing workflow directory for this role")
        content = artifact_templates.skeleton(args.role, {})
    else:
        content = template_content(state, work, args.role)
    if args.before is not None or args.after is not None:
        if args.role != "rebuttal_existing" or not args.before or not args.after:
            raise WorkflowError("--before and --after must be supplied together for rebuttal_existing")
        content.update(rebuttal_audit.existing_bindings(work, args.before, args.after))
    if args.requests:
        if args.role not in {"rebuttal", "rebuttal_existing"}:
            raise WorkflowError("--requests needs a rebuttal template")
        content["review_source"] = rebuttal_audit.request_template(work, args.requests)
        content["comments"][0]["request_ids"] = []
    if args.out:
        destination = core.file_path(work, args.out)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("x", encoding="utf-8") as stream:
            json.dump(content, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    return content


def needs_generated_conventions(state, node):
    return node["round"] == "R03" and state.get("ladder_contract") == "2"


def generate_conventions(state, work, node, result, manifest):
    """Derive venue_conventions from this R03 delivery's observations and requirements (#90)."""
    if any(a.get("role") == "venue_conventions" for a in result["artifacts"]):
        raise WorkflowError("venue_conventions is derived by the controller at R03 submission; remove it from the "
                            "result and record observations in exemplar_ladder or official `sets` in venue_review")
    sources = {a["role"]: core.file_path(work, a["path"]) for a in result["artifacts"]
               if a.get("role") in {"exemplar_ladder", "venue_review"}}
    ladder = load(sources["exemplar_ladder"]) if "exemplar_ladder" in sources else None
    review = load(sources["venue_review"]) if "venue_review" in sources else None
    try:
        record = venue_conventions.derive(ladder, review)
    except ValueError as exc:
        raise WorkflowError(str(exc)) from exc
    rel = (draft_prepare.draft_dir(node["id"]) / "venue_conventions.json").as_posix()
    write(core.file_path(work, rel), record)
    result["artifacts"].append({"role": "venue_conventions", "path": rel})
    write(manifest, result)
    return {"path": rel, "values": venue_conventions.resolve(record),
            "basis": {k: v["basis"] for k, v in record["conventions"].items()}}
