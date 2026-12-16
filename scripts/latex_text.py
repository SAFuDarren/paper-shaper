"""LaTeX text for reader views and independent prose-only metrics."""
import re

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'-]*")
ABBREV_RE = re.compile(
    r"\b(?:Fig|Figs|Tab|Tabs|Sec|Secs|Eq|Eqs|Ref|Refs|Prop|Thm|Lem|Def|App|No|Dr|Prof|vs|etc|cf|al|e\.g|i\.e)\.",
    re.I,
)
SENTENCE_SPLIT_RE = re.compile(r"(?:[.!?]+(?:\s+|$)|[。！？]+)")
MATH_DISPLAY_RE = re.compile(
    r"\\begin\{(equation|align|gather|multline|flalign|eqnarray)\*?\}.*?\\end\{\1\*?\}|\\\[.*?\\\]|\$\$.*?\$\$",
    re.S,
)
INLINE_MATH_RE = re.compile(r"(?<!\\)\$[^$\n]+(?<!\\)\$|\\\(.*?\\\)", re.S)
REF_TOKEN_RE = re.compile(r"\\(?:eq|page|auto|C|c|sub)?ref\*?\s*\{([^{}]+)\}")
CITE_TOKEN_RE = re.compile(r"\\(?:cite\w*|nocite)\*?(?:\s*\[[^\]]*\])*\s*\{([^{}]+)\}")
LABEL_TOKEN_RE = re.compile(r"\\label\s*\{([^{}]+)\}")


def _strip_latex_commands(text):
    text = MATH_DISPLAY_RE.sub(" ", text)
    text = INLINE_MATH_RE.sub(" ", text)
    text = REF_TOKEN_RE.sub(" ", text)
    text = CITE_TOKEN_RE.sub(" ", text)
    text = LABEL_TOKEN_RE.sub(" ", text)
    text = re.sub(r"\\(?:textbf|textit|emph|texttt|textrm|underline|textsc|paragraph)\s*\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\[A-Za-z@]+\*?(?:\[[^\]]*\])?", " ", text)
    text = re.sub(r"[{}~]", " ", text)
    return " ".join(text.split())


def reader_text(text, *, lead=False):
    """Keep mathematical conditions intact for readers, separately from prose metrics."""
    formulas = []

    def mask(match):
        formulas.append(match.group())
        return f"\x00{len(formulas) - 1}\x00"

    text = text.replace("\x00", "")
    text = INLINE_MATH_RE.sub(mask, MATH_DISPLAY_RE.sub(mask, text))
    if lead:
        sentences = _split_sentences(text)
        text = sentences[0] if sentences else ""
    else:
        text = _strip_latex_commands(text)
    return re.sub(r"\x00(\d+)\x00", lambda m: formulas[int(m.group(1))], text)


def _word_and_cjk_counts(text):
    cleaned = _strip_latex_commands(text)
    cjk = len(CJK_RE.findall(cleaned))
    words = len(WORD_RE.findall(cleaned))
    return words, cjk, cleaned


def _split_sentences(text):
    cleaned = _strip_latex_commands(text)
    if not cleaned:
        return []
    protected = ABBREV_RE.sub(lambda m: m.group(0).replace(".", "\x01"), cleaned)
    parts = [p.replace("\x01", ".").strip() for p in SENTENCE_SPLIT_RE.split(protected) if p.strip()]
    return parts
