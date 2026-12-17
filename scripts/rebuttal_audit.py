"""Bind a reviewer response to exact frozen manuscript deliveries."""

from difflib import SequenceMatcher
from hashlib import sha256
from pathlib import Path

import rebuttal_quotes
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


def request_template(root, path):
    """Start with every nonblank line. The author or agent may split compound requests."""
    files = Files(root)
    lines = files.read(path).splitlines()
    rows = [{"id": f"L{i}", "start": i, "end": i} for i, line in enumerate(lines, 1) if line.strip()]
    require(rows, "no reviewer requests in source")
    return {"path": path, "sha256": files.fingerprint(path), "requests": rows}


def request_coverage(root, spec):
    source = spec.get("review_source")
    if source is None:
        require(not any("request_ids" in item for item in spec["comments"]), "request IDs need a review source")
        return {"status": "unknown", "reason": "original requests not supplied"}
    require(isinstance(source, dict), "review_source must be an object")
    files = Files(root)
    require(files.pin(source)["status"] == "current", "review source missing or changed")
    lines = files.read(source["path"]).splitlines()
    unassigned = {i for i, line in enumerate(lines, 1) if line.strip()}
    requests = {}
    for key, row in keyed(source["requests"], "original requests").items():
        text = passage(lines, row)
        require(text.strip(), key + ": empty request")
        unassigned.difference_update(range(row["start"], row["end"] + 1))
        requests[key] = {"text": text, "responses": []}
    require(requests, "empty original request inventory")
    fidelity = {}
    for item in keyed(spec["comments"], "reviewer comments").values():
        ids = item.get("request_ids")
        require(isinstance(ids, list) and ids and len(set(ids)) == len(ids) and all(i in requests for i in ids),
                "each response needs distinct known request IDs")
        for key in ids:
            requests[key]["responses"].append(item["id"])
        fidelity[item["id"]] = rebuttal_quotes.check(item, requests)
    mismatches = [key for key, value in fidelity.items() if value not in {"verified", "redacted"}]
    missing = [key for key, row in requests.items() if not row["responses"]]
    return {"status": "incomplete" if missing or unassigned or mismatches else "mapped",
            "requests": requests, "missing": missing, "unassigned_lines": sorted(unassigned),
            "request_fidelity": fidelity, "comment_mismatches": mismatches}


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
    coverage = request_coverage(work, spec)
    result = audit_comments(spec, before, after, binding, result_lookup,
                            lambda item: current and item.get("target_delivery_id") == binding["target"],
                            coverage=coverage)
    return {"coverage": coverage, "baseline": {"delivery_id": binding["baseline"], "artifact": before_ref},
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
    coverage = request_coverage(root, spec)
    result = audit_comments(spec, texts["baseline"], texts["target"], binding,
                            current_artifact, lambda item: item.get("target_sha256", binding["target"]["sha256"])
                            == binding["target"]["sha256"], coverage=coverage)
    return {"coverage": coverage, "baseline": {"artifact": binding["baseline"]},
            "target": {"artifact": binding["target"], "current": True}, **result}


def audit_comments(spec, before, after, binding, result_lookup, target_matches, *, coverage=None):
    comments = keyed(spec["comments"], "reviewer comments")
    if "review_source" in spec:
        binding = {**binding, "review_source": spec["review_source"]}
    require(comments, "record at least one reviewer comment")
    findings = []
    for item in comments.values():
        row = {key: item[key] for key in ("id", "comment", "response", "kind")}
        for key in ("request_ids", "request_quotes", "clarification"):
            if key in item:
                row[key] = item[key]
        findings.append(row)
        try:
            require(core.nonempty(row["comment"]) and core.nonempty(row["response"]),
                    "record the actual reviewer comment and the proposed response")
            if item["id"] in (coverage or {}).get("comment_mismatches", []):
                row.update(status="unverified", diagnostic="Displayed comment differs from the pinned reviewer requests.")
                continue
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
