"""Checks for the generation templates in references/writing-craft.md (#93).

Contribution pointers are exact and may block the self-check. Theorem intuition and section purpose are heuristics:
each is reported once per check family as an advisory finding that never blocks. Standard library only.
"""
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path
import re

import ladder_scan as ls
import manuscript_audit as ma

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "writing-templates.json"
REGISTRY_PATH = ROOT / "config" / "reader-checks.json"
CONTRIBUTION_REFS = "check:template.contribution_refs"
THEOREM_INTUITION = "check:template.theorem_intuition"
SECTION_PURPOSE = "check:template.section_purpose"
TOP_SECTION_RE = re.compile(r"\\section\*?(?:\[[^\]]*\])?\s*\{")
ITEM_RE = re.compile(r"\\item\b")
PROOF_RE = re.compile(r"\s*\\begin\{proof\}.*?\\end\{proof\}", re.S)
BOUNDARY_RE = re.compile(r"\n\s*\n|\\(?:begin|end)\{[^}]+\}|\\(?:sub)*section\*?(?:\[[^\]]*\])?\s*\{[^}]*\}")
OPENING_STOP_RE = re.compile(r"\n\s*\n|\\(?:sub)*section\b|\\paragraph\b|\\begin\{|\\\[|\$\$")


def load_config():
    """Template check settings plus the registry rows (rule, layer, cost, severity) of the three checks."""
    settings = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))["checks"]
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8-sig"))["checks"]
    return settings, {cid: registry[cid] for cid in (CONTRIBUTION_REFS, THEOREM_INTUITION, SECTION_PURPOSE)}


class MainText:
    """Draft source in reading order across included files, with offsets mapped back to file lines."""

    def __init__(self, chunks):
        self.chunks, self.starts, parts = chunks, [], []
        self.appendix = None
        pos = 0
        for chunk in chunks:
            self.starts.append(pos)
            if self.appendix is None:
                found = ls.APPENDIX_RE.search(chunk["source"])
                if chunk["in_appendix_at_start"]:
                    self.appendix = pos
                elif found:
                    self.appendix = pos + found.start()
            parts.append(chunk["source"])
            pos += len(chunk["source"]) + 1
        self.text = "\n".join(parts)
        if self.appendix is None:
            self.appendix = len(self.text)

    def location(self, pos):
        index = bisect_right(self.starts, pos) - 1
        chunk = self.chunks[index]
        return {"path": chunk["path"], "line": chunk["start_line"] + self.text.count("\n", self.starts[index], pos)}

    def sections(self):
        """Top-level main-text sections with their body span."""
        matches = [m for m in TOP_SECTION_RE.finditer(self.text) if m.start() < self.appendix]
        out = []
        for index, match in enumerate(matches):
            title, body_start = ma.latex_group(self.text, match.end() - 1, "}")
            end = matches[index + 1].start() if index + 1 < len(matches) else self.appendix
            out.append({"title": ls._strip_latex_commands(title or ""), "start": match.start(),
                        "body_start": body_start, "end": max(body_start, end)})
        return out


def _weight(text):
    words, cjk, _ = ls._word_and_cjk_counts(ls.MATH_DISPLAY_RE.sub(" ", text))
    return words + cjk / 2.0


def _finding(cid, spec, location, message, fix_form, rule):
    return {"check_id": cid, "rule": rule, "layer": spec["layer"], "cost_quantity": spec["cost_quantity"],
            "severity": spec["severity"], "location": location, "message": message, "fix_form": fix_form}


def _family(cid, spec, locations, message, fix_form, rule):
    """One advisory finding for every instance of a heuristic check."""
    if not locations:
        return []
    row = _finding(cid, spec, locations[0], message.format(count=len(locations)), fix_form, rule)
    row.update(advisory=True, count=len(locations), locations=locations)
    return [row]


