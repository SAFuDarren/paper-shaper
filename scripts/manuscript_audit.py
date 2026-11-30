"""Read-only checks of selected LaTeX passages and their registered evidence."""

import hashlib
import json
import re
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import workflow_state as core
from research_map import keyed, require

LABEL = re.compile(r"\\label\s*\{([^{}]+)\}")
UNSUPPORTED = re.compile(r"\\(?:verb\b|csname\b|(?:re)?newcommand\b|def\b)|\\begin\s*\{(?:verbatim\*?|lstlisting|minted)\}")
NUMBER = re.compile(r"[+-]?\d{1,24}(?:\.\d{1,24})?(?:[eE][+-]?\d{1,2})?")
MAX_TEXT = 8 * 1024 * 1024
MAX_PASSAGE = 4000
SUPPORT = {"full", "partial", "background", "conflict"}


class Files:
    def __init__(self, root):
        self.root = root
        self.hashes = {}
        self.texts = {}

    def path(self, name):
        require(core.nonempty(name) and Path(name).as_posix() == name and "\\" not in name
                and ".." not in Path(name).parts, "expected a project-relative POSIX path")
        return core.file_path(self.root, name)

    def fingerprint(self, name):
        if name not in self.hashes:
            try:
                self.hashes[name] = core.digest(self.path(name))
            except OSError:
                self.hashes[name] = None
        return self.hashes[name]

    def read(self, name):
        if name not in self.texts:
            with self.path(name).open("rb") as stream:
                data = stream.read(MAX_TEXT + 1)
            require(len(data) <= MAX_TEXT, "selected text exceeds 8 MiB")
            sha256 = hashlib.sha256(data).hexdigest()
            require(self.hashes.get(name, sha256) == sha256, "input changed during audit")
            self.hashes[name] = sha256
            self.texts[name] = data.decode("utf-8-sig")
        return self.texts[name]

    def pin(self, row):
        sha256 = self.fingerprint(row["path"])
        status = "missing" if sha256 is None else "current" if sha256 == row["sha256"] else "changed"
        return {"path": row["path"], "expected_sha256": row["sha256"], "sha256": sha256, "status": status}

    def evidence(self, row):
        ref = {**self.pin(row), "start": row["start"], "end": row["end"]}
        if ref["status"] == "current":
            ref["text"] = passage(self.read(row["path"]).splitlines(), row)
        return ref


def passage(lines, row):
    start, end = row["start"], row["end"]
    require(type(start) is int and type(end) is int and 1 <= start <= end <= len(lines),
            "invalid or unavailable selected line range")
    text = "\n".join(lines[start - 1:end])
    require(len(text) <= MAX_PASSAGE, "select a passage of at most 4,000 characters")
    return text


def without_comments(line):
    return re.split(r"(?<!\\)(?:\\\\)*%", line, maxsplit=1)[0]


def anchor(files, row):
    path, label = row["path"], row["label"]
    require(Path(path).suffix.lower() == ".tex", "unsupported manuscript format; select LaTeX source")
    lines = [without_comments(line) for line in files.read(path).splitlines()]
    text = "\n".join(lines)
    require(not UNSUPPORTED.search(text), "unsupported LaTeX macros or verbatim source; select a plain LaTeX input")
    hits = [text.count("\n", 0, m.start()) + 1 for m in LABEL.finditer(text) if m[1] == label]
    require(len(hits) == 1, f"manuscript label {label!r}: {len(hits)} matches")
    selected = passage(lines, row)
    require(row["start"] <= hits[0] <= row["end"], "selected line range misses the manuscript label")
    return {key: row[key] for key in ("path", "label", "start", "end")} | {
        "label_line": hits[0], "sha256": files.fingerprint(path), "text": selected}


def exact_number(value):
    require(isinstance(value, str) and NUMBER.fullmatch(value) is not None, "expected a bounded decimal literal")
    return Fraction(Decimal(value))


def numerical(text, record):
    for field in ("metric", "unit", "context"):
        require(core.nonempty(record.get(field)) and record[field] == record["manuscript"].get(field),
                "numeric comparison context differs: " + field)
    before, after = [record["manuscript"][key] for key in ("prefix", "suffix")]
    require(core.nonempty(before) and core.nonempty(after), "numeric comparison needs nonempty prefix and suffix")
    matches = re.findall(re.escape(before) + "(" + NUMBER.pattern + ")" + re.escape(after), text)
    require(len(matches) == 1, f"selected numeric field: {len(matches)} matches")
    observed, expected, tolerance = map(exact_number, (matches[0], record["value"], record["tolerance"]))
    require(tolerance >= 0, "numeric tolerance must be nonnegative")
    return {key: record[key] for key in ("metric", "unit", "context", "value", "tolerance")} | {
        "observed": matches[0], "status": "within_tolerance" if abs(observed - expected) <= tolerance else "mismatch"}


