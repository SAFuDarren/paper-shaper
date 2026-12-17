"""Exercise a single-request agent's draft sequence without model or workflow writes."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "framework.py"

PAPER = r"""\documentclass{article}
\newtheorem{theorem}{Theorem}
\title{A fixed-window calibration bound}
\begin{document}
\maketitle
\begin{abstract}
Calibration reduces error for a fixed distribution.
\end{abstract}
\section{A fixed window controls drift}
\begin{theorem}
Calibration reduces error only for a fixed distribution.
\end{theorem}

The finite window removes the drift term under stationarity.
\section{Conclusion}
The calibration bound requires a fixed distribution.
\end{document}
"""


class FirstDraft(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.notes = self.root / "notes.md"
        self.notes.write_text("Only a fixed distribution gives zero drift.\n", encoding="utf-8")
        self.paper = self.root / "preview.tex"
        self.spec = self.root / "brief.json"

    def cli(self, *flags, code=0):
        p = subprocess.run([sys.executable, "-B", str(CLI), "first-draft", str(self.root), *map(str, flags)],
                           capture_output=True, encoding="utf-8", timeout=40, cwd=self.root)
        self.assertEqual(p.returncode, code, p.stderr or p.stdout)
        return json.loads(p.stderr if code == 2 else p.stdout)

    def brief(self):
        packet = self.cli("--source", self.notes.name)
        spec = packet["template"]
        self.assertEqual(list(self.root.iterdir()), [self.notes])
        spec.update(reader="Estimator designers", problem="Which guarantee survives drift?", primary="bound")
        spec["claims"][0].update(id="bound", kind="theory",
                                 statement="Calibration reduces error only for a fixed distribution.",
                                 scope="fixed distribution", warrant="The drift term cancels by stationarity.",
                                 challenge="A distribution shift leaves a residual.")
        for key, row in spec["assessment"].items():
            row.update(status="supported", basis="Synthetic " + key)
        spec["assessment"]["venue"].update(status="unverified", next="Check a target journal")
        return spec

    def check(self, spec, *args, code=0):
        self.spec.write_text(json.dumps(spec), encoding="utf-8")
        return self.cli("--spec", self.spec, *args, code=code)

    def test_plan_audit_and_repair(self):
        brief = self.brief()
        plan = self.check(brief)
        self.assertEqual(plan["action"], "draft")
        self.assertIn("theory", plan["lenses"])
        self.assertNotIn("empirical", plan["lenses"])
        self.paper.write_text(PAPER.replace("for a fixed distribution.", "for every distribution.", 1), encoding="utf-8")
        report = self.check(brief, "--entry", self.paper.name)
        self.assertEqual(report["action"], "revise")
        self.assertIn("check:l2.scope_shift", report["risks"])
        self.assertTrue(report["reader"]["main_theorems"])
        self.paper.write_text(PAPER, encoding="utf-8")
        clean = self.check(brief, "--entry", self.paper.name)
        self.assertNotIn("check:l2.scope_shift", clean["risks"])
        self.assertEqual(clean["action"], "read_back")
        self.assertFalse(clean["approved"])
        self.assertFalse((self.root / "workflow-state.json").exists())
        self.assertEqual(self.paper.read_text(encoding="utf-8"), PAPER)

    def test_first_draft_selects_reporting_guidance_from_goal_and_method_context(self):
        brief = self.brief()
        distinct = {"dome", "aime", "bioimage-report", "resource-report", "transparency"}
        self.assertTrue(distinct.isdisjoint(self.check(brief, "--compact")["editorial_checks"]))
        brief["goal"] = "Apply the TOP guidelines where appropriate"
        declared = self.check(brief, "--compact")
        self.assertEqual({"transparency"}, distinct & declared["editorial_checks"].keys())
        brief["domains"] = ["bio-med"]
        brief["method_context"] = "Biomedical AI uses supervised learning and deep learning for microscopy."
        brief["claims"][0]["kind"] = "empirical"
        planned = self.check(brief, "--compact")["editorial_checks"]
        self.assertTrue(distinct <= planned.keys())
        self.paper.write_text(PAPER, encoding="utf-8")
        preview = self.check(brief, "--entry", self.paper.name, "--compact")
        self.assertTrue(distinct <= preview["editorial_checks"].keys())
        brief["domains"] = "bio-med"
        self.assertIn("domains must be a list", self.check(brief, code=2)["error"])

    def test_reader_keeps_math_in_claims_and_leads(self):
        brief = self.brief()
        text = PAPER.replace("a fixed distribution.", r"a fixed distribution $P_{0}$.", 1)
        text = text.replace(r"\end{theorem}", r"\[E_n \leq 1/n.\]" + "\n" + r"\end{theorem}")
        text = text.replace("finite window", r"finite window \(b=2.5\)")
        self.paper.write_text(text, encoding="utf-8")
        reader = self.check(brief, "--entry", self.paper.name)["reader"]
        self.assertIn("$P_{0}$", reader["abstract"])
        self.assertIn(r"E_n \leq 1/n", reader["main_theorems"][0])
        self.assertTrue(any(r"\(b=2.5\)" in text for text in reader["lead_sentences"]))

    def test_primary_anchor_cannot_hide_in_an_included_appendix(self):
        brief = self.brief()
        claim = brief["claims"][0]
        claim["use"] = {"path": "result.tex", "quote": claim["statement"]}
        (self.root / "result.tex").write_text(claim["statement"], encoding="utf-8")
        for marker in ("", "\\appendix\n"):
            content = PAPER.replace(claim["statement"], marker + r"\input{result}")
            self.paper.write_text(content, encoding="utf-8")
            result = self.check(brief, "--entry", self.paper.name)
            self.assertEqual("primary_claim_in_main_text" in result["missing"], bool(marker))
            if marker:
                self.assertEqual(result["action"], "revise")

    def test_readback_pins_current_draft_and_checks_judgments(self):
        brief = self.brief()
        self.paper.write_text(PAPER, encoding="utf-8")
        args = ["--entry", self.paper.name]
        record = self.check(brief, *args)["readback_template"]
        record["readings"]["skim_path"].update(problem="Error", claim="Fixed only", evidence="Theorem",
                                               matches_l0=True, quoted_passages=["fixed distribution"])
        path = self.root / "review.json"
        args.extend(["--readback", path])
        for support, action in (("partial", "revise"), ("supported", "deliver_preview")):
            record["judgments"][0].update(support=support, reason="Reviewed drift requirement")
            path.write_text(json.dumps(record), encoding="utf-8")
            self.assertEqual(self.check(brief, *args)["action"], action)
        record["readings"]["skim_path"]["quoted_passages"] = ["fiction"]
        path.write_text(json.dumps(record), encoding="utf-8")
        self.assertIn("quotation", self.check(brief, *args, code=2)["error"])
        self.paper.write_text(PAPER + "% amended", encoding="utf-8")
        self.assertIn("stale", self.check(brief, *args, code=2)["error"])

    def test_descriptive_legend_and_unverified_citations(self):
        brief = self.brief()
        caption = (r"\begin{figure}\caption{Comparison of the calibration errors. "
                   r"Points are means. Bars denote standard errors. Five windows are shown.}\end{figure}")
        self.paper.write_text(PAPER.replace(r"\end{document}", caption + "\n" + r"\cite{unknown}\end{document}"),
                              encoding="utf-8")
        result = self.check(brief, "--entry", self.paper.name)
        self.assertTrue(result["unchecked_citations"])
        self.assertIn("check:l2.informative_caption_lead", result["risks"])
        record = self.root / "conventions.json"
        record.write_text(json.dumps({"version": "1", "conventions": {
            "caption_lead": {"basis": "official", "value": "descriptive"}}}), encoding="utf-8")
        result = self.check(brief, "--entry", self.paper.name, "--conventions", record)
        self.assertNotIn("check:l2.informative_caption_lead", result["risks"])
        self.assertNotIn("check:display.caption_length", result["risks"])
        self.assertEqual(result["action"], "revise")

    def test_ordinary_review_routes_scope_check(self):
        self.paper.write_text(PAPER.replace("for a fixed distribution.", "for every distribution.", 1), encoding="utf-8")
        reply = subprocess.check_output([sys.executable, "-B", str(CLI), "audit", str(self.root),
                                         "--existing", "--review", "--entry", self.paper.name,
                                         "--contribution", "theory"], encoding="utf-8")
        brief = json.loads(reply)["review_brief"]
        self.assertEqual(brief["scope_alerts"][0]["check_id"], "check:l2.scope_shift")
        self.assertIn("appraise", brief["editorial_checks"])
        self.assertNotIn("compare", brief["editorial_checks"])

    def test_selection_overlap_and_phase_scoping(self):
        brief = self.brief()
        claim = brief["claims"][0]
        claim["kind"] = "empirical"
        plan = self.check(brief)
        self.assertEqual(plan["order"][0]["selection"]["status"], "not_recorded")
        self.assertIn("selection", plan["editorial_checks"])
        self.assertNotIn("supplement", plan["editorial_checks"])
        claim["selection"] = {"claim": "independent", "basis": "Synthetic units",
                              "selected_on": ["Batch A"], "evaluated_on": [" batch a "]}
        self.assertIn("overlapping", self.check(brief, code=2)["error"])
        claim["selection"]["claim"] = "exploratory"
        self.assertEqual(self.check(brief)["order"][0]["selection"]["status"], "reused")
        claim["selection"].update(claim="independent", evaluated_on=["unknown"])
        self.check(brief, code=2)
        claim["selection"]["evaluated_on"] = ["B"]
        self.assertEqual(self.check(brief)["order"][0]["selection"]["status"], "separate_as_recorded")

    def test_unresolved_premise_traces_only_affected_dependents(self):
        brief = self.brief()
        for key, deps, statement in (
                ("second", ["bound"], "The finite window removes"),
                ("third", ["second"], "The calibration bound requires"),
                ("other", [], "Calibration reduces error for a fixed distribution.")):
            brief["claims"].append(dict(brief["claims"][0], id=key, depends_on=deps, statement=statement))
        self.paper.write_text(PAPER, encoding="utf-8")
        args = ["--entry", self.paper.name]
        audit = self.check(brief, *args)
        planned = self.check(brief)["editorial_checks"]
        self.assertTrue(set(planned) | {"adverse", "appraise"} <= set(audit["editorial_checks"]))
        self.assertTrue({"stat-report", "release", "supplement", "display"}.isdisjoint(audit["editorial_checks"]))
        record = audit["readback_template"]
        record["readings"]["skim_path"].update(problem="Error", claim="Fixed only", evidence="Theorem",
                                               matches_l0=True, quoted_passages=["fixed distribution"])
        for row in record["judgments"]:
            row.update(support="unknown" if row["id"] == "bound" else "supported", reason="Synthetic reason")
        path = self.root / "reading.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        result = self.check(brief, *args, "--readback", path)
        self.assertEqual(result["action"], "revise")
        self.assertEqual(result["recheck_dependencies"], {"second": ["bound"], "third": ["second"]})

    def test_requested_draft_preserves_goal_limits_and_evidence_in_compact_mode(self):
        goal = "Write in English. Retain the fixed-distribution condition."
        starter = self.cli("--source", self.notes.name, "--goal", goal, "--compact")
        brief = self.brief()
        brief["goal"] = starter["template"]["goal"]
        self.assertEqual(brief["goal"], goal)
        brief["abstract_checks"] = {"max_words": 7, "require": ["fixed distribution"], "forbid": ["universal"]}
        self.assertEqual(self.check(brief, "--compact")["goal"], goal)
        self.check(brief, "--goal", "different", code=2)
        self.paper.write_text(PAPER, encoding="utf-8")
        args = ["--entry", self.paper.name]
        full = self.check(brief, *args)
        short = self.check(brief, *args, "--compact")
        for key in ("reader", "risks", "missing", "corrections", "abstract_result", "readback_template"):
            self.assertEqual(full[key], short[key])
        self.assertEqual(short["abstract_result"]["words"], 7)
        self.assertNotIn("passages", short["order"][0])
        self.assertIn("passages", full["order"][0])
        record = short["readback_template"]
        record["readings"]["skim_path"].update(problem="Calibration", claim="Bounded", evidence="Theorem",
                                               quoted_passages=["fixed distribution"], matches_l0=True)
        record["judgments"][0].update(support="supported", reason="The theorem states the condition")
        path = self.root / "read.json"
        args.extend(["--readback", path, "--compact"])
        for met, exit_code, action in ((None, 2, None), (False, 0, "revise"), (True, 0, "deliver_preview")):
            record["goal_check"].update(met=met, basis="English body. Condition quoted in abstract.")
            path.write_text(json.dumps(record), encoding="utf-8")
            result = self.check(brief, *args, code=exit_code)
            self.assertEqual(result.get("action"), action)
        self.assertNotIn("reader", result)
        self.assertFalse(result["approved"])
        brief["goal"] = "Write in French."
        self.assertIn("stale", self.check(brief, *args, code=2)["error"])

    def test_abstract_requirements_override_positive_self_review(self):
        brief = self.brief()
        self.paper.write_text(PAPER, encoding="utf-8")
        args = ["--entry", self.paper.name, "--compact"]
        for bad in ({"max_words": True}, {"max_words": 0}, {"max_character": 3}, {"require": "text"}):
            self.check({**brief, "abstract_checks": bad}, code=2)
        brief["abstract_checks"] = {"max_words": 6, "max_chars": 12, "require": ["missing"], "forbid": ["fixed"]}
        report = self.check(brief, *args)
        self.assertEqual(report["action"], "revise")
        self.assertEqual(len(report["abstract_result"]["failures"]), 4)
        record = report["readback_template"]
        record["readings"]["skim_path"].update(problem="Error", claim="Bounded", evidence="Theorem",
                                               quoted_passages=["fixed distribution"], matches_l0=True)
        record["judgments"][0].update(support="supported", reason="Synthetic evidence")
        path = self.root / "read.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        self.assertEqual(self.check(brief, *args, "--readback", path)["action"], "revise")

    def test_no_bypass(self):
        brief = self.brief()
        self.cli("--entry", "preview.tex", code=2)
        self.check({**brief, "assessment": {}}, code=2)
        brief["assessment"]["evidence"].update(status="blocked", next="Recover the missing proof")
        self.assertEqual(self.check(brief, code=1)["action"], "narrow_or_recover")
        brief["claims"][0]["depends_on"] = ["bound"]
        self.check(brief, code=2)
        self.cli("--source", "../private.md", code=2)

    def test_stale_material_and_unlocated_result(self):
        brief = self.brief()
        self.paper.write_text(PAPER.replace("error only", "variance only"), encoding="utf-8")
        self.assertIn("matches", self.check(brief, "--entry", self.paper.name, code=2)["error"])
        self.notes.write_text("Changed", encoding="utf-8")
        self.assertIn("changed", self.check(brief, code=2)["error"])

    def test_unequal_comparison_and_mixed_roles(self):
        brief = self.brief()
        extra = dict(brief["claims"][0], id="validation", kind="empirical", depends_on=["bound"],
                     statement="Observed only on synthetic inputs.", comparison={"axes": {"tuning": ["10", "1"]},
                     "claim": "matched"})
        brief["claims"].append(extra)
        self.assertIn("tuning", self.check(brief, code=2)["error"])
        extra["comparison"].update(claim="scoped", limit="Descriptive only")
        result = self.check(brief)
        self.assertEqual(result["order"][1]["comparison"]["different"], ["tuning"])
        self.assertEqual(result["primary"], "bound")
