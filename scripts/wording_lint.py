"""Read-only lint for terminology, claim wording, boilerplate, tone, sentences, style, and tables (#59, #92)."""

from collections import Counter, defaultdict
import json
from pathlib import Path
import re

import ladder_scan as ls
import manuscript_audit as ma
import wording_radar as wr

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "config" / "reader-checks.json"

DEFAULT_BOILERPLATE_EN = [
    "it is worth noting",
    "it should be noted that",
    "in this paper, we",
    "the rest of this paper is organized as follows",
    "to the best of our knowledge",
    "plays a crucial role",
    "has attracted increasing attention",
    "needless to say",
    "as a matter of fact",
    "in recent years",
]
DEFAULT_BOILERPLATE_ZH = [
    "值得注意的是",
    "众所周知",
    "近年来",
    "发挥着至关重要的作用",
    "本文的其余部分组织如下",
    "据我们所知",
    "不言而喻",
    "毋庸置疑",
]
STAT_CUE_RE = re.compile(
    r"\b(?:p\s*[<=>]\s*0?\.\d+|p-value|t-test|anova|wilcoxon|mann-whitney|chi-square|f-test|"
    r"confidence\s+interval|\d+%\s*ci|statistically\s+tested|z-score|std\b|standard\s+error)\b"
    r"|(?:显著性检验|p\s*值|置信区间|t\s*检验|方差分析)",
    re.I,
)
SIGNIFICANT_RE = re.compile(r"\b(?:significant|significantly)\b|显著", re.I)
PROVE_RE = re.compile(r"\b(?:prove|proves|proved|proven)\b|证明", re.I)
STRONG_CLAIM_RE = re.compile(
    r"\b(?:always|never|first|novel|state[- ]of[- ]the[- ]art)\b|(?:首次|首个|史无前例)",
    re.I,
)
HEDGE_RE = re.compile(
    r"\b(?:may|might|could|possibly|perhaps|potentially|seem|seems|appear|appears|"
    r"suggest|suggests|likely|somewhat|relatively|arguably)\b"
    r"|(?:可能|或许|似乎|大致|某种程度上|在一定程度上)",
    re.I,
)
UNANCHORED_THIS_RE = re.compile(
    r"^(?:This|These|It)\s+(?:is|are|was|were|be|shows?|demonstrates?|indicates?|suggests?|"
    r"proves?|confirms?|implies?|reveals?|leads?|causes?|allows?|enables?|improves?|reduces?|"
    r"yields?|gives?|makes?|provides?|means?|remains?|holds?|works?|fails?|differs?|matters?|"
    r"explains?|highlights?|supports?|validates?|establishes?|creates?|prevents?)\b"
)
CITE_SUBJECT_RE = re.compile(
    r"(?:^|[.!?。！？]\s+)\\cite(?:p)?\*?(?:\s*\[[^\]]*\])*\s*\{([^{}]+)\}\s+"
    r"(?:shows?|showed|demonstrates?|demonstrated|proves?|proved|reports?|reported|"
    r"proposes?|proposed|introduces?|introduced|finds?|found|argues?|argued|studies?|"
    r"suggests?|uses?|presents?|presented|establishes?|compares?|提出|表明|证明|指出|报告)",
    re.I,
)
CITE_CMD_RE = re.compile(r"\\(cite\w*)\*?(?:\s*\[[^\]]*\])*\s*\{([^{}]+)\}")
REF_KIND_RE = re.compile(r"\\(ref|cref|Cref|autoref)\*?\s*\{[^{}]+\}")
FIG_ABBR_RE = re.compile(r"\bFig\.\s*~?\\?\w")
FIG_FULL_RE = re.compile(r"(?<!^)(?<![.!?]\s)\bFigure\s*~?\\?\w")
SEC_CAP_RE = re.compile(r"\bSection\s*~?\\(?:ref|cref|Cref|autoref)")
SEC_LOW_RE = re.compile(r"\bsection\s*~?\\(?:ref|cref|Cref|autoref)")
SEC_ABBR_RE = re.compile(r"\bSec\.\s*~?\\(?:ref|cref|Cref|autoref)")
ACRONYM_RE = re.compile(r"\b([A-Z]{2,6})\b")
SAFE_ACRONYMS = {
    "US", "UK", "EU", "UN", "TV", "CD", "PC", "OS", "IO", "IP", "ID", "MB", "GB", "KB", "TB",
    "MS", "NS", "HZ", "DB", "OK", "II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "XII",
    "DNA", "RNA", "ATP", "CPU", "GPU", "RAM", "PDF", "PNG", "SVG", "URL", "HTTP", "HTTPS",
    "JSON", "YAML", "HTML", "XML", "UTF", "ASCII", "IEEE", "ACM", "SI", "SD", "SE", "CI",
    "IQ", "EQ", "QA", "ML", "AI", "NLP", "CV", "API", "CLI", "UI", "UX", "RGB", "CJK", "EN", "ZH",
}
US_UK_PAIRS = [
    ("optimize", "optimise"), ("optimization", "optimisation"), ("analyze", "analyse"),
    ("behavior", "behaviour"), ("color", "colour"), ("modeling", "modelling"),
    ("labeled", "labelled"), ("generalize", "generalise"), ("center", "centre"),
    ("favor", "favour"), ("utilize", "utilise"), ("characterize", "characterise"),
    ("parameterize", "parameterise"), ("neighbor", "neighbour"),
]
BACKREF_RE = re.compile(r"\b(?:this|these|that|those|such|the above|our|their|its)\s+[a-z][a-z0-9-]{2,}\b", re.I)
PROOF_OR_THEOREM_ENVS = (*ls.THEOREM_ENVS, "proof")
BOLD_CELL_RE = re.compile(r"\\textbf\s*\{|\\bf\b")
CAPTION_BOLD_NOTE_RE = re.compile(r"\bbold(?:face)?\b|加粗|粗体", re.I)
DECIMAL_RE = re.compile(r"^-?\d+\.(\d+)%?$")
WORKFLOW_INTERNAL_DEFAULTS = [
    r"\bR0[1-8](?::[A-Za-z0-9_-]+)?\b",
    r"\bresearch_map\b",
    r"\bvalue_focus\b",
    r"\bmainline_options\b",
    r"\bstrengthening_plan\b",
    r"\bunit_plan\b",
    r"\bfigure_plan\b",
    r"\bnotation_ledger\b",
    r"\bsection_plan\b",
    r"\bexemplar_ladder\b",
]


