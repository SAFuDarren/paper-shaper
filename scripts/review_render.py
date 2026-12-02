"""Deterministic author review from already validated frozen artifacts."""

from html import escape

from planning_records import assessment_readiness

CELL_ESCAPES = {ord(c): f"&#{ord(c)};" for c in r"|\*_[]" + chr(96)}
CELL_ESCAPES[ord("\n")] = "<br>"


def cell(value):
    text = "" if value is None else str(value)
    return escape(text.replace("\r\n", "\n").replace("\r", "\n"), quote=False).translate(CELL_ESCAPES)


def table(lines, title, headers, rows):
    lines.extend(("", "## " + title, "", "| " + " | ".join(headers) + " |",
                  "| " + " | ".join("---" for _ in headers) + " |"))
    lines.extend("| " + " | ".join(cell(item) for item in row) + " |" for row in rows)


def render(node, delivery_id, records):
    lines = [f"# {node['id']} author review", "", f"Delivery: {delivery_id}", "",
             cell(node["result_summary"])]
    for field, title in (("blocking_issues", "Workflow blockers"), ("open_items", "Workflow open items")):
        if node[field]:
            table(lines, title, ["Finding"], [(row,) for row in node[field]])
    if node["choices"]:
        table(lines, "Author choices", ["Decision", "Prompt", "Option ID", "Label"],
              [(choice["id"], choice["prompt"], option["id"], option["label"])
               for choice in node["choices"] for option in choice["options"]])
    value = records.get("value_analysis")
    if value:
        recommended = set(value.get("recommended_ids", []))
        table(lines, "Value options", ["ID", "Label", "Claims", "Baseline", "Advance", "Value", "Scope and cost",
                                      "AI recommendation"],
              [(item["id"], item["label"], ", ".join(item["claim_ids"]), item["baseline"], item["advance"],
                item["value_case"], item["scope_costs"], "recommended" if item["id"] in recommended else "")
               for item in value["options"]])
    venue = records.get("venue_review")
    if venue:
        table(lines, "Venue profiles", ["ID", "Venue", "Year", "Track", "Type", "Under consideration"],
              [(profile["id"], *(profile["scope"][key] for key in ("venue", "year", "track", "submission_type")),
                "yes" if profile["id"] == venue["selected_profile"] else "")
               for profile in venue["profiles"]])
        sources = [(p["id"], x["id"], x["kind"], x["status"], x["url"], x["applicability"])
                   for p in venue["profiles"] for x in p["sources"]]
        if sources:
            table(lines, "Venue sources", ["Profile", "ID", "Kind", "Status", "URL", "Applies to"], sources)
        table(lines, "Venue recommendations", ["Profile", "ID", "Basis", "Source", "Anchor", "Change", "Tradeoff"],
              [(p["id"], item["id"], item["basis"], item.get("source_id"), item["anchor"], item["change"],
                item["tradeoff"]) for p in venue["profiles"] for item in p["recommendations"]])
    unit_plan = records.get("unit_plan")
    if unit_plan:
        table(lines, "Unit plan", ["Architecture option", "Order", "Unit ID", "Title"],
              [(option, plan["order"], unit["id"], unit["title"])
               for option, plan in unit_plan["plans"].items() for unit in plan["units"]])
    figures = records.get("figure_plan")
    if figures:
        table(lines, "Figure and table plan", ["ID", "Kind", "Placement", "Claims", "Message", "Comparison",
                                               "Caption", "Source"],
              [(item["id"], item["kind"], item["placement"], ", ".join(item["claim_ids"]), item["message"],
                item["comparison"], item["caption_requirements"], item["source"]) for item in figures["items"]])
    notation = records.get("notation_ledger")
    if notation:
        table(lines, "Notation ledger", ["Symbol", "Meaning", "Scope", "First definition"],
              [(item["symbol"], item["meaning"], item["scope"], item["first_defined_in"]) for item in notation["entries"]])
    gaps = records.get("strengthening_plan", {}).get("gaps", [])
    options = records.get("mainline_options", {}).get("options", [])
    rows, criteria = [], []
    for option in options:
        plan = option.get("paper_plan") or {}
        assessment = plan.get("assessment") or {}
        readiness = assessment_readiness(plan, gaps) if assessment else {}
        rows.append((option["id"], option["contribution"], plan.get("venue_profile_id"),
                     readiness.get("draft"), readiness.get("submission_fit"),
                     ", ".join(plan.get("gap_ids", [])), option["tradeoffs"]))
        criteria.extend((option["id"], key, row["status"], row["basis"], row.get("next"))
                        for key, row in sorted(assessment.items()))
    if rows:
        table(lines, "Manuscript options",
              ["Option", "Contribution", "Venue", "Draft", "Submission", "Gaps", "Tradeoffs"], rows)
    if criteria:
        table(lines, "Assessments", ["Option", "Dimension", "Status", "Basis", "Next"], criteria)
    blockers = [(row["id"], ", ".join(row["claim_ids"]), row.get("gate", "claim"), row["gap"], row["decision"])
                for row in gaps if row["kind"] == "blocker" and row["status"] != "resolved"]
    if blockers:
        table(lines, "Open research blockers", ["ID", "Claims", "Gate", "Gap", "Decision"], blockers)
    unresolved = [(row["id"], row["claim_id"], row["identity"], row["access"], row["increment"])
                  for row in records.get("prior_comparisons", {}).get("comparisons", [])
                  if row["relation"] == "unresolved"]
    if unresolved:
        table(lines, "Unresolved prior comparisons", ["ID", "Claim", "Comparison", "Access", "Increment"], unresolved)

    review = records.get("mock_review")
    if review:
        roles = review["roles"]
        table(lines, "Mock review verdicts", ["Role", "Verdict"],
              [(role, data["verdict_summary"]) for role, data in sorted(roles.items())])
        critical = [(role, item["id"], item["severity"], item["anchor"], item["objection"], item["decisive_question"])
                    for role, data in sorted(roles.items()) for item in data["findings"]
                    if item["severity"] in {"fatal", "major"}]
        if critical:
            table(lines, "Fatal and major objections",
                  ["Role", "ID", "Severity", "Anchor", "Objection", "Decisive question"], critical)
    readiness = records.get("readiness_checklist")
    if readiness:
        items = [(row["id"], row["category"], row["answer"], row["question"], row["justification"], row.get("anchor"))
                 for row in sorted(readiness["items"], key=lambda row: (row["answer"] != "no", row["id"]))]
        table(lines, "Pre-submission readiness", ["ID", "Category", "Answer", "Question", "Justification", "Anchor"], items)
    return "\n".join(lines) + "\n"


def render_audit(report):
    lines = ["# Manuscript passages and registered claims"]
    claims = {row["claim_id"]: row for row in report.get("claim_decisions", [])}
    rows = []
    for finding in report["findings"]:
        locator = finding["locator"]
        path = locator["path"]
        if locator.get("start") and locator.get("end"):
            path += f":{locator['start']}–{locator['end']}"
        claim_id = finding.get("claim_id")
        claim = claims.get(claim_id, {})
        rows.append((finding["id"], path, claim_id, claim.get("recorded_evidence_status"),
                     claim.get("scope"), "\n".join(map(str, claim.get("caveats", []))),
                     locator.get("text"), finding.get("diagnostic") or finding["status"]))
    table(lines, "Audited uses", ["Use", "Location", "Claim", "Registered status", "Scope", "Caveats",
                                 "Manuscript passage", "Audit finding"], rows)
    return "\n".join(lines) + "\n"
