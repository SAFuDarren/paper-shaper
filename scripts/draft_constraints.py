"""Conservative extraction and verification of explicit writing requirements."""

import re
import unicodedata

import edit_scope
import editorial
import latex_text
import workflow_state as core
from research_map import require

QUOTED = r'“[^”\n]+”|‘[^’\n]+’|"[^"\n]+"|(?<!\w)\'[^\'\n]+\'(?!\w)'
CLAUSES = re.compile(QUOTED + r"|[。；！？;!?\n]|\.(?=\s|$)")
EN_OTHER = r"title|body|introduction|discussion|caption|manuscript|full text|conclusion"
ZH_OTHER = r"标题|正文|引言|讨论|图注|全文|结论"
EN_SECTION = rf"(?:abstract|{EN_OTHER})\b"
ZH_SECTION = rf"(?:摘要|{ZH_OTHER})"
ABSTRACT = re.compile(r"\babstract\b|摘要", re.I)
OTHER = re.compile(rf"\b(?:{EN_OTHER})\b|{ZH_OTHER}", re.I)
EN_SCOPE_START = (r"(?:(?:please\s+)?(?:write|draft|include|add|provide|limit|keep|make|give)\s+"
                  r"(?:me\s+)?(?:(?:a|an|the)\s+)?|(?:a|an|the)\s+)")
ZH_SCOPE_START = r"(?:请\s*)?(?:写|撰写|附(?:上|带)?|加上|包含|给出|将|把)\s*(?:一(?:份|段|个)\s*)?"
SCOPE_BOUNDARY = re.compile(
    rf",?\s+(?:and|then|while|with)\s+(?=(?:{EN_SCOPE_START})?{EN_SECTION})"
    rf"|(?:[，,、]\s*(?:然后|同时|接着|另外|并(?:且)?|以及)?|并(?:且)?|然后|同时|接着|以及|和|及)"
    rf"\s*(?=(?:{ZH_SCOPE_START})?{ZH_SECTION})", re.I)
JOINT_SCOPE = re.compile(r"\b(?:together|combined|total|jointly)\b|合计|总计|总共|加起来|共计|一共", re.I)
CLEAR_SWITCH = re.compile(rf"(?:[，,、]|\b(?:then|while|with)\b|然后|接着|同时)$", re.I)
NEW_DIRECTIVE = re.compile(rf"{EN_SCOPE_START}|{ZH_SCOPE_START}", re.I)
WORD_UNIT = r"(?:English\s+)?words?\b|个?\s*(?:(?:英文|英语)\s*)?(?:单词|词(?!元))"
CHAR_UNIT = r"(?:Chinese\s+)?(?:characters?|chars?)\b|个?\s*(?:(?:中文|汉文)\s*)?(?:字符|汉字|字(?!节|母))"
UNIT = rf"{WORD_UNIT}|{CHAR_UNIT}"
ONES = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
        "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen")
TENS = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
SMALL = "|".join(reversed(ONES))
EN_NUMBER = (r"(?:(?:" + "|".join(ONES[1:10]) + r")\s+hundred(?:\s+and)?(?:\s+)?)?(?:(?:"
             + "|".join(TENS) + r")(?:[ -](?:" + "|".join(ONES[1:10]) + r"))?|(?:" + SMALL + r"))"
             r"|(?:" + "|".join(ONES[1:10]) + r")\s+hundred")
