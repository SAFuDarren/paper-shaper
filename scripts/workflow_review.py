"""Author review, checkpoint approval, writing authority and the author view."""
import copy
import hashlib
import json
from pathlib import Path
import workflow_state as core
import planning_records
import review_render
import venue_conventions
import cadence
import decision_cards
from workflow_base import STAGES, VOICE_SENSITIVE_UNITS, WorkflowError, author_focus, convention_values, effective_author_voice, event, frozen_artifacts, get_node, load, nodes, plans_from, propose_preferences_from_quote, select, unit_default_method
from workflow_records import research_delivery
from workflow_routing import ensure, group_delivery_id, next_id, pending_reviews, route


def authorize_writing(state, work, unit, method, author_voice, message_ref, quote):
    """Record the author's permission to write UNIT, or every declared unit with 'all'."""
    if author_focus(state, work) is None:
        raise WorkflowError("author value focus must be confirmed before writing authorization")
    if not message_ref.strip() or not quote.strip():
        raise WorkflowError("writing authority requires a real message reference and quotation")
    declared_ids = {u["id"] for u in state["units"]}
    if nodes(state)["R05"]["status"] != "approved" or (unit != "all" and unit not in declared_ids):
        raise WorkflowError("writing authority needs an approved architecture and declared unit (or 'all')")
    if any(n["status"] == "awaiting_review" for n in state["nodes"]):
        raise WorkflowError("finish current human review before changing execution mode")
    if author_voice:
        state["author_voice"] = author_voice
    state["mode"] = "guided_writing"
    if state["writing_authority"] is None:
        state["writing_authority"] = {}
    if unit == "all":
        authorized = {}
        voice = effective_author_voice(state)
        for unit_obj in state["units"]:
            uid = unit_obj["id"]
            chosen_method = unit_default_method(unit_obj, voice)
            if method and uid.lower() not in VOICE_SENSITIVE_UNITS and unit_obj.get("role") not in {"abstract", "introduction", "lead"}:
                chosen_method = method
            state["writing_authority"][uid] = {
                "message_ref": message_ref, "user_quote": quote,
                "scope": "all", "method": chosen_method,
            }
            get_node(state, "R07:" + uid, create=True)
            authorized[uid] = chosen_method
        event(state, "writing_authority", "R07:all", message_ref=message_ref, units=list(authorized))
        return {"authorized_units": authorized, "scope": "all", "author_voice": voice, "automatic_execution": False}
    unit_obj = next(u for u in state["units"] if u["id"] == unit)
    chosen_method = method or unit_default_method(unit_obj, effective_author_voice(state))
    state["writing_authority"][unit] = {"message_ref": message_ref, "user_quote": quote,
                                        "scope": unit, "method": chosen_method}
    get_node(state, "R07:" + unit, create=True)
    event(state, "writing_authority", "R07:" + unit, message_ref=message_ref)
    return {"authorized_unit": unit, "method": chosen_method,
            "return_to_author": chosen_method == "author_drafts", "automatic_execution": False}


def review_selection(args, nid):
    """Merge --selection-file with inline --select/--focus values (#78)."""
    given = load(args.selection_file) if getattr(args, "selection_file", None) else {}
    if not isinstance(given, dict):
        raise WorkflowError("selection-file must contain a decision-to-option object")
    inline = {}
    for item in getattr(args, "select", None) or []:
        key, sep, value = item.partition("=")
        if not sep or not key.strip() or not value.strip():
            raise WorkflowError("--select needs DECISION=OPTION[,OPTION]")
        key = key.strip()
        node_part, dot, decision = key.rpartition(".")
        if dot and node_part:
            if node_part != nid:
                raise WorkflowError(f"--select names node {node_part}, but the delivery under review is {nid}")
            key = decision
        values = [v.strip() for v in value.split(",") if v.strip()]
        inline[key] = values if len(values) > 1 else values[0]
    if getattr(args, "focus", None):
        selected = [v.strip() for v in args.focus.split(",") if v.strip()]
        inline["value_focus"] = {"selected": selected, "reason": getattr(args, "focus_reason", None)}
    elif getattr(args, "focus_reason", None):
        raise WorkflowError("--focus-reason needs --focus")
    clash = set(inline) & set(given)
    if clash:
        raise WorkflowError("decision given both inline and in the selection file: " + ", ".join(sorted(clash)))
    return {**given, **inline}


