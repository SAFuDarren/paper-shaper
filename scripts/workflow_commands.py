"""State-changing workflow commands: init and mutate."""
import copy
import json
from pathlib import Path
import re
import shutil
import uuid
import workflow_state as core
import provider_files
import edit_scope
import cadence
from workflow_base import STAGES, WorkflowError, author_focus, choice_schema, event, get_node, load, locked, nodes, plans_from, required_outputs, select, value_choices, write
from workflow_records import research_delivery
from workflow_routing import active_compression_failures, check_displays_before_prose, ensure, next_id, pending_reviews, provisional_basis_for, review_delivery, route
from workflow_providers import active_caps, provider, relocation, resolve_discovered_skill
from workflow_packets import default_budget, form, packet
from workflow_delivery import _check_selfcheck_binding, attach_card_choices, fill_same_delivery_hashes, generate_conventions, generate_selfcheck, needs_generated_conventions, needs_generated_selfcheck, prepare_drafts, validate_result
from workflow_review import approve_node, authorize_writing, confirm_review_preferences, inline_preferences, render_review, review_checkpoint, review_selection, revise_node


def init(work, project_root, author_voice=None, ladder_v2=None, intro_order_reason=None, review_cadence=None,
         legacy_v1=False, seed=None):
    """Create a work directory. New directories use the ladder contract and compact cadence (#80)."""
    if not Path(project_root).is_dir():
        raise WorkflowError("project root must be an existing directory")
    if legacy_v1 and ladder_v2:
        raise WorkflowError("--legacy-v1 and --ladder-v2 contradict each other")
    ladder_v2 = not legacy_v1
    if review_cadence is None and legacy_v1:
        review_cadence = "strict"
    seed_row = seed_material(project_root, seed) if seed else None
    work.mkdir(parents=True, exist_ok=True)
    with locked(work):
        if (work / "workflow-state.json").exists():
            raise WorkflowError("existing workflow must be resumed, not overwritten")
        state = core.initial_state(project_root)
        state.update({"framework_version": "0.2", "order": "all_plans_first",
                      "extensions": {"bindings": {}, "extra_capabilities": {}}, "events": [],
                      "research_contract": "1", "value_contract": "1"})
        if author_voice:
            state["author_voice"] = author_voice
        if ladder_v2:
            state["ladder_contract"] = "2"
            state["selfcheck_contract"] = "2"
            # Gate for the #89 writing-standard validations; legacy directories never get it.
            state["craft_contract"] = "2"
        if intro_order_reason:
            if not core.nonempty(intro_order_reason):
                raise WorkflowError("intro_order_reason must be non-empty")
            state["intro_order_reason"] = intro_order_reason
        review_cadence = review_cadence or STAGES.get("cadence", {}).get("default", "strict")
        if review_cadence not in cadence.CADENCES:
            raise WorkflowError("cadence must be strict or compact")
        if review_cadence == "compact":
            state["cadence"] = "compact"
        if seed_row:
            r01 = next(n for n in state["nodes"] if n["id"] == "R01")
            r01["context_materials"].append(seed_row)
            r01["inputs"].append({"path": seed_row["path"], "sha256": seed_row["sha256"]})
        write(work / "workflow-state.json", state)
    out = {"created": str(work / "workflow-state.json"), "mode": "plan_only"}
    if author_voice:
        out["author_voice"] = author_voice
    if ladder_v2:
        out["ladder_contract"] = "2"
    out["cadence"] = review_cadence
    if seed_row:
        out["seed"] = seed_row["path"]
    return out


def seed_material(project_root, seed):
    """Register an agreed discussion note as required R01 context (#80)."""
    root = Path(project_root).resolve()
    path = Path(seed).expanduser()
    path = path.resolve() if path.is_absolute() else (root / path).resolve()
    try:
        relative = path.relative_to(root).as_posix()
    except ValueError:
        raise WorkflowError("--seed must be a file inside the project root") from None
    if not path.is_file():
        raise WorkflowError("--seed must be an existing file")
    lines = len(path.read_text(encoding="utf-8-sig").splitlines()) or 1
    core.excerpt(path, 1, lines)
    return {"id": "seed", "path": relative, "sha256": core.digest(path), "start": 1, "end": lines,
            "required": True, "note": "agreed discussion before the workflow started"}


