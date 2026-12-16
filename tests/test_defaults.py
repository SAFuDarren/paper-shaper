"""New work directories start on the reader-centred contract and compact cadence (#80)."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "framework.py"


class InitDefaultsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.project = self.base / "project"
        self.project.mkdir()

    def run_cli(self, *args, ok=True):
        proc = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                              text=True, encoding="utf-8", capture_output=True)
        data = json.loads(proc.stdout if proc.stdout.strip() else proc.stderr)
        self.assertEqual(proc.returncode == 0, ok, data)
        return data

    def state(self, work):
        return json.loads((work / "workflow-state.json").read_text(encoding="utf-8"))

    def init(self, name, *flags, ok=True):
        work = self.base / name
        return work, self.run_cli("init", work, "--project-root", self.project, *flags, ok=ok)

    def test_default_records_ladder_contract_and_compact_cadence(self):
        work, out = self.init("default")
        state = self.state(work)
        self.assertEqual((state.get("ladder_contract"), state.get("selfcheck_contract"), state.get("cadence")),
                         ("2", "2", "compact"))
        self.assertEqual(state.get("craft_contract"), "2")
        self.assertEqual((out["ladder_contract"], out["cadence"]), ("2", "compact"))

    def test_legacy_flag_restores_the_previous_default_state(self):
        work, _ = self.init("legacy", "--legacy-v1")
        state = self.state(work)
        for key in ("ladder_contract", "selfcheck_contract", "cadence", "craft_contract"):
            self.assertNotIn(key, state)
        strict, _ = self.init("strict", "--cadence", "strict")
        state = self.state(strict)
        self.assertEqual((state.get("ladder_contract"), state.get("cadence")), ("2", None))
        both, _ = self.init("both", "--legacy-v1", "--cadence", "compact")
        self.assertEqual(self.state(both).get("cadence"), "compact")
        self.assertNotIn("ladder_contract", self.state(both))
        _, failed = self.init("contradiction", "--legacy-v1", "--ladder-v2", ok=False)
        self.assertIn("contradict", failed["error"])
        alias, _ = self.init("alias", "--ladder-v2")
        self.assertEqual(self.state(alias)["ladder_contract"], "2")

    def test_recorded_state_without_cadence_stays_strict(self):
        work, _ = self.init("old", "--legacy-v1")
        self.assertEqual(self.run_cli("status", work)["current"], "R01")
        self.assertNotIn("cadence", self.state(work))

    def test_seed_note_reaches_the_first_packet(self):
        note = self.project / "notes" / "agreed.md"
        note.parent.mkdir()
        note.write_text("Agreed focus: synthetic bound only.\nOut of scope: synthetic extension.\n", encoding="utf-8")
        work, out = self.init("seeded", "--seed", "notes/agreed.md")
        self.assertEqual(out["seed"], "notes/agreed.md")
        self.run_cli("start", work)
        packet = self.run_cli("packet", work)
        seed = next(m for m in packet["materials"] if m["id"] == "seed")
        self.assertIn("Agreed focus: synthetic bound only.", seed["content"])
        outside = self.base / "outside.md"
        outside.write_text("Synthetic.\n", encoding="utf-8")
        _, failed = self.init("outside", "--seed", outside, ok=False)
        self.assertIn("inside the project root", failed["error"])
        _, missing = self.init("missing", "--seed", "notes/absent.md", ok=False)
        self.assertIn("existing file", missing["error"])


class HelpTiersTest(unittest.TestCase):
    def run_help(self, *args):
        proc = subprocess.run([sys.executable, str(SCRIPT), "help", *args],
                              text=True, encoding="utf-8", capture_output=True, check=True)
        return json.loads(proc.stdout)

    def test_help_shows_core_commands_and_advanced_lists_everything(self):
        core = self.run_help()
        self.assertEqual(set(core["core_commands"]), {"plan-task", "init", "status", "start", "submit", "review",
                                                      "authorize", "revise-draft", "audit", "first-draft"})
        self.assertNotIn("relocate", json.dumps(core))
        advanced = self.run_help("--advanced")
        for command in ("relocate", "retire-input", "detach", "bind", "discover", "selfcheck", "plan-task", "first-draft"):
            self.assertIn(command, advanced["commands"])


if __name__ == "__main__":
    unittest.main()
