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
