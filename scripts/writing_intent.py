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
ZH_TRAIL = r"(?:写得(?:怎么样|如何|好不好)|的?(?:章节|部分|正文|段落?|节|开头|结尾|首段|末段|最后一?段|第[一二三四五六七八九十0-9]+段|里(?:面)?|中|内))?"
ZH_MODIFIER = (r"(?:(?:(?:这|该|本)篇(?:论文|文章|稿件|稿子)?|论文|文章|稿件|稿子|(?:系统|范围|叙述性|文献)?综述|我(?:们)?)的\s*)?"
               r"(?:(?:一?(?:段|份|版|个|节|条|句)|这(?:一?段|一?节|一?版|个|张|幅)|[几一二两三四五六七八九十0-9]+(?:个|版|条|句|段)|该)\s*)?"
               r"(?:(?:不超过|至多|最多|至少|约)?\s*\d+\s*(?:单词|字符|词|字|句)(?:以内|以上|左右)?的?\s*)?"
               r"(?:(?:简短|简洁|精简|正式|结构式|英文|中文)的?\s*)*")
EN_MODIFIER = (r"(?:(?:only|just|a|an|the|my|our|this|short|brief|concise|structured|english|chinese|"
               r"\d+[- ](?:word|sentence|character))\s+)*")
ZH_LABEL = rf"(?P<unit>{ZH_UNIT}|{EN_UNIT}){ZH_TRAIL}(?=$|[\s，,。.!！？?：:；;、）)]|[和与及])"
EN_VERB = r"\b(?:write|draft|compose|revise|rewrite|edit|polish|review|outline|structure|plan|check|shorten|tighten|improve|suggest)"
ZH_VERB = r"(?:重写|改写|撰写|起草|交付|交|写|修改|润色|审查|审阅|评阅|检查|核对|通读|看一下|看一看|看看|看|精简|压缩|改|拟|起|想|给(?:我|我们)?)"
QUOTED = re.compile(r"""“[^”]*”|‘[^’]*’|《[^》]*》|"[^"\n]*"|(?<!\w)'[^'\n]+'(?!\w)|\x60[^\x60\n]*\x60""")
EXCLUSION = re.compile(
    rf"(?:\b(?:do not|don't|without)(?:\s+changing)?\s+|(?:不(?:要|必|用)?|别|勿)"
    rf"(?:替我|帮我|给我)?)(?:{EN_VERB}|\bgive\b|{ZH_VERB}|给|列)[^。.!！？?；;，,]*",
    re.I,
)
WHOLE_REQUEST = re.compile(
    rf"{EN_VERB}\s+{EN_MODIFIER}(?:(?:full|complete|research|entire|whole)\s+)*"
    rf"(?:paper|manuscript|article)\b(?!['’]s\b|\s+(?:{EN_UNIT})(?![\w-]))|"
    rf"{ZH_VERB}\s*(?:一?篇|一?版|这篇)?(?:完整|整篇|原创|科研|研究)*(?:全文|论文|稿件|文章)"
    rf"(?!\s*(?:的|{ZH_UNIT}|{EN_UNIT}))",
    re.I,
)
OBJECT_PATTERNS = tuple(re.compile(pattern, re.I) for pattern in (
    rf"(?:{EN_VERB}|\b(?:I|we)\s+(?:need|want))\s+(?:(?:how|whether)\s+)?{EN_MODIFIER}{EN_LABEL}",
    rf"\b(?:outline|approach|plan|advice|guidance|ideas)\s+(?:for|of|on)\s+{EN_MODIFIER}{EN_LABEL}",
    rf"^(?:for\s+)?{EN_MODIFIER}{EN_LABEL}(?=\s*[:,])",
    rf"{ZH_VERB}\s*(?:成|出|一下)?\s*{ZH_MODIFIER}{ZH_LABEL}",
    rf"{ZH_VERB}\s*(?:成|出|一下)?\s*[^。！？；，,]{{0,24}}?(?:论文|文章|稿件)\s*的?\s*"
    rf"(?P<unit>标题|题目|题名|摘要){ZH_TRAIL}(?=$|[\s，,。.!！？?：:；;、和与及])",
    rf"{EN_VERB}\s+{EN_MODIFIER}(?:paper|manuscript|article)(?:['’]s)?\s+{EN_LABEL}",
    rf"(?:给我?|为我?|把|将)\s*{ZH_MODIFIER}(?:(?:定理|引理|命题)(?:\s*\d+)?的)?"
    rf"(?P<unit>{ZH_UNIT}|{EN_UNIT}){ZH_TRAIL}"
    rf"(?=\s*(?:{ZH_VERB}|列|定|做|提|搭|[，,。；;]))",
    rf"^(?:请)?\s*(?P<unit>{ZH_UNIT}|{EN_UNIT}){ZH_TRAIL}\s*"
    r"(?=(?:字数|词数|长度)?\s*(?:不超过|少于|最多|至多|至少|约|控制在|限在)\s*\d+)",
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
               rf"(?P<unit>{EN_UNIT}|{EN_OTHER_UNIT})(?![\w-])", re.I),
    re.compile(rf"\s*[和与及、/]\s*{ZH_MODIFIER}(?P<unit>{ZH_UNIT}|{EN_UNIT}|{ZH_OTHER_UNIT})", re.I),
)
BARE_FRONTMATTER = re.compile(
    rf"^(?:请)?(?:帮我|替我)?(?:(?:只|仅)(?:需要|想要|要|需))?(?:给我?|把|将)?\s*"
    rf"{ZH_MODIFIER}(?P<unit>标题|题目|题名|摘要|title|abstract)(?=\s*(?:和|与|及|、|/|\band\b|&))",
    re.I,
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

WORKFLOW_ADVICE = re.compile(
    r"(?:^|[。！？；，,])\s*(?:(?:请问|想问|能否)\s*)?(?:怎么|怎样|如何)\s*"
    r"(?:安排|组织|串联|规划|排)\s*(?:这篇|本文)?(?:论文|文章|写作|标题|题目|摘要|图|正文|章节|段落)"
    r"|(?:该|应该)?从哪(?:里|儿|一?节|一?段|一?步)开始(?:写|下笔|动笔)"
    r"|(?:怎么|怎样|如何)\s*(?:安排|规划|决定|调整)\s*(?:论文的?|文章的?)?(?:写作)?顺序"
    r"|(?:暂时|先)(?:不|别)动笔"
)
SUPPLEMENT_OBJECT = re.compile(
    r"(?:把|将|给)\s*(?:该|这份|论文的)?\s*(?:支持信息|补充信息|补充材料|附录)\s*(?:补|加|补全|整理|写)"
    r"|(?:写|整理|补充|改写|起草)\s*[^。！？；，,]{0,24}的\s*(?:支持信息|补充信息|补充材料|附录)"
)
CAPTION_OBJECT = re.compile(
    rf"{ZH_VERB}\s*(?:一下)?{ZH_MODIFIER}"
    r"(?:热图|折线图|箱线图|散点图|条带图|显微图|图\s*\d*|heatmap)\s*的?\s*(?:图注|图例)|"
    rf"{EN_VERB}\s+{EN_MODIFIER}(?:heat[ -]?map|scatterplot|line plot|box plot|figure\s+\d+)\s+(?:caption|legend)\b",
    re.I,
)
REVIEW_ARTICLE_NAMES = r"(?:systematic|scoping|narrative|umbrella|rapid)\s+review|review\s+(?:article|paper|manuscript)"
REVIEW_ARTICLE_ZH = (
    r"(?:系统(?:性)?|范围|叙述性|文献)?综述"
    r"(?!(?:检索|筛选|评估|评价|综合)?(?:方法|技术|算法|工具|基准|模型)|资料|材料|引用|文献库)(?:论文|文章|稿件)?"
)
REVIEW_ARTICLE_REQUEST = re.compile(
    rf"\b(?:write|draft|compose|prepare|outline|structure|plan)\s+(?:(?:an?|the|my|our|this)\s+)?(?:full\s+|complete\s+)?"
    rf"(?:(?:an?\s+)?outline\s+(?:of|for)\s+(?:(?:an?|the|my|our|this)\s+)?)?"
    rf"(?:{REVIEW_ARTICLE_NAMES})\b(?!\s+(?:(?:search|screening|evaluation)\s+)?(?:methods?|tools?|algorithms?|benchmarks?)\b)"
    rf"|(?:写|撰写|起草|撰稿|整理|改写|重写)\s*(?:一?(?:篇|份|版|个))?\s*(?:完整的?)?{REVIEW_ARTICLE_ZH}"
    rf"|(?:写|撰写|起草)\s*(?:一?(?:篇|份)|一版)\s*[^。！？；，,]{{0,24}}?的{REVIEW_ARTICLE_ZH}"
    rf"|(?:这|该|本)篇{REVIEW_ARTICLE_ZH}[^。！？]{{0,14}}(?:怎么|如何|该|要)[^。！？]{{0,6}}(?:写|改|组织)"
    rf"|(?:给|为)\s*(?:我(?:的)?|(?:这|该|本|一)篇)?\s*{REVIEW_ARTICLE_ZH}[^。！？]{{0,12}}(?:大纲|提纲|纲要|框架)"
    rf"|(?:\bhow\b[^.?!]{{0,35}}\b(?:write|outline|structure|revise))\s+(?:this|our|my)\s+(?:{REVIEW_ARTICLE_NAMES})\b",
    re.I,
)


CONDITIONAL_EDIT = re.compile(
    r"有(?:必要|需要|问题|错误|错漏)(?:的地方)?(?:再|就|才|时)?|必要时|如需修改|酌情修改|"
    r"\b(?:if|where|when) (?:really )?(?:needed|necessary|warranted|required)\b|"
    r"\b(?:fix|correct|repair) (?:any |only )?(?:issues|errors|mistakes|problems)\b", re.I,
)


COMPREHENSIVE_REVIEW = re.compile(
    r"全面|整体质量|所有问题|各方面|(?:再|然后)(?:看|审|检查|核对)(?:全文|整稿)|"
    r"\b(?:(?:full|comprehensive|overall) (?:peer[- ]?)?review|every aspect|all issues)\b",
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


def joined_unit(text, start):
    for pattern in ADDITIONAL_UNIT:
        match = pattern.match(text, start)
        if match:
            return match
    return None


def section_from(text):
    """Find one requested unit. Whole or compound requests keep task scope."""
    if WHOLE_REQUEST.search(text):
        return None
    sections = set()
    if SUPPLEMENT_OBJECT.search(text):
        sections.add("supplement")
    if CAPTION_OBJECT.search(text):
        sections.add("caption")
    for pattern in OBJECT_PATTERNS:
        for match in pattern.finditer(text):
            if joined_unit(text, match.end()):
                return None
            section = editorial.section_name(match["unit"])
            if section == "abstract" and ABSTRACT_COMPOUND.match(text, match.end()):
                continue
            if section == "results" and RESULT_REFERENCE.fullmatch(match[0]):
                continue
            sections.add(section)
    sections.intersection_update(editorial.SECTIONS)
    return sections.pop() if len(sections) == 1 else None


def frontmatter_requested(text):
    """Identify coordinated title and abstract writing without taking over a larger request."""
    if WHOLE_REQUEST.search(text):
        return False
    sections = set()
    for pattern in (*OBJECT_PATTERNS, BARE_FRONTMATTER):
        for requested in pattern.finditer(text):
            sections.add(editorial.section_name(requested["unit"]))
            end = requested.end()
            while following := joined_unit(text, end):
                sections.add(editorial.section_name(following["unit"]))
                end = following.end()
    return sections == {"title", "abstract"}


def review_article_requested(text):
    return bool(REVIEW_ARTICLE_REQUEST.search(text))


def workflow_advice_requested(text):
    return bool(WORKFLOW_ADVICE.search(text) and not WHOLE_REQUEST.search(text))


def planning_output(text, *, goal):
    if OUTLINE.search(text):
        return "outline"
    # A quoted object in a prohibition keeps it distinct from "do not draft yet".
    if (APPROACH.search(text) or workflow_advice_requested(text)
            or (NO_PROSE.search(QUOTED.sub("\uFFFC", goal)) and not section_from(text))):
        return "approach"
    return None
