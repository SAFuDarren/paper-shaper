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


PASS_ALIASES = {
    "1": "skeleton", "skeleton": "skeleton",
    "2": "displays", "displays": "displays",
    "3": "paragraphs", "paragraphs": "paragraphs",
    "4": "sentences", "sentences": "sentences",
}
SECTION_HDR_RE = re.compile(r"\\(?:section|subsection|subsubsection)\*?(?:\[[^\]]*\])?\s*\{[^{}]*\}")
FLOAT_ENV_RE = re.compile(r"\\(?:begin|end)\{(?:figure\*?|table\*?|tabular\*?|tabularx)\}")


def _structural_signature(text):
    sections = SECTION_HDR_RE.findall(text)
    floats = FLOAT_ENV_RE.findall(text)
    paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    return {"sections": sections, "floats": floats, "paragraph_count": len(paras)}


def check_pass(old_text, new_text, pass_name):
    """Verify a revision pass respects the four-pass ladder boundaries (#61)."""
    canonical = PASS_ALIASES.get(str(pass_name).strip().lower())
    if canonical is None:
        raise ValueError("unknown revision pass: " + str(pass_name))
    before_sig = _structural_signature(old_text)
    after_sig = _structural_signature(new_text)
    failures = []
    if canonical == "displays":
        if before_sig["sections"] != after_sig["sections"]:
            failures.append({
                "pass_scope_violation": "displays",
                "reason": "Pass 2 (displays) must not add, remove, or rename section headings; use pass 1 (skeleton).",
            })
    elif canonical == "paragraphs":
        if before_sig["sections"] != after_sig["sections"]:
            failures.append({
                "pass_scope_violation": "paragraphs",
                "reason": "Pass 3 (paragraphs) must not alter section headings; use pass 1 (skeleton).",
            })
        if before_sig["floats"] != after_sig["floats"]:
            failures.append({
                "pass_scope_violation": "paragraphs",
                "reason": "Pass 3 (paragraphs) must not add or remove floats/tables; use pass 2 (displays).",
            })
    elif canonical == "sentences":
        if before_sig["sections"] != after_sig["sections"]:
            failures.append({
                "pass_scope_violation": "sentences",
                "reason": "Pass 4 (sentences) cannot fix section structure; fix structural defects in pass 1 (skeleton).",
            })
        if before_sig["floats"] != after_sig["floats"]:
            failures.append({
                "pass_scope_violation": "sentences",
                "reason": "Pass 4 (sentences) cannot add/remove floats or tables; fix display defects in pass 2 (displays).",
            })
        if before_sig["paragraph_count"] != after_sig["paragraph_count"]:
            failures.append({
                "pass_scope_violation": "sentences",
                "reason": "Pass 4 (sentences) cannot split or merge paragraphs; fix paragraph budgets in pass 3 (paragraphs).",
            })
    return {"pass": canonical, "failures": failures, "before": before_sig, "after": after_sig}


def dependency_pair(item, side):
    pairs = item if isinstance(item, dict) else {"before": item, "after": item}
    if pairs.keys() != {"before", "after"}:
        raise ValueError("reworded dependencies need before and after pairs")
    for pair in pairs.values():
        if (not isinstance(pair, list) or len(pair) != 2 or not all(core.nonempty(x) for x in pair)
                or pair[0] == pair[1]):
            raise ValueError("a dependency needs two distinct fragments in prerequisite, use order")
    return pairs[side]


def dependency_order(text, prerequisite, use):
    """Compare literal positions, including two fragments on the same line."""
    a, b = text.find(prerequisite), text.find(use)
    if a < 0 or b < 0 or a != text.rfind(prerequisite) or b != text.rfind(use):
        return "unverified"
    if a + len(prerequisite) <= b:
        return "in_order"
    if b + len(use) <= a:
        return "reversed"
    return "unverified"


def inspect_text(text, path, spec, side):
    from manuscript_audit import without_comments

    if path.suffix.lower() == ".tex":
        text = "\n".join(without_comments(line) for line in text.splitlines())
    order = [dependency_order(text, *dependency_pair(item, side)) for item in spec.get("dependencies", [])]
    missing = [i for i, phrase in enumerate(spec.get("preserve", []), 1) if phrase not in text]
    return {"order": order, "missing": missing}


def readback(old_text, baseline, after, revised, path):
    from workflow_base import load

    spec = load(path)
    if (not isinstance(spec, dict) or not spec or spec.keys() - {"dependencies", "preserve"}
            or not all(isinstance(rows, list) and rows for rows in spec.values())
            or not all(core.nonempty(x) for x in spec.get("preserve", []))):
        raise ValueError("readback needs nonempty lists of dependencies or preserve literals")
    before = inspect_text(old_text, baseline, spec, "before")
    checks = {"before": before}
    if revised:
        checks["after"] = inspect_text(after, revised, spec, "after")
    failures = []
    for side, check in checks.items():
        for index, status in enumerate(check["order"], 1):
            if status == "unverified" or (status == "reversed" and (side == "after" or not revised)):
                failures.append({"draft": side, "dependency": index, "status": status})
        if check["missing"]:
            failures.append({"draft": side, "missing_preserved_items": check["missing"]})
    return checks, failures


def check_files(work, args):
    baseline = core.file_path(work, args.before)
    revised = core.file_path(work, args.after) if args.after else None
    if baseline == revised:
        raise ValueError("check-edit needs distinct baseline and revised files")
    if not revised and (not args.readback or args.lines or args.require_text or args.forbid_text
                        or args.revision_pass or args.target_begin is not None or args.target_end is not None
                        or args.target_require_text or args.target_forbid_text):
        raise ValueError("check-edit needs --after except for a source-only --readback")
    old_text = baseline.read_text(encoding="utf-8-sig")
    after = revised.read_text(encoding="utf-8-sig") if revised else None
    out = compare_files(baseline, revised, old_text, after, args) if revised else {"failures": []}
    if args.readback:
        checks, failures = readback(old_text, baseline, after, revised, args.readback)
        out.update(readback=checks, semantic_review_status="pending")
        order = checks["before"]["order"]
        if order:
            out["source_order_action"] = ("locate_again" if "unverified" in order else
                                          "check_for_earlier_support" if "reversed" in order else "retain_order")
        out["failures"].extend(failures)
    out["record_check"] = "FAIL" if out["failures"] else "PASS"
    return out


def compare_files(baseline, revised, old_text, after, args):
    old = old_text.splitlines(keepends=True)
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
    pass_report = None
    if getattr(args, "revision_pass", None):
        pass_report = check_pass(old_text, after, args.revision_pass)
        failures += pass_report["failures"]
    if args.target_begin is not None or args.target_end is not None:
        result = scoped(baseline, revised, {"begin": args.target_begin, "end": args.target_end,
                                           "require": args.target_require_text,
                                           "forbid": args.target_forbid_text}, None)
        failures += result["failures"]
    elif args.target_require_text or args.target_forbid_text:
        raise ValueError("target wording requires both target markers")
    out = {"changes": edits, "failures": failures}
    if pass_report is not None:
        out["pass_check"] = pass_report
    return out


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
