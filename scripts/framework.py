#!/usr/bin/env python3
"""Deterministic paper-workflow controller. No model/API/network execution."""
import argparse
from contextlib import contextmanager
import copy
import hashlib
from datetime import datetime, timezone
import json
import os
import platform
from pathlib import Path
import re
import shutil
import sys
import tempfile
import uuid

import workflow_state as core
import value_focus
import provider_files
import edit_scope
import manuscript_audit
import latex_review
import rebuttal_audit
import planning_records
import planning_tasks
import artifact_templates
import review_render
import ladder_scan
import wording_lint
import selfcheck
import revise_draft
import next_steps
import prepare as draft_prepare
import cadence

ROOT = Path(__file__).resolve().parents[1]
CONFIG_ERROR = None
try:
    STAGES = json.loads((ROOT / "config/stages.json").read_text(encoding="utf-8-sig"))
    CAPS = json.loads((ROOT / "config/capabilities.json").read_text(encoding="utf-8-sig"))
    if (not isinstance(STAGES, dict) or not isinstance(CAPS, dict)
            or any(not isinstance(STAGES.get(f"R{i:02d}"), dict) for i in range(1, 9))):
        raise ValueError("invalid stage/capability configuration")
except (OSError, ValueError) as exc:
    CONFIG_ERROR = "incomplete or invalid skill installation; restore the complete config directory: " + str(exc)
    STAGES, CAPS = {}, {}
MUTATIONS = {"start", "attach", "detach", "retire-input", "submit", "review", "reopen", "authorize", "bind"}
NEXT_STEP_COMMANDS = {"init", "status", "packet", "start", "validate", "submit", "review", "authorize", "reopen"}


class WorkflowError(ValueError):
    pass


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".workflow-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def locked(work):
    path = work / ".workflow.lock"
    try:
        handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise WorkflowError("workflow is locked; check the owner process before removing a stale lock") from None
    try:
        os.write(handle, str(os.getpid()).encode())
        os.close(handle)
        yield
    finally:
        path.unlink(missing_ok=True)


VOICE_SENSITIVE_UNITS = {"abstract", "intro", "introduction", "leads", "section_leads"}


def effective_author_voice(state):
    return state.get("author_voice") or "bounded_ai_draft"


def unit_default_method(unit, author_voice):
    uid = (unit.get("id") or "").lower()
    if (uid in VOICE_SENSITIVE_UNITS
            or unit.get("role") in {"abstract", "introduction", "lead"}
            or unit.get("voice_sensitive") is True):
        return author_voice
    return "bounded_ai_draft"


def propose_preferences_from_quote(quote, message_ref):
    """Distill candidate author_preferences rules from a revision reply."""
    rules = []
    if not core.nonempty(quote):
        return rules
    idx = 0
    for m in re.finditer(r"(?:never\s+(?:write|use)|avoid|don't\s+use|do\s+not\s+use)\s+['\"]([^'\"]{2,80})['\"]", quote, re.I):
        idx += 1
        phrase = m.group(1).strip()
        rules.append({
            "id": f"pref_{hashlib.sha256((message_ref + phrase).encode('utf-8')).hexdigest()[:8]}",
            "category": "banned_phrase",
            "rule": f"Avoid phrase '{phrase}'",
            "pattern": phrase,
            "message_ref": message_ref,
            "confirmed": False,
        })
    for m in re.finditer(r"(?:不要用|避免使用|禁止使用)[“\"'「]([^”\"'」]{2,60})[”\"'」]", quote):
        idx += 1
        phrase = m.group(1).strip()
        rules.append({
            "id": f"pref_{hashlib.sha256((message_ref + phrase).encode('utf-8')).hexdigest()[:8]}",
            "category": "banned_phrase",
            "rule": f"避免使用「{phrase}」",
            "pattern": phrase,
            "message_ref": message_ref,
            "confirmed": False,
        })
    for m in re.finditer(r"use\s+['\"]([^'\"]{2,60})['\"]\s+instead\s+of\s+['\"]([^'\"]{2,60})['\"]", quote, re.I):
        prefer, avoid = m.group(1).strip(), m.group(2).strip()
        rules.append({
            "id": f"pref_{hashlib.sha256((message_ref + prefer + avoid).encode('utf-8')).hexdigest()[:8]}",
            "category": "terminology",
            "rule": f"Use '{prefer}' instead of '{avoid}'",
            "prefer": prefer,
            "avoid": [avoid],
            "message_ref": message_ref,
            "confirmed": False,
        })
    return rules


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


def event(state, kind, node=None, **details):
    state["events"].append({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            "event": kind, "node": node, **details})


def nodes(state):
    return {n["id"]: n for n in state["nodes"]}


FRONTMATTER_UNITS = {"abstract", "intro", "introduction"}


def check_ladder_order(state, units):
    """Order R07 writing units with body units before intro/abstract on ladder v2 unless overridden."""
    ids = [u["id"] for u in units]
    if state.get("ladder_contract") == "2" and not state.get("intro_order_reason"):
        body = [uid for uid in ids if uid.lower() not in FRONTMATTER_UNITS]
        front = [uid for uid in ids if uid.lower() in FRONTMATTER_UNITS]
        return body + front
    return ids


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


def node_decision(state, nid):
    """The author's recorded choices, or the assumed basis while the node awaits checkpoint review."""
    node = nodes(state).get(nid)
    if not node:
        return None
    if node["status"] == "approved" and node.get("decision_summary"):
        return json.loads(node["decision_summary"])
    if cadence.compact(state) and node["status"] == "awaiting_review":
        return cadence.basis_choice(node)
    return None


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


def get_node(state, nid, create=False):
    if nid in nodes(state):
        return nodes(state)[nid]
    r, _, unit = nid.partition(":")
    node = core.new_node(r, unit or None)
    if r == "R08":
        node["depends_on"] = ["R07:" + u["id"] for u in state["units"]]
    if create:
        state["nodes"].append(node)
    return node


def decision_keys(state, stage):
    return [k for k in STAGES[stage]["decision_keys"]
            if k != "value_focus" or state.get("value_contract") == "1"]


