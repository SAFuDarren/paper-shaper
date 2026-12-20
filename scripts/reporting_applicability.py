"""Choose reporting checks from explicit writing scope and method context."""
import re


SUPPLEMENT = re.compile(r"\b(?:supplement(?:ary (?:information|materials?))?|supporting information|appendix|appendices)\b"
                        r"|\b(?-i:SI)\b|(?:支持|补充)信息|补充材料|附录", re.I)
SYSTEMATIC_REVIEW = r"(?ai:\b(?:systematic|scoping) review\b)|系统(?:性)?综述|范围综述"
SUPPLEMENT_STANDARDS = (
    ("odmap", r"(?ai:\bspecies distribution model(?:s|ling|ing)?\b|\bODMAP\b)|物种分布模型"),
    ("odd", r"(?ai:\b(?:agent|individual)[ -]based model(?:s|ling|ing)?\b)|主体模型|个体模型"),
    ("trace", r"(?ai:\bmechanistic ecolog(?:ical|y) model(?:s|ling|ing)?\b)|生态机理模型|机理生态模型"),
    ("prisma-supplement", rf"(?ai:\bPRISMA\b)|{SYSTEMATIC_REVIEW}"),
    ("named-template", r"(?ai:\bstepFD\b)|社区(?:附录|补充材料|报告)模板"),
)
FIGURE_REQUEST = re.compile(
    r"图注|重绘|改绘|图表|(?:做|画|绘|排|改|复用|使用)\s*(?:一张|这张|原)?图"
    r"|\b(?:figure legends?|figure captions?|replot|redraw|adapt (?:a |the )?figure|reuse (?:a |the )?figure)\b", re.I)
REVIEW_DISPLAYS = re.compile(r"图表|插图|热图|\b(?:figures|charts|tables|heat[ -]?maps?)\b", re.I)
DISPLAY_TOPICS = (
    ("display-stat", r"误差棒|统计图|折线图|箱线图|小提琴图|error bars?|scatterplots?|line plots?|box plots?|violin plots?"),
    ("display-microscopy", r"显微|荧光|microscop\w*|fluorescen\w*"),
    ("display-blot", r"印迹|条带图|western blots?|immunoblots?"),
    ("display-heatmap", r"热图|heat[ -]?maps?"),
    ("display-distribution", r"(?:数据|误差|样本|得分)分布|离群|箱线图|小提琴图|弦图"
     r"|(?:data|error|sample|score) distributions?|box plots?|violin plots?|chord diagrams?"),
    ("display-representative", r"代表性(?:图|数据|样本)|representative (?:images?|panels?|samples?)"),
    ("figure-provenance", r"重绘|改绘|(?:改编|复用|转载|引用)(?:已发表|他人|别人|外部)?(?:的)?图"
     r"|\b(?:adapt|reuse|reproduce|redraw)\w*\s+(?:(?:a|the|an)\s+)?(?:published\s+)?figures?\b"),
)
SUPERVISED = re.compile(r"(?ai:\bsupervised (?:machine learning|learning)\b)|监督(?:式|机器)?学习")
SUPERVISED_NEGATION = re.compile(
    r"(?ai:(?:\b(?:non|semi)[ -]|\b(?:not|without|no)(?:\s+\w+){0,3}\s+))$"
    r"|(?:非|半|无|不(?:是|用|采用|做|使用)|没(?:有)?(?:用|使用|采用|开展|做)|"
    r"(?:未|并未|尚未)(?:用|使用|采用|开展|做)|并非)\s*$")
CUE_NEGATION = re.compile(
    r"(?ai:(?:\b(?:not|without|no)(?:\s+\w+){0,3}\s+))$"
    r"|(?:不(?:是|按|用|采用|适用|参照|需要|附|含)|不要(?:按|采用|使用)?|没有(?:用|采用)?|"
    r"无需(?:按|采用|参照|使用)?|并非|非|半)\s*$")
REVIEW_INTRO = re.compile(r"综述(?:的)?引言|(?:为|给)这篇(?:系统|范围|叙述性)?综述"
                          r"|\bintroduction\s+of\s+(?:(?:the|this|our)\s+)?(?:systematic|scoping|narrative) review\b",
                          re.I)
REPORT_ASSESSMENT = re.compile(
    r"报告评估(?:工具|量表)|报告(?:质量)?核查量表"
    r"|\b(?:reporting (?:quality )?assessment (?:tool|instrument)|inter-rater agreement for (?:a )?reporting checklist)\b",
    re.I)
