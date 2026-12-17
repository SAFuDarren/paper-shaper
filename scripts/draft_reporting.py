"""Verify location and source records for the reporting guidance selected by first-draft."""

from collections import defaultdict
import re

import latex_text
import manuscript_audit as ma
import workflow_state as core
from research_map import keyed, require

SUPPLEMENT_METHOD = ("supplement-method", True,
                     "Locate the applicable template fields, methods and reusable supporting material.")
REVIEW_SCREENING = ("review-screening", True,
                    "Locate the review search, selection, appraisal process and recorded limitations.")


# Each evidence item is keyed by the same editorial group that requested the work.
# Optional items require a supported applicability decision instead of silent omission.
ITEMS = {
    "synthesis": (("review-synthesis", True, "Locate the evidence comparison, conflicting sources and synthesis."),),
    "review-scope": (("review-coverage", True, "Locate the review question, coverage and selection boundaries."),),
    "supplement-delivery": (("supplement-delivery", True, "Locate the supporting material and its linked entry, "
                             "contents and documented access limits."),),
    "odmap": (SUPPLEMENT_METHOD,),
    "odd": (SUPPLEMENT_METHOD,),
    "trace": (SUPPLEMENT_METHOD,),
    "named-template": (SUPPLEMENT_METHOD,),
    "prisma-supplement": (REVIEW_SCREENING,),
    "report-guideline": (("report-guideline", False, "Identify the applicable guideline and version, "
                          "or give a sourced reason for inapplicability. Locate the reported items."),),
    "display-stat": (("figure-caption-stat", False, "Locate statistical panels, their units, sample or repeat "
                      "levels and interval or test descriptions where applicable."),),
    "display-microscopy": (("figure-caption-microscopy", False, "Locate microscopy panels, the imaged subject, "
                           "marker or channel and scale information."),),
    "display-blot": (("figure-caption-blot", False, "Locate blot panels and the stated sample, target, "
                     "control and source context where applicable."),),
    "display-heatmap": (("figure-caption-heatmap", False, "Locate heatmaps and their color scale, transformation "
                        "and handling of missing cells."),),
    "figure-provenance": (("figure-provenance", False, "Locate each external figure's source, use or modification, "
                           "permissions or license conditions, and attribution."),),
    "compare": (("comparison-basis", False, "Check the comparator, matched conditions, metrics and budget."),),
    "stat-report": (
        ("analysis-units", True, "Locate the units, sample counts, exclusions and dependencies."),
        ("inference", False, "Locate uncertainty, test assumptions and decisions on multiplicity when applicable."),
        ("analysis-trace", True, "Trace the reported result to the implemented processing, inputs and analysis."),
        ("method-reproduction", True, "Locate the actual procedure, settings and reproducible inputs."),
    ),
    "analysis-plan": (("analysis-plan", False, "Check the declared plan, version and deviations or exploratory status."),),
    "reuse": (("method-reproduction", True, "Locate the actual procedure, settings and reproducible inputs."),),
    "selection": (("selection-validation", False, "Check how all model or example selection is isolated from evaluation."),),
    "release": (
        ("tool-package", True, "Locate the versioned artifact, stable identifier or access limits, license, "
         "instructions, dependencies, supported environments and example inputs."),
        ("reproduction-run", True, "Locate the actual tested run chain and output. Distinguish availability, "
         "execution, repeatability, independent reproduction and remaining manual steps."),
    ),
    "resource-report": (("resource-report", False, "Check resource identifiers, sources, availability and protocol version."),),
    "dome": (("dome", False, "Verify the disclosed data, optimization, model, evaluation and per-split selection."),),
    "aime": (("aime", False, "Locate published reporting metadata, purpose, data, method and validation records."),),
    "bioimage-report": (("bioimage-report", False, "Verify imaging, annotation, split and inference metadata."),),
    "transparency": (("transparency", False, "Trace applicability, verification level and status to the actual policy."),),
}
SHORTCUT = re.compile(r"\b(?:as (?:previously )?described|as reported previously|"
                      r"(?:followed|used) the (?:(?:published|previous|original) (?:method|protocol)|same (?:method|procedure|approach)))\b|"
                      r"沿用(?:既有|原|此前|前人)?(?:方法|流程)|如前(?:文)?所述|按既往方法|同前", re.I)


