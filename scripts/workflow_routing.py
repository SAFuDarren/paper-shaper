"""Node ordering, checkpoint routing and record consistency checks."""
import platform
import sys
import workflow_state as core
import cadence
from workflow_base import CONFIG_ERROR, STAGES, WorkflowError, author_focus, check_ladder_order, get_node, load, nodes, readiness_summary
from workflow_records import checks


def check_displays_before_prose(state, work, node):
    """Gate R06 prose planning until R05 displays are produced and checked when ladder_contract == '2'."""
    if state.get("ladder_contract") != "2" or node["round"] != "R06":
        return True
    r05 = nodes(state).get("R05")
    if not r05 or r05["status"] != "approved":
        return True
    has_fig_plan = any(a["role"] == "figure_plan" for a in r05.get("artifacts", []))
    if not has_fig_plan:
        return True
    display_roles = {"visual_check", "display_checks", "figure_manifest", "overview_table"}
    r05_roles = {a["role"] for a in r05.get("artifacts", [])}
    node_materials = {m.get("id", "") for m in node.get("context_materials", [])}
    if (display_roles & r05_roles) or state.get("displays_verified") is True or any("display" in mid or "visual" in mid for mid in node_materials):
        return True
    raise WorkflowError(
        "displays-before-prose gate: R05 declares a figure_plan; produce and visually check displays "
        "before starting R06 prose planning"
    )


def active_compression_failures(state, work):
    """Collect active compression_failures from frozen nodes to recommend upstream reopen."""
    recs = []
    for n in state.get("nodes", []):
        if n.get("status") not in {"awaiting_review", "approved"}:
            continue
        for art in n.get("artifacts", []):
            if art.get("role") == "compression_failures":
                try:
                    data = load(core.file_path(work, art["path"]))
                    for f in data.get("failures", []):
                        recs.append({
                            "source_node": n["id"],
                            "id": f["id"],
                            "target": f["target"],
                            "reopen_stage": f["reopen_stage"],
                            "suspected_cause": f["suspected_cause"],
                        })
                except (OSError, ValueError, KeyError, TypeError):
                    pass
    return recs


def compact_next_id(state):
    """Next node to work on under compact cadence, skipping deliveries that await checkpoint review."""
    by_id = nodes(state)
    for nid in core.REQUIRED:
        if by_id[nid]["status"] not in {"approved", "awaiting_review"}:
            return nid
    if any(by_id[nid]["status"] != "approved" for nid in core.REQUIRED):
        return None
    ids = [u["id"] for u in state["units"]]
    if not ids:
        raise WorkflowError("R05 has no approved unit list")
    order = ["R06:" + u for u in ids]
    if state["mode"] == "guided_writing":
        order += ["R07:" + u for u in check_ladder_order(state, state["units"])] + ["R08"]
    for nid in order:
        if nid not in by_id or by_id[nid]["status"] not in {"approved", "awaiting_review"}:
            return nid
    return None


def review_position(state, nid):
    units = [u["id"] for u in state["units"]]
    r, _, unit = nid.partition(":")
    return (cadence.group_index(nid), int(r[1:]), units.index(unit) if unit in units else -1)


def pending_reviews(state):
    """Deliveries awaiting the author, in checkpoint order."""
    return sorted((n for n in state["nodes"] if n["status"] == "awaiting_review"),
                  key=lambda n: review_position(state, n["id"]))


def provisional_basis_for(state, node):
    """Decisions this node assumes from same-checkpoint deliveries that still await review."""
    basis = {}
    by_id = nodes(state)
    for dep in node["depends_on"]:
        other = by_id.get(dep)
        if other is not None and other["status"] == "approved":
            continue
        if (other is not None and other["status"] == "awaiting_review"
                and cadence.same_group(state, dep, node["id"])):
            assumed = cadence.basis_choice(other)
            if assumed is None:
                raise WorkflowError(dep + " has a decision with several options and no single recommendation; "
                                    "record the checkpoint review before starting " + node["id"])
            basis[dep] = assumed
            continue
        raise WorkflowError("prerequisites must be human-approved")
    return basis


def can_proceed(state, nid):
    node = get_node(state, nid)
    if node["status"] == "working":
        return True
    try:
        provisional_basis_for(state, node)
    except WorkflowError:
        return False
    return True


def group_delivery_id(state, ids):
    if len(ids) == 1:
        return core.snapshot(state, ids[0])
    return core.packed({nid: core.snapshot(state, nid) for nid in ids})


def next_id(state):
    if cadence.compact(state):
        return compact_next_id(state)
    by_id = nodes(state)
    for nid in core.REQUIRED:
        if by_id[nid]["status"] != "approved":
            return nid
    ids = [u["id"] for u in state["units"]]
    if not ids:
        raise WorkflowError("R05 has no approved unit list")
    r07_ids = check_ladder_order(state, state["units"])
    if state["mode"] == "plan_only" or state["order"] == "all_plans_first":
        order = ["R06:" + u for u in ids]
        if state["mode"] == "guided_writing":
            order += ["R07:" + u for u in r07_ids]
    else:
        order = [r + ":" + u for u in r07_ids for r in ["R06", "R07"]]
    for nid in order:
        if nid not in by_id or by_id[nid]["status"] != "approved":
            return nid
    if state["mode"] == "guided_writing" and ("R08" not in by_id or by_id["R08"]["status"] != "approved"):
        return "R08"
    return None


