"""Validation of frozen stage records and their evidence bindings."""
import hashlib
import json
import workflow_state as core
import value_focus
import manuscript_audit
import planning_records
import decision_cards
from workflow_base import WorkflowError, author_focus, choice_schema, convention_values, load, node_decision, nodes, plans_from, readiness_summary, required_outputs, value_choices


def _selected_central_claim(state, work):
    r04 = nodes(state).get("R04")
    decision = node_decision(state, "R04")
    if not r04 or not decision:
        return None
    art = next((a for a in r04["artifacts"] if a["role"] == "mainline_options"), None)
    if not art:
        return None
    try:
        chosen = decision.get("mainline")
        data = load(core.file_path(work, art["path"]))
        opt = next((o for o in data["options"] if o["id"] == chosen), None)
        return opt.get("central_claim") if opt else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _approved_notation(state, work):
    r05 = nodes(state).get("R05")
    if not r05 or r05["status"] != "approved":
        return None
    art = next((a for a in r05["artifacts"] if a["role"] == "notation_ledger"), None)
    return load(core.file_path(work, art["path"])) if art else None


def research_delivery(state, work, stage, artifacts, *, require_plan=False):
    if state.get("research_contract") != "1" or stage not in {"R02", "R03", "R04", "R05", "R06", "R07", "R08"}:
        return {}
    from research_map import validate
    paths = {a["role"]: core.file_path(work, a["path"]) for a in artifacts}
    files = manuscript_audit.Files(state["project_root"])
    if "author_preferences" in paths:
        planning_records.author_preferences(load(paths["author_preferences"]))
    if stage == "R07":
        if "compression_failures" in paths:
            research = next(core.file_path(work, a["path"]) for a in nodes(state)["R02"]["artifacts"]
                            if a["role"] == "research_map")
            planning_records.compression_failures(load(paths["compression_failures"]), core.digest(research))
        return {}
    if stage in {"R05", "R06"}:
        ladder_roles = {"figure_plan", "notation_ledger", "whiteboard", "attention_budget",
                        "section_plan", "term_ledger", "compression_failures"}
        if ladder_roles & set(paths):
            research = next(core.file_path(work, a["path"]) for a in nodes(state)["R02"]["artifacts"]
                            if a["role"] == "research_map")
            research_sha = core.digest(research)
            mapped_data = load(research)
            notation_data = load(paths["notation_ledger"]) if "notation_ledger" in paths else _approved_notation(state, work)
            if "notation_ledger" in paths:
                planning_records.notation_ledger(notation_data, research_sha)
            if "term_ledger" in paths:
                planning_records.term_ledger(load(paths["term_ledger"]), research_sha)
            if "whiteboard" in paths:
                planning_records.whiteboard(load(paths["whiteboard"]), research_sha)
            if "attention_budget" in paths:
                planning_records.attention_budget(load(paths["attention_budget"]), research_sha)
            if "figure_plan" in paths:
                planning_records.figure_plan(
                    load(paths["figure_plan"]), mapped_data, research_sha,
                    notation=notation_data, central_claim=_selected_central_claim(state, work),
                )
            if stage == "R06" and "section_plan" in paths and paths["section_plan"].suffix.lower() == ".json":
                planning_records.section_plan(load(paths["section_plan"]), research_sha, mapped_data)
            if "compression_failures" in paths:
                planning_records.compression_failures(load(paths["compression_failures"]), research_sha)
        return {}
    if stage in {"R03", "R08"}:
        research = next(core.file_path(work, a["path"]) for a in nodes(state)["R02"]["artifacts"]
                        if a["role"] == "research_map")
        research_sha = core.digest(research)
        if stage == "R03" and "venue_review" in paths:
            approved = {a["role"]: a["sha256"] for a in nodes(state)["R01"]["artifacts"]}
            version_ids = {"goal_brief": approved["goal_brief"],
                           **{role: core.digest(paths[role]) for role in ("target_requirements", "exemplar_analysis")}}
            planning_records.venue_review(load(paths["venue_review"]), version_ids, load(research), files)
        if stage == "R03" and "exemplar_ladder" in paths:
            planning_records.exemplar_ladder(load(paths["exemplar_ladder"]), research_sha)
        if "mock_review" in paths:
            planning_records.mock_review(load(paths["mock_review"]), load(research), research_sha,
                                         require_red_team=stage == "R08" and state.get("craft_contract") == "2")
        return readiness_summary(paths) if stage == "R08" else {}
    if stage == "R02":
        inventory, research = paths["source_inventory"], paths["research_map"]
        mainlines = None
    else:
        previous = {a["role"]: core.file_path(work, a["path"]) for a in nodes(state)["R02"]["artifacts"]}
        inventory, research = previous["source_inventory"], previous["research_map"]
        mainlines = paths["mainline_options"]
    report = validate(inventory, research, state["project_root"], mainlines)
    if state.get("value_contract") == "1" and stage == "R02":
        value_focus.validate(paths["value_analysis"], research)
    if stage == "R02" and "prior_comparisons" in paths:
        planning_records.comparisons(load(paths["prior_comparisons"]), load(research), core.digest(research), files)
    if not report["ok"]:
        raise WorkflowError("research records: " + "; ".join(report["errors"]))
    if stage == "R04":
        data, mapped = load(mainlines), load(research)
        if "compression_failures" in paths:
            planning_records.compression_failures(load(paths["compression_failures"]), core.digest(research))
        strength = None
        if state.get("value_contract") == "1":
            focus = author_focus(state, work)
            value_focus.mainline_binding(data, focus)
            if "strengthening_plan" in paths:
                strength = load(paths["strengthening_plan"])
                planning_records.strengthening(strength, mapped, core.digest(research), focus["sha256"],
                                               craft_contract=state.get("craft_contract"))
        if require_plan or any("paper_plan" in row for row in data["options"]):
            venue_ref = next((a["path"] for a in nodes(state)["R03"]["artifacts"] if a["role"] == "venue_review"),
                             None)
            venue = load(core.file_path(work, venue_ref)) if venue_ref else None
            comparison_record = previous.get("prior_comparisons")
            prior = load(comparison_record) if comparison_record else None
            planning_records.paper_plans(data, mapped, venue, strength, prior, require_assessment=require_plan)
        if require_plan and state.get("craft_contract") == "2":
            # New deliveries and approvals only; records frozen before #91 keep passing doctor.
            decision_cards.validate_mainlines(data, convention_values(state, work))
        planning_records.narratives(data, mapped)
        # Human selections must name the same concrete options that were checked.
        return {"mainline_ids": {o["id"] for o in data["options"]}}
    return {}