def load_defaults():
    if REGISTRY_PATH.is_file():
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8")).get("defaults", {})
    return {}


def _finding(check_id, rule, layer, cost_quantity, severity, location, token, message, fix_form):
    return {
        "check_id": check_id,
        "rule": rule,
        "layer": layer,
        "cost_quantity": cost_quantity,
        "severity": severity,
        "location": location,
        "token": token,
        "message": message,
        "fix_form": fix_form,
    }


def _compile_terms(terms_data=None, notation_ledger=None, author_preferences=None, workflow_ids=None):
    internal = []
    explain = {}  # term_lower -> {"term", "first_defined_in", "plain_definition"}
    synonyms = []
    boilerplate_en = list(DEFAULT_BOILERPLATE_EN)
    boilerplate_zh = list(DEFAULT_BOILERPLATE_ZH)
    pref_rules = []

    if workflow_ids:
        for pat in WORKFLOW_INTERNAL_DEFAULTS:
            internal.append((pat, True))
        for wid in workflow_ids:
            if isinstance(wid, str) and len(wid.strip()) >= 2:
                internal.append((r"\b" + re.escape(wid.strip()) + r"\b", True))

    if terms_data:
        for pat in terms_data.get("internal", []) or []:
            if isinstance(pat, str) and pat.strip():
                internal.append((pat.strip(), False))
        for pat in terms_data.get("internal_patterns", []) or []:
            if isinstance(pat, str) and pat.strip():
                internal.append((pat.strip(), False))
        for item in terms_data.get("explain", []) or []:
            if isinstance(item, str) and item.strip():
                explain[item.strip().lower()] = {"term": item.strip(), "first_defined_in": None, "plain_definition": None}
            elif isinstance(item, dict) and item.get("term"):
                t = item["term"].strip()
                explain[t.lower()] = {
                    "term": t,
                    "first_defined_in": item.get("first_defined_in"),
                    "plain_definition": item.get("plain_definition"),
                }
        for group in terms_data.get("synonyms", []) or []:
            if isinstance(group, list) and len(group) >= 2:
                synonyms.append([g.strip() for g in group if isinstance(g, str) and g.strip()])
        for row in terms_data.get("terms", []) or []:
            if isinstance(row, dict) and row.get("term"):
                t = row["term"].strip()
                if row.get("internal"):
                    internal.append((t, False))
                else:
                    explain[t.lower()] = {
                        "term": t,
                        "first_defined_in": row.get("first_defined_in"),
                        "plain_definition": row.get("plain_definition"),
                    }
                    avoid = [a.strip() for a in row.get("avoid_synonyms", []) if isinstance(a, str) and a.strip()]
                    if avoid:
                        synonyms.append([t, *avoid])
        for bp in terms_data.get("boilerplate", []) or []:
            if isinstance(bp, str) and bp.strip():
                if ls.CJK_RE.search(bp):
                    boilerplate_zh.append(bp.strip())
                else:
                    boilerplate_en.append(bp.strip().lower())

    if notation_ledger and isinstance(notation_ledger, dict):
        for pat in notation_ledger.get("internal_patterns", []) or []:
            if isinstance(pat, str) and pat.strip():
                internal.append((pat.strip(), False))
        for row in notation_ledger.get("terms", []) or []:
            if isinstance(row, dict) and row.get("term"):
                t = row["term"].strip()
                if row.get("internal"):
                    internal.append((t, False))
                else:
                    explain[t.lower()] = {
                        "term": t,
                        "first_defined_in": row.get("first_defined_in"),
                        "plain_definition": row.get("plain_definition"),
                    }
                    avoid = [a.strip() for a in row.get("avoid_synonyms", []) if isinstance(a, str) and a.strip()]
                    if avoid:
                        synonyms.append([t, *avoid])

    pref_list = []
    if isinstance(author_preferences, dict):
        pref_list = author_preferences.get("rules", []) or []
    elif isinstance(author_preferences, list):
        pref_list = author_preferences
    for r in pref_list:
        if not isinstance(r, dict) or not r.get("confirmed", True):
            continue
        pref_rules.append(r)
        pat = r.get("pattern")
        if r.get("category") == "banned_phrase" and isinstance(pat, str) and pat.strip():
            if ls.CJK_RE.search(pat):
                boilerplate_zh.append(pat.strip())
            else:
                boilerplate_en.append(pat.strip().lower())
        avoid = [a.strip() for a in (r.get("avoid") or []) if isinstance(a, str) and a.strip()]
        prefer = r.get("prefer")
        if avoid:
            for a in avoid:
                if ls.CJK_RE.search(a):
                    boilerplate_zh.append(a)
                else:
                    boilerplate_en.append(a.lower())
            if isinstance(prefer, str) and prefer.strip():
                synonyms.append([prefer.strip(), *avoid])

    return {
        "internal": internal,
        "explain": explain,
        "synonyms": synonyms,
        "boilerplate_en": list(dict.fromkeys(boilerplate_en)),
        "boilerplate_zh": list(dict.fromkeys(boilerplate_zh)),
        "pref_rules": pref_rules,
    }