def reopen_nodes(state, work, args):
    """Reopen NODE and everything that depends on it, keeping the history."""
    if args.adopt_value_focus and (args.node != "R02" or state.get("research_contract") != "1"):
        raise WorkflowError("adopt value focus at R02 with research_contract 1; otherwise start a new work directory")
    if not core.nonempty(args.reason):
        raise WorkflowError("reopening a task needs an explicit reason")
    by_id = nodes(state)
    if args.node not in by_id:
        raise WorkflowError("unknown node")
    affected = {args.node}
    while True:
        updated = affected | {n["id"] for n in state["nodes"] if set(n["depends_on"]) & affected}
        if updated == affected:
            break
        affected = updated
    for nid in affected:
        n = by_id[nid]
        n["history"].append({"event": "reopened", "reason": args.reason,
                              "previous": {k: copy.deepcopy(v) for k, v in n.items() if k != "history"}})
        n.update(status="stale", approval=None, decision_summary="")
    if "R05" in affected:
        retired = [n for n in state["nodes"] if n["round"] in {"R07", "R08"}]
        state.setdefault("retired_nodes", []).extend(copy.deepcopy(retired))
        state["nodes"] = [n for n in state["nodes"] if n["round"] not in {"R07", "R08"}]
        if state.get("writing_authority"):
            event(state, "writing_authority_revoked", args.node,
                  authority=copy.deepcopy(state["writing_authority"]), reason=args.reason)
        state["mode"], state["writing_authority"] = "plan_only", None
    if args.adopt_value_focus:
        state["value_contract"] = "1"
    event(state, "reopen", args.node, affected=sorted(affected), reason=args.reason)
    return {"reopened": sorted(affected)}


def bind_capability(state, work, args):
    """Pin an external capability entry for the stages it serves."""
    if any(n["status"] in {"working", "awaiting_review"} for n in state["nodes"]):
        raise WorkflowError("finish revision/reopen the current task before changing its provider; old approved results keep their frozen provenance")
    if bool(args.entry) == bool(args.from_discovered):
        raise WorkflowError("bind requires exactly one of --entry or --from-discovered")
    entry = (resolve_discovered_skill(args.from_discovered, args.root, project_root=state["project_root"])
             if args.from_discovered else Path(args.entry).expanduser().resolve())
    if not entry.is_file():
        raise WorkflowError("skill entry is not installed/readable")
    default_stages = {r for r, cfg in STAGES.items()
                      if isinstance(cfg, dict) and args.capability in cfg.get("capabilities", [])}
    if not default_stages and not args.stage:
        raise WorkflowError("capability has no default stage; pass --stage to specify where it applies")
    state["extensions"]["bindings"][args.capability] = {
        "entry": str(entry), "sha256": core.digest(entry), "hint": args.hint,
        "required": args.required, "resources": provider_files.pin(entry, args.resource)}
    if args.stage:
        extras = state["extensions"]["extra_capabilities"].setdefault(args.stage, [])
        if args.capability not in extras:
            extras.append(args.capability)
    event(state, "bind", capability=args.capability)
    return {"bound": args.capability, "entry": str(entry), "executed": False}


def start_node(state, work, args, nid, node):
    """Start (or, with --prepare, re-prepare) the current node."""
    if getattr(args, "prepare", False) and node["status"] == "working":
        budget = args.max_chars if args.max_chars is not None else node.get("packet_budget", default_budget(node["round"]))
        task = packet(state, work, budget)
        return {"started": nid, "already_started": True, "packet_chars": task.get("chars"),
                "packet": task, "prepare": prepare_drafts(state, work, nid)}
    if node["status"] not in {"not_started", "stale", "revision_requested"}:
        raise WorkflowError("cannot start this status: " + node["status"])
    basis = provisional_basis_for(state, node)
    if basis:
        node["provisional_basis"] = basis
    else:
        node.pop("provisional_basis", None)
    comp_recs = active_compression_failures(state, work)
    if comp_recs:
        earliest = min(comp_recs, key=lambda r: int(r["reopen_stage"][1:]))
        raise WorkflowError(f"active compression failure ({earliest['target']}); reopen {earliest['reopen_stage']} before starting {nid}")
    check_displays_before_prose(state, work, node)
    if node["status"] in {"stale", "revision_requested"}:
        node["revision"] += 1
        node.update(artifacts=[], choices=[], result_summary="", blocking_issues=[], open_items=[],
                    self_check={"performed": False, "summary": ""})
        for material in node["context_materials"]:
            material["sha256"] = core.digest(core.file_path(state["project_root"], material["path"]))
        for item in node["inputs"]:
            item["sha256"] = core.digest(core.file_path(state["project_root"], item["path"]))
    if args.edit_spec:
        spec = load(args.edit_spec)
        if node["round"] not in {"R07", "R08"} or spec.get("version") != "1":
            raise WorkflowError("edit spec v1 is for a writing or final manuscript delivery")
        role = "manuscript" if node["round"] == "R08" else "text_or_feedback"
        if spec.get("role") != role:
            raise WorkflowError("edit spec must target this stage's manuscript role")
        node["bounded_edit"] = spec
    spec = node.get("bounded_edit")
    if spec:
        baseline = edit_scope.approved_baseline(state, work, spec)
        edit_scope.scoped(baseline, baseline, spec, spec["sha256"])
    current_providers = [provider(state, c) for c in active_caps(state, node["round"])]
    changes = [detail for row in current_providers for detail in row.get("provider_differences", [])]
    if changes:
        raise WorkflowError("provider changed since binding; explicitly rebind: " + "; ".join(changes))
    budget = args.max_chars if args.max_chars is not None else default_budget(node["round"])
    node["provider_context"], node["packet_budget"] = current_providers, budget
    node["status"] = "working"
    task = packet(state, work, budget)
    event(state, "start", nid, packet_sha256=core.packed(task), packet_chars=task.get("chars"))
    response = {"started": nid, "revision": node["revision"], "packet_chars": task.get("chars")}
    if getattr(args, "emit_packet", False) or getattr(args, "prepare", False):
        response["packet"] = task
    if getattr(args, "emit_form", False):
        response["form"] = form(state, work)
    if getattr(args, "prepare", False):
        response["prepare"] = prepare_drafts(state, work, nid)
    return response