NUMBER = r"\d{1,8}|[零〇一二两三四五六七八九十百千]{1,8}|" + EN_NUMBER
AMOUNT = rf"(?P<number>{NUMBER})\s*(?P<unit>{UNIT})"
MAX_PREFIX = r"at most|(?:not?|never)\s+(?:exceed|more than)|no\s+more than|up to|max(?:imum)?(?:\s+of)?"
MIN_PREFIX = r"at least|no\s+fewer than|min(?:imum)?(?:\s+of)?"
ZH_MAX = r"(?:(?:不|不得|不要|不能|不可)超过|(?:不得|不能|不可)多于|至多|最多|上限(?:为|是)?|控制在)"
ZH_MIN = r"(?:不少于|不得少于|至少|不低于)"
LIMIT = tuple((kind, re.compile(pattern, re.I)) for kind, pattern in (
    ("max", rf"(?:\b(?:{MAX_PREFIX})\b|{ZH_MAX})\s*[:：]?\s*{AMOUNT}"),
    ("max", rf"{AMOUNT}\s*(?:以内|内|以下|为上限|(?:or\s+)?max(?:imum)?\b)"),
    ("max", rf"\blimit\s+(?:the\s+)?abstract\s+to\s+{AMOUNT}"),
    ("min", rf"(?:\b(?:{MIN_PREFIX})\b|{ZH_MIN})\s*[:：]?\s*{AMOUNT}"),
    ("min", rf"{AMOUNT}\s*(?:以上|为下限)"),
    ("max", rf"(?P<number>{NUMBER})\s*[-‑]\s*(?P<unit>word|character)\s+limit\b"),
    ("exact", rf"(?:\bexactly\b|恰好|刚好|正好|恰为)\s*{AMOUNT}"),
))
# Some bounded forms are intentionally left for explicit interpretation.
BOUND_CUE = re.compile(rf"{AMOUNT}|(?:{NUMBER})\s*[-‑]\s*(?:word|character)\b|"
                       rf"(?:{NUMBER})\s*(?:tokens?|bytes?|glyphs?|syllables?|lines?|pages?|letters?)\b|"
                       rf"(?:{NUMBER})\s*(?:个\s*)?(?:英语|英文|中文)?\s*(?:词元|字节|字母|音节|行|页)|"
                       rf"\blength limit\b|字数(?:限制|上限|下限)|(?:{ZH_MAX}|{ZH_MIN})\s*(?:{NUMBER})\s*$", re.I)
UNCERTAIN = re.compile(r"\b(?:unless|except(?:ion)?|between|under|over|(?<!no )fewer\s+than|less\s+than|or)\b"
                       r"|(?<!不)(?<!不得)少于|不足|超过.{0,20}(?:则|除外)|任选|或者|除非|左右|大约|[–—~～]"
                       r"|(?<=\d)\s*-\s*(?=\d)", re.I)
NON_REQUIREMENT = re.compile(r"\b(?:need not|needn't|(?:do|does) not need to|not required to|not necessary to)\b|"
                             r"不必|无需|不要求", re.I)
REQUIRE = re.compile(r"(?:\b(?:must include|must contain|must use|include|contain|retain|keep|require)\b"
                     r"|不得删除|须(?:含有|包含|包括|保留)|必须(?:含有|包含|包括|保留|用)|包含|包括|保留|含有)\s*(?:the (?:phrase|word)\s*)?$", re.I)
FORBID = re.compile(r"(?:\b(?:never use|must not (?:use|include|contain|write|mention|say)|"
                    r"do not (?:use|include|contain|write|mention|say)|avoid|omit|exclude|without|forbid)\b"
                    r"|(?:不得|不能|不要|不|别)(?:出现|包含|包括|使用|含有|写入|写|提及|提到|说|用)|禁止(?:使用|出现)?|禁用)"
                    r"\s*(?:the (?:phrase|word)\s*)?$", re.I)
LITERAL_CUE = re.compile(r"\b(?:must (?:include|contain|not use|not include)|retain|omit|avoid|forbid)"
                         r"\s+(?:the\s+)?(?:literal|phrase|word|term)\b|"
                         r"(?:保留|禁用|不得使用|必须包含)(?:字面|原词|词语|用词|词句)", re.I)
KEYS = {"max_words", "max_chars", "min_words", "min_chars", "require", "forbid"}