def _strip_preamble(source):
    idx = source.find("\\begin{document}")
    if idx >= 0:
        return source[idx + len("\\begin{document}"):], source[:idx + len("\\begin{document}")].count("\n")
    return source, 0


def _mask_envs(text, env_names):
    masked = text
    for blk in reversed(ls._extract_env_blocks(masked, env_names)):
        nlines = masked[blk["start"]:blk["end"]].count("\n")
        masked = masked[:blk["start"]] + ("\n" * nlines) + masked[blk["end"]:]
    return masked


def _check_table_style(body, loc, findings):
    tab_blocks = ls._extract_env_blocks(body, ("tabular", "tabular*", "tabularx"))
    if not tab_blocks:
        return
    t_body = tab_blocks[0]["body"]
    idx = 0
    while idx < len(t_body) and t_body[idx].isspace():
        idx += 1
    col_spec = ""
    if idx < len(t_body) and t_body[idx] == "{":
        col_spec, idx = ma.latex_group(t_body, idx, "}")
    if tab_blocks[0]["env"] in {"tabular*", "tabularx"}:
        while idx < len(t_body) and t_body[idx].isspace():
            idx += 1
        if idx < len(t_body) and t_body[idx] == "{":
            col_spec, idx = ma.latex_group(t_body, idx, "}")
    if col_spec and "|" in col_spec:
        findings.append(_finding(
            "check:display.table_style", "craft-displays", "L2", "attention_and_trust", "medium",
            loc, "|",
            f"Table column spec '{col_spec}' uses vertical rules.",
            "Remove vertical rules and use booktabs horizontal rules (\\toprule, \\midrule, \\bottomrule).",
        ))

    content = t_body[idx:]
    raw_rows = [r.strip() for r in re.split(r"\\\\", content)]
    col_decimals = defaultdict(set)
    has_bold_cell = False
    for r_idx, raw in enumerate(raw_rows):
        cleaned = re.sub(
            r"\\(?:toprule|midrule|bottomrule|hline|cline\{[^}]*\}|cmidrule(?:\([^)]*\))?\{[^}]*\})",
            "", raw,
        ).strip()
        if not cleaned or (cleaned.startswith("\\") and "&" not in cleaned):
            continue
        cells = [c.strip() for c in cleaned.split("&")]
        for c_idx, cell in enumerate(cells):
            if r_idx > 0 and BOLD_CELL_RE.search(cell):
                has_bold_cell = True
            bare = ls._strip_latex_commands(cell).strip()
            m = DECIMAL_RE.match(bare)
            if m:
                col_decimals[c_idx].add(len(m.group(1)))
    for c_idx, decs in sorted(col_decimals.items()):
        if len(decs) > 1:
            findings.append(_finding(
                "check:display.table_style", "craft-displays", "L2", "attention_and_trust", "low",
                loc, f"col {c_idx + 1}: {sorted(decs)}",
                f"Table column {c_idx + 1} mixes decimal precisions ({sorted(decs)} decimal places).",
                "Align all numeric entries in the column to a consistent number of decimal places.",
            ))
    caption = ls._extract_caption(body) or ""
    if has_bold_cell and not CAPTION_BOLD_NOTE_RE.search(caption):
        findings.append(_finding(
            "check:display.table_style", "craft-displays", "L2", "attention_and_trust", "medium",
            loc, "\\textbf",
            "Table highlights cells in bold without explaining the highlight rule in its caption.",
            "State in the table caption what bold entries indicate (e.g., best result per metric).",
        ))


