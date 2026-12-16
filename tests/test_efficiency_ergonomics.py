"""Verify --compact context savings and revise-draft plan-mode ergonomics (#120)."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TESTS = Path(__file__).resolve().parent
CLI = TESTS.parent / "scripts" / "framework.py"

FLAWED_DRAFT = (
    "\\documentclass{article}\n"
    "\\title{Synthetic Memory Bounds}\n"
    "\\begin{document}\n"
    "\\begin{abstract}In recent years, bounds have attracted great attention. We prove universal optimality.\\end{abstract}\n"
    "\\section{Results}\n"
    "Figure~\\ref{fig:missing} shows accuracy across five runs: 81.2\\%, 82.4\\%, 83.1\\%, 84.0\\%, 85.2\\%.\n"
    "This proves our method always wins and might possibly suggest general dominance.\n"
    "\\begin{table}[t]\\caption{Tiny table.}\\begin{tabular}{cc}A & B\\\\ 1.0 & 2.0\\\\\\end{tabular}\\end{table}\n"
    "\\end{document}\n"
)


class CompactAndReviseErgonomicsTest(unittest.TestCase):
    def run_cli(self, cwd, *args, code=0):
        proc = subprocess.run(
            [sys.executable, "-B", str(CLI), *map(str, args)],
            cwd=cwd, capture_output=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        text = proc.stdout if code == 0 else proc.stderr
        return json.loads(text), len(text)

    def test_plan_task_compact_cuts_heavy_tasks_while_preserving_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            for task in ("writing", "review", "figures"):
                with self.subTest(task=task):
                    full, full_len = self.run_cli(tmp, "plan-task", "--task", task, "--goal", "Synthetic compact check")
                    compact, compact_len = self.run_cli(
                        tmp, "plan-task", "--task", task, "--goal", "Synthetic compact check", "--compact",
                    )
                    self.assertTrue(compact["compact"])
                    self.assertEqual([p["id"] for p in compact["principles"]], [p["id"] for p in full["principles"]])
                    self.assertTrue(all(p["text"].strip() for p in compact["principles"]))
                    self.assertLessEqual(compact_len, int(full_len * 0.55),
                                         f"{task}: {compact_len} not <= 55% of {full_len}")
                    if task == "figures":
                        self.assertEqual(compact["carrier_checklist"], full["carrier_checklist"])
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_audit_review_compact_shrinks_payload_and_keeps_all_findings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.tex").write_text(FLAWED_DRAFT, encoding="utf-8")
            full, full_len = self.run_cli(
                tmp, "audit", str(root), "--existing", "--review", "--entry", "main.tex",
            )
            compact, compact_len = self.run_cli(
                tmp, "audit", str(root), "--existing", "--review", "--entry", "main.tex", "--compact",
            )
            self.assertTrue(compact["compact"])
            self.assertLessEqual(compact_len, int(full_len * 0.60), f"{compact_len} vs {full_len}")
            self.assertEqual(compact["hygiene"], full["hygiene"])
            self.assertEqual(compact["ladder"]["findings"], full["ladder"]["findings"])
            self.assertEqual(compact["wording"]["findings"], full["wording"]["findings"])
            self.assertEqual(
                [p["id"] for p in compact["review_brief"]["principles"]],
                [p["id"] for p in full["review_brief"]["principles"]],
            )
            err, _ = self.run_cli(
                tmp, "audit", str(root), "--existing", "--hygiene", "--entry", "main.tex", "--compact", code=2,
            )
            self.assertIn("--review", err["error"])

    def test_revise_draft_plan_mode_exits_zero_drops_duplicate_and_supports_compact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.tex").write_text(FLAWED_DRAFT, encoding="utf-8")
            plan, plan_len = self.run_cli(tmp, "revise-draft", str(root), "--entry", "main.tex", code=0)
            self.assertEqual(plan["mode"], "plan_four_passes")
            self.assertTrue(plan["ok"])
            self.assertFalse(plan["selfcheck_passed"])
            self.assertNotIn("final_selfcheck", plan)
            self.assertIn("ladder", plan)
            self.assertIn("initial_selfcheck", plan)

            compact, compact_len = self.run_cli(
                tmp, "revise-draft", str(root), "--entry", "main.tex", "--compact", code=0,
            )
            self.assertTrue(compact["compact"])
            self.assertTrue(compact["ok"])
            self.assertFalse(compact["selfcheck_passed"])
            self.assertNotIn("ladder", compact)
            self.assertNotIn("initial_selfcheck", compact)
            self.assertIn("ladder_summary", compact)
            self.assertIn("selfcheck_summary", compact)
            self.assertEqual(compact["repair_plan"], plan["repair_plan"])
            self.assertEqual(compact["pass_checklists"], plan["pass_checklists"])
            self.assertLessEqual(compact_len, int(plan_len * 0.50), f"{compact_len} vs {plan_len}")


if __name__ == "__main__":
    unittest.main()
