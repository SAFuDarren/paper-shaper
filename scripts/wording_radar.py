"""Tone and wording radar: grand openings, apology, self-exposure, puffery, empty frames, suitcase terms and
number phrasing in English and Chinese prose (#92).

Lists, severities and placement rules live in config/wording-radar.json. The terms file and confirmed author
preferences extend or exempt phrases. Self-exposure is placement-aware: a limitation statement inside the location
set by venue_conventions.limitations is recorded as an in-place limitation instead of a finding, so a revision guard
can reject rewrites that delete it. Standard library only.
"""
from collections import Counter
import json
from pathlib import Path
import re

import ladder_scan as ls

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "wording-radar.json"
CONVENTIONS_PATH = Path(__file__).resolve().parents[1] / "config" / "venue-conventions.json"
PREFIX = "check:radar."
SENTENCE_END_RE = re.compile(r"[.!?。！？]")
RUN_IN_HEAD_RE = re.compile(r"^\s*([^\s.:：。，,]{1,16}(?:[ \t][^\s.:：。，,]{1,16}){0,2})\s*[.:：]")
HEAD_CMD_RE = re.compile(r"^\s*(?:\\noindent\s*)?\\(?:paragraph|subparagraph|textbf|textit|emph)\*?\s*\{([^{}]*)\}")
DECIMAL_RE = re.compile(r"(?<![\w.])\d+\.(\d+)(?![\w.])")
_CACHE = {}


def load_config():
    if "config" not in _CACHE:
        _CACHE["config"] = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return _CACHE["config"]


def default_limitations():
    return json.loads(CONVENTIONS_PATH.read_text(encoding="utf-8-sig"))["keys"]["limitations"]["default"]


def is_radar(finding):
    return str(finding.get("check_id", "")).startswith(PREFIX)


def _phrase_rx(phrase):
    if ls.CJK_RE.search(phrase):
        return re.compile(re.escape(phrase))
    return re.compile(r"\b" + re.escape(phrase) + r"\b", re.I)


def _family_name(name, config, source):
    if name not in config["families"]:
        raise ValueError(f"{source}: unknown radar family {name!r}; choose from {', '.join(config['families'])}")
    return name


def _extensions(terms, author_preferences, config):
    """Extra phrases per family and exempt phrases from the terms file and confirmed author preferences."""
    extra, allow = {}, []
    terms = terms if isinstance(terms, dict) else {}
    for name, phrases in (terms.get("radar") or {}).items():
        _family_name(name, config, "terms.radar")
        extra.setdefault(name, []).extend(p.strip() for p in phrases or [] if isinstance(p, str) and p.strip())
    allow.extend(p.strip() for p in terms.get("radar_allow") or [] if isinstance(p, str) and p.strip())
    rules = author_preferences.get("rules", []) if isinstance(author_preferences, dict) else author_preferences
    for rule in rules or []:
        if not isinstance(rule, dict) or not rule.get("confirmed", True):
            continue
        pattern = rule.get("pattern")
        if not isinstance(pattern, str) or not pattern.strip():
            continue
        if rule.get("category") == "radar":
            extra.setdefault(_family_name(rule.get("family"), config, "author preference"), []).append(pattern.strip())
        elif rule.get("category") == "radar_allow":
            allow.append(pattern.strip())
    return extra, allow


def compile_context(*, terms=None, author_preferences=None, explain=(), boilerplate=(), conventions=None, config=None):
    """Compile the family patterns and document-wide state for one lint run."""
    config = config or load_config()
    extra, allow = _extensions(terms, author_preferences, config)
    families = {}
    for name, spec in config["families"].items():
        patterns = [re.compile(p) for p in spec.get("zh", [])]
        patterns += [re.compile(p, re.I) for p in spec.get("en", [])]
        patterns += [_phrase_rx(p) for p in extra.get(name, [])]
        families[name] = {"spec": spec, "patterns": patterns}
    limitations = (conventions or {}).get("limitations") or default_limitations()
    place = config["placement"].get(limitations, {})
    suitcase = config["families"]["suitcase_term"]
    return {
        "config": config,
        "families": families,
        "skip": [_phrase_rx(p) for p in [*allow, *boilerplate] if p],
        "explain": {str(t).lower() for t in explain},
        "limitations": limitations,
        "place": place,
        "place_cues": [re.compile(p, re.I) for p in place.get("sentence_cues", [])],
        "definition_rx": re.compile(suitcase.get("definition_cues", r"(?!x)x"), re.I),
        "seen": set(),
        "sentences": set(),
        "statements": [],
    }


