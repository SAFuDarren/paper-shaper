"""Validate optional evidence-linked planning records in their workflow stages."""

from datetime import date
import json
from math import isfinite
from urllib.parse import urlsplit

import workflow_state as core
from manuscript_audit import Files, quoted_paragraph
from research_map import keyed, require
import venue_conventions
import claim_integrity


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


VENUE_SOURCE_KINDS = ("official", "exemplar")
VENUE_SCOPE_FIELDS = ("venue", "year", "track", "submission_type")


def venue_sources(profile, pid, as_of, *, files=None):
    scope = profile["scope"]
    require(set(scope) == set(VENUE_SCOPE_FIELDS), pid + ": venue scope fields differ")
    text(scope, "venue year track submission_type", pid)
    sources = keyed(profile["sources"], pid + " venue sources")
    for sid, source in sources.items():
        label = pid + "/" + sid
        require(source["kind"] in VENUE_SOURCE_KINDS, label + ": unknown source kind")
        require(source["status"] in {"current", "outdated", "unavailable", "conflicting"}, label + ": unknown status")
        require(urlsplit(source["url"]).scheme == "https" and urlsplit(source["url"]).hostname,
                label + ": record an HTTPS source URL")
        text(source, "applicability", label)
        checked = date.fromisoformat(source["checked_on"])
        require(checked <= as_of, label + ": source date is later than review date")
        if source["status"] == "current":
            require(source["scope"] == scope, label + ": current source must match the reviewed scope")
            if files is not None:
                require(files.evidence(source["passage"])["status"] == "current",
                        label + ": source bytes changed")
            if source.get("valid_until"):
                require(date.fromisoformat(source["valid_until"]) >= as_of, label + ": source is outdated")
        if source.get("sets") is not None:
            require(source["kind"] == "official" and source["status"] == "current",
                    label + ": only a current official source can set a venue convention")
            venue_conventions.check_values(source["sets"], label + "/sets")
    return sources


def scoped_venue_evidence(data=None):
    """Summarize recorded sources per venue, with the same scope and date checks as R03."""
    result = {"required_source_kinds": list(VENUE_SOURCE_KINDS), "profiles": []}
    if data is None:
        scope = dict.fromkeys(VENUE_SCOPE_FIELDS)
        result["template"] = {
            "version": "1", "as_of": None, "profiles": [{
                "id": None, "scope": scope,
                "sources": [{"id": kind, "kind": kind, "status": "unavailable", "scope": scope,
                             "url": None, "checked_on": None, "applicability": None}
                            for kind in VENUE_SOURCE_KINDS],
            }],
        }
        return result
    require(data["version"] == "1", "unsupported scoped venue evidence version")
    as_of = date.fromisoformat(data["as_of"])
    for pid, profile in keyed(data["profiles"], "venue profiles").items():
        sources = venue_sources(profile, pid, as_of)
        available = {source["kind"] for source in sources.values() if source["status"] == "current"}
        missing = [kind for kind in VENUE_SOURCE_KINDS if kind not in available]
        conflicts = [sid for sid, source in sources.items() if source["status"] == "conflicting"]
        result["profiles"].append({"id": pid, "scope": profile["scope"],
                                   "status": "provisional" if missing or conflicts else "documented",
                                   "missing_source_kinds": missing, "conflicting_source_ids": conflicts})
    return result


def venue_review(data, versions, research, files):
    require(data.get("version") == "1" and data.get("reviewed_artifacts") == versions,
            "venue review must bind the approved goal, current requirements and exemplars")
    as_of = date.fromisoformat(data["as_of"])
    profiles = keyed(data["profiles"], "venue profiles")
    claims = {claim["id"] for claim in research["claims"]}
    require(data["selected_profile"] in profiles, "select an existing target profile for consideration")
    for pid, profile in profiles.items():
        sources = venue_sources(profile, pid, as_of, files=files)
        advice = keyed(profile["recommendations"], pid + " recommendations")
        require(advice, pid + ": each profile needs actionable recommendations")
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


def strengthening(data, research, sha256, focus_sha256, *, craft_contract=None):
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
    claim_integrity.components(data, claims, craft_contract)


