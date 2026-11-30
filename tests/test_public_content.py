import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_public_content.py"


class PublicContentTests(unittest.TestCase):
    def check_draft(self, *args, content, cwd=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            input=content,
            text=True,
            encoding="utf-8",
            capture_output=True,
            cwd=cwd,
        )

    def test_public_synthetic_reproduction_passes(self):
        result = self.check_draft("-", content="Run the synthetic fixture from /Users/example.")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_private_markers_are_reported_without_echoing_the_values(self):
        path = "/".join(("", "Users", "fixture-user", "draft"))
        token = "ghp_" + "x" * 24
        with tempfile.TemporaryDirectory() as directory:
            terms = Path(directory) / "terms.txt"
            terms.write_text("Confidential Fixture Name\n", encoding="utf-8")
            result = self.check_draft(
                "--terms-file", str(terms), "-",
                content=f"{path}\n{token}\nCONFIDENTIAL FIXTURE NAME\n",
            )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("draft 1:1: personal home path", result.stdout)
        self.assertIn("draft 1:2: credential token", result.stdout)
        self.assertIn("draft 1:3: private term", result.stdout)
        for private in (path, token, "CONFIDENTIAL FIXTURE NAME"):
            self.assertNotIn(private, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("git"), "Git is required for index verification")
    def test_tracked_check_reads_staged_bytes_and_skips_untracked_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", directory], check=True)
            draft = root / "repro.txt"
            private = "/".join(("", "home", "fixture-user", "draft"))
            draft.write_text("Synthetic example\n", encoding="utf-8")
            (root / "local.txt").write_text(private, encoding="utf-8")
            subprocess.run(["git", "add", "repro.txt"], cwd=root, check=True)
            draft.write_text(private, encoding="utf-8")
            result = self.check_draft("--tracked", cwd=root, content="")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            subprocess.run(["git", "add", "repro.txt"], cwd=root, check=True)
            result = self.check_draft("--tracked", cwd=root, content="")
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("repro.txt:1: personal home path", result.stdout)
            self.assertNotIn(private, result.stdout + result.stderr)


    @unittest.skipUnless(shutil.which("git"), "Git is required for index verification")
    def test_checkout_passes_public_content_check(self):
        root = SCRIPT.parents[1]
        if not (root / ".git").exists():
            self.skipTest("The source is not a Git checkout")
        result = self.check_draft("--tracked", cwd=root, content="")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
