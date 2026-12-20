"""Route common publication intentions. The task and role establish the context."""

import re
from typing import NamedTuple, Optional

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
RECEIVED_REVIEW_INVITATION = re.compile(
    r"(?:收到|接到|接获|收到过|接受|拒绝)[^，。！？]{0,20}(?:审稿|外审|评审)邀请|"
    r"\b(?:received|got|accepted|declined)\b[^.!?]{0,30}\b(?:peer[- ]?)?review invitation\b")
PUBLISHED = re.compile(
    r"(?:已经|刚|已)(?:正式)?(?:发表|刊出|出版|见刊|上线)|(?:发表|刊出|出版|见刊|上线)后|刊后|"
    r"(?:我(?:们)?发表的|正式发表的)(?:文章|论文|研究)|\b(?:published|post-publication)\b")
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
    r"(?:数值|数字|计算|数据|表格|表[\d一二三四五六七八九十]+|列名|图例|标题|单位|结论)[^，。！？]{0,10}(?:错了|写反|算反|有误)|"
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



# Look for the role, material and requested action together. A paper about AI or
# an ordinary self-review should keep its writing or review workflow.
THIRD_PARTY = re.compile(r"别人|他人|非本人|第三方|不属于我|someone else|another author|third.party")
TRANSFER = re.compile(r"(?:同事|朋友|合作者|老师|编辑)[^。！？]{0,20}(?:转|发|交|给|递)|"
                      r"\b(?:colleague|friend|editor)\b[^.!?]{0,24}\b(?:sent|forwarded|gave|shared)\b")
RESTRICTED_MANUSCRIPT = re.compile(r"(?:未公开|未发表|尚未刊出|保密)[^。！？]{0,15}(?:稿|论文|文章|手稿)|"
                                  r"(?:送审稿|投稿稿件)|\b(?:confidential|unpublished|submitted)\b"
                                  r"[^.!?]{0,22}\b(?:draft|manuscript|paper)\b")
SUBMITTED_MATERIAL = re.compile(r"(?:送审|投稿|提交|投(?:来|了|的))[^。！？]{0,10}(?:稿|论文|文章|手稿)|"
                                r"\b(?:submitted|under review)\b[^.!?]{0,20}\b(?:manuscript|paper|draft)\b")
DELEGATED_REVIEW = re.compile(r"(?:同事|朋友|合作者|老师)[^。！？]{0,22}(?:接|受邀|收到|答应|负责)[^。！？]{0,15}(?:审|评)|"
                               r"\b(?:colleague|friend)\b[^.!?]{0,35}\b(?:invited|asked|agreed)\b"
                               r"[^.!?]{0,15}\b(?:review|referee)\b")
REVIEW_HELP = re.compile(r"让我|请我|我能帮|要我|一起审|代审|帮忙看看|"
                          r"\b(?:asked me|wants my help|can i help|co.review)\b")
REVIEW_ACTION = re.compile(r"审|评估|评阅|评议|提意见|看稿|帮我看看|\b(?:review|assess|evaluate|referee)\b")
OWN_MATERIAL = re.compile(r"(?:我|我们|自己的|我的|我们的)(?:自己)?的?(?:未公开|未发表|拟投)?(?:投稿)?(?:稿|论文|文章)|"
                          r"\b(?:my|our) (?:unpublished |submitted )?(?:own )?(?:draft|manuscript|paper)\b")
AI_TOOL = re.compile(r"生成式(?:ai|工具|模型)|大模型|chatgpt|deepseek|claude|gemini|copilot|人工智能|\b(?:ai|llm|generative models?|large language models?)\b")
AI_USE = re.compile(r"用|润色|改英文|翻译|生成(?!式)|辅助|\b(?:used?|polish|edit|translate|generate|helped)\b")
ACADEMIC_TOPIC = re.compile(r"(?:关于|主题是|综述|研究|讨论)[^，。！？]{0,24}(?:生成式|人工智能|大模型|ai)|"
                            r"\b(?:about|on the topic of|study of)\b[^.!?]{0,34}\b(?:ai|llms?|generative models?)\b")
