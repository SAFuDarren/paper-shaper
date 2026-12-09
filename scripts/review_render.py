"""Deterministic author review from already validated frozen artifacts."""

from html import escape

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
    exemplars = records.get("exemplar_ladder")
    if exemplars:
        table(lines, "Exemplar ladder", ["ID", "Identity", "Access", "L0", "Skim path", "Practices to borrow"],
              [(row["id"], row["identity"], row["access"], row.get("l0") or "",
                " -> ".join(row.get("skim_path") or []),
                "; ".join(f"{p['practice']} ({p['scope']})" for p in row.get("practices_to_borrow") or []))
               for row in exemplars["exemplars"]])
    unit_plan = records.get("unit_plan")
    if unit_plan:
        has_msg = any(u.get("message") or u.get("length_budget") is not None
                      for p in unit_plan["plans"].values() for u in p["units"])
        if has_msg:
            table(lines, "Unit plan", ["Architecture option", "Order", "Unit ID", "Title", "Message", "Length budget"],
                  [(option, plan["order"], unit["id"], unit["title"],
                    unit.get("message") or "", unit.get("length_budget") if unit.get("length_budget") is not None else "")
                   for option, plan in unit_plan["plans"].items() for unit in plan["units"]])
        else:
            table(lines, "Unit plan", ["Architecture option", "Order", "Unit ID", "Title"],
                  [(option, plan["order"], unit["id"], unit["title"])
                   for option, plan in unit_plan["plans"].items() for unit in plan["units"]])
    wb = records.get("whiteboard")
    if wb:
        res_items = [r["statement"] if isinstance(r, dict) else str(r) for r in wb.get("main_results", [])]
        disp_items = [d["id"] if isinstance(d, dict) else str(d) for d in wb.get("displays", [])]
        table(lines, "Whiteboard (L1)", ["L0", "Central concept", "Main results", "Displays"],
              [(wb["l0"], wb["central_concept"], "; ".join(res_items), ", ".join(disp_items))])
    budget = records.get("attention_budget")
    if budget:
        table(lines, "Attention budget", ["Unit", "Role", "Share", "Page limit"],
              [(row["unit_id"], row["role"], f"{float(row['share']):.0%}", budget["page_limit"])
               for row in budget["units"]])
    figures = records.get("figure_plan")
    if figures:
        extended_fig = any(item.get("role") or item.get("size") or item.get("style_key") for item in figures["items"])
        if extended_fig:
            table(lines, "Figure and table plan",
                  ["ID", "Kind", "Role", "Size", "Placement", "Style", "Claims", "Message", "Comparison", "Caption", "Source"],
                  [(item["id"], item["kind"], item.get("role") or "", item.get("size") or "", item["placement"],
                    item.get("style_key") or "", ", ".join(item["claim_ids"]), item["message"],
                    item["comparison"], item["caption_requirements"], item["source"]) for item in figures["items"]])
        else:
            table(lines, "Figure and table plan", ["ID", "Kind", "Placement", "Claims", "Message", "Comparison",
                                                   "Caption", "Source"],
                  [(item["id"], item["kind"], item["placement"], ", ".join(item["claim_ids"]), item["message"],
                    item["comparison"], item["caption_requirements"], item["source"]) for item in figures["items"]])
    notation = records.get("notation_ledger")
    if notation:
        table(lines, "Notation ledger", ["Symbol", "Meaning", "Scope", "First definition"],
              [(item["symbol"], item["meaning"], item["scope"], item["first_defined_in"]) for item in notation["entries"]])
        if notation.get("terms"):
            table(lines, "Prose terms", ["Term", "Plain definition", "First defined in", "Avoid synonyms", "Internal"],
                  [(t["term"], t["plain_definition"], t["first_defined_in"],
                    ", ".join(t.get("avoid_synonyms") or []), "yes" if t.get("internal") else "")
                   for t in notation["terms"]])
    tledger = records.get("term_ledger")
    if tledger:
        table(lines, "Term ledger", ["Term", "Plain definition", "First defined in", "Avoid synonyms", "Internal"],
              [(t["term"], t["plain_definition"], t["first_defined_in"],
                ", ".join(t.get("avoid_synonyms") or []), "yes" if t.get("internal") else "")
               for t in tledger["terms"]])
    sec_plan = records.get("section_plan")
    if sec_plan:
        table(lines, f"Section plan ({sec_plan['unit_id']})",
              ["Block", "Function", "Lead sentence", "Carriers", "Displays", "Budget"],
              [(b["id"], b["function"], b["lead_sentence"],
                ", ".join(f"{e['carrier']}:{e['ref']}" for e in b.get("evidence_refs", [])),
                ", ".join(b.get("display_refs", [])), b["length_budget"])
               for b in sec_plan["blocks"]])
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
    ladder_rows = [(o["id"], o.get("l0") or "", o.get("central_concept") or "")
                   for o in options if o.get("l0") or o.get("central_concept")]
    if ladder_rows:
        table(lines, "L0 claims and central concepts", ["Option", "L0 claim", "Central concept"], ladder_rows)
    exported_rows = [(o["id"], e["id"], e["name"], e["claim_id"], e["established_in"], e["statement"])
                     for o in options for e in (o.get("exported_results") or [])]
    if exported_rows:
        table(lines, "Exported results", ["Option", "ID", "Name", "Claim", "Established in", "Statement"], exported_rows)
    if criteria:
        table(lines, "Assessments", ["Option", "Dimension", "Status", "Basis", "Next"], criteria)
    comp_fail = records.get("compression_failures")
    if comp_fail:
        table(lines, "Compression failures", ["ID", "Target", "Suspected cause", "Reopen stage"],
              [(f["id"], f["target"], f["suspected_cause"], f["reopen_stage"]) for f in comp_fail["failures"]])
    prefs = records.get("author_preferences")
    if prefs:
        table(lines, "Author preferences", ["ID", "Category", "Rule", "Message ref"],
              [(r["id"], r["category"], r["rule"], r["message_ref"]) for r in prefs["rules"]])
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
    sc = records.get("selfcheck_report")
    if sc:
        lines.extend(("", selfcheck.render_summary(sc).rstrip()))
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
