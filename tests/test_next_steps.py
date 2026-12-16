"""Every workflow response carries runnable next commands (#76)."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "framework.py"
sys.path.insert(0, str(SCRIPT.parent))
import next_steps  # noqa: E402

FIXTURE_REF = "test-fixture-only"
FIXTURE_QUOTE = "Synthetic fixture approval for automated tests only."


class NextStepsUnitTest(unittest.TestCase):
    def actions(self, route):
        return [s["command"][2] for s in next_steps.for_route("/w", route)]

    def test_each_route_action_maps_to_runnable_commands(self):
        cases = {
            ("work_current_node", "not_started"): ["start"],
            ("work_current_node", "stale"): ["start"],
            ("work_current_node", "working"): ["start"],
            ("wait_for_human_review", "awaiting_review"): ["render", "review", "review"],
            ("needs_explicit_unit_writing_authority", "not_started"): ["authorize"],
            ("needs_author_value_focus", None): ["reopen"],
            ("reopen_recommended", "working"): ["reopen"],
            ("planning_complete_stop", None): ["authorize"],
        }
        for (action, status), expected in cases.items():
            route = {"record_check": "PASS", "action": action, "status": status, "current": "R01",
                     "delivery_id": "d" * 64, "reopen_stage": "R04"}
            self.assertEqual(self.actions(route), expected, action)
        self.assertEqual(self.actions({"record_check": "PASS", "action": "manuscript_review_complete_no_submission"}), [])
        self.assertEqual(self.actions({"record_check": "FAIL", "errors": ["x"]}), ["doctor"])

    def test_placeholders_are_only_author_or_agent_supplied_values(self):
        route = {"record_check": "PASS", "action": "wait_for_human_review", "status": "awaiting_review",
                 "current": "R02", "delivery_id": "a" * 64,
                 "choices": [{"id": "value_focus", "options": [{"id": "A"}]}]}
        steps = next_steps.for_route("/w", route)
        approve = steps[1]
        self.assertIn("a" * 64, approve["command"])
        self.assertEqual(set(approve["placeholders"]),
                         {next_steps.MESSAGE_REF, next_steps.QUOTE, next_steps.FOCUS})
        for s in steps:
            self.assertEqual(s["command"][:2], [sys.executable, str(SCRIPT)])
            self.assertTrue(all(p in s["command"] for p in s["placeholders"]))

    def test_single_option_choices_need_no_selection_file(self):
        route = {"record_check": "PASS", "action": "wait_for_human_review", "status": "awaiting_review",
                 "current": "R01", "delivery_id": "b" * 64, "choices": [{"id": "goal", "options": [{"id": "A"}]}]}
        command = next_steps.for_route("/w", route)[1]["command"]
        self.assertNotIn("--select", command)
        self.assertNotIn("--focus", command)

    def test_validation_steps(self):
        self.assertEqual(next_steps.for_validation("/w", {"ready_to_submit": True})[0]["command"][2], "submit")
        self.assertEqual(next_steps.for_validation("/w", {"ready_to_submit": False})[0]["command"][2], "validate")


class FollowNextStepsTest(unittest.TestCase):
    """An agent that only follows next_steps reaches and records the first author review."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name).resolve()
        self.project = base / "project"
        self.project.mkdir()
        (self.project / "notes.md").write_text("Synthetic notes only.\n", encoding="utf-8")
        self.work = base / "work"

    def run_step(self, argv):
        proc = subprocess.run(argv, text=True, encoding="utf-8", capture_output=True)
        data = json.loads(proc.stdout if proc.stdout.strip() else proc.stderr)
        self.assertEqual(proc.returncode, 0, data)
        return data

    def fill(self, s, values):
        return [values.get(arg, arg) for arg in s["command"]]

    def test_default_compact_cadence_continues_inside_the_first_checkpoint(self):
        out = self.run_step([sys.executable, str(SCRIPT), "init", str(self.work),
                             "--project-root", str(self.project)])
        self.assertEqual(out["cadence"], "compact")
        self.assertEqual(out["ladder_contract"], "2")
        out = self.run_step(out["next_steps"][0]["command"])
        self.assertIn("packet", out)
        self.assertEqual(out["packet"]["node"], "R01")
        self.assertEqual(out["packet"]["budget_chars"], 8000)
        reprepared = self.run_step([sys.executable, str(SCRIPT), "start", str(self.work), "--prepare"])
        self.assertTrue(reprepared["already_started"])
        self.assertEqual(reprepared["packet"]["node"], "R01")
        prepared = out["prepare"]
        (self.work / "drafts/R01/goal_brief.md").write_text("Synthetic goal brief only.\n", encoding="utf-8")
        result = self.work / prepared["result"]
        data = json.loads(result.read_text(encoding="utf-8"))
        data.update(summary="Synthetic goal brief", self_check={"performed": True, "summary": "Synthetic check"},
                    choices=[{"id": "goal", "prompt": "Synthetic goal", "options": [{"id": "A", "label": "Synthetic A"}]}])
        result.write_text(json.dumps(data), encoding="utf-8")
        submitted = self.run_step(out["next_steps"][1]["command"])
        self.assertEqual(submitted["next_steps"][0]["command"][2:], ["start", str(self.work), "--prepare"])
        self.assertEqual(self.run_step([sys.executable, str(SCRIPT), "status", str(self.work)])["current"], "R02")

    def test_follow_first_step_to_recorded_review(self):
        out = self.run_step([sys.executable, str(SCRIPT), "init", str(self.work),
                             "--project-root", str(self.project), "--cadence", "strict"])
        self.assertEqual(out["next_steps"][0]["command"][2], "start")
        out = self.run_step(out["next_steps"][0]["command"])
        self.assertIn("packet", out)
        self.assertEqual(out["packet"]["node"], "R01")
        self.assertEqual(out["packet"]["budget_chars"], 8000)
        reprepared = self.run_step([sys.executable, str(SCRIPT), "start", str(self.work), "--prepare"])
        self.assertTrue(reprepared["already_started"])
        self.assertEqual(reprepared["packet"]["node"], "R01")
        prepared = out["prepare"]
        self.assertEqual(prepared["result"], "drafts/R01/result.json")
        self.assertEqual([s["command"][2] for s in out["next_steps"]], ["validate", "submit"])
        self.assertEqual(out["next_steps"][0]["placeholders"], [])

        brief = next(i for i in prepared["to_fill"] if i["role"] == "goal_brief")
        (self.work / brief["path"]).write_text("Synthetic goal brief only.\n", encoding="utf-8")
        result = self.work / prepared["result"]
        data = json.loads(result.read_text(encoding="utf-8"))
        data.update(summary="Synthetic goal brief",
                    choices=[{"id": "goal", "prompt": "Synthetic goal",
                              "options": [{"id": "A", "label": "Synthetic A"}]}],
                    self_check={"performed": True, "summary": "Synthetic check"})
        result.write_text(json.dumps(data), encoding="utf-8")
        values = {next_steps.MESSAGE_REF: FIXTURE_REF, next_steps.QUOTE: FIXTURE_QUOTE}

        validate = self.run_step(self.fill(out["next_steps"][0], values))
        self.assertTrue(validate["ready_to_submit"], validate)
        self.assertEqual(validate["next_steps"][0]["command"][2], "submit")
        submitted = self.run_step(self.fill(validate["next_steps"][0], values))
        self.assertEqual([s["command"][2] for s in submitted["next_steps"]], ["render", "review", "review"])

        status = self.run_step([sys.executable, str(SCRIPT), "status", str(self.work)])
        approve = status["next_steps"][1]
        self.assertEqual(approve["placeholders"], [next_steps.MESSAGE_REF, next_steps.QUOTE])
        reviewed = self.run_step(self.fill(approve, values))
        self.assertEqual(reviewed["approved"], "R01")
        self.assertEqual(reviewed["next_steps"][0]["command"][2], "start")


if __name__ == "__main__":
    unittest.main()
