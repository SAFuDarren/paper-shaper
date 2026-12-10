"""Keep, move or drop decisions through three boundary questions and decision cards (#91)."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "scripts"))
sys.path.insert(0, str(TESTS))
import decision_cards as dc  # noqa: E402
import next_steps  # noqa: E402
import research_map  # noqa: E402
import workflow_fixtures as wf  # noqa: E402


def answer(value, reason="Synthetic one-line reason"):
    return {"answer": value, "reason": reason}


def boundary(required="no", extension="no", self_defeating="no"):
    return {"required": answer(required), "extension": answer(extension), "self_defeating": answer(self_defeating)}


def card(recommendation, others=("main", "drop")):
    return {"recommendation": recommendation, "rule": "Synthetic rule for the fixture",
            "tradeoff": {"benefit": "a shorter main line", "risk": "a reviewer asks for it",
                         "wording": "We state the result for the synthetic setting only."},
            "options": [{"where": recommendation, "label": "Synthetic recommended option"}]
            + [{"where": other, "label": "Synthetic alternative " + other} for other in others]}


def extension_in_main():
    return {"claim_id": "C2", "where": "main", "reason": "Synthetic extra metric", "change": "add",
            "boundary": boundary(extension="yes"), "card": card("main", ("reserve", "drop"))}


def extension_in_reserve():
    return {"claim_id": "C2", "where": "reserve", "reason": "Synthetic extra metric", "change": "add",
            "boundary": boundary(extension="yes"), "card": card("reserve", ("main", "drop"))}


def side_result_next_paper():
    return {"claim_id": "C3", "where": "next_paper", "reason": "Synthetic side result",
            "boundary": boundary(self_defeating="yes"), "card": card("next_paper", ("appendix", "drop"))}


def mainlines(*placements, options=("A",)):
    base = [{"claim_id": "C1", "where": "main", "reason": "Central result"}]
    return {"options": [{"id": oid, "paper_plan": {"placements": copy.deepcopy(base + list(placements))}}
                        for oid in options]}


class BoundaryRulesTest(unittest.TestCase):
    def test_extension_proposed_for_main_needs_question_one_or_reserve(self):
        with self.assertRaisesRegex(ValueError, "must cite question 1.*move it to reserve"):
            dc.validate_mainlines(mainlines(extension_in_main()))
        cited = extension_in_main()
        cited["boundary"]["required"] = answer("yes", "Without it the main claim is irreproducible")
        dc.validate_mainlines(mainlines(cited))
        dc.validate_mainlines(mainlines(extension_in_reserve()))

    def test_extension_without_a_proposed_change_still_stays_out_of_main(self):
        entry = extension_in_main()
        del entry["change"]
        with self.assertRaisesRegex(ValueError, r"question 2 \(extension\) is yes.*not main"):
            dc.validate_mainlines(mainlines(entry))

    def test_self_defeating_side_result_routes_to_next_paper_with_a_card(self):
        wrong = side_result_next_paper()
        wrong.update(where="appendix", card=card("appendix", ("next_paper", "drop")))
        with self.assertRaisesRegex(ValueError, "question 3 .*next_paper, omit"):
            dc.validate_mainlines(mainlines(wrong))
        missing = side_result_next_paper()
        del missing["card"]
        with self.assertRaisesRegex(ValueError, "needs card"):
            dc.validate_mainlines(mainlines(missing))
        data = mainlines(side_result_next_paper())
        dc.validate_mainlines(data)
        [choice] = dc.choices(data)
        self.assertEqual(choice["id"], "card:C3")
        self.assertEqual([o["id"] for o in choice["options"]], ["A", "B", "C"])
        self.assertEqual(dc.default_option(choice), "A")
        self.assertTrue(choice["options"][0]["recommended"])

    def test_no_contested_item_needs_no_card_fields(self):
        data = mainlines()
        dc.validate_mainlines(data)
        self.assertEqual(dc.choices(data), [])
        self.assertEqual(dc.render(data), "")

    def test_contested_items_need_answers_and_a_matching_card(self):
        no_boundary = {"claim_id": "C2", "where": "reserve", "reason": "Synthetic"}
        with self.assertRaisesRegex(ValueError, "C2: contested item needs boundary.required"):
            dc.validate_mainlines(mainlines(no_boundary))
        essay = extension_in_reserve()
        essay["boundary"]["extension"]["reason"] = "First line\nsecond line"
        with self.assertRaisesRegex(ValueError, "one line"):
            dc.validate_mainlines(mainlines(essay))
        mismatch = extension_in_reserve()
        mismatch["card"] = card("appendix", ("reserve",))
        with self.assertRaisesRegex(ValueError, r"must match where \(reserve\)"):
            dc.validate_mainlines(mainlines(mismatch))
        single = extension_in_reserve()
        single["card"]["options"] = single["card"]["options"][:1]
        with self.assertRaisesRegex(ValueError, "2 to 3 options"):
            dc.validate_mainlines(mainlines(single))
        hand_id = extension_in_reserve()
        hand_id["card"]["options"][1]["id"] = "Z"
        with self.assertRaisesRegex(ValueError, "IDs are derived"):
            dc.validate_mainlines(mainlines(hand_id))
        removal = {"claim_id": "C1", "where": "main", "reason": "x", "change": "remove"}
        with self.assertRaisesRegex(ValueError, "removal cannot stay in main"):
            dc.validate_mainlines({"options": [{"id": "A", "paper_plan": {"placements": [removal]}}]})

    def test_leftover_skeleton_on_a_main_placement_names_the_fix(self):
        leftover = {"claim_id": "C2", "where": "main", "reason": "Kept", **dc.blank_card()}
        with self.assertRaisesRegex(ValueError, "delete boundary and card"):
            dc.validate_mainlines(mainlines(leftover))

    def test_wording_form_follows_the_venue_conventions(self):
        entry = extension_in_reserve()
        self.assertEqual(dc.wording_form(entry, {"future_work": "none"}), {"key": "future_work", "value": "none"})
        limit = side_result_next_paper()
        self.assertEqual(dc.wording_form(limit, {"limitations": "section"}), {"key": "limitations", "value": "section"})
        entry["card"]["tradeoff"]["wording_form"] = {"key": "future_work", "value": "list"}
        with self.assertRaisesRegex(ValueError, "derived from venue conventions"):
            dc.validate_mainlines(mainlines(entry), {"future_work": "paragraph"})
        view = dc.render(mainlines(extension_in_reserve()), {"future_work": "paragraph"})
        self.assertIn("Wording (future_work: paragraph)", view)

    def test_card_choices_replace_stale_ones_and_scope_by_option_when_several(self):
        data = mainlines(extension_in_reserve(), options=("A", "B"))
        result = {"choices": [{"id": "mainline", "prompt": "p", "options": []},
                              {"id": "card:old", "prompt": "p", "options": []}]}
        dc.attach_choices(result, data)
        self.assertEqual([c["id"] for c in result["choices"]], ["mainline", "card:A:C2", "card:B:C2"])
        self.assertIsNone(dc.default_option(result["choices"][0]))
        self.assertTrue(dc.is_card({"id": "R04.card:A:C2"}))


class FixtureWithSideClaims(wf.WorkflowFixtures):
    """Three mapped claims: the central C1, an extension C2 and a side result C3."""

    placements = ()

    def research_fixture(self, drafts):
        files = super().research_fixture(drafts)
        data = research_map.load(files["research_map"])
        first = data["claims"][0]
        for cid, statement in (("C2", "Synthetic extension metric"), ("C3", "Synthetic side result")):
            data["claims"].append({**copy.deepcopy(first), "id": cid, "statement": statement})
        data["links"].append({"id": "L2", "from": ["C2"], "to": "C1", "relation": "checks", "status": "supported",
                              "rationale": "Synthetic check of the fixture", "sources": copy.deepcopy(first["sources"])})
        research_map.save(files["research_map"], data)
        return files

    def planning_fixture(self, drafts, result, narrative):
        files = super().planning_fixture(drafts, result, narrative)
        data = research_map.load(files["mainline_options"])
        for option in data["options"]:
            beat = option["narrative"]["reader_path"][-1]
            for entry in copy.deepcopy(list(self.placements)):
                option["paper_plan"]["placements"].append(entry)
                if entry["where"] in {"main", "appendix"}:
                    option["claim_ids"].append(entry["claim_id"])
                    option["steps"] += ["L2"] if entry["claim_id"] == "C2" else []
                    option["narrative"]["reader_path"].append(
                        {**beat, "id": "B" + entry["claim_id"], "claim_id": entry["claim_id"], "stance": "explain"})
        research_map.save(files["mainline_options"], data)
        return files



class CraftContractCardsTest(FixtureWithSideClaims, unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.work = self.root / "paper"
        out = self.cli("init", "--project-root", str(self.root))
        self.assertEqual(out["cadence"], "compact")
        self.assertEqual(self.state()["craft_contract"], "2")

    def reach_r04(self):
        self.deliver()
        self.deliver()
        self.review_inline("--focus", "A")
        self.deliver()
        self.assertEqual(self.cli("status")["current"], "R04")

    def test_extension_for_main_is_rejected_until_moved_to_reserve(self):
        self.reach_r04()
        self.placements = (extension_in_main(), side_result_next_paper())
        rejected = self._deliver_expect_error()
        self.assertIn("must cite question 1", rejected["error"])
        self.placements = (extension_in_reserve(), side_result_next_paper())
        out = self._deliver_while_working()
        self.assertEqual(out["status"], "awaiting_review")
        r04 = next(n for n in self.state()["nodes"] if n["id"] == "R04")
        cards = [c for c in r04["choices"] if dc.is_card(c)]
        self.assertEqual([c["id"] for c in cards], ["card:C2", "card:C3"])

    def _deliver_while_working(self):
        original = self.cli

        def resume(command, *args, ok=True):
            return original(command, *args, ok=command != "start")
        self.cli = resume
        try:
            return self.deliver()
        finally:
            self.cli = original

    def _deliver_expect_error(self):
        original = self.cli

        def failing(command, *args, ok=True):
            return original(command, *args, ok=command != "submit")
        self.cli = failing
        try:
            return self.deliver()
        finally:
            self.cli = original

    def test_malformed_card_is_reported_with_its_fix(self):
        self.reach_r04()
        broken = extension_in_reserve()
        del broken["card"]["recommendation"]
        self.placements = (broken,)
        rejected = self._deliver_expect_error()
        self.assertIn("C2: card.recommendation must be one of", rejected["error"])

    def test_checkpoint_shows_cards_and_a_different_choice_stales_dependent_work(self):
        self.reach_r04()
        self.placements = (extension_in_reserve(), side_result_next_paper())
        self.deliver()
        self.deliver(plans={"A": {"units": [{"id": "intro", "title": "Introduction"}], "order": "all_plans_first"}})
        status = self.cli("status")
        self.assertEqual(status["checkpoint"]["members"], ["R03", "R04", "R05"])
        r05 = next(n for n in self.state()["nodes"] if n["id"] == "R05")
        self.assertEqual(r05["provisional_basis"]["R04"], {"mainline": "A", "card:C2": "A", "card:C3": "A"})
        view = self.render()
        self.assertIn("## Decision cards", view)
        self.assertIn("next paper: Synthetic recommended option **(recommended)**", view)
        r04_view = view[view.rindex("\n# ", 0, view.index("## Decision cards")):]
        self.assertLess(r04_view.index("## Decision cards"), r04_view.index("## Author choices"))
        approve = next(s for s in status["next_steps"] if "approve" in s["command"])
        self.assertFalse(any("card:" in arg for arg in approve["command"]))
        self.assertTrue(any("decision card" in need for need in approve["needs"]))
        out = self.review_inline("--select", "card:C3=B")
        self.assertEqual(out["selections"]["R04"]["card:C3"], "B")
        self.assertEqual(out["selections"]["R04"]["card:C2"], "A")
        self.assertEqual(out["stale"], ["R05"])
        self.assertEqual(self.cli("status")["current"], "R05")

    def test_accepting_the_recommendations_keeps_dependent_work(self):
        self.reach_r04()
        self.placements = (extension_in_reserve(),)
        self.deliver()
        self.deliver(plans={"A": {"units": [{"id": "intro", "title": "Introduction"}], "order": "all_plans_first"}})
        out = self.review_inline()
        self.assertEqual(out["approved"], ["R03", "R04", "R05"])
        self.assertNotIn("stale", out)

    def test_no_contested_items_need_no_card_fields(self):
        self.reach_r04()
        out = self.deliver()
        self.assertEqual(out["status"], "awaiting_review")
        r04 = next(n for n in self.state()["nodes"] if n["id"] == "R04")
        self.assertFalse(any(dc.is_card(c) for c in r04["choices"]))
        plan = json.loads(Path(self.work / "drafts/mainline_options.json").read_text())["options"][0]["paper_plan"]
        self.assertTrue(all(set(p) == {"claim_id", "where", "reason"} for p in plan["placements"]))
        self.assertNotIn("Decision cards", self.render("--node", "R04"))

    def test_prepare_writes_card_skeletons_for_detectable_contested_items(self):
        self.reach_r04()
        prepared = self.cli("start", "--prepare")["prepare"]
        path = self.work / prepared["draft_folder"] / "mainline_options.json"
        placements = {p["claim_id"]: p for p in json.loads(path.read_text())["options"][0]["paper_plan"]["placements"]}
        self.assertEqual(placements["C1"], {"claim_id": "C1", "where": "main", "reason": None})
        for cid in ("C2", "C3"):
            self.assertEqual(set(placements[cid]["boundary"]), {"required", "extension", "self_defeating"})
            self.assertEqual(len(placements[cid]["card"]["options"]), 3)
        fields = next(i["fields"] for i in prepared["to_fill"] if i["role"] == "mainline_options")
        self.assertTrue(any("boundary.extension.answer" in f for f in fields))
        packet = self.cli("packet")
        self.assertIn("decision_cards", packet["task"] if "task" in packet else json.dumps(packet))


class LegacyContractTest(FixtureWithSideClaims, unittest.TestCase):
    def test_legacy_r04_with_uncarded_placements_is_unaffected(self):
        self.assertNotIn("craft_contract", self.state())
        for _ in range(3):
            self.deliver()
            self.approve()
        self.placements = ({"claim_id": "C2", "where": "main", "reason": "Synthetic extra metric", "change": "add"},
                           {"claim_id": "C3", "where": "reserve", "reason": "Synthetic"})
        out = self.deliver()
        self.assertEqual(out["status"], "awaiting_review")
        r04 = next(n for n in self.state()["nodes"] if n["id"] == "R04")
        self.assertFalse(any(dc.is_card(c) for c in r04["choices"]))
        self.assertNotIn("Decision cards", self.render())
        self.assertNotIn("decision_cards", json.dumps(self.cli("form")))


class ReviseDraftDecisionsTest(unittest.TestCase):
    def run_cli(self, *args, code=0):
        run = subprocess.run([sys.executable, str(wf.SCRIPT), *args], text=True, encoding="utf-8", capture_output=True)
        if code is None:
            self.assertIn(run.returncode, (0, 1), run.stderr)
        else:
            self.assertEqual(run.returncode, code, run.stderr or run.stdout)
        return json.loads(run.stdout if run.stdout.strip() else run.stderr)

    def test_pass_one_plan_carries_cards_and_rejects_uncited_main_additions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            draft = root / "draft"
            draft.mkdir()
            (draft / "main.tex").write_text(
                "\\documentclass{article}\n\\title{Synthetic Title}\n\\begin{document}\n"
                "\\section{Introduction}\nA synthetic sentence about a fixture.\n\\end{document}\n", encoding="utf-8")
            conventions = root / "conventions.json"
            conventions.write_text(json.dumps({"version": "1", "conventions": {
                "future_work": {"value": "none", "basis": "official", "source_ids": ["S1"]}}}))
            item = {k: v for k, v in extension_in_reserve().items() if k != "claim_id"}
            decisions = root / "decisions.json"
            decisions.write_text(json.dumps({"version": "1", "items": [
                {**item, "item": "Synthetic ablation on another metric", "location": "Section 1"}]}))
            plain = self.run_cli("revise-draft", str(draft), "--entry", "main.tex", code=None)
            self.assertFalse(any(r["check_id"].startswith("decision:") for r in plain["repair_plan"]["skeleton"]))
            out = self.run_cli("revise-draft", str(draft), "--entry", "main.tex", "--decisions", str(decisions),
                               "--conventions", str(conventions), code=None)
            [row] = [r for r in out["repair_plan"]["skeleton"] if r["check_id"] == "decision:placement"]
            self.assertEqual(row["decision_card"]["wording_form"], {"key": "future_work", "value": "none"})
            self.assertEqual([o["id"] for o in row["decision_card"]["options"]], ["A", "B", "C"])
            bad = {k: v for k, v in extension_in_main().items() if k != "claim_id"}
            decisions.write_text(json.dumps({"version": "1", "items": [{**bad, "item": "Synthetic extra metric"}]}))
            err = self.run_cli("revise-draft", str(draft), "--entry", "main.tex", "--decisions", str(decisions), code=2)
            self.assertIn("must cite question 1", err["error"])


class NextStepsTest(unittest.TestCase):
    def test_cards_do_not_force_a_selection(self):
        choice = {"id": "R04.card:C2", "options": [{"id": "A", "recommended": True}, {"id": "B"}]}
        self.assertFalse(next_steps.needs_selection([choice]))


if __name__ == "__main__":
    unittest.main()
