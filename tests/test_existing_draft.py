"""Exercise existing draft audits through the supported CLI with synthetic inputs."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "framework.py"


class ExistingDraftTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manuscript = (
            "\\documentclass{article}\n\\begin{document}\n\n"
            "First claim. The result holds in the named setting \\cite{prior}.\n\n"
            "Second claim. The comparison uses a fixed input \\cite{prior}.\n\n"
            "The named setting fixes the preparation.\n\n"
            "An unrelated note.\n\n\\end{document}\n")
        self.put("paper.tex", self.manuscript)
        self.put("prior.txt", "The synthetic result is conditional on the preparation.\n")
        self.spec = {"version": "1", "draft": {"entry": "paper.tex", "role": "frozen"},
                     "uses": [self.use("first", "First claim."), self.use("second", "Second claim.")]}
        self.spec["uses"][0]["context"] = [{"path": "paper.tex", "quote": "The named setting"}]

    def put(self, name, content):
        path = self.root / name
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return {"path": name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    def use(self, name, quote):
        return {"id": name, "anchor": {"path": "paper.tex", "quote": quote},
                "question": "Does the source support this synthetic passage?",
                "citation": {"identity": "Synthetic source", "source_version": "v1", "access": "full_text",
                             "key": "prior", "question": "Are the scopes compatible?", "proposed_support": "full",
                             "passage": {**self.put("prior.txt", "The synthetic result is conditional on the preparation.\n"),
                                         "start": 1, "end": 1}}}

    def command(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), args[0], str(self.root), *args[1:]],
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return json.loads(result.stdout or result.stderr)

    def audit(self, *args):
        self.put("spec.json", json.dumps(self.spec))
        return self.command("audit", "--existing", "--spec", str(self.root / "spec.json"), *args)

    def test_review_profile_can_reuse_a_declared_evidence_spec(self):
        baseline = self.audit("--hygiene", "--ladder", "--wording")
        review = self.audit("--review", "--contribution", "theory")
        brief = review.pop("review_brief")
        self.assertIn("theory", {item["id"] for item in brief["principles"]})
        self.assertEqual(review["ladder"]["metrics"]["skim_positions"]["skim_path_profile"], "theory")
        self.assertEqual(review["findings"], baseline["findings"])
        self.assertEqual(review["record_versions"], baseline["record_versions"])
        self.assertEqual(review["draft"], baseline["draft"])
        self.assertFalse((self.root / "workflow-state.json").exists())

    def test_incremental_review_tracks_changes_to_selected_text_and_context(self):
        report = self.audit()
        self.assertEqual(report["draft"]["role"], "frozen")
        self.assertFalse((self.root / "workflow-state.json").exists())
        for use, finding in zip(self.spec["uses"], report["findings"]):
            use["citation"]["author_review"] = {"review_sha256": finding["citation"]["review_sha256"],
                                                  "support": "full", "message_ref": "fixture", "quote": "fixture"}
        self.put("previous.json", json.dumps(self.audit()))
        args = ("--previous", str(self.root / "previous.json"))
        moved = "\n" + self.manuscript.replace("An unrelated note.", "A changed note.")
        self.put("paper.tex", moved)
        after = self.audit(*args)
        self.assertNotEqual(after["draft"]["source_sha256"], report["draft"]["source_sha256"])
        self.assertEqual(after["recheck"], [])
        self.assertEqual([row["citation"]["status"] for row in after["findings"]], ["author_reviewed"] * 2)
        self.put("paper.tex", moved.replace("fixes the preparation", "allows a moving preparation"))
        after = self.audit(*args)
        self.assertEqual([row["id"] for row in after["recheck"]], ["first"])
        self.assertEqual(after["findings"][0]["citation"]["status"], "recheck")

    def test_readiness_reuses_pinned_research_records_and_delivery_checks_bytes(self):
        claim = {"id": "C1", "statement": "Fixture claim", "scope": "Fixed preparation", "status": "conditional",
                 "sources": [{"path": "prior.txt", "start": 1, "end": 1}]}
        inventory = {"files": [self.spec["uses"][0]["citation"]["passage"]]}
        summary = self.put("inventory.json", json.dumps(inventory))
        self.put("map.json", json.dumps({"inventory_sha256": summary["sha256"], "claims": [claim]}))
        self.spec["records"] = {"source_inventory": "inventory.json", "research_map": "map.json"}
        for use in self.spec["uses"]:
            use["claim_id"] = "C1"
        report = self.audit()
        self.assertTrue(report["claim_decisions"][0]["needs_evidence_decision"])
        pdf = self.put("delivery.pdf", b"%PDF-1.4\n% synthetic bytes for the fingerprint contract\n")
        self.spec["delivery"] = {"source_sha256": report["draft"]["source_sha256"], "pdf": pdf}
        self.assertEqual(self.audit()["delivery"]["status"], "matched_records")
        self.put("paper.tex", self.manuscript.replace("An unrelated note.", "A newer note."))
        delivery = self.audit()["delivery"]
        self.assertEqual(delivery["status"], "unverified")
        self.assertFalse(delivery["source_matches"])
        self.put("paper.tex", self.manuscript)
        self.put("delivery.pdf", b"%PDF-1.4\n% different synthetic bytes\n")
        self.assertEqual(self.audit()["delivery"]["pdf"]["status"], "changed")

    def test_audit_markdown_shows_passage_beside_versioned_claim(self):
        source = self.spec["uses"][0]["citation"]["passage"]
        inventory = self.put("inventory.json", json.dumps({"files": [source]}))
        self.put("map.json", json.dumps({"inventory_sha256": inventory["sha256"], "claims": [{
            "id": "C1", "statement": "Synthetic claim", "status": "conditional",
            "scope": "Finite preparations only", "caveats": ["Bound needs condition A | B"],
            "sources": [{"path": "prior.txt", "start": 1, "end": 1}],
        }]}))
        self.spec["records"] = {"source_inventory": "inventory.json", "research_map": "map.json"}
        for item in self.spec["uses"]:
            item["claim_id"] = "C1"
        self.put("spec.json", json.dumps(self.spec))
        args = [sys.executable, "-B", str(SCRIPT), "audit", str(self.root), "--existing",
                "--spec", str(self.root / "spec.json"), "--render-md"]
        result = subprocess.run(args, capture_output=True, encoding="utf-8", check=True)
        first = next(line for line in result.stdout.splitlines() if line.startswith("| first |"))
        self.assertIn("| C1 | conditional | Finite preparations only | Bound needs condition A &#124; B |", first)
        self.assertIn("First claim.", first)
        self.assertFalse((self.root / "workflow-state.json").exists())

    def test_ambiguity_is_reported_and_edit_check_accepts_a_plain_source_root(self):
        self.put("paper.tex", self.manuscript.replace("An unrelated note.", "First claim."))
        self.assertIn("2 matches", self.audit()["findings"][0]["diagnostic"])
        self.put("paper.tex", self.manuscript)
        self.put("revised.tex", self.manuscript.replace("named setting", "fixed setting", 1))
        args = ("check-edit", "--before", "paper.tex", "--after", "revised.tex", "--lines", "4:4")
        self.assertEqual(self.command(*args)["record_check"], "PASS")
        self.put("revised.tex", self.manuscript.replace("An unrelated note.", "Out of scope."))
        self.assertEqual(self.command(*args, code=1)["record_check"], "FAIL")

    def test_existing_rebuttal_pins_both_drafts_and_result_without_state(self):
        old = self.put("submitted.tex", "Synthetic introduction.\nOld scoped statement.\n")
        new = self.put("revised.tex", "Synthetic introduction.\nRevised scoped statement.\n")
        result = self.put("result.txt", "Synthetic diagnostic result.")
        replies = [
            {"id": "change", "kind": "change", "change": {"before": [2, 2], "after": [2, 2]}},
            {"id": "result", "kind": "result", "result": result},
            {"id": "explain", "kind": "explanation"},
            {"id": "follow", "kind": "follow_up", "next_action": "Check a separate case"},
            {"id": "unchanged", "kind": "change", "change": {"before": [1, 1], "after": [1, 1]}},
        ]
        spec = {"version": "1", "baseline": old, "target": new,
                "comments": [{"comment": "Synthetic comment", "response": "Synthetic response", **row}
                             for row in replies]}
        path = str(self.root / "rebuttal.json")
        args = ("audit-rebuttal", "--existing", "--spec", path)
        self.put("rebuttal.json", json.dumps(spec))
        report = self.command(*args)
        self.assertEqual([row["status"] for row in report["comments"]],
                         ["needs_author_review", "needs_author_review", "needs_author_review", "open", "unverified"])
        self.assertEqual(report["comments"][1]["evidence"]["artifact"], result)
        self.assertIn("unchanged", report["comments"][-1]["diagnostic"])
        spec["comments"][0]["author_decision"] = {
            "review_sha256": report["comments"][0]["review_sha256"], "decision": "resolved",
            "message_ref": "synthetic", "quote": "Fictional approval",
        }
        self.put("rebuttal.json", json.dumps(spec))
        self.assertEqual(self.command(*args)["summary"]["resolved"], 1)
        for name, ref in (("submitted.tex", old), ("revised.tex", new)):
            original = (self.root / name).read_bytes()
            self.put(name, "Stale synthetic text")
            self.assertIn(name, self.command(*args, code=2)["error"])
            self.assertEqual(self.put(name, original), ref)
        spec["target"] = self.put("revised.tex", "Synthetic introduction.\nNewly revised statement.\n")
        self.put("rebuttal.json", json.dumps(spec))
        self.assertEqual(self.command(*args)["comments"][0]["status"], "needs_author_review")
        self.assertFalse((self.root / "workflow-state.json").exists())
        trial = subprocess.run([sys.executable, "-B", str(SCRIPT), "plan-task", "--task", "rebuttal",
                                "--goal", "Explain the synthetic change"], cwd=self.root, capture_output=True,
                               encoding="utf-8", check=True)
        self.assertEqual([row["id"] for row in json.loads(trial.stdout)["principles"]], ["rebuttal"])

    def test_rebuttal_template_pins_drafts_for_existing_audit(self):
        original = self.put("initial draft.tex", "The sample was inspected.\n")
        revised = self.put("revision.tex", "We inspected 12 synthetic samples.\n")
        flags = ("template", "--role", "rebuttal_existing", "--before", original["path"])
        self.assertIn("must be supplied together", self.command(*flags, code=2)["error"])
        self.assertIn("missing rebuttal draft",
                      self.command(*flags, "--after", "absent.tex", code=2)["error"])
        spec = self.command(*flags, "--after", revised["path"])
        self.assertEqual((spec["baseline"], spec["target"]), (original, revised))
        spec["comments"] = [{
            "id": "R1", "comment": "Report the sample size.", "response": "We state the sample size.",
            "kind": "change", "change": {"before": [1, 1], "after": [1, 1]},
        }]
        self.put("reply-check.json", json.dumps(spec))
        audit = ("audit-rebuttal", "--existing", "--spec", str(self.root / "reply-check.json"))
        row = self.command(*audit)["comments"][0]
        self.assertEqual(row["status"], "needs_author_review")
        self.assertIn("12 synthetic samples", row["evidence"]["after"]["text"])
        self.put("revision.tex", "This file changed after the spec was prepared.\n")
        self.assertIn("missing or changed", self.command(*audit, code=2)["error"])
        self.assertFalse((self.root / "workflow-state.json").exists())

    def test_double_blind_accepts_anonymous_headers_without_hiding_real_names(self):
        clean_prefix = (
            "\\author{Anonymous Authors \\\\ Paper under double-blind review}\n"
            "\\author{Anonymous Submission \\#42}\n"
            "\\affiliation{Anonymous Institution}\n"
        )
        self.put("paper.tex", clean_prefix + self.manuscript)
        self.assertEqual(self.audit("--double-blind")["hygiene"]["double_blind_risks"], [])
        for name in ("Jane Example (anonymous review)", r"Anonymous Authors \\ Jane Example"):
            with self.subTest(name=name):
                self.put("paper.tex", clean_prefix + "\\author{" + name + "}\n" + self.manuscript)
                risks = self.audit("--double-blind")["hygiene"]["double_blind_risks"]
                self.assertEqual([risk["kind"] for risk in risks], ["author_metadata"])

    def test_hygiene_follows_sources_and_handles_multiline_metadata_read_only(self):
        sections = self.root / "sections"
        sections.mkdir()
        tex = self.root / "paper.tex"
        tex.write_text(
            "\\author[Short]{\n Jane Example\\thanks{Fictional Institute}\n}\n"
            "\\input{sections/method}\n\\bibliography{refs}\n"
            "\\ref{known} \\cite{synthetic} \\label{repeat}\n"
            "\\includegraphics[width={1cm}]{omitted}\n\\includegraphics{present}\n"
            "% \\input{ignored}\n\\input{absent}\n", encoding="utf-8")
        (sections / "method.tex").write_text(
            "\\label{known}\\label{repeat}\n\\input{../paper}\n"
            "\\addbibresource{../refs.bib}\n\\affiliation{\n Fictional Institute\n}\n", encoding="utf-8")
        (self.root / "refs.bib").write_text("@article{synthetic,title={Synthetic}}\n", encoding="utf-8")
        (self.root / "present.png").write_bytes(b"synthetic figure marker")
        self.spec["uses"] = [{"id": "synthetic", "anchor": {"path": "paper.tex", "start": 1, "end": 1},
                              "question": "Check the synthetic source."}]
        self.put("spec.json", json.dumps(self.spec))
        args = ("audit", "--existing", "--spec", str(self.root / "spec.json"), "--double-blind")
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        report = self.command(*args)["hygiene"]
        self.assertEqual(report["checked_tex_files"], ["paper.tex", "sections/method.tex"])
        self.assertEqual(report["checked_bib_files"], ["refs.bib"])
        self.assertEqual(report["unresolved_refs"], [])
        self.assertEqual(report["unresolved_citations"], [])
        self.assertEqual([row["key"] for row in report["duplicate_labels"]], ["repeat"])
        self.assertEqual([row["target"] for row in report["missing_figures"]], ["omitted"])
        self.assertEqual([row["target"] for row in report["missing_includes"]], ["absent"])
        self.assertEqual(sum(row["kind"] == "author_metadata" for row in report["double_blind_risks"]), 2)
        self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}, before)
        tex.write_text("\\author{\nAnonymous\nAuthor(s)\n}\n", encoding="utf-8")
        clean = self.command(*args)["hygiene"]
        self.assertEqual(clean["status"], "clean")

    def test_notation_and_build_log_audits_from_cli(self):
        self.put("notation.tex", "\\newcommand{\\used}{A}\n\\renewcommand{\\unused}{B}\n")
        self.put("body.tex", "The quantity $\\used$ is measured.\n")
        self.put("paper.tex", self.manuscript.replace("\\begin{document}",
                 "\\input{notation}\n\\begin{document}\n\\input{body}"))
        self.put("notation.json", json.dumps({
            "version": "1", "research_map_sha256": "f" * 64,
            "entries": [{"symbol": "\\unused", "meaning": "Toy value", "scope": "global",
                         "first_defined_in": "notation.tex"}],
        }))
        log = (
            "This is pdfTeX, synthetic fixture\n"
            "./body.tex:17: Overfull \\hbox (4.125pt too wide) in paragraph at lines 17--19\n"
            "Overfull \\hbox (1.0pt too wide) detected at line 21\n"
            "LaTeX Warning: Reference 'unknown' on page 3 undefined on input line 9.\n"
            "Package natbib Warning: Citation 'uncited' on page 4 undefined on input line 11.\n"
            "LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right.\n"
            "Output written on paper.pdf (5 pages, 1545 bytes).\n"
        )
        self.put("paper.log", log)
        report = self.audit("--notation", "notation.json", "--build-log", "paper.log", "--max-pages", "4")
        self.assertEqual(report["notation"]["unused_declared_symbols"], ["\\unused"])
        self.assertEqual(report["notation"]["undocumented_preamble_macros"], ["\\used"])
        self.assertEqual(report["notation"]["status"], "informational")
        details = report["build_log"]
        self.assertEqual(details["pages"], 5)
        self.assertTrue(details["page_limit_exceeded"])
        self.assertEqual(details["overfull_hboxes"]["count"], 2)
        self.assertEqual(details["overfull_hboxes"]["worst"]["overflow_pt"], 4.125)
        self.assertEqual(details["overfull_hboxes"]["worst"]["source_lines"], [17, 19])
        self.assertEqual(details["overfull_hboxes"]["worst"]["source_file"], "./body.tex")
        self.assertEqual([r["key"] for r in details["undefined_references"]], ["unknown"])
        self.assertEqual([r["key"] for r in details["undefined_citations"]], ["uncited"])
        self.assertEqual(len(details["rerun_warnings"]), 1)
        self.assertEqual((self.root / "paper.log").read_text(), log)
        self.put("failed.log", "Synthetic incomplete engine log.")
        incomplete = self.audit("--build-log", "failed.log", "--max-pages", "4")["build_log"]
        self.assertIsNone(incomplete["pages"])
        self.assertIsNone(incomplete["page_limit_exceeded"])
        args = ("audit", "--existing", "--spec", str(self.root / "spec.json"))
        self.assertIn("requires --build-log", self.command(*args, "--max-pages", "3", code=2)["error"])
        self.assertIn("project-relative", self.command(*args, "--build-log", "../outside.log", code=2)["error"])

    def test_existing_draft_audit_supports_hygiene_and_double_blind_flags(self):
        self.put("refs.bib", "@article{prior,title={Synthetic}}\n")
        self.spec["draft"]["files"] = ["refs.bib"]
        self.put("paper.tex", "\\author{Real Name}\n" + self.manuscript + "\nTODO verify \\ref{missing}.\n")
        report = self.audit("--double-blind")
        self.assertEqual(report["hygiene"]["status"], "issues_found")
        self.assertEqual([r["key"] for r in report["hygiene"]["unresolved_refs"]], ["missing"])
        self.assertEqual([r["marker"] for r in report["hygiene"]["draft_markers"]], ["TODO"])
        self.assertEqual(report["hygiene"]["double_blind_risks"][0]["kind"], "author_metadata")

    def test_zero_spec_mechanical_audit_runs_read_only_and_rejects_bad_flags(self):
        (self.root / "figs").mkdir()
        self.put("figs/plot1.pdf", "%PDF-1.4\n")
        self.put("refs.bib", "@proceedings{proc2025,editor={E. Example},title={Synthetic},date={2025-06}}\n")
        self.put("paper.tex", (
            "\\documentclass{article}\n"
            "\\graphicspath{{figs/}}\n"
            "\\author{Anonymous Authors \\\\ Paper under double-blind review}\n"
            "\\begin{document}\n"
            "See Fig.~\\ref{fig:p1} and \\cite{proc2025}.\n"
            "\\begin{figure}\\includegraphics{plot1}\\label{fig:p1}\\end{figure}\n"
            "\\bibliography{refs}\n"
            "\\end{document}\n"
        ))
        self.put("paper.log", "Output written on paper.pdf (4 pages, 900 bytes).\n")
        report = self.command(
            "audit", "--existing", "--entry", "paper.tex",
            "--hygiene", "--double-blind", "--build-log", "paper.log", "--max-pages", "4",
        )
        self.assertEqual(report["mode"], "mechanical_only")
        self.assertEqual(report["hygiene"]["status"], "clean")
        self.assertEqual(report["hygiene"]["missing_figures"], [])
        self.assertEqual(report["hygiene"]["incomplete_bib_entries"], [])
        self.assertFalse(report["build_log"]["page_limit_exceeded"])
        self.assertFalse((self.root / "workflow-state.json").exists())
        self.assertIn("at least one check flag", self.command("audit", "--existing", "--entry", "paper.tex", code=2)["error"])
        self.assertIn("not both", self.command("audit", "--existing", "--spec", "spec.json", "--entry", "paper.tex", "--hygiene", code=2)["error"])
        self.assertIn("project-relative", self.command("audit", "--existing", "--entry", "../escape.tex", "--hygiene", code=2)["error"])
