"""Read-only checks of selected LaTeX passages and their registered evidence."""

import hashlib
import json
import re
from bisect import bisect_right
from collections import Counter, defaultdict, deque
from decimal import Decimal
from fractions import Fraction
from pathlib import Path, PureWindowsPath

import bibtex_hygiene
import workflow_state as core
from research_map import keyed, require

LABEL = re.compile(r"\\label\s*\{([^{}]+)\}")
ALWAYS_UNSUPPORTED = re.compile(r"\\(?:csname\b|def\b)")
BODY_UNSUPPORTED = re.compile(r"\\(?:re)?newcommand\b")
VERBATIM_BEGIN = re.compile(r"\\begin\s*\{(verbatim\*?|lstlisting|minted)\}")
VERBATIM_BLOCK = re.compile(r"\\begin\s*\{(verbatim\*?|lstlisting|minted)\}.*?\\end\s*\{\1\}", re.S)
PREAMBLE_MACRO = re.compile(r"\\(?:re)?newcommand\*?\s*(?:\{\s*\\([A-Za-z@]+)\s*\}|\\([A-Za-z@]+))")
PROTECTED_COMMANDS = re.compile(r"^(?:label|cite\w*|includegraphics|input|include|begin|end|verb|def|csname)$")
VERB_INLINE = re.compile(r"\\verb\b")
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


def locator_fields(row):
    return {key: row[key] for key in ("path", "label", "start", "end", "quote") if key in row}


def quoted_paragraph(lines, quote):
    require(core.nonempty(quote) and len(quote) <= MAX_PASSAGE and "\n" not in quote and "\r" not in quote,
            "quote must be a single-line literal of at most 4,000 characters")
    hits = [(index, match.start()) for index, line in enumerate(lines)
            for match in re.finditer("(?=" + re.escape(quote) + ")", line)]
    require(len(hits) == 1, f"manuscript quote: {len(hits)} matches")
    start = end = hits[0][0]
    while start > 0 and lines[start - 1].strip():
        start -= 1
    while end + 1 < len(lines) and lines[end + 1].strip():
        end += 1
    return {"start": start + 1, "end": end + 1}


def _verbatim_line_ranges(text):
    ranges, covered = [], 0
    for match in VERBATIM_BLOCK.finditer(text):
        start_line = text.count("\n", 0, match.start()) + 1
        end_line = text.count("\n", 0, match.end()) + 1
        ranges.append((start_line, end_line))
        covered += 1
    if len(VERBATIM_BEGIN.findall(text)) != covered:
        raise ValueError("unsupported LaTeX macros or verbatim source; select a plain LaTeX input")
    return ranges