def validate(limits):
    require(isinstance(limits, dict) and not set(limits) - KEYS, "invalid abstract_checks fields")
    for key in ("require", "forbid"):
        values = limits.get(key, [])
        require(isinstance(values, list) and all(core.nonempty(s) for s in values), key + " needs literal strings")
    for key in KEYS.intersection(limits) - {"require", "forbid"}:
        require(type(limits[key]) is int and limits[key] > 0, key + " must be a positive integer")


def number(token):
    if token.isdecimal():
        return int(token)
    digits = dict(zip("零一二三四五六七八九〇两", (*range(10), 0, 2)))
    units = {"十": 10, "百": 100, "千": 1000}
    if all(char in digits or char in units for char in token):
        if all(char in digits for char in token):
            return int("".join(str(digits[char]) for char in token))
        result, pending = 0, None
        for char in token:
            if char in digits:
                pending = digits[char]
            else:
                result += (1 if pending is None else pending) * units[char]
                pending = None
        return result + (pending or 0)
    values = {**{word: i for i, word in enumerate(ONES)}, **{word: (i + 2) * 10 for i, word in enumerate(TENS)}}
    parts = token.casefold().replace("-", " ").split()
    if "hundred" in parts:
        return values[parts[0]] * 100 + sum(values[word] for word in parts[2:] if word != "and")
    return sum(values[word] for word in parts)


def merge(limits, additions):
    for key, value in additions.items():
        if key in ("require", "forbid"):
            limits[key] = list(dict.fromkeys([*limits.get(key, []), *value]))
        elif key.startswith("max"):
            limits[key] = min(limits.get(key, value), value)
        else:
            limits[key] = max(limits.get(key, value), value)


def literal_checks(clause):
    limits, safe_or = {}, []
    end, previous = 0, None
    for match in re.finditer(QUOTED, clause):
        prefix = clause[end:match.start()]
        if FORBID.search(prefix):
            previous = "forbid"
        elif REQUIRE.search(prefix):
            previous = "require"
        elif previous == "forbid" and re.fullmatch(r"\s*(?:or|nor|或(?:者)?)\s*", prefix, re.I):
            # Neither quoted alternative may appear. This does not apply to positive alternatives.
            safe_or.append((end, match.start()))
        elif not re.fullmatch(r"\s*(?:,|，|、)?\s*(?:and|及|和|、|，|,)?\s*", prefix, re.I):
            previous = None
        if previous:
            limits.setdefault(previous, []).append(match.group()[1:-1])
        end = match.end()
    for lo, hi in reversed(safe_or):
        clause = clause[:lo] + " " + clause[hi:]
    return limits, pattern_text(clause)


def request_clauses(goal, *, one_section=False):
    # A coordinated noun phrase can share one bound. Only split when the grammar
    # or the presence of a preceding bound makes an independent switch plausible.
    masked = re.sub(QUOTED, lambda m: " " * len(m.group()), goal)
    punctuation = SECTION_PUNCT if one_section else CLAUSES
    scope_switch = SECTION_SWITCH if one_section else SCOPE_BOUNDARY
    quotes = list(re.finditer(QUOTED, goal)) if one_section else []
    joins = [(a.end(), b.start()) for a, b in zip(quotes, quotes[1:])
             if re.fullmatch(r"\s*[,，]\s*(?:and\s*)?", goal[a.end():b.start()], re.I)]
    start = 0
    boundaries = [(m.start(), m.end()) for m in punctuation.finditer(masked)
                  if not any(lo <= m.start() < hi for lo, hi in joins)]
    for begin, end in [*boundaries, (len(goal), len(goal))]:
        fragment = masked[start:begin]
        mixed = one_section or (ABSTRACT.search(fragment) and OTHER.search(fragment))
        offset = 0
        if mixed:
            for boundary in scope_switch.finditer(fragment):
                preceding = fragment[offset:boundary.start()]
                following = fragment[boundary.end():]
                connector = boundary.group().strip()
                if JOINT_SCOPE.search(fragment[offset:]) and not any(
                    expression.search(preceding) for _, expression in LIMIT
                ):
                    continue
                if (BOUND_CUE.search(preceding) or NEW_DIRECTIVE.match(following)
                        or CLEAR_SWITCH.search(connector) or connector.startswith((",", "，", "、"))):
                    yield goal[start + offset:start + boundary.start()].strip()
                    offset = boundary.end()
        yield goal[start + offset:begin].strip()
        start = end


