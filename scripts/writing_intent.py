"""Recognize an explicit writing unit or planning output in common requests."""

import re

import editorial


# Shared labels keep natural requests, staged units, and explicit selectors aligned.
LABELS = (editorial.SECTIONS.keys() | editorial.UNIT_NAMES.keys()) - {"review-article", "综述"}
EN_UNIT = "|".join(label.replace("-", r"[ -]") for label in sorted(LABELS, key=lambda x: (-len(x), x))
                   if label.isascii())
ZH_UNIT = "|".join(label for label in sorted(LABELS, key=lambda x: (-len(x), x)) if not label.isascii())
EN_LABEL = rf"(?P<unit>{EN_UNIT})(?![\w-])"
RESULT_REFERENCE = re.compile(r"(?:(?:把|将)\s*)?(?:这(?:个|条|项)|该)\s*结果\s*")
ABSTRACT_COMPOUND = re.compile(r"\s+(?:algebra|analysis|concept|mathematical|model|proof|reasoning)\b", re.I)
ZH_TRAIL = r"(?:的?(?:章节|部分|正文|段落?|节|开头|结尾|首段|末段|最后一?段|第[一二三四五六七八九十0-9]+段))?"
ZH_MODIFIER = (r"(?:(?:(?:这|该|本)篇(?:论文|文章|稿件|稿子)?|我(?:们)?)的\s*)?"
               r"(?:(?:一?(?:段|份|版|个|节)|这(?:一?段|一?节|一?版|个)|[几二两三四五六七八九十0-9]+(?:个|版|条)|该)\s*)?"
               r"(?:(?:简短|简洁|精简|正式|结构式|英文|中文)的?\s*)*")
EN_MODIFIER = (r"(?:(?:only|just|a|an|the|my|our|this|short|brief|concise|structured|english|chinese|"
               r"\d+[- ](?:word|sentence|character))\s+)*")
