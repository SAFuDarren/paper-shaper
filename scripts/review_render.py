"""Deterministic decision-first author review from already validated frozen artifacts (#64)."""

from html import escape

import ladder_scan
from planning_records import assessment_readiness
import selfcheck

CELL_ESCAPES = {ord(c): f"&#{ord(c)};" for c in r"|\*_[]" + chr(96)}
CELL_ESCAPES[ord("\n")] = "<br>"


def cell(value):
    text = "" if value is None else str(value)
    return escape(text.replace("\r\n", "\n").replace("\r", "\n"), quote=False).translate(CELL_ESCAPES)


def table(lines, title, headers, rows):
    lines.extend(("", "## " + title, "", "| " + " | ".join(headers) + " |",
                  "| " + " | ".join("---" for _ in headers) + " |"))
    lines.extend("| " + " | ".join(cell(item) for item in row) for row in rows)


def _compact_r05_carrier_map(unit_plan, budget, figures):
    """Build one compact table combining unit, role, share, displays, and message for R05."""
    budget_by_unit = {u["unit_id"]: u for u in (budget or {}).get("units", [])}
    figs_by_unit = {}
    for item in (figures or {}).get("items", []):
        target = item.get("unit_id") or item.get("placement") or "main"
        figs_by_unit.setdefault(target, []).append(f"{item['id']} ({item.get('role') or item['kind']})")
    rows = []
    if unit_plan:
        first_plan = next(iter(unit_plan["plans"].values()), None)
        if first_plan:
            for unit in first_plan["units"]:
                uid = unit["id"]
                b = budget_by_unit.get(uid, {})
                share = f"{float(b['share']):.0%}" if "share" in b else (
                    str(unit.get("length_budget")) if unit.get("length_budget") is not None else ""
                )
                disp = ", ".join(figs_by_unit.get(uid) or figs_by_unit.get("main", [])[:3])
                rows.append((uid, b.get("role", ""), share, disp, unit.get("message") or unit["title"]))
    elif budget:
        for row in budget["units"]:
            uid = row["unit_id"]
            disp = ", ".join(figs_by_unit.get(uid, []))
            rows.append((uid, row["role"], f"{float(row['share']):.0%}", disp, ""))
    return rows


AGENT_FOOTER = "Agent reference (not for the author)"


