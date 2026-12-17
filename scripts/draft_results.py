"""Locate possible new quantitative claims in high-level manuscript sections."""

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
INCREASE = re.compile(r"\b(?:increas\w*|rais\w*|ris\w*|rose|grew|higher)\b|提高|提升|增加|上升|升至", re.I)
REVERSAL = re.compile(r"\b(?:revers\w*|flipp\w*|flip|switch\w* (?:the )?(?:sign|order|rank\w*)|"
                      r"changed sign)\b|反转|翻转|逆转|由正转负|由负转正", re.I)
OUTCOME_OTHER = re.compile(r"\b(?:improv\w*|outperform\w*|achiev\w*|gain\w*|yield\w*|"
                           r"reach\w*|remain\w*)\b|超过|达到|改善|优于", re.I)
OBSERVATION = re.compile(r"\b(?:observ\w*|found|measured|detect\w*|record\w*|confirm\w*|show(?:ed|s))\b"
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
                        r"according to|by\s+\w+\s+et al)\b|已有研究|以往研究|此前研究|前人|据.+报道", re.I)
SELF = re.compile(r"\b(?:we|ours?|this (?:study|paper|work|experiment))\b|我们|本文|本研究", re.I)
VERB_VALUE = re.compile(r"\b(?:was|were|is|are|equal(?:led|s)?|measured at|stood at)\s+[+-]?\d"
                        r"|(?:=|为|达|测得|约为)\s*[+-]?\d", re.I)
CONTEXT = re.compile(r"\b(?:design target|threshold setting|hypothes\w*|expected|target\w*|would|may|could|"
                     r"planned|goal|analysis setting|simulat\w*\s+scenari\w*)\b|"
                     r"目标|假设|阈值设为|预计|计划|预期|可能", re.I)
HYPOTHESIS = re.compile(r"^(?:we hypothesi[sz]e|we expect|if\b|suppose\b|assuming\b|"
                        r"假设|如果|若|我们(?:假设|预期))", re.I)


def pieces(root, entry, files):
    """Read ordered main-text fragments, retaining the parent section across literal inputs."""
    in_document, in_abstract, section = False, False, ""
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
                yield fragment(chunk, source, cursor, m.start(), in_abstract, section)
            cursor = m.end()
            command = m.group()
            if "document" in command:
                in_document = command.startswith(r"\begin")
                if not in_document:
                    return
            elif "abstract" in command:
                in_abstract = command.startswith(r"\begin")
            else:
                heading, cursor = ma.latex_group(source, cursor - 1, "}")
                if command.startswith(r"\section"):
                    section = lt.reader_text(heading or "")
        if in_document:
            yield fragment(chunk, source, cursor, len(source), in_abstract, section)


def fragment(chunk, source, start, end, in_abstract, section):
    region = "abstract" if in_abstract else "discussion" if LATE_SECTION.search(section) else "body"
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
    return re.sub(r"(?<!\\)\$|\\[()[\]]", "", text)


QUANTITY = re.compile(r"(?<![A-Za-z0-9_.])([+-]?\d+(?:\.\d+)?)(?![A-Za-z0-9_]|[.]\d)"
                      r"[ \t]*(%|％|percentage points?\b|percent\b|个百分点|"
                      r"milliseconds?\b|ms\b|毫秒|seconds?\b|秒|fold\b|倍)?", re.I)


def numbers(text):
    # Decode commas inside a numeric token. Keep letters and formula boundaries out of the value set.
    normalized = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    aliases = {
        "%": "%", "％": "%", "percent": "%", "percentage point": "pp", "percentage points": "pp",
        "个百分点": "pp", "millisecond": "ms", "milliseconds": "ms", "ms": "ms", "毫秒": "ms",
        "second": "s", "seconds": "s", "秒": "s", "fold": "fold", "倍": "fold",
    }
    return {(amount, aliases.get(unit.casefold(), "")) for amount, unit in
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


def result_kind(text):
    trend = direction(text)
    if numbers(text) and (metric_value(text) or (trend or OUTCOME_OTHER.search(text)) and MEASURED_VALUE.search(text)):
        return "quantitative"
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
    if kind == "quantitative":
        return numbers(text) <= numbers(established)
    if not old or not new:
        return False
    english = lambda msg: {word.casefold() for word in lt.WORD_RE.findall(msg) if len(word) > 3}
    cjk = lambda msg: {pair for run in re.findall(r"[\u3400-\u9fff]+", msg)
                       for pair in (run[i:i + 2] for i in range(len(run) - 1))}
    return bool(english(text) & english(established) or cjk(text) & cjk(established))


def collect(root, entry, files, locations, claims):
    """Record candidate locations and earlier body passages for each dated reading."""
    output, body, claim_body = [], {}, {}
    for index, (region, path, first_line, snippet) in enumerate(pieces(root, entry, files)):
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
            if HYPOTHESIS.search(text):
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
