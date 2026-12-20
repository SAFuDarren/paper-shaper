"""Stateless checks for a single author-requested text section."""

import hashlib
import re

import draft_constraints
import planning_tasks
from workflow_base import ROOT
from research_map import require

MAX_DRAFT_BYTES = 1024 * 1024
MARKUP = re.compile(r"(?m)^[ \t]*(?:[>\x23]|[-*+]\s|\d+\.\s|[-*_]{3,}\s*$|[\x60~]{3})|"
                    r"\[[^\]\n]+\]\(|[<][!/A-Za-z]|[\x60]|[*_]{2}|"
                    r"(?<![\w*])\*[^*\n]+\*|(?<![\w_])_[^_\n]+_(?!\w)")
WRITER_REVIEW = (
    "Check the original request against the actual text: language, sentence and rhetorical structure, "
    "audience and phrasing, evidence fidelity, and whether the deliverable contains only the requested text. "
    "Check any requirements for each alternative separately."
)


def available(spec):
    return bool(spec["checks"] or spec["unverified"] or spec["conflicts"])


def requirements(goal, section):
    if section == "review-article":
        return None
    rules = draft_constraints.focused(goal, section)
    if not available(rules):
        return None
    return {**rules, "counting": {"words": "whitespace-delimited", "chars": "nonspace Unicode characters",
                                  "han_chars": "Han ideographs only", "terms": "case-sensitive literal text"},
            "writer_review": WRITER_REVIEW,
            "verification": "For this section only, repeat plan-task with --draft-file pointing to the plain text "
                            "that would be delivered, retaining the same goal and selectors. "
                            "Check the writer-review items on the current text."}


def read_text(path):
    require(path.suffix.lower() in {".txt", ".md"} and path.is_file(),
            "--draft-file requires a regular .txt or .md file containing only the selected section")
    with path.open("rb") as stream:
        raw = stream.read(MAX_DRAFT_BYTES + 1)
    require(len(raw) <= MAX_DRAFT_BYTES, "section draft exceeds 1 MiB")
    text = raw.decode("utf-8-sig")
    require(text.strip(), "section draft is empty")
    return text, hashlib.sha256(raw).hexdigest()


def verify(task, goal, section, path, *, plan=None):
    require(task in {"writing", "revise"} and section and section != "review-article",
            "--draft-file requires --task writing or revise and a single section selected by --goal or --section")
    require(1 <= len(goal.strip()) <= 1000, "a planning task needs a goal of 1..1000 characters")
    rules = requirements(goal, section)
    text, digest = read_text(path.expanduser())
    if plan is None:
        plan = planning_tasks.packet(ROOT / "references", task, goal, (), section=section, compact=True)
    result = {key: plan[key] for key in ("contributions", "domains", "venue_types", "venue_conventions",
                                         "editorial_checks", "principles", "research_next", "repair_check", "compact")
              if key in plan}
    result.update(scope="single_task", task=task, goal=goal, section=section, draft_sha256=digest,
                  writer_review_required=True, semantic_review_status="pending",
                  semantic_readback=planning_tasks.SEMANTIC_READBACK)
    if rules is None:
        return {**result, "constraint_status": "not_requested", "writer_review": WRITER_REVIEW}
    result["writing_requirements"] = {key: value for key, value in rules.items() if key != "verification"}
    if path.suffix.lower() == ".md" and MARKUP.search(text):
        return {**result, "constraint_status": "unverified", "ok": False,
                "reason": "Measure the actual display text. Supply plain paragraphs in UTF-8 .txt or .md."}
    checked = draft_constraints.check(rules["checks"], text, nonspace=True)
    result["constraint_result"] = checked
    if rules["conflicts"] or any("unverified" not in row for row in checked["failures"]):
        return {**result, "constraint_status": "revise", "ok": False}
    if rules["unverified"] or checked["failures"]:
        return {**result, "constraint_status": "unverified", "ok": False}
    return {**result, "constraint_status": "passed"}
