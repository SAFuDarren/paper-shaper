"""Check exact wording and the boundaries of a bounded source edit."""

import hashlib
import re
from difflib import SequenceMatcher

import workflow_state as core


def locate(lines, marker):
    hits = [index for index, line in enumerate(lines) if line.rstrip("\r\n") == marker]
    if len(hits) != 1:
        raise ValueError(f"target marker must occur exactly once: {marker!r} ({len(hits)} matches)")
    return hits[0]


def changes(old, new, ranges=()):
    edits, failures = [], []
    for op, first, last, new_first, new_last in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        entry = {"operation": op, "before": [first + 1, last] if first < last else [],
                 "after": [new_first + 1, new_last] if new_first < new_last else []}
        if op == "insert":
            entry["insert_after_old_line"] = first
        edits.append(entry)
        if ranges and not any(lo <= first <= last <= hi for lo, hi in ranges):
            failures.append({"outside_allowed_lines": entry})
    return edits, failures


def literals(text, require, forbid):
    return ([{"missing_text": value} for value in require if value not in text]
            + [{"unexpected_text": value} for value in forbid if value in text])


def check_files(work, args):
    baseline, revised = [core.file_path(work, path) for path in (args.before, args.after)]
    if baseline == revised:
        raise ValueError("check-edit needs distinct baseline and revised files")
    old = baseline.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    after = revised.read_text(encoding="utf-8-sig")
    allowed = []
    for span in args.lines:
        match = re.fullmatch(r"([1-9][0-9]*):([1-9][0-9]*)", span)
        if not match:
            raise ValueError("--lines must be a 1-based FIRST:LAST range in the before file")
        first, last = map(int, match.groups())
        if not first <= last <= len(old):
            raise ValueError("--lines is outside the before file")
        allowed.append((first - 1, last))
    edits, failures = changes(old, after.splitlines(keepends=True), allowed)
    failures += literals(after, args.require_text, args.forbid_text)
    if args.target_begin is not None or args.target_end is not None:
        result = scoped(baseline, revised, {"begin": args.target_begin, "end": args.target_end,
                                           "require": args.target_require_text,
                                           "forbid": args.target_forbid_text}, None)
        failures += result["failures"]
    elif args.target_require_text or args.target_forbid_text:
        raise ValueError("target wording requires both target markers")
    return {"record_check": "FAIL" if failures else "PASS", "changes": edits, "failures": failures}


def scoped(baseline, revised, spec, expected):
    before_bytes, after_bytes = baseline.read_bytes(), revised.read_bytes()
    old, new = [value.decode("utf-8-sig").splitlines(keepends=True) for value in (before_bytes, after_bytes)]
    before_hash = hashlib.sha256(before_bytes).hexdigest()
    after_hash = hashlib.sha256(after_bytes).hexdigest()
    if expected is not None and before_hash != expected:
        raise ValueError("bounded edit baseline is stale")
    begin, end = spec["begin"], spec["end"]
    if not all(core.nonempty(marker) and len(marker.splitlines()) == 1 for marker in (begin, end)) or begin == end:
        raise ValueError("bounded edit needs distinct single-line begin/end markers")
    lo, hi = locate(old, begin), locate(old, end)
    new_lo, new_hi = locate(new, begin), locate(new, end)
    if lo >= hi or new_lo >= new_hi:
        raise ValueError("bounded edit markers are in the wrong order")
    edits, _ = changes(old, new)
    failures = []
    if old[:lo + 1] != new[:new_lo + 1] or old[hi:] != new[new_hi:]:
        failures.append({"edit_outside_target": edits})
    for field in ("require", "forbid"):
        if not isinstance(spec.get(field, []), list) or not all(core.nonempty(v) for v in spec.get(field, [])):
            raise ValueError("bounded edit wording must be a list of nonblank literals")
    target = [new_lo + 1, new_hi + 1]
    failures.extend({**failure, "target_markers_at_lines": target}
                    for failure in literals("".join(new[new_lo + 1:new_hi]), spec.get("require", []),
                                            spec.get("forbid", [])))
    return {"baseline_sha256": before_hash, "artifact_sha256": after_hash,
            "target_markers_at_lines": target, "changes": edits, "failures": failures}


def approved_baseline(state, work, spec):
    node = next((row for row in state["nodes"] if row["id"] == spec["node"]), None)
    if node is None:
        raise ValueError("unknown approved baseline node")
    revisions = [node] + [event.get("previous", {}) for event in reversed(node["history"])]
    for revision in revisions:
        if revision.get("status") != "approved" or not revision.get("approval"):
            continue
        for artifact in revision["artifacts"]:
            if artifact["role"] == spec["role"] and artifact["sha256"] == spec["sha256"]:
                path = core.file_path(work, artifact["path"])
                if not path.is_file() or core.digest(path) != spec["sha256"]:
                    raise ValueError("bounded edit baseline is missing or stale")
                return path
    raise ValueError("bounded edit baseline does not match an approved artifact")
