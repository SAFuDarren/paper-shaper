"""Select research checks from the request and the applicable workflow."""

import re


_TASKS = {"contribution", "shaping", "strengthening", "diagnose", "results", "review", "revise"}
# An alternative can be an explicit subject or a combination within one sentence.
# Combining ideas allows natural word order without requiring a prescribed command phrase.
_CUES = (
    (("story",), (
        (r"故事线|主线|段落组织|篇章结构|叙事(?:结构|组织|顺序|逻辑)|"
         r"\b(?:narrative (?:flow|arc|structure)|(?:the|its|our) narrative\b(?! review)|storyline|"
         r"argument flow|paragraph organi[sz]ation|coherence)\b",),
        (r"章节|段落|论证|证据|结果|\b(?:sections?|paragraphs?|argument|evidence|results?)\b",
         r"顺序|调序|衔接|结构|排布|\b(?:sequence|order|transitions?|placement|organi[sz]ation)\b"),
    )),
    (("topic-choice",), (
        (r"选题|立题|开题",),
        (r"研究|课题|方向|想法|research|study|topic|idea|direction",
         r"取舍|选择|先做|何者优先|谁优先|值得|投入|choose|prioritize|pursu|worth|rank"),
    )),
    (("pivot",), (
        (r"假设|前提|hypothesi[sz]|hypotheses|assumption|premise",
         r"否定|推翻|落空|不成立|失效|失败|不支持|不合数据|disconfirm|reject|failed|fails|ruled out|does not hold"),
    )),
    (("mechanism", "compare"), (
        (r"竞争(?:解释|假设|机制)|替代解释|鉴别(?:性)?(?:试验|实验)|判决性实验|证伪"
         r"|\b(?:competing|alternative|rival) (?:explanations?|hypotheses|mechanisms?)\b"
         r"|\b(?:discriminating|decisive|crucial) (?:test|experiment)s?\b|\bfalsif(?:y|ication)\b",),
        (r"解释|机制|假设|explanation|hypotheses|mechanism",
         r"区分|分辨|辨识|排除|都说得通|分别检验|distinguish|discriminate|rule out|both plausible"),
        (r"两种|多个|多种|几种|\b(?:two|several|multiple)\b",
         r"解释|机制|假设|explanation|hypotheses|mechanism", r"分开|测什么|测哪个|set apart|tell apart"),
    )),
    (("analysis-plan",), (
        (r"实验设计|设计.{0,12}实验|事前统计|数据采集前|主终点|如何.{0,9}(?:安排|设计).{0,8}(?:试验|对照)"
         r"|\b(?:design|plan|pre-register|preregister)\b[^.!?]{0,32}\b(?:an? experiment|analysis|controls?|the study)\b"
         r"|\bbefore (?:data collection|collecting data)\b",),
    )),
    (("selection",), (
        (r"独立(?:复验|重复|重验|验证)|重调超参|反复(?:调参|选模型|看数据)|数据(?:泄漏|窥探)"
         r"|验证集|嵌套交叉验证|选模(?:偏差|过拟合|稳定性)"
         r"|\b(?:model[- ]selection|nested (?:cv|cross.validation)|holdout|hold-out|data leakage|data snooping)\b"
         r"|\bindependent (?:test|evaluation|replication|validation|holdout)\b",),
        (r"参数|阈值|模型|parameter|threshold|variant", r"反复|几组|多次|repeated|multiple",
         r"选|挑|取最优|比较|调参|tune|choos|select|best"),
        (r"模型|阈值|参数|models?|thresholds?|parameters?",
         r"择优|挑选|最优|最好|pick(?:ed)?|select|best", r"验证集|验证分数|validation (?:set|score)"),
    )),
    (("reuse",), (
        (r"复算|复跑|可复现|复现(?:图表|统计|整个|整套|流程)|重复执行.{0,12}(?:分析|统计)"
         r"|\b(?:reproduce|rerun|recompute) (?:all |the )?(?:analysis|tables?|statistics?|figures?|pipeline)\b",),
    )),
    (("compare",), (
        (r"公平.{0,8}(?:比较|对比|基准)|同口径|对照.{0,8}(?:不公平|不同预算)|调参预算"
         r"|\b(?:fair comparison|matched baseline|unequal budgets?|tuning budgets?)\b",),
    )),
    (("transfer",), (
        (r"跨(?:界|域|领域|场景)|类比|归约",
         r"前提|边界|映射|迁移|可迁|成立|断点|外推|assumption|scope"),
        (r"结论|定理|方法|结果|证据|论证|证明|theorem|proof|bound|result",
         r"迁移|转用|外推|推广到|搬到|放到|放在|套到|用到|换(?:到|个|成)|transfer|generalize|apply|reduce"),
        (r"换(?:到|个)|apply|transfer|extrapolate", r"场景|设置|任务|条件|regime|setting|domain|conditions",
         r"成立|能用|仍然|holds?|still|valid"),
    )),
    (("refute", "adverse"), (
        (r"阴性结果|零结果|没有(?:检测到|观察到|发现)(?:显著)?(?:效应|改善|差异)"
         r"|\b(?:negative results?|null results?|no detected (?:effect|difference|improvement))\b",),
    )),
    (("evidence-scope",), (
        (r"(?:科学|学界|领域)(?:的)?共识|单篇(?:论文|研究|证据)"
         r"|\b(?:scientific consensus|field consensus|single (?:study|paper)|independent bodies of evidence)\b",),
        (r"单项|一项|一个|一篇|这项|one|a single", r"研究|实验|论文|study|paper|experiment", r"共识|普遍|consensus"),
    )),
)
_PATTERNS = tuple(
    (keys, tuple(tuple(re.compile(expression, re.I) for expression in group) for group in groups))
    for keys, groups in _CUES
)
_SENTENCES = re.compile(r"[。！？；;?!\n]|(?<!\d)\.(?!\d)")
_MANUSCRIPT = re.compile(r"已(?:有|写好|完成).{0,5}(?:手稿|草稿|初稿|实稿|整稿)|怎么成文|稿件组织"
                         r"|\b(?:existing|complete|completed) (?:draft|manuscript)\b", re.I)
