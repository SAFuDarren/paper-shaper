"""Locate and verify the declared local files behind a skill binding."""

from pathlib import Path, PurePosixPath

import workflow_state as core


def location(state, capability, record):
    entry = record["entry"]
    locations = state["extensions"].get("provider_locations", {}).get(capability, {})
    return Path(locations.get(entry, entry))


def pin(entry, names):
    records = []
    seen = {entry.resolve()}
    for name in names:
        relative = PurePosixPath(name)
        if (not relative.parts or relative.is_absolute() or ".." in relative.parts
                or "\\" in name or ":" in name or relative.as_posix() != name):
            raise ValueError("provider resource needs a canonical relative path: " + name)
        path = core.file_path(entry.parent, name)
        if path in seen or not path.is_file():
            raise ValueError("missing or duplicate provider resource: " + name)
        seen.add(path)
        records.append({"path": name, "sha256": core.digest(path)})
    return records


def differences(entry, record):
    problems = []
    if not entry.is_file() or core.digest(entry) != record["sha256"]:
        problems.append("missing/changed provider entry: " + str(entry))
    for resource in record.get("resources", []):
        name = resource["path"]
        try:
            path = core.file_path(entry.parent, name)
            if not path.is_file() or core.digest(path) != resource["sha256"]:
                problems.append("missing/changed provider resource: " + name)
        except (OSError, ValueError) as error:
            problems.append("provider resource " + name + ": " + str(error))
    return problems
