"""Validate optional evidence-linked planning records in their workflow stages."""

from datetime import date
import json
from math import isfinite
from urllib.parse import urlsplit

import workflow_state as core
from manuscript_audit import Files
from research_map import keyed, require


def text(row, fields, label):
    for field in fields.split():
        require(core.nonempty(row.get(field)), label + ": missing " + field)


def claim_refs(values, available, label):
    require(isinstance(values, list) and values and len(set(values)) == len(values)
            and set(values) <= available, label + ": expected distinct existing claim IDs")


def related_sources(refs, allowed, label):
    require(isinstance(refs, list) and refs, label + ": name the mapped evidence used")
    for ref in refs:
        require(any(all(ref.get(key) == source[key] for key in ("path", "start", "end"))
                    for source in allowed), label + ": evidence location is absent from the claim map")


def versioned(data, field, expected):
    require(data.get("version") == "1" and data.get(field) == expected,
            "planning record needs version 1 and this workflow's " + field)


def comparison_review_sha256(research_map_sha256, comparison):
    return core.packed({"research_map_sha256": research_map_sha256, "comparison":
                        {key: value for key, value in comparison.items() if key != "author_review"}})


def comparisons(data, research, sha256, files):
    versioned(data, "research_map_sha256", sha256)
    claims = keyed(research["claims"], "claims")
    text(data, "search_scope coverage_limits", "prior work")
    protocol = data.get("search_protocol")
    if protocol is not None:
        require(isinstance(protocol, dict), "prior work: search_protocol must be an object")
        text(protocol, "snowballing recent_window", "prior work search_protocol")
        for field in ("terminology_variants", "databases"):
            values = protocol.get(field)
            require(isinstance(values, list) and values and all(core.nonempty(v) for v in values),
                    "prior work search_protocol: " + field + " needs a nonempty text list")
    rows = keyed(data["comparisons"], "prior-work comparisons")
    require(rows, "record at least one comparison or omit the optional artifact")
    for cid, row in rows.items():
        require(row["claim_id"] in claims, cid + ": unknown compared claim")
        text(row, "identity source_version task assumptions result scope_fit increment", cid)
        verdict = row["relation"]
        require(verdict in {"equivalent", "prior_stronger_assumptions", "extension", "unresolved"},
                cid + ": unknown comparison relation")
        require(row["access"] in {"full_text", "abstract", "inaccessible"}, cid + ": unknown access level")
        require(row["matched_scope"] in {"matched", "mismatched", "unresolved"}, cid + ": record scope match")
        if row["access"] == "full_text":
            require(files.evidence(row["passage"])["status"] == "current",
                    cid + ": prior source changed or missing; recheck the comparison")
        if row["access"] != "full_text" or row["matched_scope"] == "unresolved":
            require(verdict == "unresolved", cid + ": comparison remains unresolved with incomplete evidence")
        if row["matched_scope"] == "mismatched":
            require(verdict in {"unresolved", "prior_stronger_assumptions"},
                    cid + ": unmatched setting needs an explicit scope difference")
        review = row.get("author_review")
        if review is not None:
            text(review, "message_ref quote", cid)
            expected = comparison_review_sha256(sha256, row)
            require(review.get("sha256") == expected, cid + ": author comparison review is stale")