PAPER_PLACEMENTS = {"main", "appendix", "hold", "omit", "reserve", "next_paper"}
IN_PAPER = {"main", "appendix"}

EXEMPLAR_ACCESS = {"full_text", "abstract", "inaccessible"}
WHITEBOARD_MAX_RESULTS = 4
WHITEBOARD_MAX_DISPLAYS = 4
ATTENTION_ROLES = {"central", "load_bearing", "defensive", "side"}
DISPLAY_ROLES = {"figure", "table", "overview_table", "theorem"}
DISPLAY_SIZES = {"full", "column"}
CLAIM_ROLES = {"central", "supporting", "side"}
CARRIERS = {"figure", "table", "prose"}
MAIN_TABLE_MAX_ROWS = 8
MAIN_TABLE_MAX_COLS = 6
PROSE_NUMERIC_LIMIT = 4
COMPRESSION_TARGETS = {"l0", "lead_sentence", "display", "theorem_consolidation", "central_concept"}
REOPEN_STAGES = {"R01", "R02", "R03", "R04", "R05", "R06"}
PREFERENCE_CATEGORIES = {"wording", "terminology", "tone", "format", "banned_phrase"}


def _sentence_count(value):
    stripped = value.strip()
    if not stripped:
        return 0
    import re
    protected = re.sub(r"\b(?:Fig|Tab|Sec|Eq|Ref|vs|etc|al|e\.g|i\.e)\.", "ABBR", stripped, flags=re.I)
    parts = [p.strip() for p in re.split(r"(?:[.!?]+(?:\s+|$)|[。！？]+)", protected) if p.strip()]
    return len(parts)


def exemplar_ladder(data, sha256):
    """Validate optional R03 exemplar_ladder records bound to the frozen R02 research map."""
    versioned(data, "research_map_sha256", sha256)
    rows = keyed(data.get("exemplars"), "exemplar_ladder exemplars")
    require(rows, "exemplar_ladder needs at least one exemplar entry")
    for eid, row in rows.items():
        text(row, "identity source_version", eid)
        access = row.get("access")
        require(access in EXEMPLAR_ACCESS, eid + ": access must be full_text, abstract, or inaccessible")
        whole_fields = ("lead_sentences", "carrier_division", "restraint_counts", "skim_path", "practices_to_borrow")
        if row.get("observations") is not None:
            venue_conventions.check_values(row["observations"], eid + "/observations")
        if access != "full_text":
            for field in whole_fields:
                val = row.get(field)
                require(not val, eid + ": full_text access is required for whole-paper conclusions (" + field + ")")
            continue
        text(row, "l0", eid)
        displays = row.get("displays")
        require(isinstance(displays, list) and displays, eid + ": full_text exemplar needs displays")
        leads = row.get("lead_sentences")
        require(isinstance(leads, list) and leads, eid + ": full_text exemplar needs lead_sentences")
        for idx, item in enumerate(leads, 1):
            require(isinstance(item, dict), f"{eid}/lead_sentences[{idx}]: must be an object")
            text(item, "section function text", f"{eid}/lead_sentences[{idx}]")
        division = row.get("carrier_division")
        require(isinstance(division, dict) and all(core.nonempty(division.get(k)) for k in ("figures", "tables", "prose")),
                eid + ": carrier_division must describe figures, tables, and prose")
        restraint = row.get("restraint_counts")
        require(isinstance(restraint, dict) and restraint, eid + ": restraint_counts must be a non-empty object")
        skim = row.get("skim_path")
        require(isinstance(skim, list) and skim and all(core.nonempty(s) for s in skim),
                eid + ": skim_path must be a non-empty list of text steps")
        practices = row.get("practices_to_borrow")
        require(isinstance(practices, list), eid + ": practices_to_borrow must be a list")
        for idx, p in enumerate(practices, 1):
            require(isinstance(p, dict), f"{eid}/practices[{idx}]: must be an object")
            text(p, "practice scope", f"{eid}/practices[{idx}]")