def requirements(checks):
    items = {}
    for group in checks:
        for key, required, question in ITEMS.get(group, ()):
            item = items.setdefault(key, {"id": key, "required": required, "requirement": question, "groups": []})
            item["groups"].append(group)
    return items


def shortcut_only(anchor):
    """Flag evidence that consists of the reference shortcut itself."""
    text = latex_text.reader_text(anchor.get("quote") or anchor["text"])
    lead = text.split(":", 1)[-1] if re.match(r"^(?:methods?|方法)\s*:", text, re.I) else text
    if not SHORTCUT.search(lead):
        return False
    after = SHORTCUT.split(lead, maxsplit=1)[1]
    # A cited reference alone is insufficient. Prefer a locatable actual procedure statement.
    return bool(re.fullmatch(r"(?:\s+(?:in|by|above|elsewhere|here|见))?[\s.。,，;；]*", after)
                and len(lead.split()) <= 35)


def evaluate(items, review, files, tex_paths, trace):
    rows = keyed(review.get("reporting_checks", []), "reporting checks") if review is not None else {}
    require(set(rows) <= set(items), "reporting check does not match a current requirement")
    pending, checked = [], []
    for key, item in items.items():
        row = rows.get(key, {})
        status = row.get("status")
        if status is None or status == "unverified":
            pending.append({"id": key, "reason": row.get("basis") or "No linked report verification."})
            continue
        require(status in ("verified", "not_applicable") and core.nonempty(row.get("basis")),
                key + ": record verification status and concrete basis")
        if status == "not_applicable" and item["required"]:
            pending.append({"id": key, "reason": "This reporting item applies to the declared contribution."})
            continue
        anchors = row.get("anchors")
        require(isinstance(anchors, list) and anchors and
                all(isinstance(a, dict) and a.get("path") in tex_paths for a in anchors),
                key + ": locate the report or applicability decision in this manuscript")
        locations = [ma.anchor(files, entry) for entry in anchors]
        sources = trace(row.get("sources"))
        if key in {"method-reproduction", "analysis-trace", "reproduction-run"} and all(
            shortcut_only(ref) for ref in locations
        ):
            pending.append({"id": key, "reason": "The cited manuscript location only refers to a previous method."})
            continue
        checked.append({"id": key, "status": status, "basis": row["basis"],
                        "anchors": [ma.locator_fields(ref) | {"sha256": ref["sha256"]} for ref in locations],
                        "sources": [{k: ref[k] for k in ("path", "start", "end")} for ref in sources]})
    distinct, duplicated = separate_checks(checked)
    return {"requirements": list(items.values()), "checked": distinct, "pending": [*pending, *duplicated]}


def separate_checks(checked):
    by_reuse = defaultdict(list)
    for row in checked:
        signature = core.packed({
            "basis": " ".join(re.findall(r"\w+", row["basis"].casefold())),
            "anchors": sorted((a["path"], a["start"], a["end"]) for a in row["anchors"]),
            "sources": sorted((a["path"], a["start"], a["end"]) for a in row["sources"]),
        })
        by_reuse[signature].append(row["id"])
    reused = {key: ids for ids in by_reuse.values() if len(ids) > 1 for key in ids}
    return ([row for row in checked if row["id"] not in reused],
            [{"id": key, "related": [item for item in ids if item != key],
              "reason": "The reporting decisions reuse the same evidence and wording. Explain how the evidence "
                        "supports this particular item."} for key, ids in reused.items()])


def template(items):
    return [{"id": key, "status": None, "basis": None, "anchors": [], "sources": []} for key in items]