_DISCRIMINATING_CHECK = re.compile(
    r"(?:区分|分辨|鉴别)\s*[^，。！？；\n]{1,26}?(?:与|和|跟|以及)\s*[^，。！？；\n]{1,26}"
    r"|\b(?:distinguish|differentiate)\s+[^.!?;]{1,60}?\s+from\s+[^.!?;]{1,60}",
    re.I,
)
_VALIDATION = re.compile(r"(?:怎么|怎样|如何)(?:再|去)?(?:核验|验证)|\b(?:how to validate|what(?: evidence)? to test next)\b",
                         re.I)


_DISCUSSION_CONTEXT = re.compile(r"讨论(?:部分|章节|段落?)?(?:时|里|中|问)|\b(?:in|for)\s+(?:the|our|this)\s+discussion\b",
                                 re.I)
_QUESTION = re.compile(r"能否|是否|可不可以|可以[^。！？]{0,15}吗|\b(?:can|could|does|may|should)\b[^.!?]{0,70}\?", re.I)
_DRAFT = re.compile(r"(?:请|帮我|给我|直接)\s*(?:写|起草|改写)[^。！？]{0,10}讨论(?!时|中|里|问)"
                    r"|\b(?:draft|write|rewrite)\s+(?:(?:a|the|our|this)\s+)?discussion\b", re.I)


def discussion_context(goal):
    return bool(_DISCUSSION_CONTEXT.search(goal) and consensus_question(goal))


def consensus_question(goal):
    return bool(_QUESTION.search(goal) and not _DRAFT.search(goal)
                and "evidence-scope" in topics("writing", goal, section="discussion"))


def topics(task, goal, *, section=None):
    discussion = task == "writing" and section == "discussion"
    if task not in _TASKS and not discussion:
        return ()
    sentences = _SENTENCES.split(goal)
    selected = []
    for keys, alternatives in _PATTERNS:
        if discussion and keys != ("evidence-scope",):
            continue
        if keys == ("story",) and task not in {"review", "revise"}:
            continue
        if task == "revise" and keys != ("story",):
            continue
        if any(all(pattern.search(text) for pattern in group) for text in sentences for group in alternatives):
            selected.extend(keys)
    if task in {"diagnose", "strengthening"}:
        if _DISCRIMINATING_CHECK.search(goal):
            selected.extend(("mechanism", "compare"))
        elif not selected and _VALIDATION.search(goal):
            selected.append("invest")
    return tuple(dict.fromkeys(selected))


def early_shaping(task, goal, selected):
    return (task == "shaping" and bool({"topic-choice", "pivot"}.intersection(selected))
            and not _MANUSCRIPT.search(goal))


def next_step(selected):
    if "topic-choice" in selected:
        return ("Compare candidate questions by importance and feasibility. Recommend which to check first, "
                "what evidence would make it worth pursuing, and when to stop or switch. "
                "Name the closest prior work and any unverified comparison before claiming an increment.")
    if "pivot" in selected:
        return ("Compare the predicted and observed outcomes. Locate whether the premise, design, measurement or "
                "execution failed, then state the smallest discriminating check and when to revise or switch direction.")
    return ("Apply the selected checks to the supplied evidence. Give the most discriminating next check or "
            "state the supportable scope when the necessary evidence is missing.")
