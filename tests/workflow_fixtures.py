"""Shared synthetic workflow fixtures for CLI tests (#82).

WorkflowFixtures supplies the CLI driver and synthetic deliveries for every stage. Test classes mix it in;
WorkflowHarness is a ready-made instance for tests that drive a legacy-contract workflow inside another test.
Fixture approvals are fictional and labelled as such.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/framework.py"
sys.path.insert(0, str(SCRIPT.parent))
import research_map  # noqa: E402

QUOTE = "Synthetic approval fixture. This is not actual user authorization."


class WorkflowFixtures:
    """Mixin: CLI driver plus synthetic deliveries. setUp creates a legacy-contract work directory."""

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

    def render(self, *args):
        run = subprocess.run([sys.executable, str(SCRIPT), "render", str(self.work), *args],
                             text=True, encoding="utf-8", capture_output=True, check=True)
        return run.stdout


class WorkflowHarness(WorkflowFixtures, unittest.TestCase):
    """A standalone fixture instance; call setUp() and doCleanups() around its use."""

    def runTest(self):  # pragma: no cover - not a test; required to instantiate a TestCase
        pass