def inline_preferences(args):
    rules = []
    for text in getattr(args, "prefer", None) or []:
        if not core.nonempty(text):
            raise WorkflowError("--prefer needs the author's rule text")
        digest_src = (args.message_ref + "\n" + text).encode("utf-8")
        rules.append({"id": "pref_" + hashlib.sha256(digest_src).hexdigest()[:8], "category": "wording",
                      "rule": text.strip(), "message_ref": args.message_ref, "confirmed": True})
    if rules:
        planning_records.author_preferences({"version": "1", "rules": rules})
    return rules


def confirm_preferences(state, rules):
    existing = state.setdefault("author_preferences", []) if rules else []
    known = {r.get("id") for r in existing}
    added = []
    for rule in rules:
        if rule["id"] not in known:
            existing.append(rule)
            known.add(rule["id"])
            added.append(rule)
    return added


def revise_node(state, node, args, inline_prefs):
    """Record a revision request on NODE from the author's reply."""
    nid = node["id"]
    proposed = []
    if getattr(args, "preferences_file", None):
        pref_doc = load(args.preferences_file)
        planning_records.author_preferences(pref_doc)
        proposed.extend(pref_doc["rules"])
    else:
        proposed.extend(propose_preferences_from_quote(args.quote, args.message_ref))
    confirmed_now = []
    if proposed:
        if getattr(args, "confirm_preferences", False):
            existing = state.setdefault("author_preferences", [])
            existing_ids = {r["id"] for r in existing}
            for r in proposed:
                r_conf = {**r, "confirmed": True}
                if r_conf["id"] not in existing_ids:
                    existing.append(r_conf)
                    existing_ids.add(r_conf["id"])
                    confirmed_now.append(r_conf)
        else:
            pending = state.setdefault("pending_preferences", [])
            pending_ids = {r["id"] for r in pending}
            for r in proposed:
                if r["id"] not in pending_ids:
                    pending.append(r)
                    pending_ids.add(r["id"])
    confirmed_now.extend(confirm_preferences(state, inline_prefs))
    node["history"].append({"event": "revision_requested", "message_ref": args.message_ref,
                            "user_quote": args.quote, "delivery_id": args.delivery_id,
                            "previous": {k: copy.deepcopy(v) for k, v in node.items() if k != "history"}})
    node["status"] = "revision_requested"
    event(state, "revise", nid, message_ref=args.message_ref, delivery_id=args.delivery_id)
    out = {"node": nid, "status": "revision_requested", "delivery_id": args.delivery_id}
    if proposed and not confirmed_now:
        out["proposed_preferences"] = proposed
    if confirmed_now:
        out["confirmed_preferences"] = confirmed_now
    return out


def confirm_review_preferences(state, args, inline_prefs):
    confirmed_prefs = []
    if getattr(args, "confirm_preferences", False) or getattr(args, "preferences_file", None):
        to_confirm = list(state.pop("pending_preferences", [])) if getattr(args, "confirm_preferences", False) else []
        if getattr(args, "preferences_file", None):
            pref_doc = load(args.preferences_file)
            planning_records.author_preferences(pref_doc)
            to_confirm.extend(pref_doc["rules"])
        if to_confirm:
            existing = state.setdefault("author_preferences", [])
            existing_ids = {r["id"] for r in existing}
            for r in to_confirm:
                r_conf = {**r, "confirmed": True}
                if r_conf["id"] not in existing_ids:
                    existing.append(r_conf)
                    existing_ids.add(r_conf["id"])
                    confirmed_prefs.append(r_conf)
    confirmed_prefs.extend(confirm_preferences(state, inline_prefs))
    return confirmed_prefs


