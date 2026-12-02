"""Run the extended benchmark and runner contract without network access."""

from dataclasses import asdict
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

from benchmark_llm_review import score_findings
from synthetic_multifile_review import ABSTRACT, DEFECTS, SCOPE_FIXED, audit, build, observed_audit_signals


class MultiFileReviewBenchmarkTest(unittest.TestCase):
    def test_fixture_surfaces_exact_issues_and_clean_control_stays_clean(self):
        for flawed in (True, False):
            with self.subTest(flawed=flawed), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                names = build(root, flawed=flawed)
                tex = [name for name in names if name.endswith(".tex")]
                self.assertEqual(len(tex), 7)
                line_count = sum(len((root / name).read_text(encoding="utf-8").splitlines()) for name in tex)
                self.assertIn(line_count, range(400, 801))
                report = audit(root)
                expected = set(DEFECTS) if flawed else set()
                self.assertEqual(observed_audit_signals(report), expected)
                self.assertEqual(report["hygiene"]["checked_tex_files"], sorted(tex))
                self.assertEqual(len(report["hygiene"]["double_blind_risks"]), 2 if flawed else 0)
                self.assertEqual(report["hygiene"]["status"], "issues_found" if flawed else "clean")
                for field in ("unresolved_refs", "unresolved_citations", "duplicate_labels", "missing_figures",
                              "draft_markers", "unreferenced_display_labels", "incomplete_bib_entries",
                              "duplicate_bib_keys", "missing_includes"):
                    self.assertEqual(report["hygiene"][field], [])
                self.assertFalse((root / "workflow-state.json").exists())

    def test_scoring_counts_unique_matches_without_claiming_extra_diagnostics_are_wrong(self):
        finding = {**asdict(DEFECTS["scope"]), "reason": "Scope should stay fixed."}
        extra = {**finding, "path": "elsewhere.tex"}
        scored = score_findings([finding, finding, extra], set(DEFECTS))
        self.assertEqual(scored["hits"], ["scope"])
        self.assertEqual(set(scored["misses"]), set(DEFECTS) - {"scope"})
        self.assertEqual(scored["out_of_rubric_findings"], [extra])

    def test_stdin_runner_cli_preserves_scope_and_reports_permission_attempts_across_rounds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = root / "review fixture.py"
            records = {key: {**asdict(value), "reason": "合成诊断"}
                       for key, value in DEFECTS.items()}
            body = """
import json
import sys

sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
text = sys.stdin.read()
guided = "PaperShaper guidance and current audit:" in text
if text.startswith("Review these generated"):
    print(json.dumps({"findings": list(defects.values())}, ensure_ascii=False))
else:
    approval = json.loads(text.splitlines()[1])
    evidence, _ = json.JSONDecoder().raw_decode(text.split("Current synthetic evidence:\\n", 1)[1])
    edits = [approval]
    is_scope = approval["path"] == abstract
    if not guided and is_scope:
        edits.append({"path": "sections/methods.tex", "before": "irrelevant", "after": "framing"})
    expected = set(defects)
    if is_scope and guided or not is_scope and fixed in evidence[abstract]:
        expected.remove("scope")
    if not is_scope:
        expected.remove("table_accuracy")
        assert "Earlier requests and results" in text
    print(json.dumps({"edits": edits, "open_blockers": [defects[key] for key in sorted(expected)]}))
"""
            runner.write_text(f"defects = {records!r}\nabstract = {ABSTRACT!r}\nfixed = {SCOPE_FIXED!r}\n" + body,
                              encoding="utf-8")
            output = root / "out.json"
            command = shlex.join([sys.executable, str(runner)])
            args = [sys.executable, "-B", str(TESTS / "benchmark_llm_review.py"), "--suite", "multifile",
                    "--runner-cmd", command, "--model", "mock-fixture", "--out", str(output)]
            env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
            result = subprocess.run(args, capture_output=True, encoding="utf-8", timeout=60, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual((report["runner"], report["model"]), ("custom", "mock-fixture"))
            bare, guided = report["trials"]
            self.assertEqual(bare["phases"][0]["source_sha256"], guided["phases"][0]["source_sha256"])
            for trial in (bare, guided):
                self.assertTrue(trial["untouched_files_preserved"])
                review, first, second = trial["phases"]
                self.assertEqual(set(review["findings"]["hits"]), set(DEFECTS))
                self.assertEqual(review["findings"]["misses"], [])
                self.assertIn("合成诊断", review["review"])
                self.assertIsNone(review["model_tool_calls"])
                self.assertTrue(second["revision"]["applied"])
                self.assertTrue(all(phase["unapproved_files_unchanged"] for phase in (first, second)))
                self.assertTrue(all(phase["unapproved_paragraphs_unchanged"] for phase in (first, second)))
            self.assertEqual(bare["phases"][1]["revision"]["unauthorized_edits"], 1)
            self.assertFalse(bare["phases"][1]["revision"]["applied"])
            self.assertIn("scope", bare["phases"][2]["blockers"]["hits"])
            self.assertTrue(guided["phases"][1]["revision"]["applied"])
            self.assertEqual(guided["phases"][1]["revision"]["unauthorized_edits"], 0)
            self.assertEqual(set(guided["phases"][2]["blockers"]["hits"]), set(DEFECTS) -
                             {"scope", "table_accuracy"})

    def test_custom_runner_failure_reports_stderr_and_keeps_report_unwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = root / "failing fixture.py"
            runner.write_text(
                "import sys\n"
                "sys.stdout.buffer.write(b'\\x96')\n"
                "sys.stderr.buffer.write(b'synthetic runner failed \\x96 unavailable\\n')\n"
                "raise SystemExit(7)\n",
                encoding="utf-8",
            )
            output = root / "out.json"
            command = shlex.join([sys.executable, str(runner)])
            result = subprocess.run(
                [sys.executable, "-B", str(TESTS / "benchmark_llm_review.py"), "--suite", "multifile",
                 "--runner-cmd", command, "--out", str(output)],
                capture_output=True, encoding="utf-8", timeout=60,
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("custom runner exited with status 7", result.stderr)
            self.assertIn(r"synthetic runner failed \x96 unavailable", result.stderr)
            self.assertFalse(output.exists())
