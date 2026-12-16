"""Verify cognitive carrier allocation wiring across plan-task, review, packets, and revise-draft (#114)."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
SCRIPTS = ROOT / "scripts"
CLI = SCRIPTS / "framework.py"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(TESTS))

import craft_checklists as cc  # noqa: E402
import revise_draft  # noqa: E402
from workflow_fixtures import WorkflowFixtures  # noqa: E402


class CarrierAllocationEntryPointsTest(unittest.TestCase):
    def run_cli(self, cwd, *args, code=0):
        proc = subprocess.run(
            [sys.executable, "-B", str(CLI), *map(str, args)],
            cwd=cwd, capture_output=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        return json.loads(proc.stdout if code == 0 else proc.stderr)

    def test_plan_task_figures_returns_carrier_principle_and_complete_checklist_statelessly(self):
        with tempfile.TemporaryDirectory() as tmp:
            packet = self.run_cli(
                tmp, "plan-task", "--task", "figures",
                "--goal", "Decide prose, table, data figure, or schematic for synthetic results",
            )
            self.assertEqual([p["id"] for p in packet["principles"]],
                             ["figures", "results", "craft-carrier", "craft-displays", "craft-counter-rules"])
            checklist = packet["carrier_checklist"]
            self.assertEqual(len(checklist), 7)
            for item in checklist:
                self.assertLessEqual(len(item), cc.MAX_LINE)
                self.assertFalse(item.endswith("…"), item)
            joined = "\n".join(checklist)
            for marker in ("连贯文字", "数据图", "示意图", "表格", "展示公式", "唯一主载体", "一票否决"):
                self.assertIn(marker, joined)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_writing_review_and_audit_review_include_craft_carrier(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.tex").write_text(
                "\\documentclass{article}\n\\begin{document}\n"
                "\\section{Results}\nSynthetic values: 1.2, 2.3, 3.4, 4.5, 5.6.\n\\end{document}\n",
                encoding="utf-8",
            )
            writing = self.run_cli(tmp, "plan-task", "--task", "writing", "--goal", "Draft results section")
            self.assertIn("craft-carrier", [p["id"] for p in writing["principles"]])
            review = self.run_cli(tmp, "plan-task", "--task", "review", "--goal", "Review synthetic draft")
            self.assertIn("craft-carrier", [p["id"] for p in review["principles"]])
            audit = self.run_cli(tmp, "audit", str(root), "--existing", "--review", "--entry", "main.tex")
            self.assertIn("craft-carrier", [p["id"] for p in audit["review_brief"]["principles"]])

    def test_revise_draft_displays_pass_surfaces_complete_carrier_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.tex").write_text(
                "\\documentclass{article}\n\\begin{document}\n"
                "\\section{Results}\nSynthetic result paragraph.\n\\end{document}\n",
                encoding="utf-8",
            )
            report = revise_draft.run_revise_draft(root, "main.tex")
        displays = report["pass_checklists"]["displays"]
        self.assertIn("craft-carrier", displays["principles"])
        joined = "\n".join(displays["items"])
        for marker in ("连贯文字", "数据图", "示意图", "表格"):
            self.assertIn(marker, joined)
        self.assertLessEqual(len(displays["items"]), cc.load_config()["cap"])


class CarrierAllocationPacketTest(WorkflowFixtures, unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.work = self.root / "paper"

    def packet_at(self, rounds_before, *init_flags):
        self.cli("init", "--project-root", str(self.root), "--cadence", "strict", *init_flags)
        for _ in range(rounds_before):
            self.deliver()
            self.approve()
        self.cli("start")
        return self.cli("packet")

    def test_r05_and_r06_packets_surface_craft_carrier_within_budget(self):
        r05 = self.packet_at(4)
        self.assertIn("craft-carrier", r05["task"]["craft_guide"]["principles"])
        self.assertIn("craft-carrier", r05["craft_checklist"]["principles"])
        self.assertTrue(any("连贯文字" in line for line in r05["craft_checklist"]["items"]))
        self.assertLessEqual(r05["chars"], r05["budget_chars"])

        self.work = self.root / "paper_r06"
        self.cli("init", "--project-root", str(self.root), "--cadence", "strict")
        for _ in range(5):
            self.deliver()
            self.approve()
        started = self.cli("start", "--prepare")
        self.assertIn("packet", started)
        r06 = started["packet"]
        self.assertEqual(r06["budget_chars"], 10000)
        self.assertNotIn("ladder_guidance", r06["task"])
        self.assertIn("craft-carrier", r06["task"]["craft_guide"]["principles"])
        self.assertIn("craft-carrier", r06["craft_checklist"]["principles"])
        joined = "\n".join(r06["craft_checklist"]["items"])
        for marker in ("连贯文字", "数据图", "示意图"):
            self.assertIn(marker, joined)
        self.assertLessEqual(r06["chars"], r06["budget_chars"])

    def test_legacy_v1_r05_and_r06_packets_omit_craft_checklist(self):
        r05 = self.packet_at(4, "--legacy-v1")
        self.assertNotIn("craft_checklist", r05)


if __name__ == "__main__":
    unittest.main()