def clause_limits(clause, text, blocked, *, separate_han=False):
    limits, unverified = {}, False
    checked_spans = []
    waived = NON_REQUIREMENT.search(text)
    literals, literal_text = ({}, "") if waived else literal_checks(clause)
    candidates = list(BOUND_CUE.finditer(text))
    if not (blocked or UNCERTAIN.search(literal_text or text)):
        for level, expression in LIMIT:
            for match in expression.finditer(text):
                value = number(match["number"])
                if value <= 0:
                    continue
                unit = match["unit"].strip()
                if re.fullmatch(WORD_UNIT, unit, re.I):
                    measure = "words"
                elif separate_han and unit.endswith("汉字"):
                    measure = "han_chars"
                else:
                    measure = "chars"
                levels = ("min", "max") if level == "exact" else (level,)
                merge(limits, {bound + "_" + measure: value for bound in levels})
                checked_spans.append(match.span())
    if any(not any(start <= cue.start() and cue.end() <= end for start, end in checked_spans)
           for cue in candidates):
        unverified = True
    if literals and not (blocked or UNCERTAIN.search(literal_text)):
        merge(limits, literals)
    elif literals or (not waived and LITERAL_CUE.search(text)):
        unverified = True
    return limits, unverified


def extract(goal):
    limits, unverified = {}, []
    if not goal:
        return limits, unverified
    scoped = None
    for clause in request_clauses(goal):
        if not clause:
            continue
        text = pattern_text(clause)
        abstract, other = ABSTRACT.search(text), OTHER.search(text)
        if abstract:
            scoped = "abstract"
        elif other:
            scoped = "other"
        if scoped != "abstract":
            continue
        cautious = bool(abstract or re.match(
            r"^(?:it\b|(?:must|include|contain|retain|keep|require|do\s+not|never|avoid|omit|exclude|"
            rf"without|forbid|at most|no more than|at least)\b|{ZH_MAX}|{ZH_MIN}|其|须|不得|不能|别|"
            r"必须|包含|保留|含有|不要|禁用|禁止)", text, re.I))
        if not cautious:
            continue
        values, unresolved = clause_limits(clause, text, bool(other))
        merge(limits, values)
        if unresolved:
            unverified.append(clause)
    return limits, list(dict.fromkeys(unverified))


SECTION_KEYS = {
    **{key: key for key in editorial.SECTIONS},
    **{name.replace("-", " "): key for name, key in editorial.UNIT_NAMES.items()},
    **{key.replace("-", " "): key for key in editorial.SECTIONS},
    **{name: "other" for name in (*EN_OTHER.split("|"), *ZH_OTHER.split("|"))
       if name not in {"title", "introduction", "discussion", "标题", "引言", "讨论"}},
}
ENGLISH_NAMES = sorted((name for name in SECTION_KEYS if name.isascii()), key=len, reverse=True)
CHINESE_NAMES = sorted((name for name in SECTION_KEYS if not name.isascii()), key=len, reverse=True)
WRITING_SECTION = r"(?:\b(?:" + "|".join(map(re.escape, ENGLISH_NAMES)) + r")\b|" + "|".join(CHINESE_NAMES) + ")"
SECTION_MENTION = re.compile(WRITING_SECTION, re.I)
SECTION_SWITCH = re.compile(
    rf"""(?:\s+(?:and|then|while)\s+|然后|并(?:且)?|同时|以及)\s*(?=
         (?:{EN_SCOPE_START}|{ZH_SCOPE_START})?{WRITING_SECTION})""", re.I | re.X
)
SECTION_PUNCT = re.compile(r"[。；！？：，,;!?:\n]|\.(?=\s|$)")
STRUCTURE_SERIES = re.compile(
    r"(?:按(?:照)?|采用|依(?:照)?|以|following|in the order of)\s*"
    r"(?:[\u4e00-\u9fffA-Za-z ]{1,18}\s*[-–—→/／]\s*)+[\u4e00-\u9fffA-Za-z ]{1,18}?"
    r"(?=\s*(?:[一二三四五六七八九十\d]+(?:个)?(?:句|部分)|(?:来)?(?:撰?写|组织)|[，,。；;]|$))", re.I)
