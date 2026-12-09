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
        result = self.check_draft(
            "-", content="Run the synthetic fixture from /Users/example.\n"
            "Attribution: Contributor <fixture@users.noreply.github.com>",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_private_markers_are_reported_without_echoing_the_values(self):
        path = "/".join(("", "Users", "fixture-user", "draft"))
        personal_address = "fixture@example".replace("example", "gmail") + ".com"
        token = "ghp_" + "x" * 24
        with tempfile.TemporaryDirectory() as directory:
            terms = Path(directory) / "terms.txt"
            terms.write_text("Confidential Fixture Name\n", encoding="utf-8")
            result = self.check_draft(
                "--terms-file", str(terms), "-",
                content=f"{path}\n{token}\nCONFIDENTIAL FIXTURE NAME\n{personal_address}\n",
            )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("draft 1:1: personal home path", result.stdout)
        self.assertIn("draft 1:2: credential token", result.stdout)
        self.assertIn("draft 1:3: private term", result.stdout)
        self.assertIn("draft 1:4: personal email", result.stdout)
        for private in (path, token, "CONFIDENTIAL FIXTURE NAME", personal_address):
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
    def test_rejects_force_staged_local_only_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", directory], check=True)
            paths = (".codex/skills/fixture.md", "synthetic-project/receipts/example.json")
            for name in paths:
                path = root / name
                path.parent.mkdir(parents=True)
                path.write_text("Synthetic placeholder\n", encoding="utf-8")
            shutil.copyfile(SCRIPT.parents[1] / ".gitignore", root / ".gitignore")
            subprocess.run(["git", "check-ignore", "--quiet", paths[0]], cwd=root, check=True)
            subprocess.run(["git", "check-ignore", "--quiet", paths[1]], cwd=root, check=True)
            subprocess.run(["git", "add", "-f", "--", *paths], cwd=root, check=True)

            result = self.check_draft("--tracked", content="", cwd=root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertEqual(result.stdout.count("local-only tracked path"), len(paths))
            for name in paths:
                self.assertNotIn(name, result.stdout)

    @unittest.skipUnless(shutil.which("git"), "Git is required for commit verification")
    def test_range_scans_removed_versions_and_commit_metadata(self):
        private_path = "/".join(("", "home", "fixture-user", "draft"))
        private_address = "fixture@" + "gmail" + ".com"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git = [
                "git", "-C", directory,
                "-c", "user.name=Contributor",
                "-c", "user.email=fixture@users.noreply.github.com",
                "-c", "commit.gpgsign=false",
            ]
            subprocess.run([*git, "init", "-q"], check=True)
            subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "Base"], check=True)
            base = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()

            (root / "synthetic.txt").write_text(private_path, encoding="utf-8")
            subprocess.run([*git, "add", "synthetic.txt"], check=True)
            subprocess.run(
                [
                    *git, "commit", "-q", "--author", f"Fixture <{private_address}>",
                    "-m", f"Add fixture from {private_path}",
                    "-m", f"Co-authored-by: Fixture <{private_address}>",
                ],
                check=True,
            )
            introduced = subprocess.check_output([*git, "rev-parse", "--short=12", "HEAD"], text=True).strip()
            subprocess.run([*git, "rm", "-q", "synthetic.txt"], check=True)
            subprocess.run([*git, "commit", "-q", "-s", "-m", "Remove fixture"], check=True)

            current = self.check_draft("--tracked", content="", cwd=root)
            self.assertEqual(current.returncode, 0, current.stdout + current.stderr)
            clean = self.check_draft("--commit-range", "HEAD^..HEAD", content="", cwd=root)
            self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
            outgoing = self.check_draft("--commit-range", f"{base}..HEAD", content="", cwd=root)
            self.assertEqual(outgoing.returncode, 1, outgoing.stdout + outgoing.stderr)
            self.assertIn(f"commit {introduced} synthetic.txt:1: personal home path", outgoing.stdout)
            self.assertIn(f"commit {introduced} message:1: personal home path", outgoing.stdout)
            self.assertIn(f"commit {introduced}: use a public noreply address for author", outgoing.stdout)
            self.assertIn(f"commit {introduced}: use a public noreply address for attribution", outgoing.stdout)
            for private in (private_address, private_path):
                self.assertNotIn(private, outgoing.stdout + outgoing.stderr)

    @unittest.skipUnless(shutil.which("git"), "Git is required for index verification")
    def test_checkout_passes_public_content_check(self):
        root = SCRIPT.parents[1]
        if not (root / ".git").exists():
            self.skipTest("The source is not a Git checkout")
        result = self.check_draft("--tracked", cwd=root, content="")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
