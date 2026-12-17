"""Route common publication intentions. The task and role establish the context."""

import re

from research_map import require

AUTHOR_REVIEW = re.compile(r"我(?:们)?(?:的|自己的)(?:稿|论文|文章)|模拟(?:同行)?外审|"
                           r"\b(?:my|our) (?:manuscript|paper|draft)\b|\bmock (?:peer )?review\b")
REVIEW_INVITATION = re.compile(
    r"(?:邀请|请|找)我(?:们)?(?![们的])(?:来|帮忙|做|担任|负责|协助|去|参与|进行){0,3}(?:审稿|审稿人|评审|外审)|"
    r"(?:编辑|期刊)[^，。！？]{0,8}(?:约|让|请|邀|找)我(?:们)?(?![们的])[^，。！？]{0,11}"
    r"(?:审稿|评审|评阅|(?:评|审)(?:一下|一篇|这篇|一份|这份|稿子)|给[^，。！？]{0,9}(?:审稿|评审)意见)|"
    r"我(?:们)?[^。！？]{0,9}(?:收到|接到|接获|收到过|接受|拒绝)[^。！？]{0,12}"
    r"(?:审稿|外审|评审)邀请|我是[^。！？]{0,18}(?:审稿人|外审人)|"
    r"\b(?:i (?:was|got|am|have been)|i['’]ve been) (?:invit\w*|ask\w*)\b"
    r"[^.!?]{0,30}\b(?:review|referee|peer[- ]review)\b|"
    r"\b(?:invit\w*|ask\w*) me\b[^.!?]{0,25}\b(?:review|referee|peer[- ]review)\b|"
    r"\bi (?:just |recently )?(?:received|got|accepted|declined)\b[^.!?]{0,24}"
    r"\b(?:peer[- ]?)?review invitation\b")
REVIEW_ASSIGNMENT_ACTOR = re.compile(r"编辑(?:部|方)?|期刊|程序委员会|\b(?:editorial office|journal|editor|program committee)\b")
REVIEW_ASSIGNMENT_RECIPIENT = re.compile(
    r"(?:想|希望|要)?(?:请|邀|让|约|找|安排)我(?:们)?(?![们的])|(?:给|发给)我(?:们)?(?![们的])|"
    r"\b(?:sent|assigned|offered|asked|invited) me\b")
REVIEW_ROLE_ACTION = re.compile(
    r"(?:做|当|担任|作为)(?:一名|一个)?(?:外审|审稿|评审)(?:人|专家)?|(?:接|接受)(?:这项|这个)?审稿|"
    r"\b(?:serve as|act as|accept) (?:a |the )?(?:peer )?review(?:er)?\b")
OWN_DRAFT_ACTION = re.compile(
    r"(?:审|核对|评审|检查)(?:一遍|一下)?(?:我(?:们)?自己的|我(?:们)?的)(?:稿子|初稿|论文|改稿|文章)|"
    r"\b(?:review|read) (?:my|our) (?:own )?(?:draft|manuscript|response)\b")
REVIEW_INVITATION_METADATA = re.compile(r"(?:审稿|外审|评审)邀请|\b(?:peer[- ]?)?review invitation\b")
PUBLISHED = re.compile(r"(?:已经|刚|已)(?:发表|刊出|出版)|(?:发表|刊出|出版)后|刊后|\b(?:published|post-publication)\b")
DRAFT_REVISION_FROM_SOURCE = re.compile(
    r"(?:参考|参照|借鉴|对照)[^。！？]{0,18}(?:已发表|已经发表)[^。！？]{0,40}(?:自己的)?(?:初稿|草稿|待投稿件)|"
    r"\b(?:use|consult|compare|based on)\b[^.!?]{0,35}\bpublished\b[^.!?]{0,60}\b(?:my|our|the) draft\b")
REVIEW_CORRESPONDENCE = r"(?:审稿(?:意见|回复|回信)|评(?:审|审意见|议|论)|回信|回复信?|复函|答复|回应|评论|意见)"
PUBLICATION_ACTION = r"(?:公开|发(?:出(?:来)?|表|布)|刊(?:出|发|登))"
PUBLIC_REPLY = re.compile(
    r"(?:公开|透明)(?:的)?同行评(?:审|议)|公开(?:的)?(?:回复|回信|回应|答复)|"
    + REVIEW_CORRESPONDENCE +
    r"(?:信|稿|也|都|一并|之后|将来|和回复|与意见|\s){0,7}"
    r"(?:会|将|要|拟|准备|需要|可能|将会)(?:(?:被|一并|同时|随稿)|在[^，。！？]{0,12})?" +
    PUBLICATION_ACTION +
    r"|(?:期刊|杂志|编辑(?:部)?)[^，。！？]{0,12}(?:将|会|要)(?:把)?"
    r"(?:我们的|作者的|这封|这些|本次)?" + PUBLICATION_ACTION + r"(?:我们的|作者的|这封|这些|本次)?"
    + REVIEW_CORRESPONDENCE +
    r"|(?:期刊|杂志|编辑(?:部)?)[^，。！？]{0,12}(?:将|会|要)(?:把)?"
    r"(?:我们的|作者的|这封|这些|本次)?" + REVIEW_CORRESPONDENCE + PUBLICATION_ACTION +
    r"|\b(?:public (?:reply|response|rebuttal)|(?:open|transparent) peer review)\b|"
    r"\b(?:replies|reply|review reports?|response letter|responses?|rebuttal)\b"
    r"\s+(?:(?:will|shall|may|can)\s+be|(?:is|are)\s+(?:going\s+to\s+be|to\s+be)|(?:is|are))"
    r"\s+(?:(?:made\s+)?public|published)\b|"
    r"\bpublish\b[^.!?,]{0,14}\b(?:our|the|this)?\s*(?:reply|response letter|rebuttal)\b")
