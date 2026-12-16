"""Task packets, result forms and the context they inherit."""
import copy
import json
from pathlib import Path
import workflow_state as core
import planning_records
import venue_conventions
import decision_cards
import writing_templates
import editorial
import craft_checklists
from workflow_base import STAGES, WorkflowError, author_focus, decision_keys, delivery_refs, effective_author_voice, get_node, load, node_decision, nodes, required_outputs, workflow_conventions
from workflow_routing import ensure, next_id, route
from workflow_providers import active_caps, providers_for


STAGE_DEFAULT_BUDGET = {"R06": 10000, "R07": 10000, "R08": 10000}


def default_budget(stage):
    """Default packet character budget for STAGE (8000 for R01-R05; 10000 for R06-R08)."""
    return STAGE_DEFAULT_BUDGET.get(stage, 8000)


def revision_context(node):
    latest = next((h for h in reversed(node["history"])
                   if h.get("event") in {"revision_requested", "reopened"}), None)
    if latest is None:
        return None
    previous = latest["previous"]
    return {"event": latest["event"], "request": latest.get("user_quote", latest.get("reason")),
            "message_ref": latest.get("message_ref"),
            "previous_delivery": {"status": previous["status"],
                                  "summary": previous["result_summary"],
                                  "artifact_refs": delivery_refs(previous)}}


def related_texts(state, node):
    if node["round"] not in {"R07", "R08"}:
        return []
    units = state["units"]
    if node["round"] == "R07":
        position = next(i for i, u in enumerate(units) if u["id"] == node["unit"])
        units = [u for i, u in enumerate(units) if abs(i - position) == 1]
    by_id = nodes(state)
    return [{"node": n["id"], "title": u["title"], "artifact_refs": delivery_refs(n),
             "input_refs": copy.deepcopy(n["inputs"])}
            for u in units for n in [by_id.get("R07:" + u["id"], {})]
            if n.get("status") == "approved"]


def selected_mainline_context(state, work):
    node = nodes(state)["R04"]
    decision = node_decision(state, "R04")
    if not decision or "mainline" not in decision or state.get("research_contract") != "1":
        return {}
    artifact = next(a for a in node["artifacts"] if a["role"] == "mainline_options")
    chosen = decision["mainline"]
    option = next(o for o in load(core.file_path(work, artifact["path"]))["options"] if o["id"] == chosen)
    result = {}
    narrative = option.get("narrative")
    if narrative:
        result["selected_narrative"] = {
            "option_id": chosen, "record": artifact,
            "reader_path": [{key: beat[key] for key in ("id", "claim_id", "stance")}
                            for beat in narrative["reader_path"]],
        }
    if "paper_plan" in option:
        plan = option["paper_plan"]
        strength = next(a for a in node["artifacts"] if a["role"] == "strengthening_plan")
        gaps = load(core.file_path(work, strength["path"]))["gaps"]
        blocker_ids = {gap["id"] for gap in gaps if gap["kind"] == "blocker"}
        result["selected_paper_plan"] = {
            "option_id": chosen, "record": artifact, "strengthening_record": strength,
            "venue_profile_id": plan["venue_profile_id"],
            "placements": {row["claim_id"]: row["where"] for row in plan["placements"]},
            "gap_ids": plan["gap_ids"],
            "open_blocker_ids": [gid for gid in plan["gap_ids"] if gid in blocker_ids],
        }
        if "assessment" in plan:
            result["selected_paper_plan"]["assessment"] = planning_records.assessment_readiness(plan, gaps)
    if any(option.get(k) is not None for k in ("l0", "central_concept", "exported_results")):
        result["selected_ladder"] = {
            "option_id": chosen,
            "l0": option.get("l0"),
            "central_concept": option.get("central_concept"),
            "exported_results": [
                {"id": e["id"], "name": e["name"], "claim_id": e["claim_id"]}
                for e in (option.get("exported_results") or [])
            ],
        }
    return result


def approved_author_preferences(state, work):
    if state.get("research_contract") != "1":
        return []
    rules = []
    seen = set()
    for node in state.get("nodes", []):
        if node.get("status") != "approved":
            continue
        for art in node.get("artifacts", []):
            if art.get("role") == "author_preferences":
                data = load(core.file_path(work, art["path"]))
                for r in data.get("rules", []):
                    if r.get("confirmed", True) and r["id"] not in seen:
                        seen.add(r["id"])
                        rules.append({k: r[k] for k in ("id", "category", "rule", "message_ref") if k in r})
    for r in state.get("author_preferences", []) if isinstance(state.get("author_preferences"), list) else []:
        if isinstance(r, dict) and r.get("confirmed", True) and r.get("id") not in seen:
            seen.add(r["id"])
            rules.append({k: r[k] for k in ("id", "category", "rule", "message_ref") if k in r})
    return rules