def contribution_refs(doc, settings, spec):
    """Every item of the introduction's contribution list points to where it is established."""
    intro_re = re.compile(settings["intro_section_titles"], re.I)
    cue_re = re.compile(settings["contribution_cue"], re.I)
    ref_re = re.compile(settings["ref_command"])
    intro = next((s for s in doc.sections() if intro_re.search(s["title"])), None)
    if intro is None:
        return []
    body = doc.text[intro["body_start"]:intro["end"]]
    window = int(settings["contribution_cue_window_chars"])
    for block in ls._extract_env_blocks(body, ("itemize", "enumerate")):
        if not cue_re.search(body[max(0, block["start"] - window):block["start"]]):
            continue
        offset = intro["body_start"] + block["end"] - len("\\end{%s}" % block["env"]) - len(block["body"])
        marks = list(ITEM_RE.finditer(block["body"]))
        findings = []
        for number, mark in enumerate(marks, 1):
            stop = marks[number].start() if number < len(marks) else len(block["body"])
            item = block["body"][mark.end():stop]
            if ref_re.search(item):
                continue
            snippet = ls._strip_latex_commands(item)[:80]
            findings.append(_finding(
                CONTRIBUTION_REFS, spec, doc.location(offset + mark.start()),
                f"Contribution {number} has no \\ref to the section, theorem or experiment that establishes it: "
                f"\"{snippet}\".",
                "Add a pointer to this item, e.g. (Section~\\ref{sec:...}) or (Theorem~\\ref{thm:...}), naming where "
                "the contribution is established; drop the item if nothing in the paper establishes it.",
                "craft-template-contributions"))
        return findings
    return []


def theorem_intuition(doc, settings, spec):
    """Main-text theorems need a plain-language paragraph just before them or just after the proof."""
    envs = tuple(settings["main_theorem_envs"])
    minimum = float(settings["theorem_intuition_min_words"])
    misses = []
    for section in doc.sections():
        body = doc.text[section["body_start"]:section["end"]]
        for block in ls._extract_env_blocks(body, envs):
            before = [p for p in BOUNDARY_RE.split(ls.MATH_DISPLAY_RE.sub(" ", body[:block["start"]])) if p and p.strip()]
            rest = body[block["end"]:]
            proof = PROOF_RE.match(rest)
            rest = rest[proof.end():] if proof else rest
            after = [p for p in BOUNDARY_RE.split(ls.MATH_DISPLAY_RE.sub(" ", rest)) if p and p.strip()]
            near = [before[-1] if before else "", after[0] if after else ""]
            if max(_weight(text) for text in near) < minimum:
                misses.append(doc.location(section["body_start"] + block["start"]))
    return _family(
        THEOREM_INTUITION, spec, misses,
        "{count} main-text theorem(s) have no plain-language intuition next to them (heuristic; advisory).",
        "Before each listed theorem, add two plain sentences on what it says and why it should hold; after it, "
        "name the key proof move (references/writing-craft.md, craft-template-theorem).",
        "craft-template-theorem")


def section_purpose(doc, settings, spec):
    """Each main-text section opens with a prose sentence before any subsection, display or environment."""
    skip_re = re.compile(settings["skip_section_titles"], re.I)
    minimum = float(settings["section_purpose_min_words"])
    misses = []
    for section in doc.sections():
        if skip_re.search(section["title"]):
            continue
        head = ls.LABEL_TOKEN_RE.sub(" ", doc.text[section["body_start"]:section["end"]]).lstrip()
        opening = OPENING_STOP_RE.split(head, 1)[0]
        sentences = ls._split_sentences(opening)
        if not sentences or _weight(sentences[0]) < minimum:
            misses.append(doc.location(section["start"]))
    return _family(
        SECTION_PURPOSE, spec, misses,
        "{count} section(s) open without a purpose sentence (heuristic; advisory).",
        "Open each listed section with one sentence stating what it establishes and why the reader needs it, "
        "before its first subsection, display or environment.",
        "craft-template-intro")


def check(root, tex_paths, *, files=None):
    """Run the template checks on a LaTeX draft."""
    settings, specs = load_config()
    doc = MainText(ls.traverse_latex(root, tex_paths, files=files if files is not None else ma.Files(root)))
    findings = (contribution_refs(doc, settings, specs[CONTRIBUTION_REFS])
                + theorem_intuition(doc, settings, specs[THEOREM_INTUITION])
                + section_purpose(doc, settings, specs[SECTION_PURPOSE]))
    return {"version": "1", "findings": findings, "counts_by_check": dict(Counter(f["check_id"] for f in findings)),
            "blocking_checks": [CONTRIBUTION_REFS]}