def anchor(files, row):
    path = row["path"]
    require(Path(path).suffix.lower() == ".tex", "unsupported manuscript format; select LaTeX source")
    lines = [without_comments(line) for line in files.read(path).splitlines()]
    text = "\n".join(lines)
    require(not ALWAYS_UNSUPPORTED.search(text),
            "unsupported LaTeX macros or verbatim source; select a plain LaTeX input")
    doc_match = re.search(r"\\begin\s*\{document\}", text)
    preamble = text[:doc_match.start()] if doc_match else ""
    body = text[doc_match.end():] if doc_match else text
    require(not BODY_UNSUPPORTED.search(body),
            "unsupported LaTeX macros or verbatim source; select a plain LaTeX input")
    preamble_macros = set()
    for match in PREAMBLE_MACRO.finditer(preamble):
        name = match.group(1) or match.group(2)
        require(not PROTECTED_COMMANDS.match(name),
                "unsupported LaTeX macros or verbatim source; select a plain LaTeX input")
        preamble_macros.add(name)
    verbatim_ranges = _verbatim_line_ranges(text)
    if "quote" in row:
        require(not ({"label", "start", "end"} & row.keys()), "choose a literal quote or a label with line bounds")
        bounds = quoted_paragraph(lines, row["quote"])
        selected = passage(lines, bounds)
        require(not VERB_INLINE.search(selected)
                and not any(lo <= bounds["end"] and bounds["start"] <= hi for lo, hi in verbatim_ranges),
                "unsupported LaTeX macros or verbatim source; select a plain LaTeX input")
        locator = {**locator_fields(row), **bounds, "sha256": files.fingerprint(path), "text": selected}
    else:
        label = row["label"]
        selected = passage(lines, row)
        require(not VERB_INLINE.search(selected)
                and not any(lo <= row["end"] and row["start"] <= hi for lo, hi in verbatim_ranges),
                "unsupported LaTeX macros or verbatim source; select a plain LaTeX input")
        hits = [text.count("\n", 0, m.start()) + 1 for m in LABEL.finditer(text) if m[1] == label]
        require(not any(lo <= line <= hi for line in hits for lo, hi in verbatim_ranges),
                "unsupported LaTeX macros or verbatim source; select a plain LaTeX input")
        require(len(hits) == 1, f"manuscript label {label!r}: {len(hits)} matches")
        require(row["start"] <= hits[0] <= row["end"], "selected line range misses the manuscript label")
        locator = {**locator_fields(row), "label_line": hits[0], "sha256": files.fingerprint(path), "text": selected}
    used_macros = sorted("\\" + name for name in preamble_macros
                         if re.search(r"\\" + re.escape(name) + r"(?![A-Za-z@])", selected))
    if used_macros:
        locator["preamble_macros_used"] = used_macros
    return locator


def passage_identity(locator):
    if "text" not in locator:
        return locator
    return locator["text"]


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


def _parse_tabular_rows(text):
    m = re.search(r"\\begin\{(tabular\*?|tabularx)\}", text)
    require(m is not None, "table_numbers requires a tabular environment in the selected passage")
    env = m.group(1)
    end_idx = text.find(f"\\end{{{env}}}", m.end())
    require(end_idx >= 0, "unterminated tabular environment")
    body = text[m.end():end_idx]
    idx = 0
    while idx < len(body) and body[idx].isspace():
        idx += 1
    if idx < len(body) and body[idx] == "{":
        _, idx = latex_group(body, idx, "}")
    if env in {"tabular*", "tabularx"}:
        while idx < len(body) and body[idx].isspace():
            idx += 1
        if idx < len(body) and body[idx] == "{":
            _, idx = latex_group(body, idx, "}")
    rows = []
    for raw in re.split(r"\\\\", body[idx:]):
        cleaned = re.sub(
            r"\\(?:toprule|midrule|bottomrule|hline|cline\{[^}]*\}|cmidrule(?:\([^)]*\))?\{[^}]*\})",
            "", raw,
        ).strip()
        if not cleaned or (cleaned.startswith("\\") and "&" not in cleaned):
            continue
        rows.append([c.strip() for c in cleaned.split("&")])
    return rows


def _source_numeric_value(files, source_spec):
    pin = files.pin(source_spec) if "sha256" in source_spec else {
        "path": source_spec["path"],
        "status": "current" if files.fingerprint(source_spec["path"]) is not None else "missing",
    }
    raw_val = None
    if files.fingerprint(source_spec["path"]) is not None:
        raw = files.read(source_spec["path"])
        if Path(source_spec["path"]).suffix.lower() == ".json":
            data = json.loads(raw)
            key = source_spec.get("source_key")
            if key:
                val = data
                for part in str(key).split("."):
                    val = val[part]
                raw_val = str(val)
            elif isinstance(data, dict) and "value" in data:
                raw_val = str(data["value"])
    return pin, raw_val