SUBMISSION_GOAL = re.compile(
    r"并行(?:送审|投稿)|关联稿|投稿冲突|同时投|一稿多投|预咨询|投稿前咨询|"
    r"(?:先|发布|放|披露|接受|投递|提交|能否)[^，。！？]{0,14}预印本|"
    r"\b(?:overlapping submissions|companion manuscript|pre[- ]?submission (?:inquir\w*|enquir\w*))\b|"
    r"\b(?:post\w*|submit\w*|disclos\w*|permit\w*)\b[^.!?,]{0,28}\bpreprint\b|"
    r"\bsubmit\b[^.!?]{0,60}\b(?:two|multiple|both)\s+(?:venues|journals)\b")
METHOD_DRAFT = re.compile(r"方法|工具|技术|\bmethods?\b|\btool paper\b")
DISCOVERY_DRAFT = re.compile(r"发现|应用|实证|\b(?:discovery|application|finding)\b")
PAPER_SEQUENCE = re.compile(
    r"先(?:投|发|送审)|(?:一起|同时|先后)(?:投|发|送审)|"
    r"\b(?:submit|publish)\b[^.!?]{0,30}\b(?:first|both|together|before|after)\b")
DRAFT_PAIR = re.compile(r"稿|论文|两篇|两份|\b(?:drafts?|papers?|manuscripts?)\b")
CORRECTION_GOAL = re.compile(
        r"勘误|纠错|撤稿|更正|有误|需要纠正|(?:发现|报告)[^，。！？]{0,14}(?:错了|错误)|"
    r"(?:数值|数字|计算|数据|表格|结论)[^，。！？]{0,6}错了|"
    r"\b(?:correction|needs correcting|retract\w*|(?:found|noticed) (?:an? |the )?(?:error|mistake))\b")
OUTREACH_GOAL = re.compile(r"解读(?:帖|稿|文章)|公众解读|对外介绍|\b(?:outreach|public explanation)\b")
RESPONSIBILITY_GOAL = re.compile(
    r"署名责任|作者贡献声明|作者资格|共同一作|共同第一作者|合著者排序|作者顺序|"
    r"(?:谁|哪些人|怎么|如何|是否|能否|应不应该)[^，。！？]{0,12}(?:署名|列为作者)|"
    r"(?:ai|生成式工具|生成式模型|大模型)[^。！？]{0,22}(?:披露|声明)|"
    r"(?:披露|声明)[^。！？]{0,18}(?:ai|生成式工具|生成式模型|大模型)|"
    r"\b(?:authorship statement|author eligibility|co[- ]first authors?|ai disclosure)\b|"
    r"\b(?:who|should)\b[^.!?,]{0,40}\b(?:be listed as|qualif\w* as|be credited as)\b"
    r"[^.!?,]{0,10}\b(?:an? )?authors?\b|"
    r"\b(?:disclos\w*|declar\w*)\b[^.!?]{0,40}\b(?:ai|llms?|generative models?)\b")


def route(task, goal, role=None, explicit=None):
    """Select high-specificity intents. Authorization always comes from the intake."""
    if role == "invited":
        require(task == "review", "invited role is available for the review task")
        return "review-intake"
    words = goal.casefold()
    if task == "review":
        assigned = all(pattern.search(words) for pattern in
                       (REVIEW_ASSIGNMENT_ACTOR, REVIEW_ASSIGNMENT_RECIPIENT, REVIEW_ROLE_ACTION))
        invitation = assigned or REVIEW_INVITATION.search(words)
        ambiguous = (role is None and REVIEW_INVITATION_METADATA.search(words)
                     and not AUTHOR_REVIEW.search(words))
        if (invitation and not OWN_DRAFT_ACTION.search(words)) or ambiguous:
            return "review-intake"
    if explicit:
        return explicit
    if PUBLISHED.search(words):
        if (task in {"review", "diagnose", "revise"} and CORRECTION_GOAL.search(words)
                and not DRAFT_REVISION_FROM_SOURCE.search(words)):
            return "correction"
        if task in {"writing", "review"} and OUTREACH_GOAL.search(words):
            return "outreach"
    if task == "venue":
        related_sequence = all(pattern.search(words) for pattern in
                               (METHOD_DRAFT, DISCOVERY_DRAFT, PAPER_SEQUENCE, DRAFT_PAIR))
        if SUBMISSION_GOAL.search(words) or related_sequence:
            return "submission"
    if task == "rebuttal" and PUBLIC_REPLY.search(words):
        return "public-reply"
    if task in {"writing", "review"} and RESPONSIBILITY_GOAL.search(words):
        return "responsibility"
    return None
