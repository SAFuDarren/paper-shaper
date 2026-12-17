"""Locate possible new quantitative claims in high-level manuscript sections."""

from decimal import Decimal
import re

import ladder_scan as ls
import latex_text as lt
import manuscript_audit as ma
import workflow_state as core
from research_map import keyed, require

BOUNDARY = re.compile(r"\\(?:(?:begin|end)\s*\{(?:abstract|document)\}|"
                      r"(?:section|subsection|subsubsection)\*?(?:\[[^\]]*\])?\s*\{)")
LATE_SECTION = re.compile(r"\b(?:discussion|conclusions?|implications|concluding remarks|interpretation|outlook)\b"
                          r"|讨论|结论|启示|结语|结果解读", re.I)
DECREASE = re.compile(r"\b(?:reduc\w*|decreas\w*|declin\w*|dropp\w*|drop|fall\w*|fell|lower\w*)\b"
                      r"|降(?:低|至|为|到)|减少|下降", re.I)
INCREASE = re.compile(r"\b(?:increas\w*|rais\w*|ris(?:e|es|en|ing)|rose|grew|higher)\b|提高|提升|增加|上升|升至", re.I)
REVERSAL = re.compile(r"\b(?:revers\w*|flipp\w*|flip|switch\w* (?:the )?(?:sign|order|rank\w*)|"
                      r"chang(?:e[sd]?|ing) (?:the )?sign|(?:opposite|opposing) (?:effect|direction|ordering|rank\w*))\b"
                      r"|反转|翻转|逆转|由正转负|由负转正|(?:排序|次序|次第|效应|趋势|方向)(?:完全)?相反", re.I)
OUTCOME_OTHER = re.compile(r"\b(?:improv\w*|outperform\w*|achiev\w*|gain\w*|yield\w*|"
                           r"reach\w*|remain\w*)\b|超过|达到|改善|优于", re.I)
OBSERVATION = re.compile(r"\b(?:observ\w*|found|measured|detect\w*|record\w*|confirm\w*|show(?:ed|s)|"
                         r"return(?:ed|s)|reveal(?:ed|s)|yield(?:ed|s))\b"
                         r"|观察到|检出|测得|发现|显示|证实", re.I)
EMPIRICAL_CONTEXT = re.compile(
    r"\b(?:experiment\w*|runs?|trials?|tests?|benchmark\w*|replicat\w*|samples?|cohorts?|comparison|cases?)\b"
    r"|实验|测试|样本|数据|基准|重复|对照", re.I)
METRIC = re.compile(r"\b(?:errors?|varianc\w*|accurac\w*|precision|recall|loss\w*|score\w*|latenc\w*|"
                    r"rates?|times?|gains?|speed\w*|bias\w*|coverag\w*|performance|a[up]roc|f1|runtime)\b"
                    r"|误差|偏差|方差|准确率|精确率|召回率|时间|延迟|速度|比率|收益|分数|效应|性能", re.I)
MEASURED_VALUE = re.compile(r"\d[\d.,]*\s*(?:%|％|percent(?:age points?)?\b|fold\b|ms\b|seconds?\b|倍)"
                            r"|\b(?:by|from|to)\s+[+-]?\d|(?:降低|增加|提升|达到|减少|下降|降至|升至)(?:了|至)?\s*[+-]?\d", re.I)
ATTRIBUTED = re.compile(r"\b(?:prior work|previous stud(?:y|ies)|previous work|earlier stud(?:y|ies)|reported by|"
                        r"according to|et\s+al|(?:an?|the) independent study)\b|已有研究|以往研究|此前研究|前人|据.+报道", re.I)
SELF = re.compile(r"\b(?:we|ours?|this (?:study|paper|work|experiment))\b|我们|本文|本研究", re.I)
VERB_VALUE = re.compile(r"\b(?:was|were|is|are|equal(?:led|s)?|measured at|stood at)\s+[+-]?\d"
                        r"|(?:=|为|达|测得|约为)\s*[+-]?\d", re.I)
CONTEXT = re.compile(r"\b(?:design target|threshold setting|hypothes\w*|expected|target\w*|would|may|could|"
                     r"planned|goal|analysis setting|simulat\w*\s+scenari\w*)\b|"
                     r"目标|假设|阈值设为|预计|计划|预期|可能", re.I)