def option_ladder(option, claims, locations=None):
    """Validate optional R04 L0, central_concept, exported_results, and drawer honesty."""
    label = option.get("id", "option")
    if option.get("l0") is not None:
        l0 = option["l0"]
        require(core.nonempty(l0), label + ": l0 must be a non-empty single claim sentence")
        require(_sentence_count(l0) == 1, label + ": l0 must be a single sentence")
    if option.get("central_concept") is not None:
        require(core.nonempty(option["central_concept"]), label + ": central_concept must be a non-empty string")
    if option.get("exported_results") is not None:
        exported = keyed(option["exported_results"], label + " exported_results")
        require(exported, label + ": exported_results must be non-empty when supplied")
        require(len(exported) <= WHITEBOARD_MAX_RESULTS,
                f"{label}: exported_results exceeds consolidation bound of {WHITEBOARD_MAX_RESULTS}")
        option_claims = set(option.get("claim_ids", []))
        for rid, entry in exported.items():
            rlabel = f"{label}/{rid}"
            text(entry, "name statement established_in", rlabel)
            cid = entry.get("claim_id")
            require(cid in claims and (not option_claims or cid in option_claims),
                    rlabel + ": exported result claim_id must belong to this option")
            premises = entry.get("premises")
            require(isinstance(premises, list) and premises,
                    rlabel + ": exported result must state its inline premises")
            for idx, prem in enumerate(premises, 1):
                plabel = f"{rlabel}/premise[{idx}]"
                require(isinstance(prem, dict), plabel + ": must be an object")
                text(prem, "text where", plabel)
                require(prem["where"] == "main",
                        plabel + ": exported result premises must live in main text, not " + str(prem["where"]))
                if prem.get("claim_id") and locations is not None:
                    require(locations.get(prem["claim_id"]) == "main",
                            plabel + ": premise claim is placed outside main text")



ASSESSMENT_CRITERIA = {"venue", "contribution", "evidence", "narrative", "strengthening"}
ASSESSMENT_LEVELS = ("blocked", "unverified", "conditional", "supported")


def blocker_gates(plan, gaps):
    included = {entry["claim_id"] for entry in plan["placements"] if entry["where"] in IN_PAPER}
    active = set(plan["gap_ids"])
    return {item.get("gate", "claim") for item in gaps
            if item["id"] in active and item["kind"] == "blocker" and set(item["claim_ids"]) & included}


def check_assessment(assessment, label):
    require(isinstance(assessment, dict) and set(assessment) == ASSESSMENT_CRITERIA,
            label + ": assessment criteria must cover venue, contribution, evidence, narrative and strengthening")
    for name, row in assessment.items():
        require(isinstance(row, dict) and row.get("status") in ASSESSMENT_LEVELS,
                label + "/" + name + ": invalid assessment status")
        text(row, "basis" if row["status"] == "supported" else "basis next", label + "/" + name)


def assess_plan(option, profiles, claims, gaps, comparisons, *, require_comparison=False):
    label = option["id"]
    plan = option["paper_plan"]
    assessment = plan.get("assessment")
    check_assessment(assessment, label)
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
            if item.get("validity_essential") is True:
                require(where == "main",
                        label + "/" + claim + ": cannot move validity-essential premise out of main text")
            locations[claim] = where
        if shortlist is None:
            shortlist = set(locations)
        require(shortlist == set(locations), label + ": compare the same shortlisted claims in every option")
        included = {claim for claim, where in locations.items() if where in IN_PAPER}
        relevant = included | {claim for claim, where in locations.items() if where in {"hold", "reserve"}}
        require(included == set(option["claim_ids"]) and locations.get(option["central_claim"]) == "main",
                label + ": manuscript claims must match the narrative with the central claim in the main text")
        option_ladder(option, claims, locations)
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