def choice_schema(choices, stage, state):
    if not isinstance(choices, list):
        raise WorkflowError("choices must be a list")
    keys = set()
    for row in choices:
        if not isinstance(row, dict) or not core.nonempty(row.get("id")) or row["id"] in keys:
            raise WorkflowError("choice IDs must be unique")
        keys.add(row["id"])
        options = row.get("options")
        if not core.nonempty(row.get("prompt")) or not isinstance(options, list) or not options:
            raise WorkflowError("each choice needs a prompt and concrete options")
        option_ids = [o.get("id") for o in options if isinstance(o, dict)]
        if len(option_ids) != len(options) or any(not core.nonempty(i) for i in option_ids) or len(set(option_ids)) != len(option_ids):
            raise WorkflowError("option IDs must be unique nonempty strings")
        if any(not core.nonempty(o.get("label")) for o in options):
            raise WorkflowError("options need human-readable labels")
    missing = set(decision_keys(state, stage)) - keys
    if missing:
        raise WorkflowError("missing human decision fields: " + ", ".join(sorted(missing)))


def required_outputs(state, stage, *, frozen=False):
    roles = [r for r in STAGES[stage]["outputs"]
             if r != "value_analysis" or state.get("value_contract") == "1"]
    # Older frozen deliveries remain readable. All new R04 deliveries use the full stage contract.
    if frozen and stage == "R04":
        roles.remove("strengthening_plan")
    if state.get("research_contract") == "1" and stage == "R02":
        roles += ["source_inventory", "research_map"]
    return roles


def value_choices(choices, work, artifacts):
    path = next(core.file_path(work, a["path"]) for a in artifacts if a["role"] == "value_analysis")
    cards = load(path)["options"]
    choice = next(c for c in choices if c["id"] == "value_focus")
    if (choice.get("multiple") is not True or
            {o["id"]: o["label"] for o in choice["options"]} != {c["id"]: c["label"] for c in cards}):
        raise WorkflowError("value_focus choices must match value cards and allow explicit combinations")


def author_focus(state, work):
    node = nodes(state)["R02"]
    if state.get("value_contract") != "1" or node["status"] != "approved":
        return None
    decision = json.loads(node["decision_summary"])["value_focus"]
    artifact = next(a for a in node["artifacts"] if a["role"] == "value_analysis")
    cards = {c["id"]: c for c in load(core.file_path(work, artifact["path"]))["options"]}
    focus = {"selected": [{k: cards[i][k] for k in ["id", "label", "claim_ids", "advance", "scope_costs"]}
                          for i in decision["selected"]],
             "reason": decision.get("reason"),
             "review": {"node": "R02", "message_ref": node["approval"]["message_ref"],
                        "snapshot_sha256": node["approval"]["snapshot_sha256"],
                        "value_analysis": artifact["path"]}}
    focus["sha256"] = core.packed(focus)
    return focus


def readiness_summary(paths):
    if "readiness_checklist" not in paths:
        return {}
    return {"readiness_summary": planning_records.readiness_checklist(
        load(paths["readiness_checklist"]), core.digest(paths["manuscript"]))}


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
            planning_records.mock_review(load(paths["mock_review"]), load(research), research_sha)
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
                planning_records.strengthening(strength, mapped, core.digest(research), focus["sha256"])
        if require_plan or any("paper_plan" in row for row in data["options"]):
            venue_ref = next((a["path"] for a in nodes(state)["R03"]["artifacts"] if a["role"] == "venue_review"),
                             None)
            venue = load(core.file_path(work, venue_ref)) if venue_ref else None
            comparison_record = previous.get("prior_comparisons")
            prior = load(comparison_record) if comparison_record else None
            planning_records.paper_plans(data, mapped, venue, strength, prior, require_assessment=require_plan)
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


def skill_roots(extra=(), project_root=None):
    paths = [Path(p).expanduser().resolve() for p in extra]
    if project_root is not None:
        base = Path(project_root).expanduser().resolve()
        paths += [base / ".agents/skills", base / ".codex/skills", base / ".claude/skills"]
    home = Path.home()
    codex = Path(os.environ.get("CODEX_HOME", str(home / ".codex")))
    paths += [codex / "skills", home / ".agents/skills", home / ".claude/skills"]
    paths += sorted((codex / "plugins/cache").glob("*/*/*/skills"), reverse=True)
    paths += sorted((home / ".gemini/config/plugins").glob("*/skills"), reverse=True)
    return list(dict.fromkeys(paths))


def discover(capability, extra=(), project_root=None):
    config = CAPS.get(capability, {"candidates": [], "description": "custom capability"})
    found = []
    roots = skill_roots(extra, project_root=project_root)
    candidate_names = set(config.get("candidates", []))
    for name in config.get("candidates", []):
        entries = [root / name / "SKILL.md" for root in roots
                   if (root / name / "SKILL.md").is_file()]
        entry = entries[0] if entries else None
        found.append({"name": name, "available": entry is not None,
                      "entry": str(entry) if entry else None,
                      "entries": [str(p) for p in entries],
                      "discovery_status": "found" if entry else "not_found_in_searched_roots",
                      "bytes": entry.stat().st_size if entry else None})
    others = {}
    for root in roots:
        if not root.is_dir():
            continue
        for entry in sorted(root.glob("*/SKILL.md")):
            name = entry.parent.name
            if name in candidate_names or name == "paper-shaper" or name in others or not entry.is_file():
                continue
            others[name] = {"name": name, "entry": str(entry), "bytes": entry.stat().st_size}
    return {"capability": capability, "description": config.get("description", ""), "candidates": found,
            "other_installed_skills": list(others.values()),
            "searched_roots": [str(p) for p in roots],
            "note": "installed copies, not a claim about which version the host has activated"}


def resolve_discovered_skill(name, extra=(), project_root=None):
    if not core.nonempty(name) or "/" in name or "\\" in name or name in {".", ".."}:
        raise WorkflowError("invalid discovered skill name: " + str(name))
    matches = [root / name / "SKILL.md" for root in skill_roots(extra, project_root=project_root)
               if (root / name / "SKILL.md").is_file()]
    unique = list(dict.fromkeys(p.resolve() for p in matches))
    if not unique:
        raise WorkflowError("discovered skill not found: " + name)
    if len(unique) > 1:
        raise WorkflowError("multiple installed copies found for " + name + "; pass --entry explicitly")
    return unique[0]


def discover_for_task(task, extra=(), project_root=None):
    rows = []
    for cap in planning_tasks.TASK_CAPABILITIES.get(task, ()):
        found = discover(cap, extra, project_root=project_root)
        matched = [{"name": c["name"], "entry": c["entry"], "bytes": c["bytes"]}
                   for c in found["candidates"] if c["available"]]
        rows.append({"capability": cap, "description": found["description"], "matched": matched})
    return rows


def active_caps(state, stage):
    return list(dict.fromkeys(STAGES[stage]["capabilities"] +
                state["extensions"]["extra_capabilities"].get(stage, [])))