def attach_material(state, work, args, nid, node):
    """Register a project file or excerpt as context for the current node."""
    if not core.nonempty(args.material_id):
        raise WorkflowError("material-id must be a nonblank string")
    if node["status"] not in {"not_started", "working", "revision_requested", "stale"}:
        raise WorkflowError("cannot change materials after delivery; request revision/reopen")
    root = Path(state["project_root"])
    path = Path(args.path).expanduser()
    path = path.resolve() if path.is_absolute() else (root / path).resolve()
    try:
        relative = path.relative_to(root.resolve()).as_posix()
    except ValueError:
        raise WorkflowError("material must be within the authorized project root") from None
    if not path.is_file() or ((args.start is None) != (args.end is None)):
        raise WorkflowError("material needs a real file and paired start/end lines")
    if args.start is not None:
        if not (1 <= args.start <= args.end):
            raise WorkflowError("invalid line range")
        core.excerpt(path, args.start, args.end)
    item = {"id": args.material_id, "path": relative, "sha256": core.digest(path),
            "start": args.start, "end": args.end, "required": not args.optional, "note": args.note}
    node["context_materials"] = [m for m in node["context_materials"] if m["id"] != item["id"]] + [item]
    node["inputs"] = [i for i in node["inputs"] if i["path"] != item["path"]] + [{"path": item["path"], "sha256": item["sha256"]}]
    event(state, "attach", nid, material_id=item["id"])
    return {"attached": item["id"], "content_mode": "selected_lines" if args.start else "reference_only"}


def detach_material(state, work, args, nid, node):
    """Drop an excerpt from the current node while keeping its source hash."""
    if node["status"] not in {"not_started", "working", "revision_requested", "stale"}:
        raise WorkflowError("cannot change context after delivery; request revision/reopen")
    if args.material_id not in {m["id"] for m in node["context_materials"]}:
        raise WorkflowError("unknown material-id")
    node["context_materials"] = [m for m in node["context_materials"] if m["id"] != args.material_id]
    event(state, "detach_excerpt", nid, material_id=args.material_id)
    return {"detached_excerpt": args.material_id, "source_hash_retained": True}


def retire_input(state, work, args, nid, node):
    """Retire a moved or deleted registered input with an explicit reason."""
    if node["status"] not in {"not_started", "stale", "revision_requested"}:
        raise WorkflowError("reopen the affected task before retiring a registered input")
    if not core.nonempty(args.reason):
        raise WorkflowError("retiring an input needs an explicit reason")
    target = core.file_path(state["project_root"], args.path)
    rows = [i for i in node["inputs"] if core.file_path(state["project_root"], i["path"]) == target]
    if not rows:
        raise WorkflowError("input is not registered on this task; reopen its earliest affected node first")
    for row in rows:
        node["history"].append({"event": "input_retired", "reason": args.reason, "input": copy.deepcopy(row),
                                "materials": copy.deepcopy([m for m in node["context_materials"]
                                    if core.file_path(state["project_root"], m["path"]) == target])})
    node["inputs"] = [i for i in node["inputs"] if i not in rows]
    node["context_materials"] = [m for m in node["context_materials"]
                                 if core.file_path(state["project_root"], m["path"]) != target]
    event(state, "input_retired", nid, path=args.path, reason=args.reason)
    return {"retired_input": args.path, "historical_hash_preserved": True}