def narratives(mainlines, research):
    options = keyed(mainlines["options"], "mainlines")
    if not any("narrative" in option for option in options.values()):
        return
    claims = keyed(research["claims"], "claims")
    links = keyed(research["links"], "links")
    signatures = set()
    for oid, option in options.items():
        plan = option["narrative"]
        text(plan, "opening reader_payoff tradeoff", oid)
        beats = keyed(plan["reader_path"], oid + " narrative beats")
        require(beats, oid + ": reader path is empty")
        introduced, order = set(), []
        for bid, beat in beats.items():
            label = oid + "/" + bid
            text(beat, "section role transition reader_gain", label)
            cid = beat["claim_id"]
            require(cid in option["claim_ids"], label + ": unknown or out-of-scope claim")
            related_sources(beat["evidence"], claims[cid]["sources"], label)
            voice = beat["stance"]
            require(voice in {"preview", "explain", "establish"}, label + ": unknown stance")
            steps = beat["step_ids"]
            require(isinstance(steps, list) and set(steps) <= set(option["steps"]),
                    label + ": unknown transition step")
            assumptions = beat["assumptions"]
            require(isinstance(assumptions, list) and all(core.nonempty(x) for x in assumptions),
                    label + ": record applicable assumptions")
            incoming = [links[step] for step in option["steps"]
                        if links[step]["to"] == cid and links[step]["relation"] == "derives"]
            if voice == "establish":
                for step in incoming:
                    require(step["id"] in steps and set(step["from"]) <= introduced,
                            label + ": premise or derivation not introduced before " + cid)
                    require(step["status"] != "gap", label + ": unsupported transition " + step["id"])
                    if step["status"] == "conditional":
                        require(assumptions, label + ": conditional transition requires its assumptions")
                introduced.add(cid)
            if voice == "explain":
                introduced.add(cid)
            order.append((cid, voice))
        require(set(option["claim_ids"]) <= {cid for cid, _ in order}, oid + ": reader path omits a selected claim")
        require(any(cid == option["central_claim"] and voice == "establish" for cid, voice in order),
                oid + ": include where the central claim is established")
        signature = (tuple(order),)
        if "paper_plan" in option:
            paper = option["paper_plan"]
            signature += (paper["venue_profile_id"],
                          tuple(sorted((item["claim_id"], item["where"]) for item in paper["placements"])),
                          tuple(paper["gap_ids"]))
        require(signature not in signatures, oid + ": candidate reader path and paper plan duplicate another option")
        signatures.add(signature)


def venue_review(data, versions, research, files):
    require(data.get("version") == "1" and data.get("reviewed_artifacts") == versions,
            "venue review must bind the approved goal, current requirements and exemplars")
    as_of = date.fromisoformat(data["as_of"])
    profiles = keyed(data["profiles"], "venue profiles")
    claims = {claim["id"] for claim in research["claims"]}
    require(data["selected_profile"] in profiles, "select an existing target profile for consideration")
    scope_keys = {"venue", "year", "track", "submission_type"}
    for pid, profile in profiles.items():
        scope = profile["scope"]
        require(set(scope) == scope_keys, pid + ": venue scope fields differ")
        text(scope, "venue year track submission_type", pid)
        sources = keyed(profile["sources"], pid + " venue sources")
        advice = keyed(profile["recommendations"], pid + " recommendations")
        require(advice, pid + ": each profile needs actionable recommendations")
        for sid, source in sources.items():
            label = pid + "/" + sid
            require(source["kind"] in {"official", "exemplar"}, label + ": unknown source kind")
            require(source["status"] in {"current", "outdated", "unavailable", "conflicting"}, label + ": unknown status")
            require(urlsplit(source["url"]).scheme == "https" and urlsplit(source["url"]).hostname,
                    label + ": record an HTTPS source URL")
            text(source, "applicability", label)
            checked = date.fromisoformat(source["checked_on"])
            require(checked <= as_of, label + ": source date is later than review date")
            if source["status"] == "current":
                require(source["scope"] == scope, label + ": current source must match the reviewed scope")
                require(files.evidence(source["passage"])["status"] == "current", label + ": source bytes changed")
                if source.get("valid_until"):
                    require(date.fromisoformat(source["valid_until"]) >= as_of, label + ": source is outdated")
        for aid, item in advice.items():
            label = pid + "/" + aid
            text(item, "anchor change rationale tradeoff", label)
            require(item.get("claim_id") in claims or core.nonempty(item.get("section")), label + ": missing claim or section")
            basis = item["basis"]
            require(basis in {"requirement", "exemplar", "reviewer"}, label + ": unknown recommendation basis")
            if basis == "reviewer":
                text(item, "perspective", label)
            else:
                source = sources.get(item.get("source_id"), {})
                expected = "official" if basis == "requirement" else "exemplar"
                require(source.get("kind") == expected and source.get("status") == "current",
                        label + ": recommendation requires a current " + expected + " source for this scope")