FUTURE_TEST = re.compile(r"\b(?:will|plan to|intend to|propose to|aim to|should)\s+(?:"
                         r"test|evaluate|examine|determine|investigate|measure|study|assess|explore|verify|record|report|estimate|compute|calculate)\b"
                         r"|(?:将(?:来)?|计划|拟|有待)(?:在.{0,12}中)?(?:测试|检验|验证|考察|测量)", re.I)
HYPOTHESIS = re.compile(r"^(?:we hypothesi[sz]e|we expect|if\b|suppose\b|assuming\b|"
                        r"假设|如果|若|我们(?:假设|预期))", re.I)


MANTISSA = r"[+-]?(?:\d{1,24}(?:\.\d{1,24})?|\.\d{1,24})"
EXPONENT = r"[+-]?\d{1,3}"
VALUE = rf"{MANTISSA}(?:[eE]{EXPONENT})?"
TEX_SPACE = r"(?:\s|\\[,;:!])*"
MULTIPLY = r"(?:\\(?:times|cdot)(?![A-Za-z@])|[×·*])"
VALUE_END = rf"(?![A-Za-z0-9_^]|[.]\d|{TEX_SPACE}(?:{MULTIPLY}|[/^]|[+-]\s*\d))"
TEX_SCIENTIFIC = re.compile(
    rf"(?<![A-Za-z0-9_.\\])(?:(?P<coefficient>{MANTISSA}){TEX_SPACE}{MULTIPLY}{TEX_SPACE}|(?P<sign>[+-])?)"
    rf"10\s*\^\s*\{{\s*(?P<exponent>{EXPONENT})\s*\}}{VALUE_END}"
)
STAT_NAMES = {
    "p": r"(?i:\bp[-–\s]values?\b)|[pP]\s*值",
    "sensitivity": r"(?i:\bsensitivity\b)|灵敏度|敏感度",
    "specificity": r"(?i:\bspecificity\b)|特异度",
    "effect-size": r"(?i:\beffect sizes?\b)|效应量",
    "odds-ratio": r"(?i:\bodds ratios?\b)|\bOR\b|比值比|优势比",
    "risk-ratio": r"(?i:\b(?:relative risks?|risk ratios?)\b)|\bRR\b|相对风险",
    "hazard-ratio": r"(?i:\bhazard ratios?\b)|\bHR\b|风险比",
    "cohen-d": r"(?i:\bCohen['’]s\s+d\b)|Cohen\s*d",
    "correlation": r"(?i:\bcorrelation coefficients?\b)|相关系数",
    "standard-error": r"(?i:\bstandard errors?\b)|标准误",
    "t-statistic": r"(?i:\bt[-\s]statistics?\b)|\bt\s*\(\s*\d+\s*\)|[tT]\s*统计量",
    "f-statistic": r"(?i:\bf[-\s]statistics?\b)|\bF\s*\(\s*\d+\s*[,;]\s*\d+\s*\)|[fF]\s*统计量",
    "chi-square": r"(?i:\bchi[-\s]square(?: statistic)?\b)|χ\s*[²2]|卡方统计量",
}
COMPARATOR = r"<=|>=|[=<>\u2264\u2265]|不超过|不低于|小于|大于|等于"
STAT_ASSIGNMENT = rf"(?:(?P<op>{COMPARATOR})|(?:of|was|is|:|：|为|是)\s*){TEX_SPACE}(?P<value>{VALUE}){VALUE_END}"
NAMED_STATISTICS = {name: re.compile(rf"(?:{pattern})\s*{STAT_ASSIGNMENT}")
                    for name, pattern in STAT_NAMES.items()}
P_NOTATION = re.compile(rf"\b[pP]\s*(?={COMPARATOR}){STAT_ASSIGNMENT}")
STAT_CONTEXT = re.compile(r"\b(?:test|statistical|significan\w*|association|hypothesis|coefficient|"
                          r"interval|correlation|analysis|estimate|(?:group|mean|statistically significant)\s+differences?)\b|检验|显著|统计|相关|区间|估计|假设|组间差异", re.I)
DESIGN_VALUE = re.compile(r"\b(?:pre[-\s]?specifi\w*|preregister\w*|a priori|cut[-\s]?off|"
                          r"threshold|criteri\w*|critical value|we (?:set|defined|specified|used|treated|considered))\b"
                          r"|预先|预设|预注册|阈值|临界值|设为|规定|标准为", re.I)