def _blank(match):
    return re.sub(r"[^\n]", " ", match.group(0))


def clean(text, config=None):
    """Length-preserving prose view: math, references and command names become spaces, arguments stay."""
    config = config or load_config()
    cmds = "|".join(re.escape(c) for c in config["reference_commands"])
    text = ls.MATH_DISPLAY_RE.sub(_blank, text)
    text = ls.INLINE_MATH_RE.sub(_blank, text)
    text = re.sub(r"\\(?:" + cmds + r")\*?(?:\s*\[[^\]]*\])*\s*\{[^{}]*\}", _blank, text)
    text = re.sub(r"\\(?:begin|end)\s*\{[^{}]*\}", _blank, text)
    text = text.replace("\\%", " %")
    text = re.sub(r"\\[A-Za-z@]+\*?", _blank, text)
    return re.sub(r"[{}~\\]", " ", text)


def _paragraph_spans(text):
    start = 0
    for m in re.finditer(r"\n[ \t]*\n", text):
        if text[start:m.start()].strip():
            yield start, m.start()
        start = m.end()
    if text[start:].strip():
        yield start, len(text)


def _sentence(text, start, end):
    left = max((m.end() for m in SENTENCE_END_RE.finditer(text, 0, start)), default=0)
    right = SENTENCE_END_RE.search(text, end)
    return " ".join(text[left:right.end() if right else len(text)].split())


def _matches_any(text, needles):
    low = (text or "").lower()
    return any(n.lower() in low for n in needles)


def _in_place(ctx, where):
    """Whether a limitation sentence sits where the venue's limitations convention puts it."""
    if where["abstract"] and not ctx["config"]["placement"].get("abstract_accepts"):
        return False
    place = ctx["place"]
    return (_matches_any(where["section"], place.get("section_titles", []))
            or (where["head"] and _matches_any(where["head"], place.get("paragraph_heads", [])))
            or any(rx.search(where["sentence"]) for rx in ctx["place_cues"]))


def _finding(ctx, name, token, location, message):
    spec = ctx["config"]["families"][name]
    fix = spec["fix_form"]
    if spec["severity"] != "low":
        fix += (f" If a hit must stay, record one reason for the whole family: "
                f"self_check.residual_reasons or selfcheck --residual-reasons {{\"{name}\": \"...\"}}.")
    return {
        "check_id": PREFIX + name,
        "rule": ctx["config"]["rule"],
        "layer": ctx["config"]["layer"],
        "cost_quantity": spec["cost_quantity"],
        "severity": spec["severity"],
        "location": location,
        "token": token[:60],
        "message": message,
        "fix_form": fix,
        "family": name,
    }


def _suitcase_skip(ctx, token, para, m):
    key = token.lower()
    if key in ctx["seen"]:
        return True
    ctx["seen"].add(key)
    if any(t and (t in key or key in t) for t in ctx["explain"]):
        return True
    window = para[max(0, m.start() - 60):m.end() + 90]
    return bool(ctx["definition_rx"].search(window))


def _hit(ctx, name, m, para, where, loc):
    """Turn one regex match into a finding, an in-place limitation statement, or nothing."""
    token = " ".join(m.group(0).split())
    spec = ctx["config"]["families"][name]
    if spec.get("once_per_token") and _suitcase_skip(ctx, token, para, m):
        return None
    if spec.get("placement_aware"):
        where = {**where, "sentence": _sentence(para, m.start(), m.end())}
        if (loc["path"], where["sentence"]) in ctx["sentences"]:
            return None
        ctx["sentences"].add((loc["path"], where["sentence"]))
        if _in_place(ctx, where):
            ctx["statements"].append({"location": loc, "excerpt": where["sentence"][:160]})
            return None
        return _finding(ctx, name, token, loc, (
            f"Limitation statement '{token}' sits outside the venue's limitations location "
            f"({ctx['limitations']}: {ctx['place'].get('describe', '')})."))
    return _finding(ctx, name, token, loc, f"{spec['label']}: '{token}'.")


def _precision_hits(ctx, para):
    spec = ctx["config"]["families"]["number_phrasing"].get("precision") or {}
    for m in DECIMAL_RE.finditer(para):
        digits = m.group(0).replace(".", "").lstrip("0")
        if len(m.group(1)) >= spec.get("min_decimals", 99) and len(digits) >= spec.get("min_significant_digits", 99):
            yield m