SELF_REPORTED_USE = re.compile(r"(?:我(?:们)?|本研究|这篇稿|这篇论文)[^，。！？]{0,15}(?:用|润色|借助)|"
                               r"\b(?:i|we|this study) (?:used|use|have used|relied on)\b")
DISCLOSURE = re.compile(r"披露|声明|写.{0,5}说明|说明.{0,5}用|报告.{0,5}使用|\b(?:disclos\w*|declar\w*|acknowledg\w*)\b")
DIRECT_TOOL_INPUT = re.compile(r"上传|输入|贴进|粘贴|发给|\bupload\b|\bpaste\b")
TOOL_INPUT = re.compile(r"上传|输入|贴进|发给|保密|隐私|专有|未公开|协议|患者|"
                        r"\b(?:upload|paste|confidential|private|patient|proprietary)\b")
FIGURE = re.compile(r"配图|画图|图件|示意图|原图|插图|\b(?:illustration|artwork|image|figure|diagram)\b")
AI_AS_INSTRUMENT = re.compile(r"(?:用|借助|让|using |with )\s*(?:一款|一个|生成式\s*)?(?:" + AI_TOOL.pattern + r")|"
                              r"(?:" + AI_TOOL.pattern + r")(?:\s+|来|帮我|自动){0,3}(?:画|生成|绘制|作图|render)")
FIGURE_PERMISSION = re.compile(r"能否|能不能|可不可以|能[^，。！？]{0,24}吗|允许|许可|稿约|期刊|投稿|是否|\b(?:allow\w*|permission|policy|may i|can i|journal)\b")
PRESERVE_CREDIT = re.compile(r"(?:保留|不动|不改)[^，。！？]{0,7}(?:作者贡献声明|作者栏|署名)|"
                             r"\b(?:keep|preserve|retain)\b[^.!?]{0,22}\bauthor contributions\b")
AUTHOR_CREDIT = re.compile(r"作者栏|作者名单|列(?:入|为)?作者|谁.{0,8}署名|署名.{0,5}(?:资格|吗)|致谢.{0,10}作者|作者.{0,10}致谢")
INTEGRITY_CHECK = re.compile(r"挑数据|漏报|失败批次|篡改|伪造|文本复用|文本回收|抄袭|"
                             r"\b(?:fabrication|falsification|cherry.pick\w*|text reuse|plagiarism)\b")
TEXT_REUSE = re.compile(r"(?:复用|照搬|逐字复制|引用原句)[^。！？]{0,18}(?:文字|段落|原句|旧稿|旧文)|"
                        r"(?:已发表|以前|上一篇)[^。！？]{0,16}(?:文字|段落|原句)[^。！？]{0,10}(?:复用|复制)|"
                        r"\b(?:reuse|copy)\b[^.!?]{0,24}\b(?:text|paragraph|passage|wording)\b")
EARLIER_TEXT = re.compile(r"以前|之前|早前|上一篇|旧文|旧稿|既有稿|已发表|"
                           r"\b(?:earlier|previous(?:ly)?|already published)\b")
TEXT_UNIT = re.compile(r"方法段|段落|一段|原句|文字|表述|\b(?:section|paragraph|passage|wording|text)\b")
COPY_ACTION = re.compile(r"复用|原封不动|照搬|搬过来|复制|借用|"
                         r"\b(?:verbatim|reuse|copy|without changes|word.for.word)\b")
COVER_LETTER = re.compile(r"投稿信|投稿附信|\b(?:submission|cover) letter\b")
APPEAL = re.compile(r"申诉|复议|\b(?:editorial appeal|appeal (?:the|a) decision|request reconsideration)\b")
VENUE_RISK = re.compile(r"掠夺性|期刊.{0,6}靠谱吗|期刊.{0,6}可信|核查.{0,6}收录|"
                        r"\b(?:predatory|journal (?:legitimacy|credibility))\b")