def table_numbers(text, spec, files):
    """Verify every cell of a LaTeX table by row and column against registered numeric sources (#62)."""
    cells = spec.get("cells")
    require(isinstance(cells, list) and cells, "table_numbers needs a non-empty cells list")
    all_rows = _parse_tabular_rows(text)
    has_header = spec.get("has_header", True)
    data_rows = all_rows[1:] if has_header else all_rows
    results = []
    any_mismatch = False
    for entry in cells:
        r_idx, c_idx = entry["row"], entry["col"]
        require(0 <= r_idx < len(data_rows), f"table row {r_idx} out of range")
        require(0 <= c_idx < len(data_rows[r_idx]), f"table col {c_idx} out of range for row {r_idx}")
        raw_cell = data_rows[r_idx][c_idx]
        bare = re.sub(r"\\(?:textbf|textit|emph|num)\s*\{([^{}]*)\}", r"\1", raw_cell)
        bare = bare.replace("$", "").replace("%", "").strip()
        m = NUMBER.search(bare)
        require(m is not None, f"table cell ({r_idx}, {c_idx}) has no decimal literal: {raw_cell}")
        observed_str = m.group(0)
        pin, src_val = _source_numeric_value(files, entry["source"])
        expected_str = src_val if src_val is not None else str(entry["expected"])
        tol = exact_number(str(entry.get("tolerance", "0")))
        require(tol >= 0, "numeric tolerance must be nonnegative")
        ok_val = abs(exact_number(observed_str) - exact_number(expected_str)) <= tol
        ok_pin = pin["status"] == "current"
        cell_status = "within_tolerance" if (ok_val and ok_pin) else "mismatch"
        if cell_status != "within_tolerance":
            any_mismatch = True
        results.append({
            "row": r_idx,
            "col": c_idx,
            "observed": observed_str,
            "expected": expected_str,
            "source_status": pin["status"],
            "status": cell_status,
        })
    return {
        "mode": "table_cells",
        "status": "mismatch" if any_mismatch else "within_tolerance",
        "cells": results,
    }


def run_provenance(files, locator, spec):
    manifest = files.pin(spec["manifest"])
    if manifest["status"] != "current":
        return {"status": "unverified", "reason": "run manifest is " + manifest["status"], "manifest": manifest}
    run = json.loads(files.read(manifest["path"]))
    require(run["version"] == "1" and core.nonempty(run["code_version"]) and isinstance(run["parameters"], dict),
            "run manifest needs version 1, a code version and recorded parameters")
    allowed_roles = {"data", "code", "config", "output"}
    required_roles = {"code", "output"}
    pins = [{**files.pin(row), "role": row["role"]} for row in run["files"]]
    roles = {row["role"] for row in pins}
    require(len({row["path"] for row in pins}) == len(pins) and required_roles <= roles <= allowed_roles,
            "run manifest needs uniquely identified code and output files (with optional data/config)")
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


def citation(files, locator, spec, context=()):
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
    inputs = {"manuscript": locator, "original": evidence, "identity": spec["identity"],
              "version": spec["source_version"], "key": spec["key"], "question": spec["question"]}
    review_key = core.packed({**inputs, "manuscript": passage_identity(locator), "version_format": 2,
                              "context": [passage_identity(item) for item in context]})
    result["review_sha256"] = review_key
    review = spec.get("author_review") or {}
    accepted_keys = {review_key}
    if not context:
        # A v1 author decision still applies when its exact original locator matches.
        accepted_keys.add(core.packed(inputs))
    if (review.get("review_sha256") in accepted_keys and review.get("support") in SUPPORT
            and core.nonempty(review.get("message_ref")) and core.nonempty(review.get("quote"))):
        result.update(status="author_reviewed", author_review=review)
    else:
        result["status"] = "recheck" if review else "needs_author_review"
    return result