def approved_writing_guides(state, work, node):
    stage = node["round"]
    if stage not in {"R06", "R07", "R08"} or state.get("research_contract") != "1":
        return {}
    by_id = nodes(state)
    sources = ["R05"]
    if stage == "R07" and node["unit"]:
        sources.append("R06:" + node["unit"])
    elif stage == "R08":
        sources += ["R06:" + u["id"] for u in state["units"]]
    guides = {}
    for ref in sources:
        approved = by_id.get(ref)
        if not approved or approved["status"] != "approved":
            continue
        for artifact in approved["artifacts"]:
            role = artifact["role"]
            if role == "figure_plan":
                data = load(core.file_path(work, artifact["path"]))
                guides["figure_plan"] = {
                    "node": ref, "path": artifact["path"], "sha256": artifact["sha256"],
                    "item_ids": [item["id"] for item in data["items"]],
                }
            elif role == "notation_ledger":
                data = load(core.file_path(work, artifact["path"]))
                guides["notation_ledger"] = {
                    "node": ref, "path": artifact["path"], "sha256": artifact["sha256"],
                    "symbols": [entry["symbol"] for entry in data["entries"]],
                }
            elif role == "whiteboard":
                data = load(core.file_path(work, artifact["path"]))
                guides["whiteboard"] = {
                    "node": ref, "path": artifact["path"], "sha256": artifact["sha256"],
                    "l0": data["l0"], "central_concept": data["central_concept"],
                }
            elif role == "attention_budget":
                data = load(core.file_path(work, artifact["path"]))
                guides["attention_budget"] = {
                    "node": ref, "path": artifact["path"], "sha256": artifact["sha256"],
                    "page_limit": data["page_limit"],
                    "units": {u["unit_id"]: {"role": u["role"], "share": u["share"]} for u in data["units"]},
                }
            elif role == "term_ledger":
                data = load(core.file_path(work, artifact["path"]))
                guides["term_ledger"] = {
                    "node": ref, "path": artifact["path"], "sha256": artifact["sha256"],
                    "terms": [t["term"] for t in data["terms"]],
                }
            elif role == "section_plan" and Path(artifact["path"]).suffix.lower() == ".json":
                data = load(core.file_path(work, artifact["path"]))
                guides["section_plan"] = {
                    "node": ref, "path": artifact["path"], "sha256": artifact["sha256"],
                    "unit_id": data["unit_id"], "block_ids": [b["id"] for b in data["blocks"]],
                }
    return {"writing_guides": guides} if guides else {}


def stage_contract(state, node, stage, section=None):
    """The stage task contract for NODE, with outputs and pointers for this workflow's contracts."""
    contract = copy.deepcopy(STAGES[stage])
    contract["outputs"] = required_outputs(state, stage)
    if stage in {"R02", "R03", "R04", "R08"}:
        contract["planning_records"] = "For integrated manuscript planning, prior-work coverage and multi-role mock review records, see references/planning-records.md."
    if state.get("research_contract") == "1" and stage == "R02":
        contract["optional_outputs"] = [{"role": "prior_comparisons",
                                         "when": "structured closest-work comparison for R04 assessment.contribution.closest_comparison_id"}]
    if state.get("research_contract") == "1" and stage == "R03":
        contract["optional_outputs"] = [
            {"role": "venue_review", "when": "required if R04 will reference venue_profile_id or mark assessment.venue supported"},
            {"role": "mock_review", "when": "multi-role adversarial triage (editor_triage, domain_novelty, method_soundness)"},
        ]
    ladder = contract.pop("ladder_guidance", None)
    if ladder and section and stage == "R07":
        ladder["principles"] = [key for key in ladder["principles"]
                                if (key != "craft-l3-math" or section in {"proof", "methods"})
                                and (key != "craft-l3-experiments" or section in {"methods", "results"})]
    if state.get("research_contract") == "1" and ladder:
        contract["craft_guide"] = {
            "layer": ladder["layer"],
            "root_model": "references/reader-model.md",
            "craft_reference": "references/writing-craft.md",
            "principles": list(ladder["principles"]),
            "check_registry": "config/reader-checks.json",
        }
    if stage in {"R05", "R06", "R07", "R08"}:
        if state.get("research_contract") == "1" and ladder:
            ids = ", ".join(ladder["principles"])
            contract["writing_standards"] = (
                f"Layer {ladder['layer']} ({ids}): references/reader-model.md, "
                "references/writing-craft.md, references/writing-and-review-standards.md."
            )
        else:
            contract["writing_standards"] = "See references/writing-and-review-standards.md for front-matter, exposition, display-item and notation standards."
    if state.get("research_contract") == "1" and stage in {"R05", "R06"}:
        contract["optional_outputs"] = [
            {"role": "figure_plan", "when": "pin display-item messages, claims and self-contained caption requirements"},
            {"role": "notation_ledger", "when": "freeze cross-section symbols, meanings and scopes"},
        ]
    if state.get("research_contract") == "1" and stage == "R08":
        contract["optional_outputs"] = [
            {"role": "mock_review", "when": "multi-role pre-submission adversarial review with decisive questions"},
            {"role": "readiness_checklist", "when": "structured claims, limitations, reproducibility and policy checklist"},
        ]
    if stage == "R04":
        contract["assessment_criteria"] = sorted(planning_records.ASSESSMENT_CRITERIA)
        if state.get("craft_contract") == "2":
            contract["decision_cards"] = decision_cards.packet_guide()
    if stage in {"R02", "R04"}:
        contract["research_records"] = "Read references/research-records.md only for this task; use scripts/research_map.py. New workflows require versioned source/claim/relationship records; existing workflows keep their recorded contract."
    return contract


