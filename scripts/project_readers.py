"""Zero-dependency deterministic text extraction for .ipynb, .docx, and .xlsx files."""

import json
from pathlib import Path
import posixpath
import xml.etree.ElementTree as ET
import zipfile

STRUCTURED_EXTS = frozenset({".ipynb", ".docx", ".xlsx"})
MAX_RAW_BYTES = 8 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 16 * 1024 * 1024
MAX_CELL_OUTPUT_LINES = 40
MAX_RENDERED_LINES = 50000

WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _read_zip_member(archive, member_name, budget):
    try:
        info = archive.getinfo(member_name)
    except KeyError:
        raise ValueError(f"missing archive member: {member_name}") from None
    if info.flag_bits & 0x1:
        raise ValueError("encrypted archive is not supported")
    if info.file_size > budget["remaining"]:
        raise ValueError("archive exceeds uncompressed size bound")
    chunks = []
    with archive.open(info, "r") as stream:
        while True:
            chunk = stream.read(65536)
            if not chunk:
                break
            budget["remaining"] -= len(chunk)
            if budget["remaining"] < 0:
                raise ValueError("archive exceeds uncompressed size bound")
            chunks.append(chunk)
    return b"".join(chunks)


def _as_lines(value):
    if isinstance(value, str):
        return value.splitlines()
    if isinstance(value, list):
        return "".join(item for item in value if isinstance(item, str)).splitlines()
    return []


