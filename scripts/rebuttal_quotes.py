"""Compare the displayed reviewer words with pinned request passages."""

import re
import unicodedata

from research_map import keyed, require
from workflow_state import nonempty

LINE_MARKUP = re.compile(r"^\s*(?:>\s*)*(?:(?:\d+[.)]|[-*+])\s+)?")
EMPHASIS = re.compile(r"(?<!\w)(\*{1,2}|_{1,2})(\S(?:.*?\S)?)\1(?!\w)")


def normalized(text):
    """Wrap, indent and number quotations freely. Preserve punctuation and words."""
    lines = [LINE_MARKUP.sub("", line) for line in unicodedata.normalize("NFC", text).splitlines()]
    return " ".join(EMPHASIS.sub(r"\2", " ".join(lines)).split())


def word_character(char):
    """Use word boundaries for alphabetic scripts and numbers. CJK has no interword spacing."""
    if not char:
        return False
    if char == "_" or char.isdigit() or unicodedata.category(char).startswith("M"):
        return True
    return char.isalpha() and not unicodedata.name(char, "").startswith(("CJK", "HIRAGANA", "KATAKANA", "HANGUL"))


def split_word(text, index):
    return 0 < index < len(text) and word_character(text[index - 1]) and word_character(text[index])


def marked_redaction(original, excerpt):
    """A marked omission removes source text while leaving the remaining words in order."""
    parts = excerpt.split("[…]") if "[…]" in excerpt else excerpt.split("[...]")
    if len(parts) < 2 or not any(p.strip() for p in parts):
        return False
    # Check each literal fragment in order. An empty first or last part permits a prefix
    # or suffix omission. The marker must remove at least one source character.
    cursor = 0
    for index, part in enumerate(parts):
        if not part.strip():
            if index not in (0, len(parts) - 1):
                return False
            continue
        fragment = part.strip()
        found = None
        for match in re.finditer(re.escape(fragment), original[cursor:]):
            lo, hi = cursor + match.start(), cursor + match.end()
            if split_word(original, lo) or split_word(original, hi):
                continue
            if (index == 0 and lo != 0) or (index > 0 and not original[cursor:lo].strip()):
                continue
            found = hi
            break
        if found is None:
            return False
        cursor = found
    return cursor == len(original) if parts[-1].strip() else bool(original[cursor:].strip())


def check(row, originals):
    """Verify the visible comment field, with optional reasoned marked omissions."""
    ids = row["request_ids"]
    comment = row.get("comment")
    if not nonempty(comment):
        return "unverified"
    if "clarification" in row:
        require(nonempty(row["clarification"]), "clarification needs separately marked text")
    proposals = row.get("request_quotes")
    if proposals is None:
        expected = "\n".join(originals[rid]["text"] for rid in ids)
        return "verified" if normalized(comment) == normalized(expected) else "mismatch"
    anchors = keyed(proposals, "request quotes")
    require(set(anchors) == set(ids), "supply one quote for each mapped original request")
    displayed = []
    redacted = False
    for rid in ids:
        anchor = anchors[rid]
        text = anchor.get("text")
        require(nonempty(text), rid + ": quote cannot be empty")
        displayed.append(text)
        original, proposed = normalized(originals[rid]["text"]), normalized(text)
        if original == proposed:
            continue
        if not nonempty(anchor.get("omission_basis")) or not marked_redaction(original, proposed):
            return "mismatch"
        redacted = True
    if normalized(comment) != normalized("\n".join(displayed)):
        return "mismatch"
    return "redacted" if redacted else "verified"