BODY_ONLY = re.compile(r"只(?:交付?|给|返回|输出)(?:文章)?正文|只要正文|仅(?:交付?|给|返回|输出)?正文"
                       r"|\b(?:only|just)\s+(?:the\s+)?(?:body|prose|text)\b"
                       r"|\b(?:body|prose|text)\s+only\b", re.I)
WHITESPACE_REQUIRED = re.compile(r"包含空格|含空格|计(?:入|算)空格|\binclud(?:e|es|ing)\s+(?:all\s+)?(?:white)?spaces?\b",
                                 re.I)
PER_CANDIDATE = re.compile(
    r"每(?:一)?(?:个|条|版|项|则|份|篇|段|节|章|句|题名|标题)"
    r"|\beach\b|\bper\s+(?:title|heading|option|version|candidate|sentence|paragraph)\b",
    re.I,
)
PHRASE_WRITING = re.compile(r"\b(?:write|draft|rewrite|revise|trim|shorten|extend|limit|keep|prepare|compose)\b"
                            r"|(?:写|撰写|改写|压缩|缩短|修订|限制|完成)", re.I)

SCOPE_PREPOSITION = re.compile(r"(?:\b(?:in|for|inside|within|throughout)\s+(?:(?:the|a|an)\s+)?"
                               r"|在|于|针对)\s*$", re.I)


def pattern_text(clause):
    text = unicodedata.normalize("NFKC", re.sub(QUOTED, " ", clause))
    return BODY_ONLY.sub(" ", STRUCTURE_SERIES.sub(" ", text))


AMBIGUOUS_BODY = "ambiguous-body"
BODY_LABELS = {"body", "正文"}
BODY_SUFFIX = re.compile(r"\s*(?:['’]s|的)?\s*(?:章节|部分|段落?|节|section(?:['’]s)?)?\s*的?\s*", re.I)
BODY_PREFIX = re.compile(r"\s+of\s+(?:the\s+)?", re.I)
FULL_BODY = re.compile(
    r"(?:整篇(?:论文|文章|稿件)?|全文|全稿|论文|文章|稿件)\s*的?\s*$"
    r"|\b(?:main|(?:paper|manuscript|article)(?:['’]s)?(?:\s+main)?)\s*$",
    re.I,
)
SECTION_SUBJECT = re.compile(r"\s*(?:(?:the|a|an|this|our|my)\s+|(?:本|该|此|这(?:个|段|节|篇)))?\s*", re.I)