def submit_node(state, work, args, nid, node):
    """Preflight, self-check and freeze the current delivery for author review."""
    if node["status"] != "working":
        raise WorkflowError("only the current working node can submit")
    draft = load(args.result)
    if not isinstance(draft, dict) or not isinstance(draft.get("artifacts"), list):
        raise WorkflowError("result manifest must be a JSON object with an artifacts list")
    filled = fill_same_delivery_hashes(work, draft)
    generated = None
    conventions = None
    if needs_generated_conventions(state, node):
        conventions = generate_conventions(state, work, node, draft, args.result)
    if needs_generated_selfcheck(state, node, draft["artifacts"]):
        generated = generate_selfcheck(state, work, node, draft, args.result)
    attach_card_choices(state, work, node, draft, args.result)
    preflight = validate_result(state, work, args.result)
    if not preflight["ok"]:
        raise WorkflowError("; ".join(preflight["errors"]))
    packet(state, work, node["packet_budget"])
    if any(core.digest(core.file_path(state["project_root"], i["path"])) != i["sha256"] for i in node["inputs"]):
        raise WorkflowError("registered input changed during task; reopen before submission")
    result = load(args.result)
    if result.get("node") != nid or not core.nonempty(result.get("summary")) or len(result["summary"]) > 600:
        raise WorkflowError("result needs matching node and a 1..600 character factual summary")
    choice_schema(result.get("choices"), node["round"], state)
    check = result.get("self_check")
    if not isinstance(check, dict) or check.get("performed") is not True or not core.nonempty(check.get("summary")):
        raise WorkflowError("record actual self-check before submitting")
    artifacts = result.get("artifacts")
    if not isinstance(artifacts, list) or any(not isinstance(a, dict) for a in artifacts):
        raise WorkflowError("artifacts must be a list")
    roles = [a.get("role") for a in artifacts]
    if len(roles) != len(set(roles)):
        raise WorkflowError("duplicate output roles")
    missing = set(required_outputs(state, node["round"])) - set(roles)
    if missing:
        raise WorkflowError("missing required output roles: " + ", ".join(sorted(missing)))
    sources = [(a, core.file_path(work, a["path"])) for a in artifacts]
    if any(not p.is_file() for _, p in sources):
        raise WorkflowError("all artifacts must exist before submission")
    scoped_edit = node.get("bounded_edit")
    if scoped_edit:
        baseline = edit_scope.approved_baseline(state, work, scoped_edit)
        target = next(p for a, p in sources if a["role"] == scoped_edit["role"])
        report = edit_scope.scoped(baseline, target, scoped_edit, scoped_edit["sha256"])
        if report["failures"]:
            raise WorkflowError("bounded edit failed: " + json.dumps(report, ensure_ascii=False))
        check["bounded_edit"] = report
    options = research_delivery(state, work, node["round"], artifacts,
                                require_plan=node["round"] == "R04").get("mainline_ids")
    if node["round"] == "R02" and state.get("value_contract") == "1":
        value_choices(result["choices"], work, artifacts)
    if options is not None:
        chosen = next(c for c in result["choices"] if c["id"] == "mainline")
        if {o["id"] for o in chosen["options"]} != options:
            raise WorkflowError("mainline choice IDs differ from checked options")
    if node["round"] == "R05":
        plans_from(next(p for a, p in sources if a["role"] == "unit_plan"), result["choices"])
    _check_selfcheck_binding(state, node, check, {a["role"]: p for a, p in sources}, bind=True)
    for field in ["blocking_issues", "open_items"]:
        if not isinstance(result.get(field), list):
            raise WorkflowError(field + " must be a list")
    frozen = work / "receipts" / nid.replace(":", "_") / f"r{node['revision']}-{uuid.uuid4().hex[:8]}"
    frozen.mkdir(parents=True)
    rows = []
    for a, source in sources:
        if not isinstance(a["role"], str) or not re.fullmatch(r"[a-z][a-z0-9_]*", a["role"]):
            raise WorkflowError("invalid artifact role")
        destination = frozen / (a["role"] + source.suffix)
        shutil.copy2(source, destination)
        sha256 = core.digest(destination)
        if scoped_edit and a["role"] == scoped_edit["role"] and sha256 != report["artifact_sha256"]:
            shutil.rmtree(frozen)
            raise WorkflowError("the bounded edit changed during submission; check the current bytes")
        rows.append({"role": a["role"], "path": destination.relative_to(work).as_posix(), "sha256": sha256})
    write(frozen / "result.json", result)
    rows.append({"role": "result_record", "path": (frozen / "result.json").relative_to(work).as_posix(), "sha256": core.digest(frozen / "result.json")})
    if node["round"] == "R07" and (state.get("writing_authority") or {}).get(node["unit"], {}).get("method") == "author_drafts":
        check["author_passage_hashes"] = {r["role"]: r["sha256"] for r in rows if r["role"] != "result_record"}
    node.update(status="awaiting_review", artifacts=rows, choices=result["choices"],
                result_summary=result["summary"], self_check=check,
                blocking_issues=result["blocking_issues"], open_items=result["open_items"])
    ensure(state, work)
    delivery = review_delivery(state, node, work)
    event(state, "submitted", nid, revision=node["revision"], delivery_id=delivery["delivery_id"])
    response = {"node": nid, "status": "awaiting_review", **delivery,
                "blocking_issues": node["blocking_issues"], "open_items": node["open_items"],
                "next": "wait_for_human_review"}
    if filled:
        response["filled_hashes"] = filled
    if generated:
        response["generated_selfcheck"] = generated
    if conventions:
        response["venue_conventions"] = conventions
    if getattr(args, "render", False):
        response["review_markdown"] = render_review(state, work, nid)
    return response