def _section_matches_name(sec_title, target_name):
    if not sec_title or not target_name:
        return False
    a = sec_title.strip().lower()
    b = target_name.strip().lower()
    return b in a or a in b




class _Run:
    """Document-wide state shared by the chunk, section and post passes of one lint run."""

    def __init__(self, cfg, compiled, radar_ctx, section_titles):
        self.max_en = int(cfg.get("sentence_length_en_words", 40))
        self.max_cjk = int(cfg.get("sentence_length_cjk_chars", 80))
        self.max_cite = int(cfg.get("citation_bundle_max_keys", 4))
        self.compiled = compiled
        self.radar = radar_ctx
        self.section_titles = section_titles
        self.findings = []
        self.seen_acronyms = set()
        self.seen_explain = set()
        self.synonym_hits = defaultdict(dict)  # group_idx -> {term: loc}
        self.ref_commands = {}  # kind -> loc
        self.fig_forms = {}
        self.sec_forms = {}
        self.spelling_us = {}
        self.spelling_uk = {}
        self.term_first_use = {}  # term_lower -> (sec_idx, sec_title, loc)
        self.sec_idx = -1
        self.sec_title = ""
        self.top_title = ""

    def add(self, *args):
        self.findings.append(_finding(*args))


def _scan_section_titles(chunks):
    """Map reading-order section index -> clean title."""
    titles, counter = {}, -1
    for ch in chunks:
        body_part, _ = _strip_preamble(ch["source"])
        for sm in ls.SECTION_RE.finditer(body_part):
            counter += 1
            title_raw, _ = ma.latex_group(body_part, sm.end() - 1, "}")
            titles[counter] = ls._strip_latex_commands(title_raw or "")
    return titles


def _section_slices(body_text):
    """Split a chunk into (title or None, level, start offset, text) slices at section commands."""
    sec_matches = list(ls.SECTION_RE.finditer(body_text))
    if not sec_matches:
        return [(None, None, 0, body_text)]
    slices = []
    if sec_matches[0].start() > 0:
        slices.append((None, None, 0, body_text[:sec_matches[0].start()]))
    for idx, sm in enumerate(sec_matches):
        title_raw, after = ma.latex_group(body_text, sm.end() - 1, "}")
        nxt = sec_matches[idx + 1].start() if idx + 1 < len(sec_matches) else len(body_text)
        slices.append((ls._strip_latex_commands(title_raw or ""), sm.group(1), after, body_text[after:nxt]))
    return slices