def run_provenance(files, locator, spec):
    manifest = files.pin(spec["manifest"])
    if manifest["status"] != "current":
        return {"status": "unverified", "reason": "run manifest is " + manifest["status"], "manifest": manifest}
    run = json.loads(files.read(manifest["path"]))
    require(run["version"] == "1" and core.nonempty(run["code_version"]) and isinstance(run["parameters"], dict),
            "run manifest needs version 1, a code version and recorded parameters")
    default_roles = {"data", "code", "config", "output"}
    pins = [{**files.pin(row), "role": row["role"]} for row in run["files"]]
    require(len({row["path"] for row in pins}) == len(pins) and {row["role"] for row in pins} == default_roles,
            "run manifest needs uniquely identified data, code, config and output files")
    output = [row for row in pins if row["role"] == "output" and row["path"] == spec["output"]]
    rendered = re.findall(r"\\(?:includegraphics|input)(?:\[[^]]*\])?\s*\{([^{}]+)\}", locator["text"])
    expected_command = r"\\includegraphics" if spec["kind"] == "figure" else r"\\input"
    matches = re.findall(expected_command + r"(?:\[[^]]*\])?\s*\{([^{}]+)\}", locator["text"])
    require(spec["kind"] in {"figure", "table"} and len(rendered) == len(matches) == 1,
            "selected figure/table needs one literal includegraphics/input argument")
    # The manifest records the exact manuscript literal; generated output uses a project-relative path.
    stale = (run["run_id"] != spec["run_id"] or not output or matches[0] != spec["output"]
             or any(pin["status"] != "current" for pin in pins))
    return {"status": "unverified" if stale else "verified_files", "manifest": manifest,
            "expected_run_id": spec["run_id"], "run_id": run["run_id"],
            "code_version": run["code_version"], "parameters": run["parameters"], "files": pins,
            "manuscript_output": matches[0], "expected_output": spec["output"]}


def citation(files, locator, spec):
    require(core.nonempty(spec["identity"]) and core.nonempty(spec["source_version"]),
            "citation identity and source version are required")
    level = spec["access"]
    require(level in {"full_text", "abstract", "inaccessible"}, "unknown citation access level")
    require(spec["proposed_support"] in SUPPORT | {"unknown"}, "unknown citation support category")
    keys = {key.strip() for match in re.finditer(r"\\cite\w*\*?(?:\[[^]]*\])*\{([^{}]+)\}", locator["text"])
            for key in match[1].split(",")}
    result = {key: spec[key] for key in ("identity", "source_version", "access", "key", "proposed_support")}
    result.update(bibliography="identity_recorded", localization="unavailable", status="unverified")
    if spec["key"] not in keys:
        return {**result, "reason": "citation key missing in selected passage"}
    if level == "inaccessible":
        return {**result, "reason": "original unavailable"}
    require(core.nonempty(spec.get("question")), "citation needs the specific condition to review")
    evidence = files.evidence(spec["passage"])
    result.update(source_passage=evidence, question=spec["question"])
    if evidence["status"] != "current":
        return {**result, "reason": "source passage is " + evidence["status"]}
    result["localization"] = level
    if level != "full_text":
        return {**result, "reason": "full source passage needed"}
    review_key = core.packed({"manuscript": locator, "original": evidence, "identity": spec["identity"],
                              "version": spec["source_version"], "key": spec["key"], "question": spec["question"]})
    result["review_sha256"] = review_key
    review = spec.get("author_review") or {}
    if (review.get("review_sha256") == review_key and review.get("support") in SUPPORT
            and core.nonempty(review.get("message_ref")) and core.nonempty(review.get("quote"))):
        result.update(status="author_reviewed", author_review=review)
    else:
        result["status"] = "recheck" if review else "needs_author_review"
    return result


def audit(root, inventory, mapped, spec):
    require(spec["version"] == "1", "unsupported manuscript audit specification")
    files = Files(root)
    indexed = {row["path"]: row["sha256"] for row in inventory["files"]}
    claims = keyed(mapped["claims"], "research claims")
    uses = keyed(spec["uses"], "selected manuscript uses")
    require(uses, "select at least one manuscript use")
    findings = []
    for use in uses.values():
        row = {"id": use["id"], "claim_id": use["claim_id"],
               "locator": {key: use["anchor"][key] for key in ("path", "label", "start", "end")}}
        findings.append(row)
        try:
            claim = claims[use["claim_id"]]
            row["locator"] = anchor(files, use["anchor"])
            evidence = [files.evidence({**source, "sha256": indexed[source["path"]]}) for source in claim["sources"]]
            row["evidence"] = evidence
            require(evidence and all(item["status"] == "current" for item in evidence), "registered claim source missing or changed")
            require(core.nonempty(use["question"]), "record the exact semantic question for author review")
            row["semantic_review"] = {"status": "needs_author_review", "question": use["question"],
                                      "registered_statement": claim["statement"], "registered_scope": claim["scope"]}
            if "number" in use:
                source = files.evidence(use["number"]["source"])
                row["numerical_evidence"] = source
                require(source["status"] == "current", "registered numerical record missing or changed")
                registered = json.loads(source["text"])
                row["numerical_check"] = numerical(row["locator"]["text"], {**registered,
                                                                            "manuscript": use["number"]["manuscript"]})
            if "run" in use:
                row["run"] = run_provenance(files, row["locator"], use["run"])
            if "citation" in use:
                row["citation"] = citation(files, row["locator"], use["citation"])
            mismatch = row.get("numerical_check", {}).get("status") == "mismatch"
            incomplete = any(row.get(name, {}).get("status") in {"unverified", "recheck"}
                             for name in ("run", "citation"))
            row["status"] = "mismatch" if mismatch else "unverified" if incomplete else "mechanical_checks_complete"
        except (ValueError, OSError, KeyError, TypeError) as error:
            row.update(status="unverified", diagnostic=str(error) if not isinstance(error, OSError) else error.strerror)
    return {"version": "1", "coverage": dict(Counter(row["status"] for row in findings)),
            "inputs": files.hashes, "findings": findings}