def section_scope(text):
    """Distinguish the named section's prose, whole-manuscript body, and bare body."""
    matches = list(SECTION_MENTION.finditer(text))
    if not matches:
        return set()
    labels = [match[0].casefold() for match in matches]
    prefix = text[:matches[0].start()]
    body_scope = BODY_LABELS.intersection(labels) and (SECTION_SUBJECT.fullmatch(prefix) or FULL_BODY.search(prefix))
    if not (
        not prefix.strip() or body_scope or PHRASE_WRITING.search(prefix) or
        any(SCOPE_PREPOSITION.search(text[:match.start()]) for match in matches) or
        BOUND_CUE.search(text) or JOINT_SCOPE.search(text)
    ):
        return set()
    scoped = set()
    for index, (label, match) in enumerate(zip(labels, matches)):
        if label not in BODY_LABELS:
            scoped.add(SECTION_KEYS[label])
        elif ((index > 0 and labels[index - 1] not in BODY_LABELS
               and BODY_SUFFIX.fullmatch(text[matches[index - 1].end():match.start()]))
              or (index + 1 < len(matches) and labels[index + 1] not in BODY_LABELS
                  and BODY_PREFIX.fullmatch(text[match.end():matches[index + 1].start()]))):
            continue
        elif FULL_BODY.search(text[:match.start()]):
            scoped.add("other")
        else:
            scoped.add(AMBIGUOUS_BODY)
    return scoped


def focused(goal, section):
    """Resolve requirements for an already selected section without applying unrelated section limits."""
    limits, unverified = {}, []
    scoped = {section}
    for clause in request_clauses(goal, one_section=True):
        if not clause:
            continue
        text = pattern_text(clause)
        explicit = section_scope(text)
        if explicit:
            scoped = explicit
        if section not in scoped and AMBIGUOUS_BODY not in scoped:
            continue
        blocked = (AMBIGUOUS_BODY in scoped or len(scoped) > 1
                   or bool(WHITESPACE_REQUIRED.search(text) or PER_CANDIDATE.search(text)))
        added, unknown = clause_limits(clause, text, blocked, separate_han=True)
        merge(limits, added)
        if unknown:
            unverified.append(clause)
    return {"checks": limits, "unverified": list(dict.fromkeys(unverified)), "conflicts": conflicts_in(limits)}


def conflicts_in(limits):
    conflicts = [unit for unit in ("words", "chars", "han_chars") if limits.get("min_" + unit, 0) >
                 limits.get("max_" + unit, float("inf"))]
    conflicts.extend(sorted(set(limits.get("require", ())) & set(limits.get("forbid", ()))))
    return conflicts


def resolve(spec):
    explicit = spec.get("abstract_checks", {})
    validate(explicit)
    inferred, unverified = extract(spec.get("goal"))
    resolutions = spec.get("abstract_check_resolutions", {})
    require(isinstance(resolutions, dict) and set(resolutions) <= set(unverified),
            "abstract_check_resolutions keys must be exact current unverified request excerpts")
    limits = {}
    for text, row in resolutions.items():
        require(isinstance(row, dict) and core.nonempty(row.get("basis")), "constraint resolution needs a basis")
        checks = row.get("checks")
        validate(checks)
        require(checks and any(checks.values()), "constraint resolution needs a nonempty mechanical check")
        merge(limits, checks)
    merge(limits, explicit)
    merge(limits, inferred)
    conflicts = conflicts_in(limits)
    if limits or unverified:
        return {"checks": limits, "inferred": inferred, "unverified": [text for text in unverified if text not in resolutions],
                "resolutions": resolutions, "conflicts": conflicts}
    return None


def check(limits, text, *, nonspace=False):
    failures = edit_scope.literals(text, limits.get("require", []), limits.get("forbid", []))
    han = len(latex_text.CJK_RE.findall(text))
    counts = {"words": len(text.split()), "chars": sum(not ch.isspace() for ch in text) if nonspace else len(text)}
    if nonspace:
        counts["han_chars"] = han
    for unit, count in counts.items():
        if unit == "words" and han and any(name in limits for name in ("max_words", "min_words")):
            failures.append({"unverified": "CJK word segmentation is unavailable. Confirm the unit or use character counts."})
            if nonspace:
                continue
        for name, fails in (("max_" + unit, count > limits.get("max_" + unit, float("inf"))),
                            ("min_" + unit, count < limits.get("min_" + unit, 0))):
            if fails:
                failures.append({name: limits[name], "actual": count})
    return {**counts, "failures": failures}
