"""Extract the L0-L4 compression ladder and measure reader cost on LaTeX drafts (#58)."""

from bisect import bisect_right
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

import manuscript_audit as ma

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "config" / "reader-checks.json"

ANCHOR_SENTINEL = "\x00PS_ANCHOR\x00"
CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'-]*")
ABBREV_RE = re.compile(
    r"\b(?:Fig|Figs|Tab|Tabs|Sec|Secs|Eq|Eqs|Ref|Refs|Prop|Thm|Lem|Def|App|No|Dr|Prof|vs|etc|cf|al|e\.g|i\.e)\.",
    re.I,
)
SENTENCE_SPLIT_RE = re.compile(r"(?:[.!?]+(?:\s+|$)|[。！？]+)")
SECTION_RE = re.compile(r"\\(section|subsection|subsubsection)\*?(?:\[[^\]]*\])?\s*\{")
APPENDIX_RE = re.compile(r"\\appendix\b")
MATH_DISPLAY_RE = re.compile(
    r"\\begin\{(equation|align|gather|multline|flalign|eqnarray)\*?\}.*?\\end\{\1\*?\}|\\\[.*?\\\]|\$\$.*?\$\$",
    re.S,
)
INLINE_MATH_RE = re.compile(r"(?<!\\)\$[^$\n]+(?<!\\)\$|\\\(.*?\\\)", re.S)
SI_NUM_RE = re.compile(r"\\(?:SI|num)\s*(?:\[[^\]]*\])?\s*\{([^{}]+)\}")
REF_TOKEN_RE = re.compile(r"\\(?:eq|page|auto|C|c|sub)?ref\*?\s*\{([^{}]+)\}")
CITE_TOKEN_RE = re.compile(r"\\(?:cite\w*|nocite)\*?(?:\s*\[[^\]]*\])*\s*\{([^{}]+)\}")
LABEL_TOKEN_RE = re.compile(r"\\label\s*\{([^{}]+)\}")
PLAIN_NUM_RE = re.compile(r"(?<![A-Za-z0-9_\\])-?\d+(?:\.\d+)?%?(?![A-Za-z0-9_])")
CTX_NUM_PREFIX_RE = re.compile(
    r"(?:Section|Sec\.|Fig(?:ure)?\.?|Table|Tab\.|Eq(?:uation)?\.?|Theorem|Lemma|Proposition|Assumption|"
    r"Definition|Step|Pass|Appendix|第|图|表|公式|定理|引理|命题|假设|定义|附录)\s*$",
    re.I,
)
CAUSAL_LIST_RE = re.compile(
    r"\b(?:because|therefore|thus|hence|consequently|as a result|leads? to|causes?)\b|(?:因为|因此|所以|导致|从而|进而)",
    re.I,
)
RESULT_REF_LEAD_RE = re.compile(
    r"^(?:(?:In\s+)?(?:Fig(?:ure)?\.?|Table|Tab\.?)\s*~?\s*\\(?:auto|C|c)?ref\*?\{[^}]+\}\s*,?\s*"
    r"(?:shows?|presents?|displays?|illustrates?|summarizes?|reports?|plots?|lists?|depicts?|gives?|we\s+(?:show|present|report|list))\b"
    r"|图\s*~?\s*\\(?:auto|C|c)?ref\*?\{[^}]+\}\s*(?:展示|显示|给出|描绘|列出)"
    r"|表\s*~?\s*\\(?:auto|C|c)?ref\*?\{[^}]+\}\s*(?:展示|显示|给出|汇总|列出))",
    re.I,
)
DESCRIPTIVE_CAPTION_LEAD_RE = re.compile(
    r"^(?:(?:A|An|The)\s+)?(?:illustration|schematic|overview|plot|graph|diagram|comparison|summary|visualization|table|results?)\s+of\b"
    r"|^(?:关于|示意图|流程图|对比图|结果表)|(?:的示意图|的对比图|的结果表|的流程图)$",
    re.I,
)
THEOREM_ENVS = ("theorem", "thm", "proposition", "prop", "lemma", "lem", "corollary", "cor", "conjecture")
PREMISE_ENVS = ("assumption", "assump", "definition", "defn", "condition")
PREMISE_PREFIXES = ("assump:", "asm:", "def:", "defn:", "cond:")
FLOAT_ENVS = ("figure", "figure*", "table", "table*")
LIST_ENVS = ("itemize", "enumerate", "description")
ROADMAP_RE = re.compile(
    r"\b(?:organized as follows|remainder of|rest of this paper|outline of|section\s+by\s+section)\b|结构如下|其余部分|本文安排",
    re.I,
)
LOG_OUTPUT_PAGES_RE = re.compile(r"Output written on .*?\((\d+)\s+pages?", re.I)
LOG_PAGE_SHIPOUT_RE = re.compile(r"\[(\d+)(?:\s|\]|\{)")
INCLUDE_CMD_RE = re.compile(r"\\(input|include)\s*\{([^{}]+)\}")

SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}


def load_defaults():
    if REGISTRY_PATH.is_file():
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8")).get("defaults", {})
    return {}


def _line_offsets(text):
    return [m.start() for m in re.finditer("\n", text)]


def _line_no(offsets, pos):
    return 1 + bisect_right(offsets, pos)


def traverse_latex(root, tex_paths, files=None):
    """Depth-first literal include traversal returning ordered chunks in reading order (reused by #59)."""
    files = files if files is not None else ma.Files(root)
    visited = set()
    chunks = []
    state = {"in_appendix": False}

    def emit_chunk(path, start_line, segment, in_app_start):
        if not segment:
            return
        seg_offsets = _line_offsets(segment)
        app_m = APPENDIX_RE.search(segment)
        app_line = (start_line + _line_no(seg_offsets, app_m.start()) - 1) if app_m else None
        chunks.append({
            "path": path,
            "start_line": start_line,
            "source": segment,
            "in_appendix_at_start": in_app_start,
            "appendix_line": app_line,
        })
        if app_m is not None:
            state["in_appendix"] = True

    def visit(tpath):
        if tpath in visited or Path(tpath).suffix.lower() != ".tex":
            return
        if files.fingerprint(tpath) is None:
            return
        visited.add(tpath)
        source = ma.latex_source(files.read(tpath))
        offsets = _line_offsets(source)
        cursor = 0
        for match in INCLUDE_CMD_RE.finditer(source):
            resolved = ma.resolve_latex_target(files, tpath, match.group(2).strip(), (".tex",))
            if not resolved or resolved in visited:
                continue
            before = source[cursor:match.start()]
            emit_chunk(tpath, _line_no(offsets, cursor), before, state["in_appendix"])
            visit(resolved)
            cursor = match.end()
        tail = source[cursor:]
        emit_chunk(tpath, _line_no(offsets, cursor), tail, state["in_appendix"])

    for tpath in tex_paths:
        visit(tpath)
    return chunks


