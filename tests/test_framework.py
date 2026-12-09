"""CLI integration tests using synthetic projects and explicitly fictional approvals."""
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/framework.py"
sys.path.insert(0, str(SCRIPT.parent))
import research_map

QUOTE = "Synthetic approval fixture. This is not actual user authorization."


class FrameworkCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.work = self.root / "paper"
        # These tests cover the previous contract and one review per delivery.
        self.cli("init", "--project-root", str(self.root), "--legacy-v1")

    def cli(self, command, *args, ok=True):
        result = subprocess.run([sys.executable, str(SCRIPT), command, str(self.work), *args],
                                text=True, encoding="utf-8", capture_output=True)
        data = json.loads(result.stdout if result.stdout.strip() else result.stderr)
        if ok:
            self.assertEqual(result.returncode, 0, data)
        else:
            self.assertNotEqual(result.returncode, 0, data)
        return data

    def state(self):
        return json.loads((self.work / "workflow-state.json").read_text(encoding="utf-8"))

    def approve(self, selection=None, ok=True):
        current = self.cli("status")
        if selection is None and ok and self.state().get("value_contract") and current.get("current") == "R02":
            selection = {"value_focus": {"selected": ["A"], "reason": "Synthetic fixture priority only"}}
        args = ["--decision", "approve", "--message-ref", "test-fixture-only", "--quote", QUOTE,
                "--delivery-id", current["delivery_id"]]
        if selection is not None:
            path = self.work / "test-selection.json"
            path.write_text(json.dumps(selection))
            args += ["--selection-file", str(path)]
        return self.cli("review", *args, ok=ok)

    def research_fixture(self, drafts):
        source = self.root / "fixture.tex"
        source.write_text("\\begin{theorem}[Synthetic only]\\label{fixture}\nSynthetic tested fixture.\n\\end{theorem}\n", encoding="utf-8")
        inventory = drafts / "inventory.json"
        research_map.save(inventory, research_map.index(self.root, ["fixture.tex"]))
        data = research_map.template(inventory)
        data["project"] = {k: "Synthetic only" for k in data["project"]}
        data["coverage_limits"] = ["Synthetic fixture only, no academic claim"]
        data["files"][0].update(disposition="read", ranges=[[1, 3]], reason="Synthetic fixture inspected")
        for row in data["coverage"]:
            row.update(disposition="claim", claim_ids=["C1"], reason="Synthetic statement")
        ref = {"path": "fixture.tex", "start": 1, "end": 3, "role": "fixture", "check": "read"}
        data["claims"] = [{"id": "C1", "kind": "fixture", "statement": "Synthetic fixture only", "scope": "Synthetic", "status": "finite_check", "sources": [ref], "caveats": ["No scientific meaning"]}]
        mapped = drafts / "research.json"
        research_map.save(mapped, data)
        return {"source_inventory": inventory, "research_map": mapped}

    def planning_fixture(self, drafts, result, narrative):
        r02 = next(node for node in self.state()["nodes"] if node["id"] == "R02")
        mapped = next(row for row in r02["artifacts"] if row["role"] == "research_map")
        ref = research_map.load(self.work / mapped["path"])["claims"][0]["sources"][0]
        focus = self.cli("packet")["author_focus"]
        versions = {"version": "1", "research_map_sha256": mapped["sha256"],
                    "author_focus_sha256": focus["sha256"]}
        choices = next(c["options"] for c in result["choices"] if c["id"] == "mainline")
        default_narrative = {
            "opening": "What does the finite fixture cover?", "reader_payoff": "A bounded example",
            "tradeoff": "Show the assumptions early",
            "reader_path": [{"id": "B1", "section": "Results", "role": "Establish the fictional claim",
                             "transition": "Apply the fixture conditions", "reader_gain": "Identify the scope",
                             "claim_id": "C1", "stance": "establish", "step_ids": [], "assumptions": []}],
        }
        options = []
        for index, choice in enumerate(choices):
            story = narrative or default_narrative
            beats = [{**beat, "evidence": [ref]} for beat in story["reader_path"]]
            if narrative is None and index:
                beats.insert(0, {**beats[0], "id": "preview", "section": "Introduction",
                                 "stance": "preview", "role": "Preview the scoped result"})
            assessment = {key: {"status": "supported", "basis": "Grounded in the synthetic fixture"}
                          for key in ("contribution", "evidence", "narrative", "strengthening")}
            assessment["venue"] = {"status": "unverified", "basis": "No named target",
                                   "next": "Check the current submission types"}
            plan = {"venue_profile_id": None, "audience_fit": "Readers of the synthetic example",
                    "placements": [{"claim_id": "C1", "where": "main", "reason": "Central result"}],
                    "gap_ids": [], "assessment": assessment}
            options.append({"id": choice["id"], "question": "Synthetic question", "contribution": "Synthetic",
                            "central_claim": "C1", "claim_ids": ["C1"], "steps": [], "baseline_sources": [ref],
                            "emphasis": "Synthetic", "tradeoffs": "Use the bounded result",
                            "open_items": [], "assertion": "supported",
                            "focus_ids": [item["id"] for item in focus["selected"]], "paper_plan": plan,
                            "narrative": {**story, "reader_path": beats}})
        records = {"mainline_options": {**versions, "options": options},
                   "strengthening_plan": {**versions, "gaps": [], "ranked_ids": []}}
        for role, data in records.items():
            research_map.save(drafts / (role + ".json"), data)
        return {role: drafts / (role + ".json") for role in records}

    def deliver(self, multiple=False, plans=None, blockers=None, plan_encoding="utf-8", manuscript=None, narrative=None, extra_artifacts=None, render=False, recommended=None):
        self.cli("start")
        value = self.cli("form")
        value["summary"] = "Synthetic research fixture for " + value["node"]
        value["self_check"] = {"performed": True, "summary": "Synthetic checks only"}
        value["blocking_issues"] = blockers or []
        for choice in value["choices"]:
            choice["prompt"] = "Choose fixture " + choice["id"]
            choice["options"] = [{"id": "A", "label": "Synthetic option A"}]
            if multiple:
                choice["options"].append({"id": "B", "label": "Synthetic option B"})
            for option in choice["options"]:
                if option["id"] == recommended:
                    option["recommended"] = True
        drafts = self.work / "drafts"
        drafts.mkdir(exist_ok=True)
        research_files = self.research_fixture(drafts) if value["node"] == "R02" and self.state().get("research_contract") else {}
        if value["node"] == "R04":
            research_files = self.planning_fixture(drafts, value, narrative)
        for row in value["artifacts"]:
            path = drafts / (value["node"].replace(":", "_") + "-" + row["role"] + ".txt")
            if row["role"] in research_files:
                path = research_files[row["role"]]
            elif row["role"] == "value_analysis":
                path = path.with_suffix(".json")
                opts = next(c["options"] for c in value["choices"] if c["id"] == "value_focus")
                data = {"version": "1", "research_map_sha256": research_map.core.digest(research_files["research_map"]),
                        "options": [dict(id=o["id"], label=o["label"], claim_ids=["C1"], baseline="Synthetic baseline",
                                         advance="Synthetic increment", value_case="Synthetic value", scope_costs="Synthetic scope") for o in opts],
                        "recommended_ids": ["A"], "recommendation_reason": "Synthetic AI recommendation"}
                research_map.save(path, data)
            elif row["role"] == "unit_plan":
                path = path.with_suffix(".json")
                options = {o["id"] for c in value["choices"] if c["id"] == "architecture" for o in c["options"]}
                data = {"plans": {o: {"units": [{"id": "intro", "title": "Introduction"}],
                                      "order": "all_plans_first"} for o in options}}
                if plans:
                    data = {"plans": plans}
                path.write_text(json.dumps(data), encoding=plan_encoding)
            else:
                text = manuscript if row["role"] == "manuscript" and manuscript else "Synthetic artifact " + row["role"]
                path.write_text(text, encoding="utf-8")
            row["path"] = str(path.relative_to(self.work))
        if extra_artifacts:
            value["artifacts"].extend(extra_artifacts)
        manifest = self.work / "test-result.json"
        manifest.write_text(json.dumps(value))
        return self.cli("submit", "--result", str(manifest), *(["--render"] if render else []))

    def baseline(self, plans=None):
        for number in range(1, 6):
            self.assertEqual(self.cli("status")["current"], f"R{number:02d}")
            self.deliver(plans=plans if number == 5 else None)
            self.approve()

    def finish_plans(self, units=("intro",)):
        for unit in units:
            self.assertEqual(self.cli("status")["current"], "R06:" + unit)
            self.deliver()
            self.approve()

    def review_inline(self, *args, ok=True):
        current = self.cli("status")
        return self.cli("review", "--decision", "approve", "--message-ref", "test-fixture-only", "--quote", QUOTE,
                        "--delivery-id", current["delivery_id"], *args, ok=ok)

    def test_submit_render_and_inline_review_decisions(self):
        out = self.deliver(multiple=True, render=True)
        self.assertIn("review_markdown", out)
        self.assertIn("Synthetic option B", out["review_markdown"])
        selection = self.work / "clash.json"
        selection.write_text(json.dumps({"goal": "A"}), encoding="utf-8")
        clash = self.review_inline("--select", "goal=B", "--selection-file", str(selection), ok=False)
        self.assertIn("both inline and in the selection file", clash["error"])
        wrong_node = self.review_inline("--select", "R04.goal=B", ok=False)
        self.assertIn("delivery under review is R01", wrong_node["error"])
        approved = self.review_inline("--select", "R01.goal=B", "--prefer", "Use plain section titles")
        self.assertEqual(approved["selection"], {"goal": "B"})
        self.assertEqual(approved["confirmed_preferences"][0]["rule"], "Use plain section titles")
        self.assertEqual(self.state()["author_preferences"][0]["category"], "wording")

        self.deliver()
        missing = self.review_inline(ok=False)
        self.assertIn("explicit author value_focus selection required", missing["error"])
        approved = self.review_inline("--focus", "A", "--focus-reason", "Synthetic fixture priority only")
        self.assertEqual(approved["selection"]["value_focus"], {"selected": ["A"], "reason": "Synthetic fixture priority only"})
        self.assertEqual(json.loads(self.state()["nodes"][1]["decision_summary"])["value_focus"]["selected"], ["A"])

    def test_submit_generates_and_binds_selfcheck_on_ladder_contract(self):
        self.work = self.root / "ladder-paper"
        self.cli("init", "--project-root", str(self.root), "--ladder-v2", "--cadence", "strict")
        for number in range(1, 5):
            self.assertEqual(self.cli("status")["current"], f"R{number:02d}")
            out = self.deliver()
            self.approve()
        self.assertEqual(out["generated_selfcheck"]["path"], "drafts/R04/selfcheck_report.json")
        r04 = next(n for n in self.state()["nodes"] if n["id"] == "R04")
        self.assertIn("selfcheck_report", {a["role"] for a in r04["artifacts"]})
        self.assertEqual(len(r04["self_check"]["report_sha256"]), 64)

    def test_same_delivery_hash_fields_are_filled_from_sibling_drafts(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import framework
        drafts = self.work / "drafts" / "R02"
        drafts.mkdir(parents=True)
        (drafts / "research_map.json").write_text('{"version": "1"}', encoding="utf-8")
        (drafts / "value_analysis.json").write_text('{"version": "1", "research_map_sha256": null}', encoding="utf-8")
        result = {"artifacts": [{"role": "research_map", "path": "drafts/R02/research_map.json"},
                                {"role": "value_analysis", "path": "drafts/R02/value_analysis.json"}]}
        filled = framework.fill_same_delivery_hashes(self.work, result)
        self.assertEqual(filled, [{"path": "drafts/R02/value_analysis.json", "field": "research_map_sha256",
                                   "from_role": "research_map"}])
        data = json.loads((drafts / "value_analysis.json").read_text(encoding="utf-8"))
        self.assertEqual(data["research_map_sha256"], research_map.core.digest(drafts / "research_map.json"))
        self.assertEqual(framework.fill_same_delivery_hashes(self.work, result), [])

    def test_start_prepare_fills_frozen_hashes_and_keeps_existing_files(self):
        for _ in range(3):
            self.deliver()
            self.approve()
        out = self.cli("start", "--prepare")
        prepared = out["prepare"]
        self.assertEqual(prepared["result"], "drafts/R04/result.json")
        frozen = {a["role"]: a["sha256"] for n in self.state()["nodes"] if n["id"] == "R02" for a in n["artifacts"]}
        focus = self.cli("packet")["author_focus"]["sha256"]
        for role in ("mainline_options", "strengthening_plan"):
            data = json.loads((self.work / "drafts/R04" / (role + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(data["research_map_sha256"], frozen["research_map"])
            self.assertEqual(data["author_focus_sha256"], focus)
        manifest = json.loads((self.work / prepared["result"]).read_text(encoding="utf-8"))
        self.assertEqual({a["role"]: a["path"] for a in manifest["artifacts"]},
                         {"mainline_options": "drafts/R04/mainline_options.json",
                          "strengthening_plan": "drafts/R04/strengthening_plan.json"})
        edited = self.work / "drafts/R04/mainline_options.json"
        edited.write_text('{"edited": true}', encoding="utf-8")
        again = self.cli("start", "--prepare")
        self.assertTrue(again["already_started"])
        self.assertIn("drafts/R04/mainline_options.json", again["prepare"]["existing"])
        self.assertEqual(again["prepare"]["created"], [])
        self.assertEqual(edited.read_text(encoding="utf-8"), '{"edited": true}')
        self.assertEqual([s["command"][2] for s in again["next_steps"]], ["validate", "submit"])
        self.assertEqual([s["command"][2] for s in self.cli("status")["next_steps"]], ["validate", "submit"])

    def test_start_prepare_lists_free_text_without_stubs(self):
        out = self.cli("start", "--prepare")
        brief = next(i for i in out["prepare"]["to_fill"] if i["role"] == "goal_brief")
        self.assertEqual(brief["path"], "drafts/R01/goal_brief.md")
        self.assertFalse((self.work / brief["path"]).exists())
        result = self.work / out["prepare"]["result"]
        data = json.loads(result.read_text(encoding="utf-8"))
        data.update(summary="Synthetic", self_check={"performed": True, "summary": "Synthetic"},
                    choices=[{"id": "goal", "prompt": "Synthetic", "options": [{"id": "A", "label": "Synthetic"}]}])
        result.write_text(json.dumps(data), encoding="utf-8")
        failed = self.cli("submit", "--result", str(result), ok=False)
        self.assertIn("artifact does not exist: drafts/R01/goal_brief.md", failed["error"])

    def test_relocation_preserves_approved_records_and_resumes_at_the_new_root(self):
        self.deliver()
        self.approve()
        self.deliver()
        self.approve()
        before = self.state()
        root = self.root / "搬迁後"
        root.mkdir()
        shutil.copy2(self.root / "fixture.tex", root / "fixture.tex")
        (self.root / "fixture.tex").unlink()
        previous_work = self.work
        self.work = root / "copied-work"
        shutil.copytree(previous_work, self.work)
        state_file = self.work / "workflow-state.json"
        original = state_file.read_bytes()
        self.cli("relocate", "--project-root", str(root))
        self.assertEqual(state_file.read_bytes(), original)
        self.cli("relocate", "--project-root", str(root), "--apply")
        self.assertEqual(self.state()["nodes"], before["nodes"])
        self.assertEqual(self.cli("packet")["node"], "R03")
        relocated = state_file.read_bytes()
        self.cli("relocate", "--project-root", str(root), "--apply")
        self.assertEqual(state_file.read_bytes(), relocated)
        (root / "fixture.tex").write_text("Different fixture", encoding="utf-8")
        failed = self.cli("relocate", "--project-root", str(root), "--apply", ok=False)
        self.assertIn("fixture.tex", failed["error"])
        self.assertEqual(state_file.read_bytes(), relocated)

    def test_relocation_checks_archived_receipts_and_legacy_portable_paths(self):
        delivered = self.deliver()
        self.approve()
        self.cli("reopen", "--node", "R01", "--reason", "Synthetic fixture")
        self.deliver()
        self.approve()
        archived = next(a for a in delivered["artifacts"] if a["role"] == "goal_brief")
        path = self.work / archived["path"]
        snapshot = self.state()
        history = snapshot["nodes"][0]["history"][0]["previous"]
        archived_in_state = next(a for a in history["artifacts"] if a["role"] == "goal_brief")
        archived_in_state["path"] = archived_in_state["path"].replace("/", "\\")
        state_file = self.work / "workflow-state.json"
        state_file.write_text(json.dumps(snapshot), encoding="utf-8")
        self.cli("relocate", "--project-root", str(self.root))
        path.unlink()
        before = state_file.read_bytes()
        result = self.cli("relocate", "--project-root", str(self.root), "--apply", ok=False)
        self.assertIn("missing/changed archived receipt", result["error"])
        self.assertEqual(state_file.read_bytes(), before)

    def test_declared_provider_resources_and_relocation_of_a_running_task(self):
        origin = self.root / "origin"
        origin.mkdir()
        entry = origin / "SKILL.md"
        entry.write_text("Synthetic provider", encoding="utf-8")
        resource = origin / "check.py"
        resource.write_text("pass", encoding="utf-8")
        self.cli("bind", "--capability", "fixture", "--stage", "R01", "--entry", str(entry),
                 "--resource", "check.py", "--required")
        self.cli("start")
        before = self.state()
        (origin / "unrelated.txt").write_text("Unused", encoding="utf-8")
        self.cli("packet")
        destination = self.root / "新"
        origin.rename(destination)
        args = ["--project-root", str(self.root), "--provider", "fixture=" + str(destination / "SKILL.md")]
        self.cli("relocate", *args, "--apply")
        self.assertEqual(self.state()["nodes"], before["nodes"])
        packet = self.cli("packet")
        self.assertEqual(next(row for row in packet["capabilities"] if row["capability"] == "fixture")["entry"], str(destination / "SKILL.md"))
        (destination / "check.py").write_text("changed", encoding="utf-8")
        self.assertIn("check.py", self.cli("packet", ok=False)["error"])
        (destination / "check.py").unlink()
        self.assertIn("check.py", self.cli("packet", ok=False)["error"])

    def test_audit_uses_frozen_research_records_and_leaves_state_untouched(self):
        self.deliver()
        self.approve()
        self.deliver()
        state_path = self.work / "workflow-state.json"
        before = state_path.read_bytes()
        spec = self.work / "audit.json"
        spec.write_text(json.dumps({"version": "1", "uses": [{"id": "S1", "claim_id": "C1",
            "anchor": {"path": "fixture.tex", "label": "fixture", "start": 1, "end": 3},
            "question": "Does the synthetic claim match?"}]}), encoding="utf-8")
        finding = self.cli("audit", "--spec", str(spec))["findings"][0]
        self.assertEqual(finding["status"], "mechanical_checks_complete")
        self.assertEqual(state_path.read_bytes(), before)

    def test_planning_providers_are_available_through_normal_stage_requests(self):
        self.deliver()
        self.approve()
        self.cli("start")
        request = self.cli("request", "--capability", "literature-search", "--goal", "Find closest fixture",
                           "--output-role", "supporting_note", "--output", "notes/prior.json")
        self.assertEqual(request["capabilities"][0]["capability"], "literature-search")
        self.cli("reopen", "--node", "R02", "--reason", "Continue to the next fixture stage")
        self.deliver()
        self.approve()
        self.cli("start")
        request = self.cli("request", "--capability", "paper-review", "--goal", "Review organization",
                           "--output-role", "supporting_note", "--output", "notes/organization.json")
        self.assertEqual(request["capabilities"][0]["capability"], "paper-review")

    def test_selected_narrative_reaches_outline_and_section_packets(self):
        for _ in range(3):
            self.deliver()
            self.approve()
        narrative = {"opening": "What can this fixture demonstrate?", "reader_payoff": "A synthetic example",
                     "tradeoff": "Explain the small example first.",
                     "reader_path": [{"id": "B1", "claim_id": "C1", "stance": "establish", "section": "Introduction",
                                      "role": "Show result", "transition": "From question to example",
                                      "reader_gain": "Recognize synthetic scope", "assumptions": [], "step_ids": []}]}
        self.deliver(narrative=narrative)
        self.approve()
        selected = self.cli("packet")["selected_narrative"]
        self.assertEqual(selected["reader_path"], [{"id": "B1", "claim_id": "C1", "stance": "establish"}])
        self.deliver()
        self.approve()
        self.assertEqual(self.cli("packet")["selected_narrative"], selected)

    def test_full_plan_cannot_advance_without_all_assessments(self):
        for _ in range(3):
            self.deliver()
            self.approve()
        packet = self.cli("packet")
        self.assertEqual(set(packet["task"]["outputs"]), {"mainline_options", "strengthening_plan"})
        self.assertEqual(set(packet["task"]["assessment_criteria"]),
                         {"venue", "contribution", "evidence", "narrative", "strengthening"})
        raw_cli = self.cli

        def try_incomplete(command, *args, **kwargs):
            if command == "submit":
                manifest = Path(args[1])
                result = research_map.load(manifest)
                before = self.state()
                self.assertIn("strengthening_plan", {a["role"] for a in result["artifacts"]})
                incomplete = {**result, "artifacts": [row for row in result["artifacts"]
                                                      if row["role"] != "strengthening_plan"]}
                research_map.save(manifest, incomplete)
                self.assertIn("strengthening_plan", raw_cli(command, *args, ok=False)["error"])
                research_map.save(manifest, result)

                path = self.work / next(a["path"] for a in result["artifacts"] if a["role"] == "mainline_options")
                complete = research_map.load(path)
                for key, error in (("paper_plan", "combine venue"), ("assessment", "assessment criteria"),
                                   ("narrative", "assessment criteria")):
                    incomplete = json.loads(json.dumps(complete))
                    for option in incomplete["options"]:
                        if key == "paper_plan":
                            del option[key]
                        elif key == "assessment":
                            del option["paper_plan"][key]
                        else:
                            del option["paper_plan"]["assessment"][key]
                    research_map.save(path, incomplete)
                    self.assertIn(error, raw_cli(command, *args, ok=False)["error"])
                    self.assertEqual(self.state(), before)
                self.assertFalse((self.work / "receipts/R04").exists())
                research_map.save(path, complete)
            return raw_cli(command, *args, **kwargs)

        with patch.object(self, "cli", side_effect=try_incomplete):
            self.deliver(multiple=True)
        self.assertEqual(self.cli("packet")["action"], "wait_for_human_review")
        self.approve({"mainline": "B"})
        self.assertEqual(self.cli("packet")["node"], "R05")
        self.assertEqual(self.cli("packet")["selected_paper_plan"]["assessment"]["submission_fit"], "unverified")

    def test_single_planning_task_loads_only_relevant_principles_without_state(self):
        standalone = self.root / "no-workflow"
        standalone.mkdir()
        before = (self.work / "workflow-state.json").read_bytes()
        cases = [
            ("contribution", (), ["contribution"]),
            ("venue", ("empirical",), ["venue", "empirical"]),
            ("narrative", ("theory",), ["argument", "narrative", "theory"]),
            ("results", ("tool", "benchmark", "tool"), ["argument", "results", "tool", "benchmark"]),
            ("strengthening", ("causal", "negative"), ["strengthening", "causal", "negative"]),
        ]
        for task, types, expected in cases:
            with self.subTest(task=task):
                args = [sys.executable, str(SCRIPT), "plan-task", "--task", task, "--goal", "合成稿问题"]
                for contribution in types:
                    args += ["--contribution", contribution]
                run = subprocess.run(args, cwd=standalone, text=True, encoding="utf-8", capture_output=True)
                self.assertEqual(run.returncode, 0, run.stderr)
                packet = json.loads(run.stdout)
                self.assertEqual((packet["scope"], packet["task"], packet["goal"]),
                                 ("single_task", task, "合成稿问题"))
                self.assertEqual([item["id"] for item in packet["principles"]], expected)
                self.assertTrue(all(item["text"] for item in packet["principles"]))
                self.assertNotIn("approved_context", packet)
        self.assertEqual(list(standalone.iterdir()), [])
        self.assertEqual((self.work / "workflow-state.json").read_bytes(), before)

    def test_paper_plan_connects_venue_narrative_placement_and_strengthening(self):
        self.deliver()
        self.approve()
        raw_cli = self.cli

        def submit_prior(command, *args, **kwargs):
            if command == "submit":
                result_path = Path(args[1])
                result = research_map.load(result_path)
                mapped = self.work / next(a["path"] for a in result["artifacts"]
                                          if a["role"] == "research_map")
                source = research_map.load(mapped)["claims"][0]["sources"][0]
                passage = {**source, "sha256": research_map.core.digest(self.root / source["path"])}
                comparison = {"id": "near", "claim_id": "C1", "identity": "Fictional prior work",
                              "source_version": "v1", "task": "Synthetic task",
                              "assumptions": "Same finite scope", "result": "One fictional construction",
                              "scope_fit": "Same finite conditions", "increment": "A fictional alternative proof",
                              "matched_scope": "matched", "relation": "equivalent", "access": "full_text",
                              "passage": passage}
                unresolved = {**comparison, "id": "open-prior", "identity": "Synthetic unresolved work",
                              "access": "abstract", "relation": "unresolved", "matched_scope": "unresolved"}
                prior = {"version": "1", "research_map_sha256": research_map.core.digest(mapped),
                         "search_scope": "Fixture sources", "coverage_limits": "Fictional corpus",
                         "comparisons": [comparison, unresolved]}
                research_map.save(self.work / "prior.json", prior)
                result["artifacts"].append({"role": "prior_comparisons", "path": "prior.json"})
                research_map.save(result_path, result)
            return raw_cli(command, *args, **kwargs)

        with patch.object(self, "cli", side_effect=submit_prior):
            self.deliver()
        self.approve()
        research = next(a for node in self.state()["nodes"] if node["id"] == "R02"
                        for a in node["artifacts"] if a["role"] == "research_map")
        ref = research_map.load(self.work / research["path"])["claims"][0]["sources"][0]

        def submit_venue(command, *args, **kwargs):
            if command == "submit":
                result_path = Path(args[1])
                result = research_map.load(result_path)
                r01 = self.state()["nodes"][0]
                goal = next(a["sha256"] for a in r01["artifacts"] if a["role"] == "goal_brief")
                roles = {"target_requirements", "exemplar_analysis"}
                versions = {a["role"]: research_map.core.digest(self.work / a["path"])
                            for a in result["artifacts"] if a["role"] in roles}
                scope = {"venue": "Fictional Theory Venue", "year": "2001", "track": "Main",
                         "submission_type": "Article"}
                source = {"id": "rules", "kind": "official", "url": "https://example.org/fixture",
                          "status": "current", "checked_on": "2001-01-01", "scope": scope,
                          "applicability": "Fictional submission type",
                          "passage": {**ref, "sha256": research_map.core.digest(self.root / ref["path"])}}
                advice = {"id": "note", "basis": "requirement", "source_id": "rules", "claim_id": "C1",
                          "anchor": "Opening", "change": "Show the fixture evidence first",
                          "rationale": "The fictional readers need the evidence", "tradeoff": "Shorter exposition"}
                venue = {"version": "1", "reviewed_artifacts": {**versions, "goal_brief": goal},
                         "as_of": "2001-01-02", "selected_profile": "theory",
                         "profiles": [{"id": "theory", "scope": scope, "sources": [source],
                                       "recommendations": [advice]}]}
                research_map.save(self.work / "venue.json", venue)
                result["artifacts"].append({"role": "venue_review", "path": "venue.json"})
                research_map.save(result_path, result)
            return raw_cli(command, *args, **kwargs)

        with patch.object(self, "cli", side_effect=submit_venue):
            self.deliver()
        venue_view = self.render()
        self.assertIn("## Author choices", venue_view)
        self.assertIn("Fictional Theory Venue", venue_view)
        self.assertIn("Show the fixture evidence first", venue_view)
        self.approve()

        def submit_plan(command, *args, **kwargs):
            if command == "submit":
                result_path = Path(args[1])
                result = research_map.load(result_path)
                path = self.work / next(a["path"] for a in result["artifacts"] if a["role"] == "mainline_options")
                data = research_map.load(path)
                check = {"action": "Check the synthetic edge case", "input": "One edge case",
                         "baseline": "Same fixture conditions", "stop": "After one comparison",
                         "positive": "Retain the scope", "negative": "Narrow the scope",
                         "claim_narrowing": "Restrict to the verified domain",
                         "quality_guard": "The edge case meets the same conditions as the comparator",
                         "inconclusive": "Defer the wider claim and keep the finite one"}
                gap = {"id": "G1", "claim_ids": ["C1"], "evidence": [ref], "kind": "blocker",
                       "gap": "Confirm fixture scope", "decision": "Decide the scope",
                       "status": "proposed", "check": check, "diagnostic_strength": 3, "cost_hours": 1,
                       "option_ids": ["B"], "gate": "submission"}
                strengthening = self.work / next(a["path"] for a in result["artifacts"]
                                                     if a["role"] == "strengthening_plan")
                research_map.save(strengthening, {"version": "1", "research_map_sha256": data["research_map_sha256"],
                                                  "author_focus_sha256": data["author_focus_sha256"],
                                                  "gaps": [gap], "ranked_ids": ["G1"]})
                for option in data["options"]:
                    option["paper_plan"] = {"venue_profile_id": "theory" if option["id"] == "B" else None,
                                           "audience_fit": "Explain the finite fixture to the selected audience",
                                           "placements": [{"claim_id": "C1", "where": "main",
                                                           "reason": "Carries the central statement"}],
                                           "gap_ids": ["G1"] if option["id"] == "B" else []}
                    assessment = {key: {"status": "supported", "basis": "Bound to the synthetic evidence"}
                                  for key in ("contribution", "evidence", "narrative", "strengthening")}
                    assessment["venue"] = ({"status": "supported", "basis": "Official fictional rules",
                                            "source_ids": ["rules"]} if option["id"] == "B" else
                                           {"status": "unverified", "basis": "Awaiting a venue choice",
                                            "next": "Compare the target article types"})
                    assessment["contribution"]["closest_comparison_id"] = "near"
                    option["paper_plan"]["assessment"] = assessment
                selected = data["options"][1]["paper_plan"]
                selected["gap_ids"] = []
                research_map.save(path, data)
                self.assertIn("missing blockers", raw_cli(command, *args, ok=False)["error"])
                selected["gap_ids"] = ["G1"]
                selected["venue_profile_id"] = "unknown"
                research_map.save(path, data)
                self.assertIn("unknown venue profile", raw_cli(command, *args, ok=False)["error"])
                selected["venue_profile_id"] = "theory"
                contribution = selected["assessment"]["contribution"]
                del contribution["closest_comparison_id"]
                research_map.save(path, data)
                self.assertIn("closest_comparison_id", raw_cli(command, *args, ok=False)["error"])
                contribution["closest_comparison_id"] = "missing"
                research_map.save(path, data)
                self.assertIn("central claim in approved R02", raw_cli(command, *args, ok=False)["error"])
                contribution["closest_comparison_id"] = "near"
                research_map.save(path, data)
            return raw_cli(command, *args, **kwargs)

        narrative = {"opening": "What can this fixture demonstrate?", "reader_payoff": "A finite example",
                     "tradeoff": "Put the fixture result first.",
                     "reader_path": [{"id": "B1", "claim_id": "C1", "stance": "establish", "section": "Introduction",
                                      "role": "Show result", "transition": "Explain the synthetic setup",
                                      "reader_gain": "Recognize the finite scope", "assumptions": [], "step_ids": []}]}
        with patch.object(self, "cli", side_effect=submit_plan):
            self.deliver(multiple=True, narrative=narrative)
        markdown = self.render("--node", "R04")
        self.assertIn("## Assessments", markdown)
        self.assertIn(" | blocked | ", markdown)
        self.assertIn("## Open research blockers", markdown)
        self.assertIn("Confirm fixture scope", markdown)
        self.assertIn("## Unresolved prior comparisons", markdown)
        self.assertIn("Synthetic unresolved work", markdown)
        self.approve({"mainline": "B"})
        packet = self.cli("packet")
        plan = packet["selected_paper_plan"]
        self.assertEqual((plan["option_id"], plan["venue_profile_id"]), ("B", "theory"))
        self.assertEqual(plan["placements"], {"C1": "main"})
        self.assertEqual(plan["open_blocker_ids"], ["G1"])
        self.assertEqual(plan["assessment"]["draft"], "supported")
        self.assertEqual(plan["assessment"]["submission_fit"], "blocked")
        self.assertEqual(packet["selected_narrative"]["option_id"], "B")
        self.assertEqual(packet["mode"], "plan_only")
        self.deliver()
        self.approve()
        self.assertEqual(self.cli("packet")["selected_paper_plan"], plan)

    def test_value_focus_needs_explicit_selection_even_with_one_recommendation(self):
        self.deliver()
        self.approve()
        self.deliver()
        self.assertIn("explicit author value_focus", self.approve(ok=False)["error"])
        self.assertEqual(self.cli("status")["action"], "wait_for_human_review")
        self.cli("start", ok=False)
        self.approve({"value_focus": {"selected": ["A"]}})
        self.assertIsNone(self.cli("packet")["author_focus"]["reason"])

    def test_nonrecommended_author_focus_reaches_every_later_round_and_provider(self):
        self.deliver()
        self.approve()
        self.deliver(multiple=True)
        self.approve({"understanding": "A", "value_focus": {"selected": ["B"], "reason": "Synthetic author prefers B"}})
        focus = self.cli("packet")["author_focus"]
        self.assertEqual([c["id"] for c in focus["selected"]], ["B"])
        self.assertEqual(focus["selected"][0]["advance"], "Synthetic increment")
        for stage in ["R03", "R04", "R05", "R06:intro"]:
            packet = self.cli("packet")
            self.assertEqual(packet["node"], stage)
            self.assertEqual(packet["author_focus"], focus)
            self.deliver()
            self.approve()
        self.cli("authorize", "--unit", "intro", "--method", "author_drafts", "--message-ref", "synthetic-writing", "--quote", QUOTE)
        self.assertEqual(self.cli("packet")["author_focus"], focus)
        self.cli("start")
        request = self.cli("request", "--capability", "academic-writing", "--goal", "Synthetic scoped advice", "--output-role", "supporting_note", "--output", "notes/advice.json")
        self.assertEqual(request["author_focus"], focus)
        self.assertLessEqual(request["chars"], 8000)
        self.cli("reopen", "--node", "R07:intro", "--reason", "Synthetic request checked")
        self.deliver()
        self.approve()
        self.assertEqual(self.cli("packet")["node"], "R08")
        self.assertEqual(self.cli("packet")["author_focus"], focus)
        self.cli("reopen", "--node", "R02", "--reason", "Synthetic author changes emphasis")
        self.assertIsNone(self.state()["writing_authority"])
        self.assertNotIn("author_focus", self.cli("packet"))
        self.assertTrue(next(n for n in self.state()["nodes"] if n["id"] == "R02")["history"])

    def test_legacy_needs_value_review_before_mainline_and_can_adopt_explicitly(self):
        state = self.state()
        del state["value_contract"]
        (self.work / "workflow-state.json").write_text(json.dumps(state), encoding="utf-8")
        for _ in range(3):
            self.deliver()
            self.approve()
        original = self.state()["nodes"][0]["approval"]
        self.assertEqual(self.cli("status")["action"], "needs_author_value_focus")
        self.assertEqual(self.cli("packet")["action"], "needs_author_value_focus")
        self.cli("start", ok=False)
        self.cli("request", "--capability", "argument-planning", "--goal", "Synthetic", "--output-role", "mainline_options", "--output", "x.json")
        self.cli("reopen", "--node", "R02", "--adopt-value-focus", "--reason", "Synthetic explicit migration")
        self.assertEqual(self.state()["nodes"][0]["approval"], original)
        self.assertEqual(self.state()["value_contract"], "1")
        self.deliver()
        self.approve()
        self.assertIn("author_focus", self.cli("packet"))

    def test_removing_value_contract_cannot_reuse_author_approval(self):
        for _ in range(2):
            self.deliver()
            self.approve()
        state = self.state()
        del state["value_contract"]
        (self.work / "workflow-state.json").write_text(json.dumps(state), encoding="utf-8")
        self.assertEqual(self.cli("status", ok=False)["record_check"], "FAIL")

    def test_new_workflow_requires_research_records_at_r02(self):
        self.deliver()
        self.approve()
        self.assertEqual(self.state()["research_contract"], "1")
        roles = {a["role"] for a in self.cli("form")["artifacts"]}
        self.assertTrue({"source_inventory", "research_map"} <= roles)

    def test_legacy_workflow_keeps_its_old_contract_without_rewriting_approvals(self):
        state = self.state()
        del state["research_contract"]
        del state["value_contract"]
        (self.work / "workflow-state.json").write_text(json.dumps(state), encoding="utf-8")
        self.deliver()
        self.approve()
        self.assertEqual({a["role"] for a in self.cli("form")["artifacts"]}, {"evidence_map", "reference_inventory"})
        self.baseline_legacy = self.deliver()
        self.assertEqual(self.baseline_legacy["status"], "awaiting_review")

    def test_unattached_indexed_source_change_invalidates_delivery(self):
        self.deliver()
        self.approve()
        self.deliver()
        self.approve()
        (self.root / "fixture.tex").write_text("Changed underlying evidence", encoding="utf-8")
        self.assertIn("source missing/changed", " ".join(self.cli("status", ok=False)["errors"]))
        self.cli("reopen", "--node", "R02", "--reason", "Synthetic evidence changed")
        self.assertEqual(self.cli("status")["current"], "R02")

    def test_removing_contract_flag_invalidates_prior_approval(self):
        self.deliver()
        self.approve()
        state = self.state()
        del state["research_contract"]
        del state["value_contract"]
        (self.work / "workflow-state.json").write_text(json.dumps(state), encoding="utf-8")
        self.assertEqual(self.cli("status", ok=False)["record_check"], "FAIL")

    def test_first_packet_contains_only_current_contract(self):
        packet = self.cli("packet")
        self.assertEqual(packet["node"], "R01")
        self.assertEqual(packet["approved_context"], [])
        self.assertEqual(packet["task"]["outputs"], ["goal_brief"])
        self.assertEqual({c["capability"] for c in packet["capabilities"]}, {"project-reading", "venue-research"})
        self.assertLessEqual(packet["chars"], 8000)
        self.assertEqual(packet["chars"], len(json.dumps(packet, ensure_ascii=False, indent=2)))

    def test_empty_form_is_not_submittable(self):
        self.cli("start")
        manifest = self.work / "empty.json"
        manifest.write_text(json.dumps(self.cli("form")))
        self.cli("submit", "--result", str(manifest), ok=False)
        self.assertEqual(self.cli("status")["status"], "working")

    def test_submit_waits_and_cannot_start_next_round(self):
        self.deliver()
        self.assertEqual(self.cli("status")["action"], "wait_for_human_review")
        self.cli("start", ok=False)
        self.assertIsNone(self.state()["nodes"][0]["approval"])
        self.assertEqual(self.cli("packet")["action"], "wait_for_human_review")

    def review_files(self):
        paths = [self.work / "workflow-state.json"]
        paths.extend(path for path in (self.work / "receipts").rglob("*") if path.is_file())
        return {path.relative_to(self.work): path.read_bytes() for path in paths}

    def test_review_targets_exact_delivery_and_rejects_replayed_response(self):
        first = self.deliver()
        original_id = first["delivery_id"]
        self.assertEqual(self.cli("status")["delivery_id"], original_id)
        waiting = self.cli("packet")
        self.assertEqual(waiting["delivery_id"], original_id)
        self.assertEqual(waiting["artifacts"], first["artifacts"])
        message = ("--message-ref", "synthetic-a", "--quote", "Synthetic decision on delivery A.")
        self.cli("review", "--delivery-id", original_id, "--decision", "revise", *message)

        second = self.deliver(multiple=True)
        current_id = second["delivery_id"]
        self.assertNotEqual(original_id, current_id)
        before = self.review_files()
        for decision in ("approve", "revise"):
            result = self.cli("review", "--delivery-id", original_id, "--decision", decision, *message, ok=False)
            self.assertIn("does not match", result["error"])
            self.assertEqual(self.review_files(), before)
        result = self.cli("review", "--decision", "approve", *message, ok=False)
        self.assertIn("--delivery-id", result["error"])
        self.assertEqual(self.review_files(), before)

        choice = self.work / "synthetic-selection.json"
        choice.write_text(json.dumps({"goal": "B"}), encoding="utf-8")
        response = ("--delivery-id", current_id, "--decision", "approve",
                    "--message-ref", "synthetic-b", "--quote", QUOTE, "--selection-file", str(choice))
        self.assertEqual(self.cli("review", *response)["approved"], "R01")
        self.assertEqual(self.state()["nodes"][0]["approval"]["delivery_id"], current_id)
        self.deliver()
        before = self.review_files()
        result = self.cli("review", *response, ok=False)
        self.assertIn("does not match", result["error"])
        self.assertEqual(self.review_files(), before)

    def test_identical_contents_resubmitted_get_a_distinct_delivery_id(self):
        first = self.deliver()
        self.cli("review", "--delivery-id", first["delivery_id"], "--decision", "revise",
                 "--message-ref", "synthetic-revision", "--quote", "Synthetic request to resubmit.")
        second = self.deliver()
        self.assertEqual([item["sha256"] for item in first["artifacts"]],
                         [item["sha256"] for item in second["artifacts"]])
        self.assertNotEqual(first["delivery_id"], second["delivery_id"])

    def test_existing_awaiting_delivery_can_be_reviewed_after_reopening_the_session(self):
        delivery = self.deliver()
        state_path = self.work / "workflow-state.json"
        prior_state = self.state()
        for event in prior_state["events"]:
            event.pop("delivery_id", None)
        state_path.write_text(json.dumps(prior_state), encoding="utf-8")
        before = self.review_files()
        waiting = self.cli("packet")
        self.assertEqual(waiting["delivery_id"], delivery["delivery_id"])
        self.assertEqual(self.review_files(), before)
        self.assertEqual(self.approve()["approved"], "R01")

    def test_revision_request_and_previous_delivery_survive_restart(self):
        first = self.deliver()
        quote = "Synthetic revision: compare the two target audiences before recommending one."
        self.cli("review", "--decision", "revise", "--delivery-id", first["delivery_id"],
                 "--message-ref", "synthetic-revision-1", "--quote", quote)
        for restarted in [False, True]:
            if restarted:
                self.cli("start")
            context = self.cli("packet")["revision_context"]
            self.assertEqual(context["request"], quote)
            self.assertEqual(context["message_ref"], "synthetic-revision-1")
            refs = context["previous_delivery"]["artifact_refs"]
            self.assertEqual(refs, [{"role": a["role"], "path": a["path"]}
                                    for a in first["artifacts"] if a["role"] != "result_record"])
            self.assertTrue(all((self.work / a["path"]).is_file() for a in refs))
        request = self.cli("request", "--capability", "venue-research", "--goal", "Compare synthetic audiences",
                           "--output-role", "supporting_note", "--output", "notes/audiences.txt")
        self.assertEqual(request["revision_context"]["request"], quote)
        self.assertEqual(self.cli("status")["status"], "working")

    def test_reopened_task_exposes_reason_and_old_delivery(self):
        old = self.deliver()
        self.approve()
        self.cli("reopen", "--node", "R01", "--reason", "Synthetic audience change")
        self.cli("start")
        context = self.cli("packet")["revision_context"]
        self.assertEqual(context["request"], "Synthetic audience change")
        self.assertEqual(context["previous_delivery"]["status"], "approved")
        self.assertIn(old["artifacts"][0]["path"],
                      [a["path"] for a in context["previous_delivery"]["artifact_refs"]])

    def test_outline_and_section_packets_retain_evidence_and_target_principles(self):
        for _ in range(4):
            self.deliver()
            self.approve()
        for section in [False, True]:
            if section:
                self.deliver()
                self.approve()
            packet = self.cli("packet")
            refs = {a["role"]: a["path"] for n in packet["approved_context"] for a in n["artifact_refs"]}
            for role in ["evidence_map", "reference_inventory", "research_map", "principles", "target_requirements"]:
                self.assertTrue((self.work / refs[role]).is_file())
            self.assertLessEqual(packet["chars"], 8000)

    def test_writing_and_final_review_can_find_approved_text_and_author_input(self):
        ids = ["intro", "results", "discussion"]
        self.baseline(plans={"A": {"units": [{"id": u, "title": u.title()} for u in ids],
                                   "order": "all_plans_first"}})
        self.finish_plans(ids)
        original = self.root / "author-intro.txt"
        original.write_text("Synthetic author text for the integration fixture", encoding="utf-8")
        for unit in ids:
            self.cli("authorize", "--unit", unit, "--method", "author_drafts",
                     "--message-ref", "synthetic-writing", "--quote", QUOTE)
        for unit in ids:
            if unit == "intro":
                self.cli("attach", "--path", str(original), "--material-id", "author-text", "--start", "1", "--end", "1")
            self.deliver()
            self.approve()
            packet = self.cli("packet")
            if unit == "intro":
                text = packet["related_texts"][0]
                self.assertEqual(text["node"], "R07:intro")
                self.assertEqual(text["input_refs"][0]["path"], "author-intro.txt")
        self.assertEqual(packet["node"], "R08")
        self.assertEqual([n["node"] for n in packet["related_texts"]], ["R07:" + u for u in ids])
        for row in packet["related_texts"]:
            self.assertTrue(all((self.work / a["path"]).is_file() for a in row["artifact_refs"]))
        self.assertLessEqual(packet["chars"], 8000)

    def test_ambiguous_mainline_approval_needs_selection(self):
        for _ in range(3):
            self.deliver()
            self.approve()
        self.deliver(multiple=True)
        self.assertIn("explicit valid human selection", self.approve(ok=False)["error"])
        self.assertEqual(self.cli("status")["current"], "R04")
        self.approve({"mainline": "B"})
        self.assertEqual(self.cli("status")["current"], "R05")

    def test_machine_checks_missing_required_artifact_roles(self):
        self.deliver()
        self.approve()
        self.cli("start")
        value = self.cli("form")
        value.update(summary="Synthetic summary", artifacts=[],
                     self_check={"performed": True, "summary": "synthetic"})
        for choice in value["choices"]:
            choice.update(prompt="Synthetic choice", options=[{"id": "A", "label": "Accept"}])
        path = self.work / "missing.json"
        path.write_text(json.dumps(value))
        self.assertIn("output roles", self.cli("submit", "--result", str(path), ok=False)["error"])

    def test_architecture_selection_controls_the_actual_unit_plan(self):
        for _ in range(4):
            self.deliver()
            self.approve()
        plans = {"A": {"units": [{"id": "intro", "title": "Introduction"}], "order": "all_plans_first"},
                 "B": {"units": [{"id": "theorem", "title": "Theorem"}], "order": "section_cycle"}}
        self.deliver(multiple=True, plans=plans)
        self.assertEqual(self.state()["units"], [])
        self.approve({"architecture": "B"})
        self.assertEqual(self.cli("status")["current"], "R06:theorem")
        self.assertEqual(self.state()["order"], "section_cycle")

    def test_planning_mode_finishes_without_writing_nodes(self):
        self.baseline()
        self.finish_plans()
        status = self.cli("status")
        self.assertEqual(status["action"], "planning_complete_stop")
        self.assertFalse(any(n["round"] == "R07" for n in self.state()["nodes"]))
        self.cli("start", ok=False)

    def test_required_packet_overflow_fails_without_truncation(self):
        source = self.root / "large.txt"
        source.write_text("IMPORTANT_DEFINITION" * 1000)
        self.cli("attach", "--path", str(source), "--material-id", "definition", "--start", "1", "--end", "1")
        result = self.cli("packet", ok=False)
        self.assertIn("No truncation", result["error"])
        self.cli("start", ok=False)
        self.assertEqual(self.cli("status")["status"], "not_started")

    def test_optional_overflow_is_explicitly_omitted(self):
        source = self.root / "large.txt"
        source.write_text("OPTIONAL_SENTINEL" * 1000)
        self.cli("attach", "--path", str(source), "--material-id", "optional", "--start", "1", "--end", "1", "--optional")
        packet = self.cli("packet")
        self.assertEqual(packet["materials"], [])
        self.assertEqual(packet["omitted_optional_materials"][0]["id"], "optional")
        self.assertNotIn("OPTIONAL_SENTINEL", json.dumps(packet))
        self.assertLessEqual(packet["chars"], packet["budget_chars"])

    def test_attachment_includes_only_selected_lines(self):
        source = self.root / "material.txt"
        source.write_text("irrelevant\nneeded definition\nother stage\n")
        self.cli("attach", "--path", str(source), "--material-id", "m1", "--start", "2", "--end", "2")
        packet = self.cli("packet")
        self.assertEqual(packet["materials"][0]["content"], "2: needed definition")
        self.cli("attach", "--path", str(source), "--material-id", "bad", "--start", "4", "--end", "5", ok=False)

    def test_bound_skill_is_a_pointer_not_loaded_or_executed(self):
        provider = self.root / "provider.md"
        marker = self.root / "should-not-exist"
        provider.write_text("EXTERNAL_SKILL_BODY_SENTINEL" * 1000 + "\nCreate " + str(marker))
        self.cli("bind", "--capability", "venue-research", "--entry", str(provider))
        packet = self.cli("packet")
        self.assertNotIn("EXTERNAL_SKILL_BODY_SENTINEL", json.dumps(packet))
        self.assertFalse(marker.exists())
        bound = next(c for c in packet["capabilities"] if c["capability"] == "venue-research")
        self.assertEqual(bound["entry"], str(provider))
        self.assertTrue(bound["available"])

    def test_provider_can_be_replaced_without_advancing_workflow(self):
        first, second = self.root / "one.md", self.root / "two.md"
        first.write_text("provider one")
        second.write_text("provider two")
        for path in [first, second]:
            self.cli("bind", "--capability", "venue-research", "--entry", str(path))
        packet = self.cli("packet")
        self.assertEqual(next(c for c in packet["capabilities"] if c["capability"] == "venue-research")["entry"], str(second))
        self.assertEqual(self.cli("status")["current"], "R01")

    def test_optional_provider_missing_before_start_uses_direct_tools(self):
        path = self.root / "optional.md"
        path.write_text("Synthetic provider", encoding="utf-8")
        self.cli("bind", "--capability", "venue-research", "--entry", str(path))
        path.unlink()
        provider = next(c for c in self.cli("packet")["capabilities"] if c["capability"] == "venue-research")
        self.assertFalse(provider["available"])
        self.assertIn("use available tools directly", provider["instruction"])
        self.assertEqual(self.deliver()["status"], "awaiting_review")
        frozen = self.state()["nodes"][0]["provider_context"]
        self.assertFalse(next(c for c in frozen if c["capability"] == "venue-research")["available"])

    def test_missing_optional_provider_cannot_activate_itself_mid_task(self):
        path = self.root / "optional.md"
        path.write_text("Synthetic provider", encoding="utf-8")
        self.cli("bind", "--capability", "venue-research", "--entry", str(path))
        path.unlink()
        self.cli("start")
        path.write_text("A different synthetic provider", encoding="utf-8")
        provider = next(c for c in self.cli("packet")["capabilities"] if c["capability"] == "venue-research")
        self.assertFalse(provider["available"])
        self.cli("reopen", "--node", "R01", "--reason", "Synthetic provider now available")
        self.cli("bind", "--capability", "venue-research", "--entry", str(path))
        self.cli("start")
        provider = next(c for c in self.cli("packet")["capabilities"] if c["capability"] == "venue-research")
        self.assertTrue(provider["available"])

    def test_required_missing_provider_fails_explicitly(self):
        path = self.root / "provider.md"
        path.write_text("provider")
        self.cli("bind", "--capability", "venue-research", "--entry", str(path), "--required")
        path.unlink()
        self.assertIn("required skill unavailable", self.cli("packet", ok=False)["error"])

    def test_custom_capability_only_appears_in_its_bound_stage(self):
        path = self.root / "proof.md"
        path.write_text("proof adapter")
        self.cli("bind", "--capability", "proof-check", "--stage", "R06", "--entry", str(path))
        self.assertNotIn("proof-check", {c["capability"] for c in self.cli("packet")["capabilities"]})
        self.baseline()
        self.assertIn("proof-check", {c["capability"] for c in self.cli("packet")["capabilities"]})

    def test_frozen_delivery_preserves_reviewed_version(self):
        delivery = self.deliver()
        frozen = self.work / next(a["path"] for a in delivery["artifacts"] if a["role"] == "goal_brief")
        before = frozen.read_bytes()
        (self.work / "drafts/R01-goal_brief.txt").write_text("new mutable draft")
        self.assertEqual(frozen.read_bytes(), before)
        self.approve()
        frozen.write_text("tampered approved copy")
        self.assertEqual(self.cli("status", ok=False)["record_check"], "FAIL")

    def test_reopen_marks_actual_dependents_and_preserves_earlier_approvals(self):
        self.baseline()
        result = self.cli("reopen", "--node", "R04", "--reason", "synthetic change")
        self.assertEqual(set(result["reopened"]), {"R04", "R05", "R06:intro"})
        state = self.state()
        self.assertTrue(all(n["status"] == "approved" for n in state["nodes"] if n["round"] in {"R01", "R02", "R03"}))
        self.assertEqual(self.cli("status")["current"], "R04")

    def test_authorized_writing_and_final_review_follow_real_cli(self):
        self.baseline()
        self.finish_plans()
        self.cli("authorize", "--unit", "intro", "--method", "bounded_ai_draft", "--message-ref", "test-fixture-only", "--quote", QUOTE)
        self.assertEqual(self.cli("status")["current"], "R07:intro")
        self.deliver()
        self.approve()
        self.assertEqual(self.cli("status")["current"], "R08")
        self.deliver()
        self.approve()
        self.assertEqual(self.cli("status")["action"], "manuscript_review_complete_no_submission")

    def test_rebuttal_audit_links_comment_response_and_frozen_change(self):
        self.baseline()
        self.finish_plans()
        self.cli("authorize", "--unit", "intro", "--method", "bounded_ai_draft",
                 "--message-ref", "test-fixture-only", "--quote", QUOTE)
        self.deliver()
        self.approve()
        baseline = self.deliver(manuscript="Fixtures\nOld explanation\nEnd\n")
        self.approve()
        self.cli("reopen", "--node", "R08", "--reason", "Synthetic reviewer feedback")
        target = self.deliver(manuscript="Fixtures\nExpanded explanation\nEnd\n")
        delivery_id = target["delivery_id"]
        spec = {"version": "1", "baseline_delivery_id": baseline["delivery_id"], "target_delivery_id": delivery_id}
        spec["comments"] = [
            {"id": "A1", "comment": "Explain this fixture", "response": "We expanded the explanation.",
             "kind": "change", "target_delivery_id": delivery_id, "change": {"before": [2, 2], "after": [2, 2]}},
            {"id": "A2", "comment": "Use a new fixture", "response": "We kept the existing fixture for consistency.",
             "kind": "explanation", "target_delivery_id": delivery_id},
            {"id": "A3", "comment": "Revise the title", "response": "We revised it.",
             "kind": "change", "target_delivery_id": delivery_id, "change": {"before": [1, 1], "after": [1, 1]}},
            {"id": "A4", "comment": "Check terminology", "response": "We plan to verify the term.",
             "kind": "follow_up", "target_delivery_id": delivery_id, "next_action": "Check the glossary"},
        ]
        path = self.work / "rebuttal.json"
        path.write_text(json.dumps(spec), encoding="utf-8")
        report = self.cli("audit-rebuttal", "--spec", str(path))
        self.assertEqual([row["status"] for row in report["comments"]],
                         ["needs_author_review", "needs_author_review", "unverified", "open"])
        self.assertEqual(report["comments"][0]["evidence"]["after"]["text"], "Expanded explanation")
        spec["comments"][0]["author_decision"] = {"review_sha256": report["comments"][0]["review_sha256"],
                                                  "decision": "resolved", "message_ref": "fixture", "quote": QUOTE}
        path.write_text(json.dumps(spec), encoding="utf-8")
        self.assertEqual(self.cli("audit-rebuttal", "--spec", str(path))["summary"], {"resolved": 1, "open": 3})
        self.approve()
        self.cli("reopen", "--node", "R08", "--reason", "Synthetic new delivery")
        self.assertTrue(all(row["status"] == "recheck"
                            for row in self.cli("audit-rebuttal", "--spec", str(path))["comments"]))

    def test_bounded_edit_checks_the_approved_baseline_and_the_delivered_passage(self):
        self.baseline()
        self.finish_plans()
        self.cli("authorize", "--unit", "intro", "--method", "bounded_ai_draft",
                 "--message-ref", "test-fixture-only", "--quote", QUOTE)
        self.deliver()
        self.approve()
        original = "begin target\nOld result\nend target\nRequired wording\n"
        delivered = self.deliver(manuscript=original)
        artifact = next(a for a in delivered["artifacts"] if a["role"] == "manuscript")
        self.approve()
        self.cli("reopen", "--node", "R08", "--reason", "Synthetic scoped edit")
        spec = self.work / "bounded.json"
        controls = {"version": "1", "node": "R08", "role": "manuscript", "sha256": artifact["sha256"],
                    "begin": "begin target", "end": "end target", "require": ["Required wording"]}
        spec.write_text(json.dumps({**controls, "sha256": "0" * 64}), encoding="utf-8")
        self.assertIn("approved artifact", self.cli("start", "--edit-spec", str(spec), ok=False)["error"])
        spec.write_text(json.dumps(controls), encoding="utf-8")
        self.cli("start", "--edit-spec", str(spec))
        manifest = self.work / "test-result.json"
        revised = self.work / "drafts/R08-manuscript.txt"
        state_path = self.work / "workflow-state.json"
        before = state_path.read_bytes()
        cases = [(original, "missing_text"),
                 ("begin target\nRequired wording\nend target\nRewritten outside\n", "edit_outside_target"),
                 ("begin target\nbegin target\nRequired wording\nend target\nRequired wording\n", "exactly once")]
        for text, error in cases:
            revised.write_text(text, encoding="utf-8")
            self.assertIn(error, self.cli("submit", "--result", str(manifest), ok=False)["error"])
            self.assertEqual(state_path.read_bytes(), before)
        revised.write_text(original.replace("Old result", "Required wording"), encoding="utf-8")
        result = self.cli("submit", "--result", str(manifest))
        check = result["bounded_edit"]
        self.assertEqual(check["baseline_sha256"], artifact["sha256"])
        self.assertEqual(check["artifact_sha256"], next(a["sha256"] for a in result["artifacts"]
                                                       if a["role"] == "manuscript"))
        self.assertFalse(check["failures"])
        self.cli("check-edit", "--before", artifact["path"], "--after", "drafts/R08-manuscript.txt",
                 "--lines", "2:2", "--require-text", "Required wording")

    def test_revision_returns_to_same_round_with_new_version(self):
        delivery = self.deliver()
        old = [self.work / a["path"] for a in delivery["artifacts"]]
        self.cli("review", "--decision", "revise", "--delivery-id", delivery["delivery_id"],
                 "--message-ref", "test-fixture-only", "--quote", "Synthetic revision request")
        self.deliver()
        self.assertEqual(self.state()["nodes"][0]["revision"], 2)
        self.assertTrue(all(p.exists() for p in old))
        self.assertEqual(self.cli("status")["current"], "R01")

    def test_lock_and_existing_state_are_not_overwritten(self):
        before = (self.work / "workflow-state.json").read_bytes()
        self.cli("init", ok=False)
        lock = self.work / ".workflow.lock"
        lock.write_text("synthetic competing process")
        self.cli("start", ok=False)
        self.assertEqual((self.work / "workflow-state.json").read_bytes(), before)

    def test_blockers_cannot_be_approved(self):
        self.deliver(blockers=["missing goal choice"])
        self.assertIn("blockers", self.approve(ok=False)["error"])
        self.assertEqual(self.cli("status")["action"], "wait_for_human_review")

    def test_detach_recovers_context_budget_without_forgetting_source_hash(self):
        source = self.root / "large.txt"
        source.write_text("required long source" * 1000)
        self.cli("attach", "--path", str(source), "--material-id", "large", "--start", "1", "--end", "1")
        self.cli("packet", ok=False)
        self.cli("detach", "--material-id", "large")
        self.assertEqual(self.cli("packet")["materials"], [])
        self.assertEqual(self.state()["nodes"][0]["inputs"][0]["path"], "large.txt")

    def test_provider_version_change_requires_reopen_and_rebind(self):
        provider = self.root / "provider.md"
        provider.write_text("version one")
        self.cli("bind", "--capability", "venue-research", "--entry", str(provider))
        self.cli("start")
        provider.write_text("version two")
        self.assertIn("provider changed during task", self.cli("packet", ok=False)["error"])
        self.cli("bind", "--capability", "venue-research", "--entry", str(provider), ok=False)
        self.cli("reopen", "--node", "R01", "--reason", "synthetic provider change")
        self.cli("bind", "--capability", "venue-research", "--entry", str(provider))
        self.cli("start")
        self.assertEqual(self.state()["nodes"][0]["revision"], 2)

    def test_later_provider_binding_keeps_approved_provenance(self):
        one, two = self.root / "one.md", self.root / "two.md"
        one.write_text("one")
        two.write_text("two")
        self.cli("bind", "--capability", "venue-research", "--entry", str(one))
        self.deliver()
        self.approve()
        old = self.state()["nodes"][0]["provider_context"]
        self.cli("bind", "--capability", "venue-research", "--entry", str(two))
        self.assertEqual(self.state()["nodes"][0]["provider_context"], old)
        self.assertEqual(self.cli("status")["record_check"], "PASS")

    def test_plugin_runtime_skills_are_in_discovery_scope(self):
        codex = self.root / "codex"
        entry = codex / "plugins/cache/provider/documents/1.0/skills/documents/SKILL.md"
        entry.parent.mkdir(parents=True)
        entry.write_text("synthetic installed plugin skill")
        with patch.dict(os.environ, {"CODEX_HOME": str(codex)}):
            result = self.cli("discover", "--capability", "document-output")
        documents = next(c for c in result["capabilities"][0]["candidates"] if c["name"] == "documents")
        self.assertIn(str(entry), documents["entries"])
        self.assertTrue(documents["available"])

    def test_changed_architecture_retires_old_units_without_losing_history(self):
        self.baseline()
        self.cli("reopen", "--node", "R05", "--reason", "synthetic architecture change")
        self.deliver(plans={"A": {"units": [{"id": "theory", "title": "Theory"}], "order": "all_plans_first"}})
        self.approve()
        self.assertEqual(self.cli("status")["current"], "R06:theory")
        self.assertTrue(any(n["id"] == "R06:intro" for n in self.state()["retired_nodes"]))

    def test_capability_request_contains_one_capability_and_selected_material_only(self):
        first, other = self.root / "one.txt", self.root / "other.txt"
        first.write_text("selected source")
        other.write_text("UNRELATED_SOURCE_SENTINEL")
        for source, mid in [(first, "one"), (other, "other")]:
            self.cli("attach", "--path", str(source), "--material-id", mid, "--start", "1", "--end", "1")
        self.cli("start")
        request = self.cli("request", "--capability", "project-reading", "--goal", "Extract one result with its conditions",
                           "--material-id", "one", "--output-role", "supporting_note", "--output", "notes/one.json")
        self.assertEqual(len(request["capabilities"]), 1)
        self.assertEqual(request["capabilities"][0]["capability"], "project-reading")
        self.assertEqual([m["id"] for m in request["materials"]], ["one"])
        self.assertNotIn("UNRELATED_SOURCE_SENTINEL", json.dumps(request))
        self.assertEqual(self.cli("status")["status"], "working")

    def test_capability_request_cannot_take_a_future_stage_role(self):
        self.cli("start")
        self.cli("request", "--capability", "academic-writing", "--goal", "Write the paper",
                 "--output-role", "manuscript", "--output", "paper.txt", ok=False)

    def test_capability_request_needs_an_explicit_goal(self):
        self.cli("start")
        self.cli("request", "--capability", "project-reading", "--goal", "",
                 "--output-role", "supporting_note", "--output", "notes/one.json", ok=False)

    def test_json_protocol_stays_utf8_under_a_legacy_pipe_encoding(self):
        with patch.dict(os.environ, {"PYTHONIOENCODING": "cp1252"}):
            packet = self.cli("packet")
        self.assertEqual(packet["task"]["title"], "明确目标")

    def test_unicode_material_paths_and_content_round_trip(self):
        source = self.root / "结果.txt"
        source.write_text("论文证据\n", encoding="utf-8")
        self.cli("attach", "--path", str(source), "--material-id", "unicode", "--start", "1", "--end", "1")
        packet = self.cli("packet")
        self.assertEqual(packet["materials"][0]["content"], "1: 论文证据")

    def test_blank_review_provenance_cannot_advance_or_change_state(self):
        delivery = self.deliver()
        before = (self.work / "workflow-state.json").read_bytes()
        for decision in ["approve", "revise"]:
            self.cli("review", "--decision", decision, "--delivery-id", delivery["delivery_id"],
                     "--message-ref", "  ", "--quote", "\t", ok=False)
            self.assertEqual((self.work / "workflow-state.json").read_bytes(), before)

    def test_architecture_reopen_revokes_authority_even_for_reused_unit_id(self):
        self.baseline()
        self.finish_plans()
        self.cli("authorize", "--unit", "intro", "--method", "bounded_ai_draft",
                 "--message-ref", "test-fixture-only", "--quote", QUOTE)
        self.cli("reopen", "--node", "R05", "--reason", "synthetic scope change")
        state = self.state()
        self.assertEqual(state["mode"], "plan_only")
        self.assertIsNone(state["writing_authority"])
        self.assertFalse(any(n["round"] in {"R07", "R08"} for n in state["nodes"]))
        self.assertTrue(any(e.get("authority", {}).get("intro", {}).get("user_quote") == QUOTE
                            for e in state["events"]))
        self.deliver(plans={"A": {"units": [{"id": "intro", "title": "Entire synthetic manuscript"}],
                                 "order": "all_plans_first"}})
        self.approve()
        self.finish_plans()
        self.assertEqual(self.cli("status")["action"], "planning_complete_stop")
        self.cli("start", ok=False)

    def test_processing_order_is_checked_against_the_approved_plan(self):
        self.baseline(plans={"A": {"units": [{"id": "intro", "title": "Introduction"},
                                               {"id": "results", "title": "Results"}],
                                     "order": "all_plans_first"}})
        state = self.state()
        state["order"] = "section_cycle"
        (self.work / "workflow-state.json").write_text(json.dumps(state), encoding="utf-8")
        self.assertIn("approved architecture", " ".join(self.cli("status", ok=False)["errors"]))

    def test_retire_missing_input_keeps_history_and_allows_explicit_replacement(self):
        source = self.root / "old.txt"
        source.write_text("synthetic material\n", encoding="utf-8")
        self.cli("attach", "--path", str(source), "--material-id", "source", "--start", "1", "--end", "1")
        old_hash = self.state()["nodes"][0]["inputs"][0]["sha256"]
        self.cli("start")
        source.rename(self.root / "new.txt")
        self.cli("reopen", "--node", "R01", "--reason", "synthetic file move")
        self.cli("retire-input", "--path", "old.txt", "--reason", "synthetic explicit replacement")
        self.cli("attach", "--path", "new.txt", "--material-id", "source", "--start", "1", "--end", "1")
        self.cli("start")
        self.assertEqual([i["path"] for i in self.state()["nodes"][0]["inputs"]], ["new.txt"])
        history = self.state()["nodes"][0]["history"]
        self.assertTrue(any(h.get("event") == "input_retired" and h["input"]["sha256"] == old_hash for h in history))

    def test_retire_input_cannot_rewrite_a_working_or_delivered_task(self):
        source = self.root / "material.txt"
        source.write_text("material", encoding="utf-8")
        self.cli("attach", "--path", str(source), "--material-id", "source")
        self.cli("start")
        self.cli("retire-input", "--path", "material.txt", "--reason", "synthetic", ok=False)

    def test_windows_bom_result_manifest_is_accepted(self):
        self.cli("start")
        value = self.cli("form")
        value.update(summary="Synthetic BOM manifest", self_check={"performed": True, "summary": "synthetic"})
        for c in value["choices"]:
            c.update(prompt="Synthetic choice", options=[{"id": "A", "label": "Synthetic option"}])
        artifact = self.work / "goal.txt"
        artifact.write_text("Synthetic goal", encoding="utf-8")
        value["artifacts"][0]["path"] = "goal.txt"
        result = self.work / "bom-result.json"
        result.write_text(json.dumps(value), encoding="utf-8-sig")
        self.assertEqual(self.cli("submit", "--result", str(result))["status"], "awaiting_review")

    def test_malformed_state_reports_json_instead_of_a_traceback(self):
        (self.work / "workflow-state.json").write_text("[]", encoding="utf-8")
        self.assertEqual(self.cli("status", ok=False)["record_check"], "FAIL")
        self.assertFalse(self.cli("doctor", ok=False)["ok"])

    def test_doctor_is_read_only_and_reports_the_actual_interpreter(self):
        before = (self.work / "workflow-state.json").read_bytes()
        data = self.cli("doctor")
        self.assertTrue(data["ok"])
        self.assertEqual(Path(data["python"]["executable"]).resolve(), Path(sys.executable).resolve())
        self.assertEqual((self.work / "workflow-state.json").read_bytes(), before)

    def test_init_rejects_a_missing_project_without_creating_work(self):
        work = self.root / "not-created"
        result = subprocess.run([sys.executable, str(SCRIPT), "init", str(work), "--project-root", str(self.root / "absent")],
                                text=True, encoding="utf-8", capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("project root", json.loads(result.stderr)["error"])
        self.assertFalse(work.exists())

    def test_bom_selection_file_is_accepted(self):
        delivery = self.deliver(multiple=True)
        selection = self.work / "selection.json"
        selection.write_text(json.dumps({"goal": "B"}), encoding="utf-8-sig")
        result = self.cli("review", "--decision", "approve", "--delivery-id", delivery["delivery_id"],
                          "--message-ref", "test-fixture-only", "--quote", QUOTE, "--selection-file", str(selection))
        self.assertEqual(result["selection"], {"goal": "B"})

    def test_bom_unit_plan_is_accepted_and_its_order_preserved(self):
        for _ in range(4):
            self.deliver()
            self.approve()
        self.deliver(plan_encoding="utf-8-sig")
        self.approve()
        self.assertEqual(self.cli("status")["current"], "R06:intro")

    def test_doctor_reports_incomplete_installation_without_traceback(self):
        import shutil
        incomplete = self.root / "incomplete skill"
        shutil.copytree(SCRIPT.parent, incomplete / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        result = subprocess.run([sys.executable, str(incomplete / "scripts/framework.py"), "doctor"],
                                text=True, encoding="utf-8", capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("complete config directory", " ".join(json.loads(result.stdout)["errors"]))

    def test_missing_and_blank_records_cannot_be_submitted(self):
        self.cli("start")
        value = self.cli("form")
        value.update(summary=" ", self_check={"performed": True, "summary": " "})
        result = self.work / "blank-result.json"
        result.write_text(json.dumps(value), encoding="utf-8")
        self.cli("submit", "--result", str(result), ok=False)

    def test_reopen_requires_a_nonblank_reason(self):
        before = (self.work / "workflow-state.json").read_bytes()
        self.cli("reopen", "--node", "R01", "--reason", " ", ok=False)
        self.assertEqual((self.work / "workflow-state.json").read_bytes(), before)

    def test_section_cycle_waits_for_each_units_writing_authority(self):
        self.baseline(plans={"A": {"units": [{"id": "intro", "title": "Introduction"},
                                               {"id": "results", "title": "Results"}],
                                     "order": "section_cycle"}})
        self.cli("authorize", "--unit", "intro", "--method", "author_drafts",
                 "--message-ref", "test-fixture-only", "--quote", QUOTE)
        for expected in ["R06:intro", "R07:intro", "R06:results"]:
            self.assertEqual(self.cli("status")["current"], expected)
            self.deliver()
            self.approve()
        self.assertEqual(self.cli("packet")["action"], "needs_explicit_unit_writing_authority")
        before = (self.work / "workflow-state.json").read_bytes()
        self.cli("start", ok=False)
        self.assertEqual((self.work / "workflow-state.json").read_bytes(), before)
        self.cli("authorize", "--unit", "results", "--method", "expression_support",
                 "--message-ref", "test-fixture-only", "--quote", QUOTE)
        self.assertEqual(self.cli("status")["current"], "R07:results")
        self.deliver()
        self.approve()
        self.assertEqual(self.cli("status")["current"], "R08")
        self.deliver()
        self.approve()
        self.assertEqual(self.cli("status")["action"], "manuscript_review_complete_no_submission")

    def test_packet_preserves_started_budget_and_start_can_emit_packet_and_form(self):
        big = self.root / "big.txt"
        big.write_text("\n".join(f"line {i:03d} " + ("x" * 70) for i in range(1, 140)) + "\n", encoding="utf-8")
        self.cli("attach", "--path", "big.txt", "--material-id", "big", "--start", "1", "--end", "105")
        started = self.cli("start", "--max-chars", "16000", "--emit-packet", "--emit-form")
        self.assertEqual(started["started"], "R01")
        self.assertEqual(started["packet"]["budget_chars"], 16000)
        self.assertEqual(started["form"]["node"], "R01")
        resumed = self.cli("packet")
        self.assertEqual(resumed["budget_chars"], 16000)
        self.assertGreater(resumed["chars"], 8000)

    def test_unassigned_builtin_capability_requires_stage_on_bind(self):
        skill = self.root / "fig-skill" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("# Figure skill\n", encoding="utf-8")
        self.cli("bind", "--capability", "scientific-figure", "--entry", str(skill), ok=False)
        bound = self.cli("bind", "--capability", "scientific-figure", "--entry", str(skill), "--stage", "R06")
        self.assertEqual(bound["bound"], "scientific-figure")

    def test_validate_is_read_only_aggregates_errors_and_emits_comparison_hashes(self):
        bad = self.work / "bad.json"
        bad.write_text(json.dumps({"node": "R02", "summary": "", "artifacts": [], "choices": [],
                                   "self_check": {"performed": False, "summary": ""},
                                   "blocking_issues": "not-a-list", "open_items": []}), encoding="utf-8")
        before = (self.work / "workflow-state.json").read_bytes()
        report = self.cli("validate", "--result", str(bad), ok=False)
        self.assertFalse(report["ok"])
        self.assertFalse(report["ready_to_submit"])
        self.assertGreaterEqual(len(report["errors"]), 4)
        self.assertEqual((self.work / "workflow-state.json").read_bytes(), before)

        # Deliver R01 and verify R02 optional_outputs + prior_comparisons hash helper + R03 optional_outputs.
        self.deliver()
        self.approve()
        r02_packet = self.cli("packet")
        self.assertIn("prior_comparisons", [row["role"] for row in r02_packet["task"]["optional_outputs"]])
        source = self.root / "prior.txt"
        source.write_text("Synthetic prior result.\n", encoding="utf-8")
        inv_path = self.work / "drafts/inv.json"
        inv_path.parent.mkdir(parents=True, exist_ok=True)
        inv = research_map.index(self.root, ["prior.txt"])
        inv_path.write_text(json.dumps(inv), encoding="utf-8")
        rmap_path = self.work / "drafts/map.json"
        rmap = {
            "version": "1",
            "inventory_sha256": research_map.core.digest(inv_path),
            "project": {k: "synthetic" for k in ("question", "object", "target", "baseline", "progress")},
            "coverage_limits": ["synthetic scope"],
            "files": [{"path": "prior.txt", "disposition": "read", "ranges": [[1, 1]], "reason": "fixture"}],
            "coverage": [],
            "claims": [{"id": "C1", "kind": "increment", "statement": "Synthetic bound",
                        "scope": "fixture", "status": "proved", "caveats": [],
                        "sources": [{"path": "prior.txt", "start": 1, "end": 1, "role": "proof", "check": "read"}]}],
            "links": [],
        }
        rmap_path.write_text(json.dumps(rmap), encoding="utf-8")
        rmap_hash = research_map.core.digest(rmap_path)
        val_path = self.work / "drafts/value.json"
        val_path.write_text(json.dumps({
            "version": "1", "research_map_sha256": rmap_hash,
            "options": [{"id": "V1", "label": "Bound", "claim_ids": ["C1"], "baseline": "old",
                         "advance": "new", "value_case": "matters", "scope_costs": "narrow"}]
        }), encoding="utf-8")
        prior_path = self.work / "drafts/prior_comparisons.json"
        prior_path.write_text(json.dumps({
            "version": "1", "research_map_sha256": rmap_hash,
            "search_scope": "fixture", "coverage_limits": "synthetic only",
            "comparisons": [{"id": "CMP1", "claim_id": "C1", "identity": "Prior", "source_version": "v1",
                             "task": "same", "assumptions": "same", "result": "old", "scope_fit": "matched",
                             "increment": "new", "matched_scope": "matched", "relation": "extension",
                             "access": "full_text",
                             "passage": {"path": "prior.txt", "sha256": research_map.core.digest(source),
                                         "start": 1, "end": 1}}]
        }), encoding="utf-8")
        for role in ("evidence_map", "reference_inventory"):
            (self.work / f"drafts/{role}.md").write_text("# Synthetic\n", encoding="utf-8")
        manifest = self.work / "r02-candidate.json"
        manifest.write_text(json.dumps({
            "node": "R02", "summary": "Synthetic R02 candidate",
            "artifacts": [
                {"role": "evidence_map", "path": "drafts/evidence_map.md"},
                {"role": "reference_inventory", "path": "drafts/reference_inventory.md"},
                {"role": "value_analysis", "path": "drafts/value.json"},
                {"role": "source_inventory", "path": "drafts/inv.json"},
                {"role": "research_map", "path": "drafts/map.json"},
                {"role": "prior_comparisons", "path": "drafts/prior_comparisons.json"},
            ],
            "choices": [
                {"id": "understanding", "prompt": "Confirm?", "options": [{"id": "A", "label": "Yes"}]},
                {"id": "value_focus", "prompt": "Select?", "multiple": True, "options": [{"id": "V1", "label": "Bound"}]},
            ],
            "self_check": {"performed": True, "summary": "Synthetic preflight check"},
            "blocking_issues": [], "open_items": [],
        }), encoding="utf-8")
        checked = self.cli("validate", "--result", str(manifest))
        self.assertTrue(checked["ok"])
        self.assertFalse(checked["ready_to_submit"])
        self.assertIn("CMP1", checked["comparison_review_hashes"])
        self.deliver()
        self.approve()
        r03_packet = self.cli("packet")
        self.assertIn("venue_review", [row["role"] for row in r03_packet["task"]["optional_outputs"]])

    def test_discover_finds_project_local_and_other_installed_skills(self):
        local_skill = self.root / ".agents/skills/custom-lit-checker/SKILL.md"
        local_skill.parent.mkdir(parents=True)
        local_skill.write_text("# Custom checker\n", encoding="utf-8")
        discovered = self.cli("discover", "--capability", "citation-verification")
        others = {row["name"]: row["entry"] for row in discovered["capabilities"][0]["other_installed_skills"]}
        self.assertIn("custom-lit-checker", others)
        self.assertEqual(Path(others["custom-lit-checker"]).resolve(), local_skill.resolve())

    def test_plan_task_loads_writing_and_figures_standards_without_state(self):
        writing = subprocess.run(
            [sys.executable, str(SCRIPT), "plan-task", "--task", "writing",
             "--goal", "Tighten abstract and technical overview", "--contribution", "theory"],
            text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(writing.returncode, 0, writing.stderr)
        wdata = json.loads(writing.stdout)
        self.assertEqual([row["id"] for row in wdata["principles"]],
                         ["frontmatter", "exposition", "notation", "reader-model",
                          "craft-l3-paragraphs", "craft-l3-math", "craft-l3-argument",
                          "craft-l3-experiments", "craft-l3-sentences", "craft-counter-rules", "theory"])

        figures = subprocess.run(
            [sys.executable, str(SCRIPT), "plan-task", "--task", "figures",
             "--goal", "Design main figure 1 and its caption"],
            text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(figures.returncode, 0, figures.stderr)
        fdata = json.loads(figures.stdout)
        self.assertEqual([row["id"] for row in fdata["principles"]],
                         ["figures", "results", "craft-displays", "craft-counter-rules"])

    def test_optional_figure_plan_and_notation_ledger_propagate_to_section_and_writing_packets(self):
        for _ in range(4):
            self.deliver()
            self.approve()
        r02 = next(n for n in self.state()["nodes"] if n["id"] == "R02")
        rmap_art = next(a for a in r02["artifacts"] if a["role"] == "research_map")
        rmap_data = json.loads((self.work / rmap_art["path"]).read_text(encoding="utf-8"))
        claim_id = rmap_data["claims"][0]["id"]
        fig_path = self.work / "drafts/figure_plan.json"
        fig_path.parent.mkdir(parents=True, exist_ok=True)
        fig_path.write_text(json.dumps({
            "version": "1", "research_map_sha256": rmap_art["sha256"],
            "items": [{"id": "Fig1", "kind": "figure", "placement": "main", "claim_ids": [claim_id],
                       "message": "Synthetic overview plot", "comparison": "Against baseline",
                       "caption_requirements": "State units and sample size", "source": "plot.py"}]
        }), encoding="utf-8")
        not_path = self.work / "drafts/notation_ledger.json"
        not_path.write_text(json.dumps({
            "version": "1", "research_map_sha256": rmap_art["sha256"],
            "entries": [{"symbol": "alpha", "meaning": "Synthetic parameter",
                         "scope": "global", "first_defined_in": "Section 2"}]
        }), encoding="utf-8")
        self.deliver(extra_artifacts=[
            {"role": "figure_plan", "path": "drafts/figure_plan.json"},
            {"role": "notation_ledger", "path": "drafts/notation_ledger.json"},
        ])
        self.approve()
        view = self.render("--node", "R05")
        self.assertIn("## Unit plan", view)
        self.assertIn("## Figure and table plan", view)
        self.assertIn("## Notation ledger", view)
        r06_packet = self.cli("packet")
        self.assertIn("writing-and-review-standards.md", r06_packet["task"]["writing_standards"])
        self.assertEqual(r06_packet["writing_guides"]["figure_plan"]["item_ids"], ["Fig1"])
        self.assertEqual(r06_packet["writing_guides"]["notation_ledger"]["symbols"], ["alpha"])
        self.deliver()
        view = self.render()
        self.assertIn("## Unit plan", view)
        self.assertIn("Synthetic overview plot", view)
        self.assertIn("Synthetic parameter", view)
        self.approve()
        self.cli("authorize", "--unit", "intro", "--method", "author_drafts",
                 "--message-ref", "test-fixture-only", "--quote", QUOTE)
        r07_packet = self.cli("packet")
        self.assertEqual(r07_packet["writing_guides"]["figure_plan"]["item_ids"], ["Fig1"])
        self.assertEqual(r07_packet["writing_guides"]["notation_ledger"]["symbols"], ["alpha"])

    def test_filled_mainline_and_audit_templates_follow_public_contracts(self):
        for _ in range(3):
            self.deliver()
            self.approve()
        view = self.render("--node", "R02")
        self.assertIn("## Author choices", view)
        self.assertIn("value&#95;focus", view)
        self.assertIn("Synthetic increment", view)
        audit = self.cli("template", "--role", "audit")
        use = audit["uses"][0]
        self.assertEqual(set(use), {"id", "claim_id", "anchor", "question"})
        use.update(id="synthetic", claim_id="C1", question="Check the fixture")
        use["anchor"].update(path="fixture.tex", quote="Synthetic tested fixture.")
        path = self.work / "filled-audit.json"
        path.write_text(json.dumps(audit), encoding="utf-8")
        report = self.cli("audit", "--spec", str(path))
        self.assertEqual(report["findings"][0]["semantic_review"]["status"], "needs_author_review")
        raw_cli = self.cli

        def fill(skeleton, specimen):
            if isinstance(skeleton, dict):
                return {key: fill(value, specimen.get(key)) for key, value in skeleton.items()}
            if isinstance(skeleton, list) and skeleton:
                return [fill(skeleton[0], value) for value in specimen]
            return specimen

        def submit(command, *args, **kwargs):
            if command == "submit":
                template = raw_cli("template", "--role", "mainline_options")
                self.assertEqual(set(template["options"][0]["baseline_sources"][0]),
                                 {"path", "start", "end", "role", "check"})
                result = research_map.load(args[1])
                source = self.work / next(row["path"] for row in result["artifacts"]
                                          if row["role"] == "mainline_options")
                research_map.save(source, fill(template, research_map.load(source)))
                self.assertTrue(raw_cli("validate", *args)["ready_to_submit"])
            return raw_cli(command, *args, **kwargs)

        with patch.object(self, "cli", side_effect=submit):
            self.deliver()

    def test_artifact_templates_bind_frozen_hashes_and_do_not_overwrite(self):
        import artifact_templates

        for _ in range(3):
            self.deliver()
            self.approve()
        path = self.work / "workflow-state.json"
        before = path.read_bytes()
        target = "nested/drafts/value.json"
        value = self.cli("template", "--role", "value_analysis", "--out", target)
        self.assertEqual(json.loads((self.work / target).read_text()), value)
        self.cli("template", "--role", "value_analysis", "--out", target, ok=False)
        gap = self.cli("template", "--role", "strengthening_plan")["gaps"][0]
        self.assertEqual(set(gap), {"id", "claim_ids", "evidence", "gap", "kind", "decision",
                                    "status", "check", "diagnostic_strength", "cost_hours"})
        frozen = next(node["artifacts"] for node in self.state()["nodes"] if node["id"] == "R02")
        research = next(row["sha256"] for row in frozen if row["role"] == "research_map")
        for role in artifact_templates.ROLES:
            with self.subTest(role=role):
                template = self.cli("template", "--role", role)
                self.assertIsInstance(template, dict)
                if "research_map_sha256" in template:
                    self.assertEqual(template["research_map_sha256"], research)
        mainline = self.cli("template", "--role", "mainline_options", "--out", "starter.json")
        self.assertEqual(mainline["author_focus_sha256"], self.cli("packet")["author_focus"]["sha256"])
        self.assertEqual(json.loads((self.work / "starter.json").read_text()), mainline)
        self.cli("template", "--role", "value_analysis", "--out", "starter.json", ok=False)
        self.cli("template", "--role", "value_analysis", "--out", "workflow-state.json", ok=False)
        self.assertEqual(path.read_bytes(), before)

    def render(self, *args):
        run = subprocess.run([sys.executable, str(SCRIPT), "render", str(self.work), *args],
                             text=True, encoding="utf-8", capture_output=True, check=True)
        return run.stdout

    def test_author_view_keeps_internal_identifiers_in_the_agent_footer(self):
        import re
        for _ in range(3):
            self.deliver()
            self.approve()
        delivered = self.deliver()
        view = self.render()
        author_part, footer = view.split("Agent reference (not for the author)")
        # The fixture's own summary names its node; only the renderer's text is under test.
        author_part = re.sub(r"Synthetic research fixture for R0\d", "", author_part)
        self.assertTrue(author_part.startswith("# 成稿方案"))
        self.assertIn("**Decision needed:**", author_part)
        self.assertIsNone(re.search(r"\bR0[1-8]\b", author_part))
        self.assertIsNone(re.search(r"[0-9a-f]{64}", author_part))
        self.assertIn(delivered["delivery_id"], footer)
        self.assertIn("`R04`", footer)

    def test_optional_multi_role_mock_review_is_validated_at_r03_and_r08(self):
        for _ in range(2):
            self.deliver()
            self.approve()
        r02 = next(n for n in self.state()["nodes"] if n["id"] == "R02")
        rmap_art = next(a for a in r02["artifacts"] if a["role"] == "research_map")
        rmap_data = json.loads((self.work / rmap_art["path"]).read_text(encoding="utf-8"))
        claim_id = rmap_data["claims"][0]["id"]
        mock_path = self.work / "drafts/mock_review.json"
        mock_path.parent.mkdir(parents=True, exist_ok=True)
        mock_payload = {
            "version": "1", "research_map_sha256": rmap_art["sha256"],
            "target_context": "Synthetic target venue category",
            "roles": {
                "editor_triage": {"verdict_summary": "Explain broad interest early",
                                  "findings": [{"id": "E1", "severity": "major", "anchor": "Abstract",
                                                "section": "Abstract", "objection": "Too narrow",
                                                "decisive_question": "Who outside the subfield cares?"}]},
                "domain_novelty": {"verdict_summary": "Compare closest prior bound",
                                   "findings": [{"id": "N1", "severity": "major", "anchor": "Intro",
                                                 "claim_id": claim_id, "objection": "Missing recent work",
                                                 "decisive_question": "Does prior work cover the same regime?"}]},
                "method_soundness": {"verdict_summary": "Make finite scope explicit",
                                     "findings": [{"id": "M1", "severity": "fatal", "anchor": "Theorem 1",
                                                   "claim_id": claim_id, "objection": "Boundary edge case",
                                                   "decisive_question": "Does hypothesis H1 hold at boundary?"}]},
            },
            "decisive_questions": ["Verify boundary hypothesis H1 and contrast with closest prior work."],
        }
        mock_path.write_text(json.dumps(mock_payload), encoding="utf-8")
        r03_packet = self.cli("packet")
        self.assertIn("mock_review", [row["role"] for row in r03_packet["task"]["optional_outputs"]])
        self.deliver(extra_artifacts=[{"role": "mock_review", "path": "drafts/mock_review.json"}])
        self.approve()
        for _ in range(3):
            self.deliver()
            self.approve()
        self.cli("authorize", "--unit", "intro", "--method", "author_drafts",
                 "--message-ref", "test-fixture-only", "--quote", QUOTE)
        self.deliver()
        self.approve()
        r08_packet = self.cli("packet")
        self.assertIn("mock_review", [row["role"] for row in r08_packet["task"]["optional_outputs"]])
        self.assertIn("readiness_checklist", [row["role"] for row in r08_packet["task"]["optional_outputs"]])
        ms_path = self.work / "drafts/R08-manuscript.txt"
        ms_body = "Synthetic final manuscript text."
        ms_path.write_text(ms_body, encoding="utf-8")
        ms_sha = research_map.core.digest(ms_path)
        chk_path = self.work / "drafts/readiness_checklist.json"
        chk_path.write_text(json.dumps({
            "version": "1", "manuscript_sha256": ms_sha, "venue_context": "Synthetic target",
            "items": [
                {"id": "C1", "category": "claims_scope", "question": "Scoped?", "answer": "yes",
                 "anchor": "Abstract", "justification": "Exact bounds stated."},
                {"id": "C2", "category": "limitations", "question": "Limitations?", "answer": "yes",
                 "anchor": "Section 5", "justification": "Explicitly discussed."},
                {"id": "C3", "category": "reproducibility_stats", "question": "Reproducible?", "answer": "yes",
                 "anchor": "Section 4", "justification": "Seeds and bounds listed."},
                {"id": "C4", "category": "code_data_availability", "question": "Available?", "answer": "no",
                 "justification": "Synthetic archive pending | confirm availability."},
                {"id": "C5", "category": "policy_ethics", "question": "Ethics?", "answer": "na",
                 "justification": "Synthetic theory fixture."},
            ],
        }), encoding="utf-8")
        expected = {"counts": {"yes": 3, "no": 1, "na": 1}, "open_items": ["C4"]}
        raw_cli = self.cli

        def preflight(command, *args, **kwargs):
            if command == "submit":
                before = (self.work / "workflow-state.json").read_bytes()
                self.assertEqual(raw_cli("validate", *args)["readiness_summary"], expected)
                self.assertEqual((self.work / "workflow-state.json").read_bytes(), before)
            return raw_cli(command, *args, **kwargs)

        with patch.object(self, "cli", side_effect=preflight):
            delivery = self.deliver(manuscript=ms_body, extra_artifacts=[
                {"role": "mock_review", "path": "drafts/mock_review.json"},
                {"role": "readiness_checklist", "path": "drafts/readiness_checklist.json"},
            ])
        self.assertEqual(delivery["readiness_summary"], expected)
        self.assertEqual(self.cli("status")["readiness_summary"], expected)
        text = self.render()
        self.assertIn(" | fatal | ", text)
        self.assertIn(" | major | ", text)
        self.assertIn(" | no | ", text)
        self.assertIn("Synthetic archive pending &#124; confirm availability.", text)
        self.assertEqual(text, self.render("--node", "R08"))
        self.approve()
        self.assertEqual(text, self.render("--node", "R08"))
        self.assertEqual(self.cli("status")["action"], "manuscript_review_complete_no_submission")


if __name__ == "__main__":
    unittest.main()