def provider(state, capability):
    binding = state["extensions"]["bindings"].get(capability)
    if not binding:
        return {"capability": capability, "binding": None,
                "instruction": "use available tools directly, or discover and bind one provider; no automatic installation"}
    entry = provider_files.location(state, capability, binding)
    available = entry.is_file()
    if binding["required"] and not available:
        raise WorkflowError("required skill unavailable: " + capability)
    problems = provider_files.differences(entry, binding) if available else []
    result = {"capability": capability, **binding, "entry": str(entry), "available": available,
              "changed_since_binding": bool(problems),
            "entry_chars": len(entry.read_text(encoding="utf-8")) if available else None,
            "instruction": ("read this provider only when needed; return current-task outputs, never approve or run another pipeline"
                            if available else "optional provider unavailable; use available tools directly for this task")}
    result["coverage"] = "entry_and_declared_resources" if binding.get("resources") else "entry_only"
    if problems:
        result["provider_differences"] = problems
    return result


def providers_for(state, node):
    if node["status"] == "working" and node["provider_context"]:
        rows = copy.deepcopy(node["provider_context"])
        for row in rows:
            if row.get("entry"):
                if row.get("available") is False and not row.get("required"):
                    # Absence was frozen at start; a later installation is not activated.
                    continue
                entry = provider_files.location(state, row["capability"], row)
                problems = provider_files.differences(entry, row)
                if problems:
                    raise WorkflowError("provider changed during task; reopen this node and rebind: " + "; ".join(problems))
                row["entry"] = str(entry)
                row.setdefault("coverage", "entry_and_declared_resources" if row.get("resources") else "entry_only")
        return rows
    return [provider(state, c) for c in active_caps(state, node["round"])]


def delivery_refs(node):
    return [{"role": a["role"], "path": a["path"]}
            for a in node.get("artifacts", []) if a["role"] != "result_record"]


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


def packet(state, work, max_chars=None, request=None):
    status = route(state, work)
    if status["record_check"] != "PASS":
        raise WorkflowError("; ".join(status["errors"]))
    if status.get("current") is None or status["action"] != "work_current_node":
        return status
    node = get_node(state, status["current"])
    max_chars = node.get("packet_budget", 8000) if max_chars is None else max_chars
    stage = node["round"]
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
    ladder = STAGES[stage].get("ladder_guidance")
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
    if stage in {"R02", "R04"}:
        contract["research_records"] = "Read references/research-records.md only for this task; use scripts/research_map.py. New workflows require versioned source/claim/relationship records; existing workflows keep their recorded contract."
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
        result = {"node": node["id"], "unit": next((u for u in state["units"] if u["id"] == node["unit"]), None),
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
        for _ in range(8):
            length = len(json.dumps(result, ensure_ascii=False, indent=2))
            if length == result["chars"]:
                return length
            result["chars"] = length
        return len(json.dumps(result, ensure_ascii=False, indent=2))
    for item in optional:
        result["materials"].append(item)
        if size() > max_chars:
            result["materials"].pop()
            result["omitted_optional_materials"].append({"id": item["id"], "reason": "budget; not loaded"})
    if size() > max_chars:
        raise WorkflowError("required packet exceeds budget; re-attach the same material-id with fewer lines, detach its excerpt, or explicitly change --max-chars. Base-contract overflow requires a revised task/summary; automatic splitting is not implemented. No truncation")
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
                    retelling=None, severity="medium"):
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
                             visual_checks=visual_checks, retelling=retelling, severity=args.severity)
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
    report = build_selfcheck(state, work, node, work, tex)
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


def select(choices, given):
    result = {}
    if not isinstance(given, dict):
        raise WorkflowError("selection-file must contain a decision-to-option object")
    if set(given) - {c["id"] for c in choices}:
        raise WorkflowError("selection contains unknown decision keys")
    for choice in choices:
        valid = {o["id"] for o in choice["options"]}
        if choice["id"] == "value_focus":
            focus = given.get("value_focus")
            selected = focus.get("selected") if isinstance(focus, dict) else None
            reason = focus.get("reason") if isinstance(focus, dict) else None
            if (not isinstance(selected, list) or not selected or any(not isinstance(i, str) for i in selected)
                    or len(selected) != len(set(selected)) or set(selected) - valid
                    or (reason is not None and (not core.nonempty(reason) or len(reason) > 600))):
                raise WorkflowError("explicit author value_focus selection required, including for one recommended option")
            result["value_focus"] = {"selected": selected, "reason": reason}
            continue
        value = given.get(choice["id"])
        if value is None and len(valid) == 1:
            value = next(iter(valid))
        values = value if isinstance(value, list) else [value]
        if (not values or len(values) != len(set(values)) or any(not isinstance(v, str) or v not in valid for v in values)
                or (isinstance(value, list) and not choice.get("multiple", False))):
            raise WorkflowError("explicit valid human selection required: " + choice["id"])
        result[choice["id"]] = value
    return result


