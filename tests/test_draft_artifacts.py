"""Smoke the same local artifact checks through existing manuscript and preview commands."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import test_first_draft as fixtures


def image(level=123):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="300" height="300">'
            f'<rect width="300" height="300" fill="rgb({level},{level},{level})"/></svg>').encode("utf-8")

class DraftArtifacts(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.FirstDraft()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.brief = self.fixture.brief()
        self.args = ("--entry", "preview.tex", "--compact")

    def manuscript(self, additions):
        text = fixtures.PAPER.replace(r"\end{document}", additions + "\n" + r"\end{document}")
        self.fixture.paper.write_text(text, encoding="utf-8")

    def audit(self):
        cmd = [sys.executable, "-B", str(fixtures.CLI), "audit", str(self.fixture.root),
               "--existing", "--review", *self.args]
        result = subprocess.run(cmd, encoding="utf-8", capture_output=True, check=True, timeout=40)
        return json.loads(result.stdout)["hygiene"]

    def preview(self):
        return self.fixture.check(self.brief, *self.args)

    def review(self, packet, *, reuse=None, code=0):
        record = packet["readback_template"].copy()
        record["readings"]["skim_path"].update(problem="Error", claim="Fixed only", evidence="Theorem",
                                               matches_l0=True, quoted_passages=["fixed distribution"])
        record["judgments"][0].update(support="supported", reason="Synthetic support judgment.")
        record.pop("figure_reuse_checks", None)
        if reuse is not None:
            record["figure_reuse_checks"] = reuse
        path = self.fixture.root / "reading.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        return self.fixture.check(self.brief, *self.args, "--readback", path, code=code)

    def test_annex_local_links_are_checked_across_literal_includes(self):
        supplement = self.fixture.root / "supplement.tex"
        supplement.write_text(r"\section{Supporting Information}\hypertarget{how}{Protocol}" "\n"
                              r"\hyperref[main:design]{See the main design.}", encoding="utf-8")
        self.manuscript(r"\label{main:design}\hyperlink{absent}{Read the protocol.}" "\n"
                        r"\appendix\input{supplement}")
        actual = self.audit()
        missing, = actual["unresolved_hyperlinks"]
        self.assertEqual((missing["command"], missing["target"], missing["path"]),
                         ("hyperlink", "absent", "preview.tex"))
        preview = self.preview()
        self.assertEqual(preview["hygiene"]["unresolved_hyperlinks"], actual["unresolved_hyperlinks"])
        self.assertEqual(self.review(preview)["action"], "revise")
        self.manuscript(r"\label{main:design}\hyperlink{how}{Read the protocol.}" "\n"
                        r"\appendix\input{supplement}")
        self.assertEqual(self.audit()["unresolved_hyperlinks"], [])
        self.assertEqual(self.review(self.preview())["action"], "deliver_preview")
        supplement.write_text(r"\hypertarget{how}{One}\hypertarget{how}{Two}\hyperref[missing]{Flag}",
                              encoding="utf-8")
        bad = self.audit()
        self.assertEqual(bad["duplicate_hypertargets"][0]["target"], "how")
        self.assertEqual(bad["unresolved_hyperlinks"][0]["command"], "hyperref")

    def test_duplicate_images_are_candidates_and_reuse_is_bound_to_the_current_bytes(self):
        (self.fixture.root / "left.svg").write_bytes(image())
        (self.fixture.root / "right.svg").write_bytes(image())
        self.manuscript(r"\includegraphics{left.svg}\includegraphics{right.svg}" "\n"
                        r"The reference panel is repeated to explain the two views.")
        out = self.audit()
        same, = out["figure_reuse_candidates"]
        self.assertEqual(same["kind"], "same_bytes")
        self.assertEqual([item["target"] for item in same["uses"]], ["left.svg", "right.svg"])
        self.assertEqual(out["status"], "issues_found")
        self.assertEqual(out["figure_reuse_status"], "review_required")
        self.assertEqual(out["unresolved_hyperlinks"], [])
        self.assertEqual(out["duplicate_hypertargets"], [])
        packet = self.preview()
        self.assertEqual(packet["figure_reuse"]["pending"], [same["id"]])
        self.assertEqual(self.review(packet)["action"], "revise")
        rationale = [{"id": same["id"], "disposition": "intentional_reuse",
                      "basis": "Both views deliberately repeat the explicitly labelled common reference panel."}]
        accepted = self.review(packet, reuse=rationale)
        self.assertEqual(accepted["action"], "deliver_preview")
        self.assertFalse(accepted["approved"])
        (self.fixture.root / "right.svg").write_bytes(image(level=231))
        self.assertIn("stale review", self.review(packet, reuse=rationale, code=2)["error"])
        clean = self.audit()
        self.assertEqual(clean["figure_reuse_candidates"], [])
        self.assertEqual(clean["figure_reuse_status"], "clear")
        self.assertEqual(clean["status"], "clean")
        self.assertEqual(self.review(self.preview())["action"], "deliver_preview")

    def test_external_paths_remain_outside_scope(self):
        with tempfile.TemporaryDirectory(dir=self.fixture.root.parent) as outside:
            asset = Path(outside) / "external.svg"
            asset.write_bytes(image())
            target = f"../{asset.parent.name}/external.svg"
            self.manuscript(r"\includegraphics{" + target + "}")
            hygiene = self.audit()
            self.assertEqual(hygiene["missing_figures"][0]["target"], target)
            self.assertEqual(hygiene["figure_reuse_candidates"], [])
