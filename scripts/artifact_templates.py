"""Starter JSON shapes. Nulls identify facts the caller still has to supply."""

from planning_records import ASSESSMENT_CRITERIA, READINESS_CATEGORIES, REVIEW_ROLES

ROLES = ("research_map", "value_analysis", "prior_comparisons", "venue_review", "mainline_options",
         "strengthening_plan", "unit_plan", "figure_plan", "notation_ledger", "mock_review",
         "readiness_checklist", "audit", "audit_existing", "rebuttal", "rebuttal_existing")


def blanks(fields):
    return dict.fromkeys(fields.split())


def skeleton(role, hashes, focus=None, architecture_ids=()):
    research = {"version": "1", "research_map_sha256": hashes.get("research_map")}
    focused = {**research, "author_focus_sha256": focus["sha256"] if focus else None}
    reference = blanks("path sha256")
    mapped_source = blanks("path start end role check")
    if role == "research_map":
        return {"version": "1", "inventory_sha256": hashes.get("source_inventory"),
                "project": blanks("question object target baseline progress"), "files": [], "coverage": [],
                "claims": [], "links": [], "coverage_limits": []}
    if role == "value_analysis":
        return {**research, "options": [{**blanks("id label baseline advance value_case scope_costs"),
                                        "claim_ids": []}], "recommended_ids": []}
    if role == "prior_comparisons":
        return {**research, **blanks("search_scope coverage_limits"), "comparisons": [
            blanks("id claim_id identity source_version task assumptions result scope_fit increment "
                   "matched_scope relation access")]}
    if role == "venue_review":
        return {"version": "1", "reviewed_artifacts": {
            item: hashes.get(item) for item in ("goal_brief", "target_requirements", "exemplar_analysis")},
            **blanks("as_of selected_profile"), "profiles": [{
                "id": None, "scope": blanks("venue year track submission_type"), "sources": [],
                "recommendations": [blanks("id anchor section change rationale tradeoff basis")],
            }]}
    if role == "mainline_options":
        option = {**blanks("id question contribution central_claim emphasis tradeoffs assertion"),
                  "focus_ids": [row["id"] for row in focus["selected"]] if focus else [],
                  "claim_ids": [], "steps": [], "baseline_sources": [mapped_source], "open_items": [],
                  "narrative": {**blanks("opening reader_payoff tradeoff"), "reader_path": [
                      {**blanks("id section role transition reader_gain claim_id stance"),
                       "evidence": [blanks("path start end")], "step_ids": [], "assumptions": []}]},
                  "paper_plan": {**blanks("venue_profile_id audience_fit"),
                                 "placements": [blanks("claim_id where reason")], "gap_ids": [],
                                 "assessment": {name: blanks("status basis next")
                                                for name in sorted(ASSESSMENT_CRITERIA)}}}
        return {**focused, "options": [option]}
    if role == "strengthening_plan":
        return {**focused, "gaps": [{
            **blanks("id gap kind decision status diagnostic_strength cost_hours"),
            "claim_ids": [], "evidence": [blanks("path start end")],
            "check": blanks("action input baseline stop positive negative claim_narrowing"),
        }], "ranked_ids": []}
    if role == "unit_plan":
        return {"plans": {key: {"units": [blanks("id title")], "order": None}
                          for key in architecture_ids or ("<architecture-option-id>",)}}
    if role == "figure_plan":
        return {**research, "items": [{**blanks("id kind placement message comparison caption_requirements source"),
                                       "claim_ids": []}]}
    if role == "notation_ledger":
        return {**research, "entries": [blanks("symbol meaning scope first_defined_in")]}
    if role == "mock_review":
        return {**research, "target_context": None, "decisive_questions": [], "roles": {
            name: {"verdict_summary": None, "findings": [
                blanks("id severity anchor section objection decisive_question")]} for name in sorted(REVIEW_ROLES)}}
    if role == "readiness_checklist":
        return {"version": "1", "manuscript_sha256": hashes.get("manuscript"), "venue_context": None,
                "items": [{"id": category, "category": category, **blanks("question answer justification anchor")}
                          for category in sorted(READINESS_CATEGORIES)]}
    if role in {"audit", "audit_existing"}:
        data = {"version": "1", "uses": [{"id": None, "anchor": blanks("path quote"), "question": None}]}
        if role == "audit_existing":
            data["draft"] = {"entry": None, "role": None, "files": []}
        else:
            data["uses"][0]["claim_id"] = None
        return data
    if role in {"rebuttal", "rebuttal_existing"}:
        item = blanks("id comment response kind")
        if role == "rebuttal":
            item["target_delivery_id"] = hashes.get("delivery_id")
            bindings = {"baseline_delivery_id": None, "target_delivery_id": hashes.get("delivery_id")}
        else:
            bindings = {"baseline": dict(reference), "target": dict(reference)}
        return {"version": "1", **bindings, "comments": [item]}
    raise ValueError("unknown template role: " + role)