def packet_size(result):
    """Serialized packet length, with result["chars"] updated to match it."""
    for _ in range(8):
        length = len(json.dumps(result, ensure_ascii=False, indent=2))
        if length == result["chars"]:
            return length
        result["chars"] = length
    return len(json.dumps(result, ensure_ascii=False, indent=2))


def fit_materials(state, node, request, result, max_chars):
    """Load required materials, then optional ones while the packet stays within MAX_CHARS."""
    optional = []
    for material in node["context_materials"]:
        if request and material["id"] not in request["materials"]:
            continue
        item = copy.deepcopy(material)
        path = core.file_path(state["project_root"], item["path"])
        if core.digest(path) != item["sha256"]:
            raise WorkflowError("material changed; reopen/refresh explicitly: " + item["id"])
        if item.get("start") is not None:
            item["content"] = core.excerpt(path, item["start"], item["end"])
        (result["materials"] if item["required"] else optional).append(item)
    def size():
        return packet_size(result)
    for item in optional:
        result["materials"].append(item)
        if size() > max_chars:
            result["materials"].pop()
            result["omitted_optional_materials"].append({"id": item["id"], "reason": "budget; not loaded"})
    if size() > max_chars:
        raise WorkflowError("required packet exceeds budget; re-attach the same material-id with fewer lines, detach its excerpt, or explicitly change --max-chars. Base-contract overflow requires a revised task/summary; automatic splitting is not implemented. No truncation")
    return result