def render(node, delivery_id, records, *, title=None, decision=None):
    """Author view: plain-language title and decision first; internal identifiers in the agent footer (#81)."""
    lines = [f"# {title or 'Author review'}", ""]
    if decision:
        lines.extend((f"**Decision needed:** {cell(decision)}", ""))
    lines.append(cell(node["result_summary"]))
    if node["choices"]:
        table(lines, "Author choices", ["Decision", "Prompt", "Option ID", "Label"],
              [(choice["id"], choice["prompt"], option["id"], option["label"])
               for choice in node["choices"] for option in choice["options"]])
    for field, title in (("blocking_issues", "Workflow blockers"), ("open_items", "Workflow open items")):
        if node[field]:
            table(lines, title, ["Finding"], [(row,) for row in node[field]])

    # 2. Candidates & consequences side by side
    value = records.get("value_analysis")
    if value:
        recommended = set(value.get("recommended_ids", []))
        table(lines, "Value options", ["ID", "Label", "Claims", "Baseline", "Advance", "Value", "Scope and cost",
                                      "AI recommendation"],
              [(item["id"], item["label"], ", ".join(item["claim_ids"]), item["baseline"], item["advance"],
                item["value_case"], item["scope_costs"], "recommended" if item["id"] in recommended else "")
               for item in value["options"]])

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
    ladder_rows = [(o["id"], o.get("l0") or "", o.get("central_concept") or "", o.get("tradeoffs") or "")
                   for o in options if o.get("l0") or o.get("central_concept")]
    if ladder_rows:
        table(lines, "L0 claims and central concepts", ["Option", "L0 claim", "Central concept", "Consequence"], ladder_rows)
    if rows:
        table(lines, "Manuscript options",
              ["Option", "Contribution", "Venue", "Draft", "Submission", "Gaps", "Tradeoffs"], rows)

    wb = records.get("whiteboard")
    if wb:
        res_items = [r["statement"] if isinstance(r, dict) else str(r) for r in wb.get("main_results", [])]
        disp_items = [d["id"] if isinstance(d, dict) else str(d) for d in wb.get("displays", [])]
        table(lines, "Whiteboard (L1)", ["L0", "Central concept", "Main results", "Displays"],
              [(wb["l0"], wb["central_concept"], "; ".join(res_items), ", ".join(disp_items))])

    unit_plan = records.get("unit_plan")
    budget = records.get("attention_budget")
    figures = records.get("figure_plan")
    if budget or (unit_plan and figures):
        carrier_rows = _compact_r05_carrier_map(unit_plan, budget, figures)
        if carrier_rows:
            table(lines, "Attention budget and carrier map",
                  ["Unit", "Role", "Share", "Displays", "Message"], carrier_rows)

    # 3. Self-check summary (#63)
    sc = records.get("selfcheck_report")
    if sc:
        lines.extend(("", selfcheck.render_summary(sc, include_digest=False).rstrip()))

    # 4. Supporting details folded below
    details = []
    venue = records.get("venue_review")
    if venue:
        table(details, "Venue profiles", ["ID", "Venue", "Year", "Track", "Type", "Under consideration"],
              [(profile["id"], *(profile["scope"][key] for key in ("venue", "year", "track", "submission_type")),
                "yes" if profile["id"] == venue["selected_profile"] else "")
               for profile in venue["profiles"]])
        sources = [(p["id"], x["id"], x["kind"], x["status"], x["url"], x["applicability"])
                   for p in venue["profiles"] for x in p["sources"]]
        if sources:
            table(details, "Venue sources", ["Profile", "ID", "Kind", "Status", "URL", "Applies to"], sources)
        table(details, "Venue recommendations", ["Profile", "ID", "Basis", "Source", "Anchor", "Change", "Tradeoff"],
              [(p["id"], item["id"], item["basis"], item.get("source_id"), item["anchor"], item["change"],
                item["tradeoff"]) for p in venue["profiles"] for item in p["recommendations"]])
    exemplars = records.get("exemplar_ladder")
    if exemplars:
        table(details, "Exemplar ladder", ["ID", "Identity", "Access", "L0", "Skim path", "Practices to borrow"],
              [(row["id"], row["identity"], row["access"], row.get("l0") or "",
                " -> ".join(row.get("skim_path") or []),
                "; ".join(f"{p['practice']} ({p['scope']})" for p in row.get("practices_to_borrow") or []))
               for row in exemplars["exemplars"]])
    if unit_plan:
        has_msg = any(u.get("message") or u.get("length_budget") is not None
                      for p in unit_plan["plans"].values() for u in p["units"])
        if has_msg:
            table(details, "Unit plan", ["Architecture option", "Order", "Unit ID", "Title", "Message", "Length budget"],
                  [(option, plan["order"], unit["id"], unit["title"],
                    unit.get("message") or "", unit.get("length_budget") if unit.get("length_budget") is not None else "")
                   for option, plan in unit_plan["plans"].items() for unit in plan["units"]])
        else:
            table(details, "Unit plan", ["Architecture option", "Order", "Unit ID", "Title"],
                  [(option, plan["order"], unit["id"], unit["title"])
                   for option, plan in unit_plan["plans"].items() for unit in plan["units"]])
    if budget:
        table(details, "Attention budget", ["Unit", "Role", "Share", "Page limit"],
              [(row["unit_id"], row["role"], f"{float(row['share']):.0%}", budget["page_limit"])
               for row in budget["units"]])
    if figures:
        extended_fig = any(item.get("role") or item.get("size") or item.get("style_key") for item in figures["items"])
        if extended_fig:
            table(details, "Figure and table plan",
                  ["ID", "Kind", "Role", "Size", "Placement", "Style", "Claims", "Message", "Comparison", "Caption", "Source"],
                  [(item["id"], item["kind"], item.get("role") or "", item.get("size") or "", item["placement"],
                    item.get("style_key") or "", ", ".join(item["claim_ids"]), item["message"],
                    item["comparison"], item["caption_requirements"], item["source"]) for item in figures["items"]])
        else:
            table(details, "Figure and table plan", ["ID", "Kind", "Placement", "Claims", "Message", "Comparison",
                                                   "Caption", "Source"],
                  [(item["id"], item["kind"], item["placement"], ", ".join(item["claim_ids"]), item["message"],
                    item["comparison"], item["caption_requirements"], item["source"]) for item in figures["items"]])
    notation = records.get("notation_ledger")
    if notation:
        table(details, "Notation ledger", ["Symbol", "Meaning", "Scope", "First definition"],
              [(item["symbol"], item["meaning"], item["scope"], item["first_defined_in"]) for item in notation["entries"]])
        if notation.get("terms"):
            table(details, "Prose terms", ["Term", "Plain definition", "First defined in", "Avoid synonyms", "Internal"],
                  [(t["term"], t["plain_definition"], t["first_defined_in"],
                    ", ".join(t.get("avoid_synonyms") or []), "yes" if t.get("internal") else "")
                   for t in notation["terms"]])
    tledger = records.get("term_ledger")
    if tledger:
        table(details, "Term ledger", ["Term", "Plain definition", "First defined in", "Avoid synonyms", "Internal"],
              [(t["term"], t["plain_definition"], t["first_defined_in"],
                ", ".join(t.get("avoid_synonyms") or []), "yes" if t.get("internal") else "")
               for t in tledger["terms"]])
    sec_plan = records.get("section_plan")
    if sec_plan:
        table(details, f"Section plan ({sec_plan['unit_id']})",
              ["Block", "Function", "Lead sentence", "Carriers", "Displays", "Budget"],
              [(b["id"], b["function"], b["lead_sentence"],
                ", ".join(f"{e['carrier']}:{e['ref']}" for e in b.get("evidence_refs", [])),
                ", ".join(b.get("display_refs", [])), b["length_budget"])
               for b in sec_plan["blocks"]])
    exported_rows = [(o["id"], e["id"], e["name"], e["claim_id"], e["established_in"], e["statement"])
                     for o in options for e in (o.get("exported_results") or [])]
    if exported_rows:
        table(details, "Exported results", ["Option", "ID", "Name", "Claim", "Established in", "Statement"], exported_rows)
    if criteria:
        table(details, "Assessments", ["Option", "Dimension", "Status", "Basis", "Next"], criteria)
    comp_fail = records.get("compression_failures")
    if comp_fail:
        table(details, "Compression failures", ["ID", "Target", "Suspected cause", "Reopen stage"],
              [(f["id"], f["target"], f["suspected_cause"], f["reopen_stage"]) for f in comp_fail["failures"]])
    prefs = records.get("author_preferences")
    if prefs:
        table(details, "Author preferences", ["ID", "Category", "Rule", "Message ref"],
              [(r["id"], r["category"], r["rule"], r["message_ref"]) for r in prefs["rules"]])
    blockers = [(row["id"], ", ".join(row["claim_ids"]), row.get("gate", "claim"), row["gap"], row["decision"])
                for row in gaps if row["kind"] == "blocker" and row["status"] != "resolved"]
    if blockers:
        table(details, "Open research blockers", ["ID", "Claims", "Gate", "Gap", "Decision"], blockers)
    unresolved = [(row["id"], row["claim_id"], row["identity"], row["access"], row["increment"])
                  for row in records.get("prior_comparisons", {}).get("comparisons", [])
                  if row["relation"] == "unresolved"]
    if unresolved:
        table(details, "Unresolved prior comparisons", ["ID", "Claim", "Comparison", "Access", "Increment"], unresolved)
    review = records.get("mock_review")
    if review:
        roles = review["roles"]
        table(details, "Mock review verdicts", ["Role", "Verdict"],
              [(role, data["verdict_summary"]) for role, data in sorted(roles.items())])
        critical = [(role, item["id"], item["severity"], item["anchor"], item["objection"], item["decisive_question"])
                    for role, data in sorted(roles.items()) for item in data["findings"]
                    if item["severity"] in {"fatal", "major"}]
        if critical:
            table(details, "Fatal and major objections",
                  ["Role", "ID", "Severity", "Anchor", "Objection", "Decisive question"], critical)
    readiness = records.get("readiness_checklist")
    if readiness:
        items = [(row["id"], row["category"], row["answer"], row["question"], row["justification"], row.get("anchor"))
                 for row in sorted(readiness["items"], key=lambda row: (row["answer"] != "no", row["id"]))]
        table(details, "Pre-submission readiness", ["ID", "Category", "Answer", "Question", "Justification", "Anchor"], items)

    if details:
        lines.extend(("", "<details>", "<summary>Detailed supporting records</summary>"))
        lines.extend(details)
        lines.extend(("", "</details>"))
    reference = [f"node `{node['id']}`", f"delivery `{delivery_id}`"]
    if sc and sc.get("report_sha256"):
        reference.append(f"self-check `{sc['report_sha256'][:12]}`")
    lines.extend(("", "---", "", f"<sub>{AGENT_FOOTER}: {', '.join(reference)}</sub>"))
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