def approve_node(state, work, node, chosen, args, checkpoint=None):
    """Record the author's approval of NODE with CHOSEN options."""
    nid = node["id"]
    if node["round"] == "R04":
        try:
            research_delivery(state, work, node["round"], node["artifacts"], require_plan=True)
        except ValueError as exc:
            raise WorkflowError("R04 needs complete assessment before approval; revise and resubmit: " + str(exc)) from exc
    if node["round"] == "R05":
        plan_path = next(core.file_path(work, a["path"]) for a in node["artifacts"] if a["role"] == "unit_plan")
        selected = plans_from(plan_path, node["choices"])[chosen["architecture"]]
        state["units"], state["order"] = selected["units"], selected["order"]
        valid_units = {u["id"] for u in state["units"]}
        retired = [n for n in state["nodes"] if n["round"] == "R08" or
                   (n["round"] in {"R06", "R07"} and n["unit"] not in valid_units)]
        state.setdefault("retired_nodes", []).extend(copy.deepcopy(retired))
        retired_ids = {n["id"] for n in retired}
        state["nodes"] = [n for n in state["nodes"] if n["id"] not in retired_ids]
        if state["writing_authority"]:
            state["writing_authority"] = {u: a for u, a in state["writing_authority"].items() if u in valid_units}
            if not state["writing_authority"]:
                state["mode"], state["writing_authority"] = "plan_only", None
        for unit in state["units"]:
            get_node(state, "R06:" + unit["id"], create=True)
    node["decision_summary"] = json.dumps(chosen, ensure_ascii=False, sort_keys=True)
    node["status"] = "approved"
    node["approval"] = {"actor": "user", "message_ref": args.message_ref, "user_quote": args.quote,
                        "scope": nid, "delivery_id": args.delivery_id,
                        "snapshot_sha256": core.snapshot(state, nid)}
    if checkpoint:
        node["approval"]["checkpoint"] = checkpoint
    event(state, "approved", nid, message_ref=args.message_ref, selection=chosen,
          delivery_id=args.delivery_id)


def checkpoint_selection(args, pending):
    """Assign inline and file selections to the checkpoint member that owns each decision."""
    ids = [n["id"] for n in pending]
    owners = {}
    for n in pending:
        for choice in n["choices"]:
            owners.setdefault(choice["id"], []).append(n["id"])

    def owner(key):
        node_part, dot, decision = key.rpartition(".")
        if dot and node_part:
            if node_part not in ids:
                raise WorkflowError(f"{node_part} is not part of the checkpoint under review ({', '.join(ids)})")
            return node_part, decision
        found = owners.get(key, [])
        if len(found) != 1:
            raise WorkflowError(f"decision {key} is {'ambiguous' if found else 'unknown'} in this checkpoint; "
                                "qualify it as NODE.DECISION")
        return found[0], key

    given = {nid: {} for nid in ids}
    sources = {}
    file_data = load(args.selection_file) if getattr(args, "selection_file", None) else {}
    if not isinstance(file_data, dict):
        raise WorkflowError("selection-file must contain a decision-to-option object")
    for key, value in file_data.items():
        nid, decision = owner(key)
        given[nid][decision] = value
        sources[(nid, decision)] = "file"
    inline = {}
    for item in getattr(args, "select", None) or []:
        key, sep, value = item.partition("=")
        if not sep or not key.strip() or not value.strip():
            raise WorkflowError("--select needs DECISION=OPTION[,OPTION]")
        values = [v.strip() for v in value.split(",") if v.strip()]
        inline[owner(key.strip())] = values if len(values) > 1 else values[0]
    if getattr(args, "focus", None):
        selected = [v.strip() for v in args.focus.split(",") if v.strip()]
        inline[owner("value_focus")] = {"selected": selected, "reason": getattr(args, "focus_reason", None)}
    elif getattr(args, "focus_reason", None):
        raise WorkflowError("--focus-reason needs --focus")
    for (nid, decision), value in inline.items():
        if sources.get((nid, decision)) == "file":
            raise WorkflowError("decision given both inline and in the selection file: " + decision)
        given[nid][decision] = value
    return given


