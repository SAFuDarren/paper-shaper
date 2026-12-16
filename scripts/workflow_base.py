"""Configuration, record IO and small state helpers shared by every workflow module."""
from contextlib import contextmanager
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
import workflow_state as core
import planning_records
import cadence
import venue_conventions
import decision_cards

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
    data = load(paths["readiness_checklist"])
    raw = paths["manuscript"].read_bytes()
    return {"readiness_summary": planning_records.readiness_checklist(
        data, hashlib.sha256(raw).hexdigest(), manuscript=raw.decode("utf-8-sig"))}


def delivery_refs(node):
    return [{"role": a["role"], "path": a["path"]}
            for a in node.get("artifacts", []) if a["role"] != "result_record"]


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
        if value is None:
            value = decision_cards.default_option(choice)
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


def frozen_artifacts(state, node_id):
    node = nodes(state).get(node_id)
    if not node or node["status"] not in {"approved", "awaiting_review"}:
        return {}
    return {row["role"]: row for row in node["artifacts"]}


def workflow_conventions(state, work):
    """The frozen R03 venue_conventions record, or None for directories that have none (#90)."""
    row = frozen_artifacts(state, "R03").get("venue_conventions")
    return load(core.file_path(work, row["path"])) if row else None


def convention_values(state, work, override=None):
    """Resolved convention values: an explicit record wins, then the frozen R03 record, then defaults."""
    return venue_conventions.resolve(override if override is not None else workflow_conventions(state, work))
