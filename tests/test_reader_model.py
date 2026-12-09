"""Verify the reader model, writing-craft rules, check registry, and stage pointers (#57)."""

import importlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
CLI = SCRIPTS / "framework.py"
REFS = ROOT / "references"
sys.path.insert(0, str(SCRIPTS))
import planning_tasks

CHECK_ID_RE = re.compile(r"`(check:[a-z0-9_]+\.[a-z0-9_]+)`")


def resolve_implemented_check(spec):
    resolver = spec.get("resolver")
    if not isinstance(resolver, str) or ":" not in resolver:
        raise ValueError("implemented check requires module:callable resolver")
    mod_name, attr = resolver.split(":", 1)
    module = importlib.import_module(mod_name)
    target = getattr(module, attr, None)
    if not callable(target):
        raise ValueError(f"resolver target is not callable: {resolver}")
    return target


class ReaderModelAndCraftTest(unittest.TestCase):
    def run_cli(self, *args, cwd=None, code=0):
        proc = subprocess.run([sys.executable, "-B", str(CLI), *args],
                              cwd=cwd or ROOT, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        return json.loads(proc.stdout if code == 0 else proc.stderr)

    def test_plan_task_revise_xray_writing_and_figures_return_expected_principles(self):
        expected = {
            "xray": ["reader-model", "xray"],
            "revise": ["reader-model", "revision-passes", "compression-failure", "craft-counter-rules"],
            "writing": ["frontmatter", "exposition", "notation", "reader-model",
                        "craft-l3-paragraphs", "craft-l3-math", "craft-l3-argument",
                        "craft-l3-experiments", "craft-l3-sentences", "craft-counter-rules"],
            "figures": ["figures", "results", "craft-displays", "craft-counter-rules"],
        }
        with tempfile.TemporaryDirectory() as tmp:
            for task, ids in expected.items():
                with self.subTest(task=task):
                    packet = self.run_cli("plan-task", "--task", task, "--goal", f"Synthetic {task} goal", cwd=tmp)
                    self.assertEqual([item["id"] for item in packet["principles"]], ids)
                    for item in packet["principles"]:
                        self.assertTrue(item["text"].strip())
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_all_reference_principle_ids_are_unique_and_well_formed(self):
        md_files = sorted(REFS.glob("*.md"))
        by_id = planning_tasks.read_principles(md_files)
        self.assertIn("reader-model", by_id)
        self.assertIn("xray", by_id)
        self.assertIn("assembly", by_id)
        self.assertIn("revision-passes", by_id)
        self.assertIn("compression-failure", by_id)
        for legacy in ("frontmatter", "exposition", "figures", "notation", "rebuttal"):
            self.assertIn(legacy, by_id)

        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.md"
            bad.write_text("<!-- principle: dup -->\nA\n<!-- /principle -->\n"
                           "<!-- principle: dup -->\nB\n<!-- /principle -->\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                planning_tasks.read_principles([bad])
            malformed = Path(tmp) / "malformed.md"
            malformed.write_text("<!-- principle: unclosed -->\nA\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid"):
                planning_tasks.read_principles([malformed])

    def test_every_check_id_in_references_is_registered_and_implemented_ids_resolve(self):
        registry = json.loads((ROOT / "config" / "reader-checks.json").read_text(encoding="utf-8"))
        checks = registry["checks"]
        self.assertEqual(registry["version"], "1")
        self.assertTrue(checks)

        referenced = set()
        for path in sorted(REFS.glob("*.md")):
            referenced.update(CHECK_ID_RE.findall(path.read_text(encoding="utf-8")))
        self.assertTrue(referenced, "expected check IDs in references")
        missing = sorted(referenced - set(checks))
        self.assertEqual(missing, [], f"unregistered check IDs: {missing}")

        for cid, spec in checks.items():
            self.assertIn(spec["status"], {"planned", "implemented", "human"}, cid)
            self.assertTrue(spec.get("layer"), cid)
            self.assertTrue(spec.get("cost_quantity"), cid)
            if spec["status"] == "implemented":
                resolve_implemented_check(spec)

        # Verify resolver helper works for valid and invalid implemented entries
        self.assertIs(resolve_implemented_check({"resolver": "planning_tasks:packet"}), planning_tasks.packet)
        with self.assertRaises(ValueError):
            resolve_implemented_check({"resolver": "planning_tasks:does_not_exist"})

    def test_writing_craft_rules_record_derivation_default_exceptions_and_check(self):
        craft = (REFS / "writing-craft.md").read_text(encoding="utf-8")
        blocks = planning_tasks.read_principles([REFS / "writing-craft.md"])
        for pid, text in blocks.items():
            if pid == "craft-counter-rules":
                self.assertIn("Check:", text)
                self.assertIn("Default:", text)
                continue
            for marker in ("Derivation:", "Default:", "Exceptions:", "Check:"):
                self.assertIn(marker, text, f"{pid} missing {marker}")
        self.assertIn("Cowan, 2001", (REFS / "reader-model.md").read_text(encoding="utf-8"))
        self.assertIn("Gopen & Swan, 1990", (REFS / "reader-model.md").read_text(encoding="utf-8"))

    def test_stage_pointers_resolve_and_legacy_packet_budget_is_preserved(self):
        stages = json.loads((ROOT / "config" / "stages.json").read_text(encoding="utf-8"))
        blocks = planning_tasks.read_principles([REFS / "reader-model.md", REFS / "writing-craft.md"])
        expected_layers = {
            "R03": "exemplar",
            "R04": "L0",
            "R05": "L1",
            "R06": "L2",
            "R07": "L3",
            "R08": "all",
        }
        for stage, layer in expected_layers.items():
            guidance = stages[stage]["ladder_guidance"]
            self.assertEqual(guidance["layer"], layer)
            for pid in guidance["principles"]:
                self.assertIn(pid, blocks, f"{stage} references unknown principle {pid}")

        # Verify real workflow packets carry stage-scoped craft_guide on research_contract=1
        # and keep legacy work directories' packet contract unchanged.
        sys.path.insert(0, str(ROOT / "tests"))
        from test_framework import FrameworkCLI

        harness = FrameworkCLI("test_legacy_workflow_keeps_its_old_contract_without_rewriting_approvals")
        harness.setUp()
        try:
            for _ in range(2):
                harness.deliver()
                harness.approve()
            r03_pkt = harness.cli("packet")
            self.assertEqual(r03_pkt["task"]["craft_guide"]["layer"], "exemplar")
            self.assertEqual(r03_pkt["task"]["craft_guide"]["principles"], ["xray"])
            self.assertLess(r03_pkt["chars"], 8000)

            harness.deliver()
            harness.approve()
            r04_pkt = harness.cli("packet")
            self.assertEqual(r04_pkt["task"]["craft_guide"]["layer"], "L0")
            self.assertIn("craft-l0", r04_pkt["task"]["craft_guide"]["principles"])
            self.assertLess(r04_pkt["chars"], 8000)

            harness.deliver()
            harness.approve()
            r05_pkt = harness.cli("packet")
            self.assertEqual(r05_pkt["task"]["craft_guide"]["layer"], "L1")
            self.assertIn("craft-l1", r05_pkt["task"]["craft_guide"]["principles"])
            self.assertIn("writing-craft.md", r05_pkt["task"]["writing_standards"])
            self.assertIn("writing-and-review-standards.md", r05_pkt["task"]["writing_standards"])
            self.assertLess(r05_pkt["chars"], 8000)
        finally:
            harness.doCleanups()

        legacy_harness = FrameworkCLI("test_legacy_workflow_keeps_its_old_contract_without_rewriting_approvals")
        legacy_harness.setUp()
        try:
            legacy_state = legacy_harness.state()
            legacy_state.pop("research_contract", None)
            legacy_state.pop("value_contract", None)
            (legacy_harness.work / "workflow-state.json").write_text(
                json.dumps(legacy_state, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            for _ in range(2):
                legacy_harness.deliver()
                legacy_harness.approve()
            legacy_r03 = legacy_harness.cli("packet")
            self.assertNotIn("craft_guide", legacy_r03["task"])
            self.assertLess(legacy_r03["chars"], 8000)
        finally:
            legacy_harness.doCleanups()
