"""Route evidenced reviews and bind reviewer judgments to the manuscript actually read."""
import json
import re
from statistics import median
import sys

import draft_results as results
import manuscript_audit as ma
import planning_records as records
import workflow_state as core
from research_map import keyed, require


PROOF = re.compile(r"\bwe (?:prove|establish a theorem|derive a bound)\b|\\begin\s*\{proof\}|"
                   r"(?:我们|本文)(?:证明|推导出)|^定理\s*\d", re.I)
MEASUREMENT = re.compile(r"\bwe (?:measured|evaluated|tested|surveyed|recruited|interviewed|randomized|collected)\b"
                         r"|\b(?:median|mean)\b[^.?!]{0,50}\b(?:was|were|is|are)\s+\d"
                         r"|\b(?:participants|subjects|replicates|independent trials|test set)\b"
                         r"|(?:我们|本文)(?:测量|招募|采集|评估|测试)|受试者|独立试验|测试集", re.I)
EXPERIMENT = re.compile(r"^(?:experiments?|experimental (?:results|evaluation)|empirical (?:study|evaluation)|"
                        r"实验(?:结果|评估)?|实证研究)$", re.I)
TASKS = {
    "proof": "Check necessity vs sufficiency, quantifiers and assumptions from claim to proof and back. "
             "Try a minimal counterexample. Identify exactly which step survives.",
    "measurement": "Trace a result to the underlying records. Recompute with matched groups, denominator, "
                   "units, uncertainty and rounding direction. Separate observed, attainable and guaranteed outcomes.",
    "claim": "Reconstruct a central claim from its support. Test its strongest alternative or a boundary case.",
}


def infer(files, entry, ladder):
    """Use positive manuscript signals. A float or a Results heading alone says little."""
    cues = {}
    for row in ladder["theorems"]:
        if not row["in_appendix"]:
            cues["theory"] = (row["path"], row["line"])
            break
    for row in ladder["sections"]:
        if not row["in_appendix"] and EXPERIMENT.fullmatch(row["title"].strip()):
            cues["empirical"] = (row["path"], row["line"])
            break
    for _, path, start, source in results.pieces(files.root, entry, files, []):
        if len(cues) == 2:
            break
        for line, raw in results.sentences(source, start):
            text = results.clean(raw)
            if results.prospective_or_context(text) or (results.ATTRIBUTED.search(text) and not results.SELF.search(text)):
                continue
            if PROOF.search(text):
                cues.setdefault("theory", (path, line))
            if "empirical" not in cues and (MEASUREMENT.search(text) or
                    (results.result_kind(text) and results.EMPIRICAL_CONTEXT.search(text))):
                cues["empirical"] = (path, line)
    return {key: {"path": cues[key][0], "line": cues[key][1]} for key in ("theory", "empirical") if key in cues}


def tasks(brief):
    groups = brief.get("editorial_checks", {})
    checks = []
    if "proof" in groups:
        checks.append("proof")
    if "compare" in groups or "stat-report" in groups:
        checks.append("measurement")
    return checks or ["claim"]


def read_record(path, load):
    if path is None:
        return None
    record = json.load(getattr(sys.stdin, "buffer", sys.stdin)) if str(path) == "-" else load(path)
    require(isinstance(record, dict), "expected a review record")
    return record


def locate(files, ref, draft, *, claim=False):
    require(isinstance(ref, dict) and core.nonempty(ref.get("path")), "expected a located passage")
    path = ref["path"]
    if path in draft["files"] and path.lower().endswith(".tex"):
        location = ma.anchor(files, ref)
        return location.get("quote", location["text"])
    require(not claim and not path.lower().endswith(".tex"), "select an active manuscript passage")
    evidence = files.evidence(ref)
    require(evidence["status"] == "current", "evidence missing or changed")
    require(core.nonempty(evidence["text"]), "empty evidence passage")
    return evidence["text"]


CARDINALS = "zero one two three four five six seven eight nine ten eleven twelve".split()


def literal(value, text):
    number = ma.exact_number(value)
    terms = [re.escape(value)]
    if 0 <= number < len(CARDINALS) and value == str(number):
        terms.append(CARDINALS[int(number)])
    token = r"(?<![\w.+−-])(?:" + "|".join(terms) + r")(?!\w|\.\d)"
    require(re.search(token, text, re.I), f"missing {value} in selected passage. Quote original values and "
            "nest operations for intermediate results, or document an independent check in test and basis.")
    return number


def evaluate(expr, evidence, depth=0):
    """Evaluate only bounded, explicit operations over values in the located evidence."""
    require(depth <= 4, "calculation exceeds nesting limit")
    terms = expr.get("operands")
    require(isinstance(terms, list) and 1 <= len(terms) <= 100, "require 1..100 operands")
    values = [evaluate(item, evidence, depth + 1) if isinstance(item, dict) else literal(item, evidence)
              for item in terms]
    op = expr.get("operation")
    if op in {"ratio", "percent", "difference"}:
        require(len(values) == 2, "expected two operands")
        a, b = values
        if op == "difference":
            return a - b
        require(b != 0, "zero denominator")
        return a / b * (100 if op == "percent" else 1)
    if op == "median":
        return median(values)
    require(op in {"sum", "mean"}, "unknown calculation operation")
    return sum(values) / (len(values) if op == "mean" else 1)


