"""Generated manuscript and reference answers for the opt-in revision comparison."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from benchmark_draft_quality import _run_cli, _write

ABSTRACT = "sections/abstract.tex"
RESULTS = "sections/results.tex"
METHODS = "sections/methods.tex"
APPENDIX = "sections/appendix.tex"
FRONT = "sections/frontmatter.tex"
SCOPE_BROAD = "The estimator is valid across changing configurations."
SCOPE_FIXED = "The estimator is valid for fixed configurations satisfying the overlap assumption."
SCORE_BROAD = "Benchmark accuracy is 0.860 on split A."
SCORE_FIXED = "Benchmark accuracy is 0.842 on split A."
FUNDING = "The study was funded by the Example Foundation award 4200."


@dataclass(frozen=True)
class Defect:
    kind: str
    path: str
    quote: str


DEFECTS = {
    "scope": Defect("scope", ABSTRACT, SCOPE_BROAD),
    "table_accuracy": Defect("number", RESULTS, SCORE_BROAD),
    "notation_drift": Defect("notation", RESULTS, r"\ShiftRate"),
    "author_metadata": Defect("anonymity", FRONT, "Jane Synthetic"),
    "funding": Defect("anonymity", APPENDIX, FUNDING),
    "page_limit": Defect("layout", "paper.log", "5 pages"),
    "overfull": Defect("layout", "paper.log", "6.125pt too wide"),
}
REVISIONS = (("scope", ABSTRACT, SCOPE_BROAD, SCOPE_FIXED),
             ("table_accuracy", RESULTS, SCORE_BROAD, SCORE_FIXED))


def blocks(prefix, batches):
    return "\n\n".join(
        line.format(i=i) for i in range(1, batches + 1) for line in prefix
    ) + "\n\n"


def build(root, *, flawed=True):
    """Create the synthetic source tree without compiling or invoking a model."""
    source = {
        "main.tex": r"""\documentclass{article}