def checked_tex_files(chunks):
    seen = []
    for ch in chunks:
        if ch["path"] not in seen:
            seen.append(ch["path"])
    return seen


def parse_aux(root, aux_path, files=None):
    """Read label -> {number, page} from an existing .aux file without running TeX."""
    if not aux_path:
        return {}
    files = files if files is not None else ma.Files(root)
    text = files.read(aux_path)
    labels = {}
    pos = 0
    marker = "\\newlabel{"
    while True:
        idx = text.find(marker, pos)
        if idx < 0:
            break
        key, after_key = ma.latex_group(text, idx + len("\\newlabel"), "}")
        if key is None or after_key >= len(text) or text[after_key] != "{":
            pos = idx + len(marker)
            continue
        payload, after_payload = ma.latex_group(text, after_key, "}")
        pos = after_payload if after_payload > idx else idx + len(marker)
        if not payload:
            continue
        p_idx = 0
        while p_idx < len(payload) and payload[p_idx].isspace():
            p_idx += 1
        if p_idx >= len(payload) or payload[p_idx] != "{":
            continue
        number, p_idx = ma.latex_group(payload, p_idx, "}")
        while p_idx < len(payload) and payload[p_idx].isspace():
            p_idx += 1
        if p_idx >= len(payload) or payload[p_idx] != "{":
            continue
        page, _ = ma.latex_group(payload, p_idx, "}")
        page_str = (page or "").strip()
        page_num = int(page_str) if page_str.isdigit() else None
        labels[key.strip()] = {"number": (number or "").strip(), "page": page_num}
    return labels


def parse_build_log_pages(root, build_log_path, files=None):
    """Extract total page count from an existing TeX build log without running TeX."""
    if not build_log_path:
        return None
    files = files if files is not None else ma.Files(root)
    if files.fingerprint(build_log_path) is None:
        return None
    text = files.read(build_log_path)
    m = LOG_OUTPUT_PAGES_RE.search(text)
    if m:
        return int(m.group(1))
    shipouts = [int(x) for x in LOG_PAGE_SHIPOUT_RE.findall(text)]
    return max(shipouts) if shipouts else None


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


def _extract_env_blocks(source, env_names):
    """Extract environments with start/end character offsets and 1-based line offsets."""
    offsets = _line_offsets(source)
    pattern = re.compile(r"\\begin\{(" + "|".join(re.escape(n) for n in env_names) + r")\}")
    blocks = []
    pos = 0
    while True:
        match = pattern.search(source, pos)
        if not match:
            break
        env = match.group(1)
        end_tag = f"\\end{{{env}}}"
        end_idx = source.find(end_tag, match.end())
        if end_idx < 0:
            break
        body = source[match.end():end_idx]
        blocks.append({
            "env": env,
            "start": match.start(),
            "end": end_idx + len(end_tag),
            "line": _line_no(offsets, match.start()),
            "end_line": _line_no(offsets, end_idx),
            "body": body,
        })
        pos = end_idx + len(end_tag)
    return blocks


def _extract_prose_numbers(paragraph):
    """Count numbers in prose excluding math, labels, refs, years, and section/fig indices."""
    numbers = []
    for m in SI_NUM_RE.finditer(paragraph):
        val = m.group(1).strip()
        if PLAIN_NUM_RE.search(val):
            numbers.append(val)
    stripped = SI_NUM_RE.sub(" ", paragraph)
    stripped = MATH_DISPLAY_RE.sub(" ", stripped)
    stripped = INLINE_MATH_RE.sub(" ", stripped)
    stripped = REF_TOKEN_RE.sub(" ", stripped)
    stripped = CITE_TOKEN_RE.sub(" ", stripped)
    stripped = LABEL_TOKEN_RE.sub(" ", stripped)
    for m in PLAIN_NUM_RE.finditer(stripped):
        token = m.group(0)
        prefix = stripped[max(0, m.start() - 24):m.start()]
        if CTX_NUM_PREFIX_RE.search(prefix):
            continue
        bare = token.rstrip("%")
        if bare.isdigit() and len(bare) == 4 and 1900 <= int(bare) <= 2099:
            continue
        numbers.append(token)
    return numbers


def _table_dimensions_and_numbers(body):
    tab_blocks = _extract_env_blocks(body, ("tabular", "tabular*", "tabularx"))
    if not tab_blocks:
        return 0, 0, []
    t_body = tab_blocks[0]["body"]
    idx = 0
    while idx < len(t_body) and t_body[idx].isspace():
        idx += 1
    if idx < len(t_body) and t_body[idx] == "{":
        _, idx = ma.latex_group(t_body, idx, "}")
    if tab_blocks[0]["env"] in {"tabular*", "tabularx"}:
        while idx < len(t_body) and t_body[idx].isspace():
            idx += 1
        if idx < len(t_body) and t_body[idx] == "{":
            _, idx = ma.latex_group(t_body, idx, "}")
    content = t_body[idx:]
    raw_rows = [r.strip() for r in re.split(r"\\\\", content)]
    rows = []
    nums = []
    for raw in raw_rows:
        cleaned = re.sub(
            r"\\(?:toprule|midrule|bottomrule|hline|cline\{[^}]*\}|cmidrule(?:\([^)]*\))?\{[^}]*\})",
            "",
            raw,
        ).strip()
        if not cleaned or (cleaned.startswith("\\") and "&" not in cleaned):
            continue
        cells = [c.strip() for c in cleaned.split("&")]
        if any(cells):
            rows.append(cells)
            for cell in cells:
                nums.extend(_extract_prose_numbers(cell))
    col_count = max((len(r) for r in rows), default=0)
    return len(rows), col_count, nums


def _extract_caption(body):
    for _, content, _ in ma.latex_arguments(body, {"caption"}):
        return content
    return None


