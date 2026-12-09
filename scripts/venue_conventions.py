"""Resolve contested writing conventions from the target venue (#90).

Official requirements decide first, then the majority of full-text exemplars, then an archetype starting value,
then the documented default. The agent records observations; this module derives every value and its basis.
Standard library only.
"""
from collections import Counter
import json
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "venue-conventions.json"


def load_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))


def check_values(values, label, config=None):
    """Reject unknown keys or values in an observation or a requirement mapping."""
    keys = (config or load_config())["keys"]
    if not isinstance(values, dict):
        raise ValueError(label + " must map convention keys to values")
    for key, value in values.items():
        if key not in keys:
            raise ValueError(f"{label}: unknown convention key {key!r}; choose from {', '.join(sorted(keys))}")
        if value not in keys[key]["values"]:
            raise ValueError(f"{label}: {key} must be one of {', '.join(keys[key]['values'])}")


def official_requirements(venue_review):
    """Convention values set by current official sources of the selected venue profile."""
    found = {}
    if not isinstance(venue_review, dict):
        return found
    selected = venue_review.get("selected_profile")
    for profile in venue_review.get("profiles") or []:
        if selected and profile.get("id") != selected:
            continue
        for source in profile.get("sources") or []:
            if source.get("kind") == "official" and source.get("status") == "current" and source.get("sets"):
                for key, value in source["sets"].items():
                    found.setdefault(key, []).append((value, source["id"]))
    return found


def exemplar_observations(exemplar_ladder):
    """Observed values per key from full-text exemplars only."""
    seen = {}
    for row in (exemplar_ladder or {}).get("exemplars") or []:
        if row.get("access") != "full_text":
            continue
        for key, value in (row.get("observations") or {}).items():
            seen.setdefault(key, []).append((value, row["id"]))
    return seen


def derive(exemplar_ladder=None, venue_review=None, archetypes=(), config=None):
    """Derive the conventions record; raises ValueError on conflicting official requirements."""
    config = config or load_config()
    official = official_requirements(venue_review)
    observed = exemplar_observations(exemplar_ladder)
    archetype_values = {}
    for name in archetypes or ():
        archetype_values.update(config.get("archetypes", {}).get(name, {}))
    record = {"version": "1", "conventions": {}}
    for key, spec in config["keys"].items():
        if key in official:
            values = {value for value, _ in official[key]}
            if len(values) > 1:
                raise ValueError(f"official sources disagree on {key}: {', '.join(sorted(values))}; resolve in R03")
            record["conventions"][key] = {"value": values.pop(), "basis": "official",
                                          "source_ids": sorted({sid for _, sid in official[key]})}
            continue
        if key in observed:
            counts = Counter(value for value, _ in observed[key])
            ranked = counts.most_common()
            entry = {"counts": dict(sorted(counts.items())),
                     "exemplar_ids": sorted({eid for _, eid in observed[key]})}
            if len(ranked) == 1 or ranked[0][1] > ranked[1][1]:
                record["conventions"][key] = {"value": ranked[0][0], "basis": "exemplars", **entry}
                continue
            entry["reason"] = "exemplars are tied; " + spec["reason"]
            record["conventions"][key] = {"value": archetype_values.get(key, spec["default"]),
                                          "basis": "archetype" if key in archetype_values else "default", **entry}
            continue
        if key in archetype_values:
            record["conventions"][key] = {"value": archetype_values[key], "basis": "archetype",
                                          "archetypes": list(archetypes)}
            continue
        record["conventions"][key] = {"value": spec["default"], "basis": "default", "reason": spec["reason"]}
    return record


def validate(record, config=None):
    config = config or load_config()
    if not isinstance(record, dict) or record.get("version") != "1" or not isinstance(record.get("conventions"), dict):
        raise ValueError("venue_conventions needs version 1 and a conventions object")
    values = {}
    for key, row in record["conventions"].items():
        if not isinstance(row, dict) or row.get("basis") not in config["resolution"]:
            raise ValueError(f"venue_conventions.{key} needs a value and a basis among {', '.join(config['resolution'])}")
        values[key] = row.get("value")
    check_values(values, "venue_conventions", config)


def resolve(record=None, config=None):
    """Plain key -> value mapping, filling defaults for keys the record lacks."""
    config = config or load_config()
    values = {key: spec["default"] for key, spec in config["keys"].items()}
    for key, row in ((record or {}).get("conventions") or {}).items():
        if key in values and isinstance(row, dict):
            values[key] = row.get("value", values[key])
    return values


def effects(values, config=None):
    """Thresholds, suppressed check IDs and writing targets implied by resolved values."""
    config = config or load_config()
    out = {"thresholds": {}, "suppress": [], "targets": {}}
    for key, value in values.items():
        rule = config.get("effects", {}).get(key, {}).get(value, {})
        out["thresholds"].update(rule.get("thresholds", {}))
        out["suppress"].extend(rule.get("suppress", []))
        out["targets"].update(rule.get("targets", {}))
    return out


def apply(findings, values, config=None):
    """Drop findings that the resolved conventions switch off."""
    suppressed = set(effects(values, config)["suppress"])
    return [f for f in findings if f.get("check_id") not in suppressed]


def packet_view(record=None, config=None):
    """Compact view for packets: only values that differ from the defaults, their basis, and writing targets."""
    config = config or load_config()
    values = resolve(record, config)
    rows = (record or {}).get("conventions") or {}
    changed = {k: v for k, v in values.items() if v != config["keys"][k]["default"]}
    return {"values": changed, "basis": {k: rows.get(k, {}).get("basis", "default") for k in changed},
            "targets": effects(values, config)["targets"], "other_keys": "defaults in config/venue-conventions.json"}


def apply_to_report(report, values, config=None):
    """Filter a lint or scan report by the resolved conventions and keep its counts consistent."""
    if not isinstance(report, dict) or not isinstance(report.get("findings"), list):
        return report
    suppressed = set(effects(values, config)["suppress"])
    kept = [f for f in report["findings"] if f.get("check_id") not in suppressed]
    dropped = Counter(f["check_id"] for f in report["findings"] if f.get("check_id") in suppressed)
    report["findings"] = kept
    if "total_findings" in report:
        report["total_findings"] = len(kept)
    if "counts_by_check" in report:
        report["counts_by_check"] = dict(Counter(f["check_id"] for f in kept))
    if "counts_by_severity" in report:
        report["counts_by_severity"] = dict(Counter(f["severity"] for f in kept))
    if dropped:
        report["suppressed_by_conventions"] = dict(dropped)
    return report