def doctor(work=None):
    errors = [CONFIG_ERROR] if CONFIG_ERROR else []
    if sys.version_info < (3, 9):
        errors.append("Python 3.9 or newer is required; use the intended environment's interpreter")
    workflow = {"initialized": False}
    if work is not None:
        target = work / "workflow-state.json"
        workflow["directory"] = str(work)
        if target.exists():
            try:
                state = load(target)
                errors.extend(checks(state, work))
                workflow.update(initialized=True, lock_present=(work / ".workflow.lock").exists())
                if not errors:
                    workflow["next"] = route(state, work)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append("state unreadable: " + str(exc))
        else:
            workflow["next"] = "init this directory with an existing --project-root"
    return {"ok": not errors, "python": {"version": platform.python_version(),
            "implementation": platform.python_implementation(), "executable": sys.executable,
            "prefix": sys.prefix, "base_prefix": sys.base_prefix,
            "in_virtualenv": sys.prefix != sys.base_prefix,
            "minimum": "3.9", "platform": sys.platform}, "dependencies": "Python standard library only",
            "workflow": workflow, "errors": errors,
            "note": "Read-only diagnosis. Never delete a lock until its owner has stopped; keep the original state when restoring a backup."}


def ensure(state, work):
    errors = checks(state, work)
    if errors:
        raise WorkflowError("; ".join(errors))


def review_delivery(state, node, work):
    report = node["self_check"].get("bounded_edit")
    summary = readiness_summary({a["role"]: core.file_path(work, a["path"]) for a in node["artifacts"]}) \
        if node["round"] == "R08" else {}
    return {**summary, **({"bounded_edit": report} if report else {}),
            "delivery_id": core.snapshot(state, node["id"]),
            "summary": node["result_summary"], "artifacts": node["artifacts"],
            "choices": node["choices"], "human_review": STAGES[node["round"]]["human_review"]}


def checkpoint_route(state, work, pending):
    ids = [n["id"] for n in pending]
    index = cadence.group_index(ids[0])
    rounds = list(dict.fromkeys(n["round"] for n in pending))
    result = {"record_check": "PASS", "mode": state["mode"], "current": ids[0], "status": "awaiting_review",
              "action": "wait_for_human_review",
              "checkpoint": {"index": index + 1, "title": cadence.title(index), "members": ids},
              "human_review": " ".join(STAGES[r]["human_review"] for r in rounds)}
    if len(pending) == 1:
        result.update(review_delivery(state, pending[0], work))
        return result
    result["delivery_id"] = group_delivery_id(state, ids)
    result["choices"] = [{**choice, "id": n["id"] + "." + choice["id"]} for n in pending for choice in n["choices"]]
    result["members"] = [{"node": n["id"], "summary": n["result_summary"], "artifacts": n["artifacts"],
                          "blocking_issues": n["blocking_issues"], "open_items": n["open_items"],
                          "provisional_basis": n.get("provisional_basis") or {}} for n in pending]
    return result


def route(state, work):
    errors = checks(state, work)
    if errors:
        return {"record_check": "FAIL", "errors": errors, "action": "reopen affected nodes; never refresh old approval hashes"}
    nid = next_id(state)
    if cadence.compact(state):
        pending = pending_reviews(state)
        if pending and (nid is None or not can_proceed(state, nid)):
            return checkpoint_route(state, work, pending)
    if nid is None:
        return {"record_check": "PASS", "mode": state["mode"], "current": None,
                "action": "planning_complete_stop" if state["mode"] == "plan_only" else "manuscript_review_complete_no_submission"}
    node = get_node(state, nid)
    if node["round"] in {"R04", "R05", "R06", "R07", "R08"} and author_focus(state, work) is None:
        return {"record_check": "PASS", "current": nid, "action": "needs_author_value_focus",
                "instruction": "reopen R02 --adopt-value-focus, deliver value analysis and obtain explicit author selection; very old research contracts need a new work directory"}
    comp_recs = active_compression_failures(state, work)
    if comp_recs:
        earliest = min(comp_recs, key=lambda r: int(r["reopen_stage"][1:]))
        out = {
            "record_check": "PASS",
            "mode": state["mode"],
            "current": nid,
            "status": node["status"],
            "action": "reopen_recommended",
            "reopen_stage": earliest["reopen_stage"],
            "reopen_recommendations": comp_recs,
            "instruction": f"compression failure recorded ({earliest['target']}); run reopen --node {earliest['reopen_stage']} instead of adding more prose",
        }
        if node["status"] == "awaiting_review":
            out.update(review_delivery(state, node, work))
        return out
    action = "work_current_node"
    if node["status"] == "awaiting_review":
        action = "wait_for_human_review"
    elif nid.startswith("R07:") and node["unit"] not in (state.get("writing_authority") or {}):
        action = "needs_explicit_unit_writing_authority"
    result = {"record_check": "PASS", "mode": state["mode"], "current": nid,
              "status": node["status"], "action": action,
              "open_items": node["open_items"], "blocking_issues": node["blocking_issues"]}
    if node["status"] == "awaiting_review":
        result.update(review_delivery(state, node, work))
    return result
