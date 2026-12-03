"""Synthetic LaTeX, evidence and provider records for manuscript audit."""

import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from manuscript_audit import audit, hygiene
from workflow_state import digest


class AuditTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.latex = (r"\label{claim}\cite{fixture}" + "\nSufficiency is asserted.\n"
                      + r"\label{figure}\includegraphics{output.txt}" + "\nScore: 1.20 points.\n")
        self.put("paper.tex", self.latex)
        proof = self.put("proof.txt", "Only necessity is shown.\n")
        self.inventory = {"files": [proof]}
        self.mapped = {"claims": [{"id": "C1", "statement": "Necessary condition", "scope": "Scenario A",
                                   "sources": [{"path": "proof.txt", "start": 1, "end": 1}]}]}
        self.claim = {"id": "statement", "claim_id": "C1", "question": "Does necessity imply sufficiency here?",
                      "anchor": {"path": "paper.tex", "label": "claim", "start": 1, "end": 2}}
        record = {"metric": "score", "unit": "points", "context": "scenario A",
                  "value": "1.204", "tolerance": "0.005"}
        number = {"source": {**self.put("number.json", json.dumps(record)), "start": 1, "end": 1},
                  "manuscript": {**record, "prefix": "Score: ", "suffix": " points."}}
        outputs = [{"role": role, **self.put(name, value)} for role, name, value in
                   [("data", "data.txt", "fictional data"), ("code", "producer.py", "pass"),
                    ("config", "config.json", "{}"), ("output", "output.txt", "1.20")]]
        self.run = {"version": "1", "run_id": "run-a", "code_version": "synthetic-a",
                    "parameters": {}, "files": outputs}
        self.figure = {"id": "caption", "claim_id": "C1", "question": "Does the caption describe scenario A?",
                       "anchor": {"path": "paper.tex", "label": "figure", "start": 3, "end": 4}, "number": number,
                       "run": {"kind": "figure", "run_id": "run-a", "output": "output.txt",
                               "manifest": self.put("run.json", json.dumps(self.run))}}

    def put(self, name, value):
        path = self.root / name
        path.write_text(value, encoding="utf-8")
        return {"path": name, "sha256": digest(path)}

    def report(self, *uses, root=None):
        return audit(root or self.root, self.inventory, self.mapped, {"version": "1", "uses": list(uses)})

    def test_stale_caption_runs_and_evidence_have_distinct_statuses(self):
        reports = self.report(self.claim, self.figure)["findings"]
        self.assertEqual(reports[0]["semantic_review"]["status"], "needs_author_review")
        self.assertIn("necessity", reports[0]["evidence"][0]["text"])
        self.assertEqual(reports[1]["numerical_check"]["status"], "within_tolerance")
        self.assertEqual(reports[1]["run"]["status"], "verified_files")
        self.put("paper.tex", self.latex.replace("1.20", "1.19"))
        self.assertEqual(self.report(self.figure)["findings"][0]["status"], "mismatch")
        same_number = {**self.run, "run_id": "run-b"}
        self.figure["run"]["manifest"] = self.put("run.json", json.dumps(same_number))
        self.put("paper.tex", self.latex)
        finding = self.report(self.figure)["findings"][0]
        self.assertEqual(finding["run"]["run_id"], "run-b")
        self.assertEqual(finding["status"], "unverified")
        (self.root / "run.json").unlink()
        self.assertEqual(self.report(self.figure)["findings"][0]["run"]["manifest"]["status"], "missing")
        self.put("proof.txt", "Different proposition")
        self.assertEqual(self.report(self.claim)["findings"][0]["evidence"][0]["status"], "changed")
        (self.root / "proof.txt").unlink()
        self.assertEqual(self.report(self.claim)["findings"][0]["evidence"][0]["status"], "missing")

    def test_audit_is_relocatable_and_read_only(self):
        before = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in self.root.iterdir()}
        expected = self.report(self.claim, self.figure)
        self.assertEqual(expected, self.report(self.claim, self.figure))
        self.assertEqual(before, {path.name: digest(path) for path in self.root.iterdir()})
        new = self.root / "迁移 project"
        shutil.copytree(self.root, new)
        self.assertEqual(expected, self.report(self.claim, self.figure, root=new))

    def test_missing_ambiguous_and_unsupported_latex_are_unverified(self):
        for text, reason in [(self.latex.replace(r"\label{claim}", ""), "0 matches"),
                             (self.latex + r"\label{claim}", "2 matches"),
                             (self.latex + r"\newcommand{\fake}{dummy}", "unsupported LaTeX")]:
            self.put("paper.tex", text)
            finding = self.report(self.claim)["findings"][0]
            self.assertEqual(finding["status"], "unverified")
            self.assertIn(reason, finding["diagnostic"])

    def test_citation_review_is_tied_to_exact_passage_versions_and_access(self):
        source = self.put("original.txt", "Only necessity in scenario A.\n")
        citation = {"identity": "Synthetic source", "source_version": "v1", "access": "full_text",
                    "key": "fixture", "proposed_support": "partial", "question": "Does the source show sufficiency?",
                    "passage": {**source, "start": 1, "end": 1}}
        use = {**self.claim, "citation": citation}
        first = self.report(use)["findings"][0]["citation"]
        self.assertEqual(first["status"], "needs_author_review")
        for verdict in ("full", "partial", "background", "conflict"):
            citation["author_review"] = {"support": verdict, "review_sha256": first["review_sha256"],
                                         "message_ref": "synthetic only", "quote": "Synthetic decision"}
            result = self.report(use)["findings"][0]["citation"]
            self.assertEqual(result["status"], "author_reviewed")
            self.assertEqual(result["author_review"]["support"], verdict)
        self.put("paper.tex", self.latex.replace("Sufficiency is asserted", "Necessity is asserted"))
        self.assertEqual(self.report(use)["findings"][0]["citation"]["status"], "recheck")
        for level in ("abstract", "inaccessible"):
            citation["access"] = level
            self.assertEqual(self.report(use)["findings"][0]["citation"]["status"], "unverified")

    def test_preamble_notation_macros_and_code_only_runs_are_supported(self):
        manuscript = (
            "\\documentclass{article}\n"
            "\\newcommand{\\E}{\\mathbb{E}}\n"
            "\\begin{document}\n"
            "\\label{claim}\\cite{fixture} Bound on $\\E[X]$ holds.\n"
            "\\begin{verbatim}\nraw code\n\\end{verbatim}\n"
            "\\label{figure}\\includegraphics{output.txt}\n"
            "Score: 1.20 points.\n"
            "\\end{document}\n"
        )
        self.put("paper.tex", manuscript)
        claim = {**self.claim, "anchor": {"path": "paper.tex", "label": "claim", "start": 4, "end": 4}}
        code_only_run = {**self.run, "files": [r for r in self.run["files"] if r["role"] in {"code", "output"}]}
        figure = {**self.figure, "anchor": {"path": "paper.tex", "label": "figure", "start": 8, "end": 9},
                  "run": {**self.figure["run"], "manifest": self.put("run.json", json.dumps(code_only_run))}}
        findings = self.report(claim, figure)["findings"]
        self.assertEqual(findings[0]["status"], "mechanical_checks_complete")
        self.assertEqual(findings[0]["locator"]["preamble_macros_used"], [r"\E"])
        self.assertEqual(findings[1]["status"], "mechanical_checks_complete")
        self.assertEqual(findings[1]["run"]["status"], "verified_files")
        self.assertNotIn("preamble_macros_used", findings[1]["locator"])

        # Redefining protected commands in preamble or overlapping verbatim remains rejected.
        for bad_tex, start, end in [
            (manuscript.replace(r"\newcommand{\E}{\mathbb{E}}", r"\renewcommand{\label}[1]{}"), 4, 4),
            (manuscript, 4, 6),
        ]:
            self.put("paper.tex", bad_tex)
            bad_claim = {**self.claim, "anchor": {"path": "paper.tex", "label": "claim", "start": start, "end": end}}
            finding = self.report(bad_claim)["findings"][0]
            self.assertEqual(finding["status"], "unverified")
            self.assertIn("unsupported LaTeX", finding["diagnostic"])

    def test_hygiene_reports_orphaned_displays_and_bibliographic_metadata(self):
        from manuscript_audit import hygiene

        self.put("paper.tex", "\\input{section}\n\\bibliography{refs,extra}\n"
                 "\\autoref{visible} \\cite[see]{dup,partial,child}\n")
        self.put("section.tex", "\\begin{figure*}\n\\label{visible}\n\\end{figure*}\n"
                 "\\begin{table}\n\\label{forgotten}\n\\end{table}\n\\label{fig:prefix}\n")
        self.put("refs.bib", "% @article{ghost,title={Comment}}\n"
                 "@article{dup,title={Synthetic, nested {example}}, author={A. Example}, year=2000}\n"
                 '@article(partial, title="Synthetic, quoted title", author="A. Example")\n'
                 '@incollection{child, title={Synthetic chapter}, author={B. Example}, crossref={parent}}\n'
                 "@book{parent,title={Book},author={C. Example},year=2001}\n")
        self.put("extra.bib", "@string{stem=\"Synthetic\"}\n"
                 "@article{dup,title=stem,author={A. Example},year={2000}}\n"
                 "@article{unused,title={Other work},author={D. Example},year={2002}}\n")
        report = hygiene(self.root, ["paper.tex"])
        self.assertEqual(report["status"], "issues_found")
        self.assertEqual(report["unresolved_refs"], [])
        self.assertEqual(report["unresolved_citations"], [])
        self.assertEqual([item["key"] for item in report["unreferenced_display_labels"]],
                         ["fig:prefix", "forgotten"])
        self.assertEqual(report["duplicate_bib_keys"], [{"key": "dup", "locations": [
            {"path": "extra.bib", "line": 2}, {"path": "refs.bib", "line": 2}]}])
        self.assertEqual(report["incomplete_bib_entries"], [
            {"key": "partial", "path": "refs.bib", "line": 3, "missing_fields": ["year"]}])
        self.assertEqual(report["unused_bib_keys"], ["parent", "unused"])

        self.put("paper.tex", "\\input{section}\n\\bibliography{refs}\n"
                 "\\cref{visible,forgotten,fig:prefix} \\cite {child}\n")
        clean = hygiene(self.root, ["paper.tex"])
        self.assertEqual(clean["status"], "clean")
        self.assertEqual(clean["unreferenced_display_labels"], [])
        self.assertEqual(clean["incomplete_bib_entries"], [])
        self.assertEqual(clean["unused_bib_keys"], ["dup", "parent", "partial"])

    def test_hygiene_detects_missing_refs_cites_draft_markers_and_double_blind_leaks(self):
        from manuscript_audit import hygiene
        self.put("refs.bib", "@article{known,title={Synthetic},author={A. Example},year={2001}}\n")
        clean_tex = (
            "\\documentclass{article}\n"
            "\\author{Anonymous Author(s)}\n"
            "\\begin{document}\n"
            "\\label{sec:a}See Section~\\ref{sec:a} and \\cite{known}.\n"
            "\\end{document}\n"
        )
        self.put("clean.tex", clean_tex)
        ok_report = hygiene(self.root, ["clean.tex"], ["refs.bib"], double_blind=True)
        self.assertEqual(ok_report["status"], "clean")
        self.assertEqual(ok_report["double_blind_risks"], [])

        leaky_tex = (
            "\\documentclass{article}\n"
            "\\author{Jane Example}\n"
            "\\begin{document}\n"
            "\\label{sec:a}See \\ref{sec:missing}, \\cite{unknown}, TODO fix.\n"
            "Code at https://github.com/example-org/repo and funded by NSF Grant 12345.\n"
            "Contact jane@university.edu.\n"
            "\\end{document}\n"
        )
        self.put("leaky.tex", leaky_tex)
        bad_report = hygiene(self.root, ["leaky.tex"], ["refs.bib"], double_blind=True)
        self.assertEqual(bad_report["status"], "issues_found")
        self.assertEqual([r["key"] for r in bad_report["unresolved_refs"]], ["sec:missing"])
        self.assertEqual([r["key"] for r in bad_report["unresolved_citations"]], ["unknown"])
        self.assertEqual([r["marker"] for r in bad_report["draft_markers"]], ["TODO"])
        kinds = {r["kind"] for r in bad_report["double_blind_risks"]}
        self.assertEqual(kinds, {"author_metadata", "acknowledgment_or_funding", "identifying_url", "email_address"})

    def test_hygiene_handles_graphicspath_and_editor_or_date_bib_entries(self):
        (self.root / "figs").mkdir()
        (self.root / "assets").mkdir()
        self.put("figs/chart.png", "PNG")
        self.put("assets/diagram.pdf", "%PDF-1.4\n")
        self.put("preamble.tex", "\\graphicspath{{figs/}{assets/}{../outside/}}\n")
        self.put("refs.bib", (
            "@proceedings{ed2025, editor={A. Editor}, title={Workshop}, year={2025}}\n"
            "@article{dt2025, author={B. Author}, title={Biblatex Entry}, date={2025-05-01}}\n"
            "@article{bad_art, editor={Only Editor}, title={Article Needs Author}, year={2025}}\n"
            "@book{bad_book, editor={C. Editor}, year={2025}}\n"
            "@misc{no_date, author={D. Author}, title={Undated}}\n"
        ))
        self.put("main.tex", (
            "\\input{preamble}\n"
            "\\begin{document}\n"
            "\\cite{ed2025,dt2025,bad_art,bad_book,no_date}\n"
            "\\includegraphics{chart}\n"
            "\\includegraphics{diagram.pdf}\n"
            "\\includegraphics{absent_plot}\n"
            "\\bibliography{refs}\n"
            "\\end{document}\n"
        ))
        report = hygiene(self.root, ["main.tex"])
        self.assertEqual([r["target"] for r in report["missing_figures"]], ["absent_plot"])
        incomplete = {r["key"]: r["missing_fields"] for r in report["incomplete_bib_entries"]}
        self.assertEqual(incomplete, {
            "bad_art": ["author"],
            "bad_book": ["title"],
            "no_date": ["year"],
        })