def render_audit_response(report):
    sections = []
    if "findings" in report:
        sections.append(render_audit(report))
    if "ladder" in report:
        sections.append(ladder_scan.render_markdown(report["ladder"]))
    if "review_brief" in report:
        sections.append(_render_review_brief(report["review_brief"]))
    return "\n".join(sections)


def _render_review_brief(brief):
    lines = ["## Review brief", "", f"- Requested focus: {' '.join(brief['goal'].split())}"]
    lines.extend(f"- {step}" for step in brief["review_steps"])
    trace = brief.get("verification")
    if trace:
        lines.extend(["", "### Evidence checks", "", trace["semantic_review_status"], trace["next"],
                      f"Review digest (review_sha256) {trace['review_sha256']}"])
        lines.extend(f"- {key}: {question}" for key, question in trace["required"].items())
        for row in trace.get("checks", ()):
            lines.append(f"- {row['id']} ({row['claim']['path']}) — {row['outcome']}. {row['basis']}")
            if "calculation" in row:
                lines.append(f"  Computed value = {row['calculation']['computed_fraction']}")
            if row.get("repair"):
                lines.append(f"  {row['repair']}")
    for alert in brief.get("scope_alerts", ()):
        lines.extend(("", f"### {alert['check_id']}", "", alert["summary"], "", alert["evidence"]))
    for name, text in brief.get("editorial_checks", {}).items():
        lines.extend(("", f"### {name}", "", text))
    for principle in brief["principles"]:
        lines.extend(("", f"### {principle['id']}", "", principle["text"]))
    return "\n".join(lines) + "\n"