def _paragraphs_from_piece(piece_text, start_line):
    """Split a section piece into prose paragraphs and visual-anchor markers with exact line numbers."""
    masked = piece_text
    for env in (*FLOAT_ENVS, *LIST_ENVS, *THEOREM_ENVS, *PREMISE_ENVS, "abstract", "tabular", "tabular*", "tabularx"):
        for blk in reversed(_extract_env_blocks(masked, (env,))):
            nlines = len(masked[blk["start"]:blk["end"]].splitlines())
            replacement = ANCHOR_SENTINEL + ("\n" * max(0, nlines - 1))
            masked = masked[:blk["start"]] + replacement + masked[blk["end"]:]

    items = []
    buf = []
    buf_start = start_line
    skip_cmds = (
        "\\section", "\\subsection", "\\subsubsection", "\\begin{document}", "\\end{document}",
        "\\maketitle", "\\appendix", "\\bibliography", "\\bibliographystyle", "\\documentclass",
        "\\usepackage", "\\title", "\\author", "\\date", "\\newcommand", "\\renewcommand",
    )
    for offset, line in enumerate(masked.splitlines()):
        stripped = line.strip()
        if ANCHOR_SENTINEL in stripped:
            if buf:
                items.append(("para", buf_start, "\n".join(buf)))
                buf = []
            items.append(("anchor", start_line + offset, ""))
        elif not stripped or stripped.startswith(skip_cmds):
            if buf:
                items.append(("para", buf_start, "\n".join(buf)))
                buf = []
        else:
            if not buf:
                buf_start = start_line + offset
            buf.append(line)
    if buf:
        items.append(("para", buf_start, "\n".join(buf)))
    return items


def _finding(check_id, rule, layer, cost_quantity, severity, location, message, fix_form):
    return {
        "check_id": check_id,
        "rule": rule,
        "layer": layer,
        "cost_quantity": cost_quantity,
        "severity": severity,
        "location": location,
        "message": message,
        "fix_form": fix_form,
    }