def packet(state, work, max_chars=None, request=None):
    status = route(state, work)
    if status["record_check"] != "PASS":
        raise WorkflowError("; ".join(status["errors"]))
    if status.get("current") is None or status["action"] != "work_current_node":
        return status
    node = get_node(state, status["current"])
    stage = node["round"]
    max_chars = node.get("packet_budget", default_budget(stage)) if max_chars is None else max_chars
    unit = next((u for u in state["units"] if u["id"] == node["unit"]), None)
    section = editorial.unit_section(unit) if state.get("craft_contract") == "2" and stage == "R07" else None
    contract = stage_contract(state, node, stage, section)
    templates = None
    checklist = None
    inherited = []
    refs = contract.pop("inherit")
    capabilities = active_caps(state, stage)
    if request:
        if not isinstance(request["goal"], str) or not 1 <= len(request["goal"].strip()) <= 1000:
            raise WorkflowError("capability request needs a nonempty goal of at most 1000 characters")
        if node["status"] != "working" or request["capability"] not in capabilities:
            raise WorkflowError("capability request needs a current working task and an active capability")
        opt_roles = [row["role"] if isinstance(row, dict) else row for row in contract.get("optional_outputs", [])]
        allowed_roles = contract["outputs"] + opt_roles + ["supporting_note"]
        if request["role"] not in allowed_roles:
            raise WorkflowError("request output role must belong to this stage or be supporting_note")
        ids = {m["id"] for m in node["context_materials"]}
        if set(request["materials"]) - ids:
            raise WorkflowError("request references unknown material IDs")
        core.file_path(work, request["output"])
        contract = {"title": contract["title"] + ": bounded capability request",
                    "objective": request["goal"], "output_role": request["role"],
                    "output_path": request["output"],
                    "limits": "Only selected materials and requested output. Return evidence/unknowns; no approval or next-stage authority."}
    if request and request.get("blind"):
        result = {
            "blind": True,
            "node": node["id"],
            "task": contract,
            "materials": [],
            "omitted_optional_materials": [],
            "display_images": list(request.get("images") or []),
            "boundary": "blinded cold-reader check; inspect only the provided layer with no outside project context",
            "budget_chars": max_chars,
            "chars": 0,
        }
    else:
        for ref in refs:
            if ref == "matching_plan":
                ref = "R06:" + node["unit"]
            n = nodes(state).get(ref)
            if n and n["status"] == "approved":
                inherited.append({"node": ref, "summary": n["result_summary"],
                                  "human_decisions": n["decision_summary"],
                                  "artifact_refs": delivery_refs(n)})
            elif n and ref in (node.get("provisional_basis") or {}):
                inherited.append({"node": ref, "summary": n["result_summary"], "provisional": True,
                                  "assumed_decisions": node["provisional_basis"][ref],
                                  "artifact_refs": delivery_refs(n)})
        focus = author_focus(state, work)
        result = {"node": node["id"], "unit": unit,
                  "work_directory": str(work), "project_root": state["project_root"],
                  "mode": state["mode"], "task": contract, "approved_context": inherited,
                  "capabilities": [p for p in providers_for(state, node)
                                   if not request or p["capability"] == request["capability"]],
                  "materials": [], "omitted_optional_materials": [],
                  "boundary": ("return the requested artifact to the main workflow; it assembles the complete stage delivery for author review"
                               if request else "complete this task, submit concrete artifacts, then wait for human review"),
                  "budget_chars": max_chars, "chars": 0}
        if focus:
            result["author_focus"] = focus
        if stage in {"R05", "R06"}:
            result.update(selected_mainline_context(state, work))
        elif stage in {"R07", "R08"}:
            ladder_ctx = selected_mainline_context(state, work).get("selected_ladder")
            if ladder_ctx:
                result["selected_ladder"] = ladder_ctx
        result.update(approved_writing_guides(state, work, node))
        record = workflow_conventions(state, work)
        if record and stage in {"R04", "R05", "R06", "R07", "R08"}:
            result["venue_conventions"] = venue_conventions.packet_view(record)
        if state.get("craft_contract") == "2" and not request:
            values = venue_conventions.resolve(record)
            templates = writing_templates.packet_view(stage, result["unit"], values)
            checklist = craft_checklists.for_stage(stage, values, section=section)
            if checklist:
                craft_checklists.reserve(result, checklist)
        prefs = approved_author_preferences(state, work)
        if prefs:
            result["author_preferences"] = prefs
        revision = revision_context(node)
        if revision:
            result["revision_context"] = revision
        related = related_texts(state, node)
        if related:
            result["related_texts"] = related
        if node.get("bounded_edit"):
            result["bounded_edit"] = node["bounded_edit"]
        if stage == "R07":
            auth = dict(state["writing_authority"][node["unit"]])
            if state.get("author_voice") or auth.get("method") == "author_drafts":
                auth["author_voice"] = effective_author_voice(state)
                auth["return_to_author"] = auth.get("method") == "author_drafts"
            result["writing_authority"] = auth
    result = fit_materials(state, node, request, result, max_chars)
    # The checklist reference is already part of the required packet; use spare space for inline guidance.
    if templates:
        writing_templates.attach(result, templates, max_chars, lambda: packet_size(result))
    if checklist:
        craft_checklists.fill(result, checklist, max_chars, lambda: packet_size(result))
    return result


def form(state, work):
    ensure(state, work)
    nid = next_id(state)
    if not nid:
        return route(state, work)
    stage = get_node(state, nid)["round"]
    return {"node": nid, "summary": None,
            "artifacts": [{"role": role, "path": None}
                          for role in required_outputs(state, stage)],
            "choices": [{"id": key, "prompt": None, "options": [], **({"multiple": True} if key == "value_focus" else {})}
                        for key in decision_keys(state, stage)],
            "self_check": {"performed": False, "summary": "record actual checks before submission"},
            "blocking_issues": [], "open_items": []}
