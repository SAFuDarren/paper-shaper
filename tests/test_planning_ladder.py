"""Verify compression-ladder planning records, validation, templates, rendering, and inheritance (#60)."""

import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "tests"))

import artifact_templates
import planning_records as pr
import review_render

FAKE_SHA = "a" * 64


def sample_research():
    return {
        "claims": [
            {"id": "C1", "statement": "Bounded cache cuts tail latency", "status": "supported",
             "sources": [{"path": "exp.txt", "start": 1, "end": 5}]},
            {"id": "C2", "statement": "Memory remains bounded under fixed cap", "status": "supported",
             "sources": [{"path": "exp.txt", "start": 6, "end": 10}]},
            {"id": "C3", "statement": "Secondary heuristic tuning note", "status": "supported",
             "sources": [{"path": "exp.txt", "start": 11, "end": 12}]},
        ],
        "links": [],
    }


class PlanningLadderUnitTest(unittest.TestCase):
    def test_templates_cover_all_new_and_extended_roles(self):
        expected_new = (
            "exemplar_ladder", "whiteboard", "attention_budget",
            "section_plan", "term_ledger", "compression_failures", "author_preferences",
        )
        for role in expected_new:
            self.assertIn(role, artifact_templates.ROLES)
            skel = artifact_templates.skeleton(role, {"research_map": FAKE_SHA})
            self.assertIsInstance(skel, dict)
            self.assertEqual(skel["version"], "1")
        ml = artifact_templates.skeleton("mainline_options", {"research_map": FAKE_SHA})
        self.assertIn("l0", ml["options"][0])
        self.assertIn("central_concept", ml["options"][0])
        self.assertIn("exported_results", ml["options"][0])
        fp = artifact_templates.skeleton("figure_plan", {"research_map": FAKE_SHA})
        for key in ("role", "size", "style_key", "panels", "axes", "table_spec"):
            self.assertIn(key, fp["items"][0])
        up = artifact_templates.skeleton("unit_plan", {}, architecture_ids=("arch1",))
        self.assertIn("message", up["plans"]["arch1"]["units"][0])
        self.assertIn("length_budget", up["plans"]["arch1"]["units"][0])
        nl = artifact_templates.skeleton("notation_ledger", {"research_map": FAKE_SHA})
        self.assertIn("terms", nl)

    def test_exemplar_ladder_accepts_full_text_and_rejects_partial_whole_paper_conclusions(self):
        good = {
            "version": "1",
            "research_map_sha256": FAKE_SHA,
            "exemplars": [{
                "id": "ex1", "identity": "Prior Top Paper (2025)", "source_version": "v1",
                "access": "full_text",
                "l0": "Structured pruning recovers 95% accuracy at half memory.",
                "displays": [{"id": "fig1", "kind": "figure", "message": "Pareto frontier"}],
                "lead_sentences": [{"section": "Intro", "function": "problem", "text": "Memory limits deployment."}],
                "carrier_division": {"figures": "curves", "tables": "exact scores", "prose": "causes"},
                "restraint_counts": {"main_theorems": 1, "main_displays": 3, "floats_per_page": 1},
                "skim_path": ["title", "abstract", "fig1", "tab1"],
                "practices_to_borrow": [{"practice": "overview table on page 2", "scope": "empirical track"}],
            }],
        }
        pr.exemplar_ladder(good, FAKE_SHA)

        bad = copy.deepcopy(good)
        bad["exemplars"][0]["access"] = "abstract"
        with self.assertRaisesRegex(ValueError, "full_text access"):
            pr.exemplar_ladder(bad, FAKE_SHA)

        # Abstract-only exemplar without whole-paper conclusions is allowed
        abstract_only = {
            "version": "1", "research_map_sha256": FAKE_SHA,
            "exemplars": [{"id": "ex2", "identity": "Paywalled Paper", "source_version": "v1", "access": "abstract"}],
        }
        pr.exemplar_ladder(abstract_only, FAKE_SHA)

    def test_r04_option_ladder_and_drawer_honesty_validations(self):
        research = sample_research()
        claims = {c["id"]: c for c in research["claims"]}
        good_opt = {
            "id": "M1", "claim_ids": ["C1", "C2"], "central_claim": "C1",
            "l0": "Bounded caching cuts tail latency by 30% under fixed memory.",
            "central_concept": "bounded index cache",
            "exported_results": [{
                "id": "thm1", "name": "Latency Bound", "claim_id": "C1",
                "statement": "Under bounded arrival rate, tail latency drops by 30%.",
                "established_in": "Section 3",
                "premises": [{"text": "Bounded arrival rate", "where": "main", "claim_id": "C2"}],
            }],
        }
        pr.option_ladder(good_opt, claims, {"C1": "main", "C2": "main"})

        # Multi-sentence L0 rejected
        bad_l0 = copy.deepcopy(good_opt)
        bad_l0["l0"] = "First sentence here. Second sentence breaks L0."
        with self.assertRaisesRegex(ValueError, "single sentence"):
            pr.option_ladder(bad_l0, claims)

        # Exported result premise outside main text rejected
        bad_prem = copy.deepcopy(good_opt)
        bad_prem["exported_results"][0]["premises"][0]["where"] = "appendix"
        with self.assertRaisesRegex(ValueError, "premises must live in main text"):
            pr.option_ladder(bad_prem, claims)

        # Premise claim placed outside main text rejected
        with self.assertRaisesRegex(ValueError, "placed outside main text"):
            pr.option_ladder(good_opt, claims, {"C1": "main", "C2": "reserve"})

    def test_whiteboard_and_attention_budget_validations(self):
        good_wb = {
            "version": "1", "research_map_sha256": FAKE_SHA,
            "l0": "Bounded caching cuts tail latency.",
            "central_concept": "bounded index cache",
            "main_results": ["Result 1", "Result 2"],
            "displays": ["fig1", "tab1"],
        }
        pr.whiteboard(good_wb, FAKE_SHA)

        over_res = copy.deepcopy(good_wb)
        over_res["main_results"] = ["R1", "R2", "R3", "R4", "R5"]
        with self.assertRaisesRegex(ValueError, "main_results"):
            pr.whiteboard(over_res, FAKE_SHA)

        over_disp = copy.deepcopy(good_wb)
        over_disp["displays"] = ["d1", "d2", "d3", "d4", "d5"]
        with self.assertRaisesRegex(ValueError, "4 displays"):
            pr.whiteboard(over_disp, FAKE_SHA)

        good_budget = {
            "version": "1", "research_map_sha256": FAKE_SHA, "page_limit": 8,
            "units": [
                {"unit_id": "main_results", "role": "central", "share": 0.45},
                {"unit_id": "method", "role": "load_bearing", "share": 0.30},
                {"unit_id": "ablation", "role": "defensive", "share": 0.15},
                {"unit_id": "side_notes", "role": "side", "share": 0.10},
            ],
        }
        pr.attention_budget(good_budget, FAKE_SHA)

        bad_budget = copy.deepcopy(good_budget)
        bad_budget["units"][3]["share"] = 0.50
        bad_budget["units"][0]["share"] = 0.25
        bad_budget["units"][1]["share"] = 0.15
        bad_budget["units"][2]["share"] = 0.10
        with self.assertRaisesRegex(ValueError, "side unit.*exceeds central unit"):
            pr.attention_budget(bad_budget, FAKE_SHA)

    def test_figure_plan_notation_symbol_size_and_table_spec_validations(self):
        research = sample_research()
        notation = {
            "version": "1", "research_map_sha256": FAKE_SHA,
            "entries": [{"symbol": "\\tau", "meaning": "tail latency", "scope": "all", "first_defined_in": "Sec 2"}],
            "terms": [{"term": "bounded cache", "plain_definition": "fixed-capacity index store",
                       "first_defined_in": "Intro", "avoid_synonyms": ["capped buffer"], "internal": False}],
        }
        pr.notation_ledger(notation, FAKE_SHA)

        good_fp = {
            "version": "1", "research_map_sha256": FAKE_SHA,
            "items": [
                {
                    "id": "fig1", "kind": "figure", "role": "figure", "claim_role": "central",
                    "placement": "main", "size": "full", "style_key": "palette-v1",
                    "claim_ids": ["C1"], "message": "Latency drops 30%",
                    "comparison": "Ours vs baseline", "caption_requirements": "Result first", "source": "plot.py",
                    "panels": [{"id": "a", "fixed": "memory=64MB", "varies": "load"}],
                    "axes": [{"label": "Tail latency", "quantity": "p99 latency", "unit": "ms", "notation_symbol": "\\tau"}],
                },
                {
                    "id": "tab1", "kind": "table", "role": "overview_table", "claim_role": "central",
                    "placement": "main", "size": "column", "style_key": "palette-v1",
                    "claim_ids": ["C1", "C2"], "message": "Exact metrics across workloads",
                    "comparison": "Ours vs baseline", "caption_requirements": "State bold rule", "source": "metrics.json",
                    "table_spec": {
                        "placement": "main", "decimals": 1, "highlight_rule": "Bold marks lowest latency.",
                        "columns": [{"id": "m1", "header": "p99", "unit": "ms", "decimals": 1}],
                        "rows": [{"id": "r1", "label": "Ours", "cells": [
                            {"column_id": "m1", "value": 12.4, "source_path": "metrics.json", "highlight": True}
                        ]}],
                    },
                },
            ],
        }
        pr.figure_plan(good_fp, research, FAKE_SHA, notation=notation, central_claim="C1")

        # Unknown notation_symbol rejected
        bad_sym = copy.deepcopy(good_fp)
        bad_sym["items"][0]["axes"][0]["notation_symbol"] = "\\unknown"
        with self.assertRaisesRegex(ValueError, "unknown notation_symbol"):
            pr.figure_plan(bad_sym, research, FAKE_SHA, notation=notation, central_claim="C1")

        # Full-width display for side result rejected
        bad_size = copy.deepcopy(good_fp)
        bad_size["items"][0]["claim_role"] = "side"
        bad_size["items"][0]["claim_ids"] = ["C3"]
        with self.assertRaisesRegex(ValueError, "central claim may be full width"):
            pr.figure_plan(bad_size, research, FAKE_SHA, notation=notation, central_claim="C1")

        # Oversized main table_spec rejected
        bad_tab = copy.deepcopy(good_fp)
        bad_tab["items"][1]["table_spec"]["rows"] = [
            {"id": f"r{i}", "label": f"R{i}", "cells": [{"column_id": "m1", "value": i, "source_path": "m.json"}]}
            for i in range(9)
        ]
        with self.assertRaisesRegex(ValueError, "8x6 limit"):
            pr.figure_plan(bad_tab, research, FAKE_SHA, notation=notation, central_claim="C1")

    def test_section_plan_compression_failures_and_author_preferences(self):
        research = sample_research()
        good_sp = {
            "version": "1", "research_map_sha256": FAKE_SHA,
            "unit_id": "results", "section_message": "Bounded caching lowers latency across workloads.",
            "blocks": [{
                "id": "b1", "function": "main_result",
                "lead_sentence": "Bounded caching lowers p99 latency by 30% on all three workloads.",
                "support": ["Matches fixed-memory hypothesis", "Outperforms LRU baseline"],
                "evidence_refs": [
                    {"claim_id": "C1", "carrier": "table", "ref": "tab1", "numeric_items": 8},
                    {"claim_id": "C1", "carrier": "prose", "ref": "summary", "numeric_items": 1},
                ],
                "display_refs": ["fig1", "tab1"],
                "opens_question": "How sensitive is the gain to skew?",
                "length_budget": 10,
            }],
        }
        pr.section_plan(good_sp, FAKE_SHA, research)

        # Reject >= 4 numeric items routed to prose
        bad_prose_nums = copy.deepcopy(good_sp)
        bad_prose_nums["blocks"][0]["evidence_refs"][1]["numeric_items"] = 4
        with self.assertRaisesRegex(ValueError, "numeric items to prose"):
            pr.section_plan(bad_prose_nums, FAKE_SHA, research)

        # Reject malformed block (> 4 support items)
        bad_support = copy.deepcopy(good_sp)
        bad_support["blocks"][0]["support"] = ["s1", "s2", "s3", "s4", "s5"]
        with self.assertRaisesRegex(ValueError, "1 to 4"):
            pr.section_plan(bad_support, FAKE_SHA, research)

        # Compression failures & author preferences
        pr.compression_failures({
            "version": "1", "research_map_sha256": FAKE_SHA,
            "failures": [{"id": "cf1", "target": "l0", "suspected_cause": "Two unrelated claims", "reopen_stage": "R04"}],
        }, FAKE_SHA)
        with self.assertRaisesRegex(ValueError, "target"):
            pr.compression_failures({
                "version": "1", "research_map_sha256": FAKE_SHA,
                "failures": [{"id": "cf1", "target": "bad_target", "suspected_cause": "x", "reopen_stage": "R04"}],
            }, FAKE_SHA)

        pr.author_preferences({
            "version": "1",
            "rules": [{"id": "p1", "category": "banned_phrase", "rule": "Avoid 'it is worth noting'",
                       "pattern": "it is worth noting", "message_ref": "msg-42", "confirmed": True}],
        })
        with self.assertRaisesRegex(ValueError, "category"):
            pr.author_preferences({
                "version": "1",
                "rules": [{"id": "p1", "category": "unknown", "rule": "x", "message_ref": "msg-42"}],
            })

    def test_end_to_end_workflow_validates_renders_and_inherits_ladder_records(self):
        from test_framework import FrameworkCLI
        harness = FrameworkCLI("test_legacy_workflow_keeps_its_old_contract_without_rewriting_approvals")
        harness.setUp()
        try:
            # R01, R02
            harness.deliver()
            harness.approve()
            harness.deliver()
            harness.approve()
            r02 = next(n for n in harness.state()["nodes"] if n["id"] == "R02")
            rm_art = next(a for a in r02["artifacts"] if a["role"] == "research_map")
            rm_sha = rm_art["sha256"]

            # R03 with exemplar_ladder & author_preferences
            harness.cli("start")
            r03_art = harness.work / "r03"
            r03_art.mkdir(parents=True, exist_ok=True)
            (r03_art / "req.md").write_text("Venue req\n", encoding="utf-8")
            (r03_art / "ex.md").write_text("Exemplar notes\n", encoding="utf-8")
            (r03_art / "principles.md").write_text("Guiding principles\n", encoding="utf-8")
            (r03_art / "ex_ladder.json").write_text(json.dumps({
                "version": "1", "research_map_sha256": rm_sha,
                "exemplars": [{
                    "id": "ex1", "identity": "Exemplar A", "source_version": "v1", "access": "full_text",
                    "l0": "Compact framing clarifies the bound.",
                    "displays": [{"id": "f1", "kind": "figure", "message": "Main contrast"}],
                    "lead_sentences": [{"section": "Intro", "function": "gap", "text": "Prior bounds scale poorly."}],
                    "carrier_division": {"figures": "trends", "tables": "exact values", "prose": "reasons"},
                    "restraint_counts": {"main_theorems": 1, "main_displays": 2},
                    "skim_path": ["title", "abstract", "f1"],
                    "practices_to_borrow": [{"practice": "lead-sentence chain", "scope": "main body"}],
                }],
            }), encoding="utf-8")
            (r03_art / "prefs.json").write_text(json.dumps({
                "version": "1",
                "rules": [{"id": "pref1", "category": "banned_phrase",
                           "rule": "Never write 'it is worth noting'", "message_ref": "user-msg-1", "confirmed": True}],
            }), encoding="utf-8")
            res = {
                "node": "R03", "summary": "Target venue and exemplar ladder recorded.",
                "artifacts": [
                    {"role": "target_requirements", "path": "r03/req.md"},
                    {"role": "exemplar_analysis", "path": "r03/ex.md"},
                    {"role": "principles", "path": "r03/principles.md"},
                    {"role": "exemplar_ladder", "path": "r03/ex_ladder.json"},
                    {"role": "author_preferences", "path": "r03/prefs.json"},
                ],
                "choices": [{"id": "principles", "prompt": "Principles", "options": [{"id": "p1", "label": "Principles 1"}]}],
                "self_check": {"performed": True, "summary": "Checked exemplar ladder"},
                "blocking_issues": [], "open_items": [],
            }
            res_path = r03_art / "result.json"
            res_path.write_text(json.dumps(res), encoding="utf-8")
            val = harness.cli("validate", "--result", str(res_path))
            self.assertTrue(val["ready_to_submit"], val)
            harness.cli("submit", "--result", str(res_path))
            md = harness.render()
            self.assertIn("## Exemplar ladder", md)
            self.assertIn("## Author preferences", md)
            harness.approve()

            # R04 packet should inherit confirmed author_preferences from approved R03
            r04_pkt = harness.cli("packet")
            self.assertEqual([p["id"] for p in r04_pkt["author_preferences"]], ["pref1"])
            self.assertLess(r04_pkt["chars"], 8000)

            # Render check on standalone records
            rendered = review_render.render(
                {"id": "R06:results", "result_summary": "Section plan ready", "blocking_issues": [],
                 "open_items": [], "choices": []},
                "deliv-1",
                {
                    "whiteboard": {"l0": "Single L0", "central_concept": "core", "main_results": ["R1"], "displays": ["fig1"]},
                    "attention_budget": {"page_limit": 8, "units": [{"unit_id": "results", "role": "central", "share": 0.5}]},
                    "section_plan": {
                        "unit_id": "results", "section_message": "Core gain",
                        "blocks": [{"id": "b1", "function": "claim", "lead_sentence": "Gain holds.",
                                    "support": ["s1"], "evidence_refs": [{"carrier": "table", "ref": "tab1"}],
                                    "display_refs": ["tab1"], "opens_question": "", "length_budget": 8}],
                    },
                    "compression_failures": {"failures": [
                        {"id": "cf1", "target": "l0", "suspected_cause": "Split focus", "reopen_stage": "R04"}
                    ]},
                },
            )
            self.assertIn("## Whiteboard (L1)", rendered)
            self.assertIn("## Attention budget", rendered)
            self.assertIn("## Section plan (results)", rendered)
            self.assertIn("## Compression failures", rendered)
        finally:
            harness.doCleanups()


if __name__ == "__main__":
    unittest.main()