def audit(root, inventory, mapped, spec, files=None):
    require(spec["version"] == "1", "unsupported manuscript audit specification")
    files = files if files is not None else Files(root)
    indexed = {row["path"]: row["sha256"] for row in inventory["files"]}
    claims = keyed(mapped["claims"], "research claims")
    uses = keyed(spec["uses"], "selected manuscript uses")
    require(uses, "select at least one manuscript use")
    findings = []
    for use in uses.values():
        row = {"id": use["id"], "locator": locator_fields(use["anchor"])}
        if "claim_id" in use:
            row["claim_id"] = use["claim_id"]
        findings.append(row)
        try:
            row["locator"] = anchor(files, use["anchor"])
            context = use.get("context", [])
            require(isinstance(context, list), "context must be a list of manuscript anchors")
            if context:
                row["context"] = [anchor(files, item) for item in context]
            require(core.nonempty(use["question"]), "record the exact semantic question for author review")
            row["semantic_review"] = {"status": "needs_author_review", "question": use["question"]}
            if "claim_id" in use:
                claim = claims[use["claim_id"]]
                evidence = [files.evidence({**source, "sha256": indexed[source["path"]]}) for source in claim["sources"]]
                row["evidence"] = evidence
                row["semantic_review"].update(registered_statement=claim["statement"], registered_scope=claim["scope"],
                                              registered_status=claim.get("status", "unverified"))
                require(evidence and all(item["status"] == "current" for item in evidence),
                        "registered claim source missing or changed")
            elif claims:
                raise ValueError("select a claim ID for this registered research map")
            if "number" in use:
                if isinstance(use["number"], dict) and "cells" in use["number"]:
                    row["numerical_check"] = table_numbers(row["locator"]["text"], use["number"], files)
                else:
                    source = files.evidence(use["number"]["source"])
                    row["numerical_evidence"] = source
                    require(source["status"] == "current", "registered numerical record missing or changed")
                    registered = json.loads(source["text"])
                    row["numerical_check"] = numerical(row["locator"]["text"], {**registered,
                                                                                "manuscript": use["number"]["manuscript"]})
            if "run" in use:
                row["run"] = run_provenance(files, row["locator"], use["run"])
            if "citation" in use:
                row["citation"] = citation(files, row["locator"], use["citation"], row.get("context", []))
            mismatch = row.get("numerical_check", {}).get("status") == "mismatch"
            incomplete = any(row.get(name, {}).get("status") in {"unverified", "recheck"}
                             for name in ("run", "citation"))
            row["status"] = "mismatch" if mismatch else "unverified" if incomplete else "mechanical_checks_complete"
        except (ValueError, OSError, KeyError, TypeError) as error:
            row.update(status="unverified", diagnostic=str(error) if not isinstance(error, OSError) else error.strerror)
    return {"version": "1", "coverage": dict(Counter(row["status"] for row in findings)),
            "inputs": files.hashes, "findings": findings}


def review_inputs(finding):
    """Comparable inputs for a use. Locations and file hashes remain in the full report."""
    payload = {key: value for key, value in finding.items() if key not in {"status", "citation"}}
    payload["locator"] = passage_identity(finding["locator"])
    if "context" in finding:
        payload["context"] = [passage_identity(item) for item in finding["context"]]
    if "citation" in finding:
        payload["citation"] = {key: value for key, value in finding["citation"].items()
                               if key not in {"review_sha256", "author_review", "status"}}
    return payload


def compare(report, previous):
    old = keyed(previous["findings"], "previous uses")
    report["recheck"] = [{"id": row["id"], "locator": row["locator"]} for row in report["findings"]
                         if row["id"] not in old or review_inputs(old[row["id"]]) != review_inputs(row)]
    report["removed_uses"] = sorted(old.keys() - {row["id"] for row in report["findings"]})


def decision_summary(mapped, report):
    by_claim = defaultdict(list)
    for finding in report["findings"]:
        if "claim_id" in finding:
            by_claim[finding["claim_id"]].append(finding)
    rows = []
    for claim in mapped["claims"]:
        uses = by_claim.get(claim["id"])
        if not uses:
            continue
        status = claim.get("status", "unverified")
        blockers = [row["id"] for row in uses if row["status"] in {"unverified", "mismatch"}]
        rows.append({"claim_id": claim["id"], "statement": claim["statement"], "scope": claim["scope"],
                     "recorded_evidence_status": status, "caveats": claim.get("caveats", []),
                     "uses": [row["id"] for row in uses],
                     "check_blockers": blockers,
                     "needs_evidence_decision": status in {"conditional", "unverified", "open", "refuted"}})
    return rows