REVIEW_MODE = re.compile(r"转投审稿|级联评审|(?:透明|公开)(?:同行)?评审|双盲|单盲|署名评审|"
                         r"\b(?:portable|cascade|transparent|double.blind|single.blind) review\b")
VENUE_CONTEXT = re.compile(r"期刊|编辑|转投|\b(?:journal|venue|editor|publisher)\b")
PREFLIGHT = re.compile(r"投稿前.{0,10}(?:终检|试读|终审|检查)|(?:稿约|投稿指南).{0,10}(?:终检|逐项核对)|"
                        r"\b(?:pre.submission (?:check|read)|submission preflight)\b")
PUBLICATION_TOGETHER = re.compile(r"(?:回信|回复|答复|意见)(?:[信稿]|也|将来|之后){0,3}(?:会|将|要|可能)(?:和|与|随)[^，。！？]{0,17}(?:公开|刊出|发表)|"
                                  r"\b(?:reply|response|rebuttal)\b[^.!?]{0,45}\bpublished (?:with|alongside)\b")
OUTREACH_CONTEXT = re.compile(r"面向(?:公众|同行).{0,9}(?:解读|推介)|社交平台.{0,10}(?:解读|推介)|"
                              r"社交(?:媒体|平台).{0,5}(?:帖|推文)|科普.{0,5}(?:帖|稿|文章)|"
                              r"\b(?:plain.language summary|social media (?:post|summary))\b")
RELEASED_PAPER = re.compile(r"(?:文章|论文|研究)[^。！？]{0,6}上线了|\b(?:paper|article) (?:is now|went) online\b")
DRAFT_REQUEST = re.compile(r"(?:帮我|请你|请|替我|给我)"
                           r"(?:(?:给|向)(?:责任编辑|编辑(?:部)?|期刊|读者|公众|同行))?(?:写|起草|拟)|帮我准备.{0,10}(?:一封|一段|一条)|"
                           r"(?:^|[.!?]\s+)(?:(?:could|would) you )?(?:please )?(?:draft|write|prepare) (?:a|an|the|my)\b")
DEFER_DRAFT = re.compile(r"先别写|先不写|暂不(?:写|起草)|只(?:讨论|给建议)|"
                         r"\b(?:do not|don['’]t|no need to) (?:draft|write)\b")


class PublicationPlan(NamedTuple):
    task: str
    focus: Optional[str] = None


def requires_intake(words, role=None, *, ambiguous_review=False, manuscript_operation=False):
    own_material = OWN_MATERIAL.search(words) or OWN_DRAFT_ACTION.search(words)
    third_party = THIRD_PARTY.search(words)
    protected = RESTRICTED_MANUSCRIPT.search(words) or SUBMITTED_MATERIAL.search(words)
    transfer = TRANSFER.search(words) or (DELEGATED_REVIEW.search(words) and REVIEW_HELP.search(words))
    operation = manuscript_operation or REVIEW_ACTION.search(words)
    restricted_transfer = protected and operation and (third_party or (transfer and not own_material))
    if restricted_transfer:
        return True
    assigned = all(pattern.search(words) for pattern in
                   (REVIEW_ASSIGNMENT_ACTOR, REVIEW_ASSIGNMENT_RECIPIENT, REVIEW_ROLE_ACTION))
    invitation = assigned or REVIEW_INVITATION.search(words) or RECEIVED_REVIEW_INVITATION.search(words)
    ambiguous = (ambiguous_review and role is None and REVIEW_INVITATION_METADATA.search(words)
                 and not AUTHOR_REVIEW.search(words))
    return bool((invitation and not OWN_DRAFT_ACTION.search(words)) or ambiguous)