def _overlaps(span, spans):
    return any(span[0] < e and s < span[1] for s, e in spans)


def scan_segment(text, *, section_title, line_of, path, ctx):
    """Scan one section slice of masked prose; line_of maps a slice offset to a source line."""
    cleaned = clean(text, ctx["config"])
    abstracts = [(b["start"], b["end"]) for b in ls._extract_env_blocks(text, ("abstract",))]
    findings = []
    for p_start, p_end in _paragraph_spans(cleaned):
        para = cleaned[p_start:p_end]
        head_m = HEAD_CMD_RE.match(text[p_start:p_end])
        run_in = RUN_IN_HEAD_RE.match(para)
        where = {"section": section_title or "",
                 "head": head_m.group(1) if head_m else (run_in.group(1) if run_in else ""),
                 "abstract": _overlaps((p_start, p_end), abstracts)}
        skip = [m.span() for rx in ctx["skip"] for m in rx.finditer(para)]
        for name, fam in ctx["families"].items():
            taken = []
            matches = [m for rx in fam["patterns"] for m in rx.finditer(para)]
            if name == "number_phrasing":
                matches += list(_precision_hits(ctx, para))
            for m in sorted(matches, key=lambda x: (x.start(), -x.end())):
                if _overlaps(m.span(), taken) or _overlaps(m.span(), skip):
                    continue
                taken.append(m.span())
                row = _hit(ctx, name, m, para, where, {"path": path, "line": line_of(p_start + m.start())})
                if row:
                    findings.append(row)
    return findings


def check_residual_reasons(reasons, config=None):
    """Validate a per-family residual-reason mapping {family: reason}."""
    config = config or load_config()
    if reasons is None:
        return {}
    if not isinstance(reasons, dict):
        raise ValueError("residual_reasons must map a radar family to one reason, e.g. {\"apology\": \"...\"}")
    for name, reason in reasons.items():
        _family_name(name, config, "residual_reasons")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"residual_reasons.{name} needs a non-empty reason, or rewrite the flagged passages")
    return {k: v.strip() for k, v in reasons.items()}


def apply_contract(findings, craft_contract, config=None):
    """Keep configured severities only for work recording the craft contract; otherwise radar hits are advisory."""
    config = config or load_config()
    if craft_contract == config["blocking_contract"]:
        return findings
    for f in findings:
        if is_radar(f):
            f["severity"] = "low"
    return findings


def residual_rows(findings, blocking, reasons):
    """One residual row per radar family (#89: reasons are recorded per family, not per instance)."""
    rows, by_family = [], {}
    for f in findings:
        if not is_radar(f) or not (f in blocking or f.get("residual_reason")):
            continue
        row = by_family.get(f["family"])
        if row is None:
            row = by_family[f["family"]] = {"check_id": f["check_id"], "family": f["family"], "severity": f["severity"],
                                            "location": f["location"], "count": 0, "reason": reasons.get(f["family"], "")}
            rows.append(row)
        row["count"] += 1
    return rows


def limitation_guard(before, after, config=None):
    """Reject a revision that reduces tone findings while deleting an in-place limitation statement."""
    config = config or load_config()
    kept_before = (before or {}).get("limitation_statements") or []
    kept_after = (after or {}).get("limitation_statements") or []
    if len(kept_after) >= len(kept_before):
        return []
    remaining = {row["excerpt"] for row in kept_after}
    lost = [row for row in kept_before if row["excerpt"] not in remaining] or kept_before
    b = Counter(f["check_id"] for f in (before or {}).get("findings", []))
    a = Counter(f["check_id"] for f in (after or {}).get("findings", []))
    violations = []
    for name in config["guard_families"]:
        cid = PREFIX + name
        if b[cid] > a[cid]:
            violations.append({
                "removed_check": cid,
                "introduced_counter": "limitation_deleted",
                "before_counter_count": len(kept_before),
                "after_counter_count": len(kept_after),
                "reason": (f"Revision reduced {cid} but deleted a required limitation at "
                           f"{lost[0]['location'].get('path')}:{lost[0]['location'].get('line')} "
                           f"('{lost[0]['excerpt'][:80]}'). Restore the limitation where the venue puts it and "
                           f"rewrite only the flagged phrasing."),
            })
    return violations