def source_snapshot(files, paths, scan=None):
    """Bind literal manuscript dependencies, never unrelated files in the reader cache."""
    paths = list(dict.fromkeys(paths))
    entry = paths[0]
    if scan is None:
        tex = [p for p in paths if Path(p).suffix.lower() == ".tex"]
        bib = [p for p in paths if Path(p).suffix.lower() == ".bib"]
        scan = hygiene(files.root, tex, bib, files=files)
    active = set(paths).union(scan["checked_tex_files"], scan["checked_bib_files"], scan["checked_figure_files"])
    sources = {path: files.fingerprint(path) for path in sorted(active)}
    missing = scan["missing_includes"] + scan["missing_figures"]
    complete = not missing and None not in sources.values()
    identity = {"entry": entry, "files": sources}
    return {**identity, "source_sha256": core.packed(identity), "complete": complete,
            "entry_sha256": sources[entry], "missing": missing}


def existing(root, spec, inventory, mapped, *, files=None, double_blind=False, include_scan=False):
    require(root.is_dir(), "draft needs an existing source directory")
    files = files if files is not None else Files(root)
    draft = spec["draft"]
    entry = draft["entry"]
    require(draft["role"] in {"working", "frozen"}, "draft role must be working or frozen")
    require(Path(entry).suffix.lower() == ".tex", "draft entry must be a LaTeX file")
    extras = draft.get("files", [])
    require(isinstance(extras, list) and all(core.nonempty(path) for path in extras),
            "draft files must be a list of file paths")
    paths = {entry, *extras}
    for use in spec["uses"]:
        paths.add(use["anchor"]["path"])
        paths.update(item["path"] for item in use.get("context", []))
    require(files.fingerprint(entry) is not None, "draft entry is missing: " + entry)
    report = audit(root, inventory, mapped, spec, files=files)
    scan = hygiene(root, [p for p in paths if Path(p).suffix.lower() == ".tex"],
                   [p for p in paths if Path(p).suffix.lower() == ".bib"], files=files, double_blind=double_blind)
    snapshot = source_snapshot(files, [entry, *sorted(paths - {entry})], scan)
    if include_scan:
        report["hygiene"] = scan
    report["draft"] = {"role": draft["role"], **snapshot}
    report["inputs"] = dict(files.hashes)
    if "delivery" in spec:
        delivery = spec["delivery"]
        require(Path(delivery["pdf"]["path"]).suffix.lower() == ".pdf", "delivery must identify a PDF")
        artifact = files.pin(delivery["pdf"])
        draft_matches = delivery["source_sha256"] == snapshot["source_sha256"] and snapshot["complete"]
        report["delivery"] = {"source_matches": draft_matches, "pdf": artifact,
                              "status": "matched_records" if draft_matches and artifact["status"] == "current"
                              else "unverified"}
    return report