def calculation(calc, claim, evidence):
    """Compare exact rational values under a declared operation, unit and bound direction."""
    require(isinstance(calc, dict), "calculation must be an object")
    records.text(calc, "metric unit relation operation reported", "calculation")
    actual = evaluate(calc, evidence)
    stated = literal(calc["reported"], claim)
    tests = {"equal": actual == stated, "lower": actual >= stated, "upper": actual <= stated}
    if calc["relation"] == "approx":
        tolerance = ma.exact_number(calc["tolerance"])
        require(tolerance >= 0, "negative tolerance")
        tests["approx"] = abs(actual - stated) <= tolerance
    require(calc["relation"] in tests, "unknown numerical relation")
    return {"computed_fraction": str(actual), "matches": tests[calc["relation"]]}


def check_one(files, draft, row, required):
    records.text(row, "kind conditions test basis outcome", "review check")
    require(row["kind"] in required or row["kind"] == "claim", "check outside requested scope")
    result = row["outcome"]
    require(result in {"supported", "disputed", "unverified"}, "unknown check outcome")
    claim = locate(files, row["claim"], draft, claim=True)
    refs = row.get("evidence", [])
    require(isinstance(refs, list) and (refs or result == "unverified"), "locate supporting evidence or mark unverified")
    evidence = [locate(files, item, draft) for item in refs]
    require(result == "unverified" or any(text.strip() != claim.strip() for text in evidence),
            "the claim alone cannot verify itself")
    finding = {key: row[key] for key in ("id", "kind", "claim", "conditions", "test", "basis", "outcome",
                                          "repair", "evidence") if key in row}
    finding["dependencies"] = {ref["path"]: files.fingerprint(ref["path"]) for ref in [row["claim"], *refs]}
    if "calculation" in row:
        finding["calculation"] = calculation(row["calculation"], claim, "\n".join(evidence))
        if not finding["calculation"]["matches"]:
            finding["outcome"] = "disputed"
    if result == "disputed":
        records.text(row, "repair", "disputed claim")
    finding["record_sha256"] = core.packed(row)
    return finding


def verify(brief, draft, files, cues, record=None, *, findings=(), revision=False):
    """Validate supplied checks. Absence, open questions and agent judgments are distinct states."""
    required = tasks(brief)
    scope = {key: brief.get(key) for key in ("goal", "section", "sections", "domains", "contributions")}
    scope.update(criteria=sorted(brief.get("editorial_checks", {})), revision=revision)
    seal = core.packed({"scope": scope, "source": draft["source_sha256"], "findings": findings})
    trace = {
        "semantic_review_status": "pending",
        "next": ("Before delivery, rerun on the revised source and " if revision else "Before returning the review, ")
                + "check each central claim against actual support. Use --readback - with this review_sha256 "
                "and checks for each required kind (references/manuscript-audit.md#review-readback). "
                "Missing evidence stays unverified. This is not author approval.",
        "required": {k: TASKS[k] for k in required},
        "review_sha256": seal, "scope_sha256": core.packed(scope),
        "inferred_from": {k: v for k, v in cues.items() if k in brief["contributions"]},
    }
    blockers = [row["id"] for row in findings if row["status"] in {"mismatch", "unverified"}]
    if blockers or not draft["complete"]:
        trace.update(blocked_uses=blockers, incomplete_sources=not draft["complete"])
    if record is None:
        return trace
    require(record.get("review_sha256") == seal, "stale review: rerun on the current draft and scope")
    rows = keyed(record.get("checks"), "review checks")
    require(rows, "expected at least one review check")
    checked = [check_one(files, draft, row, required) for row in rows.values()]
    missing = sorted(set(required) - {row["kind"] for row in checked})
    disputed = any(row["outcome"] == "disputed" for row in checked)
    unresolved = missing or not draft["complete"] or blockers or any(row["outcome"] == "unverified" for row in checked)
    status = "issues_open" if disputed else "unverified" if unresolved else "agent_review_recorded"
    trace.update(semantic_review_status=status, checks=checked, missing=missing,
                 next="Report located problems and limits. Rerun on edits. Agent judgments cover selected claims only.")
    return trace


def changed(trace, previous, files, draft):
    """Suggest focused rechecks without transferring an earlier judgment."""
    require(isinstance(previous, dict) and isinstance(previous.get("draft"), dict)
            and isinstance(previous["draft"].get("files"), dict), "expected a previous manuscript report")
    brief = previous.get("review_brief", {})
    require(isinstance(brief, dict) and isinstance(brief.get("verification", {}), dict), "invalid previous brief")
    prior = brief.get("verification", {})
    checks = keyed(prior.get("checks", []), "previous review checks")
    require(all(isinstance(row.get("dependencies"), dict) for row in checks.values()), "invalid dependencies")
    old = previous["draft"]["files"]
    current = draft["files"]
    trace["changed_files"] = sorted(path for path in old.keys() | current.keys()
                                    if path not in current or path not in old or old[path] != current[path])
    scope_changed = prior.get("scope_sha256") != trace["scope_sha256"]
    trace["recheck"] = [
        row["id"] for row in checks.values()
        if scope_changed or not row.get("dependencies") or any(
            path in trace["changed_files"] or files.fingerprint(path) != digest
            for path, digest in row["dependencies"].items())
    ]