def plans_from(path, choices):
    data = load(path)
    valid = {o["id"] for c in choices if c["id"] == "architecture" for o in c["options"]}
    if not isinstance(data, dict) or set(data.get("plans", {})) != valid:
        raise WorkflowError("unit_plan.plans must match architecture option IDs")
    for plan in data["plans"].values():
        if plan.get("order") not in {"all_plans_first", "section_cycle"}:
            raise WorkflowError("unit_plan needs an explicit valid processing order")
        units = plan.get("units")
        if not isinstance(units, list) or not units:
            raise WorkflowError("unit_plan needs a nonempty unit list")
        ids = [u.get("id") for u in units if isinstance(u, dict)]
        if (len(ids) != len(units) or len(ids) != len(set(ids)) or
                any(not isinstance(i, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", i) for i in ids)
                or any(not u.get("title") for u in units)):
            raise WorkflowError("unit IDs/titles must be valid and unique")
        for u in units:
            if u.get("message") is not None and not core.nonempty(u["message"]):
                raise WorkflowError("unit message must be non-empty when supplied")
            if u.get("length_budget") is not None:
                lb = u["length_budget"]
                if not ((type(lb) in {int, float} and lb > 0) or (isinstance(lb, dict) and lb)):
                    raise WorkflowError("unit length_budget must be a positive number or non-empty object")
        if plan.get("whiteboard") is not None:
            planning_records.whiteboard(plan["whiteboard"])
        if plan.get("attention_budget") is not None:
            planning_records.attention_budget(plan["attention_budget"], unit_ids=set(ids))
    return data["plans"]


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


def audit_manuscript(state, work, args):
    if args.spec and args.entry:
        raise WorkflowError("use either --spec or --entry, not both")
    if args.max_pages is not None and not args.build_log:
        raise WorkflowError("--max-pages requires --build-log")
    if not args.spec:
        if not args.existing or not args.entry:
            raise WorkflowError("audit requires --spec, or --existing with --entry for mechanical checks")
        if args.previous or (args.render_md and not args.ladder):
            raise WorkflowError("--previous requires --spec; --render-md requires --spec or --ladder")
        if not (args.hygiene or args.double_blind or args.notation or args.build_log or args.ladder or args.wording):
            raise WorkflowError("--entry requires at least one check flag (--hygiene, --double-blind, --notation, --build-log, --ladder, or --wording)")
        if not work.is_dir():
            raise WorkflowError("draft needs an existing source directory")
        entry = args.entry
        if Path(entry).suffix.lower() != ".tex":
            raise WorkflowError("draft entry must be a LaTeX file")
        files = manuscript_audit.Files(work)
        entry_sha = files.fingerprint(entry)
        if entry_sha is None:
            raise WorkflowError("draft entry is missing: " + entry)
        report = {
            "version": "1",
            "mode": "mechanical_only",
            "draft": {"entry": entry, "files": {entry: entry_sha}},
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
                notation_ledger=ledger, all_findings=args.all_findings, files=files,
            )
        if args.wording:
            terms_data = load(args.terms) if args.terms else None
            report["wording"] = wording_lint.lint(
                work, [entry], terms=terms_data, notation_ledger=ledger, files=files,
            )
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
        report = manuscript_audit.existing(work, spec, inventory, mapped)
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
    files = None
    ledger = None
    tex_paths = []
    if args.hygiene or args.double_blind or args.notation or args.ladder or args.wording:
        files = manuscript_audit.Files(scan_root)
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
            notation_ledger=ledger, all_findings=args.all_findings, files=files,
        )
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
        report["wording"] = wording_lint.lint(
            scan_root, tex_paths, terms=terms_data, notation_ledger=ledger,
            author_preferences=prefs_data, workflow_ids=wf_ids, files=files,
        )
    if args.previous:
        manuscript_audit.compare(report, load(args.previous))
    return report


def archived_receipt_errors(state, work):
    seen = set()
    for node in [*state["nodes"], *state.get("retired_nodes", [])]:
        historical = [event.get("previous", {}) for event in node["history"]]
        for record in [node, *historical]:
            # Current validated artifacts are already checked by the normal controller.
            if record is node and node in state["nodes"] and node["status"] in {"approved", "awaiting_review"}:
                continue
            for artifact in record.get("artifacts", []):
                relative = artifact["path"]
                identity = relative, artifact["sha256"]
                if identity in seen:
                    continue
                seen.add(identity)
                try:
                    path = core.file_path(work, relative)
                    matches = path.is_file() and core.digest(path) == artifact["sha256"]
                except (OSError, ValueError):
                    matches = False
                if not matches:
                    yield node["id"] + ": missing/changed archived receipt: " + relative


def relocation(state, work, args):
    candidate = copy.deepcopy(state)
    root = args.project_root.expanduser().resolve()
    candidate["project_root"] = str(root)
    errors, warnings = [], []
    if not root.is_dir():
        errors.append("new project root is not a directory")
    bindings = candidate["extensions"]["bindings"]
    replacements = {}
    for specification in args.provider:
        name, separator, path = specification.partition("=")
        if not separator or not path or name not in bindings or name in replacements:
            errors.append("provider override needs a unique existing CAPABILITY=PATH")
            continue
        replacements[name] = Path(path).expanduser().resolve()
    locations = candidate["extensions"].setdefault("provider_locations", {})
    in_use = [(row["capability"], row) for node in candidate["nodes"] if node["status"] == "working"
              for row in node["provider_context"] if row.get("entry") and row.get("available")]
    for name, record in [*bindings.items(), *in_use]:
        entry = replacements.get(name, provider_files.location(candidate, name, record))
        if not entry.is_file() and not record["required"] and name not in replacements:
            if (name, record) not in in_use:
                warnings.append("optional provider unavailable: " + name)
                continue
        differences = provider_files.differences(entry, record)
        errors.extend(name + ": " + problem for problem in differences)
        if not differences and name in replacements:
            locations.setdefault(name, {})[record["entry"]] = str(entry)
    for node in candidate["nodes"]:
        if node["status"] == "stale":
            continue
        for item in node["inputs"]:
            try:
                path = core.file_path(root, item["path"])
                matches = path.is_file() and core.digest(path) == item["sha256"]
            except (OSError, ValueError):
                matches = False
            if not matches:
                errors.append(node["id"] + ": missing/changed input: " + item["path"])
    errors.extend(checks(candidate, work))
    errors.extend(archived_receipt_errors(candidate, work))
    errors = list(dict.fromkeys(errors))
    if args.apply and errors:
        raise WorkflowError("; ".join(errors))
    if args.apply and candidate != state:
        previous_root = state["project_root"]
        state.update(candidate)
        event(state, "relocated", previous_root=previous_root, project_root=str(root))
    return {"record_check": "FAIL" if errors else "PASS", "project_root": str(root),
            "applied": args.apply, "errors": errors, "warnings": sorted(set(warnings)),
            "action": "restore matching inputs or reopen affected work" if errors else "resume through status or packet"}


def mutate(state, work, args):
    command = args.command
    if command == "relocate":
        return relocation(state, work, args)
    if command == "reopen":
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
    ensure(state, work)
    if command in {"review", "authorize"} and any(not core.nonempty(v) for v in [args.message_ref, args.quote]):
        raise WorkflowError("human review/authority needs a nonblank message reference and quotation")
    if command == "review" and cadence.compact(state) and pending_reviews(state):
        return review_checkpoint(state, work, args)
    if command == "bind":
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
    if command == "authorize":
        if author_focus(state, work) is None:
            raise WorkflowError("author value focus must be confirmed before writing authorization")
        if not args.message_ref.strip() or not args.quote.strip():
            raise WorkflowError("writing authority requires a real message reference and quotation")
        declared_ids = {u["id"] for u in state["units"]}
        if nodes(state)["R05"]["status"] != "approved" or (args.unit != "all" and args.unit not in declared_ids):
            raise WorkflowError("writing authority needs an approved architecture and declared unit (or 'all')")
        if any(n["status"] == "awaiting_review" for n in state["nodes"]):
            raise WorkflowError("finish current human review before changing execution mode")
        if getattr(args, "author_voice", None):
            state["author_voice"] = args.author_voice
        state["mode"] = "guided_writing"
        if state["writing_authority"] is None:
            state["writing_authority"] = {}
        if args.unit == "all":
            authorized = {}
            voice = effective_author_voice(state)
            for unit_obj in state["units"]:
                uid = unit_obj["id"]
                chosen_method = unit_default_method(unit_obj, voice)
                if args.method and uid.lower() not in VOICE_SENSITIVE_UNITS and unit_obj.get("role") not in {"abstract", "introduction", "lead"}:
                    chosen_method = args.method
                state["writing_authority"][uid] = {
                    "message_ref": args.message_ref, "user_quote": args.quote,
                    "scope": "all", "method": chosen_method,
                }
                get_node(state, "R07:" + uid, create=True)
                authorized[uid] = chosen_method
            event(state, "writing_authority", "R07:all", message_ref=args.message_ref, units=list(authorized))
            return {"authorized_units": authorized, "scope": "all", "author_voice": voice, "automatic_execution": False}
        unit_obj = next(u for u in state["units"] if u["id"] == args.unit)
        chosen_method = args.method or unit_default_method(unit_obj, effective_author_voice(state))
        state["writing_authority"][args.unit] = {"message_ref": args.message_ref, "user_quote": args.quote,
                                                "scope": args.unit, "method": chosen_method}
        get_node(state, "R07:" + args.unit, create=True)
        event(state, "writing_authority", "R07:" + args.unit, message_ref=args.message_ref)
        return {"authorized_unit": args.unit, "method": chosen_method,
                "return_to_author": chosen_method == "author_drafts", "automatic_execution": False}
    nid = next_id(state)
    if nid is None:
        raise WorkflowError("workflow is complete for the current mode; no automatic drafting")
    if get_node(state, nid)["round"] in {"R04", "R05", "R06", "R07", "R08"} and author_focus(state, work) is None:
        raise WorkflowError("confirm author value focus before mainline planning; reopen R02 --adopt-value-focus")
    node = get_node(state, nid, create=True)
    if nid.startswith("R07:") and node["unit"] not in (state.get("writing_authority") or {}):
        raise WorkflowError("this unit needs explicit writing authority")
    if command == "start" and getattr(args, "prepare", False) and node["status"] == "working":
        return {"started": nid, "already_started": True, "prepare": prepare_drafts(state, work, nid)}
    if command == "start":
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
        node["provider_context"], node["packet_budget"] = current_providers, args.max_chars
        node["status"] = "working"
        task = packet(state, work, args.max_chars)
        event(state, "start", nid, packet_sha256=core.packed(task), packet_chars=task.get("chars"))
        response = {"started": nid, "revision": node["revision"], "packet_chars": task.get("chars")}
        if getattr(args, "emit_packet", False):
            response["packet"] = task
        if getattr(args, "emit_form", False):
            response["form"] = form(state, work)
        if getattr(args, "prepare", False):
            response["prepare"] = prepare_drafts(state, work, nid)
        return response
    if command == "attach":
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
    if command == "detach":
        if node["status"] not in {"not_started", "working", "revision_requested", "stale"}:
            raise WorkflowError("cannot change context after delivery; request revision/reopen")
        if args.material_id not in {m["id"] for m in node["context_materials"]}:
            raise WorkflowError("unknown material-id")
        node["context_materials"] = [m for m in node["context_materials"] if m["id"] != args.material_id]
        event(state, "detach_excerpt", nid, material_id=args.material_id)
        return {"detached_excerpt": args.material_id, "source_hash_retained": True}
    if command == "retire-input":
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
    if command == "submit":
        if node["status"] != "working":
            raise WorkflowError("only the current working node can submit")
        draft = load(args.result)
        if not isinstance(draft, dict) or not isinstance(draft.get("artifacts"), list):
            raise WorkflowError("result manifest must be a JSON object with an artifacts list")
        filled = fill_same_delivery_hashes(work, draft)
        generated = None
        if needs_generated_selfcheck(state, node, draft["artifacts"]):
            generated = generate_selfcheck(state, work, node, draft, args.result)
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
        if getattr(args, "render", False):
            response["review_markdown"] = render_review(state, work, nid)
        return response
    if command == "review":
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
    raise WorkflowError("unknown mutation")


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
        grant = argparse.Namespace(command="authorize", unit="all", method=None, author_voice=None,
                                   message_ref=args.message_ref, quote=args.quote)
        out["writing_authority"] = mutate(state, work, grant)
    ensure(state, work)
    out["next"] = route(state, work)
    return out


def frozen_artifacts(state, node_id):
    node = nodes(state).get(node_id)
    if not node or node["status"] not in {"approved", "awaiting_review"}:
        return {}
    return {row["role"]: row for row in node["artifacts"]}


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
    return artifact_templates.skeleton(role, hashes, author_focus(state, work), ids)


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
    if args.out:
        destination = core.file_path(work, args.out)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("x", encoding="utf-8") as stream:
            json.dump(content, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    return content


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
    return review_render.render(node, delivery_id, records, title=title, decision=stage["human_review"])


def workflow_next_steps(work, command, result, result_path=None):
    """Attach runnable next commands to a workflow response (#76)."""
    if command == "validate":
        return next_steps.for_validation(work, result, result_path)
    try:
        state = load(work / "workflow-state.json")
        return next_steps.for_route(work, route(state, work))
    except (WorkflowError, OSError, ValueError, KeyError, TypeError):
        return []


CORE_COMMANDS = {
    "plan-task": "focused principles or a light shaping discussion, without creating a workflow",
    "init": "create a work directory for the full paper workflow (--seed carries an agreed discussion)",
    "status": "where the workflow stands, with next_steps to run",
    "start": "start the current task; --prepare writes its draft folder",
    "submit": "self-check and freeze a delivery for the author; --render returns the author view",
    "review": "record the author's reply to the delivery or checkpoint shown",
    "authorize": "record the author's permission to write",
    "revise-draft": "four-pass revision of an existing LaTeX draft",
    "audit": "read-only checks of an existing draft (--existing --entry main.tex with --hygiene, --ladder, --wording)",
}


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ["init", "doctor", "status", "packet", "request", "start", "form", "validate", "template", "render", "attach", "detach", "retire-input", "submit", "review", "reopen", "authorize", "bind", "discover", "relocate", "check-edit", "audit", "audit-rebuttal", "selfcheck", "revise-draft", "help"]:
        s = sub.add_parser(name)
        s.add_argument("work", type=Path, nargs="?" if name in {"help", "doctor", "discover"} else None)
        if name == "help":
            s.add_argument("--advanced", action="store_true", help="list every command and detailed contracts")
        if name == "init":
            s.add_argument("--project-root", type=Path, default=Path.cwd())
            s.add_argument("--author-voice", choices=["bounded_ai_draft", "author_drafts", "expression_support"],
                           help="default writing method for voice-sensitive units (abstract, intro, section leads)")
            s.add_argument("--ladder-v2", action="store_true",
                           help="accepted for compatibility; the ladder contract is the default for new directories")
            s.add_argument("--legacy-v1", action="store_true",
                           help="previous contract: no ladder gates or self-check binding, strict cadence")
            s.add_argument("--seed", help="project-relative note from an agreed discussion, attached to R01")
            s.add_argument("--intro-order-reason", help="explicit author reason to write intro/abstract before body units")
            s.add_argument("--cadence", choices=list(cadence.CADENCES),
                           help="strict: one review per delivery; compact: four author checkpoints")
        if name == "start":
            s.add_argument("--max-chars", type=int, default=8000)
            s.add_argument("--edit-spec", type=Path)
            s.add_argument("--emit-packet", action="store_true")
            s.add_argument("--emit-form", action="store_true")
            s.add_argument("--prepare", action="store_true",
                           help="write drafts/<node>/ with result.json and JSON starters; never overwrites files")
        if name in {"packet", "request"}:
            s.add_argument("--max-chars", type=int, default=None)
        if name == "audit-rebuttal":
            s.add_argument("--spec", type=Path, required=True)
            s.add_argument("--existing", action="store_true", help="audit explicit hashed drafts without workflow state")
        if name == "audit":
            s.add_argument("--spec", type=Path, help="audit specification JSON (optional with --existing --entry)")
            s.add_argument("--entry", help="root-relative .tex entry for mechanical-only --existing checks without --spec")
            s.add_argument("--previous", type=Path)
            s.add_argument("--existing", action="store_true", help="treat WORK as a draft source root; no workflow state")
            s.add_argument("--hygiene", action="store_true", help="run read-only LaTeX ref/cite/draft-marker hygiene scan")
            s.add_argument("--double-blind", action="store_true", help="include double-blind anonymity leakage scan (implies --hygiene)")
            s.add_argument("--notation", help="project-relative notation ledger; implies --hygiene")
            s.add_argument("--build-log", help="project-relative log from an existing TeX build")
            s.add_argument("--max-pages", type=int, help="page limit to compare with --build-log")
            s.add_argument("--ladder", action="store_true", help="extract compression ladder and measure reader cost (advisory)")
            s.add_argument("--aux", help="project-relative .aux file from an existing TeX build for page positions")
            s.add_argument("--all-findings", action="store_true", help="return all ladder-scan findings instead of only the top N")
            s.add_argument("--wording", action="store_true", help="run read-only terminology, claim-wording, and style lint (advisory)")
            s.add_argument("--terms", type=Path, help="optional local terms JSON file for --wording")
            s.add_argument("--render-md", action="store_true", help="display a claim-versus-passage or ladder Markdown view")
        if name == "check-edit":
            s.add_argument("--before", required=True)
            s.add_argument("--after", required=True)
            for option in ("lines", "require-text", "forbid-text", "target-require-text", "target-forbid-text"):
                s.add_argument("--" + option, action="append", default=[])
            s.add_argument("--target-begin")
            s.add_argument("--target-end")
            s.add_argument("--pass", dest="revision_pass",
                           choices=["1", "2", "3", "4", "skeleton", "displays", "paragraphs", "sentences"],
                           help="verify edits stay within the named four-pass revision boundary")
        if name == "revise-draft":
            s.add_argument("--entry", required=True, help="root-relative main .tex entry file")
            s.add_argument("--aux", help="optional root-relative .aux file for page positions")
            s.add_argument("--terms", type=Path, help="optional local terms JSON for wording lint")
            s.add_argument("--passes", type=Path, help="optional JSON mapping skeleton/displays/paragraphs/sentences to pass files")
            s.add_argument("--out-dir", type=Path, help="optional directory to write revised draft and per-pass diffs")
            s.add_argument("--severity", choices=["high", "medium", "low"], default="medium")
        if name == "request":
            s.add_argument("--capability", required=True)
            s.add_argument("--goal", required=True)
            s.add_argument("--material-id", action="append", default=[])
            s.add_argument("--output-role", required=True)
            s.add_argument("--output", required=True)
            s.add_argument("--blind", action="store_true", help="omit inherited project context; include only the layer under test")
            s.add_argument("--image", action="append", default=[], help="rendered display image path to include in a blinded cold-reader request")
        if name == "selfcheck":
            s.add_argument("--node", help="target workflow node (defaults to current node)")
            s.add_argument("--draft", help="project-relative LaTeX entry to scan")
            s.add_argument("--aux", help="project-relative .aux file for page positions")
            s.add_argument("--visual-checks", type=Path, help="JSON file of visual-check record(s)")
            s.add_argument("--retelling", type=Path, help="JSON file of cold-reader retelling readings")
            s.add_argument("--severity", choices=["high", "medium", "low"], default="medium")
            s.add_argument("--out", help="WORK-relative path to write the self-check report JSON")
        if name == "attach":
            s.add_argument("--path", required=True)
            s.add_argument("--material-id", required=True)
            s.add_argument("--start", type=int)
            s.add_argument("--end", type=int)
            s.add_argument("--optional", action="store_true")
            s.add_argument("--note", default="")
        if name == "detach":
            s.add_argument("--material-id", required=True)
        if name == "retire-input":
            s.add_argument("--path", required=True)
            s.add_argument("--reason", required=True)
        if name in {"submit", "validate"}:
            s.add_argument("--result", type=Path, required=True)
        if name == "submit":
            s.add_argument("--render", action="store_true", help="include the author review Markdown in the response")
        if name == "template":
            s.add_argument("--role", choices=artifact_templates.ROLES, required=True)
            s.add_argument("--out", help="create a new WORK-relative JSON file")
        if name == "render":
            s.add_argument("--node", help="explicit frozen node, for example R04 or R08")
        if name in {"review", "authorize"}:
            s.add_argument("--message-ref", required=True)
            s.add_argument("--quote", required=True)
        if name == "review":
            s.add_argument("--decision", choices=["approve", "revise"], required=True)
            s.add_argument("--delivery-id", help="required identifier from the delivery shown to the author")
            s.add_argument("--selection-file", type=Path)
            s.add_argument("--preferences-file", type=Path, help="optional author_preferences JSON to propose or confirm")
            s.add_argument("--confirm-preferences", action="store_true", help="confirm pending/supplied author preferences")
            s.add_argument("--select", action="append", default=[], metavar="DECISION=OPTION[,OPTION]",
                           help="record the author's choice inline; repeatable")
            s.add_argument("--focus", metavar="ID[,ID]", help="R02 value focus the author explicitly chose")
            s.add_argument("--focus-reason", help="the author's stated reason for the value focus")
            s.add_argument("--prefer", action="append", default=[], metavar="RULE",
                           help="record a confirmed author preference from this reply; repeatable")
            s.add_argument("--node", help="checkpoint member to revise (default: the last one)")
            s.add_argument("--authorize-writing", action="store_true",
                           help="at the section-plan checkpoint, also record writing permission for all units")
        if name == "reopen":
            s.add_argument("--node", required=True)
            s.add_argument("--reason", required=True)
            s.add_argument("--adopt-value-focus", action="store_true")
        if name == "authorize":
            s.add_argument("--unit", required=True)
            s.add_argument("--method", choices=["author_drafts", "expression_support", "bounded_ai_draft"])
            s.add_argument("--author-voice", choices=["bounded_ai_draft", "author_drafts", "expression_support"],
                           help="update project author_voice setting for voice-sensitive units")
        if name == "bind":
            s.add_argument("--capability", required=True)
            s.add_argument("--entry", help="explicit path to the selected skill's SKILL.md")
            s.add_argument("--from-discovered", help="resolve an installed skill by folder name from searched skill roots")
            s.add_argument("--root", action="append", default=[], help="extra skill search root for --from-discovered")
            s.add_argument("--resource", action="append", default=[], help="relative provider file to freeze")
            s.add_argument("--hint", default="only the current task; no full pipeline or approval authority")
            s.add_argument("--stage", choices=[r for r in STAGES if re.fullmatch(r"R\d\d", r)])
            s.add_argument("--required", action="store_true")
        if name == "relocate":
            s.add_argument("--project-root", type=Path, required=True)
            s.add_argument("--provider", action="append", default=[], help="repoint CAPABILITY=PATH")
            s.add_argument("--apply", action="store_true")
        if name == "discover":
            s.add_argument("--capability")
            s.add_argument("--root", action="append", default=[])
            s.add_argument("--stateless", action="store_true", help="discover installed skills without a workflow directory")
            s.add_argument("--project-root", type=Path, help="optional project root to include with --stateless")
    scoped = sub.add_parser("plan-task", help="select focused principles or a stateless shaping contract")
    scoped.add_argument("--task", choices=planning_tasks.TASKS, required=True)
    scoped.add_argument("--goal", required=True)
    scoped.add_argument("--contribution", choices=planning_tasks.CONTRIBUTIONS, action="append", default=[])
    scoped.add_argument("--domain", action="append", default=[], metavar="DOMAIN",
                        help="repeatable evidence lens: " + ", ".join(planning_tasks.DOMAINS))
    scoped.add_argument("--venue-type", action="append", default=[], metavar="TYPE",
                        help="repeatable for venue or shaping: " + ", ".join(planning_tasks.VENUE_TYPES))
    scoped.add_argument("--discover-skills", action="store_true",
                        help="attach lightweight pointers to installed specialist skills matching this task")
    scoped.add_argument("--skill-root", action="append", default=[],
                        help="extra skill search root when --discover-skills is set")
    scoped.add_argument("--project-root", type=Path,
                        help="optional project root to scan when --discover-skills is set")
    return p


def main():
    core.configure_stdio()
    args = parser().parse_args()
    try:
        if sys.version_info < (3, 9) and args.command != "doctor":
            raise WorkflowError("Python 3.9 or newer is required; run doctor with the intended interpreter")
        if args.command == "doctor":
            result = doctor(args.work.expanduser().resolve() if args.work else None)
        elif args.command == "help" and not args.advanced:
            result = {"core_commands": CORE_COMMANDS,
                      "start_here": "Run status WORK (or init WORK --project-root PROJECT) and follow next_steps; "
                                    "each step is a runnable command with only the author's reply or your file paths left to fill.",
                      "more": "help --advanced lists every command and the detailed contracts"}
        elif args.command == "help":
            result = {"commands": ["init", "doctor", "status", "packet", "request", "start", "form", "validate", "template", "render", "attach", "detach", "retire-input", "submit", "review", "reopen", "authorize", "bind", "discover", "relocate", "check-edit", "audit", "audit-rebuttal", "selfcheck", "revise-draft", "plan-task"],
                      "next_steps": "init, status, start, validate, submit, review, authorize and reopen (and packet when it returns a status) return next_steps: runnable commands in order; replace only the listed placeholders with the author's actual reply or your file paths",
                      "result_contract": "form emits the current result schema; artifacts are work-relative; inputs are project-relative",
                      "preflight_validation": "validate WORK --result RESULT_JSON checks a candidate delivery without changing workflow state, fills null research_map_sha256/manuscript_sha256 from sibling draft artifacts, aggregates errors, and emits comparison_review_hashes for R02 prior_comparisons. submit runs the same preflight, generates and binds selfcheck_report when required, and --render adds the author view",
                      "artifact_templates": "start WORK --prepare writes drafts/<node>/result.json and every JSON starter with frozen hashes filled; to_fill lists what remains. template WORK --role ROLE [--out PATH] writes one starter",
                      "render_review": "render WORK [--node NODE] writes decision-first Markdown from frozen artifacts to stdout without altering state",
                      "review": "supply --delivery-id captured when showing that delivery; record the actual human reply; name choices with --select DECISION=OPTION and the R02 value focus with --focus ID[,ID] [--focus-reason TEXT] (or --selection-file); --prefer RULE records a confirmed preference; --preferences-file/--confirm-preferences capture reusable author preferences",
                      "planning_scope": "init [--author-voice ...] [--seed NOTE] runs full planning with the ladder contract and compact cadence by default; --legacy-v1 keeps the previous contract and strict cadence, --cadence overrides the cadence. At R04 every option needs five assessments and a strengthening_plan. plan-task --task TASK --goal TEXT selects focused principles (including xray and revise). Task shaping returns a four-step contract. These calls do not create workflow state.",
                      "cadence": "init --cadence compact groups author reviews into four checkpoints (R01-R02, R03-R05, every R06, every R07 with R08). Inside a checkpoint the agent continues on deliveries whose decisions have one option or one marked recommended:true; review --delivery-id <checkpoint id> records one reply for all, with --select NODE.DECISION=OPTION, --node to revise one member, and --authorize-writing at the section-plan checkpoint. A choice that differs from the recommendation makes later deliveries stale. strict keeps one review per delivery",
                      "value_focus": "R02 explicit author selection precedes mainlines; author_focus carries selected content/reason/version to later packets and requests; old workdirs reopen R02 --adopt-value-focus",
                      "packet_recovery": "same-ID attach with fewer lines; detach excerpt while retaining source hash; retire-input --path OLD --reason TEXT after reopening to explicitly retire a moved/deleted input, then attach its replacement. No automatic task splitting.",
                      "architecture_changes": "reopening R05 or an earlier dependency retires writing nodes and revokes old unit writing authority; authorize --unit all|UNIT [--author-voice ...] authorizes after the new architecture is approved",
                      "provider_versions": "bind before task; --resource pins each selected provider file; changed versions require reopen/rebind",
                      "manuscript_audit": "audit --existing WORK --entry main.tex [--hygiene] [--ladder [--aux FILE] [--all-findings]] [--wording [--terms FILE]] or --spec SPEC [--previous]",
                      "selfcheck_and_revise_draft": "selfcheck WORK [--draft FILE] [--retelling FILE] [--visual-checks FILE] runs layer checks and binds report_sha256; revise-draft SOURCE_ROOT --entry main.tex [--passes FILE] runs the four-pass revision flow verified by check-edit --pass skeleton|displays|paragraphs|sentences",
                      "rebuttal_audit": "audit-rebuttal WORK --spec SPEC uses exact R08 deliveries; --existing uses pinned source-root drafts",
                      "relocation": "copy records and project files, run relocate --project-root NEW [--provider CAPABILITY=PATH], then add --apply after PASS",
                      "capability_request": "request --capability CAP --goal TEXT --material-id ID --output-role supporting_note --output notes/result.json [--blind] [--image PATH]; emits a small handoff, never executes a model/skill or approves",
                      "unit_plan": {"plans": {"architecture_option_id": {"units": [{"id": "intro", "title": "Introduction"}], "order": "all_plans_first"}}},
                      "limits": "record validation is not human authentication or scientific validation; packet budget cannot clear host context"}
        elif args.command == "plan-task":
            result = planning_tasks.packet(
                ROOT / "references", args.task, args.goal, args.contribution,
                domains=args.domain, venue_types=args.venue_type)
            if args.discover_skills:
                if CONFIG_ERROR:
                    raise WorkflowError(CONFIG_ERROR)
                proj = args.project_root.expanduser().resolve() if args.project_root else None
                result["recommended_capabilities"] = discover_for_task(args.task, args.skill_root, project_root=proj)
                result["skill_routing_note"] = "pointers only; external skills are never loaded or auto-executed"
        elif args.command == "discover" and args.stateless:
            if CONFIG_ERROR:
                raise WorkflowError(CONFIG_ERROR)
            proj = args.project_root.expanduser().resolve() if args.project_root else None
            capabilities = ([args.capability] if args.capability
                            else [k for k, v in CAPS.items() if isinstance(v, dict)])
            result = {"mode": "stateless",
                      "capabilities": [discover(c, args.root, project_root=proj) for c in capabilities],
                      "executed": False}
        else:
            if CONFIG_ERROR:
                raise WorkflowError(CONFIG_ERROR)
            if args.work is None:
                raise WorkflowError(args.command + " requires a WORK directory (or --stateless for discover)")
            work = args.work.expanduser().resolve()
            if args.command == "init":
                result = init(work, args.project_root.expanduser().resolve(),
                              author_voice=args.author_voice, ladder_v2=args.ladder_v2,
                              intro_order_reason=args.intro_order_reason, review_cadence=args.cadence,
                              legacy_v1=args.legacy_v1, seed=args.seed)
            elif args.command == "revise-draft":
                terms_data = load(args.terms) if args.terms else None
                passes_spec = load(args.passes) if args.passes else None
                result = revise_draft.run_revise_draft(
                    work, args.entry, aux_path=args.aux, terms=terms_data,
                    passes_spec=passes_spec, out_dir=args.out_dir, severity_threshold=args.severity,
                )
            elif args.command == "audit" and args.existing:
                result = audit_manuscript(None, work, args)
            elif args.command == "audit-rebuttal" and args.existing:
                result = rebuttal_audit.audit_existing(work, load(args.spec))
            elif args.command == "template":
                state_file = work / "workflow-state.json"
                result = template_artifact(load(state_file) if state_file.exists() else None, work, args)
            elif args.command == "check-edit":
                result = edit_scope.check_files(work, args)
            elif args.command in MUTATIONS or (args.command == "relocate" and args.apply):
                with locked(work):
                    state = load(work / "workflow-state.json")
                    result = mutate(state, work, args)
                    if args.command not in {"reopen", "relocate"}:
                        ensure(state, work)
                    write(work / "workflow-state.json", state)
            else:
                state = load(work / "workflow-state.json")
                if args.command == "relocate":
                    result = relocation(state, work, args)
                elif args.command == "audit-rebuttal":
                    result = rebuttal_audit.audit(state, work, load(args.spec))
                elif args.command == "audit":
                    result = audit_manuscript(state, work, args)
                elif args.command == "selfcheck":
                    result = run_selfcheck_cmd(state, work, args)
                elif args.command == "status":
                    result = route(state, work)
                elif args.command == "packet":
                    result = packet(state, work, args.max_chars)
                elif args.command == "request":
                    result = packet(state, work, args.max_chars, request={
                        "capability": args.capability, "goal": args.goal, "materials": args.material_id,
                        "role": args.output_role, "output": args.output,
                        "blind": args.blind, "images": args.image})
                elif args.command == "form":
                    result = form(state, work)
                elif args.command == "validate":
                    result = validate_result(state, work, args.result)
                elif args.command == "render":
                    print(render_review(state, work, args.node), end="")
                    return 0
                elif args.command == "discover":
                    ensure(state, work)
                    nid = next_id(state)
                    capabilities = [args.capability] if args.capability else (
                        active_caps(state, get_node(state, nid)["round"]) if nid else [])
                    result = {"capabilities": [discover(c, args.root, project_root=state["project_root"])
                                               for c in capabilities], "executed": False}
        # A task packet is size-budgeted ("chars"), so its guidance comes from status instead.
        if (args.command in NEXT_STEP_COMMANDS and isinstance(result, dict) and "chars" not in result
                and "next_steps" not in result and "error" not in result):
            result["next_steps"] = workflow_next_steps(work, args.command, result, getattr(args, "result", None))
        if args.command == "audit" and args.render_md:
            if args.spec:
                print(review_render.render_audit(result), end="")
                if "ladder" in result:
                    print("\n" + ladder_scan.render_markdown(result["ladder"]), end="")
            else:
                print(ladder_scan.render_markdown(result["ladder"]), end="")
            return 0
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get("record_check") == "FAIL" or result.get("ok") is False else 0
    except (OSError, ValueError, KeyError, TypeError, RecursionError, StopIteration) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