def _validate_table_spec(spec, fid):
    require(isinstance(spec, dict), fid + ": table_spec must be an object")
    placement = spec.get("placement", "main")
    require(placement in {"main", "appendix"}, fid + ": table_spec placement must be main or appendix")
    cols = spec.get("columns")
    rows = spec.get("rows")
    require(isinstance(cols, list) and cols, fid + ": table_spec needs non-empty columns")
    require(isinstance(rows, list) and rows, fid + ": table_spec needs non-empty rows")
    if placement == "main":
        require(len(rows) <= MAIN_TABLE_MAX_ROWS and len(cols) <= MAIN_TABLE_MAX_COLS,
                f"{fid}: main-text table_spec exceeds {MAIN_TABLE_MAX_ROWS}x{MAIN_TABLE_MAX_COLS} limit")
    col_ids = set()
    for idx, col in enumerate(cols, 1):
        clabel = f"{fid}/table_spec/col[{idx}]"
        require(isinstance(col, dict), clabel + ": must be an object")
        text(col, "id header", clabel)
        require(col["id"] not in col_ids, clabel + ": duplicate column id")
        col_ids.add(col["id"])
        if "decimals" in col and col["decimals"] is not None:
            require(type(col["decimals"]) is int and col["decimals"] >= 0, clabel + ": decimals must be nonnegative int")
    if "decimals" in spec and spec["decimals"] is not None:
        require(type(spec["decimals"]) is int and spec["decimals"] >= 0, fid + ": decimals must be nonnegative int")
    text(spec, "highlight_rule", fid + "/table_spec")
    for idx, row in enumerate(rows, 1):
        rlabel = f"{fid}/table_spec/row[{idx}]"
        require(isinstance(row, dict), rlabel + ": must be an object")
        text(row, "id label", rlabel)
        cells = row.get("cells")
        require(isinstance(cells, list) and cells, rlabel + ": cells must be non-empty")
        for cidx, cell in enumerate(cells, 1):
            celabel = f"{rlabel}/cell[{cidx}]"
            require(isinstance(cell, dict), celabel + ": must be an object")
            require(cell.get("column_id") in col_ids, celabel + ": unknown column_id")
            require("value" in cell and cell["value"] is not None, celabel + ": missing value")
            text(cell, "source_path", celabel)


def figure_plan(data, research, sha256, *, notation=None, central_claim=None):
    """Validate optional R05/R06 display-item plan bound to the frozen R02 research map."""
    versioned(data, "research_map_sha256", sha256)
    claims = keyed(research["claims"], "claims")
    items = keyed(data.get("items"), "figure plan items")
    require(items, "record at least one display item or omit the optional figure_plan")
    known_symbols = None
    if notation is not None:
        known_symbols = {e["symbol"].strip() for e in notation.get("entries", []) if isinstance(e, dict) and e.get("symbol")}
    for fid, item in items.items():
        require(item.get("kind") in {"figure", "table"}, fid + ": kind must be figure or table")
        require(item.get("placement") in {"main", "appendix"}, fid + ": placement must be main or appendix")
        claim_refs(item.get("claim_ids"), set(claims), fid)
        text(item, "message comparison caption_requirements source", fid)
        if "role" in item and item["role"] is not None:
            require(item["role"] in DISPLAY_ROLES, fid + ": unknown display role")
        if "style_key" in item and item["style_key"] is not None:
            require(core.nonempty(item["style_key"]), fid + ": style_key must be non-empty")
        if "claim_role" in item and item["claim_role"] is not None:
            require(item["claim_role"] in CLAIM_ROLES, fid + ": unknown claim_role")
        if "size" in item and item["size"] is not None:
            require(item["size"] in DISPLAY_SIZES, fid + ": size must be full or column")
            if item["size"] == "full":
                crole = item.get("claim_role")
                is_central = (crole == "central") or (
                    crole is None and central_claim is not None and central_claim in item["claim_ids"]
                )
                if crole == "side" or (crole != "central" and central_claim is not None and not is_central):
                    require(False, fid + ": only displays carrying the central claim may be full width")
        if "panels" in item and item["panels"] is not None:
            panels = item["panels"]
            require(isinstance(panels, list) and panels, fid + ": panels must be a non-empty list")
            for idx, panel in enumerate(panels, 1):
                plabel = f"{fid}/panel[{idx}]"
                require(isinstance(panel, dict), plabel + ": must be an object")
                text(panel, "id fixed varies", plabel)
        if "axes" in item and item["axes"] is not None:
            axes = item["axes"]
            require(isinstance(axes, list) and axes, fid + ": axes must be a non-empty list")
            for idx, axis in enumerate(axes, 1):
                alabel = f"{fid}/axis[{idx}]"
                require(isinstance(axis, dict), alabel + ": must be an object")
                text(axis, "label quantity unit", alabel)
                sym = axis.get("notation_symbol")
                if sym is not None:
                    require(core.nonempty(sym), alabel + ": notation_symbol must be non-empty")
                    require(known_symbols is not None and sym.strip() in known_symbols,
                            alabel + ": unknown notation_symbol not found in notation_ledger: " + str(sym))
        if item.get("role") == "overview_table" and "table_spec" in item:
            _validate_table_spec(item["table_spec"], fid)
        elif "table_spec" in item and item["table_spec"] is not None:
            _validate_table_spec(item["table_spec"], fid)
    claim_integrity.plan_integrity(data, claims, "figure_plan")


