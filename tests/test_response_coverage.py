"""Original requests stay visible across shared responses and edits."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "scripts" / "framework.py"


class CoverageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name, body in [("a.tex", "Old"), ("b.tex", "New"),
                           ("review.txt", "Editor: Scope?\n\nA: Seeds?\nB: Same seed question?")]:
            (self.root / name).write_text(body, encoding="utf-8")

    def cli(self, command, *args, code=0):
        result = subprocess.run([sys.executable, "-B", str(CLI), command, str(self.root), *args],
                                cwd=self.root, capture_output=True, encoding="utf-8", timeout=40)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return json.loads(result.stderr if code else result.stdout)

    def template(self):
        return self.cli("template", "--role", "rebuttal_existing", "--before", "a.tex", "--after", "b.tex",
                        "--requests", "review.txt")

    def audit(self, spec, code=0):
        (self.root / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
        return self.cli("audit-rebuttal", "--existing", "--spec", "spec.json", code=code)

    def test_omissions_shared_replies_and_stale_bindings(self):
        spec = self.template()
        ids = [r["id"] for r in spec["review_source"]["requests"]]
        self.assertEqual(len(ids), 3)
        row = {"id": "shared", "comment": "Both seed questions", "request_ids": ids[1:],
               "kind": "explanation", "response": "All seeds were fixed."}
        spec["comments"] = [row]
        partial = self.audit(spec)
        self.assertEqual(partial["coverage"]["missing"], ids[:1])
        self.assertEqual(partial["coverage"]["status"], "incomplete")
        self.assertEqual(partial["coverage"]["requests"][ids[0]]["text"], "Editor: Scope?")
        spec["comments"].append({**row, "id": "editor", "request_ids": ids[:1]})
        complete = self.audit(spec)
        self.assertEqual(complete["coverage"]["status"], "mapped")
        self.assertEqual(complete["summary"], {"resolved": 0, "open": 2})
        row["request_ids"] = ids
        self.assertNotEqual(self.audit(spec)["comments"][0]["review_sha256"],
                            complete["comments"][0]["review_sha256"])
        row["request_ids"] = ["unknown"]
        self.assertIn("request", self.audit(spec, 2)["error"])
        row["request_ids"] = ids[1:]
        (self.root / "review.txt").write_text("Edited", encoding="utf-8")
        self.assertIn("changed", self.audit(spec, 2)["error"])

    def test_swallowed_request_and_unpinned_legacy(self):
        spec = self.template()
        source = spec["review_source"]
        source["requests"].pop()
        spec["comments"] = [{"id": "R", "kind": "explanation", "comment": "Points",
                             "request_ids": [r["id"] for r in source["requests"]], "response": "Clarified."}]
        result = self.audit(spec)["coverage"]
        self.assertEqual(result["unassigned_lines"], [4])
        self.assertEqual(result["status"], "incomplete")
        del spec["review_source"]
        del spec["comments"][0]["request_ids"]
        self.assertEqual(self.audit(spec)["coverage"]["status"], "unknown")
