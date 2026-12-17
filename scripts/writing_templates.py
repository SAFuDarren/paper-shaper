"""Generation templates from references/writing-craft.md, adapted to the resolved venue conventions (#93).

A template line that starts with ``[key=value]`` applies only when that convention resolves to that value, and
``{slot}`` placeholders are filled from the convention effects or config/writing-templates.json. Standard library only.
"""
import json
from pathlib import Path
import re

import planning_tasks
import editorial
import venue_conventions

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "writing-templates.json"
VARIANT_RE = re.compile(r"^(\s*-\s*)\[([a-z_]+)=([a-z_]+)\]\s*")
SLOT_RE = re.compile(r"\{([a-z_]+)\}")
TEMPLATE_PREFIX = "- Template:"


def load_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))


def slots(values, config=None):
    """Numbers the templates cite: convention targets and thresholds, then the template config."""
    effects = venue_conventions.effects(values)
    return {**(config or load_config()).get("slots", {}), **effects["thresholds"], **effects["targets"]}


def adapt(text, values, config=None):
    """Keep the lines that match the resolved conventions and fill numeric slots."""
    fill = slots(values, config)
    lines = []
    for line in text.splitlines():
        match = VARIANT_RE.match(line)
        if match:
            if values.get(match.group(2)) != match.group(3):
                continue
            line = match.group(1) + line[match.end():]
        lines.append(SLOT_RE.sub(lambda m: str(fill[m.group(1)]) if m.group(1) in fill else m.group(0), line))
    return "\n".join(lines)


def compact(text):
    """The template lines alone, for size-budgeted packets."""
    return " ".join(line.strip()[len(TEMPLATE_PREFIX):].strip()
                    for line in text.splitlines() if line.strip().startswith(TEMPLATE_PREFIX))


def _texts(ids, config):
    by_id = planning_tasks.read_principles([ROOT / config["reference"]])
    missing = [pid for pid in ids if not by_id.get(pid)]
    if missing:
        raise ValueError("missing template sections in " + config["reference"] + ": " + ", ".join(missing))
    return {pid: by_id[pid] for pid in ids}


def plan_view(values, config=None, *, kinds=(), section=None, sections=()):
    """Full adapted templates for a general, single-section or paired request."""
    config = config or load_config()
    if sections and section is None:
        selected = list(dict.fromkeys(key for unit in sections for key in editorial.template_ids((), kinds, unit)))
    else:
        selected = editorial.template_ids(config["templates"], kinds, section)
    texts = _texts(selected, config)
    return [{"id": pid, "text": adapt(texts[pid], values, config)} for pid in selected]


def stage_ids(stage, unit=None, config=None):
    """Template IDs for a stage: those the unit's id or title calls for first, then the stage's own."""
    config = config or load_config()
    base = list(config.get("stages", {}).get(stage, []))
    section = editorial.unit_section(unit) if stage == "R07" else None
    if section == "intro":
        # Keep the established intro/abstract handoff, without unrelated proof templates.
        base = ["craft-template-paragraph"]
    elif section:
        return editorial.template_ids(base, (), section)
    if not base:
        return []
    label = " ".join(str(unit.get(k) or "") for k in ("id", "title")) if isinstance(unit, dict) else ""
    ids = []
    for row in config.get("units", []):
        if label.strip() and re.search(row["match"], label, re.I):
            ids += row["stages"].get(stage, [])
    return list(dict.fromkeys(ids + base))


def packet_view(stage, unit, values, config=None):
    """Compact adapted templates for an R06/R07 packet, or None for other stages."""
    config = config or load_config()
    ids = stage_ids(stage, unit, config)
    if not ids:
        return None
    texts = _texts(ids, config)
    return {"templates": {pid.replace("craft-template-", ""): compact(adapt(texts[pid], values, config))
                          for pid in ids},
            "checks": config["packet_checks"]}


def attach(result, view, max_chars, measure, config=None):
    """Add templates in priority order while the packet stays within MAX_CHARS, then the check summary if it fits.

    Templates left out are named with where to read them in full.
    """
    hint = (config or load_config())["omitted_hint"]
    kept, omitted = {}, []
    result["writing_templates"] = block = {"templates": kept}

    def size():
        if omitted:
            block["omitted"] = f"{', '.join(omitted)} ({hint})"
        return measure()

    for key, text in view["templates"].items():
        kept[key] = text
        if size() > max_chars:
            del kept[key]
            omitted.append(key)
    while kept and size() > max_chars:
        omitted.insert(0, kept.popitem()[0])
    if not kept:
        # Keep the pointer to the full templates when it fits; drop the block only when even that overflows.
        del block["templates"]
        if size() > max_chars:
            del result["writing_templates"]
            measure()
        return
    block["checks"] = view["checks"]
    if measure() > max_chars:
        del block["checks"]
        measure()