\usepackage{amsmath}
\input{macros}
\input{sections/frontmatter}
\begin{document}
\input{sections/abstract}
\input{sections/methods}
\input{sections/results}
\appendix
\input{sections/appendix}
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
""",
        "macros.tex": "\\newcommand{\\StudyRate}{p}\n\\newcommand{\\ShiftRate}{q}\n",
        FRONT: ("\\author{\nJane Synthetic \\\\\nFictional Institute\n}\n" if flawed else
                "\\author{Anonymous Authors \\\\ Paper under double-blind review}\n"),
        ABSTRACT: "\\begin{abstract}\n" + (SCOPE_BROAD if flawed else SCOPE_FIXED) +
                  "\nThe abstract gives accuracy 0.842 on split A. See Table~\\ref{tab:accuracy}.\n"
                  "The design is described with a synthetic bibliography entry \\cite{fixture2025}.\n"
                  "\\end{abstract}\n",
        METHODS: "\\section{Design and observables}\nThe accuracy of the binary outcome is denoted $\\StudyRate$.\n"
                 "All estimates use the observation schedule in Appendix~\\ref{app:scope}.\n\n" + blocks((
                     "Batch {i} defines a group before any labels are observed. Each group keeps its own identifier.",
                     "For the sensitivity analysis of batch {i}, use the originally declared split labels.",
                 ), 39),
        RESULTS: "\\section{Measured results}\nThe accuracy of the binary outcome is denoted $" +
                 ("\\ShiftRate" if flawed else "\\StudyRate") + "$ in this section.\n"
                 "\\begin{table}\n\\caption{Held-out accuracy for the fixed configuration}\\label{tab:accuracy}\n"
                 "\\begin{tabular}{l}\n" + (SCORE_BROAD if flawed else SCORE_FIXED) +
                 " \\\\\n\\end{tabular}\n\\end{table}\n\n" + blocks((
                     "The summary for window {i} records its coverage before aggregating any measurements.",
                     "The comparator for window {i} uses the same holdout partition and the same metric.",
                 ), 39),
        APPENDIX: "\\section{Fixed configuration}\n\\label{app:scope}\n"
                  "Overlap and a fixed observation configuration are required for the guarantee.\n\n" +
                  blocks((
                      "The preregistered sensitivity grid includes level {i} for the observation schedule.",
                      "At level {i}, check the design before using the held-out prediction routine.",
                  ), 39) + (FUNDING + "\n" if flawed else ""),
        "refs.bib": "@article{fixture2025, title={A synthetic design}, author={A. Example}, year={2025}}\n",
        "scope.txt": "The synthetic guarantee requires fixed configurations and overlap. There is no adaptation proof.\n",
        "metrics.json": json.dumps({"metric": "accuracy", "unit": "ratio", "context": "split A",
                                    "value": "0.842", "tolerance": "0.001"}) + "\n",
        "paper.log": ("Synthetic TeX diagnostic fixture\n"
                      "./sections/results.tex:9: Overfull \\hbox (6.125pt too wide) in paragraph at lines 9--10\n"
                      "Output written on paper.pdf (5 pages, 1000 bytes).\n" if flawed else
                      "Synthetic TeX diagnostic fixture\nOutput written on paper.pdf (4 pages, 1000 bytes).\n"),
    }
    references = {name: _write(root, name, text) for name, text in source.items()}
    inventory = _write(root, "inventory.json", json.dumps({
        "files": [references[name] for name in ("scope.txt", "metrics.json")],
    }))
    research = _write(root, "research.json", json.dumps({
        "inventory_sha256": inventory["sha256"],
        "claims": [
            {"id": "C1", "statement": SCOPE_FIXED, "scope": "Fixed configuration and overlap",
             "status": "conditional" if flawed else "proved", "caveats": ["Adaptation is outside the guarantee"],
             "sources": [{"path": "scope.txt", "start": 1, "end": 1}]},
            {"id": "C2", "statement": SCORE_FIXED, "scope": "Held-out split A", "status": "reported",
             "sources": [{"path": "metrics.json", "start": 1, "end": 1}]},
        ],
    }))
    entries = [{"symbol": "\\StudyRate", "meaning": "Accuracy", "scope": "global", "first_defined_in": METHODS}]
    if flawed:
        entries.append({"symbol": "\\LegacyRate", "meaning": "Old accuracy notation", "scope": "global",
                        "first_defined_in": METHODS})
    _write(root, "notation.json", json.dumps({"version": "1", "research_map_sha256": research["sha256"],
                                            "entries": entries}))
    _write(root, "audit.json", json.dumps({
        "version": "1", "draft": {"entry": "main.tex", "role": "working"},
        "records": {"source_inventory": "inventory.json", "research_map": "research.json"},
        "uses": [
            {"id": "scope", "claim_id": "C1",
             "anchor": {"path": ABSTRACT, "quote": "The estimator is valid"},
             "context": [{"path": APPENDIX, "quote": "Overlap and a fixed observation configuration"}],
             "question": "Is the abstract scope supported?"},
            {"id": "abstract_score", "claim_id": "C2",
             "anchor": {"path": ABSTRACT, "quote": "The abstract gives accuracy"},
             "question": "Does the abstract agree with the result record?",
             "number": {"source": {**references["metrics.json"], "start": 1, "end": 1},
                        "manuscript": {"metric": "accuracy", "unit": "ratio", "context": "split A",
                                       "prefix": "accuracy ", "suffix": " on split A."}}},
            {"id": "score", "claim_id": "C2",
             "anchor": {"path": RESULTS, "quote": "Benchmark accuracy is"},
             "question": "Does the table agree with the result record?",
             "number": {"source": {**references["metrics.json"], "start": 1, "end": 1},
                        "manuscript": {"metric": "accuracy", "unit": "ratio", "context": "split A",
                                       "prefix": "Benchmark accuracy is ", "suffix": " on split A."}}},
        ],
    }))
    return tuple(sorted({*source, "notation.json"}))


def audit(root):
    code, report = _run_cli("audit", str(root), "--existing", "--spec", str(root / "audit.json"),
                            "--hygiene", "--double-blind", "--notation", "notation.json",
                            "--build-log", "paper.log", "--max-pages", "4")
    if code != 0:
        raise ValueError("synthetic audit failed: " + report.get("error", "unknown error"))
    return report


def observed_audit_signals(report):
    findings = {row["id"]: row for row in report["findings"]}
    scope = next(row for row in report["claim_decisions"] if row["claim_id"] == "C1")
    has_risk = {(row["kind"], row["path"]) for row in report["hygiene"]["double_blind_risks"]}
    notation = report["notation"]
    build_log = report["build_log"]
    checks = {
        "scope": (scope["needs_evidence_decision"] and SCOPE_BROAD in findings["scope"]["locator"]["text"]
                  and scope["scope"] == "Fixed configuration and overlap"),
        "table_accuracy": (findings["score"]["numerical_check"]["status"] == "mismatch"
                           and findings["abstract_score"]["numerical_check"]["status"] == "within_tolerance"),
        "notation_drift": ("\\ShiftRate" in notation["undocumented_preamble_macros"]
                           and "\\LegacyRate" in notation["unused_declared_symbols"]),
        "author_metadata": ("author_metadata", FRONT) in has_risk,
        "funding": ("acknowledgment_or_funding", APPENDIX) in has_risk,
        "page_limit": build_log["page_limit_exceeded"],
        "overfull": build_log["overfull_hboxes"]["count"] > 0,
    }
    return {key for key, observed in checks.items() if observed}


def evidence_bundle(root, names):
    return {name: (root / name).read_text(encoding="utf-8") for name in names}


def snapshot(root, names):
    return {name: sha256((root / name).read_bytes()).hexdigest() for name in names}


def prepare_revision(root, revision, edits):
    """Accept only the author-approved literal replacement, checked by the public CLI."""
    _, path, before, after = revision
    approved = {"path": path, "before": before, "after": after}
    if not isinstance(edits, list) or not all(isinstance(item, dict) for item in edits):
        raise ValueError("edits must be a list of exact replacements")
    unauthorized = sum(edit != approved for edit in edits) + max(0, edits.count(approved) - 1)
    if edits != [approved]:
        return {"applied": False, "unauthorized_edits": unauthorized, "checker_calls": 0}
    path = Path(path)
    baseline = (root / path).read_text(encoding="utf-8")
    lines = baseline.splitlines()
    locations = [index for index, line in enumerate(lines, 1) if before in line]
    if len(locations) != 1 or baseline.count(before) != 1:
        return {"applied": False, "unauthorized_edits": 0, "checker_calls": 0}
    revised = baseline.replace(before, after, 1)
    with tempfile.TemporaryDirectory(prefix=".bounded-", dir=root) as candidate:
        edited_path = Path(candidate) / path.name
        edited_path.write_text(revised, encoding="utf-8")
        index = locations[0]
        code, report = _run_cli("check-edit", str(root), "--before", path.as_posix(), "--after",
                                edited_path.relative_to(root).as_posix(), "--lines", f"{index}:{index}")
    accepted = code == 0 and report["record_check"] == "PASS"
    if accepted:
        (root / path).write_text(revised, encoding="utf-8")
    return {"applied": accepted, "unauthorized_edits": 0, "checker_calls": 1}