def focused_advice(task, words):
    if COVER_LETTER.search(words) and task in {"writing", "review", "venue", "rebuttal"}:
        return PublicationPlan("submission", "cover-letter")
    if APPEAL.search(words) and task in {"rebuttal", "review", "writing"} and (task == "rebuttal" or VENUE_CONTEXT.search(words)):
        return PublicationPlan("rebuttal", "editorial-appeal")
    if task in {"venue", "review"}:
        if VENUE_RISK.search(words):
            return PublicationPlan("venue", "venue-credibility")
        if REVIEW_MODE.search(words) and VENUE_CONTEXT.search(words):
            return PublicationPlan("venue", "review-mode")
        if PREFLIGHT.search(words):
            return PublicationPlan("submission", "preflight")
    reuse = TEXT_REUSE.search(words) or all(pattern.search(words) for pattern in (EARLIER_TEXT, TEXT_UNIT, COPY_ACTION))
    if (task in {"review", "diagnose", "revise"} and INTEGRITY_CHECK.search(words)
            or task in {"writing", "review", "revise"} and reuse):
        return PublicationPlan("responsibility", "integrity")
    if (task in {"writing", "review", "revise"} and AUTHOR_CREDIT.search(words)
            and not PRESERVE_CREDIT.search(words)):
        return PublicationPlan("responsibility", "authorship")
    if task in {"writing", "review", "revise", "figures"} and AI_TOOL.search(words) and (
            AI_USE.search(words) or DIRECT_TOOL_INPUT.search(words) or AI_AS_INSTRUMENT.search(words)):
        if TOOL_INPUT.search(words):
            return PublicationPlan("responsibility", "tool-input")
        if FIGURE.search(words) and (FIGURE_PERMISSION.search(words) or AI_AS_INSTRUMENT.search(words)):
            return PublicationPlan("responsibility", "ai-figure")
        if (task != "figures" and DISCLOSURE.search(words)
                and (not ACADEMIC_TOPIC.search(words) or SELF_REPORTED_USE.search(words))):
            return PublicationPlan("responsibility", "disclosure")
    return None


def plan(task, goal, role=None, explicit=None):
    """Identify publication decisions while keeping material access and approval separate."""
    if role == "invited":
        require(task == "review", "invited role is available for the review task")
        return PublicationPlan("review-intake")
    words = goal.casefold()
    if requires_intake(words, role, ambiguous_review=(task == "review")):
        return PublicationPlan("review-intake")
    if explicit:
        return PublicationPlan(explicit)
    released = PUBLISHED.search(words) or RELEASED_PAPER.search(words)
    if released:
        if (task in {"writing", "review", "diagnose", "revise"} and CORRECTION_GOAL.search(words)
                and not DRAFT_REVISION_FROM_SOURCE.search(words)):
            return PublicationPlan("correction")
        if task in {"writing", "review"} and (OUTREACH_GOAL.search(words) or OUTREACH_CONTEXT.search(words)):
            return PublicationPlan("outreach", "outreach")
    if task == "rebuttal" and (PUBLIC_REPLY.search(words) or PUBLICATION_TOGETHER.search(words)):
        focus = "public-reply-permission" if FIGURE.search(words) and FIGURE_PERMISSION.search(words) else None
        return PublicationPlan("public-reply", focus)
    focused = focused_advice(task, words)
    if focused:
        return focused
    if task == "venue":
        related_sequence = all(pattern.search(words) for pattern in
                               (METHOD_DRAFT, DISCOVERY_DRAFT, PAPER_SEQUENCE, DRAFT_PAIR))
        if SUBMISSION_GOAL.search(words) or related_sequence:
            return PublicationPlan("submission")
    if (task in {"writing", "review"} and RESPONSIBILITY_GOAL.search(words)
            and not AI_TOOL.search(words) and not PRESERVE_CREDIT.search(words)):
        return PublicationPlan("responsibility", "authorship")
    return None


def requests_draft(goal):
    words = goal.casefold().strip()
    return bool(DRAFT_REQUEST.search(words) and not DEFER_DRAFT.search(words))


def route(task, goal, role=None, explicit=None):
    selected = plan(task, goal, role, explicit)
    return selected.task if selected else None
