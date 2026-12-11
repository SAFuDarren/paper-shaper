"""Bind a reviewer response to exact frozen manuscript deliveries."""

from difflib import SequenceMatcher
from hashlib import sha256
from pathlib import Path

import workflow_state as core
from manuscript_audit import Files, MAX_TEXT, passage
from research_map import keyed, require


def delivery(state, wanted):
    active = [n for n in state["nodes"] if n["id"] == "R08"]
    retired = [n for n in state.get("retired_nodes", []) if n["id"] == "R08"]
    for node in active + retired:
        if (node.get("approval") or {}).get("delivery_id") == wanted:
            return node, node in active and node["status"] == "approved"
        if node in active and node["status"] == "awaiting_review" and core.snapshot(state, node["id"]) == wanted:
            return node, True
        for item in reversed(node["history"]):
            previous = item.get("previous", {})
            exact = (previous.get("approval") or {}).get("delivery_id", item.get("delivery_id"))
            if exact == wanted:
                return previous, False
    raise ValueError("no exact manuscript delivery found for " + wanted)


def artifact(node, work, role):
    record = next((a for a in node["artifacts"] if a["role"] == role), None)
    require(record is not None, "delivery does not contain " + role)
    path = core.file_path(work, record["path"])
    require(path.is_file() and core.digest(path) == record["sha256"], role + " receipt is missing or changed")
    return record, path


def manuscript(node, work):
    record, path = artifact(node, work, "manuscript")
    with path.open("rb") as stream:
        raw = stream.read(MAX_TEXT + 1)
    require(len(raw) <= MAX_TEXT and sha256(raw).hexdigest() == record["sha256"],
            "manuscript receipt changed or exceeds the selected text limit")
    return record, raw.decode("utf-8-sig").splitlines()


def selection(lines, bounds):
    start, end = bounds
    if type(start) is int and type(end) is int and 1 <= start == end + 1 <= len(lines) + 1:
        return ""
    return passage(lines, {"start": start, "end": end})


def diff(before, after, spec):
    start, end = spec["before"], spec["after"]
    old = selection(before, start)
    new = selection(after, end)
    require(old != new, "selected text is unchanged")
    for lines, text in ((before, old), (after, new)):
        if text:
            selected = text.split("\n")
            count = sum(lines[i:i + len(selected)] == selected for i in range(len(lines) - len(selected) + 1))
            require(count == 1, "selected passage must occur once in its delivery")
    require(before[:start[0] - 1] == after[:end[0] - 1] or before[start[1]:] == after[end[1]:]
            or aligned(before, after, start, end), "selected ranges do not identify the same change")
    return {"before": {"lines": start, "text": old}, "after": {"lines": end, "text": new}}


def aligned(before, after, old, new):
    return any(tag != "equal" and old[0] - 1 <= lo <= hi <= old[1]
               and new[0] - 1 <= nlo <= nhi <= new[1]
               for tag, lo, hi, nlo, nhi in SequenceMatcher(None, before, after, autojunk=False).get_opcodes())


def audit(state, work, spec):
    require(spec["version"] == "1", "unsupported rebuttal specification")
    target, current = delivery(state, spec["target_delivery_id"])
    baseline, _ = delivery(state, spec["baseline_delivery_id"])
    after_ref, after = manuscript(target, work)
    before_ref, before = manuscript(baseline, work)

    def result_lookup(item):
        record, _ = artifact(target, work, item["role"])
        require(record["sha256"] == item["sha256"], "registered target result differs")
        return record

    binding = {"target": spec["target_delivery_id"], "baseline": spec["baseline_delivery_id"]}
    result = audit_comments(spec["comments"], before, after, binding, result_lookup,
                            lambda item: current and item.get("target_delivery_id") == binding["target"])
    return {"baseline": {"delivery_id": binding["baseline"], "artifact": before_ref},
            "target": {"delivery_id": binding["target"], "artifact": after_ref, "current": current}, **result}


def existing_bindings(root, before, after):
    """Pin explicit LaTeX drafts for the existing rebuttal specification."""
    files = Files(root)
    require(files.path(before) != files.path(after), "select distinct before and after drafts")
    bindings = {}
    for key, path in (("baseline", before), ("target", after)):
        require(Path(path).suffix.lower() == ".tex", key + " must identify a LaTeX file")
        digest = files.fingerprint(path)
        require(digest is not None, "missing rebuttal draft: " + path)
        bindings[key] = {"path": path, "sha256": digest}
    return bindings


def audit_existing(root, spec):
    require(spec["version"] == "1", "unsupported rebuttal specification")
    require(Path(root).is_dir(), "existing rebuttal needs a source directory")
    files = Files(root)

    def current_artifact(item):
        record = files.pin(item)
        require(record["status"] == "current", "missing or changed rebuttal artifact: " + item["path"])
        return {"path": record["path"], "sha256": record["sha256"]}

    binding = {}
    texts = {}
    for key in ("baseline", "target"):
        ref = current_artifact(spec[key])
        require(Path(ref["path"]).suffix.lower() == ".tex", key + " must identify a LaTeX file")
        binding[key] = ref
        texts[key] = files.read(ref["path"]).splitlines()
    result = audit_comments(spec["comments"], texts["baseline"], texts["target"], binding,
                            current_artifact, lambda item: item.get("target_sha256", binding["target"]["sha256"])
                            == binding["target"]["sha256"])
    return {"baseline": {"artifact": binding["baseline"]},
            "target": {"artifact": binding["target"], "current": True}, **result}


def audit_comments(rows, before, after, binding, result_lookup, target_matches):
    comments = keyed(rows, "reviewer comments")
    require(comments, "record at least one reviewer comment")
    findings = []
    for item in comments.values():
        row = {key: item[key] for key in ("id", "comment", "response", "kind")}
        findings.append(row)
        try:
            require(core.nonempty(row["comment"]) and core.nonempty(row["response"]),
                    "record the actual reviewer comment and the proposed response")
            if not target_matches(item):
                row.update(status="recheck", diagnostic="target manuscript delivery is different or historical")
                continue
            kind = row["kind"]
            if kind == "change":
                row["evidence"] = diff(before, after, item["change"])
            elif kind == "result":
                row["evidence"] = {"artifact": result_lookup(item["result"])}
            elif kind == "follow_up":
                require(core.nonempty(item.get("next_action")), "follow-up needs a proposed action")
                row.update(status="open", next_action=item["next_action"])
                continue
            else:
                require(kind == "explanation", "unknown response kind")
            fingerprint = core.packed({"response": row, **binding})
            decision = item.get("author_decision") or {}
            row["review_sha256"] = fingerprint
            row["status"] = "needs_author_review"
            if decision.get("review_sha256") == fingerprint and all(core.nonempty(decision.get(key))
                                                                    for key in ("message_ref", "quote")):
                require(decision.get("decision") in {"resolved", "open"}, "unknown author decision")
                row.update(status=decision["decision"], author_decision=decision)
        except (OSError, KeyError, ValueError, TypeError) as error:
            row.update(status="unverified", diagnostic=str(error) if not isinstance(error, OSError) else error.strerror)
    resolved = sum(row["status"] == "resolved" for row in findings)
    return {"version": "1", "summary": {"resolved": resolved, "open": len(findings) - resolved},
            "comments": findings}
