"""Keep process coverage for the CLI protocol and the lightweight startup paths."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from framework_cli_fixture import CLI, run_framework


class FrameworkCLIExecution(unittest.TestCase):
    def test_in_process_calls_match_fresh_cli_results(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            draft = root / "合成摘要.txt"
            draft.write_text("The study estimates drift. Paired trials control the comparison. "
                             "Drift decreases under the tested conditions. The result has local scope.\n",
                             encoding="utf-8")
            paper = root / "paper.tex"
            paper.write_text(r"\documentclass{article}\begin{document}"
                             r"\section{Results}Paired trials decreased drift.\end{document}",
                             encoding="utf-8")
            goal = "write a short abstract that includes paired trials"
            writing = ("plan-task", "--task", "writing", "--section", "abstract", "--goal", goal)
            cases = (
                ((*writing, "--draft-file", draft.name), 0),
                (("audit", ".", "--existing", "--entry", paper.name, "--hygiene"), 0),
                ((*writing, "--draft-file", "missing.txt"), 2),
                (("publication", "--task", "review-intake"), 0),
                (("audit", ".", "--existing", "--review", "--entry", paper.name,
                  "--review-role", "invited"), 1),
                (("plan-task", "--task", "unknown-task"), 2),
            )
            original_cwd, original_stdout, original_stderr = Path.cwd(), sys.stdout, sys.stderr
            for args, expected_code in cases:
                with self.subTest(args=args):
                    process = subprocess.run([sys.executable, "-B", str(CLI), *args],
                                             cwd=root, capture_output=True, encoding="utf-8", timeout=30)
                    direct = run_framework(*args, cwd=root)
                    self.assertEqual(process.returncode, expected_code, process.stdout + process.stderr)
                    self.assertEqual((direct.returncode, direct.stdout, direct.stderr),
                                     (process.returncode, process.stdout, process.stderr))
                    self.assertEqual(Path.cwd(), original_cwd)
                    self.assertIs(sys.stdout, original_stdout)
                    self.assertIs(sys.stderr, original_stderr)

    def test_lightweight_commands_skip_draft_and_publication_imports(self):
        probe = """
import json
import runpy
import sys
from pathlib import Path

sys.argv = sys.argv[1:]
sys.path.insert(0, str(Path(sys.argv[0]).parent))
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as exc:
    print(json.dumps(sorted(sys.modules)), file=sys.stderr)
    raise SystemExit(exc.code)
"""
        draft_modules = {"first_draft", "draft_results", "draft_constraints", "section_draft",
                         "review_trace", "revise_draft",
                         "writing_intent", "publication", "publication_intent"}
        with tempfile.TemporaryDirectory() as directory:
            work = str(Path(directory) / "synthetic workflow")
            setup = subprocess.run([sys.executable, "-B", str(CLI), "init", work,
                                    "--project-root", directory],
                                   capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(setup.returncode, 0, setup.stdout + setup.stderr)
            for args in (("help",), ("doctor",), ("status", work)):
                with self.subTest(args=args):
                    result = subprocess.run([sys.executable, "-B", "-c", probe, str(CLI), *args],
                                            capture_output=True, encoding="utf-8", timeout=30)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(draft_modules.intersection(json.loads(result.stderr)), set())
