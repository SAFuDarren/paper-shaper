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
        with self.assertRaisesRegex(ValueError, "research_map_sha256"):
            planning.strengthening(spec, self.research, "new map", "focus")
        spec["research_map_sha256"] = "new map"
        proof.update(status="resolved", outcome_evidence=[self.ref], outcome="Witness found; statement narrowed")
        spec["ranked_ids"].remove("theory")
        planning.strengthening(spec, self.research, "new map", "focus")
