"""Write a stage's draft folder with everything the controller already knows (#77).

The controller supplies the result skeleton and template contents; this module only lays
out files. It never overwrites an existing file and never creates stub files for free-text
roles, so an unwritten artifact still fails submission.
"""

import json
from pathlib import Path


def draft_dir(nid):
    return Path("drafts") / nid.replace(":", "_")


def result_path(nid):
    return (draft_dir(nid) / "result.json").as_posix()


def text_suffix(role):
    return ".tex" if role in {"text_or_feedback", "manuscript"} else ".md"


def null_fields(value, prefix=""):
    """Dotted paths of every null value the caller still has to supply."""
    if value is None:
        return [prefix or "."]
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in null_fields(v, f"{prefix}.{k}" if prefix else k)]
    if isinstance(value, list):
        return [p for i, v in enumerate(value) for p in null_fields(v, f"{prefix}[{i}]")]
    return []


def write_new(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(content, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def prepare(work, nid, result_skeleton, templates):
    """Lay out drafts/<node>/ and report what remains.

    ``templates`` maps each required role to its JSON starter, or to ``None`` when the role is
    free text or needs a generator the agent must run first.
    """
    work = Path(work)
    folder = draft_dir(nid)
    result = json.loads(json.dumps(result_skeleton))
    created, existing, to_fill = [], [], []
    for artifact in result["artifacts"]:
        role = artifact["role"]
        content = templates.get(role)
        rel = folder / (role + (".json" if content is not None else text_suffix(role)))
        artifact["path"] = rel.as_posix()
        target = work / rel
        if content is None:
            if target.exists():
                existing.append(rel.as_posix())
            to_fill.append({"path": rel.as_posix(), "role": role, "action": "write this artifact"})
            continue
        if target.exists():
            existing.append(rel.as_posix())
            content = json.loads(target.read_text(encoding="utf-8-sig"))
        else:
            write_new(target, content)
            created.append(rel.as_posix())
        missing = null_fields(content)
        if missing:
            to_fill.append({"path": rel.as_posix(), "role": role, "fields": missing})
    manifest = work / folder / "result.json"
    if manifest.exists():
        existing.append(result_path(nid))
    else:
        write_new(manifest, result)
        created.append(result_path(nid))
    to_fill.append({"path": result_path(nid), "role": "result",
                    "fields": ["summary", "choices[].prompt", "choices[].options", "self_check"]})
    return {"draft_folder": folder.as_posix(), "result": result_path(nid),
            "created": created, "existing": existing, "to_fill": to_fill}
