"""External capability discovery, provider pinning and project relocation."""
import copy
import os
from pathlib import Path
import workflow_state as core
import provider_files
import planning_tasks
from workflow_base import CAPS, STAGES, WorkflowError, event
from workflow_records import checks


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
