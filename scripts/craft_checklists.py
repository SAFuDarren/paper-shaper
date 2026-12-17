"""Short "write it this way" checklists for packets and revision passes (#95).

Each checklist line is generated from a numbered rule in the principle sections of references/writing-craft.md,
references/reader-model.md, references/evaluation-methods.md, or references/editorial-practice.md.
Curated editorial rules remain whole, while older craft items use their title and first clause. The
resolved venue conventions for the layer come first. Lists, caps and the principle order per stage or pass
live in config/craft-checklists.json.
"""
import json
from pathlib import Path
import re

import planning_tasks
import editorial
import venue_conventions
import writing_templates

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "craft-checklists.json"
REFERENCES = (
    ROOT / "references" / "reader-model.md",
    ROOT / "references" / "editorial-practice.md",
    ROOT / "references" / "writing-craft.md",
    ROOT / "references" / "evaluation-methods.md",
)
# A rule is a numbered or unnumbered line that opens with a bold title, then a colon and its imperative.
RULE = re.compile(r"^(?:\d+\.\s+)?\*\*(.+?)\*\*\s*[：:]\s*(.+)$", re.M)
TITLE_ONLY = re.compile(r"^\*\*(.+?)\*\*\s*$", re.M)
TEMPLATE = re.compile(r"^- Template:\s*(.+)$", re.M)
FIRST_CLAUSE = re.compile(r"^(.+?)(?:[；。]|(?<=[.;])\s|$)")
ENGLISH_GLOSS = re.compile(r"（[^（）]*[A-Za-z][^（）]*）$")
MAX_LINE = 80


def load_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))


def principles():
    return planning_tasks.read_principles(list(REFERENCES))


def line(title, text):
    clause = FIRST_CLAUSE.match(text.strip()).group(1).strip()
    out = f"{ENGLISH_GLOSS.sub('', title.strip())}：{clause}"
    return out if len(out) <= MAX_LINE else out[:MAX_LINE - 1] + "…"


def rule_lines(principle_id, blocks=None, values=None):
    """Imperative checklist lines for one principle; raises ValueError when it has none.

    Conditional template lines and numeric slots are resolved for VALUES first, as the packets show them.
    """
    body = (blocks or principles()).get(principle_id)
    if body is None:
        raise ValueError(f"unknown principle {principle_id!r} in config/craft-checklists.json")
    body = writing_templates.adapt(body, values or venue_conventions.resolve(None))
    if principle_id.startswith("edit-"):
        return planning_tasks.editorial_rule_lines(body)
    lines = [line(title, rest) for title, rest in RULE.findall(body)]
    title, template = TITLE_ONLY.search(body), TEMPLATE.search(body)
    if not lines and title and template:
        lines = [line(title.group(1), template.group(1))]
    if not lines:
        raise ValueError(f"principle {principle_id!r} has no numbered rule with a bold title and an imperative clause")
    return lines


def convention_line(keys, values, config=None):
    if not keys:
        return None
    conv = venue_conventions.load_config()
    targets = venue_conventions.effects(values)["targets"]
    parts = [f"{conv['keys'][k].get('label', k)} {values[k]}" for k in keys if k in values]
    if "paragraph_lines" in keys and targets.get("paragraph_target_lines"):
        parts.append(f"段落目标 {targets['paragraph_target_lines']} 行")
    return "本稿惯例：" + "；".join(parts)


def build(spec, values, config, blocks):
    cap = int(config["cap"])
    items = []
    head = convention_line(spec.get("conventions") or [], values, config)
    if head:
        items.append(head)
    preferred, per_principle = [], []
    for pid in spec["principles"]:
        rules = rule_lines(pid, blocks, values)
        count = spec.get("priority", {}).get(pid, 0)
        preferred.extend(rules[:count])
        per_principle.append(rules[count:])
    # Keep the configured priority rules, then use round-robin for the remaining space.
    pool = preferred + [rules[i] for i in range(max(map(len, per_principle)))
                        for rules in per_principle if i < len(rules)]
    room = cap - len(items)
    items.extend(pool[:room])
    view = {"items": items, "principles": list(spec["principles"])}
    if len(pool) > room:
        view["more"] = reference_hint(spec["principles"], config, len(pool) - room)
    return view


def for_stage(stage, values=None, config=None, blocks=None, *, section=None):
    """Checklist for a workflow stage, or None when the stage has none."""
    config = config or load_config()
    spec = config["stages"].get(stage)
    if not spec:
        return None
    if stage == "R07" and section:
        checks = ["edit-" + key for key in editorial.SECTIONS[section].checks]
        keep = [key for key in spec["principles"] if not key.startswith("edit-")
                and (section == "proof" or key != "craft-template-theorem")]
        spec = {**spec, "principles": checks + keep}
    return build(spec, values or venue_conventions.resolve(None), config, blocks or principles())


def for_passes(values=None, config=None, blocks=None):
    """One checklist per revision pass, keyed by pass name."""
    config = config or load_config()
    blocks = blocks or principles()
    values = values or venue_conventions.resolve(None)
    return {name: build(spec, values, config, blocks) for name, spec in config["passes"].items()}


def reference_hint(ids, config, count=None):
    sources = config["more_hint"]
    if any(pid.startswith("edit-") for pid in ids):
        sources += ", references/editorial-practice.md"
    return (f"{count} more rules; " if count is not None else "") + sources


def reserve(result, view):
    """Keep the applicable rule IDs and recovery reference even when no inline items fit."""
    result["craft_checklist"] = {
        "items": [],
        "principles": view["principles"],
        "more": reference_hint(view["principles"], load_config()),
    }


def fill(result, view, max_chars, measure):
    """Fill the reserved checklist space with as many applicable items as fit."""
    brief = result["craft_checklist"]
    result["craft_checklist"] = view
    if measure() <= max_chars:
        return
    result["craft_checklist"] = brief
    for item in view["items"]:
        brief["items"].append(item)
        if measure() > max_chars:
            brief["items"].pop()
            break
    measure()