def invalidate_provisional(state, pending, starts, reason):
    """Mark awaiting deliveries built on STARTS (directly or transitively) stale."""
    affected = set(starts)
    for n in pending:
        if set(n.get("provisional_basis") or {}) & affected:
            affected.add(n["id"])
    stale = []
    for n in pending:
        if n["id"] in affected and n["status"] == "awaiting_review" and n["id"] not in starts:
            n["history"].append({"event": "provisional_basis_changed", "reason": reason,
                                 "previous": {k: copy.deepcopy(v) for k, v in n.items() if k != "history"}})
            n.update(status="stale", approval=None, decision_summary="")
            stale.append(n["id"])
    for nid in starts:
        node = nodes(state)[nid]
        if node["status"] == "awaiting_review":
            node["history"].append({"event": "provisional_basis_changed", "reason": reason,
                                    "previous": {k: copy.deepcopy(v) for k, v in node.items() if k != "history"}})
            node.update(status="stale", approval=None, decision_summary="")
            stale.append(nid)
    if stale:
        event(state, "provisional_invalidated", None, nodes=sorted(stale), reason=reason)
    return sorted(stale)


def review_checkpoint(state, work, args):
    """Record one author reply for every delivery in the open checkpoint (#79)."""
    pending = pending_reviews(state)
    ids = [n["id"] for n in pending]
    if not core.nonempty(args.delivery_id):
        raise WorkflowError("review needs --delivery-id from the checkpoint shown to the author")
    if args.delivery_id != group_delivery_id(state, ids):
        raise WorkflowError("delivery ID does not match the checkpoint awaiting review; show the current checkpoint and confirm")
    inline_prefs = inline_preferences(args)
    if args.decision == "revise":
        target = getattr(args, "node", None) or ids[-1]
        if target not in ids:
            raise WorkflowError(f"--node must name a delivery in this checkpoint: {', '.join(ids)}")
        out = revise_node(state, nodes(state)[target], args, inline_prefs)
        dependents = [n["id"] for n in pending if target in (n.get("provisional_basis") or {})]
        out["stale"] = invalidate_provisional(state, pending, dependents,
                                              f"revision requested on {target}") if dependents else []
        out["checkpoint"] = ids
        return out
    blocked = [n["id"] for n in pending if n["blocking_issues"]]
    if blocked:
        raise WorkflowError("resolve blockers or explicitly revise before approval: " + ", ".join(blocked))
    given = checkpoint_selection(args, pending)
    chosen_all = {n["id"]: select(n["choices"], given[n["id"]]) for n in pending}
    confirmed_prefs = confirm_review_preferences(state, args, inline_prefs)
    approved, stale = [], []
    for index, node in enumerate(pending):
        if node["status"] != "awaiting_review":
            continue
        chosen = chosen_all[node["id"]]
        approve_node(state, work, node, chosen, args, checkpoint=ids if len(ids) > 1 else None)
        approved.append({"node": node["id"], "selection": chosen})
        later = [n for n in pending[index + 1:] if n["status"] == "awaiting_review"
                 and cadence.diverges((n.get("provisional_basis") or {}).get(node["id"]), chosen)]
        if later:
            stale += invalidate_provisional(state, pending, [n["id"] for n in later],
                                            f"author chose differently at {node['id']}")
    out = {"approved": [row["node"] for row in approved], "selections": {r["node"]: r["selection"] for r in approved},
           "delivery_id": args.delivery_id, "checkpoint": ids,
           "note": "Record consistency only; actual human authorization must exist."}
    if len(approved) == 1 and len(ids) == 1:
        out["approved"], out["selection"] = approved[0]["node"], approved[0]["selection"]
    if stale:
        out["stale"] = sorted(set(stale))
        out["redo"] = "Redo the stale deliveries; they were built on an option the author did not choose."
    if confirmed_prefs:
        out["confirmed_preferences"] = confirmed_prefs
    if getattr(args, "authorize_writing", False):
        if stale or any(not nid.startswith("R06:") for nid in ids):
            raise WorkflowError("--authorize-writing applies to the section-plan checkpoint once every plan is approved")
        ensure(state, work)
        out["writing_authority"] = authorize_writing(state, work, "all", None, None, args.message_ref, args.quote)
    ensure(state, work)
    out["next"] = route(state, work)
    return out