REF_CMD = re.compile(r"\\(?:eq|page|auto|C|c)?ref\*?\s*\{([^{}]+)\}")
HYPERREF_LABEL = re.compile(r"\\hyperref\s*\[([^\[\]\\{}\n]+)\]")
LOCAL_DESTINATION = re.compile(r"[^\s\\{}#]+")
IMAGE_EXTENSIONS = (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg", ".tif", ".tiff")
CITE_CMD = re.compile(r"\\(?:cite\w*|nocite)\*?(?:\s*\[[^]]*\])*\s*\{([^{}]+)\}")
DRAFT_MARKER = re.compile(r"\b(?:TODO|FIXME|XXX|TBD)\b|\\textcolor\s*\{red\}|\{\\color\s*\{red\}|\?\?")
TEX_COMMAND = re.compile(r"\\([A-Za-z@]+)\*?|\\[^\n]")
HYGIENE_COMMANDS = {"author", "affiliation", "institute", "input", "include", "graphicspath",
                    "bibliography", "addbibresource", "includegraphics", "begin", "end", "label",
                    "hypertarget", "hyperlink"}
DISPLAY_ENVIRONMENTS = {"figure", "figure*", "table", "table*"}
ANON_SAFE = re.compile(
    r"anonymous(?:\s+(?:authors?(?:\s*\(s\))?|institution|affiliation|submission(?:\s*\\#\s*\d+)?))?"
    r"|anonymized|(?:paper\s+)?under\s+(?:double[- ]blind\s+)?review|double[- ]blind",
    re.I,
)
METADATA_BREAK = re.compile(r"\\\\(?:\s*\[[^]\n]*\])?|\\(?:newline|linebreak)\b")
ACK_FUNDING = re.compile(
    r"\\thanks\s*\{|\\begin\s*\{acknowledg(?:e)?ments?\*?\}"
    r"|\\(?:sub)?section\*?\s*\{acknowledg(?:e)?ments?\}"
    r"|\b(?:funded by|supported by|grant\s+(?:no\.?|number|#)?\s*[A-Z0-9-]+|NSF|NSFC|ERC|NIH|DOE)\b",
    re.I,
)
IDENTITY_URL = re.compile(r"(?:https?://)?(?:www\.)?(?:github\.com|gitlab\.com|bitbucket\.org|orcid\.org)/[^\s}\])]+", re.I)
EMAIL_ADDR = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def latex_group(source, start, closing):
    """Read a balanced argument while skipping escaped delimiters."""
    stack = [closing]
    index = start + 1
    while index < len(source):
        char = source[index]
        if char == "\\":
            index += 2
            continue
        if char == stack[-1]:
            stack.pop()
            if not stack:
                return source[start + 1:index], index + 1
        elif char == "{":
            stack.append("}")
        elif char == "[" and stack[-1] == "]":
            stack.append("]")
        index += 1
    return None, len(source)


def latex_arguments(source, selected):
    newlines = [m.start() for m in re.finditer("\n", source)]
    for match in TEX_COMMAND.finditer(source):
        command = match.group(1)
        if command not in selected:
            continue
        offset = match.end()
        while True:
            while source[offset:offset + 1].isspace():
                offset += 1
            if source[offset:offset + 1] != "[":
                break
            _, offset = latex_group(source, offset, "]")
        if source[offset:offset + 1] == "{":
            content, _ = latex_group(source, offset, "}")
            if content is not None:
                yield command, content.strip(), 1 + bisect_right(newlines, match.start())


def latex_source(text):
    def mask(match):
        return re.sub(r"[^\r\n]", " ", match.group())

    return "\n".join(without_comments(line) for line in VERBATIM_BLOCK.sub(mask, text).splitlines())


def parse_graphicspath(content):
    dirs, index = [], 0
    while index < len(content):
        if content[index] == "{":
            item, index = latex_group(content, index, "}")
            if item is None:
                break
            cleaned = item.strip()
            if (cleaned and not any(char in cleaned for char in "\\#{}\n")
                    and not Path(cleaned).is_absolute() and not PureWindowsPath(cleaned).drive):
                dirs.append(cleaned)
        else:
            index += 1
    return dirs


def resolve_latex_target(files, origin, target, extensions, extra_dirs=()):
    root = Path(files.root).resolve()
    path = Path(target)
    if (not target or any(char in target for char in "\\#{}\n") or path.is_absolute()
            or PureWindowsPath(target).drive):
        return None
    names = [target]
    if path.suffix.lower() not in extensions:
        names.extend(target + extension for extension in extensions)
    parents = [Path(origin).parent, Path(".")]
    for directory in extra_dirs:
        parents.append(Path(directory))
        parents.append(Path(origin).parent / directory)
    for parent in dict.fromkeys(parents):
        for name in names:
            try:
                candidate = (root / parent / name).resolve()
                relative = candidate.relative_to(root).as_posix()
                if candidate.is_file():
                    return relative
            except (OSError, ValueError, RuntimeError):
                continue
    return None


def anonymous_metadata(text):
    pieces = [" ".join(part.split()) for part in METADATA_BREAK.split(text)]
    return all(not segment or ANON_SAFE.fullmatch(segment) for segment in pieces)


def figure_hygiene(files, figure_uses, directories):
    """Locate byte-identical included images. No inference about intent or source integrity."""
    missing, by_digest = [], defaultdict(list)
    for origin, location, target in figure_uses:
        resolved = resolve_latex_target(files, origin, target, IMAGE_EXTENSIONS, extra_dirs=directories)
        if resolved is None:
            missing.append({**location, "target": target})
            continue
        if Path(resolved).suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        digest = files.fingerprint(resolved)
        if digest is None:
            missing.append({**location, "target": target})
            continue
        by_digest[digest].append({**location, "target": target, "resolved": resolved})
    candidates = []
    for digest, uses in sorted(by_digest.items()):
        if len(uses) > 1:
            group = {"sha256": digest, "uses": uses,
                     "kind": "same_file" if len({row["resolved"] for row in uses}) == 1 else "same_bytes"}
            candidates.append({"id": core.packed(group), **group})
    return missing, candidates, sorted({row["resolved"] for uses in by_digest.values() for row in uses})


def hygiene(root, tex_paths, bib_paths=(), *, double_blind=False, files=None):
    """Read-only checks across declared files and root-confined literal dependencies."""
    files = files if files is not None else Files(root)
    labels, refs, cites, draft_markers, blind_risks = defaultdict(list), [], [], [], []
    missing_includes, figure_uses, graphics_dirs = [], [], []
    display_labels, targets = defaultdict(list), defaultdict(list)
    links, label_links = [], []
    tex_checked = set()
    pending = deque(sorted(set(tex_paths)))
    scheduled = set(pending)
    bibliography = set(bib_paths)
    while pending:
        tpath = pending.popleft()
        if Path(tpath).suffix.lower() != ".tex" or files.fingerprint(tpath) is None:
            continue
        tex_checked.add(tpath)
        source = latex_source(files.read(tpath))
        display_stack = []
        for command, target, number in latex_arguments(source, HYGIENE_COMMANDS):
            location = {"path": tpath, "line": number}
            if command in {"begin", "end"}:
                if command == "begin" and target in DISPLAY_ENVIRONMENTS:
                    display_stack.append(target)
                elif command == "end" and display_stack and target == display_stack[-1]:
                    display_stack.pop()
            elif command == "label":
                if target:
                    labels[target].append(location)
                    if display_stack or target.startswith(("fig:", "tab:")):
                        display_labels[target].append(location)
            elif command == "graphicspath":
                graphics_dirs.extend(parse_graphicspath(target))
            elif command in {"author", "affiliation", "institute"}:
                normalized = " ".join(target.split())
                if double_blind and normalized and not anonymous_metadata(target):
                    blind_risks.append({**location, "kind": "author_metadata", "excerpt": normalized[:160]})
            elif command == "includegraphics":
                figure_uses.append((tpath, location, target))
            elif command in {"hypertarget", "hyperlink"}:
                if LOCAL_DESTINATION.fullmatch(target):
                    link = {**location, "target": target}
                    if command == "hypertarget":
                        targets[target].append(location)
                    else:
                        links.append(link)
            else:
                is_bib = command in {"bibliography", "addbibresource"}
                extension = ".bib" if is_bib else ".tex"
                for name in target.split(",") if command == "bibliography" else [target]:
                    name = name.strip()
                    path = resolve_latex_target(files, tpath, name, (extension,))
                    if path is None or Path(path).suffix.lower() != extension:
                        missing_includes.append({**location, "command": command, "target": name})
                        if is_bib:
                            bibliography.add(None)
                    elif is_bib:
                        bibliography.add(path)
                    elif path not in scheduled:
                        pending.append(path)
                        scheduled.add(path)
        for number, line in enumerate(source.splitlines(), 1):
            location = {"path": tpath, "line": number}
            for pattern, rows in ((REF_CMD, refs), (CITE_CMD, cites)):
                for match in pattern.finditer(line):
                    rows.extend({**location, "key": key.strip()} for key in match.group(1).split(",") if key.strip())
            label_links.extend({**location, "target": match[1].strip()} for match in HYPERREF_LABEL.finditer(line)
                               if LOCAL_DESTINATION.fullmatch(match[1].strip()))
            for match in DRAFT_MARKER.finditer(line):
                draft_markers.append({**location, "marker": match.group(0)})
            if double_blind:
                if ACK_FUNDING.search(line):
                    blind_risks.append({**location, "kind": "acknowledgment_or_funding",
                                        "excerpt": line.strip()[:160]})
                for match in IDENTITY_URL.finditer(line):
                    if "anonymous" not in match.group(0).lower():
                        blind_risks.append({**location, "kind": "identifying_url",
                                            "excerpt": match.group(0)[:160]})
                for match in EMAIL_ADDR.finditer(line):
                    addr = match.group(0).lower()
                    if "anonymous" not in addr and not addr.endswith("@example.com"):
                        blind_risks.append({**location, "kind": "email_address",
                                            "excerpt": match.group(0)[:160]})
    unique_graphics_dirs = tuple(dict.fromkeys(graphics_dirs))
    missing_figures, repeated_figures, figures = figure_hygiene(files, figure_uses, unique_graphics_dirs)
    unresolved_links = ([{**row, "command": "hyperlink"} for row in links if row["target"] not in targets]
                        + [{**row, "command": "hyperref"} for row in label_links if row["target"] not in labels])
    duplicate_destinations = [{"target": target, "locations": locations} for target, locations in sorted(targets.items())
                              if len(locations) > 1]
    bib_checked = [path for path in sorted(bibliography - {None}) if files.fingerprint(path) is not None]
    bibkeys, bib_findings = bibtex_hygiene.inspect(files, bib_checked, {row["key"] for row in cites})
    bibliographies_complete = bool(bib_checked) and len(bib_checked) == len(bibliography)
    unresolved_refs = [row for row in refs if row["key"] not in labels]
    unresolved_citations = ([row for row in cites if row["key"] != "*" and row["key"] not in bibkeys]
                            if bibliographies_complete else [])
    cited_displays = {row["key"] for row in refs} | {row["target"] for row in label_links}
    unreferenced_displays = [{"key": key, "locations": locations}
                             for key, locations in sorted(display_labels.items()) if key not in cited_displays]
    duplicate_labels = [{"key": key, "locations": locations} for key, locations in sorted(labels.items())
                        if len(locations) > 1]
    result = {
        "checked_tex_files": sorted(tex_checked),
        "checked_bib_files": bib_checked,
        "checked_figure_files": figures,
        "bibliographies_complete": bibliographies_complete,
        "unresolved_refs": unresolved_refs,
        "unresolved_citations": unresolved_citations,
        "unreferenced_display_labels": unreferenced_displays,
        **bib_findings,
        "draft_markers": draft_markers,
        "duplicate_labels": duplicate_labels,
        "missing_figures": missing_figures,
        "figure_reuse_candidates": repeated_figures,
        "figure_reuse_status": "review_required" if repeated_figures else "clear",
        "unresolved_hyperlinks": unresolved_links,
        "duplicate_hypertargets": duplicate_destinations,
        "missing_includes": missing_includes,
        "double_blind_checked": double_blind,
    }
    if double_blind:
        result["double_blind_risks"] = blind_risks
    result["status"] = ("issues_found" if any((unresolved_refs, unresolved_citations, draft_markers,
                                            duplicate_labels, missing_figures, missing_includes, blind_risks,
                                            unresolved_links, duplicate_destinations, repeated_figures,
                                            unreferenced_displays, bib_findings["duplicate_bib_keys"],
                                            bib_findings["incomplete_bib_entries"]))
                        else "clean")
    return result
