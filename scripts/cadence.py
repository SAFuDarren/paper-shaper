"""Review cadence: group author decisions into checkpoints (#79).

Under ``cadence: compact`` the agent works through a checkpoint without stopping. A node may
start while an earlier member of its checkpoint awaits review, if every decision of that
member has a single option or one option marked ``recommended``; the node records that
choice as its ``provisional_basis``. The author then reviews the whole checkpoint once.
Work directories without a recorded cadence are ``strict``: one review per node.

Pure helpers only; the controller owns state changes.
"""

import json
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1] / "config" / "stages.json"
DEFAULT_GROUPS = (("R01", "R02"), ("R03", "R04", "R05"), ("R06",), ("R07", "R08"))
CADENCES = ("strict", "compact")


def load_groups():
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
        groups = data["cadence"]["compact"]["checkpoints"]
        rounds = [tuple(g["rounds"]) for g in groups]
        if sorted(r for g in rounds for r in g) != [f"R{i:02d}" for i in range(1, 9)]:
            raise ValueError("compact checkpoints must cover R01-R08 exactly once")
        return tuple(rounds), tuple(g.get("title", "") for g in groups)
    except (OSError, ValueError, KeyError, TypeError):
        return DEFAULT_GROUPS, ("", "", "", "")


GROUPS, TITLES = load_groups()


def compact(state):
    return isinstance(state, dict) and state.get("cadence") == "compact"


def group_index(node_id):
    round_id = node_id.split(":", 1)[0]
    for index, rounds in enumerate(GROUPS):
        if round_id in rounds:
            return index
    raise ValueError("unknown round: " + node_id)


def same_group(state, first, second):
    return compact(state) and group_index(first) == group_index(second)


def basis_choice(node):
    """The option each decision of NODE would take without the author: single or recommended.

    Returns None when any decision has several options and no single recommendation, or when
    the decision is the author's value focus, which is never assumed.
    """
    basis = {}
    for choice in node.get("choices") or []:
        options = choice.get("options") or []
        if choice.get("id") == "value_focus":
            return None
        if len(options) == 1:
            basis[choice["id"]] = options[0]["id"]
            continue
        recommended = [o["id"] for o in options if o.get("recommended") is True]
        if len(recommended) != 1:
            return None
        basis[choice["id"]] = recommended[0]
    return basis


def open_group_ok(state, active_nodes):
    """Several active nodes are allowed only inside one open checkpoint under compact cadence."""
    if not compact(state) or not active_nodes:
        return False
    try:
        if len({group_index(n["id"]) for n in active_nodes}) != 1:
            return False
    except ValueError:
        return False
    return sum(n.get("status") != "awaiting_review" for n in active_nodes) <= 1


def provisional_dependency_ok(state, node, dependency):
    """A node in progress may rest on a same-checkpoint dependency that awaits review."""
    return (compact(state) and node.get("status") != "approved"
            and dependency.get("status") == "awaiting_review"
            and group_index(node["id"]) == group_index(dependency["id"])
            and dependency["id"] in (node.get("provisional_basis") or {}))


def diverges(basis, chosen):
    """True when the author's choices differ from the basis a later node was built on."""
    return any(chosen.get(key) != value for key, value in (basis or {}).items())


def title(index):
    return TITLES[index] if 0 <= index < len(TITLES) else ""