REPLICATION_CONTEXT = re.compile(r"\b(?:independent|external|held[-\s]out|first|second|third|fourth|fifth|another|separate|additional)"
                                 r"\s+(?:[A-Za-z-]+\s+){0,2}(?:cohort|sample|dataset|trial|study|population|site|"
                                 r"validation)\w*\b|独立(?:的)?(?:队列|样本|数据|试验|复验|验证)|"
                                 r"(?:另一|第[一二三四五]|外部)(?:批|组|个)?(?:队列|样本|数据集|人群|试验)", re.I)
REPLICATION_ASSERTION = re.compile(
    r"\b(?:replicat(?:ed|es)|reproduc(?:ed|es)|confirm(?:ed|s)|verifi(?:ed|es)|validat(?:ed|es)|(?:failed to|did not|could not|unable to|cannot|couldn't|didn't)\s+(?:replicate|reproduce|confirm|verify|validate))\b"
    r"|复现|复验|(?:重复|独立)?验证(?:了|到)|证实(?:了)?|再次发现|重现", re.I)
COHORT_ORDINAL = re.compile(r"\b(?:first|second|third|fourth|fifth)\b|第[一二三四五]", re.I)
ORDINALS = dict(zip(("第一", "第二", "第三", "第四", "第五"), ("first", "second", "third", "fourth", "fifth")))
NEGATED = re.compile(r"\b(?:not|no|failed to|unable to|cannot|didn't|doesn't|couldn't)\b|未能|没有|并未|不曾|未(?:复|验|证)", re.I)

def requested_sections(rows):
    require(isinstance(rows, list), "late_sections needs a list of manuscript path and heading records")
    chosen = set()
    for row in rows:
        require(isinstance(row, dict) and core.nonempty(row.get("path")) and core.nonempty(row.get("title")),
                "late_sections needs a manuscript path and section title")
        selector = (row["path"], " ".join(row["title"].split()))
        require(selector not in chosen, "duplicate late_sections locator")
        chosen.add(selector)
    return chosen


def pieces(root, entry, files, requested):
    """Read main-text fragments in order, retaining section roles across literal inputs."""
    in_document, in_abstract, section_roles = False, False, {}
    matched = set()
    for chunk in ls.traverse_latex(root, [entry], files=files):
        if chunk["in_appendix_at_start"]:
            break
        source = chunk["source"]
        cutoff = ls.APPENDIX_RE.search(source)
        if cutoff:
            source = source[:cutoff.start()]
        cursor = 0
        for m in BOUNDARY.finditer(source):
            if m.start() < cursor:
                continue
            if in_document:
                yield fragment(chunk, source, cursor, m.start(), in_abstract, any(section_roles.values()))
            cursor = m.end()
            command = m.group()
            if "document" in command:
                in_document = command.startswith(r"\begin")
                if not in_document:
                    require(requested <= matched, "late_sections must locate current main-text section titles")
                    return
            elif "abstract" in command:
                in_abstract = command.startswith(r"\begin")
            else:
                heading, cursor = ma.latex_group(source, cursor - 1, "}")
                level = 3 if command.startswith(r"\subsubsection") else 2 if command.startswith(r"\subsection") else 1
                title = lt.reader_text(heading or "")
                selector = (chunk["path"], title)
                if selector in requested:
                    require(selector not in matched, "late_sections pathname and title must locate one heading")
                    matched.add(selector)
                section_roles = {k: role for k, role in section_roles.items() if k < level}
                section_roles[level] = selector in requested or bool(LATE_SECTION.search(title))
        if in_document:
            yield fragment(chunk, source, cursor, len(source), in_abstract, any(section_roles.values()))
    require(requested <= matched, "late_sections must locate current main-text section titles")


def fragment(chunk, source, start, end, in_abstract, late_section):
    region = "abstract" if in_abstract else "discussion" if late_section else "body"
    return region, chunk["path"], chunk["start_line"] + source.count("\n", 0, start), source[start:end]