def whiteboard(data, sha256=None):
    """Validate optional R05 whiteboard version (at most 4 main results and 4 displays)."""
    require(isinstance(data, dict), "whiteboard must be an object")
    if sha256 is not None:
        versioned(data, "research_map_sha256", sha256)
    text(data, "l0 central_concept", "whiteboard")
    results = data.get("main_results")
    displays = data.get("displays")
    require(isinstance(results, list) and 1 <= len(results) <= WHITEBOARD_MAX_RESULTS,
            f"whiteboard must list 1 to {WHITEBOARD_MAX_RESULTS} main_results")
    require(all(core.nonempty(r) or (isinstance(r, dict) and core.nonempty(r.get("statement"))) for r in results),
            "whiteboard main_results entries must be non-empty")
    require(isinstance(displays, list) and len(displays) <= WHITEBOARD_MAX_DISPLAYS,
            f"whiteboard exceeds limit of {WHITEBOARD_MAX_DISPLAYS} displays")
    require(all(core.nonempty(d) or (isinstance(d, dict) and core.nonempty(d.get("id"))) for d in displays),
            "whiteboard display entries must be non-empty")


def attention_budget(data, sha256=None, unit_ids=None):
    """Validate optional R05 attention budget derived from claim roles and venue page limit."""
    require(isinstance(data, dict), "attention_budget must be an object")
    if sha256 is not None:
        versioned(data, "research_map_sha256", sha256)
    page_limit = data.get("page_limit")
    require(type(page_limit) in {int, float} and isfinite(page_limit) and page_limit > 0,
            "attention_budget needs a positive page_limit")
    units = data.get("units")
    require(isinstance(units, list) and units, "attention_budget needs a non-empty units list")
    seen = set()
    total_share = 0.0
    central_shares = []
    minor_units = []
    for idx, row in enumerate(units, 1):
        label = f"attention_budget[{idx}]"
        require(isinstance(row, dict), label + ": must be an object")
        uid = row.get("unit_id")
        require(core.nonempty(uid) and uid not in seen, label + ": unique non-empty unit_id required")
        if unit_ids is not None:
            require(uid in unit_ids, label + ": unknown unit_id " + str(uid))
        seen.add(uid)
        role = row.get("role")
        require(role in ATTENTION_ROLES, label + ": role must be central, load_bearing, defensive, or side")
        share = row.get("share")
        require(type(share) in {int, float} and isfinite(share) and 0 < share <= 1.0,
                label + ": share must be in (0, 1]")
        total_share += float(share)
        if role == "central":
            central_shares.append(float(share))
        elif role in {"side", "defensive"}:
            minor_units.append((uid, role, float(share)))
    require(total_share <= 1.05, f"attention_budget total share {total_share:.2f} exceeds 1.0")
    if central_shares:
        min_central = min(central_shares)
        for uid, role, share in minor_units:
            require(share <= min_central,
                    f"attention_budget: {role} unit '{uid}' share ({share:.2f}) exceeds central unit share ({min_central:.2f})")