def strengthening(data, research, sha256, focus_sha256):
    versioned(data, "research_map_sha256", sha256)
    require(data.get("author_focus_sha256") == focus_sha256, "strengthening plan is stale for the author focus")
    claims = keyed(research["claims"], "claims")
    rows = keyed(data["gaps"], "strengthening items")
    severity = {"blocker": 0, "enhancement": 1, "presentation": 2}
    order = []
    for gid, item in rows.items():
        claim_refs(item["claim_ids"], set(claims), gid)
        evidence = [source for cid in item["claim_ids"] for source in claims[cid]["sources"]]
        related_sources(item["evidence"], evidence, gid)
        text(item, "gap kind decision", gid)
        require(item["kind"] in severity, gid + ": unknown consequence class")
        if "gate" in item:
            require(item["kind"] == "blocker" and item["gate"] in {"claim", "submission"},
                    gid + ": gate applies to blockers and must be claim or submission")
        status = item["status"]
        require(status in {"proposed", "resolved", "revised"}, gid + ": missing item status")
        if status in {"resolved", "revised"}:
            related_sources(item["outcome_evidence"], evidence, gid)
            text(item, "outcome", gid)
        if status == "resolved":
            continue
        check = item["check"]
        text(check, "action input baseline stop positive negative claim_narrowing", gid)
        require(check["positive"] != check["negative"], gid + ": test outcomes must lead to distinct decisions")
        if {"quality_guard", "inconclusive"} & check.keys():
            text(check, "quality_guard inconclusive", gid)
        strength, cost = item["diagnostic_strength"], item["cost_hours"]
        require(type(strength) is int and 1 <= strength <= 3, gid + ": expected diagnostic strength from 1 to 3")
        require(type(cost) in {int, float} and isfinite(cost) and cost >= 0, gid + ": expected nonnegative cost hours")
        order.append((severity[item["kind"]], -strength, cost, gid))
    expected_order = [row[-1] for row in sorted(order)]
    require(data["ranked_ids"] == expected_order,
            "rank open items by consequence, diagnostic strength descending, cost hours, then ID"
            " (expected: " + json.dumps(expected_order) + ")")


PAPER_PLACEMENTS = {"main", "appendix", "hold", "omit"}
IN_PAPER = {"main", "appendix"}



ASSESSMENT_CRITERIA = {"venue", "contribution", "evidence", "narrative", "strengthening"}
ASSESSMENT_LEVELS = ("blocked", "unverified", "conditional", "supported")


def blocker_gates(plan, gaps):
    included = {entry["claim_id"] for entry in plan["placements"] if entry["where"] in IN_PAPER}
    active = set(plan["gap_ids"])
    return {item.get("gate", "claim") for item in gaps
            if item["id"] in active and item["kind"] == "blocker" and set(item["claim_ids"]) & included}


def assess_plan(option, profiles, claims, gaps, comparisons, *, require_comparison=False):
    label = option["id"]
    plan = option["paper_plan"]
    assessment = plan.get("assessment")
    require(isinstance(assessment, dict) and set(assessment) == ASSESSMENT_CRITERIA,
            label + ": assessment criteria must cover venue, contribution, evidence, narrative and strengthening")
    for name, row in assessment.items():
        require(isinstance(row, dict) and row.get("status") in ASSESSMENT_LEVELS,
                label + "/" + name + ": invalid assessment status")
        text(row, "basis" if row["status"] == "supported" else "basis next", label + "/" + name)
    venue = assessment["venue"]
    profile = profiles.get(plan["venue_profile_id"], {})
    official = {row["id"] for row in profile.get("sources", [])
                if row["kind"] == "official" and row["status"] == "current"}
    sources = venue.get("source_ids", [])
    require(isinstance(sources, list) and set(sources) <= official,
            label + ": venue assessment must reference a current official source in its profile")
    require(venue["status"] != "supported" or sources,
            label + ": supported venue fit requires a current official source in its profile")
    contribution = assessment["contribution"]
    if require_comparison or "closest_comparison_id" in contribution:
        comparison_id = contribution.get("closest_comparison_id")
        require(core.nonempty(comparison_id), label + ": include closest_comparison_id for the recorded comparison")
        comparison = comparisons.get(comparison_id)
        require(comparison is not None and comparison["claim_id"] == option["central_claim"],
                label + ": closest comparison must reference the central claim in approved R02")
        if contribution["status"] == "supported":
            require(comparison["access"] == "full_text" and comparison["relation"] != "unresolved",
                    label + ": an unresolved closest comparison cannot support the contribution assessment")
    if assessment["evidence"]["status"] == "supported":
        unresolved = {"open", "unverified", "refuted"}
        require(option["assertion"] != "proposal" and
                all(claims[cid].get("status") not in unresolved for cid in option["claim_ids"]),
                label + ": unverified or proposed claims cannot receive supported evidence")
        require("claim" not in blocker_gates(plan, gaps),
                label + ": an open claim blocker prevents a supported evidence assessment")


