"""Conservative extraction of explicit abstract requirements for the first-draft preview."""

import re
import unicodedata

import edit_scope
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
))
# Some bounded forms are intentionally left for explicit interpretation.
BOUND_CUE = re.compile(rf"{AMOUNT}|"
                       rf"(?:{NUMBER})\s*(?:tokens?|bytes?|glyphs?|syllables?|lines?|pages?|letters?)\b|"
                       rf"(?:{NUMBER})\s*(?:个\s*)?(?:英语|英文|中文)?\s*(?:词元|字节|字母|音节|行|页)|"
                       rf"\blength limit\b|字数(?:限制|上限|下限)|(?:{ZH_MAX}|{ZH_MIN})\s*(?:{NUMBER})\s*$", re.I)
UNCERTAIN = re.compile(r"\b(?:unless|except(?:ion)?|between|under|over|(?<!no )fewer\s+than|less\s+than|or)\b"
                       r"|(?<!不)(?<!不得)少于|不足|超过.{0,20}(?:则|除外)|任选|或者|除非|左右|大约|[–—~～]"
                       r"|(?<=\d)\s*-\s*(?=\d)", re.I)
NON_REQUIREMENT = re.compile(r"\b(?:need not|needn't|(?:do|does) not need to|not required to|not necessary to)\b|"
                             r"不必|无需|不要求", re.I)
REQUIRE = re.compile(r"(?:\b(?:must include|must contain|include|contain|retain|keep|require)\b"
                     r"|不得删除|须(?:含有|包含|保留)|必须(?:含有|包含|保留)|包含|保留|含有)\s*(?:the (?:phrase|word)\s*)?$", re.I)
FORBID = re.compile(r"(?:\b(?:never use|must not (?:use|include|contain|write)|"
                    r"do not (?:use|include|contain|write)|avoid|omit|exclude|without|forbid)\b"
                    r"|(?:不得|不能|不要|不)(?:出现|包含|使用|含有|写入|写)|禁止(?:使用|出现)?|禁用)"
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
    limits = {}
    end, previous = 0, None
    for match in re.finditer(QUOTED, clause):
        prefix = clause[end:match.start()]
        # Keep a list's directive for a following quoted item when a bare conjunction separates the items.
        if FORBID.search(prefix):
            previous = "forbid"
        elif REQUIRE.search(prefix):
            previous = "require"
        elif not re.fullmatch(r"\s*(?:and|及|和|、|，|,)\s*", prefix, re.I):
            previous = None
        if previous:
            limits.setdefault(previous, []).append(match.group()[1:-1])
        end = match.end()
    return limits


def request_clauses(goal):
    # A coordinated noun phrase can share one bound. Only split when the grammar
    # or the presence of a preceding bound makes an independent switch plausible.
    masked = re.sub(QUOTED, lambda m: " " * len(m.group()), goal)
    start = 0
    for begin, end in [*((m.start(), m.end()) for m in CLAUSES.finditer(masked)), (len(goal), len(goal))]:
        fragment = masked[start:begin]
        mixed = ABSTRACT.search(fragment) and OTHER.search(fragment)
        offset = 0
        if mixed:
            for boundary in SCOPE_BOUNDARY.finditer(fragment):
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


def extract(goal):
    limits, unverified = {}, []
    if not goal:
        return limits, unverified
    scoped = None
    for clause in request_clauses(goal):
        if not clause:
            continue
        pattern_text = unicodedata.normalize("NFKC", re.sub(QUOTED, " ", clause))
        abstract, other = ABSTRACT.search(pattern_text), OTHER.search(pattern_text)
        if abstract:
            scoped = "abstract"
        elif other:
            scoped = "other"
        if scoped != "abstract":
            continue
        checked_spans = []
        cautious = bool(abstract or re.match(
            r"^(?:it\b|(?:must|include|contain|retain|keep|require|do\s+not|never|avoid|omit|exclude|"
            rf"without|forbid|at most|no more than|at least)\b|{ZH_MAX}|{ZH_MIN}|其|须|不得|不能|"
            r"必须|包含|保留|含有|不要|禁用|禁止)", pattern_text, re.I))
        if not cautious:
            continue
        candidates = list(BOUND_CUE.finditer(pattern_text))
        if candidates:
            if not other and not UNCERTAIN.search(pattern_text):
                for level, expression in LIMIT:
                    for match in expression.finditer(pattern_text):
                        value = number(match["number"])
                        if value <= 0:
                            continue
                        unit = match["unit"].strip()
                        key = level + ("_words" if re.fullmatch(WORD_UNIT, unit, re.I) else "_chars")
                        merge(limits, {key: value})
                        checked_spans.append(match.span())
            if any(not any(start <= cue.start() and cue.end() <= end for start, end in checked_spans)
                   for cue in candidates):
                unverified.append(clause)
        waived = NON_REQUIREMENT.search(pattern_text)
        literals = {} if waived else literal_checks(clause)
        if literals and not other and not UNCERTAIN.search(pattern_text):
            merge(limits, literals)
        elif (literals or (not waived and LITERAL_CUE.search(pattern_text))) and clause not in unverified:
            unverified.append(clause)
    return limits, list(dict.fromkeys(unverified))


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
    conflicts = [unit for unit in ("words", "chars") if limits.get("min_" + unit, 0) >
                 limits.get("max_" + unit, float("inf"))]
    conflicts.extend(sorted(set(limits.get("require", ())) & set(limits.get("forbid", ()))))
    if limits or unverified:
        return {"checks": limits, "inferred": inferred, "unverified": [text for text in unverified if text not in resolutions],
                "resolutions": resolutions, "conflicts": conflicts}
    return None


def check(limits, text):
    failures = edit_scope.literals(text, limits.get("require", []), limits.get("forbid", []))
    counts = {"words": len(text.split()), "chars": len(text)}
    if latex_text.CJK_RE.search(text) and any(name in limits for name in ("max_words", "min_words")):
        failures.append({"unverified": "CJK word segmentation is unavailable. Confirm the unit or use character counts."})
    for unit, count in counts.items():
        for name, fails in (("max_" + unit, count > limits.get("max_" + unit, float("inf"))),
                            ("min_" + unit, count < limits.get("min_" + unit, 0))):
            if fails:
                failures.append({name: limits[name], "actual": count})
    return {**counts, "failures": failures}
