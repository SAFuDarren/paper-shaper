"""Inspect BibTeX entry boundaries and field names without expanding TeX or BibTeX macros."""

from bisect import bisect_right
from collections import defaultdict
import re

ENTRY = re.compile(r"@([A-Za-z]+)\s*([({])")
FIELD = re.compile(r"\s*([A-Za-z][A-Za-z0-9_-]*)\s*=\s*(.*?)\s*\Z", re.S)
COMMENT = re.compile(r"(?<!\\)%")
EDITOR_TYPES = {"book", "proceedings", "collection", "inbook", "incollection",
                "mvbook", "mvcollection", "mvproceedings"}


def entry_parts(text, start, closing):
    fields, field_start, braces, quoted = [], start, 0, False
    cursor = start
    while cursor < len(text):
        char = text[cursor]
        if char == "\\":
            cursor += 2
            continue
        if char == '"' and not braces:
            quoted = not quoted
        elif char == "{":
            braces += 1
        elif char == "}" and braces:
            braces -= 1
        elif not braces and not quoted and char in {",", closing}:
            fields.append(text[field_start:cursor].strip())
            if char == closing:
                return fields, cursor + 1
            field_start = cursor + 1
        cursor += 1
    return (), len(text)


def entries(text):
    newlines = [row.start() for row in re.finditer("\n", text)]
    cursor = 0
    while match := ENTRY.search(text, cursor):
        line = bisect_right(newlines, match.start())
        start_of_line = newlines[line - 1] + 1 if line else 0
        if COMMENT.search(text[max(cursor, start_of_line):match.start()]):
            cursor = newlines[line] + 1 if line < len(newlines) else len(text)
            continue
        fields, cursor = entry_parts(text, match.end(), "}" if match[2] == "{" else ")")
        entry_type = match[1].casefold()
        if not fields or entry_type in {"comment", "preamble", "string"}:
            continue
        key = fields[0]
        if not key or re.search(r"\s", key):
            continue
        values = {}
        for field in fields[1:]:
            if item := FIELD.fullmatch(field):
                if item[2].strip('{}" \t\r\n'):
                    values[item[1].casefold()] = item[2]
        yield entry_type, key, line + 1, values


def inherited_fields(values, bibliography):
    fields = set()
    seen = set()
    while True:
        fields.update(values)
        parent = values.get("crossref", "").strip('{}" \t\r\n')
        if parent in seen or len(bibliography.get(parent, [])) != 1:
            return fields
        seen.add(parent)
        values = bibliography[parent][0][2]


def missing_core_fields(entry_type, present):
    missing = []
    if "author" not in present and not (entry_type in EDITOR_TYPES and "editor" in present):
        missing.append("author")
    if "title" not in present:
        missing.append("title")
    if "year" not in present and "date" not in present:
        missing.append("year")
    return missing


def inspect(files, paths, cited):
    bibliography = defaultdict(list)
    for path in paths:
        for entry_type, key, line, values in entries(files.read(path)):
            bibliography[key].append((entry_type, {"path": path, "line": line}, values))
    duplicates = [{"key": key, "locations": [location for _, location, _ in records]}
                  for key, records in sorted(bibliography.items()) if len(records) > 1]
    selected = set(bibliography) if "*" in cited else cited
    incomplete = []
    for key in sorted(selected & bibliography.keys()):
        for entry_type, location, values in bibliography[key]:
            missing = missing_core_fields(entry_type, inherited_fields(values, bibliography))
            if missing:
                incomplete.append({"key": key, **location, "missing_fields": missing})
    unused = sorted(bibliography.keys() - selected)
    return set(bibliography), {"duplicate_bib_keys": duplicates, "incomplete_bib_entries": incomplete,
                               "unused_bib_keys": unused}