def _check_chunk(run, path, body_text, base_line, line_at):
    """Whole-chunk checks: table style, internal identifiers, citations, and reference-style tracking."""
    for tbl in ls._extract_env_blocks(body_text, ("table", "table*")):
        _check_table_style(tbl["body"], {"path": path, "line": base_line + tbl["line"] - 1}, run.findings)
    # Internal identifier checks (every hit; token MUST be withheld)
    for pat, is_regex in run.compiled["internal"]:
        rx = re.compile(pat) if is_regex else re.compile(re.escape(pat), re.I)
        for m in rx.finditer(body_text):
            run.add("check:lint.internal_ids", "craft-l3-sentences", "L3", "attention_and_trust", "high",
                    {"path": path, "line": line_at(m.start())}, "[withheld]",
                    "Internal identifier or workflow token leaked into manuscript text.",
                    "Replace internal identifiers with reader-facing domain names.")
    for m in CITE_CMD_RE.finditer(body_text):
        keys = [k.strip() for k in m.group(2).split(",") if k.strip()]
        if len(keys) > run.max_cite:
            run.add("check:lint.citation_bundle", "craft-l3-sentences", "L3", "momentary_load", "low",
                    {"path": path, "line": line_at(m.start())}, f"{len(keys)} keys",
                    f"Single citation command bundles {len(keys)} keys (limit {run.max_cite}).",
                    "Group citations by specific role or trim redundant references.")
    for m in CITE_SUBJECT_RE.finditer(body_text):
        run.add("check:lint.citation_subject", "craft-l3-sentences", "L3", "attention_and_trust", "medium",
                {"path": path, "line": line_at(m.start())}, m.group(0).strip()[:40],
                "Numeric/parenthetical citation used directly as the grammatical subject of a sentence.",
                "Name the authors or the method as subject and place the citation at the end of the clause.")
    for m in REF_KIND_RE.finditer(body_text):
        cmd = m.group(1)
        run.ref_commands.setdefault("cref" if cmd in {"cref", "Cref"} else cmd, {"path": path, "line": line_at(m.start())})
    for tag, rx, forms in (("Fig.", FIG_ABBR_RE, run.fig_forms), ("Figure", FIG_FULL_RE, run.fig_forms),
                           ("Section", SEC_CAP_RE, run.sec_forms), ("section", SEC_LOW_RE, run.sec_forms),
                           ("Sec.", SEC_ABBR_RE, run.sec_forms)):
        ms = rx.search(body_text)
        if ms:
            forms.setdefault(tag, {"path": path, "line": line_at(ms.start())})


def _check_prove(run, path, seg_raw, seg_line):
    """'prove' outside theorem and proof environments."""
    seg_no_proof = _mask_envs(seg_raw, PROOF_OR_THEOREM_ENVS)
    for pm in PROVE_RE.finditer(seg_no_proof):
        before_ctx = seg_no_proof[max(0, pm.start() - 15):pm.start()]
        if "\\" in before_ctx and " " not in before_ctx:
            continue
        run.add("check:lint.claim_wording", "craft-l3-sentences", "L3", "fidelity", "medium",
                {"path": path, "line": seg_line(pm.start())}, pm.group(0),
                f"'{pm.group(0)}' used outside a theorem or proof environment.",
                "Reserve 'prove' for formal proofs; use 'show', 'demonstrate', or 'indicate' for empirical results.")


def _term_rx(term):
    return re.escape(term) if ls.CJK_RE.search(term) else r"\b" + re.escape(term) + r"\b"