ZH_LABEL = rf"(?P<unit>{ZH_UNIT}|{EN_UNIT}){ZH_TRAIL}(?=$|[\s，,。.!！？?：:；;、）)]|[和与及])"
EN_VERB = r"\b(?:write|draft|compose|revise|rewrite|edit|polish|review|outline|structure|plan|check|shorten|tighten|improve|suggest)"
ZH_VERB = r"(?:重写|改写|撰写|起草|交付|交|写|修改|润色|审查|检查|核对|精简|压缩|改|拟|起|想)"
QUOTED = re.compile(r"""“[^”]*”|‘[^’]*’|《[^》]*》|"[^"\n]*"|(?<!\w)'[^'\n]+'(?!\w)|\x60[^\x60\n]*\x60""")
EXCLUSION = re.compile(
    rf"(?:\b(?:do not|don't|without)(?:\s+changing)?\s+|(?:不(?:要|必|用)?|别|勿)"
    rf"(?:替我|帮我|给我)?)(?:{EN_VERB}|\bgive\b|{ZH_VERB}|给|列)[^。.!！？?；;，,]*",
    re.I,
)
WHOLE_REQUEST = re.compile(
    rf"{EN_VERB}\s+{EN_MODIFIER}(?:(?:full|complete|research|entire)\s+)*"
    r"(?:paper|manuscript|article)\b(?!['’]s\b)|"
    rf"{ZH_VERB}\s*(?:一?篇|一?版|这篇)?(?:完整|整篇|原创|科研|研究)*(?:全文|论文|稿件|文章)(?!的)",
    re.I,
)
OBJECT_PATTERNS = tuple(re.compile(pattern, re.I) for pattern in (
    rf"(?:{EN_VERB}|\b(?:I|we)\s+(?:need|want))\s+{EN_MODIFIER}{EN_LABEL}",
    rf"\b(?:outline|approach|plan|advice|guidance|ideas)\s+(?:for|of|on)\s+{EN_MODIFIER}{EN_LABEL}",
    rf"^(?:for\s+)?{EN_MODIFIER}{EN_LABEL}(?=\s*[:,])",
    rf"{ZH_VERB}\s*(?:成|出|一下)?\s*{ZH_MODIFIER}{ZH_LABEL}",
    rf"(?:给我?|为我?|把|将)\s*{ZH_MODIFIER}(?:(?:定理|引理|命题)(?:\s*\d+)?的)?"
    rf"(?P<unit>{ZH_UNIT}|{EN_UNIT}){ZH_TRAIL}"
    rf"(?=\s*(?:{ZH_VERB}|列|定|做|提|搭|[，,。；;]))",
    rf"(?:^|(?:这(?:个|段|节)|本文)的?)\s*(?P<unit>{ZH_UNIT}|{EN_UNIT}){ZH_TRAIL}"
    rf"(?=\s*(?:[:,：，]|(?:怎么|如何|该怎么|应该)?{ZH_VERB}|请|帮我|只))",
    rf"(?P<unit>{ZH_UNIT}|{EN_UNIT}){ZH_TRAIL}\s*(?:该怎么|怎么|如何)(?:来)?{ZH_VERB}",
))
# Additional named sections keep a coordinated request broad even when there
# is no single-section template for the additional section.
EN_OTHER_UNIT = r"technical overview|conclusions?|limitations|future work|acknowledg(?:e)?ments|body|captions?"
ZH_OTHER_UNIT = r"技术概览|技术概述|结论|局限|展望|致谢|正文|图注"
ADDITIONAL_UNIT = (
    re.compile(rf"\s*(?:section\s*)?(?:,|/|\band\b|\bor\b|&)\s*{EN_MODIFIER}"
               rf"(?:{EN_UNIT}|{EN_OTHER_UNIT})(?![\w-])", re.I),
    re.compile(rf"\s*[和与及、/]\s*{ZH_MODIFIER}(?:{ZH_UNIT}|{EN_UNIT}|{ZH_OTHER_UNIT})", re.I),
)
OUTLINE = re.compile(
    r"(?:只|仅)(?:需要|想要|要|给|列)[^。！？；]{0,16}(?:大纲|提纲|纲要|框架)|"
    r"(?:列|定|拟|搭|给|做)[^。！？；，,]{0,12}(?:大纲|提纲|纲要|框架)|"
    rf"\b(?:outline|structure|plan)\s+{EN_MODIFIER}(?:{EN_UNIT}|"
    r"(?:(?:systematic|scoping|narrative|umbrella|rapid)\s+)?review|paper|manuscript|article)\b|"
    r"\b(?:only|just)\s+(?:(?:give|return|provide)\s+)?(?:(?:an?|the)\s+)?(?:outline|plan)\b|"
    r"\b(?:draft|give|return|provide|sketch|prepare|create)\s+(?:me\s+)?(?:an?\s+)?(?:brief\s+)?outline\b",
    re.I,
)
APPROACH = re.compile(
    r"(?:只|仅)(?:需要|想要|要|给|说)[^。！？；]{0,16}(?:思路|建议|怎么写|方案|计划)|"
    r"(?:给|说|聊|讨论)[^。！？；，,]{0,12}(?:思路|写法|方向|怎么写)|"
    r"(?:梳理|捋|聊|讨论)[^。！？；，,]{0,12}(?:讲法|叙事|故事)|"
    rf"(?:怎么|如何|该怎么|应该)(?:来)?{ZH_VERB}(?=\s*(?:{ZH_UNIT}|{EN_UNIT}|[？?。]|$))|"
    r"\bhow\s+(?:should|would|can|could)\s+(?:i|we)\s+(?:write|revise|edit|structure)\b|"
    r"\b(?:advice|guidance|suggestions|ideas)\s+(?:for|on|about)\b",
    re.I,
)

NO_PROSE = re.compile(
    r"(?:不要|不用|别|暂不|先不|不必)(?:替我|帮我|给我)?\s*(?:写|起草|改)\s*(?:正式)?"
    r"(?:正文|成稿|全文|全稿|论文|文章|(?=[，,。.!！？?；;]|$))|"
    r"\b(?:do not|don't|don't yet|without)\s+(?:write|draft|writing|drafting)\s+"
    r"(?:(?:the|any|full|final)\s+)*(?:prose|text|draft|manuscript|paper)\b",
    re.I,
)


def goal_text(goal):
    """Ignore protected wording and excluded edits when selecting the task."""
    return EXCLUSION.sub(" ", QUOTED.sub(" ", goal.strip()))


def section_from(text):
    """Find one requested unit. Whole or compound requests keep task scope."""
    if WHOLE_REQUEST.search(text):
        return None
    sections = set()
    for pattern in OBJECT_PATTERNS:
        for match in pattern.finditer(text):
            if any(add.match(text, match.end()) for add in ADDITIONAL_UNIT):
                return None
            section = editorial.section_name(match["unit"])
            if section == "abstract" and ABSTRACT_COMPOUND.match(text, match.end()):
                continue
            if section == "results" and RESULT_REFERENCE.fullmatch(match[0]):
                continue
            sections.add(section)
    sections.intersection_update(editorial.SECTIONS)
    return sections.pop() if len(sections) == 1 else None


def planning_output(text, *, goal):
    if OUTLINE.search(text):
        return "outline"
    # A quoted object in a prohibition keeps it distinct from "do not draft yet".
    if APPROACH.search(text) or (NO_PROSE.search(QUOTED.sub("\uFFFC", goal)) and not section_from(text)):
        return "approach"
    return None