def assessment_readiness(plan, gaps):
    statuses = {key: row["status"] for key, row in plan["assessment"].items()}
    gates = blocker_gates(plan, gaps)
    writing = {statuses[key] for key in ("contribution", "evidence", "narrative")}
    if "claim" in gates:
        writing.add("blocked")
    draft = next(level for level in ASSESSMENT_LEVELS if level in writing)
    submission = {draft, statuses["venue"]}
    if "submission" in gates:
        submission.add("blocked")
    return {"criteria": statuses, "draft": draft,
            "submission_fit": next(level for level in ASSESSMENT_LEVELS if level in submission)}

def paper_plans(mainlines, research, venue, strengthening_record, prior=None, *, require_assessment=False):
    """Validate choices already stored in the mainline, venue and strengthening records."""
    options = mainlines["options"]
    if not require_assessment and not any("paper_plan" in option for option in options):
        return
    require(strengthening_record is not None, "paper plans need a strengthening_plan, including an empty gap list when appropriate")
    profiles = keyed(venue["profiles"], "venue profiles") if venue else {}
    claims = keyed(research["claims"], "claims")
    gaps = keyed(strengthening_record["gaps"], "strengthening items")
    comparisons = keyed(prior["comparisons"], "prior-work comparisons") if prior else {}
    assessed = require_assessment or any("assessment" in option.get("paper_plan", {}) for option in options)
    comparison_claims = {row["claim_id"] for row in comparisons.values()} if require_assessment else set()
    ranked = strengthening_record["ranked_ids"]
    option_ids = {option["id"] for option in options}
    applicable_options = {}
    for gid, gap in gaps.items():
        scope = gap.get("option_ids")
        if scope is None:
            applicable_options[gid] = option_ids
        else:
            require(isinstance(scope, list) and scope and all(core.nonempty(item) for item in scope)
                    and len(set(scope)) == len(scope) and set(scope) <= option_ids,
                    gid + ": strengthening option_ids must name distinct manuscript options")
            applicable_options[gid] = set(scope)
    shortlist = None
    for option in options:
        label = option["id"]
        require("paper_plan" in option and "narrative" in option,
                label + ": combine venue, narrative, placements and gaps for every mainline choice")
        plan = option["paper_plan"]
        require(isinstance(plan, dict), label + ": paper_plan must be an object")
        text(plan, "audience_fit", label)
        venue_id = plan["venue_profile_id"]
        require(venue_id is None or venue_id in profiles, label + ": unknown venue profile in approved R03")
        locations = {}
        for item in plan["placements"]:
            claim, where = item["claim_id"], item["where"]
            require(claim in claims and claim not in locations and where in PAPER_PLACEMENTS,
                    label + ": invalid or duplicate claim placement")
            text(item, "reason", label + "/" + claim)
            locations[claim] = where
        if shortlist is None:
            shortlist = set(locations)
        require(shortlist == set(locations), label + ": compare the same shortlisted claims in every option")
        included = {claim for claim, where in locations.items() if where in IN_PAPER}
        relevant = included | {claim for claim, where in locations.items() if where == "hold"}
        require(included == set(option["claim_ids"]) and locations.get(option["central_claim"]) == "main",
                label + ": manuscript claims must match the narrative with the central claim in the main text")
        gap_ids = plan["gap_ids"]
        applicable = [gid for gid in ranked if label in applicable_options[gid]]
        require(isinstance(gap_ids, list) and gap_ids == [gid for gid in applicable if gid in gap_ids],
                label + ": list applicable open strengthening items in their recorded order")
        for gid in gap_ids:
            require(set(gaps[gid]["claim_ids"]) & relevant,
                    label + ": strengthening item is unrelated to included or deferred claims: " + gid)
        blockers = {gid for gid in applicable if gaps[gid]["kind"] == "blocker"
                    and set(gaps[gid]["claim_ids"]) & included}
        require(blockers <= set(gap_ids), label + ": missing blockers for included claims: "
                + ", ".join(sorted(blockers - set(gap_ids))))
        if assessed:
            assess_plan(option, profiles, claims, [gaps[gid] for gid in gap_ids], comparisons,
                        require_comparison=option["central_claim"] in comparison_claims)


