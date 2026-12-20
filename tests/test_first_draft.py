"""Exercise a single-request agent's draft sequence without model or workflow writes."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from framework_cli_fixture import CLI, run_framework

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
        p = run_framework("first-draft", self.root, *flags, cwd=self.root)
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

    def test_abstract_only_primary_blocks_even_a_positive_readback(self):
        brief = self.brief()
        claim = brief["claims"][0]["statement"]
        text = (PAPER.split(r"\section", 1)[0]
                .replace("Calibration reduces error for a fixed distribution.", claim)
                + "\\section{Setup}\n\\end{document}\n")
        self.paper.write_text(text, encoding="utf-8")
        args = ["--entry", self.paper.name]
        full = self.check(brief, *args)
        short = self.check(brief, *args, "--compact")
        self.assertEqual(full["missing"], short["missing"])
        self.assertIn("primary_claim_in_main_text", short["missing"])
        self.assertEqual(full["readback_template"], short["readback_template"])
        record = short["readback_template"]
        record["readings"]["skim_path"].update(problem="Error", claim="Fixed only", evidence="Theorem",
                                               matches_l0=True, quoted_passages=[claim])
        record["judgments"][0].update(support="supported", reason="Synthetic support judgment")
        path = self.root / "reading.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        result = self.check(brief, *args, "--readback", path, "--compact")
        self.assertEqual(result["action"], "revise")
        self.assertFalse(result["approved"])

    def test_primary_anchor_follows_environments_across_literal_inputs(self):
        brief = self.brief()
        claim = brief["claims"][0]
        child = self.root / "result.tex"
        label = r"\label{fixed:claim}"
        for form in ("quote", "label"):
            if form == "quote":
                claim["use"] = {"path": child.name, "quote": claim["statement"]}
            else:
                claim["use"] = {"path": child.name, "label": "fixed:claim", "start": 1, "end": 1}
            child.write_text(claim["statement"] + label, encoding="utf-8")
            include = r"\input{result}"
            for env in ("abstract", "abstract*"):
                abstract = f"\\begin{{{env}}}{include}\\end{{{env}}}"
                text = PAPER.replace(claim["statement"], "Unrelated remark.")
                text = text.replace(r"\begin{abstract}", abstract + "\n" + r"\begin{abstract}")
                self.paper.write_text(text, encoding="utf-8")
                with self.subTest(anchor=form, abstract=env):
                    result = self.check(brief, "--entry", self.paper.name)
                    self.assertIn("primary_claim_in_main_text", result["missing"])
            body = PAPER.replace(claim["statement"], include).replace("A fixed window controls drift", "What changes")
            self.paper.write_text(body, encoding="utf-8")
            with self.subTest(anchor=form, abstract=False):
                result = self.check(brief, "--entry", self.paper.name)
                self.assertNotIn("primary_claim_in_main_text", result["missing"])
            if form == "label":
                claim["use"]["path"] = self.paper.name
                claim["use"].update(start=8, end=8)
                # A line range that overlaps the main text cannot turn the abstract label into a body anchor.
                same_line = PAPER.replace(
                    r"\end{abstract}", label + r"\end{abstract} Unrelated remark.")
                self.paper.write_text(same_line, encoding="utf-8")
                missing = self.check(brief, "--entry", self.paper.name)["missing"]
                self.assertIn("primary_claim_in_main_text", missing)
                self.paper.write_text(same_line.replace(
                    label + r"\end{abstract}", r"\end{abstract}" + label), encoding="utf-8")
                missing = self.check(brief, "--entry", self.paper.name)["missing"]
                self.assertNotIn("primary_claim_in_main_text", missing)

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

    def test_grounded_editorial_issue_survives_mechanical_pass_until_the_text_is_rechecked(self):
        brief = self.brief()
        base = "The finite window removes the drift term under stationarity."
        definition = "A reset window is a block of ten readings."
        claim = "Average the readings in the reset window to estimate calibration error."
        original = PAPER.replace(base, f"{base} {claim} {definition}")
        repaired = original.replace(f"{claim} {definition}", f"{definition} {claim}")
        self.assertEqual(len(original.split()), len(repaired.split()))
        self.paper.write_text(original, encoding="utf-8")
        preview = self.check(brief, "--entry", self.paper.name)
        self.assertEqual(preview["action"], "read_back")
        record = preview["readback_template"]
        record["readings"]["skim_path"].update(problem="Error", claim="Fixed only", evidence="Theorem",
                                              matches_l0=True, quoted_passages=["fixed distribution"])
        record["judgments"][0].update(support="supported", reason="The bound retains the fixed-distribution condition.")
        record["editorial_findings"] = [{
            "criterion": "story", "status": "revise",
            "anchors": [{"path": self.paper.name, "quote": claim}, {"path": self.paper.name, "quote": definition}],
            "basis": "The instruction relies on a reset window before the paragraph defines that unit.",
            "repair": "Place the definition before the calibration instruction and check that the condition stays.",
        }]
        path = self.root / "review.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        open_issue = self.check(brief, "--entry", self.paper.name, "--readback", path, "--compact")
        self.assertEqual(open_issue["action"], "revise")
        self.assertEqual(open_issue["semantic_review_status"], "issues_open")
        self.assertGreater(open_issue["editorial_findings"][0]["anchors"][0]["start"], 0)
        self.assertFalse(open_issue["approved"])
        record["editorial_findings"][0]["anchors"][0]["quote"] = "invented wording"
        path.write_text(json.dumps(record), encoding="utf-8")
        self.assertIn("0 matches", self.check(brief, "--entry", self.paper.name, "--readback", path, code=2)["error"])

        pass_spec = self.root / "passes.json"
        pass_spec.write_text(json.dumps({"paragraphs": {"text": repaired}}), encoding="utf-8")
        out_dir = self.root / "revised"
        goal = "Revise the argument so the definition appears before the calculation."
        rev_args = ("revise-draft", self.root, "--entry", self.paper.name, "--goal", goal,
                    "--passes", pass_spec, "--compact")
        unsafe = run_framework(*rev_args, "--out-dir", self.root)
        self.assertEqual(unsafe.returncode, 2, unsafe.stderr)
        self.assertIn("separate from its original", unsafe.stderr)
        done = run_framework(*rev_args, "--out-dir", out_dir)
        self.assertEqual(done.returncode, 0, done.stderr or done.stdout)
        revision = json.loads(done.stdout)
        self.assertEqual(revision["goal"], goal)
        self.assertIn("story", revision["editorial_checks"])
        self.assertTrue(revision["final_selfcheck"]["passed"])
        self.assertEqual(revision["passes"][0]["semantic_review_status"], "pending")
        final = out_dir / self.paper.name
        self.assertEqual(final.read_text(encoding="utf-8"), repaired)
        self.assertEqual(revision["draft_sha256"], hashlib.sha256(final.read_bytes()).hexdigest())
        self.assertEqual(self.paper.read_text(encoding="utf-8"), original)

        self.assertIn("stale", self.check(
            brief, "--entry", "revised/preview.tex", "--readback", path, code=2)["error"])
        fresh = self.check(brief, "--entry", "revised/preview.tex")
        self.assertEqual(fresh["action"], "read_back")
        record.update(review_sha256=fresh["readback_template"]["review_sha256"], editorial_findings=[])
        path.write_text(json.dumps(record), encoding="utf-8")
        fixed = self.check(brief, "--entry", "revised/preview.tex", "--readback", path)
        self.assertEqual(fixed["action"], "deliver_preview")
        self.assertEqual(fixed["semantic_review_status"], "pending")
        self.assertFalse(fixed["approved"])

        record["editorial_findings"] = [{
            "criterion": "story", "status": "resolved",
            "anchors": [{"path": "revised/preview.tex", "quote": f"{definition} {claim}"}],
            "basis": "The revised passage defines the reset window before the instruction relies on it.",
        }]
        path.write_text(json.dumps(record), encoding="utf-8")
        self.assertIn("recheck", self.check(brief, "--entry", "revised/preview.tex",
                                           "--readback", path, code=2)["error"])
        record["editorial_findings"][0]["recheck"] = "The calibration instruction still applies to the same units."
        path.write_text(json.dumps(record), encoding="utf-8")
        closed = self.check(brief, "--entry", "revised/preview.tex", "--readback", path)
        self.assertEqual(closed["action"], "deliver_preview")
        self.assertEqual(closed["semantic_review_status"], "agent_review_recorded")
        self.assertFalse(closed["approved"])

        record["editorial_findings"].append({
            "criterion": "story", "status": "unverified",
            "anchors": [{"path": "revised/preview.tex", "quote": definition}],
            "basis": "The source notes address stationarity, with no protocol for grouping ten readings.",
            "repair": "Check the grouping protocol or limit the instruction to a worked example.",
        })
        path.write_text(json.dumps(record), encoding="utf-8")
        mixed = self.check(brief, "--entry", "revised/preview.tex", "--readback", path)
        self.assertEqual((mixed["action"], mixed["semantic_review_status"]), ("revise", "issues_open"))

    def test_revision_advice_and_compound_scope_remain_planning_only(self):
        self.paper.write_text(PAPER, encoding="utf-8")
        args = ("revise-draft", self.root, "--entry", self.paper.name, "--compact")
        compound = "Revise the abstract and results so their claims agree."
        plan = run_framework(*args, "--goal", compound)
        self.assertEqual(plan.returncode, 0, plan.stderr)
        packet = json.loads(plan.stdout)
        self.assertEqual(packet["goal"], compound)
        self.assertNotIn("section", packet)
        self.assertEqual(packet["passes"], [])

        out = self.root / "out"
        advice = "How should I structure the methods? Just give an outline."
        plan = run_framework(*args, "--goal", advice, "--out-dir", out)
        self.assertEqual(plan.returncode, 0, plan.stderr)
        self.assertEqual(json.loads(plan.stdout)["deliverable"], "outline")
        self.assertFalse(out.exists())
        self.assertEqual(self.paper.read_text(encoding="utf-8"), PAPER)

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
        self.assertEqual(short["order"][0]["evidence"], brief["claims"][0]["evidence"])
        self.assertEqual(short["locations"]["bound"]["sha256"], full["locations"]["bound"]["sha256"])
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

    def test_compact_drafting_keeps_writing_directions_and_pinned_evidence(self):
        passage = "Synthetic fixed-window passage. " * 120
        self.notes.write_text(passage + "\n", encoding="utf-8")
        brief = self.brief()
        primary = brief["claims"][0]
        for index, kind in enumerate(("tool", "negative", "theory", "theory", "theory", "theory")):
            brief["claims"].append(dict(primary, id=f"claim-{index}", kind=kind, depends_on=[primary["id"]]))
        full = self.check(brief)
        short = self.check(brief, "--compact")
        self.assertEqual(full["writing_path"], short["writing_path"])
        self.assertEqual(list(short["writing_path"]["result_forms"]), ["theory", "tool", "negative"])
        self.assertEqual(short["editorial_checks"], full["editorial_checks"])
        self.assertEqual(short["source_pins"], brief["sources"])
        for row, complete, compact in zip(brief["claims"], full["order"], short["order"]):
            self.assertEqual(compact["evidence"], row["evidence"])
            self.assertEqual(compact["warrant"], row["warrant"])
            self.assertEqual(compact["challenge"], row["challenge"])
            self.assertEqual(compact["depends_on"], row["depends_on"])
            self.assertEqual(complete["passages"][0]["text"], passage)
        self.assertLess(len(json.dumps(short)), len(json.dumps(full)) // 2)
        self.assertNotIn(passage, json.dumps(short))

    def test_compact_drafting_keeps_whole_short_excerpts_once_within_budget(self):
        lines = [f"{index}: " + "Synthetic passage. " * 48 for index in range(6)]
        self.notes.write_text("\n".join(lines) + "\n", encoding="utf-8")
        brief = self.brief()
        first = brief["claims"][0]
        first["evidence"] += [{"path": self.notes.name, "start": line, "end": line} for line in range(2, 7)]
        primary = dict(first, id="primary", depends_on=["bound"], evidence=[first["evidence"][0]])
        brief["claims"].append(primary)
        brief["primary"] = "primary"
        short = self.check(brief, "--compact")
        premise, conclusion = short["order"]
        self.assertEqual(conclusion["passages"][0]["text"], lines[0])
        self.assertEqual(premise["evidence"], first["evidence"])
        texts = [ref["text"] for step in short["order"] for ref in step["passages"]]
        self.assertEqual(texts, lines[1:4] + lines[:1])
        self.assertLessEqual(sum(map(len, texts)), 4000)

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
