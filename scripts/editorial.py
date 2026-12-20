"""Select guidance for a task, a manuscript unit and the claims actually at issue."""
from typing import NamedTuple


class Section(NamedTuple):
    principles: tuple
    templates: tuple
    checks: tuple


SECTIONS = {
    "title": Section((), ("title",), ("title",)),
    "review-article": Section(("frontmatter", "argument"), ("synthesis",), ("synthesis", "review-scope", "credit")),
    "abstract": Section((), ("abstract",), ("abstract",)),
    "intro": Section(("frontmatter", "argument"), ("intro", "contributions"), ("intro", "focus", "credit")),
    "related-work": Section(("contribution",), ("related-work",), ("credit", "synthesis")),
    "methods": Section(("exposition", "notation"), ("methods", "notation"), ("reuse",)),
    "proof": Section(("craft-l3-math", "craft-l3-argument", "notation"), ("theorem", "notation"), ("proof",)),
    "results": Section(("results", "craft-carrier", "craft-l3-argument"), ("paragraph",), ("story",)),
    "discussion": Section(("argument", "craft-l3-tone"), ("discussion",), ("discussion", "adverse")),
    "caption": Section(("craft-displays",), (), ("display",)),
    "supplement": Section(("notation",), ("notation",), ("supplement",)),
}
OBSERVATIONAL_OR_EXPERIMENTAL = {"empirical", "benchmark", "causal"}
MEASURED = OBSERVATIONAL_OR_EXPERIMENTAL | {"tool"}
DRAFT_CHECKS = ("focus", "story", "prose", "credit", "title", "abstract")
TASK_CHECKS = {
    "contribution": ("focus", "credit"), "venue": ("venue",), "narrative": ("story", "prewrite"),
    "shaping": ("focus", "story"), "results": ("story",), "organization": ("story", "prose"),
    "strengthening": ("invest", "adverse"), "figures": ("display",), "rebuttal": ("reply",),
    "writing": ("focus", "story", "prose"), "review": ("appraise", "focus", "story", "prose", "adverse", "credit"),
    "diagnose": ("adverse",), "revise": ("focus", "story", "prose", "reader-repair"),
    "prepare": ("focus", "prewrite", "adverse"), "first-draft": DRAFT_CHECKS,
    "readback": ("appraise", "adverse", *DRAFT_CHECKS),
}
KIND_CHECKS = {
    "theory": ("proof",), "empirical": ("selection",), "causal": ("mechanism",),
    "benchmark": ("selection", "reuse"), "tool": ("reuse",), "negative": ("refute",),
}


UNIT_NAMES = {
    "introduction": "intro", "引言": "intro", "摘要": "abstract", "相关工作": "related-work",
    "method": "methods", "方法": "methods", "证明": "proof", "结果": "results",
    "标题": "title", "题目": "title", "题名": "title", "综述": "review-article", "讨论": "discussion",
    "implications": "discussion", "discussion-and-future-work": "discussion", "讨论与展望": "discussion",
    "caption": "caption", "captions": "caption", "figure-caption": "caption", "figure-legend": "caption",
    "图注": "caption", "图例": "caption", "图例说明": "caption",
    "appendix": "supplement", "附录": "supplement", "补充材料": "supplement",
    "支持信息": "supplement", "补充信息": "supplement",
    "supplementary-information": "supplement", "supplementary-material": "supplement",
    "supplementary-materials": "supplement", "supporting-information": "supplement",
    "result": "results",
}


def section_name(label):
    """Normalize a section name and resolve a documented alias."""
    key = "-".join(label.lower().split())
    return UNIT_NAMES.get(key, key)


def unit_section(unit):
    """Use exact unit labels. Unknown or conflicting section names keep stage defaults."""
    if not isinstance(unit, dict):
        return None
    known = {section_name(str(unit.get(k) or "")) for k in ("id", "title")} & SECTIONS.keys()
    return next(iter(known)) if len(known) == 1 else None

def principles(task, general, kinds, section):
    if section:
        if task not in {"writing", "review", "revise"}:
            raise ValueError("--section requires a writing, review or revise task")
        return SECTIONS[section].principles
    if task != "writing" or not kinds:
        return general
    omit = set()
    if "theory" not in kinds:
        omit.add("craft-l3-math")
    if not MEASURED.intersection(kinds):
        omit.add("craft-l3-experiments")
    return tuple(key for key in general if key not in omit)


def template_ids(defaults, kinds, section):
    if section:
        return ["craft-template-" + key for key in SECTIONS[section].templates]
    if kinds and "theory" not in kinds:
        return [key for key in defaults if key != "craft-template-theorem"]
    return defaults


def groups(task, kinds, *, section=None, features=None, reporting=()):
    """Unknown manuscript contents and known absence of a feature are different."""
    names = list(SECTIONS[section].checks if section else TASK_CHECKS.get(task, ()))
    if section and task == "review":
        names.insert(0, "appraise")
    if not section and task in {"review", "readback"}:
        for feature in ("supplement", "display"):
            if features is not None and feature in features:
                names.append(feature)
    if not section and task in {"review", "readback"} and features and "discussion" in features:
        names.append("discussion")
    if (task in {"writing", "review", "diagnose", "strengthening", "first-draft", "readback", "results"}
        or (task == "revise" and (section or features is not None))) and (
            not section or section in {"methods", "results", "discussion"}):
        if MEASURED.intersection(kinds):
            names.append("compare")
        for kind in kinds:
            names.extend(KIND_CHECKS.get(kind, ()))
        if (not section or section in {"methods", "results"}) and OBSERVATIONAL_OR_EXPERIMENTAL.intersection(kinds):
            names.append("stat-report")
        if OBSERVATIONAL_OR_EXPERIMENTAL.intersection(kinds):
            if task in {"first-draft", "readback"} or section == "methods":
                names.append("reuse")
            if task in {"first-draft", "readback", "strengthening"} or section == "methods":
                names.append("analysis-plan")
        if "tool" in kinds and (not section or section == "methods"):
            names.append("release")
    return tuple(dict.fromkeys((*names, *reporting)))


def manuscript_features(ladder):
    features = set()
    if any(unit_section({"title": row.get("title")}) == "discussion"
           for row in ladder.get("sections", []) if not row.get("in_appendix")):
        features.add("discussion")
    if ladder.get("displays"):
        features.add("display")
    if any(unit_section({"title": row.get("title")}) == "supplement" for row in ladder.get("sections", [])):
        features.add("supplement")
    if any(row.get("in_appendix") for key in ("sections", "displays", "theorems") for row in ladder.get(key, [])):
        features.add("supplement")
    return features
