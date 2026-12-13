"""Verify domain-agnostic scientific rigor diagnostics across planning, packets, and revision (#111)."""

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


class RigorDiagnosticsStandaloneTest(unittest.TestCase):
    def run_cli(self, cwd, *args, code=0):
        proc = subprocess.run(
            [sys.executable, "-B", str(CLI), *map(str, args)],
            cwd=cwd, capture_output=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        return json.loads(proc.stdout if code == 0 else proc.stderr)

    def test_diagnose_task_returns_rigor_principles_steps_and_checklist_statelessly(self):
        with tempfile.TemporaryDirectory() as tmp:
            packet = self.run_cli(tmp, "plan-task", "--task", "diagnose", "--goal", "Stress-test synthetic claims")
            self.assertEqual((packet["scope"], packet["task"]), ("single_task", "diagnose"))
            self.assertEqual([p["id"] for p in packet["principles"]], ["rigor", "argument"])
            rigor_text = packet["principles"][0]["text"]
            for marker in ("跨接口桥接", "障碍与执行", "信息泄漏", "伪同构", "破坏性对照", "四把硬尺子"):
                self.assertIn(marker, rigor_text)
            self.assertEqual(len(packet["diagnose_steps"]), 3)
            self.assertEqual(len(packet["checklist"]), 6)
            for item in packet["checklist"]:
                self.assertIn("：", item)
                self.assertLessEqual(len(item), cc.MAX_LINE)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_diagnose_composes_with_contribution_and_domain_and_rejects_venue_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            scoped = self.run_cli(
                tmp, "plan-task", "--task", "diagnose", "--goal", "Check theory-experiment bridge",
                "--contribution", "theory", "--contribution", "empirical",
                "--domain", "physics-math", "--discover-skills",
            )
            self.assertEqual([p["id"] for p in scoped["principles"]],
                             ["rigor", "argument", "theory", "empirical", "physics-math"])
            self.assertIn("recommended_capabilities", scoped)
            err = self.run_cli(
                tmp, "plan-task", "--task", "diagnose", "--goal", "Invalid venue selector",
                "--venue-type", "soundness-first", code=2,
            )
            self.assertIn("--venue-type", err["error"])
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_review_task_and_audit_review_automatically_include_rigor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.tex").write_text(
                "\\documentclass{article}\n\\begin{document}\n"
                "\\section{Results}\nSynthetic claim checked on one finite case.\n\\end{document}\n",
                encoding="utf-8",
            )
            review_plan = self.run_cli(tmp, "plan-task", "--task", "review", "--goal", "Review synthetic draft")
            self.assertIn("rigor", [p["id"] for p in review_plan["principles"]])
            audit = self.run_cli(tmp, "audit", str(root), "--existing", "--review", "--entry", "main.tex")
            self.assertIn("rigor", [p["id"] for p in audit["review_brief"]["principles"]])

    def test_revise_draft_skeleton_pass_and_r08_checklist_include_rigor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.tex").write_text(
                "\\documentclass{article}\n\\begin{document}\n"
                "\\section{Results}\nSynthetic result paragraph.\n\\end{document}\n",
                encoding="utf-8",
            )
            report = revise_draft.run_revise_draft(root, "main.tex")
        skeleton = report["pass_checklists"]["skeleton"]
        self.assertIn("rigor", skeleton["principles"])
        self.assertTrue(any("跨接口桥接" in item for item in skeleton["items"]))
        r08 = cc.for_stage("R08")
        self.assertIn("rigor", r08["principles"])
        self.assertTrue(any("跨接口桥接" in item for item in r08["items"]))


class RigorPacketIntegrationTest(WorkflowFixtures, unittest.TestCase):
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

    def test_r02_and_r04_packets_automatically_surface_rigor_checklist(self):
        r02 = self.packet_at(1)
        self.assertIn("craft_checklist", r02)
        self.assertEqual(r02["craft_checklist"]["principles"], ["rigor"])
        self.assertTrue(any("跨接口桥接" in item for item in r02["craft_checklist"]["items"]))
        self.assertLessEqual(r02["chars"], r02["budget_chars"])

        self.work = self.root / "paper_r04"
        r04 = self.packet_at(3)
        self.assertIn("rigor", r04["craft_checklist"]["principles"])
        self.assertTrue(any("跨接口桥接" in item for item in r04["craft_checklist"]["items"]))
        self.assertLessEqual(r04["chars"], r04["budget_chars"])

    def test_legacy_v1_r02_packet_stays_unchanged(self):
        r02 = self.packet_at(1, "--legacy-v1")
        self.assertNotIn("craft_checklist", r02)


if __name__ == "__main__":
    unittest.main()
