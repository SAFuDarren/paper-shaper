"""Exercise actual command boundaries with a synthetic, split manuscript."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "framework.py"


class ManuscriptCase(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.write("main.tex", r"""\documentclass{article}
\begin{document}
\input{body}
% \input{unused}
\bibliography{sources}
\end{document}
""")
        self.write("body.tex", "\\section{Analysis}\n\\input{part}\n")
        self.write("part.tex", "We describe a synthetic schedule.\n")
        self.write("sources.bib", "")
        self.write("unused.tex", "Inactive.\n")

    def write(self, name, text):
        path = self.root / name
        path.write_bytes(text.encode())
        return path

    def call(self, cmd, *args, code=0, stdin=None):
        run = subprocess.run([sys.executable, "-B", str(SCRIPT), cmd, str(self.root), *map(str, args)],
                             input=stdin, capture_output=True, encoding="utf-8", timeout=45)
        self.assertEqual(run.returncode, code, run.stderr or run.stdout[:800])
        return json.loads(run.stdout or run.stderr)

    def review(self, *args, **kw):
        return self.call("audit", "--existing", "--review", "--entry", "main.tex", "--compact", *args, **kw)

    def revision(self, *args, **kw):
        return self.call("revise-draft", "--entry", "main.tex", "--compact", *args, **kw)


class SourceIdentityTest(ManuscriptCase):
    def test_identity_is_shared_and_only_tracks_active_inputs(self):
        self.write("body.tex", "\\input{part}\n\\includegraphics{chart}\n\\input{main}")
        self.write("chart.pdf", "synthetic image bytes")
        start = self.review()["draft"]
        self.assertEqual(set(start["files"]), {"main.tex", "body.tex", "part.tex", "chart.pdf", "sources.bib"})
        plan = self.revision()
        self.assertEqual(plan["draft_sha256"], start["source_sha256"])
        self.assertEqual(plan["entry_sha256"], hashlib.sha256((self.root / "main.tex").read_bytes()).hexdigest())
        self.write("unused.tex", "A changed file outside the manuscript.")
        self.assertEqual(self.review()["draft"], start)
        for name, text in [("part.tex", "We describe a different synthetic schedule.\n"),
                           ("sources.bib", "% revised bibliography"), ("chart.pdf", "new synthetic bytes")]:
            self.write(name, text)
            current = self.review()["draft"]
            revised = self.revision()
            self.assertNotEqual(current["source_sha256"], start["source_sha256"])
            self.assertEqual(revised["draft_sha256"], current["source_sha256"])
            self.assertNotEqual(revised["selfcheck_summary"]["report_sha256"], plan["selfcheck_summary"]["report_sha256"])
            plan, start = revised, current

    def test_missing_input_and_frozen_delivery(self):
        self.write("part.tex", "A synthetic claim.\n\\input{extra}\n")
        self.assertFalse(self.review()["draft"]["complete"])
        self.write("extra.tex", "A supporting line.")
        spec = {"version": "1", "draft": {"entry": "main.tex", "role": "frozen"},
                "uses": [{"id": "a", "anchor": {"path": "part.tex", "quote": "A synthetic claim."},
                          "question": "Is the stated support sufficient?"}]}

        def audit():
            return self.call("audit", "--existing", "--spec", self.write("spec.json", json.dumps(spec)))

        original = audit()["draft"]
        self.assertTrue(original["complete"])
        self.write("proof.pdf", "fixture")
        spec["delivery"] = {"source_sha256": original["source_sha256"],
                            "pdf": {"path": "proof.pdf", "sha256": hashlib.sha256(b"fixture").hexdigest()}}
        self.assertTrue(audit()["delivery"]["source_matches"])
        self.write("extra.tex", "A different supporting line.")
        self.assertFalse(audit()["delivery"]["source_matches"])
