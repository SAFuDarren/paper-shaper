"""Exercise evidence-bound statistical and release reporting through the normal draft CLI."""

import json
import unittest

import test_first_draft as fixtures


METHOD = ("We evaluated each independent input once, processed values with the fixed threshold, "
          "and computed mean error and a bootstrap interval from separate held-out inputs.")
RELEASE = ("The versioned tool bundle has a license, Python 3.11 dependency record, example input, "
           "run command, reference output, and run verification record.")
SHORTCUT = "We used the procedure as previously described."


def checked_rows(packet, anchor, path="preview.tex", source="notes.md"):
    """An intentionally explicit synthetic agent record used by gate tests."""
    bases = {
        "comparison-basis": "Compared the fixed-window threshold on paired inputs using the same error metric.",
        "analysis-units": "Each supplied independent input contributed once to the error estimate.",
        "inference": "The manuscript specified the uncertainty interval and resampling unit.",
        "analysis-trace": "Traced the reported mean to the held-out input and checked the error calculation.",
        "method-reproduction": "Matched the processing step and fixed threshold to the supplied procedure.",
        "selection-validation": "The held-out group was not used to choose the threshold.",
        "analysis-plan": "The fixture's documented threshold and endpoint were frozen before validation.",
        "tool-package": "The run record identified the release, license, supported interpreter and invocation.",
        "reproduction-run": "The reference output matches the recorded execution on the example input.",
        "resource-report": "Checked the version and permissions of the reported input resource.",
        "dome": "Checked the independent split and the stated optimization and evaluation conditions.",
        "aime": "Checked report metadata, objective, material access and run record.",
        "bioimage-report": "Traced the fixture imaging source, preprocessing and held-out labels.",
        "transparency": "Compared the deposit availability and verification statements with the applicable policy.",
    }
    return [{**row, "status": "verified", "basis": bases[row["id"]],
             "anchors": [{"path": path, "quote": anchor}],
             "sources": [{"path": source, "start": 1, "end": 1}]}
            for row in packet["readback_template"].get("reporting_checks", [])]


class DraftReporting(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.FirstDraft()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.notes.write_text(METHOD + "\n" + RELEASE + "\n", encoding="utf-8")
        self.brief = self.fixture.brief()
        self.brief["claims"][0].update(kind="empirical")
        self.entry = ("--entry", self.fixture.paper.name)

    def scan(self, description, *, compact=True):
        paper = fixtures.PAPER.replace(r"\section{A fixed window controls drift}",
                                       "\\section{Methods}\n" + description + "\n\n" +
                                       r"\section{A fixed window controls drift}")
        self.fixture.paper.write_text(paper, encoding="utf-8")
        return self.fixture.check(self.brief, *self.entry, *(["--compact"] if compact else []))

    def review(self, packet, rows=None, *, code=0):
        record = packet["readback_template"].copy()
        record["readings"]["skim_path"].update(problem="Error", claim="Fixed only", evidence="Theorem",
                                               matches_l0=True, quoted_passages=["fixed distribution"])
        for item in record["judgments"]:
            item.update(support="supported", reason="Fictional support judgment for the gate test.")
        record.pop("reporting_checks", None)
        if rows is not None:
            record["reporting_checks"] = rows
        path = self.fixture.root / "reading.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        return self.fixture.check(self.brief, *self.entry, "--readback", path, "--compact", code=code)

    def test_empirical_guidance_is_preserved_and_global_support_cannot_waive_it(self):
        planned = self.fixture.check(self.brief, "--compact")
        audit = self.scan(SHORTCUT)
        groups = {"stat-report", "selection", "compare", "analysis-plan"}
        self.assertTrue(groups <= audit["editorial_checks"].keys())
        before = {row["id"] for row in planned["reporting_evidence"]["requirements"]}
        after = {row["id"] for row in audit["reporting_evidence"]["requirements"]}
        self.assertTrue({"method-reproduction", "analysis-units", "inference", "analysis-trace",
                         "selection-validation", "analysis-plan", "comparison-basis"} <= after)
        self.assertTrue(before <= after)
        unchecked = self.review(audit)
        self.assertEqual(unchecked["action"], "revise")
        self.assertEqual({row["id"] for row in unchecked["reporting_evidence"]["pending"]}, after)
        shortcut = self.review(audit, checked_rows(audit, SHORTCUT))
        self.assertEqual(shortcut["action"], "revise")
        self.assertTrue(any("previous method" in row["reason"] for row in shortcut["reporting_evidence"]["pending"]))

    def test_checked_report_locations_sources_and_not_applicable(self):
        report = self.scan(METHOD)
        rows = checked_rows(report, "a locator invented by the test")
        # A manuscript locator must match literally. It cannot be made up.
        self.assertIn("matches", self.review(report, rows, code=2)["error"])
        rows = checked_rows(report, METHOD)
        rows[0]["sources"][0]["path"] = "outside.txt"
        self.assertIn("pinned evidence path", self.review(report, rows, code=2)["error"])
        rows = checked_rows(report, METHOD)
        by_id = {row["id"]: row for row in rows}
        by_id["comparison-basis"].update(status="not_applicable", basis="This fixture does not compare methods.")
        by_id["method-reproduction"].update(status="not_applicable", basis="Claimed without checking method.")
        answer = self.review(report, rows)
        self.assertEqual(answer["action"], "revise")
        self.assertEqual(answer["reporting_evidence"]["pending"][0]["id"], "method-reproduction")
        by_id["method-reproduction"].update(status="verified", basis="Checked inputs, threshold and run procedure.")
        answer = self.review(report, rows)
        self.assertEqual(answer["action"], "deliver_preview")
        self.assertFalse(answer["approved"])
        self.assertEqual(answer["reporting_evidence"]["pending"], [])
        self.assertTrue(all(row["anchors"][0]["path"] == "preview.tex" for row in answer["reporting_evidence"]["checked"]))
        self.fixture.paper.write_text(self.fixture.paper.read_text(encoding="utf-8")+"\n% amended", encoding="utf-8")
        self.assertIn("stale review", self.review(report, rows, code=2)["error"])

    def test_copying_a_generic_evidence_receipt_does_not_complete_distinct_checks(self):
        sentence = "We followed the same approach."
        report = self.scan(sentence)
        rows = checked_rows(report, sentence)
        for row in rows:
            row["basis"] = "The existing material meets the requirement."
        answer = self.review(report, rows)
        self.assertEqual(answer["action"], "revise")
        self.assertEqual(answer["reporting_evidence"]["checked"], [])
        pending = answer["reporting_evidence"]["pending"]
        self.assertEqual({row["id"] for row in pending}, {row["id"] for row in rows})
        self.assertTrue(any(row.get("related") for row in pending))

    def test_tool_and_domain_reporting_have_individual_requirements(self):
        self.brief["claims"][0].update(kind="tool")
        self.brief["domains"] = ["bio-med"]
        self.brief["method_context"] = "Biomedical AI uses supervised learning for microscopy deep learning."
        report = self.scan(RELEASE)
        items = {row["id"] for row in report["reporting_evidence"]["requirements"]}
        self.assertTrue({"tool-package", "reproduction-run", "dome", "aime", "bioimage-report"} <= items)
        rows = checked_rows(report, RELEASE)
        incomplete = self.review(report, [row for row in rows if row["id"] != "aime"])
        self.assertEqual(incomplete["action"], "revise")
        self.assertEqual(incomplete["reporting_evidence"]["pending"][0]["id"], "aime")
        self.assertEqual(self.review(report, rows)["action"], "deliver_preview")