def checks(state, work):
    errors = core.validate(state, work)
    if not isinstance(state, dict):
        return errors
    if "research_contract" in state and state["research_contract"] != "1":
        errors.append("unsupported research_contract; retain the original state")
    if "value_contract" in state and (state["value_contract"] != "1" or state.get("research_contract") != "1"):
        errors.append("unsupported value_contract; preserve the original records")
    if state.get("framework_version") != "0.2":
        errors.append("framework_version mismatch; do not silently import old approvals")
    if not isinstance(state.get("nodes"), list) or any(not isinstance(n, dict) for n in state["nodes"]):
        return errors
    extensions = state.get("extensions")
    if (not isinstance(extensions, dict) or not isinstance(extensions.get("bindings"), dict)
            or not isinstance(extensions.get("extra_capabilities"), dict)):
        errors.append("invalid extension records")
    for node in state["nodes"]:
        if any(k not in node for k in core.new_node("R01")):
            continue
        if node["status"] in {"awaiting_review", "approved"}:
            if not isinstance(node["artifacts"], list) or any(not isinstance(a, dict) for a in node["artifacts"]):
                continue
            roles = {row.get("role") for row in node["artifacts"]}
            missing = set(required_outputs(state, node["round"], frozen=True)) - roles
            if missing:
                errors.append(node["id"] + ": missing output roles " + ", ".join(sorted(missing)))
            try:
                choice_schema(node["choices"], node["round"], state)
                options = research_delivery(state, work, node["round"], node["artifacts"]).get("mainline_ids")
                if node["round"] == "R02" and state.get("value_contract") == "1":
                    value_choices(node["choices"], work, node["artifacts"])
                if options is not None:
                    chosen = next(c for c in node["choices"] if c["id"] == "mainline")
                    if {o["id"] for o in chosen["options"]} != options:
                        raise WorkflowError("mainline choice IDs differ from checked options")
            except (WorkflowError, OSError, ValueError, KeyError, TypeError) as exc:
                errors.append(node["id"] + ": " + str(exc))
        if node["round"] == "R05" and node["status"] == "approved":
            try:
                plan_path = next(core.file_path(work, a["path"]) for a in node["artifacts"] if a["role"] == "unit_plan")
                chosen = json.loads(node["decision_summary"])["architecture"]
                plan = plans_from(plan_path, node["choices"])[chosen]
                if state["units"] != plan["units"] or state["order"] != plan["order"]:
                    errors.append("R05: units/order differ from the approved architecture; reopen R05")
            except (WorkflowError, OSError, KeyError, TypeError, ValueError, StopIteration) as exc:
                errors.append("R05: invalid approved architecture record: " + str(exc))
    return errors


def research_audit_records(paths, expected=None):
    records, versions = {}, {}
    for role, path in paths.items():
        # Parse the same bytes whose digest is used in the evidence contract.
        raw = path.read_bytes()
        versions[role] = hashlib.sha256(raw).hexdigest()
        if expected is not None and versions[role] != expected[role]:
            raise WorkflowError("stored research artifact changed: " + role)
        records[role] = json.loads(raw.decode("utf-8-sig"))
    if records["research_map"].get("inventory_sha256") != versions["source_inventory"]:
        raise WorkflowError("research map refers to a different inventory")
    return records["source_inventory"], records["research_map"], versions