def figure_plan(data, research, sha256):
    """Validate optional R05/R06 display-item plan bound to the frozen R02 research map."""
    versioned(data, "research_map_sha256", sha256)
    claims = keyed(research["claims"], "claims")
    items = keyed(data.get("items"), "figure plan items")
    require(items, "record at least one display item or omit the optional figure_plan")
    for fid, item in items.items():
        require(item.get("kind") in {"figure", "table"}, fid + ": kind must be figure or table")
        require(item.get("placement") in {"main", "appendix"}, fid + ": placement must be main or appendix")
        claim_refs(item.get("claim_ids"), set(claims), fid)
        text(item, "message comparison caption_requirements source", fid)


def notation_ledger(data, sha256):
    """Validate optional R05/R06 notation/terminology freeze ledger bound to R02 research map."""
    versioned(data, "research_map_sha256", sha256)
    entries = data.get("entries")
    require(isinstance(entries, list) and entries and all(isinstance(row, dict) for row in entries),
            "notation_ledger needs a nonempty list of entries")
    seen = set()
    for index, row in enumerate(entries, 1):
        label = f"notation[{index}]"
        text(row, "symbol meaning scope first_defined_in", label)
        key = (row["symbol"].strip(), row["scope"].strip())
        require(key not in seen, label + ": duplicate symbol within the same scope: " + row["symbol"])
        seen.add(key)


REVIEW_ROLES = {"editor_triage", "domain_novelty", "method_soundness"}
REVIEW_SEVERITIES = {"fatal", "major", "minor"}


def mock_review(data, research, sha256):
    """Validate optional R03/R08 multi-role adversarial review bound to R02 research map."""
    versioned(data, "research_map_sha256", sha256)
    text(data, "target_context", "mock_review")
    claims = {claim["id"] for claim in research["claims"]}
    roles = data.get("roles")
    require(isinstance(roles, dict) and set(roles) == REVIEW_ROLES,
            "mock_review roles must cover editor_triage, domain_novelty and method_soundness")
    for role_name in sorted(REVIEW_ROLES):
        role_obj = roles[role_name]
        label = "mock_review/" + role_name
        require(isinstance(role_obj, dict), label + ": role entry must be an object")
        text(role_obj, "verdict_summary", label)
        findings = keyed(role_obj.get("findings"), label + " findings")
        require(findings, label + ": record at least one concrete finding")
        for fid, row in findings.items():
            item_label = label + "/" + fid
            require(row.get("severity") in REVIEW_SEVERITIES, item_label + ": severity must be fatal, major or minor")
            text(row, "anchor objection decisive_question", item_label)
            require(row.get("claim_id") in claims or core.nonempty(row.get("section")),
                    item_label + ": anchor finding to an existing claim_id or section")
    questions = data.get("decisive_questions")
    require(isinstance(questions, list) and questions and all(core.nonempty(q) for q in questions),
            "mock_review: decisive_questions needs a nonempty list of actionable questions")


READINESS_CATEGORIES = {"claims_scope", "limitations", "reproducibility_stats",
                        "code_data_availability", "policy_ethics"}
READINESS_ANSWERS = {"yes", "no", "na"}


def readiness_checklist(data, manuscript_sha256):
    """Validate optional R08 pre-submission readiness checklist bound to the delivered manuscript."""
    versioned(data, "manuscript_sha256", manuscript_sha256)
    text(data, "venue_context", "readiness_checklist")
    items = keyed(data.get("items"), "readiness checklist items")
    require(items, "readiness_checklist needs concrete items")
    seen_categories = set()
    counts = {"yes": 0, "no": 0, "na": 0}
    open_ids = []
    for iid, row in items.items():
        label = "readiness_checklist/" + iid
        category = row.get("category")
        require(category in READINESS_CATEGORIES, label + ": unknown readiness category")
        seen_categories.add(category)
        answer = row.get("answer")
        require(answer in READINESS_ANSWERS, label + ": answer must be yes, no or na")
        text(row, "question justification", label)
        if answer == "yes":
            require(core.nonempty(row.get("anchor")), label + ": yes answer requires a manuscript section anchor")
        elif answer == "no":
            open_ids.append(iid)
        counts[answer] += 1
    missing = READINESS_CATEGORIES - seen_categories
    require(not missing, "readiness_checklist missing required categories: " + ", ".join(sorted(missing)))
    return {"counts": counts, "open_items": open_ids}