def section_plan(data, sha256, research=None):
    """Validate optional R06 structured section_plan JSON with ordered blocks and carrier rules."""
    versioned(data, "research_map_sha256", sha256)
    text(data, "unit_id section_message", "section_plan")
    blocks = keyed(data.get("blocks"), "section_plan blocks")
    require(blocks, "section_plan needs at least one block")
    valid_claims = {c["id"] for c in research["claims"]} if research else None
    for bid, block in blocks.items():
        label = "section_plan/" + bid
        text(block, "function lead_sentence", label)
        support = block.get("support")
        require(isinstance(support, list) and 1 <= len(support) <= 4 and all(core.nonempty(s) for s in support),
                label + ": support must contain 1 to 4 non-empty items")
        ev_refs = block.get("evidence_refs")
        require(isinstance(ev_refs, list), label + ": evidence_refs must be a list")
        prose_numeric_total = 0
        for idx, ref in enumerate(ev_refs, 1):
            rlabel = f"{label}/evidence_refs[{idx}]"
            require(isinstance(ref, dict), rlabel + ": must be an object")
            carrier = ref.get("carrier")
            require(carrier in CARRIERS, rlabel + ": carrier must be figure, table, or prose")
            text(ref, "ref", rlabel)
            if valid_claims is not None and ref.get("claim_id") is not None:
                require(ref["claim_id"] in valid_claims, rlabel + ": unknown claim_id")
            nitems = ref.get("numeric_items", 0)
            require(type(nitems) is int and nitems >= 0, rlabel + ": numeric_items must be nonnegative int")
            if carrier == "prose":
                prose_numeric_total += nitems
        require(prose_numeric_total < PROSE_NUMERIC_LIMIT,
                f"{label}: routes {prose_numeric_total} numeric items to prose (limit < {PROSE_NUMERIC_LIMIT}); use a table carrier")
        drefs = block.get("display_refs", [])
        require(isinstance(drefs, list) and all(core.nonempty(d) for d in drefs),
                label + ": display_refs must be a list of display IDs")
        require(isinstance(block.get("opens_question"), str), label + ": opens_question must be a string")
        budget = block.get("length_budget")
        require(type(budget) in {int, float} and isfinite(budget) and budget > 0,
                label + ": length_budget must be a positive number")
    if valid_claims is not None:
        claim_integrity.theorem_support(data.get("theorem_support"), valid_claims, "section_plan")


def term_entries(terms, label_prefix="terms"):
    """Validate prose term entries with plain_definition, first_defined_in, avoid_synonyms, and internal."""
    require(isinstance(terms, list), label_prefix + ": must be a list")
    seen = set()
    for idx, row in enumerate(terms, 1):
        label = f"{label_prefix}[{idx}]"
        require(isinstance(row, dict), label + ": must be an object")
        text(row, "term plain_definition first_defined_in", label)
        key = row["term"].strip().lower()
        require(key not in seen, label + ": duplicate term: " + row["term"])
        seen.add(key)
        avoid = row.get("avoid_synonyms", [])
        require(isinstance(avoid, list) and all(core.nonempty(a) for a in avoid),
                label + ": avoid_synonyms must be a list of non-empty strings")
        if "internal" in row:
            require(isinstance(row["internal"], bool), label + ": internal must be a boolean")


def term_ledger(data, sha256=None):
    """Validate optional standalone prose term ledger."""
    require(isinstance(data, dict), "term_ledger must be an object")
    if sha256 is not None:
        versioned(data, "research_map_sha256", sha256)
    terms = data.get("terms")
    require(isinstance(terms, list) and terms, "term_ledger needs a non-empty terms list")
    term_entries(terms, "term_ledger")
    internal_patterns = data.get("internal_patterns", [])
    require(isinstance(internal_patterns, list) and all(core.nonempty(p) for p in internal_patterns),
            "term_ledger: internal_patterns must be a list of non-empty strings")


def compression_failures(data, sha256):
    """Validate optional R04-R07 compression_failures record."""
    versioned(data, "research_map_sha256", sha256)
    rows = keyed(data.get("failures"), "compression_failures")
    require(rows, "compression_failures needs at least one recorded failure")
    for fid, row in rows.items():
        require(row.get("target") in COMPRESSION_TARGETS,
                fid + ": target must be one of " + ", ".join(sorted(COMPRESSION_TARGETS)))
        text(row, "suspected_cause", fid)
        require(row.get("reopen_stage") in REOPEN_STAGES,
                fid + ": reopen_stage must be one of R01..R06")