def sentences(source, first_line):
    for kind, line, para in ls._paragraphs_from_piece(source, first_line):
        if kind != "para":
            continue
        masked = lt.ABBREV_RE.sub(lambda m: m.group().replace(".", "\x01"), para)
        masked = ls.CITE_TOKEN_RE.sub(lambda m: re.sub(r"[^\n]", "x", m.group()), masked)
        start = 0
        for lo, hi in [*((m.end(), m.end()) for m in lt.SENTENCE_SPLIT_RE.finditer(masked)),
                       (len(para), len(para))]:
            raw = para[start:lo]
            if raw.strip():
                yield line + para.count("\n", 0, start + len(raw) - len(raw.lstrip())), raw.strip()
            start = hi


def clean(text):
    text = lt.reader_text(text.replace(r"\%", "%"))
    text = re.sub(r"(?<!\\)\$|\\[()[\]]", "", text)
    operators = {"le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "lt": "<", "gt": ">"}
    return re.sub(r"\\(leq?|geq?|lt|gt)(?![A-Za-z@])", lambda match: operators[match[1]], text)


def scientific_literals(text):
    """Normalize just base-ten scientific literals for the numeric readers."""
    def normalize(match):
        coefficient = match["coefficient"] or (match["sign"] or "") + "1"
        return f"{coefficient}e{match['exponent']}"

    return TEX_SCIENTIFIC.sub(normalize, text)

QUANTITY = re.compile(rf"(?<![A-Za-z0-9_.])({VALUE})(?![A-Za-z0-9_]|[.]\d)"
                      r"[ \t]*(%|％|percentage points?\b|percent\b|个百分点|"
                      r"milliseconds?\b|ms\b|毫秒|seconds?\b|秒|fold\b|倍)?", re.I)


def numbers(text):
    # Decode commas inside a numeric token. Keep letters and formula boundaries out of the value set.
    normalized = scientific_literals(re.sub(r"(?<=\d),(?=\d{3}\b)", "", text))
    aliases = {
        "%": "%", "％": "%", "percent": "%", "percentage point": "pp", "percentage points": "pp",
        "个百分点": "pp", "millisecond": "ms", "milliseconds": "ms", "ms": "ms", "毫秒": "ms",
        "second": "s", "seconds": "s", "秒": "s", "fold": "fold", "倍": "fold",
    }
    return {(Decimal(amount), aliases.get(unit.casefold(), "")) for amount, unit in
            ((m[1], m[2] or "") for m in QUANTITY.finditer(normalized))}



def direction(text):
    return {kind for kind, pattern in (("decrease", DECREASE), ("increase", INCREASE), ("reversal", REVERSAL))
            if pattern.search(text)}


def metric_value(text):
    """Look for a value assigned to a metric, not a count elsewhere in the sentence."""
    for match in METRIC.finditer(text):
        tail = text[match.end():match.end() + 52]
        if VERB_VALUE.search(tail):
            return True
        attached = re.match(r"\s*(?:of\b|:|：|\(|约|约为)\s*[+-]?\s*\d", tail, re.I)
        if attached:
            return True
    return False


def statistical_values(text):
    """Match named statistics with attached values. Bare p needs a statistical context."""
    text = scientific_literals(text)
    aliases = {"≤": "<=", "≥": ">=", "小于": "<", "大于": ">", "不超过": "<=", "不低于": ">=", "等于": "="}
    patterns = list(NAMED_STATISTICS.items())
    if STAT_CONTEXT.search(text):
        patterns.append(("p", P_NOTATION))
    return {(kind, aliases.get(match["op"], match["op"] or "="), Decimal(match["value"]))
            for kind, pattern in patterns for match in pattern.finditer(text)}


def replication(text):
    context = REPLICATION_CONTEXT.search(text)
    if context and REPLICATION_ASSERTION.search(text):
        rank = COHORT_ORDINAL.search(context[0])
        ordinal = ORDINALS.get(rank[0], rank[0].casefold()) if rank else None
        return bool(NEGATED.search(text)), ordinal
    return None


def prospective_or_context(text):
    future = list(FUTURE_TEST.finditer(text))
    observed = any(not any(plan.start() <= match.start() < plan.end() for plan in future)
                   for match in OBSERVATION.finditer(text))
    return HYPOTHESIS.search(text) or (future or DESIGN_VALUE.search(text)) and not observed


def result_kind(text):
    trend = direction(text)
    if re.search(r"\d", text) and (statistical_values(text) or (numbers(text) and
            (metric_value(text) or (trend or OUTCOME_OTHER.search(text)) and MEASURED_VALUE.search(text)))):
        return "quantitative"
    if replication(text):
        return "qualitative"
    observed = OBSERVATION.search(text) or EMPIRICAL_CONTEXT.search(text)
    if trend and observed:
        if "reversal" in trend or METRIC.search(text):
            return "qualitative"
    return None


def compatible_reporting(text, established, kind):
    """Reject explicit opposite directions and require overlap for qualitative paraphrases."""
    old = direction(established)
    new = direction(text)
    if old and new and old.isdisjoint(new):
        return False
    replicate = replication(text)
    if replicate and replicate != replication(established):
        return False
    if kind == "quantitative":
        identified = statistical_values(text)
        return numbers(text) <= numbers(established) and identified <= statistical_values(established)
    if replicate:
        return True
    if not old or not new:
        return False
    english = lambda msg: {word.casefold() for word in lt.WORD_RE.findall(msg) if len(word) > 3}
    cjk = lambda msg: {pair for run in re.findall(r"[\u3400-\u9fff]+", msg)
                       for pair in (run[i:i + 2] for i in range(len(run) - 1))}
    return bool(english(text) & english(established) or cjk(text) & cjk(established))


def collect(root, entry, files, locations, claims, *, late_sections=()):
    """Record candidate locations and earlier body passages for each dated reading."""
    output, body, claim_body = [], {}, {}
    chosen = requested_sections(late_sections) if late_sections != () else set()
    for index, (region, path, first_line, snippet) in enumerate(pieces(root, entry, files, chosen)):
        if region == "body":
            for key, loc in locations.items():
                if key in claim_body or loc["path"] != path:
                    continue
                quote = loc.get("quote")
                label_here = "label_line" in loc and (
                    first_line <= loc["label_line"] < first_line + len(snippet.splitlines()))
                if (quote and quote in snippet) or label_here:
                    claim_body[key] = (loc, index)
        for line, raw in sentences(snippet, first_line):
            text = clean(raw)
            kind = result_kind(text)
            if not kind:
                continue
            if prospective_or_context(text):
                continue
            cited = bool(ls.CITE_TOKEN_RE.search(raw))
            if cited and ATTRIBUTED.search(text) and not SELF.search(text):
                continue
            loc = {"path": path, "line": line, "section": region, "text": text, "kind": kind}
            if region == "body":
                body.setdefault(text, []).append((loc, index))
            else:
                loc["id"] = core.packed(loc)
                output.append((loc, index, cited))

    pending = []
    for loc, index, cited in output:
        abstract = loc["section"] == "abstract"
        compatible = [key for key, (anchor, position) in claim_body.items() if (abstract or position < index)
                      and compatible_reporting(loc["text"], clean(anchor.get("quote") or claims[key]["statement"]),
                                               loc["kind"])]
        matched = [other for other, position in body.get(loc["text"], []) if abstract or position < index]
        linked = any(loc["text"].rstrip(".。") == clean(locations[key].get("quote") or
                                                       claims[key]["statement"]).rstrip(".。")
                     for key in compatible)
        if not (matched and linked):
            alternatives = ["context"] if CONTEXT.search(loc["text"]) else []
            if cited and not SELF.search(loc["text"]):
                alternatives.append("prior_work")
            pending.append({**loc, "compatible_claims": compatible, "matching_body_passages": matched,
                            "possible_non_result_roles": alternatives})
    return pending


def decisions(candidates, review):
    rows = keyed(review.get("result_checks", []), "quantitative result checks") if review else {}
    require(set(rows) <= {row["id"] for row in candidates}, "result check does not match a current candidate")
    judgments = {row["id"]: row.get("support") for row in review.get("judgments", [])} if review else {}
    pending = []
    for row in candidates:
        decision = rows.get(row["id"])
        if decision is None or decision.get("disposition") is None:
            pending.append(row["id"])
            continue
        require(core.nonempty(decision.get("basis")), "result check needs a reason grounded in the passage")
        kind = decision["disposition"]
        if kind == "restatement":
            claim = decision.get("claim")
            require(claim in row["compatible_claims"] and judgments.get(claim) == "supported",
                    "restatement must identify a supported claim with compatible results in the main text")
        else:
            require(kind in row["possible_non_result_roles"] and not decision.get("claim"),
                    "result check must give a supported restatement or identify verifiable context or prior work")
    return pending