ASSESSMENT_CUES = (
    re.compile(r"报告完整性|报告质量|报告披露|\breporting (?:quality|completeness|disclosure)\b", re.I),
    re.compile(r"评估表|核查表|核查工具|量表|评分表|\b(?:rating form|assessment rubric|assessment tool|checklist)\b", re.I),
    re.compile(r"不同人|评审间|评估者|一致性|给编辑|评分|打分|\b(?:inter-rater|reviewers|editors|agreement)\b", re.I),
)
STAT_CUES = (
    re.compile(r"组平均|均值|平均值|\b(?:group means?|means?)\b", re.I),
    re.compile(r"置信区间|区间估计|\b\d+(?:\.\d+)?\s*%\s*CI\b|\bconfidence intervals?\b", re.I),
    re.compile(r"圆点|标记点|每个实验室|\b(?:markers?|data points?|each lab)\b", re.I),
)
PAIRED_OBSERVATIONS = re.compile(r"配对|重复测量|对观测|\b(?:paired|repeated measures?)\b", re.I)
INDIVIDUAL_VARIATION = re.compile(r"个体(?:差异|分布)|逐样本|独立观测|\bindividual (?:differences|variation|points?)\b", re.I)
METHOD_TOPICS = (
    ("transparency", r"(?a:\bTOP\b(?![- ]?[kK]\b))|开放科学|透明度|(?:数据|代码).{0,14}开放(?:程度|状态|级别|条件)"
     r"|(?ai:\b(?:data|code) availability polic(?:y|ies)\b)"),
    ("dome", r"(?a:\bDOME\b)"),
    ("aime", r"(?a:\bAIMe\b)"),
    ("report-guideline", rf"(?ai:\b(?:CONSORT|PRISMA)\b)|{SYSTEMATIC_REVIEW}"),
    ("ml-report", r"(?ai:\b(?:machine learning|deep learning|supervised learning)\b)|机器学习|深度学习|监督(?:式|机器)?学习"),
)


def selected(patterns, text):
    return [group for group, pattern in patterns
            if any(not CUE_NEGATION.search(text[:match.start()]) for match in re.finditer(pattern, text))]


def display_topics(goal):
    groups = [group for group, pattern in DISPLAY_TOPICS if re.search(pattern, goal, re.I)]
    if sum(bool(cue.search(goal)) for cue in STAT_CUES) >= 2:
        groups.append("display-stat")
    if PAIRED_OBSERVATIONS.search(goal) and INDIVIDUAL_VARIATION.search(goal):
        groups.append("display-distribution")
    return list(dict.fromkeys(groups))


def method_topics(section, domains, goal):
    groups = selected(METHOD_TOPICS, goal)
    if "bio-med" in domains:
        if section == "methods" or re.search(r"(?ai:\b(?:RRID|PRO-MaP|material identifiers)\b)|资源标识|试剂报告", goal):
            groups.append("resource-report")
        if any(not SUPERVISED_NEGATION.search(goal[:m.start()]) for m in SUPERVISED.finditer(goal)):
            groups.append("dome")
        if re.search(r"(?ai:\b(?:biomedical|clinical) (?:AI|artificial intelligence)\b)|生物医学\s*(?:AI|人工智能)", goal):
            groups.append("aime")
        if (re.search(r"(?ai:\b(?:microscopy|microscopic|bioimag(?:e|ing))\b)|显微|生物成像", goal)
                and re.search(r"(?ai:\bdeep learning\b)|深度学习", goal)):
            groups.append("bioimage-report")
    return groups


def requested_artifact_checks(goal):
    from writing_intent import goal_text

    request = goal_text(goal)
    groups = []
    if any(not CUE_NEGATION.search(request[:match.start()]) for match in SUPPLEMENT.finditer(request)):
        groups.extend(("supplement", *selected(SUPPLEMENT_STANDARDS, request)))
    if any(not CUE_NEGATION.search(request[:match.start()])
           for pattern in (FIGURE_REQUEST, REVIEW_DISPLAYS) for match in pattern.finditer(request)):
        groups.extend(("display", *display_topics(request)))
    return groups


def topics(task, section, domains, goal, *, features=()):
    """An applicable check is guidance; it does not establish compliance with a standard."""
    if task == "figures" or (task in {"writing", "review", "revise"} and section == "caption"):
        return tuple(display_topics(goal))
    if task in {"writing", "review", "revise"} and section == "supplement":
        return tuple(selected(SUPPLEMENT_STANDARDS, goal))
    full_draft = task in {"first-draft", "readback"}
    if not full_draft and task not in {"writing", "review", "revise", "diagnose", "strengthening"}:
        return ()
    groups = method_topics(section, domains, goal) if section in {None, "methods"} else []
    if task in {"writing", "revise"}:
        from writing_intent import goal_text, workflow_advice_requested

        if workflow_advice_requested(goal_text(goal)):
            groups.append("writing-sequence")
    if REPORT_ASSESSMENT.search(goal) or all(cue.search(goal) for cue in ASSESSMENT_CUES):
        groups.append("report-assessment")
    if full_draft:
        from writing_intent import goal_text, review_article_requested

        intent = goal_text(goal)
        if review_article_requested(intent):
            groups.extend(("synthesis", "review-scope"))
        if any(not CUE_NEGATION.search(intent[:match.start()]) for match in SUPPLEMENT.finditer(intent)):
            groups.extend(("supplement", "supplement-delivery"))
            groups.extend(selected(SUPPLEMENT_STANDARDS, goal))
        elif "supplement" in features:
            groups.extend(selected(SUPPLEMENT_STANDARDS, goal))
        if FIGURE_REQUEST.search(intent):
            groups.extend(("display", *display_topics(goal)))
    elif section is None and task in {"review", "revise"}:
        groups.extend(requested_artifact_checks(goal))
    elif section == "review-article":
        groups.extend(selected((("report-guideline", SYSTEMATIC_REVIEW),), goal))
    elif section == "intro" and REVIEW_INTRO.search(goal):
        groups.append("review-intro")
    return tuple(dict.fromkeys(groups))
