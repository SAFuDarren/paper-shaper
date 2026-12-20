"""End-to-end checks with fictional claims. No model, network, author or real manuscript."""
import hashlib
import json
import sys
import unittest

from test_review_sources import ManuscriptCase, SCRIPT

sys.path.insert(0, str(SCRIPT.parent))
import review_trace


THEORY = r"""\begin{theorem}
A strict total order on a nonempty finite set has a greatest element.
\end{theorem}

\begin{proof}
Compare successive elements, keeping the larger at every step.
\end{proof}
"""
MEASURED = r"""\section{Experiments}
We measured routing failures across all assigned routes.

The failure rate was at least 34 percent.

One of three routes failed (1 failure in 3 assignments).
"""


class ReadbackTest(ManuscriptCase):
    def setUp(self):
        super().setUp()
        self.write("part.tex", THEORY + MEASURED)
        self.proof = {"id": "order", "kind": "proof", "conditions": "Finite and nonempty, total order",
                      "claim": {"path": "part.tex", "quote": "has a greatest element."},
                      "test": "Try an empty set and two incomparable elements.",
                      "evidence": [{"path": "part.tex", "quote": "Compare successive elements"}],
                      "basis": "Both attempted counterexamples violate an explicit hypothesis.", "outcome": "supported"}
        self.rate = {"id": "routes", "kind": "measurement", "conditions": "All assigned routes",
                     "claim": {"path": "part.tex", "quote": "at least 34 percent."},
                     "evidence": [{"path": "part.tex", "quote": "1 failure in 3 assignments"}],
                     "test": "Check whether rounding up preserves the lower bound.",
                     "basis": "One failure out of three assignments.", "outcome": "supported",
                     "calculation": {"operation": "percent", "operands": ["1", "3"], "reported": "34",
                                     "metric": "failure", "unit": "percent", "relation": "lower"}}

    def record(self, plan, *rows):
        seal = plan.get("review_brief", plan)["verification"]["review_sha256"]
        return self.write("checks.json", json.dumps({"review_sha256": seal, "checks": list(rows)}))

    def test_inferred_lenses_are_shared_and_respect_user_scope(self):
        for plan in (self.review()["review_brief"], self.revision()):
            self.assertEqual(next(iter(plan)), "verification")
            self.assertEqual(plan["contributions"], ["theory", "empirical"])
            self.assertTrue({"proof", "compare", "stat-report"} <= plan["editorial_checks"].keys())
            self.assertEqual(set(plan["verification"]["required"]), {"proof", "measurement"})
        brief = self.review("--contribution", "theory")["review_brief"]
        self.assertEqual(brief["contributions"], ["theory"])
        self.assertNotIn("compare", brief["editorial_checks"])
        scoped = self.review("--goal", "只看摘要")["review_brief"]
        self.assertEqual(scoped["contributions"], [])
        self.assertEqual(set(scoped["editorial_checks"]), {"appraise", "abstract"})

    def test_fallback_ignores_comments_other_work_planned_studies_and_illustrations(self):
        self.write("part.tex", r"""% \section{Experiments}
Previous studies measured 46 participants.

We plan to test our approach on a test set.
\begin{figure}\caption{Geometry of the diagram.}\end{figure}
""")
        brief = self.review()["review_brief"]
        self.assertEqual(brief["contributions"], [])
        self.assertEqual(brief["verification"]["semantic_review_status"], "pending")
        self.write("part.tex", "我们测量了样本中的传播延迟。")
        self.assertEqual(self.review()["review_brief"]["contributions"], ["empirical"])

    def test_missing_mixed_lens_and_arithmetic_override(self):
        plan = self.review()
        partial = self.review("--readback", self.record(plan, self.proof))["review_brief"]["verification"]
        self.assertEqual(partial["missing"], ["measurement"])
        self.assertEqual(partial["semantic_review_status"], "unverified")
        trace = self.review("--readback", self.record(plan, self.proof, self.rate))["review_brief"]["verification"]
        self.assertEqual(trace["semantic_review_status"], "issues_open")
        self.assertEqual(trace["checks"][1]["calculation"], {"computed_fraction": "100/3", "matches": False})
        self.assertEqual(trace["checks"][1]["outcome"], "disputed")

    def test_changes_invalidate_scope_even_if_cues_and_order_match(self):
        self.write("part.tex", THEORY)
        prior = self.review("--readback", self.record(self.review(), self.proof))
        self.assertEqual(prior["review_brief"]["verification"]["semantic_review_status"], "agent_review_recorded")
        previous = self.write("old.json", json.dumps(prior))
        self.write("body.tex", "\\section{Preliminaries}\n\\input{part}\n")
        diff = self.review("--previous", previous)["review_brief"]["verification"]
        self.assertEqual(diff["changed_files"], ["body.tex"])
        self.assertEqual(diff["recheck"], [])
        self.assertEqual(diff["semantic_review_status"], "pending")
        old = self.record(self.review(), self.proof)
        self.write("part.tex", THEORY.replace("larger", "smaller"))
        self.assertIn("stale", self.review("--readback", old, code=2)["error"])
        self.assertEqual(self.review("--previous", previous)["review_brief"]["verification"]["recheck"], ["order"])
        fresh = self.record(self.review(), self.proof)
        self.assertIn("stale", self.review("--readback", fresh, "--goal", "Check the proof.", code=2)["error"])

    def test_review_must_locate_active_evidence_and_distinguish_missing_support(self):
        self.write("part.tex", THEORY)
        plan = self.revision()
        self.proof["evidence"][0]["path"] = "unused.tex"
        err = self.revision("--readback", self.record(plan, self.proof), code=2)
        self.assertIn("active", err["error"])
        self.proof.update(outcome="unverified", evidence=[], basis="Source for the comparison unavailable.")
        self.assertEqual(self.revision("--readback", self.record(plan, self.proof))["semantic_review_status"],
                         "unverified")

    def test_external_evidence_and_utf8_stdin(self):
        self.write("part.tex", MEASURED)
        source = self.write("counts.txt", "数据\n1 failure in 3 assignments\n")
        self.rate.update(outcome="disputed", repair="改用分数表示。",
                         evidence=[{"path": source.name, "start": 2, "end": 2,
                                    "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}])
        record = self.record(self.review(), self.rate)
        report = self.review("--readback", "-", stdin=record.read_text(encoding="utf-8"))
        checks = report["review_brief"]["verification"]
        self.assertEqual(checks["semantic_review_status"], "issues_open")
        self.assertEqual(checks["checks"][0]["repair"], self.rate["repair"])
        previous = self.write("previous.json", json.dumps(report))
        self.write("counts.txt", "data\n2 failures in 3 assignments\n")
        self.assertEqual(self.review("--previous", previous)["review_brief"]["verification"]["recheck"], ["routes"])
        self.assertIn("changed", self.review("--readback", record, code=2)["error"])

    def test_invalid_records_incomplete_inputs_and_spec_mismatch(self):
        self.write("part.tex", THEORY + "\\input{unavailable}\n")
        record = self.record(self.review(), self.proof)
        trace = self.review("--readback", record)["review_brief"]["verification"]
        self.assertTrue(trace["incomplete_sources"])
        self.assertEqual(trace["semantic_review_status"], "unverified")
        self.write("part.tex", THEORY)
        spec = self.write("spec.json", json.dumps({
            "version": "1", "draft": {"entry": "main.tex", "role": "working"},
            "uses": [{"id": "lost", "anchor": {"path": "part.tex", "quote": "Removed premise."},
                      "question": "Is this premise still supported?"}]}))
        args = ("audit", "--existing", "--spec", spec, "--review")
        plan = self.call(*args)
        checked = self.call(*args, "--readback", self.record(plan, self.proof))["review_brief"]["verification"]
        self.assertEqual(checked["blocked_uses"], ["lost"])
        self.assertEqual(checked["semantic_review_status"], "unverified")
        self.assertIn("expected", self.review("--readback", "-", stdin="null", code=2)["error"])
        self.assertIn("previous", self.review("--previous", self.write("old.json", "{}"), code=2)["error"])

    def test_revised_preview_uses_new_dependencies_and_rejects_old_readback(self):
        self.write("part.tex", THEORY)
        plan = self.revision()
        old = self.record(plan, self.proof)
        text = (self.root / "main.tex").read_text()
        passes = self.write("passes.json", json.dumps({"skeleton": {"text": text.replace("body", "result")}}))
        self.write("result.tex", MEASURED.replace("\n\n", "\n"))
        changed = self.revision("--passes", passes)
        self.assertTrue(changed["passes"][0]["ok"])
        self.assertEqual(changed["contributions"], ["empirical"])
        self.assertNotEqual(changed["draft_sha256"], plan["draft_sha256"])
        self.assertIn("stale", self.revision("--passes", passes, "--readback", old, code=2)["error"])
        self.assertEqual((self.root / "main.tex").read_text(), text)
        self.rate["claim"]["path"] = self.rate["evidence"][0]["path"] = "result.tex"
        current = self.record(changed, self.rate)
        checked = self.revision("--passes", passes, "--readback", current)
        self.assertTrue(checked["final_selfcheck"]["passed"])
        self.assertEqual(checked["semantic_review_status"], "issues_open")
        self.assertEqual(checked["verification"]["checks"][0]["outcome"], "disputed")


class NumericTest(unittest.TestCase):
    def test_literal_binding_bounds_and_missing_denominator(self):
        calc = {"metric": "duration", "unit": "s", "reported": "2.5", "relation": "equal",
                "operation": "mean", "operands": ["2", "3"]}
        self.assertTrue(review_trace.calculation(calc, "2.5 s", "2 s and 3 s")["matches"])
        for claim, evidence in (("12.5 s", "2 and 3"), ("2.5 s", "12 and 3")):
            with self.assertRaises(ValueError):
                review_trace.calculation(calc, claim, evidence)
        with self.assertRaises(ValueError):
            review_trace.calculation(dict(calc, operation="ratio", operands=["2", "0"]), "2.5", "2 and 0")

    def test_original_quantities_and_nested_rates(self):
        calc = {"metric": "time", "unit": "s", "reported": "2", "relation": "equal",
                "operation": "median", "operands": ["1", "2", "9"]}
        self.assertTrue(review_trace.calculation(calc, "2 s", "One, two and nine seconds.")["matches"])
        for text in ("one, 2.5, nine", "1, −2, 9", "1, 2e3, 9", "one, twofold, nine"):
            with self.assertRaises(ValueError):
                review_trace.calculation(calc, "2 s", text)
        calc.update(metric="yield", unit="percentage points", operation="difference", reported="20",
                    operands=[{"operation": "percent", "operands": ["6", "20"]},
                              {"operation": "percent", "operands": ["3", "15"]}])
        result = review_trace.calculation(calc, "20 points", "6 of 20 and 3 of 15")
        self.assertEqual(result, {"computed_fraction": "10", "matches": False})
        for relation, match in (("lower", False), ("upper", True), ("approx", False)):
            result = review_trace.calculation(dict(calc, relation=relation, tolerance="0.5"), "20", "6 20 3 15")
            self.assertEqual(result["matches"], match)
