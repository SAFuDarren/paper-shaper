"""Regression tests for routing a draft review to its applicable standards."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "framework.py"
SYNTHETIC_DRAFT = r"""\documentclass{article}
\title{A synthetic finite-case result}
\begin{document}
\begin{abstract}The bound holds for every input.\end{abstract}
\section{Results}
Four synthetic input cases were checked. See Section~\ref{sec:missing}.
\end{document}
"""


class ReviewEntryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.draft = self.root / "main.tex"
        self.draft.write_bytes(SYNTHETIC_DRAFT.encode("utf-8"))

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)],
                                capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return result.stdout or result.stderr

    def audit(self, *args, code=0):
        return self.cli("audit", self.root, "--existing", "--entry", "main.tex", *args, code=code)

    def plan(self, *args):
        return json.loads(self.cli("plan-task", "--task", "review", "--goal", "Review the draft", *args))

    def test_read_only_profile_reuses_scans_and_selects_principles(self):
        scope = ("--contribution", "theory", "--domain", "physics-math")
        report = json.loads(self.audit("--review", *scope))
        scan = json.loads(self.audit("--hygiene", "--ladder", "--wording"))
        unscoped_review = json.loads(self.audit("--review"))
        unscoped_review.pop("review_brief")
        self.assertEqual(unscoped_review, scan)
        brief = report["review_brief"]
        self.assertEqual(report["hygiene"], scan["hygiene"])
        self.assertEqual(scan["hygiene"]["unresolved_refs"][0]["key"], "sec:missing")
        self.assertEqual(scan["ladder"]["metrics"]["skim_positions"]["skim_path_profile"], "empirical")
        self.assertEqual(report["ladder"]["metrics"]["skim_positions"]["skim_path_profile"], "theory")
        mixed = json.loads(self.audit("--review", *scope, "--contribution", "empirical"))
        self.assertEqual(mixed["ladder"]["metrics"]["skim_positions"]["skim_path_profile"], "mixed")
        plan = self.plan(*scope)
        self.assertEqual(brief["principles"], plan["principles"])
        self.assertEqual(brief["review_steps"], plan["review_steps"])
        self.assertEqual(self.draft.read_bytes(), SYNTHETIC_DRAFT.encode("utf-8"))
        self.assertEqual({p.name for p in self.root.iterdir()}, {"main.tex"})

    def test_guidance_stays_scoped_for_other_document_formats(self):
        general = {p["id"] for p in self.plan()["principles"]}
        self.assertTrue({"contribution", "argument", "narrative", "results", "strengthening",
                         "frontmatter", "figures"} <= general)
        empirical = {p["id"] for p in self.plan("--contribution", "empirical",
                                              "--domain", "cs-ai-systems")["principles"]}
        self.assertEqual(empirical - general, {"empirical", "cs-ai-systems"})
        self.assertTrue(general < empirical)
        self.assertFalse({"theory", "physics-math"} & empirical)

    def test_markdown_keeps_review_guidance_in_the_output(self):
        report = self.audit("--review", "--render-md")
        self.assertIn("## Review brief", report)
        brief = self.plan()
        self.assertIn(brief["review_steps"][0], report)
        self.assertIn(brief["principles"][0]["text"], report)

    def test_flags_fail_closed_and_legacy_audit_stays_explicit(self):
        flags = json.loads(self.audit(code=2))
        self.assertIn("at least one check flag", flags["error"])
        scope = json.loads(self.audit("--hygiene", "--domain", "physics-math", code=2))
        self.assertIn("--review", scope["error"])
        workflow = json.loads(self.cli("audit", self.root, "--review", code=2))
        self.assertIn("--existing", workflow["error"])
        invalid_domain = json.loads(self.audit("--review", "--domain", "unlisted", code=2))
        self.assertIn("unknown --domain", invalid_domain["error"])