def _read_ipynb(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ValueError("invalid notebook JSON: " + str(exc)) from exc
    if not isinstance(data, dict) or not isinstance(data.get("cells"), list):
        raise ValueError("invalid notebook structure: missing cells list")
    lines = []
    for idx, cell in enumerate(data["cells"], 1):
        if not isinstance(cell, dict):
            continue
        cell_type = str(cell.get("cell_type") or "unknown")
        lines.append(f"--- Cell {idx} [{cell_type}] ---")
        lines.extend(_as_lines(cell.get("source", [])))
        outputs = cell.get("outputs")
        if isinstance(outputs, list):
            for output in outputs:
                if not isinstance(output, dict):
                    continue
                otype = output.get("output_type")
                out_lines = []
                if otype == "stream":
                    out_lines = _as_lines(output.get("text", []))
                elif otype in {"execute_result", "display_data"}:
                    payload = output.get("data")
                    if isinstance(payload, dict) and "text/plain" in payload:
                        out_lines = _as_lines(payload["text/plain"])
                elif otype == "error":
                    ename = str(output.get("ename") or "Error")
                    evalue = str(output.get("evalue") or "")
                    out_lines = [f"{ename}: {evalue}".strip()]
                if out_lines:
                    lines.append(f"[output:{otype}]")
                    lines.extend(out_lines[:MAX_CELL_OUTPUT_LINES])
                    if len(out_lines) > MAX_CELL_OUTPUT_LINES:
                        lines.append(f"... ({len(out_lines) - MAX_CELL_OUTPUT_LINES} output lines truncated)")
        if len(lines) >= MAX_RENDERED_LINES:
            break
    return lines[:MAX_RENDERED_LINES]


def _docx_paragraph_text(elem):
    parts = []
    for node in elem.iter():
        if node.tag == WORD_NS + "t" and node.text:
            parts.append(node.text)
        elif node.tag == WORD_NS + "tab":
            parts.append("\t")
        elif node.tag in {WORD_NS + "br", WORD_NS + "cr"}:
            parts.append(" ")
    return "".join(parts).strip()


def _read_docx(path):
    budget = {"remaining": MAX_UNCOMPRESSED_BYTES}
    try:
        with zipfile.ZipFile(path, "r") as archive:
            raw = _read_zip_member(archive, "word/document.xml", budget)
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        raise ValueError("unreadable docx archive: " + str(exc)) from exc
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError("invalid docx XML: " + str(exc)) from exc
    body = root.find(WORD_NS + "body")
    if body is None:
        raise ValueError("invalid docx XML: missing body")
    lines = []
    for child in body:
        if child.tag == WORD_NS + "p":
            text = _docx_paragraph_text(child)
            if text:
                lines.append(text)
        elif child.tag == WORD_NS + "tbl":
            for row in child.findall(WORD_NS + "tr"):
                cells = []
                for cell in row.findall(WORD_NS + "tc"):
                    ctext = " ".join(
                        p_text for p in cell.findall(WORD_NS + "p") if (p_text := _docx_paragraph_text(p))
                    )
                    cells.append(ctext)
                if any(cells):
                    lines.append("\t".join(cells))
        if len(lines) >= MAX_RENDERED_LINES:
            break
    return lines[:MAX_RENDERED_LINES]


def _local_name(tag):
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _read_xlsx(path):
    budget = {"remaining": MAX_UNCOMPRESSED_BYTES}
    try:
        with zipfile.ZipFile(path, "r") as archive:
            names = set(archive.namelist())
            shared = []
            if "xl/sharedStrings.xml" in names:
                ss_root = ET.fromstring(_read_zip_member(archive, "xl/sharedStrings.xml", budget))
                for si in ss_root:
                    if _local_name(si.tag) == "si":
                        shared.append("".join(
                            node.text or "" for node in si.iter() if _local_name(node.tag) == "t"
                        ))
            rels = {}
            if "xl/_rels/workbook.xml.rels" in names:
                rel_root = ET.fromstring(_read_zip_member(archive, "xl/_rels/workbook.xml.rels", budget))
                for rel in rel_root:
                    rid = rel.attrib.get("Id")
                    target = rel.attrib.get("Target", "")
                    if rid and target:
                        target = target.lstrip("/")
                        if not target.startswith("xl/"):
                            target = posixpath.normpath("xl/" + target)
                        rels[rid] = target
            sheets = []
            if "xl/workbook.xml" in names:
                wb_root = ET.fromstring(_read_zip_member(archive, "xl/workbook.xml", budget))
                for node in wb_root.iter():
                    if _local_name(node.tag) == "sheet":
                        sname = node.attrib.get("name", "Sheet")
                        rid = node.attrib.get(REL_NS + "id")
                        target = rels.get(rid)
                        if target and target in names:
                            sheets.append((sname, target))
            if not sheets:
                sheets = [(Path(n).stem, n) for n in sorted(names)
                          if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")]
            if not sheets:
                raise ValueError("invalid xlsx archive: no worksheets found")
            lines = []
            for sname, target in sheets:
                lines.append(f"--- Sheet: {sname} ---")
                sheet_root = ET.fromstring(_read_zip_member(archive, target, budget))
                for row in sheet_root.iter():
                    if _local_name(row.tag) != "row":
                        continue
                    values = []
                    for cell in row:
                        if _local_name(cell.tag) != "c":
                            continue
                        ctype = cell.attrib.get("t", "")
                        val = ""
                        if ctype == "inlineStr":
                            val = "".join(n.text or "" for n in cell.iter() if _local_name(n.tag) == "t")
                        else:
                            vnode = next((n for n in cell if _local_name(n.tag) == "v"), None)
                            if vnode is not None and vnode.text is not None:
                                raw_v = vnode.text
                                if ctype == "s" and raw_v.isdigit() and int(raw_v) < len(shared):
                                    val = shared[int(raw_v)]
                                elif ctype == "b":
                                    val = "TRUE" if raw_v == "1" else "FALSE"
                                else:
                                    val = raw_v
                        values.append(val.replace("\r", " ").replace("\n", " ").strip())
                    if any(values):
                        lines.append("\t".join(values))
                    if len(lines) >= MAX_RENDERED_LINES:
                        return lines[:MAX_RENDERED_LINES]
    except (zipfile.BadZipFile, OSError, RuntimeError, ET.ParseError) as exc:
        raise ValueError("unreadable xlsx archive: " + str(exc)) from exc
    return lines[:MAX_RENDERED_LINES]


def read_lines(path):
    """Extract deterministic UTF-8 text lines from .ipynb, .docx, or .xlsx files."""
    path = Path(path)
    if path.stat().st_size > MAX_RAW_BYTES:
        raise ValueError("structured file exceeds 8 MiB bound")
    suffix = path.suffix.lower()
    if suffix == ".ipynb":
        return _read_ipynb(path)
    if suffix == ".docx":
        return _read_docx(path)
    if suffix == ".xlsx":
        return _read_xlsx(path)
    raise ValueError("unsupported structured document type: " + suffix)
