"""Verify stateless skill discovery, task routing pointers, and discovery-assisted binding."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "scripts" / "framework.py"


class SkillSynergyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.skills = self.base / "installed_skills"
        self.skills.mkdir()
        for name in ("nature-academic-search", "nature-response", "nature-statistics", "nature-data", "nature-figure"):
            d = self.skills / name
            d.mkdir()
            (d / "SKILL.md").write_text(f"# {name}\nSynthetic skill marker.\n", encoding="utf-8")

    def run_cli(self, *args, cwd=None, code=0):
        env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home),
               "CODEX_HOME": str(self.home / ".codex")}
        proc = subprocess.run([sys.executable, "-B", str(CLI), *args],
                              cwd=cwd or self.base, capture_output=True, encoding="utf-8",
                              env=env, timeout=30)
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        return json.loads(proc.stdout if code == 0 else proc.stderr)

    def test_stateless_discover_lists_expanded_capabilities_without_work_dir(self):
        scratch = self.base / "empty"
        scratch.mkdir()
        data = self.run_cli("discover", "--stateless", "--root", str(self.skills), cwd=scratch)
        self.assertEqual(data["mode"], "stateless")
        self.assertFalse(data["executed"])
        by_cap = {row["capability"]: row for row in data["capabilities"]}
        for expected in ("rebuttal-drafting", "statistics-review", "data-availability", "scientific-figure"):
            self.assertIn(expected, by_cap)
        rebuttal = {c["name"]: c for c in by_cap["rebuttal-drafting"]["candidates"]}
        self.assertTrue(rebuttal["nature-response"]["available"])
        self.assertEqual(list(scratch.iterdir()), [])
        err = self.run_cli("discover", code=2)
        self.assertIn("--stateless", err["error"])

    def test_plan_task_discover_skills_attaches_lightweight_pointers_only(self):
        plain = self.run_cli("plan-task", "--task", "shaping", "--goal", "Synthetic shaping goal")
        self.assertNotIn("recommended_capabilities", plain)

        routed = self.run_cli(
            "plan-task", "--task", "shaping", "--goal", "Synthetic shaping goal",
            "--discover-skills", "--skill-root", str(self.skills),
        )
        self.assertIn("recommended_capabilities", routed)
        self.assertIn("never loaded", routed["skill_routing_note"])
        self.assertNotIn("Synthetic skill marker", json.dumps(routed))
        by_cap = {row["capability"]: row["matched"] for row in routed["recommended_capabilities"]}
        self.assertEqual([m["name"] for m in by_cap["literature-search"]], ["nature-academic-search"])
        self.assertEqual([m["name"] for m in by_cap["statistics-review"]], ["nature-statistics"])
        self.assertEqual([m["name"] for m in by_cap["scientific-figure"]], ["nature-figure"])

        reb = self.run_cli(
            "plan-task", "--task", "rebuttal", "--goal", "Address reviewer comments",
            "--discover-skills", "--skill-root", str(self.skills),
        )
        reb_caps = {row["capability"]: row["matched"] for row in reb["recommended_capabilities"]}
        self.assertEqual([m["name"] for m in reb_caps["rebuttal-drafting"]], ["nature-response"])

    def test_figures_route_to_the_installed_workflow_when_available(self):
        workflow = self.skills / "scientific-figure-workflow"
        workflow.mkdir()
        (workflow / "SKILL.md").write_text("# Scientific figure workflow", encoding="utf-8")

        plan = self.run_cli("plan-task", "--task", "figures", "--goal", "Plot a synthetic comparison",
                            "--discover-skills", "--skill-root", str(self.skills))
        by_cap = {row["capability"]: row["matched"] for row in plan["recommended_capabilities"]}
        self.assertEqual([m["name"] for m in by_cap["scientific-figure"]],
                         ["scientific-figure-workflow", "nature-figure"])

    def test_bind_from_discovered_resolves_unique_skill_and_rejects_ambiguity(self):
        proj = self.base / "proj"
        proj.mkdir()
        work = self.base / "work"
        self.run_cli("init", str(work), "--project-root", str(proj))

        bound = self.run_cli(
            "bind", str(work), "--capability", "rebuttal-drafting", "--stage", "R08",
            "--from-discovered", "nature-response", "--root", str(self.skills),
        )
        self.assertEqual(bound["bound"], "rebuttal-drafting")
        self.assertEqual(Path(bound["entry"]).resolve(), (self.skills / "nature-response" / "SKILL.md").resolve())

        missing = self.run_cli(
            "bind", str(work), "--capability", "statistics-review", "--stage", "R08",
            "--from-discovered", "nonexistent-skill", "--root", str(self.skills), code=2,
        )
        self.assertIn("not found", missing["error"])

        both = self.run_cli(
            "bind", str(work), "--capability", "statistics-review", "--stage", "R08",
            "--entry", str(self.skills / "nature-statistics" / "SKILL.md"),
            "--from-discovered", "nature-statistics", "--root", str(self.skills), code=2,
        )
        self.assertIn("exactly one", both["error"])

        dup_root = self.base / "dup_skills"
        (dup_root / "nature-statistics").mkdir(parents=True)
        (dup_root / "nature-statistics" / "SKILL.md").write_text("# dup\n", encoding="utf-8")
        ambig = self.run_cli(
            "bind", str(work), "--capability", "statistics-review", "--stage", "R08",
            "--from-discovered", "nature-statistics", "--root", str(self.skills), "--root", str(dup_root), code=2,
        )
        self.assertIn("multiple installed copies", ambig["error"])
