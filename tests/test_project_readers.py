"""Verify standard-library readers for .ipynb, .docx, and .xlsx in research_map and attach."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "framework.py"
sys.path.insert(0, str(ROOT / "scripts"))
import project_readers
import research_map


def make_ipynb(path: Path, text_marker: str = "RES01"):
    nb = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {},
        "cells": [
            {"cell_type": "markdown", "metadata": {}, "source": [f"# Experiment {text_marker}\n", "Synthetic note.\n"]},
            {
                "cell_type": "code",
                "metadata": {},
                "source": ["acc = 0.842\n", "print('accuracy:', acc)\n"],
                "outputs": [
                    {"output_type": "stream", "name": "stdout", "text": ["accuracy: 0.842\n"]},
                    {
                        "output_type": "display_data",
                        "data": {
                            "image/png": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB" * 50,
                            "text/plain": ["<Figure size 640x480>"],
                        },
                    },
                ],
            },
        ],
    }
    path.write_text(json.dumps(nb, indent=2), encoding="utf-8")


def make_docx(path: Path, paragraph_text: str = "Reviewer 1 comment on RES02."):
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        f"<w:p><w:r><w:t>{paragraph_text}</w:t></w:r></w:p>"
        "<w:tbl><w:tr>"
        "<w:tc><w:p><w:r><w:t>Metric</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>0.842</w:t></w:r></w:p></w:tc>"
        "</w:tr></w:tbl>"
        "</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", doc_xml)


def make_xlsx(path: Path, metric_value: str = "0.842"):
    wb = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Ablation" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    shared = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<si><t>Model</t></si><si><t>RES03_Baseline</t></si>"
        "</sst>"
    )
    sheet = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<sheetData>"
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="inlineStr"><is><t>Accuracy</t></is></c></row>'
        f'<row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2"><v>{metric_value}</v></c></row>'
        "</sheetData></worksheet>"
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", wb)
        zf.writestr("xl/_rels/workbook.xml.rels", rels)
        zf.writestr("xl/sharedStrings.xml", shared)
        zf.writestr("xl/worksheets/sheet1.xml", sheet)


class ProjectReadersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.proj = Path(self.tmp.name) / "proj"
        self.proj.mkdir()
        self.work = Path(self.tmp.name) / "work"

    def run_cli(self, *args, code=0):
        proc = subprocess.run([sys.executable, "-B", str(CLI), *args],
                              cwd=self.tmp.name, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        return json.loads(proc.stdout if code == 0 else proc.stderr)

    def test_index_reads_ipynb_docx_xlsx_with_raw_hashes_and_skips_base64(self):
        make_ipynb(self.proj / "exp.ipynb")
        make_docx(self.proj / "reviews.docx")
        make_xlsx(self.proj / "results.xlsx")

        inv = research_map.index(self.proj, ["."], patterns=[r"RES\d\d"])
        by_path = {row["path"]: row for row in inv["files"]}
        self.assertEqual(set(by_path), {"exp.ipynb", "reviews.docx", "results.xlsx"})
        for name in ("exp.ipynb", "reviews.docx", "results.xlsx"):
            expected_sha = hashlib.sha256((self.proj / name).read_bytes()).hexdigest()
            self.assertEqual(by_path[name]["sha256"], expected_sha)
        found_keys = {c["key"] for c in inv["candidates"]}
        self.assertEqual(found_keys, {"RES01", "RES02", "RES03"})
        self.assertEqual(inv["excluded"], [])

        nb_text = "\n".join(project_readers.read_lines(self.proj / "exp.ipynb"))
        self.assertIn("accuracy: 0.842", nb_text)
        self.assertNotIn("iVBORw0KGgo", nb_text)

    def test_attach_and_packet_extract_structured_lines_and_detect_raw_edits(self):
        make_ipynb(self.proj / "exp.ipynb")
        make_docx(self.proj / "reviews.docx")
        make_xlsx(self.proj / "results.xlsx")

        self.run_cli("init", str(self.work), "--project-root", str(self.proj))
        self.run_cli("attach", str(self.work), "--path", "exp.ipynb", "--material-id", "nb", "--start", "1", "--end", "6")
        self.run_cli("attach", str(self.work), "--path", "reviews.docx", "--material-id", "rev", "--start", "1", "--end", "2")
        self.run_cli("attach", str(self.work), "--path", "results.xlsx", "--material-id", "tbl", "--start", "1", "--end", "3")

        pkt = self.run_cli("packet", str(self.work))
        mats = {m["id"]: m["content"] for m in pkt["materials"]}
        self.assertIn("Experiment RES01", mats["nb"])
        self.assertIn("Reviewer 1 comment on RES02.", mats["rev"])
        self.assertIn("Metric\t0.842", mats["rev"])
        self.assertIn("--- Sheet: Ablation ---", mats["tbl"])
        self.assertIn("RES03_Baseline\t0.842", mats["tbl"])

        # Modifying raw .xlsx must invalidate packet freshness check
        make_xlsx(self.proj / "results.xlsx", metric_value="0.901")
        err = self.run_cli("packet", str(self.work), code=2)
        self.assertIn("material changed", err["error"])

    def test_corrupt_and_oversized_structured_files_degrade_cleanly(self):
        (self.proj / "broken.ipynb").write_text("{not json", encoding="utf-8")
        (self.proj / "broken.docx").write_bytes(b"not a zip archive")
        bomb = self.proj / "bomb.docx"
        with zipfile.ZipFile(bomb, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("word/document.xml", "A" * (17 * 1024 * 1024))

        inv = research_map.index(self.proj, ["."])
        self.assertEqual(inv["files"], [])
        excluded = {row["path"]: row["reason"] for row in inv["excluded"]}
        self.assertEqual(set(excluded), {"broken.ipynb", "broken.docx", "bomb.docx"})
        self.assertIn("uncompressed size bound", excluded["bomb.docx"])

        self.run_cli("init", str(self.work), "--project-root", str(self.proj))
        err = self.run_cli("attach", str(self.work), "--path", "broken.docx", "--material-id", "bad",
                           "--start", "1", "--end", "1", code=2)
        self.assertIn("unreadable docx", err["error"])