def scan(root, tex_paths, *, aux_path=None, build_log_path=None, notation_ledger=None,
         attention_budget=None, thresholds=None, column_mode="two_col",
         skim_path="auto", max_findings=None, all_findings=False, files=None):
    """Run read-only compression-ladder extraction and reader-cost scan."""
    files = files if files is not None else ma.Files(root)
    cfg = {**load_defaults(), **(thresholds or {})}
    if max_findings is None:
        max_findings = int(cfg.get("findings_shown_default", 10))

    aux_labels = parse_aux(root, aux_path, files=files) if aux_path else {}
    has_aux = bool(aux_labels)
    total_pages = parse_build_log_pages(root, build_log_path, files=files)
    if total_pages is None and aux_labels:
        aux_pages = [v["page"] for v in aux_labels.values() if v.get("page") is not None]
        total_pages = max(aux_pages) if aux_pages else None

    chunks = traverse_latex(root, tex_paths, files=files)
    findings = []

    title_rec = None
    abstract_rec = None
    contributions = []
    sections = []
    displays = []
    theorems = []
    lead_sentences = []
    conclusion_rec = None

    section_labels = {}
    premise_labels = {}
    float_labels = {}
    all_refs_ordered = []
    float_first_ref = {}
    table_and_caption_numbers = set()
    preamble_macros = set()

    # Pass 1: Reading-order extraction across all included chunks
    current_sec_idx = -1
    for ch in chunks:
        path = ch["path"]
        source = ch["source"]
        base_line = ch["start_line"]
        offsets = _line_offsets(source)
        app_line = ch["appendix_line"]

        def abs_line(pos):
            return base_line + _line_no(offsets, pos) - 1

        def in_app(line_no):
            if ch["in_appendix_at_start"]:
                return True
            return app_line is not None and line_no >= app_line

        for m in re.finditer(r"\\(?:re)?newcommand\*?\s*\{\\([A-Za-z@]+)\}", source):
            preamble_macros.add("\\" + m.group(1))

        if title_rec is None:
            for _, content, rel_line in ma.latex_arguments(source, {"title"}):
                title_rec = {"path": path, "line": base_line + rel_line - 1, "text": _strip_latex_commands(content)}
                break

        for blk in _extract_env_blocks(source, ("abstract",)):
            if abstract_rec is None:
                abstract_rec = {
                    "path": path,
                    "line": base_line + blk["line"] - 1,
                    "text": _strip_latex_commands(blk["body"]),
                }

        sec_matches = list(SECTION_RE.finditer(source))
        slices = []
        if sec_matches:
            if sec_matches[0].start() > 0:
                slices.append((None, base_line, source[:sec_matches[0].start()]))
            for idx, sm in enumerate(sec_matches):
                title_text, after_brace = ma.latex_group(source, sm.end() - 1, "}")
                next_start = sec_matches[idx + 1].start() if idx + 1 < len(sec_matches) else len(source)
                body_text = source[after_brace:next_start]
                sec_line = abs_line(sm.start())
                slices.append(({
                    "level": sm.group(1),
                    "title": _strip_latex_commands(title_text or ""),
                    "path": path,
                    "line": sec_line,
                    "in_appendix": in_app(sec_line),
                    "pieces": [],
                }, abs_line(after_brace), body_text))
        else:
            slices.append((None, base_line, source))

        for header, body_start_line, body_text in slices:
            if header is not None:
                current_sec_idx += 1
                header["index"] = current_sec_idx
                sections.append(header)
            sec_idx = current_sec_idx
            if sec_idx >= 0:
                sections[sec_idx]["pieces"].append({
                    "path": path,
                    "start_line": body_start_line,
                    "text": body_text,
                    "in_appendix": in_app(body_start_line),
                })

            # Section labels (near header start or prefixed sec:)
            if sec_idx >= 0:
                for lm in LABEL_TOKEN_RE.finditer(body_text):
                    lbl = lm.group(1).strip()
                    if lbl.startswith("sec:") or (header is not None and lm.start() < 120):
                        section_labels.setdefault(lbl, {
                            "section_index": sec_idx,
                            "path": path,
                            "line": body_start_line + body_text.count("\n", 0, lm.start()),
                            "page": aux_labels.get(lbl, {}).get("page"),
                        })

            # Premise environments and prefixed labels
            for blk in _extract_env_blocks(body_text, PREMISE_ENVS):
                for lm in LABEL_TOKEN_RE.finditer(blk["body"]):
                    lbl = lm.group(1).strip()
                    premise_labels[lbl] = {
                        "section_index": sec_idx,
                        "path": path,
                        "line": body_start_line + blk["line"] - 1,
                        "page": aux_labels.get(lbl, {}).get("page"),
                    }
            for lm in LABEL_TOKEN_RE.finditer(body_text):
                lbl = lm.group(1).strip()
                if lbl.startswith(PREMISE_PREFIXES) and lbl not in premise_labels:
                    premise_labels[lbl] = {
                        "section_index": sec_idx,
                        "path": path,
                        "line": body_start_line + body_text.count("\n", 0, lm.start()),
                        "page": aux_labels.get(lbl, {}).get("page"),
                    }

            # Theorem-like displays
            for blk in _extract_env_blocks(body_text, THEOREM_ENVS):
                tline = body_start_line + blk["line"] - 1
                lbl_m = LABEL_TOKEN_RE.search(blk["body"])
                lbl = lbl_m.group(1).strip() if lbl_m else None
                theorems.append({
                    "env": blk["env"],
                    "label": lbl,
                    "path": path,
                    "line": tline,
                    "section_index": sec_idx,
                    "in_appendix": in_app(tline),
                    "page": aux_labels.get(lbl, {}).get("page") if lbl else None,
                    "text": _strip_latex_commands(blk["body"])[:400],
                })

            # Floats (figures and tables)
            for blk in _extract_env_blocks(body_text, FLOAT_ENVS):
                env = blk["env"]
                kind = "figure" if env.startswith("figure") else "table"
                fline = body_start_line + blk["line"] - 1
                f_in_app = in_app(fline)
                caption_raw = _extract_caption(blk["body"])
                caption_sents = _split_sentences(caption_raw) if caption_raw else []
                subfig_blocks = _extract_env_blocks(blk["body"], ("subfigure", "subtable"))
                sub_labels = []
                for sb in subfig_blocks:
                    for lm in LABEL_TOKEN_RE.finditer(sb["body"]):
                        sub_labels.append(lm.group(1).strip())
                all_lbls = [lm.group(1).strip() for lm in LABEL_TOKEN_RE.finditer(blk["body"])]
                main_lbls = [l for l in all_lbls if l not in sub_labels]
                main_lbl = main_lbls[0] if main_lbls else (all_lbls[0] if all_lbls else None)
                graphics_count = len(list(ma.latex_arguments(blk["body"], {"includegraphics"})))
                rows, cols, tnums = _table_dimensions_and_numbers(blk["body"]) if kind == "table" else (0, 0, [])
                cap_nums = _extract_prose_numbers(caption_raw or "")
                for n in (*tnums, *cap_nums):
                    if "." in n or "%" in n or (n.lstrip("-").isdigit() and abs(int(n)) >= 10):
                        table_and_caption_numbers.add(n)
                rec = {
                    "kind": kind,
                    "env": env,
                    "label": main_lbl,
                    "sub_labels": sub_labels,
                    "path": path,
                    "line": fline,
                    "section_index": sec_idx,
                    "in_appendix": f_in_app,
                    "page": aux_labels.get(main_lbl, {}).get("page") if main_lbl else None,
                    "caption": _strip_latex_commands(caption_raw) if caption_raw else None,
                    "caption_first_sentence": caption_sents[0] if caption_sents else None,
                    "caption_sentences": len(caption_sents),
                    "graphics_count": graphics_count,
                    "table_rows": rows,
                    "table_cols": cols,
                    "table_numbers": len(tnums),
                    "order_index": len(displays),
                }
                displays.append(rec)
                if main_lbl:
                    float_labels[main_lbl] = rec

            # References in reading order
            for rm in REF_TOKEN_RE.finditer(body_text):
                rline = body_start_line + body_text.count("\n", 0, rm.start())
                for key in rm.group(1).split(","):
                    key = key.strip()
                    if key:
                        all_refs_ordered.append({
                            "key": key,
                            "path": path,
                            "line": rline,
                            "section_index": sec_idx,
                            "in_appendix": in_app(rline),
                        })
                        if key not in float_first_ref:
                            float_first_ref[key] = {
                                "section_index": sec_idx,
                                "path": path,
                                "line": rline,
                                "order": len(all_refs_ordered),
                            }

    # Contribution list and conclusion extraction across complete sections
    for sec in sections:
        full_body = "\n".join(p["text"] for p in sec["pieces"])
        if sec["index"] <= 1 and not contributions and re.search(r"intro|overview|引言|绪论", sec["title"], re.I):
            for piece in sec["pieces"]:
                for lb in _extract_env_blocks(piece["text"], ("itemize", "enumerate")):
                    items = [_strip_latex_commands(it) for it in re.split(r"\\item\b", lb["body"])[1:]]
                    if items:
                        contributions.extend(
                            {"path": piece["path"], "line": piece["start_line"] + lb["line"] - 1, "text": it[:240]}
                            for it in items if it
                        )
                        break
                if contributions:
                    break
        if not sec["in_appendix"] and re.search(r"\b(?:conclusion|conclusions|summary|discussion)\b|结论|总结", sec["title"], re.I):
            conclusion_rec = {
                "path": sec["path"],
                "line": sec["line"],
                "title": sec["title"],
                "text": _strip_latex_commands(full_body)[:600],
            }

    # Pass 2: Section & paragraph load metrics
    words_per_line = float(
        cfg.get("words_per_rendered_line_two_col", 11)
        if column_mode == "two_col"
        else cfg.get("words_per_rendered_line_one_col", 22)
    )
    cjk_per_line = float(cfg.get("cjk_chars_per_rendered_line_two_col", 22))
    max_para_lines = float(cfg.get("lines_per_paragraph", 12))
    max_prose_nums = int(cfg.get("numbers_per_prose_paragraph", 4))
    max_short_run = int(cfg.get("consecutive_short_paragraphs", 3))
    short_para_max_sents = int(cfg.get("short_paragraph_max_sentences", 2))
    max_list_share = float(cfg.get("list_word_share_pct", 40))
    max_math_run = int(cfg.get("consecutive_display_equations", 3))
    max_share_ratio = float(cfg.get("section_share_over_budget_ratio", 1.5))
    max_premise_pages = int(cfg.get("premise_distance_pages", 2))
    max_premise_secs = int(cfg.get("premise_distance_sections_without_aux", 1))
    max_new_symbols = int(cfg.get("new_symbols_per_section", 8))

    tracked_symbols = set(preamble_macros)
    if notation_ledger and isinstance(notation_ledger.get("entries"), list):
        for entry in notation_ledger["entries"]:
            sym = entry.get("symbol")
            if isinstance(sym, str) and sym.strip():
                tracked_symbols.add(sym.strip())
    seen_symbols = set()

    section_stats = []
    for sec in sections:
        is_app = sec["in_appendix"]
        full_body = "\n".join(p["text"] for p in sec["pieces"])
        w_total, cjk_total, _ = _word_and_cjk_counts(full_body)
        effective_units = w_total + cjk_total / 2.0

        # List word share & causal list items
        list_units = 0.0
        for piece in sec["pieces"]:
            for lb in _extract_env_blocks(piece["text"], LIST_ENVS):
                lw, lc, _ = _word_and_cjk_counts(lb["body"])
                list_units += lw + lc / 2.0
                if not is_app:
                    for item in re.split(r"\\item\b", lb["body"])[1:]:
                        cleaned_item = _strip_latex_commands(item)
                        if CAUSAL_LIST_RE.search(cleaned_item):
                            findings.append(_finding(
                                "check:l3.list_causal", "craft-l1", "L3", "momentary_load", "medium",
                                {"path": piece["path"], "line": piece["start_line"] + lb["line"] - 1},
                                f"List item contains causal connective: {cleaned_item[:90]}",
                                "Convert causal chains from list items into connected prose.",
                            ))
        list_share_pct = (100.0 * list_units / effective_units) if effective_units > 0 else 0.0
        if not is_app and effective_units >= 20 and list_share_pct > max_list_share:
            findings.append(_finding(
                "check:l3.list_share", "craft-l1", "L3", "momentary_load", "medium",
                {"path": sec["path"], "line": sec["line"]},
                f"Section '{sec['title']}' has {list_share_pct:.1f}% of words inside lists (limit {max_list_share:.0f}%).",
                "Keep lists for parallel items only and move explanations into paragraphs.",
            ))

        # New symbols introduced in this section
        new_syms = []
        for sym in sorted(tracked_symbols - seen_symbols):
            if sym.startswith("\\"):
                found_sym = re.search(re.escape(sym) + r"(?![A-Za-z@])", full_body) is not None
            else:
                found_sym = sym in full_body
            if found_sym:
                new_syms.append(sym)
                seen_symbols.add(sym)
        if not is_app and len(new_syms) > max_new_symbols:
            findings.append(_finding(
                "check:l3.new_symbols_per_section", "craft-l3-paragraphs", "L3", "momentary_load", "low",
                {"path": sec["path"], "line": sec["line"]},
                f"Section '{sec['title']}' introduces {len(new_syms)} new symbols ({', '.join(new_syms[:6])}).",
                "Define symbols near first use or defer auxiliary notation to the appendix.",
            ))

        # Consecutive display math runs without prose
        if not is_app:
            for piece in sec["pieces"]:
                pbody = piece["text"]
                math_matches = list(MATH_DISPLAY_RE.finditer(pbody))
                run_count = 0
                run_start_pos = None
                prev_end = 0
                for mm in math_matches:
                    between = _strip_latex_commands(pbody[prev_end:mm.start()]) if run_count else ""
                    bw, bc, _ = _word_and_cjk_counts(between)
                    if run_count and (bw + bc) < 4:
                        run_count += 1
                    else:
                        if run_count > max_math_run:
                            findings.append(_finding(
                                "check:l3.display_math_run", "craft-l3-math", "L3", "momentary_load", "medium",
                                {"path": piece["path"], "line": piece["start_line"] + pbody.count("\n", 0, run_start_pos)},
                                f"{run_count} consecutive display equations with no intervening prose (limit {max_math_run}).",
                                "Move routine derivation steps to the appendix or explain transitions in prose.",
                            ))
                        run_count = 1
                        run_start_pos = mm.start()
                    prev_end = mm.end()
                if run_count > max_math_run:
                    findings.append(_finding(
                        "check:l3.display_math_run", "craft-l3-math", "L3", "momentary_load", "medium",
                        {"path": piece["path"], "line": piece["start_line"] + pbody.count("\n", 0, run_start_pos)},
                        f"{run_count} consecutive display equations with no intervening prose (limit {max_math_run}).",
                        "Move routine derivation steps to the appendix or explain transitions in prose.",
                    ))

        # Paragraph-level metrics across pieces
        short_run = 0
        short_run_loc = None
        unanchored_lines = 0.0
        unanchored_loc = None
        for piece in sec["pieces"]:
            ppath = piece["path"]
            for kind, pline, ptext in _paragraphs_from_piece(piece["text"], piece["start_line"]):
                if kind == "anchor":
                    unanchored_lines = 0.0
                    short_run = 0
                    continue
                pw, pc, pclean = _word_and_cjk_counts(ptext)
                if pw + pc == 0:
                    unanchored_lines = 0.0
                    continue
                est_lines = (pw / words_per_line) + (pc / cjk_per_line)
                sents = _split_sentences(ptext)
                if sents and not is_app:
                    lead_sentences.append({"section": sec["title"], "path": ppath, "line": pline, "text": sents[0]})

                lead_raw = re.sub(r"^(?:\s|\\label\{[^}]*\})+", "", ptext)
                if not is_app and RESULT_REF_LEAD_RE.search(lead_raw):
                    findings.append(_finding(
                        "check:l2.result_para_lead", "craft-l2", "L2", "layered_access", "medium",
                        {"path": ppath, "line": pline},
                        f"Result paragraph opens with a bare display reference: {sents[0][:90] if sents else pclean[:90]}",
                        "State the scientific takeaway in the lead sentence, then cite the figure or table.",
                    ))

                if not is_app and est_lines > max_para_lines:
                    findings.append(_finding(
                        "check:l3.paragraph_length", "craft-l3-paragraphs", "L3", "momentary_load", "high",
                        {"path": ppath, "line": pline},
                        f"Paragraph estimated at {est_lines:.1f} rendered lines ({pw} words, {pc} CJK chars; limit {max_para_lines:.0f}).",
                        "Split along sub-claims or move detail to a table/appendix without creating fragmented paragraphs.",
                    ))

                has_anchor = bool(MATH_DISPLAY_RE.search(ptext) or "\\paragraph{" in ptext)
                if has_anchor:
                    unanchored_lines = 0.0
                else:
                    if unanchored_lines == 0.0:
                        unanchored_loc = {"path": ppath, "line": pline}
                    unanchored_lines += est_lines
                    if not is_app and unanchored_lines > max_para_lines * 2.5:
                        findings.append(_finding(
                            "check:l3.unanchored_prose_run", "craft-l3-paragraphs", "L3", "momentary_load", "low",
                            unanchored_loc,
                            f"Long prose run ({unanchored_lines:.1f} est. lines) with no visual anchor.",
                            "Add a subheading, display reference, or equation anchor to break up the prose wall.",
                        ))
                        unanchored_lines = 0.0

                if not is_app:
                    if 0 < len(sents) <= short_para_max_sents and est_lines < 4.5:
                        if short_run == 0:
                            short_run_loc = {"path": ppath, "line": pline}
                        short_run += 1
                        if short_run == max_short_run:
                            findings.append(_finding(
                                "check:counter.short_para_run", "craft-counter-rules", "L3", "momentary_load", "medium",
                                short_run_loc,
                                f"{max_short_run}+ consecutive short paragraphs (<= {short_para_max_sents} sentences each).",
                                "Merge closely connected short paragraphs to avoid choppy fragmentation.",
                            ))
                    else:
                        short_run = 0

                if not is_app:
                    pnums = _extract_prose_numbers(ptext)
                    if len(pnums) > max_prose_nums:
                        findings.append(_finding(
                            "check:l3.numbers_in_prose", "craft-l3-paragraphs", "L3", "momentary_load", "high",
                            {"path": ppath, "line": pline},
                            f"Prose paragraph contains {len(pnums)} numbers (limit {max_prose_nums}): {', '.join(pnums[:6])}.",
                            "Move comparable numbers into a table and keep only the trend, ratio, or takeaway in prose.",
                        ))
                    dup_nums = sorted({n for n in pnums if n in table_and_caption_numbers})
                    if len(dup_nums) >= 2:
                        findings.append(_finding(
                            "check:l1.duplicate_carrier", "craft-l1", "L1", "momentary_load", "medium",
                            {"path": ppath, "line": pline},
                            f"Prose repeats numbers already in a table or caption: {', '.join(dup_nums[:5])}.",
                            "Let the table carry exact numbers and explain only the comparison or cause in prose.",
                        ))

                if not is_app and not ROADMAP_RE.search(pclean):
                    for rm in REF_TOKEN_RE.finditer(ptext):
                        for key in rm.group(1).split(","):
                            key = key.strip()
                            target_sec = section_labels.get(key)
                            if target_sec and target_sec["section_index"] > sec["index"]:
                                findings.append(_finding(
                                    "check:l3.forward_refs", "craft-l3-paragraphs", "L3", "momentary_load", "low",
                                    {"path": ppath, "line": pline},
                                    f"Forward reference to later section label '{key}'.",
                                    "State needed context locally or reorder sections to avoid forward dependencies.",
                                ))
                            target_prem = premise_labels.get(key)
                            if target_prem:
                                dist_flag = False
                                dist_desc = ""
                                cur_page = None
                                if has_aux and target_prem.get("page") is not None:
                                    sec_pages = [
                                        v["page"] for v in section_labels.values()
                                        if v["section_index"] == sec["index"] and v.get("page") is not None
                                    ]
                                    if sec_pages:
                                        cur_page = sec_pages[0]
                                        if abs(cur_page - target_prem["page"]) > max_premise_pages:
                                            dist_flag = True
                                            dist_desc = f"{abs(cur_page - target_prem['page'])} pages away"
                                if not dist_flag and cur_page is None:
                                    sec_dist = abs(sec["index"] - target_prem["section_index"])
                                    if sec_dist > max_premise_secs:
                                        dist_flag = True
                                        dist_desc = f"{sec_dist} sections away"
                                if dist_flag:
                                    findings.append(_finding(
                                        "check:l3.distant_premise", "craft-l3-paragraphs", "L3", "momentary_load", "medium",
                                        {"path": ppath, "line": pline},
                                        f"Reference to premise/definition '{key}' is {dist_desc}.",
                                        "Restate the essential condition briefly inline where it is used.",
                                    ))

        sec_pages = [
            v["page"] for v in section_labels.values()
            if v["section_index"] == sec["index"] and v.get("page") is not None
        ]
        section_stats.append({
            "index": sec["index"],
            "title": sec["title"],
            "path": sec["path"],
            "line": sec["line"],
            "in_appendix": is_app,
            "start_page": min(sec_pages) if sec_pages else None,
            "words": w_total,
            "cjk_chars": cjk_total,
            "effective_units": round(effective_units, 1),
            "list_share_pct": round(list_share_pct, 1),
            "new_symbols": new_syms,
        })

    # Compute word shares and (when .aux pages are known) page shares vs attention budget
    main_secs = [s for s in section_stats if not s["in_appendix"] and s["effective_units"] > 0]
    total_main_units = sum(s["effective_units"] for s in main_secs) or 1.0
    for s in main_secs:
        s["share"] = round(s["effective_units"] / total_main_units, 3)

    paged_main = [s for s in main_secs if s["start_page"] is not None]
    if paged_main:
        app_pages = [s["start_page"] for s in section_stats if s["in_appendix"] and s["start_page"] is not None]
        end_main_page = (min(app_pages) - 1) if app_pages else (total_pages or max(s["start_page"] for s in paged_main))
        main_page_span = max(1, end_main_page - paged_main[0]["start_page"] + 1)
        for idx, s in enumerate(paged_main):
            next_page = paged_main[idx + 1]["start_page"] if idx + 1 < len(paged_main) else (end_main_page + 1)
            span = max(0.5, float(next_page - s["start_page"])) if next_page > s["start_page"] else 0.5
            s["pages_est"] = round(span, 1)
            s["page_share"] = round(min(1.0, span / main_page_span), 3)

    if main_secs:
        shares = sorted(s["share"] for s in main_secs)
        median_share = shares[len(shares) // 2]
        for s in main_secs:
            budget_share = (attention_budget or {}).get(s["title"])
            if budget_share is not None:
                if s["share"] > budget_share * max_share_ratio:
                    findings.append(_finding(
                        "check:l1.section_share", "craft-l1", "L1", "attention_and_trust", "medium",
                        {"path": s["path"], "line": s["line"]},
                        f"Section '{s['title']}' uses {s['share']:.1%} of main text (>{max_share_ratio}x its {budget_share:.1%} budget).",
                        "Trim lower-role details or move supporting derivations to the appendix.",
                    ))
                elif s.get("page_share") is not None and s["page_share"] > budget_share * max_share_ratio:
                    findings.append(_finding(
                        "check:l1.section_share", "craft-l1", "L1", "attention_and_trust", "medium",
                        {"path": s["path"], "line": s["line"]},
                        f"Section '{s['title']}' spans {s['page_share']:.1%} of main pages (>{max_share_ratio}x its {budget_share:.1%} budget).",
                        "Balance page footprint with the section's claim role or move detail to the appendix.",
                    ))
            elif len(main_secs) >= 3 and s["share"] > max(median_share * max_share_ratio, 0.45):
                findings.append(_finding(
                    "check:l1.section_share", "craft-l1", "L1", "attention_and_trust", "low",
                    {"path": s["path"], "line": s["line"]},
                    f"Section '{s['title']}' takes {s['share']:.1%} of main text (median {median_share:.1%}).",
                    "Check whether space matches claim role or if part of this section belongs in the appendix.",
                ))

    # Pass 3: Display checks & counter-metrics
    referenced_keys = {r["key"] for r in all_refs_ordered}
    max_cap_sents = int(cfg.get("main_caption_max_sentences", 3))
    max_t_rows = int(cfg.get("main_table_max_rows", 8))
    max_t_cols = int(cfg.get("main_table_max_cols", 6))
    max_floats_page = int(cfg.get("floats_per_page", 3))

    by_kind_ref_order = defaultdict(list)
    floats_by_page = Counter()
    for disp in displays:
        loc = {"path": disp["path"], "line": disp["line"]}
        if disp["page"] is not None:
            floats_by_page[disp["page"]] += 1

        if not disp["caption"]:
            findings.append(_finding(
                "check:display.missing_caption", "craft-displays", "L2", "layered_access", "high",
                loc, f"{disp['kind'].title()} float has no caption.",
                "Add a self-contained caption consistent with the venue.",
            ))
        elif not disp["in_appendix"]:
            if disp["caption_sentences"] > max_cap_sents and not cfg.get("descriptive_captions"):
                findings.append(_finding(
                    "check:display.caption_length", "craft-displays", "L2", "momentary_load", "medium",
                    loc, f"Main-text {disp['kind']} caption has {disp['caption_sentences']} sentences (limit {max_cap_sents}).",
                    "Tighten the caption to result statement, plotted quantities, and key parameters.",
                ))
            lead = disp["caption_first_sentence"] or ""
            if DESCRIPTIVE_CAPTION_LEAD_RE.search(lead) and not cfg.get("descriptive_captions"):
                findings.append(_finding(
                    "check:l2.informative_caption_lead", "craft-l2", "L2", "layered_access", "low",
                    loc, f"Caption first sentence describes rather than states a result: '{lead[:80]}'",
                    "Rewrite the first sentence to state the main takeaway shown by the display.",
                ))
            if disp["kind"] == "figure" and disp["graphics_count"] == 1 and not disp["sub_labels"]:
                cw, cc, _ = _word_and_cjk_counts(disp["caption"])
                if disp["caption_sentences"] <= 1 and cw <= 12 and cc <= 25:
                    findings.append(_finding(
                        "check:display.sparse_single_panel", "craft-displays", "L2", "attention_and_trust", "low",
                        loc, "Single-panel figure with a brief caption is a candidate for panel merging.",
                        "Combine related sparse single-panel figures into a unified multi-panel display.",
                    ))

        for slbl in disp["sub_labels"]:
            if slbl not in referenced_keys:
                findings.append(_finding(
                    "check:display.unreferenced_subfigures", "craft-displays", "L2", "layered_access", "medium",
                    loc, f"Subfigure label '{slbl}' is never referenced in the manuscript.",
                    "Reference each subfigure in text or remove unused subpanels.",
                ))

        if disp["kind"] == "table" and not disp["in_appendix"]:
            if disp["table_rows"] > max_t_rows or disp["table_cols"] > max_t_cols:
                findings.append(_finding(
                    "check:display.table_size", "craft-displays", "L2", "momentary_load", "medium",
                    loc, f"Main-text table is {disp['table_rows']}x{disp['table_cols']} (limit {max_t_rows}x{max_t_cols}).",
                    "Keep the highlighted comparison in a compact overview table and move full grids to the appendix.",
                ))
            if disp["table_rows"] > 0 and disp["table_numbers"] < 4:
                findings.append(_finding(
                    "check:counter.tiny_table", "craft-counter-rules", "L2", "attention_and_trust", "medium",
                    loc, f"Main-text table holds only {disp['table_numbers']} numeric value(s) (< 4).",
                    "Fold tiny tables into prose or merge related comparisons into one overview table.",
                ))

        if disp["label"] and disp["label"] in float_first_ref:
            ref_info = float_first_ref[disp["label"]]
            by_kind_ref_order[disp["kind"]].append((disp["order_index"], ref_info["order"], disp))
            if has_aux and disp["page"] is not None:
                ref_sec_pages = [
                    v["page"] for v in section_labels.values()
                    if v["section_index"] == ref_info["section_index"] and v.get("page") is not None
                ]
                if ref_sec_pages and abs(disp["page"] - ref_sec_pages[0]) > max_premise_pages:
                    findings.append(_finding(
                        "check:display.float_distance", "craft-displays", "L2", "momentary_load", "low",
                        loc, f"{disp['kind'].title()} '{disp['label']}' is {abs(disp['page'] - ref_sec_pages[0])} pages from its first reference.",
                        "Place floats near their first discussion to reduce page flipping.",
                    ))
            elif not has_aux and abs(disp["section_index"] - ref_info["section_index"]) > max_premise_secs:
                findings.append(_finding(
                    "check:display.float_distance", "craft-displays", "L2", "momentary_load", "low",
                    loc, f"{disp['kind'].title()} '{disp['label']}' is placed {abs(disp['section_index'] - ref_info['section_index'])} sections from its first reference.",
                    "Move the float into the section where it is first discussed.",
                ))

    # First-reference numbering order check
    for kind, items in by_kind_ref_order.items():
        seen_max_ref = -1
        for _, ref_order, disp in items:
            if ref_order < seen_max_ref:
                findings.append(_finding(
                    "check:display.numbering_order", "craft-displays", "L2", "layered_access", "medium",
                    {"path": disp["path"], "line": disp["line"]},
                    f"{kind.title()} '{disp['label']}' appears out of first-reference order.",
                    "Reorder floats so numbering matches the sequence of first citations in text.",
                ))
            seen_max_ref = max(seen_max_ref, ref_order)

    # Counter-metric: floats per page from .aux
    for page, count in sorted(floats_by_page.items()):
        if count > max_floats_page:
            findings.append(_finding(
                "check:counter.floats_per_page", "craft-counter-rules", "L2", "momentary_load", "medium",
                {"path": aux_path or "", "line": 1, "page": page},
                f"Page {page} places {count} floats (limit {max_floats_page}).",
                "Spread floats across pages or merge sparse panels so pages are not overcrowded.",
            ))

    # Early skim placement check
    main_displays = [d for d in displays if not d["in_appendix"]]
    main_theorems = [t for t in theorems if not t["in_appendix"]]
    first_disp = main_displays[0] if main_displays else None
    first_thm = main_theorems[0] if main_theorems else None
    resolved_skim = skim_path
    if resolved_skim == "auto":
        if main_theorems and not main_displays:
            resolved_skim = "theory"
        elif main_displays and main_theorems:
            resolved_skim = "mixed"
        else:
            resolved_skim = "empirical"

    def _is_early(item):
        if item is None:
            return False
        if has_aux and item.get("page") is not None:
            return item["page"] <= 2
        return item["section_index"] <= 1

    skim_positions = {
        "position_source": "aux" if has_aux else "estimated_source_order",
        "skim_path_profile": resolved_skim,
        "total_pages": total_pages,
        "main_claim": {
            "page": 1 if (title_rec or abstract_rec) else None,
            "on_skim_path": bool(title_rec or abstract_rec),
        },
        "first_main_display": (
            {
                "label": first_disp["label"],
                "path": first_disp["path"],
                "line": first_disp["line"],
                "page": first_disp["page"],
                "section_index": first_disp["section_index"],
                "on_skim_path": resolved_skim in {"empirical", "mixed"} and _is_early(first_disp),
            }
            if first_disp else None
        ),
        "first_main_theorem": (
            {
                "label": first_thm["label"],
                "path": first_thm["path"],
                "line": first_thm["line"],
                "page": first_thm["page"],
                "section_index": first_thm["section_index"],
                "on_skim_path": resolved_skim in {"theory", "mixed"} and _is_early(first_thm),
            }
            if first_thm else None
        ),
    }
    if first_disp and not _is_early(first_disp):
        findings.append(_finding(
            "check:l2.early_skim_placement", "craft-l2", "L2", "layered_access", "low",
            {"path": first_disp["path"], "line": first_disp["line"]},
            "First main display appears after pages 1-2 (or late in source order).",
            "Bring the central display or overview result onto pages 1-2 on the reviewer skim path.",
        ))
    elif not first_disp and first_thm and not _is_early(first_thm):
        findings.append(_finding(
            "check:l2.early_skim_placement", "craft-l2", "L2", "layered_access", "low",
            {"path": first_thm["path"], "line": first_thm["line"]},
            "Main theorem appears after pages 1-2 (or late in source order).",
            "State the headline theorem early on the theory skim path (pages 1-2).",
        ))

    # Rank and group findings
    findings.sort(
        key=lambda f: (
            SEVERITY_RANK.get(f["severity"], 9),
            f["layer"],
            f["location"].get("path", ""),
            f["location"].get("line", 0),
        )
    )
    shown = findings if all_findings else findings[:max_findings]
    omitted = len(findings) - len(shown)

    by_layer = defaultdict(list)
    by_cost = defaultdict(list)
    all_by_layer = Counter()
    all_by_cost = Counter()
    for f in findings:
        all_by_layer[f["layer"]] += 1
        all_by_cost[f["cost_quantity"]] += 1
    for f in shown:
        by_layer[f["layer"]].append(f)
        by_cost[f["cost_quantity"]].append(f)

    ladder = {
        "title": title_rec,
        "abstract": abstract_rec,
        "contributions": contributions,
        "sections": [
            {"index": s["index"], "title": s["title"], "path": s["path"], "line": s["line"], "in_appendix": s["in_appendix"]}
            for s in sections
        ],
        "displays": displays,
        "theorems": theorems,
        "lead_sentences": lead_sentences,
        "conclusion": conclusion_rec,
        "claim_layers_side_by_side": {
            "title": title_rec["text"] if title_rec else None,
            "abstract": abstract_rec["text"] if abstract_rec else None,
            "contributions": [c["text"] for c in contributions],
            "display_leads": [d["caption_first_sentence"] for d in main_displays if d["caption_first_sentence"]],
            "main_theorems": [t["text"] for t in main_theorems],
            "conclusion": conclusion_rec["text"] if conclusion_rec else None,
        },
    }

    return {
        "version": "1",
        "advisory": True,
        "checked_tex_files": checked_tex_files(chunks),
        "position_source": "aux" if has_aux else "estimated_source_order",
        "ladder": ladder,
        "metrics": {
            "sections": section_stats,
            "skim_positions": skim_positions,
            "total_findings": len(findings),
            "shown_findings": len(shown),
            "omitted_findings": omitted,
            "truncated": omitted > 0,
            "counts_by_severity": dict(Counter(f["severity"] for f in findings)),
            "counts_by_layer": dict(sorted(all_by_layer.items())),
            "counts_by_cost_quantity": dict(sorted(all_by_cost.items())),
        },
        "top_findings": shown,
        "findings": shown,
        "by_layer": dict(by_layer),
        "by_cost_quantity": dict(by_cost),
    }


def render_markdown(report):
    """Render a compact UTF-8 Markdown view of the extracted ladder and top reader-cost findings."""
    lines = ["# Compression Ladder & Reader-Cost Scan", ""]
    side = report["ladder"]["claim_layers_side_by_side"]
    lines.append("## Claim-carrying layers (side by side)")
    lines.append("")
    lines.append(f"- **Title**: {side['title'] or '(none)'}")
    lines.append(f"- **Abstract**: {side['abstract'] or '(none)'}")
    if side["contributions"]:
        lines.append("- **Contributions**: " + " | ".join(side["contributions"][:4]))
    if side["display_leads"]:
        lines.append("- **Main display leads**: " + " | ".join(side["display_leads"][:4]))
    if side["main_theorems"]:
        lines.append("- **Main theorems**: " + " | ".join(side["main_theorems"][:3]))
    lines.append(f"- **Conclusion**: {side['conclusion'] or '(none)'}")
    lines.append("")
    metrics = report["metrics"]
    lines.append(
        f"## Findings ({metrics['shown_findings']} of {metrics['total_findings']} shown; "
        f"positions: {report['position_source']})"
    )
    lines.append("")
    if not report["top_findings"]:
        lines.append("No reader-cost findings above configured defaults.")
    else:
        lines.append("| Severity | Layer | Cost | Check | Location | Message | Fix form |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for f in report["top_findings"]:
            loc = f"{f['location'].get('path', '')}:{f['location'].get('line', '')}"
            msg = f["message"].replace("|", "\\|").replace("\n", " ")
            fix = f["fix_form"].replace("|", "\\|").replace("\n", " ")
            lines.append(
                f"| {f['severity']} | {f['layer']} | {f['cost_quantity']} | `{f['check_id']}` | `{loc}` | {msg} | {fix} |"
            )
        if metrics.get("truncated"):
            lines.append("")
            lines.append(
                f"_{metrics['omitted_findings']} additional finding(s) omitted; rerun with `--all-findings` to show all._"
            )
    lines.append("")
    return "\n".join(lines)