def author_preferences(data):
    """Validate project-level author_preferences record."""
    require(isinstance(data, dict) and data.get("version") == "1",
            "author_preferences needs version 1")
    rows = keyed(data.get("rules"), "author_preferences rules")
    require(rows, "author_preferences needs at least one rule")
    for rid, row in rows.items():
        require(row.get("category") in PREFERENCE_CATEGORIES,
                rid + ": category must be wording, terminology, tone, format, or banned_phrase")
        text(row, "rule message_ref", rid)
        for opt in ("pattern", "prefer"):
            if opt in row and row[opt] is not None:
                require(core.nonempty(row[opt]), rid + ": " + opt + " must be non-empty")
        if "avoid" in row and row["avoid"] is not None:
            require(isinstance(row["avoid"], list) and all(core.nonempty(x) for x in row["avoid"]),
                    rid + ": avoid must be a list of non-empty strings")
        if "confirmed" in row:
            require(isinstance(row["confirmed"], bool), rid + ": confirmed must be boolean")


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
    if "terms" in data and data["terms"] is not None:
        term_entries(data["terms"], "notation_ledger.terms")
    if "internal_patterns" in data and data["internal_patterns"] is not None:
        pats = data["internal_patterns"]
        require(isinstance(pats, list) and all(core.nonempty(p) for p in pats),
                "notation_ledger: internal_patterns must be a list of non-empty strings")


REVIEW_ROLES = {"editor_triage", "domain_novelty", "method_soundness"}
REVIEW_SEVERITIES = {"fatal", "major", "minor"}


def mock_review(data, research, sha256, *, require_red_team=False):
    """Validate optional R03/R08 multi-role adversarial review bound to R02 research map."""
    versioned(data, "research_map_sha256", sha256)
    text(data, "target_context", "mock_review")
    claims = {claim["id"] for claim in research["claims"]}
    roles = data.get("roles")
    require(isinstance(roles, dict) and set(roles) - {"red_team"} == REVIEW_ROLES,
            "mock_review roles must cover editor_triage, domain_novelty and method_soundness (red_team is optional)")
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
    claim_integrity.red_team(roles.get("red_team"), research, require_red_team)
    questions = data.get("decisive_questions")
    require(isinstance(questions, list) and questions and all(core.nonempty(q) for q in questions),
            "mock_review: decisive_questions needs a nonempty list of actionable questions")


READINESS_CATEGORIES = {"claims_scope", "limitations", "reproducibility_stats",
                        "code_data_availability", "policy_ethics"}
OPTIONAL_READINESS_CATEGORIES = {"readability", "author_voice"}
ACCEPTED_READINESS_CATEGORIES = READINESS_CATEGORIES | OPTIONAL_READINESS_CATEGORIES
READINESS_ANSWERS = {"yes", "no", "na", "unknown", "partial"}


def readiness_checklist(data, manuscript_sha256, *, manuscript=None):
    """Validate optional R08 pre-submission readiness checklist bound to the delivered manuscript."""
    versioned(data, "manuscript_sha256", manuscript_sha256)
    text(data, "venue_context", "readiness_checklist")
    items = keyed(data.get("items"), "readiness checklist items")
    require(items, "readiness_checklist needs concrete items")
    seen_categories = set()
    counts = {"yes": 0, "no": 0, "na": 0}
    open_ids, located = [], []
    lines = None
    for iid, row in items.items():
        label = "readiness_checklist/" + iid
        category = row.get("category")
        require(category in ACCEPTED_READINESS_CATEGORIES, label + ": unknown readiness category")
        seen_categories.add(category)
        answer = row.get("answer")
        require(answer in READINESS_ANSWERS, label + ": answer must be yes, partial, no, unknown or na")
        text(row, "question justification", label)
        anchor = row.get("anchor")
        if isinstance(anchor, dict):
            if lines is None:
                require(manuscript is not None, label + ": a quote needs the delivered manuscript")
                source = manuscript if isinstance(manuscript, str) else manuscript.read_text(encoding="utf-8-sig")
                lines = source.splitlines()
            quoted_paragraph(lines, anchor.get("quote"))
            located.append(iid)
        elif answer in {"yes", "partial"}:
            require(core.nonempty(anchor), label + ": yes or partial requires a manuscript section anchor")
        if answer in {"no", "unknown", "partial"}:
            open_ids.append(iid)
        counts[answer] = counts.get(answer, 0) + 1
    missing = READINESS_CATEGORIES - seen_categories
    require(not missing, "readiness_checklist missing required categories: " + ", ".join(sorted(missing)))
    result = {"counts": counts, "open_items": open_ids}
    if located:
        result["located"] = located
    return result
