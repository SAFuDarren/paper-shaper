"""Exercise scoped planning, synthetic shaping cases and the offline runner."""

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

from synthetic_shaping import CASES, cli_args

CLI = TESTS.parent / "scripts" / "framework.py"


class ShapingPlanningTest(unittest.TestCase):
    def run_cli(self, cwd, *args):
        return subprocess.run([sys.executable, "-B", str(CLI), *args], cwd=cwd,
                              capture_output=True, encoding="utf-8", timeout=30)

    def plan(self, cwd, *args):
        result = self.run_cli(cwd, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout), len(result.stdout)

    def test_venue_archetypes_are_opt_in_and_keep_ladder_and_editor_pitch(self):
        archetypes = {
            "multidisciplinary-flagship": "跨领域",
            "flagship-letter": "决定性图或证明",
            "archival-disciplinary": "失败区间",
            "premier-conference": "消融",
            "soundness-first": "方法有效性",
            "review-perspective-benchmark": "污染测试集",
        }
        with tempfile.TemporaryDirectory() as directory:
            args = ("plan-task", "--task", "venue", "--goal", "Synthetic submission strategy")
            default, _ = self.plan(directory, *args)
            self.assertEqual([item["id"] for item in default["principles"]], ["venue"])
            self.assertNotIn("venue_types", default)
            self.assertIn("低成本转投", default["principles"][0]["text"])
            self.assertIn("编辑初筛短说明", default["principles"][0]["text"])
            for archetype, marker in archetypes.items():
                with self.subTest(archetype=archetype):
                    chosen, _ = self.plan(directory, *args, "--venue-type", archetype)
                    self.assertEqual(chosen["venue_types"], [archetype])
                    self.assertEqual([item["id"] for item in chosen["principles"]], ["venue", archetype])
                    self.assertIn(marker, chosen["principles"][-1]["text"])
                    self.assertIn("https://", chosen["principles"][-1]["text"])
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_scoped_venue_evidence_distinguishes_provisional_candidates(self):
        scope = {"venue": "Synthetic Methods", "year": "2026", "track": "general", "submission_type": "article"}
        sources = [
            {"id": kind, "kind": kind, "status": "current", "scope": scope,
             "url": "https://example.org/" + kind, "checked_on": "2026-01-01",
             "applicability": "Applies to this synthetic article type."}
            for kind in ("official", "exemplar")
        ]
        record = {"version": "1", "as_of": "2026-01-02",
                  "profiles": [{"id": "candidate", "scope": scope, "sources": sources}]}
        with tempfile.TemporaryDirectory() as directory:
            args = ("plan-task", "--task", "venue", "--goal", "Compare synthetic venues")
            plan, _ = self.plan(directory, *args)
            evidence = plan["venue_evidence"]
            self.assertEqual(evidence["required_source_kinds"], ["official", "exemplar"])
            self.assertEqual(evidence["profiles"], [])
            template, = evidence["template"]["profiles"]
            self.assertEqual(set(template["scope"]), set(scope))
            self.assertEqual([row["kind"] for row in template["sources"]], ["official", "exemplar"])
            path = Path(directory) / "sources.json"
            evidence_args = (*args, "--venue-evidence", str(path))
            for state, expected in (("current", "documented"), ("unavailable", "provisional"),
                                    ("conflicting", "provisional")):
                with self.subTest(state=state):
                    sources[1]["status"] = state
                    path.write_text(json.dumps(record), encoding="utf-8")
                    plan, _ = self.plan(directory, *evidence_args)
                    profile, = plan["venue_evidence"]["profiles"]
                    self.assertEqual(profile["status"], expected)
                    self.assertEqual(profile["missing_source_kinds"], [] if state == "current" else ["exemplar"])
            sources[0]["scope"] = {**scope, "submission_type": "letter"}
            path.write_text(json.dumps(record), encoding="utf-8")
            invalid = self.run_cli(directory, *evidence_args)
            self.assertEqual(invalid.returncode, 2)
            self.assertIn("must match the reviewed scope", json.loads(invalid.stderr)["error"])

    def test_domain_lenses_combine_independently_of_contribution(self):
        lenses = {
            "physics-math": "有限规模外推",
            "cs-ai-systems": "预算不等",
            "bio-med": "伪重复",
            "chem-materials-eng": "批次可重复性",
            "social-econ": "选择偏差",
        }
        with tempfile.TemporaryDirectory() as directory:
            args = ("plan-task", "--task", "strengthening", "--goal", "Synthetic comparison",
                    "--contribution", "empirical")
            for domain, marker in lenses.items():
                with self.subTest(domain=domain):
                    packet, _ = self.plan(directory, *args, "--domain", domain)
                    self.assertEqual(packet["domains"], [domain])
                    self.assertEqual(packet["contributions"], ["empirical"])
                    self.assertEqual([item["id"] for item in packet["principles"]],
                                     ["strengthening", "empirical", domain])
                    self.assertIn(marker, packet["principles"][-1]["text"])
            combined, _ = self.plan(directory, *args, "--domain", "social-econ", "--domain", "bio-med",
                                    "--domain", "social-econ")
            self.assertEqual(combined["domains"], ["social-econ", "bio-med"])
            self.assertEqual([item["id"] for item in combined["principles"]],
                             ["strengthening", "empirical", "social-econ", "bio-med"])
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_invalid_and_out_of_scope_selectors_fail_with_json(self):
        with tempfile.TemporaryDirectory() as directory:
            for task, option, value, expected in (
                ("strengthening", "--domain", "unknown", "unknown --domain"),
                ("venue", "--venue-type", "unknown", "unknown --venue-type"),
                ("rebuttal", "--venue-type", "soundness-first", "available for: venue, shaping, writing, figures, review, revise"),
            ):
                with self.subTest(task=task, option=option):
                    result = self.run_cli(directory, "plan-task", "--task", task, "--goal", "Synthetic goal",
                                          option, value)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertIn(expected, json.loads(result.stderr)["error"])
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_single_task_packets_include_only_the_relevant_new_rubric(self):
        cases = (
            ("contribution", "contribution", ("承重证据", "并入同稿")),
            ("results", "results", ("合并或拆分", "删移测试")),
            ("narrative", "narrative", ("挑战共识", "瓶颈到机制", "统一解释", "揭示缺陷", "前三分钟")),
            ("strengthening", "strengthening", ("基础补强", "升档补强", "停止规则")),
        )
        with tempfile.TemporaryDirectory() as directory:
            for task, key, markers in cases:
                with self.subTest(task=task):
                    plan, length = self.plan(directory, "plan-task", "--task", task, "--goal", "Synthetic goal")
                    self.assertEqual(plan["scope"], "single_task")
                    self.assertLess(length, 1400)
                    ids = ["argument", key] if task in {"results", "narrative"} else [key]
                    self.assertEqual([item["id"] for item in plan["principles"]], ids)
                    for marker in markers:
                        self.assertIn(marker, plan["principles"][-1]["text"])

    def test_three_synthetic_cases_route_ordered_shaping_and_stay_compact(self):
        order = ["results", "strengthening", "narrative", "venue"]
        with tempfile.TemporaryDirectory() as directory:
            for case in CASES:
                with self.subTest(case=case["id"]):
                    plan, length = self.plan(directory, *cli_args(case), "--compact")
                    full, _ = self.plan(directory, *cli_args(case))
                    self.assertEqual(plan["scope"], "stateless_shaping")
                    for group, markers in (
                        ("focus", ("让最近工作先赢一次", "重算关键例子")),
                        ("story", ("只串读标题", "明示且可理解的预告", "复核能找到它")),
                    ):
                        for marker in markers:
                            self.assertIn(marker, plan["editorial_checks"][group])
                            self.assertIn(marker, full["editorial_checks"][group])
                    self.assertEqual(set(plan["editorial_checks"]), {"focus", "story"})
                    self.assertTrue(all(plan["editorial_checks"].values()))
                    self.assertEqual(plan["goal"], case["goal"])
                    self.assertEqual(plan["domains"], list(case["domains"]))
                    self.assertEqual(plan["contributions"], list(case["contributions"]))
                    self.assertEqual(plan["venue_types"], list(case["venue_types"]))
                    self.assertEqual([item["id"] for item in plan["principles"]],
                                     order + list(case["contributions"] + case["domains"] + case["venue_types"]))
                    steps = plan["shaping_steps"]
                    self.assertEqual([step["id"] for step in steps], order)
                    self.assertEqual(steps[0]["roles"], ["central_claim", "load_bearing", "defensive", "side"])
                    self.assertIn("minimum_check_or_narrowing", steps[1]["baseline_blockers"])
                    self.assertIn("submit_now_fallback", steps[1]["tier_upgrade_investments"])
                    self.assertEqual(steps[2]["candidate_count"], 2)
                    self.assertIn("limitations", steps[2]["fields"])
                    self.assertEqual(steps[3]["ladder"], ["reach", "primary", "fallback"])
                    self.assertEqual(steps[3]["decision_owner"], "author")
                    self.assertLessEqual(length, 5500)
                    self.assertLessEqual(len(json.dumps(full, ensure_ascii=False, indent=2)), 6200)

                    focused = {**case, "contributions": case["contributions"][:1],
                               "venue_types": case["venue_types"][:1]}
                    _, focused_length = self.plan(directory, *cli_args(focused), "--compact")
                    self.assertLessEqual(focused_length, 5000)
                    _, focused_full_length = self.plan(directory, *cli_args(focused))
                    self.assertLessEqual(focused_full_length, 5700)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_mock_runner_exercises_paired_bare_and_guided_shaping_contract_under_cp1252(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = root / "shaping mock.py"
            runner.write_text(
                "import json\n"
                "import sys\n"
                "data = sys.stdin.buffer.read().decode('utf-8')\n"
                "payload = json.loads(data.split('\\n\\n', 1)[1])\n"
                "assert 'rubric' not in payload\n"
                "if payload.get('scope') == 'stateless_shaping':\n"
                "    steps = [step['id'] for step in payload['shaping_steps']]\n"
                "    arm = 'guided'\n"
                "else:\n"
                "    assert 'principles' not in payload and 'shaping_steps' not in payload\n"
                "    steps = list(payload['required_steps'])\n"
                "    arm = 'bare'\n"
                "if payload['domains'] == ['bio-med'] and arm == 'guided':\n"
                "    steps.reverse()\n"
                "sys.stdout.buffer.write(json.dumps({'steps': [{'id': step, 'arm': arm} for step in steps]}).encode('utf-8'))\n",
                encoding="utf-8",
            )
            output = root / "report.json"
            result = subprocess.run(
                [sys.executable, "-B", str(TESTS / "benchmark_llm_review.py"), "--suite", "shaping",
                 "--runner-cmd", shlex.join([sys.executable, str(runner)]), "--out", str(output)],
                capture_output=True, encoding="utf-8", timeout=60,
                env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual((report["runner"], report["suite"]), ("custom", "shaping"))
            expected_pairs = [(case["id"], arm) for case in CASES for arm in ("bare", "guided")]
            self.assertEqual([(t["case"], t["arm"]) for t in report["trials"]], expected_pairs)
            case_by_id = {c["id"]: c for c in CASES}
            for trial in report["trials"]:
                self.assertEqual(trial["rubric"], case_by_id[trial["case"]]["rubric"])
                self.assertEqual(trial["preparation_cli_calls"], 1 if trial["arm"] == "guided" else 0)
                if trial["case"] == "observational_association" and trial["arm"] == "guided":
                    self.assertIn("four shaping sections in order", trial["parse_error"])
                else:
                    self.assertIsNone(trial["parse_error"])
                    self.assertEqual([step["id"] for step in trial["decision"]["steps"]],
                                     ["results", "strengthening", "narrative", "venue"])