def _track_terms(run, path, prose_raw, prose_line):
    """Synonym-group hits and explain-first terms at first occurrence."""
    for gidx, group in enumerate(run.compiled["synonyms"]):
        for term in group:
            if term not in run.synonym_hits[gidx]:
                mm = re.search(_term_rx(term), prose_raw, re.I)
                if mm:
                    run.synonym_hits[gidx][term] = {"path": path, "line": prose_line(mm.start())}
    for tkey, tinfo in run.compiled["explain"].items():
        term = tinfo["term"]
        mm = re.search(_term_rx(term), prose_raw, re.I)
        if not mm:
            continue
        tloc = {"path": path, "line": prose_line(mm.start())}
        run.term_first_use.setdefault(tkey, (run.sec_idx, run.sec_title, tloc))
        if tkey in run.seen_explain:
            continue
        run.seen_explain.add(tkey)
        window = prose_raw[max(0, mm.start() - 60):min(len(prose_raw), mm.end() + 90)]
        if not re.search(r"\b(?:defined as|means|refers to|i\.e\.|namely|called)\b|\([^)]{6,}\)|是指|定义为|即|称为",
                         window, re.I):
            run.add("check:lint.explain_first", "craft-l3-paragraphs", "L3", "momentary_load", "medium", tloc, term,
                    f"Term '{term}' is used without an inline plain-language explanation at first occurrence.",
                    "Introduce the plain-language meaning immediately before or alongside first use.")


def _check_acronyms_and_spelling(run, path, prose_raw, prose_line):
    prose = re.sub(r"\\[A-Za-z@]+\*?(?:\[[^\]]*\])?(?:\{[^{}]*\})?", " ", prose_raw)
    prose = ls.MATH_DISPLAY_RE.sub(" ", ls.INLINE_MATH_RE.sub(" ", prose))
    for am in ACRONYM_RE.finditer(prose):
        acr = am.group(1)
        if acr in SAFE_ACRONYMS or acr in run.seen_acronyms:
            continue
        run.seen_acronyms.add(acr)
        before = prose[max(0, am.start() - 80):am.start()]
        after = prose[am.end():min(len(prose), am.end() + 80)]
        if not (re.search(r"[A-Za-z]{3,}(?:\s+[A-Za-z-]{2,}){1,6}\s*\(\s*$", before)
                or re.search(r"^\s*\(\s*[A-Za-z]{3,}(?:\s+[A-Za-z-]{2,}){1,6}\s*\)", after)):
            run.add("check:lint.explain_first", "craft-l3-paragraphs", "L3", "momentary_load", "low",
                    {"path": path, "line": prose_line(am.start())}, acr,
                    f"Acronym '{acr}' appears without expansion on first use.",
                    f"Spell out '{acr}' in full on first occurrence followed by ({acr}).")
    for us_w, uk_w in US_UK_PAIRS:
        for word, seen in ((us_w, run.spelling_us), (uk_w, run.spelling_uk)):
            if word not in seen:
                mw = re.search(r"\b" + word + r"\b", prose, re.I)
                if mw:
                    seen[word] = {"path": path, "line": prose_line(mw.start())}


def _check_boilerplate(run, path, prose_raw, prose_line):
    """Boilerplate phrases (EN & ZH + confirmed author preferences)."""
    lower_prose = prose_raw.lower()
    for key, text, fix in (("boilerplate_en", lower_prose,
                            "Delete the filler phrase and open directly with the concrete claim or transition."),
                           ("boilerplate_zh", prose_raw, "删除套话并直接陈述具体结论或逻辑衔接。")):
        for bp in run.compiled[key]:
            for bm in re.finditer(re.escape(bp), text):
                run.add("check:lint.boilerplate", "craft-l3-sentences", "L3", "attention_and_trust", "medium",
                        {"path": path, "line": prose_line(bm.start())}, bp,
                        f"Boilerplate or banned phrase detected: '{bp}'.", fix)