def render_checkpoint(state, work, pending):
    ids = [n["id"] for n in pending]
    index = cadence.group_index(ids[0])
    did = group_delivery_id(state, ids)
    parts = [f"# 决策点 {index + 1}/{len(cadence.GROUPS)}：{cadence.title(index)}", "",
             "One reply covers every part below.", ""]
    for n in pending:
        parts.append(render_review(state, work, n["id"], delivery_id=did))
    parts.extend(("---", "", f"<sub>{review_render.AGENT_FOOTER}: checkpoint delivery `{did}`, "
                  f"members {', '.join('`' + i + '`' for i in ids)}</sub>", ""))
    return "\n".join(parts)


def render_review(state, work, wanted, delivery_id=None):
    ensure(state, work)
    if not wanted and cadence.compact(state):
        pending = pending_reviews(state)
        if len(pending) > 1:
            return render_checkpoint(state, work, pending)
        if pending:
            wanted = pending[0]["id"]
    nid = wanted or next_id(state)
    node = nodes(state).get(nid)
    if (not node or node["status"] not in {"approved", "awaiting_review"}
            or (not wanted and node["status"] != "awaiting_review")):
        raise WorkflowError("render needs a frozen delivery; use --node to select an approved one")
    rows = frozen_artifacts(state, nid)
    if node["round"] in {"R04", "R08"}:
        prior = frozen_artifacts(state, "R02").get("prior_comparisons")
        if prior:
            rows["prior_comparisons"] = prior
    if node["round"] == "R06":
        for role, artifact in frozen_artifacts(state, "R05").items():
            if role in {"unit_plan", "figure_plan", "notation_ledger", "whiteboard", "attention_budget", "term_ledger"}:
                rows.setdefault(role, artifact)
    names = {"value_analysis", "venue_review", "exemplar_ladder", "mainline_options", "strengthening_plan",
             "prior_comparisons", "unit_plan", "whiteboard", "attention_budget", "figure_plan",
             "notation_ledger", "term_ledger", "section_plan", "compression_failures", "author_preferences",
             "selfcheck_report", "mock_review", "readiness_checklist"}
    records = {
        role: load(core.file_path(work, record["path"]))
        for role, record in rows.items()
        if role in names and (role != "section_plan" or Path(record["path"]).suffix.lower() == ".json")
    }
    delivery_id = delivery_id or (node.get("approval") or {}).get("delivery_id") or core.snapshot(state, nid)
    stage = STAGES[node["round"]]
    unit = next((u for u in state["units"] if u["id"] == node.get("unit")), None)
    title = stage["title"] + (f"：{unit['title']}" if unit else "")
    view = review_render.render(node, delivery_id, records, title=title, decision=stage["human_review"])
    conventions = rows.get("venue_conventions")
    if conventions:
        head, _, rest = view.partition("\n\n")
        view = head + "\n\n" + conventions_table(load(core.file_path(work, conventions["path"]))) + rest
    return with_cards(state, work, view, records.get("mainline_options"))


def with_cards(state, work, view, mainlines):
    """Insert the decision cards (#91) above the author choices table."""
    section = decision_cards.render(mainlines, convention_values(state, work)) if (
        mainlines and state.get("craft_contract") == "2") else ""
    if not section:
        return view
    head, marker, rest = view.partition("\n## Author choices")
    return head + "\n" + section + marker + rest if marker else view + "\n" + section


def conventions_table(record):
    """Plain-language table of the derived writing conventions, shown above the R03 view."""
    lines = ["## 写作惯例（按目标期刊或会议推出）", "", "| 惯例 | 取值 | 依据 |", "| --- | --- | --- |"]
    labels = {"official": "官方要求", "exemplars": "范文多数", "archetype": "同类型起点值", "default": "默认"}
    names = {k: v.get("label", k) for k, v in venue_conventions.load_config()["keys"].items()}
    for key, row in record["conventions"].items():
        basis = labels.get(row["basis"], row["basis"])
        if row.get("counts"):
            basis += "（" + ", ".join(f"{k} {v}" for k, v in row["counts"].items()) + "）"
        lines.append(f"| {names.get(key, key)} | {row['value']} | {basis} |")
    return "\n".join(lines) + "\n\n"
