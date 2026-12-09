"""Verify decision-first render, preference capture/enforcement, and author_voice mode (#64)."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "tests"))

import review_render


class AuthorTouchpointsTest(unittest.TestCase):
    def test_decision_first_render_places_decision_candidates_selfcheck_before_details(self):
        node = {
            "id": "R04",
            "result_summary": "Compare two candidate L0 framings.",
            "blocking_issues": [],
            "open_items": [],
            "choices": [{
                "id": "mainline",
                "prompt": "Pick the L0 framing",
                "options": [
                    {"id": "M1", "label": "Latency bound"},
                    {"id": "M2", "label": "Memory-latency Pareto"},
                ],
            }],
        }
        records = {
            "mainline_options": {
                "options": [
                    {"id": "M1", "contribution": "empirical", "l0": "Bounded caching cuts latency by 30%.",
                     "central_concept": "bounded cache", "tradeoffs": "Narrower scope; cleaner claim.",
                     "paper_plan": {"venue_profile_id": "v1", "gap_ids": [], "placements": [],
                                    "assessment": {k: {"status": "supported", "basis": "ok"}
                                                   for k in ("venue", "contribution", "evidence", "narrative", "strengthening")}}},
                    {"id": "M2", "contribution": "empirical", "l0": "Bounded caching improves the memory-latency frontier.",
                     "central_concept": "Pareto frontier", "tradeoffs": "Broader claim; needs extra baseline.",
                     "paper_plan": {"venue_profile_id": "v1", "gap_ids": [], "placements": [],
                                    "assessment": {k: {"status": "conditional", "basis": "needs check", "next": "run"}
                                                   for k in ("venue", "contribution", "evidence", "narrative", "strengthening")}}},
                ],
            },
            "strengthening_plan": {"gaps": []},
            "selfcheck_report": {"passed": True, "report_sha256": "abc1234567890",
                                 "total_findings": 0, "blocking_count": 0, "residuals": []},
            "attention_budget": {"page_limit": 8, "units": [
                {"unit_id": "results", "role": "central", "share": 0.45},
                {"unit_id": "method", "role": "load_bearing", "share": 0.35},
            ]},
            "unit_plan": {"plans": {"arch1": {"order": "all_plans_first", "units": [
                {"id": "results", "title": "Results", "message": "30% drop"},
                {"id": "method", "title": "Method", "message": "Bounded cache design"},
            ]}}},
            "figure_plan": {"items": [{
                "id": "fig1", "kind": "figure", "role": "figure", "placement": "main",
                "claim_ids": ["C1"], "message": "Latency curve", "comparison": "vs LRU",
                "caption_requirements": "Result first", "source": "plot.py",
            }]},
        }
        md = review_render.render(node, "deliv-1", records)
        idx_choices = md.index("## Author choices")
        idx_l0 = md.index("## L0 claims and central concepts")
        idx_carrier = md.index("## Attention budget and carrier map")
        idx_sc = md.index("## Self-check summary")
        idx_details = md.index("<details>")
        idx_assess = md.index("## Assessments")
        self.assertLess(idx_choices, idx_l0)
        self.assertLess(idx_l0, idx_carrier)
        self.assertLess(idx_carrier, idx_sc)
        self.assertLess(idx_sc, idx_details)
        self.assertLess(idx_details, idx_assess)

    def test_preference_captured_on_revise_is_confirmed_and_enforced_on_later_unit(self):
        from test_framework import FrameworkCLI
        harness = FrameworkCLI("test_legacy_workflow_keeps_its_old_contract_without_rewriting_approvals")
        harness.setUp()
        try:
            # R01 -> revise with explicit phrasing correction -> proposed preference
            delivery = harness.deliver()
            rev = harness.cli(
                "review", "--decision", "revise",
                "--delivery-id", delivery["delivery_id"],
                "--message-ref", "msg-rev-1",
                "--quote", "Please tighten the scope and never write 'game-changing paradigm' in this paper.",
            )
            self.assertEqual(len(rev["proposed_preferences"]), 1)
            self.assertEqual(rev["proposed_preferences"][0]["pattern"], "game-changing paradigm")

            # Resubmit R01 and confirm preference on approve
            delivery2 = harness.deliver()
            app = harness.cli(
                "review", "--decision", "approve",
                "--delivery-id", delivery2["delivery_id"],
                "--message-ref", "msg-app-1",
                "--quote", "Approved, and confirm that preference rule.",
                "--confirm-preferences",
            )
            self.assertEqual(len(app["confirmed_preferences"]), 1)

            # Later packet inherits the confirmed preference
            r02_pkt = harness.cli("packet")
            self.assertEqual(len(r02_pkt["author_preferences"]), 1)
            self.assertIn("game-changing paradigm", r02_pkt["author_preferences"][0]["rule"])

            # Later unit selfcheck catches the banned phrase automatically
            harness.deliver()
            harness.approve()
            proj_root = Path(harness.state()["project_root"])
            (proj_root / "later_unit.tex").write_text(
                "\\documentclass{article}\\begin{document}\n"
                "\\section{Results}\n"
                "Our game-changing paradigm lowers tail latency.\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            sc = harness.cli("selfcheck", "--draft", "later_unit.tex")
            bp_hits = [f for f in sc["findings"] if f["check_id"] == "check:lint.boilerplate"]
            self.assertTrue(any("game-changing paradigm" in f["message"] for f in bp_hits), sc["findings"])
        finally:
            harness.doCleanups()

    def test_author_voice_switching_changes_which_units_return_to_author(self):
        from test_framework import FrameworkCLI
        harness = FrameworkCLI("test_legacy_workflow_keeps_its_old_contract_without_rewriting_approvals")
        harness.setUp()
        try:
            harness.baseline(plans={"A": {"order": "all_plans_first", "units": [
                {"id": "intro", "title": "Introduction"},
                {"id": "method", "title": "Method"},
            ]}})
            harness.finish_plans(["intro", "method"])
            # Default author_voice is bounded_ai_draft -> intro defaults to bounded_ai_draft
            res_default = harness.cli(
                "authorize", "--unit", "intro",
                "--message-ref", "msg-auth-1", "--quote", "Authorize intro with default voice",
            )
            self.assertEqual(res_default["method"], "bounded_ai_draft")
            self.assertFalse(res_default["return_to_author"])

            # Switch author_voice to author_drafts -> intro goes back to author, method stays bounded_ai_draft
            res_intro = harness.cli(
                "authorize", "--unit", "intro", "--author-voice", "author_drafts",
                "--message-ref", "msg-auth-2", "--quote", "I want to write intro in my own voice",
            )
            self.assertEqual(res_intro["method"], "author_drafts")
            self.assertTrue(res_intro["return_to_author"])

            res_method = harness.cli(
                "authorize", "--unit", "method",
                "--message-ref", "msg-auth-3", "--quote", "Authorize method body unit",
            )
            self.assertEqual(res_method["method"], "bounded_ai_draft")
            self.assertFalse(res_method["return_to_author"])

            pkt = harness.cli("packet")
            self.assertEqual(pkt["node"], "R07:intro")
            self.assertTrue(pkt["writing_authority"]["return_to_author"])
            self.assertEqual(pkt["writing_authority"]["author_voice"], "author_drafts")
        finally:
            harness.doCleanups()


if __name__ == "__main__":
    unittest.main()