def _check_sentence(run, sloc, sents, s_idx, sent, prev_tokens):
    """Claim wording, hedges, unanchored openers, length and old-before-new for one sentence."""
    sm_sig = SIGNIFICANT_RE.search(sent)
    if sm_sig and not STAT_CUE_RE.search(" ".join(sents[max(0, s_idx - 1):min(len(sents), s_idx + 2)])):
        run.add("check:lint.claim_wording", "craft-l3-sentences", "L3", "fidelity", "medium", sloc, sm_sig.group(0),
                f"'{sm_sig.group(0)}' used without a nearby statistical test.",
                "Cite the statistical test and p-value/CI, or replace with 'substantial'/'marked'.")
    sm_str = STRONG_CLAIM_RE.search(sent)
    if sm_str:
        run.add("check:lint.claim_wording", "craft-l3-sentences", "L3", "fidelity", "low", sloc, sm_str.group(0),
                f"Strong absolute/priority wording '{sm_str.group(0)}' requires explicit scope or proof.",
                "Qualify the exact scope and baseline, or replace with a verifiable quantitative statement.")
    hedges = [hm.group(0) for hm in HEDGE_RE.finditer(sent)]
    if len(hedges) >= 2:
        run.add("check:lint.stacked_hedges", "craft-l3-sentences", "L3", "attention_and_trust", "low", sloc,
                ", ".join(hedges[:3]), f"Stacked hedges in one sentence ({', '.join(hedges[:3])}).",
                "Use at most one calibrated qualifier or state the exact condition under which the claim holds.")
    sm_this = UNANCHORED_THIS_RE.match(sent)
    if sm_this:
        run.add("check:lint.unanchored_this", "craft-l3-sentences", "L3", "momentary_load", "medium", sloc,
                sm_this.group(0), f"Unanchored sentence opener '{sm_this.group(0)}' lacks a naming noun.",
                "Follow 'This'/'These' with the specific noun (e.g., 'This bound shows...').")
    sw, sc, _ = ls._word_and_cjk_counts(sent)
    if sw > run.max_en or sc > run.max_cjk:
        run.add("check:lint.sentence_length", "craft-l3-sentences", "L3", "momentary_load", "medium", sloc,
                f"{sw}w/{sc}cjk",
                f"Sentence length ({sw} words, {sc} CJK chars) exceeds budget ({run.max_en}w / {run.max_cjk} CJK).",
                "Split into two shorter sentences with one main clause each.")
    # Old-before-new heuristic: unfamiliar opener while a backward reference is buried at the tail
    words_lower = [w.lower() for w in ls.WORD_RE.findall(sent) if len(w) > 3]
    if s_idx > 0 and len(words_lower) >= 12 and prev_tokens:
        tail_str = " ".join(sent.split()[len(sent.split()) // 2:])
        bm = BACKREF_RE.search(tail_str)
        if not (set(words_lower[:4]) & prev_tokens) and bm:
            run.add("check:lint.old_before_new", "craft-l3-paragraphs", "L3", "momentary_load", "low", sloc,
                    bm.group(0),
                    f"Heuristic old-before-new inversion: backward link '{bm.group(0)}' appears late after a new opener.",
                    "Open the sentence with the familiar topic ('" + bm.group(0) + "') and place new information in the stress position.")
    return set(words_lower)


def _check_segment(run, path, title, level, start, seg_raw, line_at):
    """All checks for one section slice of a chunk."""
    if title is not None:
        run.sec_idx += 1
        run.sec_title = title
        if level == "section":
            run.top_title = title

    def seg_line(pos):
        return line_at(start + pos)

    _check_prove(run, path, seg_raw, seg_line)
    prose_raw = _mask_envs(seg_raw, (*ls.FLOAT_ENVS, "tabular", "tabular*", "tabularx"))
    _track_terms(run, path, prose_raw, seg_line)
    _check_acronyms_and_spelling(run, path, prose_raw, seg_line)
    _check_boilerplate(run, path, prose_raw, seg_line)
    for pkind, pline, ptext in ls._paragraphs_from_piece(prose_raw, line_at(start)):
        if pkind != "para":
            continue
        sents = ls._split_sentences(ptext)
        prev_tokens = set()
        for s_idx, sent in enumerate(sents):
            prev_tokens = _check_sentence(run, {"path": path, "line": pline}, sents, s_idx, sent, prev_tokens)
    where = run.sec_title if run.top_title in ("", run.sec_title) else f"{run.top_title} / {run.sec_title}"
    run.findings.extend(wr.scan_segment(prose_raw, section_title=where, line_of=seg_line, path=path, ctx=run.radar))


def _post_passes(run):
    """Document-wide findings: concept drift, definition before use, and style consistency."""
    for gidx, hit_map in run.synonym_hits.items():
        if len(hit_map) >= 2:
            names = sorted(hit_map.keys())
            run.add("check:lint.concept_drift", "craft-l3-paragraphs", "L3", "attention_and_trust", "medium",
                    next(iter(hit_map.values())), " / ".join(names),
                    f"Concept drift: multiple competing names used for one concept ({', '.join(names)}).",
                    f"Pick one canonical term (e.g., '{run.compiled['synonyms'][gidx][0]}') and replace competing synonyms.")
    for tkey, tinfo in run.compiled["explain"].items():
        defined_in = tinfo.get("first_defined_in")
        if not defined_in or tkey not in run.term_first_use:
            continue
        use_sec_idx, use_sec_title, use_loc = run.term_first_use[tkey]
        targets = [idx for idx, stitle in run.section_titles.items() if _section_matches_name(stitle, defined_in)]
        if targets and 0 <= use_sec_idx < min(targets):
            run.add("check:lint.definition_before_use", "craft-l3-paragraphs", "L3", "momentary_load", "medium",
                    use_loc, tinfo["term"],
                    f"Term '{tinfo['term']}' is used in '{use_sec_title}' before its recorded definition in '{defined_in}'.",
                    f"Define '{tinfo['term']}' on first use or move the first use after '{defined_in}'.")
    style = ("check:lint.style_consistency", "craft-l3-sentences", "L3", "attention_and_trust", "low")
    if len(run.fig_forms) >= 2:
        run.add(*style, next(iter(run.fig_forms.values())), " / ".join(sorted(run.fig_forms)),
                "Inconsistent figure reference style: draft mixes 'Fig.' and 'Figure'.",
                "Standardize on one convention ('Fig.' or 'Figure') across the manuscript.")
    if len(run.sec_forms) >= 2:
        run.add(*style, next(iter(run.sec_forms.values())), " / ".join(sorted(run.sec_forms)),
                f"Inconsistent section reference style: draft mixes {', '.join(sorted(run.sec_forms))}.",
                "Standardize capitalization and abbreviation of section references.")
    if len(run.ref_commands) >= 2:
        run.add(*style, next(iter(run.ref_commands.values())), " / ".join(sorted(run.ref_commands)),
                f"Mixed LaTeX reference commands used: {', '.join(sorted(run.ref_commands))}.",
                "Standardize on one reference macro family (e.g., \\cref or \\ref).")
    if run.spelling_us and run.spelling_uk:
        us_sample, uk_sample = next(iter(run.spelling_us)), next(iter(run.spelling_uk))
        run.add(*style, run.spelling_uk[uk_sample], f"{us_sample} / {uk_sample}",
                f"Mixed US and UK spelling detected (e.g., '{us_sample}' vs '{uk_sample}').",
                "Standardize on either US or UK spelling throughout the manuscript.")


def lint(root, tex_paths, *, terms=None, notation_ledger=None, author_preferences=None,
         workflow_ids=None, thresholds=None, files=None, conventions=None):
    """Run read-only terminology, claim-wording, boilerplate, tone, style, and table lint.

    conventions: resolved venue convention values; venue_conventions.limitations places self-exposure (#92).
    """
    files = files if files is not None else ma.Files(root)
    compiled = _compile_terms(terms, notation_ledger, author_preferences, workflow_ids)
    radar_ctx = wr.compile_context(
        terms=terms, author_preferences=author_preferences, explain=compiled["explain"],
        boilerplate=[*compiled["boilerplate_en"], *compiled["boilerplate_zh"]], conventions=conventions,
    )
    chunks = ls.traverse_latex(root, tex_paths, files=files)
    run = _Run({**load_defaults(), **(thresholds or {})}, compiled, radar_ctx, _scan_section_titles(chunks))
    for ch in chunks:
        body_text, preamble_lines = _strip_preamble(ch["source"])
        base_line = ch["start_line"] + preamble_lines
        body_offsets = ls._line_offsets(body_text)

        def line_at(pos, base_line=base_line, body_offsets=body_offsets):
            return base_line + ls._line_no(body_offsets, pos) - 1

        _check_chunk(run, ch["path"], body_text, base_line, line_at)
        for title, level, start, seg_raw in _section_slices(body_text):
            _check_segment(run, ch["path"], title, level, start, seg_raw, line_at)
    _post_passes(run)

    findings = run.findings
    findings.sort(key=lambda f: (ls.SEVERITY_RANK.get(f["severity"], 9), f["check_id"],
                                 f["location"].get("path", ""), f["location"].get("line", 0)))
    report = {
        "version": "1",
        "advisory": True,
        "checked_tex_files": ls.checked_tex_files(chunks),
        "total_findings": len(findings),
        "counts_by_check": dict(Counter(f["check_id"] for f in findings)),
        "counts_by_severity": dict(Counter(f["severity"] for f in findings)),
        "findings": findings,
    }
    if radar_ctx["statements"]:
        report["limitation_statements"] = radar_ctx["statements"]
    return report
