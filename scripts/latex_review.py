"""Read-only lexical notation checks and diagnostics from an existing LaTeX log."""

import re
from pathlib import Path

from manuscript_audit import Files, PREAMBLE_MACRO, TEX_COMMAND, latex_arguments, latex_source, resolve_latex_target
from research_map import require

DOCUMENT = re.compile(r"\\begin\s*\{\s*document\s*\}")
INCLUDES = {"input", "include"}
OUTPUT = re.compile(r"^Output written on .*?\((\d+)\s+pages?\b", re.M | re.S)
OVERFULL = re.compile(r"Overfull \\hbox \((\d+(?:\.\d+)?)pt too wide\)")
SOURCE_LINES = re.compile(r"\b(?:at lines?|detected at line)\s+(\d+)(?:\s*--\s*(\d+))?")
SOURCE_FILE = re.compile(r"^(.+?\.tex):\d+:")
UNDEFINED = re.compile(r"""\b(Reference|Citation)\s+[`'"]([^'"]+)['"]\s+[^\n]*\bundefined\b""", re.I)
RERUN = re.compile(r"label(?:\(s\)|s)? may have changed|rerun (?:to|latex|biber|bibtex)|"
                   r"(?:please\s+)?(?:\(re\)run|run) (?:latex|biber|bibtex)", re.I)


def notation(files, paths, ledger):
    sources = {path: latex_source(files.read(path)) for path in paths}
    headings = {path: DOCUMENT.search(source) for path, source in sources.items()}
    # An input reached from a preamble can also be used in the body.
    preambles = {path: sources[path][:marker.start()] for path, marker in headings.items() if marker}
    body = {path: sources[path][marker.end():] for path, marker in headings.items() if marker}
    pending = list(preambles)
    while pending:
        path = pending.pop()
        for _, name, _ in latex_arguments(preambles[path], INCLUDES):
            child = resolve_latex_target(files, path, name, (".tex",))
            if child in sources and child not in preambles:
                preambles[child] = sources[child]
                pending.append(child)
    body.update({path: source for path, source in sources.items() if path not in preambles})
    pending = list(body)
    while pending:
        path = pending.pop()
        for _, name, _ in latex_arguments(body[path], INCLUDES):
            child = resolve_latex_target(files, path, name, (".tex",))
            if child in sources and child not in body:
                body[child] = sources[child]
                pending.append(child)

    declared = {row["symbol"].strip().strip("$") for row in ledger["entries"]}
    global_symbols = {row["symbol"].strip().strip("$") for row in ledger["entries"]
                      if row["scope"].strip().casefold() == "global"}
    body_text = "\n".join(body.values())
    commands = {"\\" + m.group(1) for m in TEX_COMMAND.finditer(body_text) if m.group(1)}
    macros = {"\\" + (m.group(1) or m.group(2)) for text in preambles.values()
              for m in PREAMBLE_MACRO.finditer(text)}
    unused = []
    for symbol in sorted(global_symbols):
        if symbol.startswith("\\") and re.fullmatch(r"\\[A-Za-z@]+", symbol):
            present = symbol in commands
        else:
            present = bool(symbol and re.search(r"(?<!\w)" + re.escape(symbol) + r"(?!\w)", body_text))
        if not present:
            unused.append(symbol)
    return {"status": "informational", "checked_tex_files": sorted(sources),
            "unused_declared_symbols": unused, "undocumented_preamble_macros": sorted(macros & commands - declared)}


def build_log(root, name, max_pages=None):
    require(Path(name).suffix.lower() == ".log", "build log must be a project-relative .log file")
    require(max_pages is None or type(max_pages) is int and max_pages > 0, "max-pages must be positive")
    files = Files(root)
    text = files.read(name)
    pages = [int(match[1]) for match in OUTPUT.finditer(text)]
    overfull, references, citations, rerun = [], [], [], []
    for number, line in enumerate(text.splitlines(), 1):
        location = {"log_line": number, "excerpt": line.strip()[:240]}
        if match := OVERFULL.search(line):
            row = {"overflow_pt": float(match[1]), **location}
            if lines := SOURCE_LINES.search(line):
                row["source_lines"] = [int(lines[1]), int(lines[2] or lines[1])]
            if source := SOURCE_FILE.match(line):
                row["source_file"] = source[1]
            overfull.append(row)
        if match := UNDEFINED.search(line):
            rows = references if match[1].casefold() == "reference" else citations
            rows.append({"key": match[2], **location})
        if RERUN.search(line):
            rerun.append(location)
    page_count = pages[-1] if pages else None
    result = {"path": name, "sha256": files.fingerprint(name), "pages": page_count,
              "overfull_hboxes": {"count": len(overfull),
                                  "worst": max(overfull, key=lambda row: row["overflow_pt"], default=None),
                                  "findings": overfull},
              "undefined_references": references, "undefined_citations": citations, "rerun_warnings": rerun}
    if max_pages is not None:
        result.update(max_pages=max_pages, page_limit_exceeded=None if page_count is None else page_count > max_pages)
    return result
