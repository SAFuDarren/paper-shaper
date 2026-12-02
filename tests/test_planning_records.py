"""Synthetic examples of evidence-linked author planning records."""

from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from manuscript_audit import Files
import planning_records as planning
import workflow_state as core


class PlanningTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.source = self.root / "prior.txt"
        self.source.write_text("Premise for the synthetic result.\n", encoding="utf-8")
        self.ref = {"path": "prior.txt", "start": 1, "end": 1, "sha256": core.digest(self.source)}
        self.research = {"claims": [{"id": cid, "sources": [self.ref]} for cid in ("P", "C")],
                         "links": [{"id": "L1", "from": ["P"], "to": "C", "relation": "derives", "status": "conditional"}]}

    def test_comparisons_retain_scope_and_reject_stale_full_text(self):
        cases = [(relation, scope) for relation, scope in
                 [("equivalent", "matched"), ("prior_stronger_assumptions", "mismatched"), ("extension", "matched")]]
        items = [dict(id=str(i), claim_id="C", identity="Synthetic A", source_version="v1", task="Fixture task",
                      assumptions="Declared finite domain", result="A fictional guarantee", scope_fit="Scope as stated",
                      increment="A fictional comparison", access="full_text", matched_scope=scope,
                      relation=relation, passage=self.ref) for i, (relation, scope) in enumerate(cases)]
        items.append({**items[0], "id": "missing", "access": "abstract", "relation": "unresolved"})
        spec = {"version": "1", "research_map_sha256": "fixture-map", "search_scope": "One source",
                "coverage_limits": "Other sources are open", "comparisons": items}
        planning.comparisons(spec, self.research, "fixture-map", Files(self.root))
        items[-1]["relation"] = "extension"
        with self.assertRaisesRegex(ValueError, "incomplete evidence"):
            planning.comparisons(spec, self.research, "fixture-map", Files(self.root))
        items[-1]["relation"] = "unresolved"
        self.source.write_text("Changed assumptions.", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "prior source changed"):
            planning.comparisons(spec, self.research, "fixture-map", Files(self.root))

    def test_reading_paths_can_reorder_exposition_with_explicit_premises(self):
        body = {"section": "Results", "role": "Explain fixture", "transition": "Apply finite-domain premise",
                "reader_gain": "Understand conclusion", "assumptions": ["Finite domain"], "evidence": [self.ref]}
        premise = {**body, "id": "p", "claim_id": "P", "stance": "explain", "step_ids": []}
        conclusion = {**body, "id": "c", "claim_id": "C", "stance": "establish", "step_ids": ["L1"]}
        preview = {**conclusion, "id": "preview", "stance": "preview", "step_ids": []}
        option = {"id": "proof", "claim_ids": ["P", "C"], "steps": ["L1"], "central_claim": "C",
                  "narrative": {"opening": "How does the fixture work?", "reader_payoff": "A finite example",
                                "tradeoff": "Reveal payoff later", "reader_path": [premise, conclusion]}}
        result_first = {**deepcopy(option), "id": "result"}
        result_first["narrative"].update(opening="Why does this result occur?", tradeoff="Earlier payoff",
                                         reader_path=[preview, premise, conclusion])
        data = {"options": [option, result_first]}
        planning.narratives(data, self.research)
        bad = deepcopy(data)
        bad["options"][1]["narrative"]["reader_path"] = [conclusion, premise]
        with self.assertRaisesRegex(ValueError, "result/c: premise"):
            planning.narratives(bad, self.research)

    def test_venue_profiles_check_scope_and_require_primary_evidence(self):
        versions = {"goal_brief": "goal", "target_requirements": "rules", "exemplar_analysis": "pattern"}
        profiles = []
        for pid, track, change in [("theory", "Theory", "Move assumptions before theorem"),
                                   ("system", "System", "Move diagnostic experiment before proof")]:
            scope = {"venue": "Fictional venue", "year": "2001", "track": track, "submission_type": "Article"}
            source = {"id": "rules", "kind": "official", "status": "current", "scope": scope, "passage": self.ref,
                      "url": "https://example.org/guide", "applicability": "Full paper",
                      "checked_on": "2001-01-01", "valid_until": "2001-12-31"}
            rec = {"id": "default", "basis": "requirement", "anchor": "Theory section", "claim_id": "C",
                   "source_id": "rules", "change": change, "rationale": "Reader task", "tradeoff": "Detail deferred"}
            sim = dict(rec, id="technical", basis="reviewer", perspective="technical correctness")
            profiles.append({"id": pid, "scope": scope, "sources": [source], "recommendations": [rec, sim]})
        data = {"version": "1", "reviewed_artifacts": versions, "as_of": "2001-04-01",
                "selected_profile": "theory", "profiles": profiles}
        planning.venue_review(data, versions, self.research, Files(self.root))
        data["as_of"] = "2002-01-01"
        with self.assertRaisesRegex(ValueError, "outdated"):
            planning.venue_review(data, versions, self.research, Files(self.root))

    def test_strengthening_ranks_checks_and_preserves_completed_outcomes(self):
        base = {"status": "proposed", "claim_ids": ["C"], "evidence": [self.ref],
                "decision": "Set scope of fictional claim", "cost_hours": 2, "diagnostic_strength": 3}
        proof = {**base, "id": "theory", "kind": "blocker", "gap": "Possible omitted assumption",
                 "check": {"action": "Test smallest counterexample", "baseline": "Use same finite domain",
                           "input": "Two-element domain", "stop": "Stop when the counterexample is found",
                           "positive": "Narrow the theorem", "negative": "Prove remaining cases",
                           "claim_narrowing": "State finite domain only"}}
        empirical = {**base, "id": "empirical", "kind": "enhancement", "gap": "Comparator missing",
                     "check": {**proof["check"], "action": "Run comparator at identical conditions",
                               "positive": "Report improvement", "negative": "Retain baseline parity"}}
        prose = {**base, "id": "prose", "kind": "presentation", "gap": "Unclear term",
                 "check": {**proof["check"], "action": "Check glossary occurrence"}}
        completed = {**base, "id": "existing", "kind": "enhancement", "status": "resolved",
                     "gap": "Check a premise", "outcome_evidence": [self.ref], "outcome": "Premise established"}
        spec = {"version": "1", "research_map_sha256": "map", "author_focus_sha256": "focus",
                "gaps": [empirical, prose, proof, completed], "ranked_ids": ["theory", "empirical", "prose"]}
        planning.strengthening(spec, self.research, "map", "focus")
        proof["check"]["quality_guard"] = "The candidate satisfies the declared premises"
        with self.assertRaisesRegex(ValueError, "missing inconclusive"):
            planning.strengthening(spec, self.research, "map", "focus")
        proof["check"]["inconclusive"] = "Retain the verified claim while investigating the premise"
        planning.strengthening(spec, self.research, "map", "focus")
        with self.assertRaisesRegex(ValueError, "research_map_sha256"):
            planning.strengthening(spec, self.research, "new map", "focus")
        spec["research_map_sha256"] = "new map"
        proof.update(status="resolved", outcome_evidence=[self.ref], outcome="Witness found; statement narrowed")
        spec["ranked_ids"].remove("theory")
        planning.strengthening(spec, self.research, "new map", "focus")

    def test_assessment_keeps_draft_and_submission_readiness_distinct(self):
        option = {"id": "A", "central_claim": "C", "claim_ids": ["C"], "assertion": "supported",
                  "narrative": {}, "paper_plan": {
                      "venue_profile_id": None, "audience_fit": "Fixture theory readers",
                      "placements": [{"claim_id": "C", "where": "main", "reason": "Core of the fixture"}],
                      "gap_ids": [], "assessment": {
                          "venue": {"status": "unverified", "basis": "No named target has been verified",
                                    "next": "Check the target type and readers"},
                          "contribution": {"status": "supported", "basis": "Named comparator from the fixture"},
                          "evidence": {"status": "supported", "basis": "The proof covers only the stated scope"},
                          "narrative": {"status": "supported", "basis": "The proof is in the main text"},
                          "strengthening": {"status": "supported", "basis": "Extra check only affects submission"},
                      },
                  }}
        data = {"options": [option]}
        no_gaps = {"gaps": [], "ranked_ids": []}
        planning.paper_plans(data, self.research, None, no_gaps)
        view = planning.assessment_readiness(option["paper_plan"], [])
        self.assertEqual((view["draft"], view["submission_fit"]), ("supported", "unverified"))

        plan = option["paper_plan"]
        plan["venue_profile_id"] = "target"
        plan["assessment"]["venue"] = {"status": "supported", "basis": "The official fixture permits this type",
                                       "source_ids": ["rules"]}
        venue = {"profiles": [{"id": "target",
                               "sources": [{"id": "rules", "kind": "official", "status": "current"}]}]}
        plan["gap_ids"] = ["G1"]
        blocker = {"id": "G1", "kind": "blocker", "claim_ids": ["C"], "gate": "submission"}
        gaps = {"gaps": [blocker], "ranked_ids": ["G1"]}
        planning.paper_plans(data, self.research, venue, gaps)
        view = planning.assessment_readiness(plan, [blocker])
        self.assertEqual((view["draft"], view["submission_fit"]), ("supported", "blocked"))

        blocker["gate"] = "claim"
        with self.assertRaisesRegex(ValueError, "claim blocker"):
            planning.paper_plans(data, self.research, venue, gaps)
        plan["assessment"]["evidence"].update(status="conditional", next="Check the disputed premise")
        planning.paper_plans(data, self.research, venue, gaps)
        self.assertEqual(planning.assessment_readiness(plan, [blocker])["draft"], "blocked")

        plan["assessment"]["venue"]["source_ids"] = ["missing"]
        with self.assertRaisesRegex(ValueError, "current official source"):
            planning.paper_plans(data, self.research, venue, gaps)

    def test_assessment_binds_closest_work_to_the_same_resolved_claim(self):
        contribution = {"status": "supported", "basis": "A new proof for an equivalent result",
                        "closest_comparison_id": "near"}
        assessments = {key: {"status": "supported", "basis": "Synthetic evidence"}
                       for key in ("evidence", "narrative", "strengthening")}
        assessments.update(contribution=contribution,
                           venue={"status": "unverified", "basis": "Undecided", "next": "Check the target"})
        plan = {"venue_profile_id": None, "audience_fit": "Fixture readers", "gap_ids": [],
                "placements": [{"claim_id": "C", "where": "main", "reason": "Main scope"}],
                "assessment": assessments}
        data = {"options": [{"id": "A", "central_claim": "C", "claim_ids": ["C"], "assertion": "supported",
                             "narrative": {}, "paper_plan": plan}]}
        near = {"id": "near", "claim_id": "C", "access": "full_text", "relation": "equivalent"}
        prior = {"comparisons": [near]}
        gaps = {"gaps": [], "ranked_ids": []}
        planning.paper_plans(data, self.research, None, gaps, prior)
        near["claim_id"] = "P"
        with self.assertRaisesRegex(ValueError, "central claim"):
            planning.paper_plans(data, self.research, None, gaps, prior)
        near.update(claim_id="C", relation="unresolved", access="abstract")
        with self.assertRaisesRegex(ValueError, "unresolved closest comparison"):
            planning.paper_plans(data, self.research, None, gaps, prior)
        del contribution["closest_comparison_id"]
        planning.paper_plans(data, self.research, None, gaps, prior)
        with self.assertRaisesRegex(ValueError, "closest_comparison_id"):
            planning.paper_plans(data, self.research, None, gaps, prior, require_assessment=True)
        contribution.update(status="unverified", next="Read the full text and compare assumptions",
                            closest_comparison_id="near")
        planning.paper_plans(data, self.research, None, gaps, prior, require_assessment=True)

    def test_assessment_rejects_unverified_claims_and_missing_criteria(self):
        self.research["claims"][1]["status"] = "unverified"
        assessments = {key: {"status": "supported", "basis": "Synthetic basis"}
                       for key in ("contribution", "evidence", "narrative", "strengthening")}
        assessments["venue"] = {"status": "unverified", "basis": "Undecided", "next": "Find the venue"}
        plan = {"venue_profile_id": None, "audience_fit": "Synthetic readers", "gap_ids": [],
                "placements": [{"claim_id": "C", "where": "main", "reason": "Main scope"}],
                "assessment": assessments}
        data = {"options": [{"id": "A", "central_claim": "C", "claim_ids": ["C"], "assertion": "proposal",
                             "narrative": {}, "paper_plan": plan}]}
        with self.assertRaisesRegex(ValueError, "unverified or proposed claims"):
            planning.paper_plans(data, self.research, None, {"gaps": [], "ranked_ids": []})
        del assessments["narrative"]
        with self.assertRaisesRegex(ValueError, "assessment criteria"):
            planning.paper_plans(data, self.research, None, {"gaps": [], "ranked_ids": []})

    def test_strengthening_mismatch_reports_expected_order_and_comparison_hash_helper_matches(self):
        check = {"action": "Check edge case", "input": "small grid", "baseline": "same grid",
                 "stop": "1h", "positive": "keep bound", "negative": "narrow bound", "claim_narrowing": "finite"}
        plan = {"version": "1", "research_map_sha256": "fixture-map", "author_focus_sha256": "f" * 64,
                "gaps": [{"id": "G1", "claim_ids": ["C"], "evidence": [{"path": "prior.txt", "start": 1, "end": 1}],
                          "gap": "Lower priority", "kind": "enhancement", "decision": "appendix", "status": "proposed",
                          "check": check, "diagnostic_strength": 1, "cost_hours": 4},
                         {"id": "G2", "claim_ids": ["C"], "evidence": [{"path": "prior.txt", "start": 1, "end": 1}],
                          "gap": "Blocker", "kind": "blocker", "decision": "main claim", "status": "proposed",
                          "check": check, "diagnostic_strength": 3, "cost_hours": 1}],
                "ranked_ids": ["G1", "G2"]}
        with self.assertRaisesRegex(ValueError, r'expected: \["G2", "G1"\]'):
            planning.strengthening(plan, self.research, "fixture-map", "f" * 64)
        row = {"id": "CMP1", "claim_id": "C", "identity": "Prior", "source_version": "v1",
               "task": "same", "assumptions": "same", "result": "bound", "scope_fit": "matched",
               "increment": "tighter", "matched_scope": "matched", "relation": "extension",
               "access": "full_text", "passage": self.ref}
        digest = planning.comparison_review_sha256("fixture-map", row)
        row["author_review"] = {"message_ref": "fixture", "quote": "Confirmed", "sha256": digest}
        planning.comparisons({"version": "1", "research_map_sha256": "fixture-map",
                              "search_scope": "local", "coverage_limits": "synthetic", "comparisons": [row]},
                             self.research, "fixture-map", Files(self.root))

    def test_figure_plan_and_notation_ledger_enforce_bindings_and_scope_uniqueness(self):
        figs = {"version": "1", "research_map_sha256": "fixture-map",
                "items": [{"id": "Fig1", "kind": "figure", "placement": "main", "claim_ids": ["C"],
                           "message": "Synthetic method tightens the bound", "comparison": "Against baseline A",
                           "caption_requirements": "Define axes, units, error bars and regime",
                           "source": "scripts/plot_fig1.py"}]}
        planning.figure_plan(figs, self.research, "fixture-map")
        bad_claim = deepcopy(figs)
        bad_claim["items"][0]["claim_ids"] = ["UNKNOWN"]
        with self.assertRaisesRegex(ValueError, "distinct existing claim IDs"):
            planning.figure_plan(bad_claim, self.research, "fixture-map")
        bad_kind = deepcopy(figs)
        bad_kind["items"][0]["kind"] = "diagram"
        with self.assertRaisesRegex(ValueError, "kind must be figure or table"):
            planning.figure_plan(bad_kind, self.research, "fixture-map")

        ledger = {"version": "1", "research_map_sha256": "fixture-map",
                  "entries": [{"symbol": "L_m", "meaning": "Synthetic window length",
                               "scope": "global", "first_defined_in": "Section 2"},
                              {"symbol": "L_m", "meaning": "Local auxiliary index",
                               "scope": "Appendix A", "first_defined_in": "Appendix A"}]}
        planning.notation_ledger(ledger, "fixture-map")
        dup = deepcopy(ledger)
        dup["entries"][1]["scope"] = "global"
        with self.assertRaisesRegex(ValueError, "duplicate symbol within the same scope"):
            planning.notation_ledger(dup, "fixture-map")

    def test_prior_search_protocol_and_multi_role_mock_review_validation(self):
        comp = {"id": "CMP1", "claim_id": "C", "identity": "Synthetic Prior", "source_version": "v1",
                "task": "same", "assumptions": "same", "result": "bound", "scope_fit": "matched",
                "increment": "tighter", "matched_scope": "matched", "relation": "extension",
                "access": "full_text", "passage": self.ref}
        prior = {"version": "1", "research_map_sha256": "fixture-map",
                 "search_scope": "local", "coverage_limits": "synthetic",
                 "search_protocol": {
                     "snowballing": "Checked backward and forward citations of CMP1",
                     "recent_window": "2024-01 to 2026-11 preprints and main proceedings",
                     "terminology_variants": ["term A", "term B"],
                     "databases": ["arXiv", "OpenAlex"],
                 },
                 "comparisons": [comp]}
        planning.comparisons(prior, self.research, "fixture-map", Files(self.root))
        bad_proto = deepcopy(prior)
        bad_proto["search_protocol"]["databases"] = []
        with self.assertRaisesRegex(ValueError, "databases needs a nonempty text list"):
            planning.comparisons(bad_proto, self.research, "fixture-map", Files(self.root))

        finding = {"id": "F1", "severity": "major", "anchor": "Section 1", "claim_id": "C",
                   "objection": "Scope condition is implicit in the introduction.",
                   "decisive_question": "Does the bound hold outside the stated finite window?"}
        review = {"version": "1", "research_map_sha256": "fixture-map",
                  "target_context": "Synthetic interdisciplinary venue category",
                  "roles": {
                      "editor_triage": {"verdict_summary": "Broad relevance needs clearer framing",
                                        "findings": [{**finding, "id": "E1", "section": "Abstract", "claim_id": None}]},
                      "domain_novelty": {"verdict_summary": "Clarify advance over CMP1",
                                         "findings": [{**finding, "id": "N1"}]},
                      "method_soundness": {"verdict_summary": "Check edge assumption",
                                           "findings": [{**finding, "id": "M1", "severity": "fatal"}]},
                  },
                  "decisive_questions": ["State the exact assumption separating C from CMP1."]}
        planning.mock_review(review, self.research, "fixture-map")
        missing_role = deepcopy(review)
        del missing_role["roles"]["editor_triage"]
        with self.assertRaisesRegex(ValueError, "editor_triage, domain_novelty and method_soundness"):
            planning.mock_review(missing_role, self.research, "fixture-map")
        unanchored = deepcopy(review)
        unanchored["roles"]["domain_novelty"]["findings"][0]["claim_id"] = "UNKNOWN"
        with self.assertRaisesRegex(ValueError, "anchor finding"):
            planning.mock_review(unanchored, self.research, "fixture-map")

    def test_readiness_checklist_validates_all_categories_and_surfaces_open_items(self):
        items = [
            {"id": "R1", "category": "claims_scope", "question": "Claims match scope?",
             "answer": "yes", "anchor": "Abstract, Section 1", "justification": "Finite scope stated."},
            {"id": "R2", "category": "limitations", "question": "Limitations explicit?",
             "answer": "yes", "anchor": "Section 6", "justification": "Failure modes listed."},
            {"id": "R3", "category": "reproducibility_stats", "question": "Uncertainty reported?",
             "answer": "no", "justification": "Pending multi-seed variance table."},
            {"id": "R4", "category": "code_data_availability", "question": "Code available?",
             "answer": "yes", "anchor": "Appendix B", "justification": "Anonymized bundle ready."},
            {"id": "R5", "category": "policy_ethics", "question": "Ethics applicable?",
             "answer": "na", "justification": "Purely synthetic/theoretical analysis."},
        ]
        checklist = {"version": "1", "manuscript_sha256": "m" * 64,
                     "venue_context": "Synthetic conference", "items": items}
        summary = planning.readiness_checklist(checklist, "m" * 64)
        self.assertEqual(summary["counts"], {"yes": 3, "no": 1, "na": 1})
        self.assertEqual(summary["open_items"], ["R3"])

        missing_anchor = deepcopy(checklist)
        del missing_anchor["items"][0]["anchor"]
        with self.assertRaisesRegex(ValueError, "section anchor"):
            planning.readiness_checklist(missing_anchor, "m" * 64)

        missing_cat = deepcopy(checklist)
        missing_cat["items"].pop()
        with self.assertRaisesRegex(ValueError, "policy_ethics"):
            planning.readiness_checklist(missing_cat, "m" * 64)