def review_node(state, work, args, nid, node):
    """Record the author's reply to the single delivery under review."""
    if node["status"] != "awaiting_review":
        raise WorkflowError("human review must refer to a concrete awaiting-review delivery")
    if not core.nonempty(args.delivery_id):
        raise WorkflowError("review needs --delivery-id from the delivery shown to the author")
    if args.delivery_id != core.snapshot(state, nid):
        raise WorkflowError("delivery ID does not match the awaiting-review delivery; confirm the intended version")
    inline_prefs = inline_preferences(args)
    if args.decision == "revise":
        return revise_node(state, node, args, inline_prefs)
    if node["blocking_issues"]:
        raise WorkflowError("resolve blockers or explicitly revise the delivery scope before approval")
    chosen = select(node["choices"], review_selection(args, nid))
    confirmed_prefs = confirm_review_preferences(state, args, inline_prefs)
    approve_node(state, work, node, chosen, args)
    ensure(state, work)
    out = {"approved": nid, "delivery_id": args.delivery_id, "selection": chosen, "next": route(state, work),
           "note": "Record consistency only; actual human authorization must exist."}
    if confirmed_prefs:
        out["confirmed_preferences"] = confirmed_prefs
    return out


def mutate(state, work, args):
    command = args.command
    if command == "relocate":
        return relocation(state, work, args)
    if command == "reopen":
        return reopen_nodes(state, work, args)
    ensure(state, work)
    if command in {"review", "authorize"} and any(not core.nonempty(v) for v in [args.message_ref, args.quote]):
        raise WorkflowError("human review/authority needs a nonblank message reference and quotation")
    if command == "review" and cadence.compact(state) and pending_reviews(state):
        return review_checkpoint(state, work, args)
    if command == "bind":
        return bind_capability(state, work, args)
    if command == "authorize":
        return authorize_writing(state, work, args.unit, getattr(args, "method", None),
                                 getattr(args, "author_voice", None), args.message_ref, args.quote)
    nid = next_id(state)
    if nid is None:
        raise WorkflowError("workflow is complete for the current mode; no automatic drafting")
    if get_node(state, nid)["round"] in {"R04", "R05", "R06", "R07", "R08"} and author_focus(state, work) is None:
        raise WorkflowError("confirm author value focus before mainline planning; reopen R02 --adopt-value-focus")
    node = get_node(state, nid, create=True)
    if nid.startswith("R07:") and node["unit"] not in (state.get("writing_authority") or {}):
        raise WorkflowError("this unit needs explicit writing authority")
    handler = NODE_COMMANDS.get(command)
    if handler is None:
        raise WorkflowError("unknown mutation")
    return handler(state, work, args, nid, node)


NODE_COMMANDS = {"start": start_node, "attach": attach_material, "detach": detach_material,
                 "retire-input": retire_input, "submit": submit_node, "review": review_node}
