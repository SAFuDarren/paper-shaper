"""Target-scoped publication and related-draft records."""

from research_map import keyed, require
from workflow_state import nonempty


MINIMUM_METHOD_STATUS = ("none", "accepted", "published")
STAGE_EVIDENCE = {
    "none": set(),
    "accepted": {"accepted", "published"},
    "published": {"published"},
}


def official_source(profiles, profile_id, source_id, label):
    require(profile_id in profiles, label + ": unknown target venue profile")
    sources = {s["id"]: s for s in profiles[profile_id]["sources"]}
    source = sources.get(source_id, {})
    require(source.get("kind") == "official", label + ": target rule requires an official source")
    return source


def method_rules(record, profiles, targets):
    """Resolve minimum method stages against checked official sources."""
    legacy = record.get("method_first_required")
    require(legacy is None or type(legacy) is bool, "method_first_required must be boolean or null")
    scoped = record.get("method_publication_rules", {})
    require(isinstance(scoped, dict) and set(scoped) <= set(profiles), "unknown method policy venue profile")
    choices = {}
    if legacy is not None and len(targets) == 1:
        choices[next(iter(targets))] = ("published" if legacy else "none", True)
    for pid, rule in scoped.items():
        require(isinstance(rule, dict), pid + ": method policy needs an object")
        required = rule.get("required")
        require(required is None or type(required) is bool, pid + ": required must be a boolean")
        minimum = rule.get("minimum_status")
        if required is not None:
            from_bool = "published" if required else "none"
            require(minimum in (None, from_bool), pid + ": conflicting method publication rules")
        else:
            from_bool = None
        effective = minimum if minimum is not None else from_bool
        require(effective in MINIMUM_METHOD_STATUS, pid + ": record the minimum method publication stage")
        require(nonempty(rule.get("basis")), pid + ": record the applicable method publication provision")
        source = official_source(profiles, pid, rule.get("source_id"), pid + " method policy")
        choices[pid] = (effective, minimum is None) if source["status"] == "current" else (None, False)
    return choices


def method_check(did, method, policy, denied, pending):
    if method.get("validation") != "confirmed":
        pending.append(did + ": method validation")
    minimum, legacy = policy
    if minimum is None:
        pending.append(did + ": venue method publication rule")
        return
    if minimum == "none":
        return
    if method["status"] not in STAGE_EVIDENCE[minimum]:
        denied.append(did + (": cited method still unpublished" if minimum == "published"
                              else ": cited method lacks formal acceptance"))
    elif not legacy:
        stage = method.get("status_evidence") or {}
        require(isinstance(stage, dict), did + ": method stage evidence must be an object")
        if (not nonempty(method.get("version_id")) or stage.get("version_id") != method["version_id"]
                or not nonempty(stage.get("reference"))):
            pending.append(did + ": verify method manuscript stage and version")


def check_distribution(record, drafts, profiles, denied, pending):
    """Validate optional preparation records for a pre-inquiry or other target action."""
    rows = keyed(record.get("distribution_review", []), "distribution reviews")
    result = []
    for rid, row in rows.items():
        draft_id, intent = row.get("manuscript_id"), row.get("action")
        require(draft_id in drafts, rid + ": unknown manuscript")
        require(intent in {"pre_inquiry", "preprint", "formal_submission"}, rid + ": unknown distribution action")
        pid = drafts[draft_id].get("venue_profile_id")
        source = official_source(profiles, pid, row.get("source_id"), rid)
        allowed = row.get("status")
        require(allowed in {"allowed", "prohibited", "unknown"}, rid + ": invalid distribution decision")
        require(nonempty(row.get("basis")), rid + ": identify the policy provision")
        if allowed == "prohibited" and source["status"] == "current":
            denied.append(rid + ": distribution prohibited as recorded")
        elif allowed == "unknown" or source["status"] != "current":
            pending.append(rid + ": distribution policy")
        if intent == "pre_inquiry":
            require(nonempty(row.get("scope")), rid + ": record what the proposed inquiry would include")
            parallel = row.get("parallel_allowed")
            require(type(parallel) is bool or parallel is None, rid + ": invalid parallel inquiry decision")
            if row.get("parallel_intended") is True and parallel is not True:
                (denied if parallel is False else pending).append(rid + ": parallel pre-inquiry")
        if row.get("preprint_disclosure_required") is True and not nonempty(row.get("disclosure_location")):
            pending.append(rid + ": locate preprint disclosure in the proposed document")
        result.append({"id": rid, "manuscript_id": draft_id, "venue_profile_id": pid, "action": intent,
                       "status": allowed if source["status"] == "current" else "unknown"})
    return result


def check_related_reviews(record, drafts, profiles, pending):
    """Keep any required disclosure copy and novelty assessment tied to both manuscript versions."""
    rows = keyed(record.get("related_reviews", []), "related-manuscript reviews")
    result = []
    for rid, row in rows.items():
        target, related = row.get("target"), row.get("related")
        require(target in drafts and related in drafts and target != related, rid + ": identify two manuscripts")
        target_ref = drafts[target]
        source = official_source(profiles, target_ref.get("venue_profile_id"), row.get("source_id"), rid)
        require(nonempty(row.get("basis")), rid + ": identify the applicable disclosure provision")
        requested = row.get("attach_required")
        require(requested is None or type(requested) is bool, rid + ": invalid related draft requirement")
        if source["status"] != "current" or requested is None:
            pending.append(rid + ": confirm related submission provision")
        if requested is True:
            version = drafts[related].get("version_id")
            if not nonempty(version) or row.get("attachment_version_id") != version:
                pending.append(rid + ": identify the exact related draft to disclose")
        if not nonempty(row.get("disclosure_location")):
            pending.append(rid + ": locate related-manuscript disclosure")
        novelty = row.get("method_novelty")
        if novelty is not None:
            require(isinstance(novelty, dict) and novelty.get("recommendation") in
                    {"separate", "consolidate", "add_evidence", "unknown"}, rid + ": invalid novelty recommendation")
            if not all(nonempty(novelty.get(name)) for name in ("exposed_method_details", "remaining_contribution",
                                                               "evidence_reference")):
                pending.append(rid + ": compare disclosed method details and remaining contribution")
            if novelty["recommendation"] == "unknown":
                pending.append(rid + ": method novelty judgment")
        result.append({"id": rid, "target": target, "related": related,
                       "attachment_version_id": row.get("attachment_version_id"),
                       "novelty_recommendation": novelty["recommendation"] if novelty else None})
    return result


def check_cover_letters(record, drafts, profiles, denied, pending):
    """Check recorded letter target, draft and source only when a letter has been reviewed."""
    result = []
    for lid, letter in keyed(record.get("cover_letter_reviews", []), "cover-letter reviews").items():
        did = letter.get("manuscript_id")
        require(did in drafts, lid + ": unknown manuscript")
        draft = drafts[did]
        pid = draft.get("venue_profile_id")
        profile = profiles.get(pid)
        named = letter.get("named_venue")
        if not profile or not nonempty(named):
            pending.append(lid + ": identify the exact journal named in the letter and target profile")
        elif named.strip().casefold() != profile["scope"]["venue"].strip().casefold():
            denied.append(lid + ": letter names a different journal")
        expected = draft.get("version_id")
        reviewed = letter.get("manuscript_version_id")
        if not nonempty(expected) or not nonempty(reviewed):
            pending.append(lid + ": identify the manuscript version reviewed with the letter")
        elif reviewed != expected:
            denied.append(lid + ": cover-letter review is for a different manuscript version")
        sid = letter.get("source_id")
        if not profile or not nonempty(sid) or official_source(profiles, pid, sid, lid)["status"] != "current":
            pending.append(lid + ": check current target instructions")
        if not nonempty(letter.get("letter_reference")) or not nonempty(letter.get("basis")):
            pending.append(lid + ": identify the letter version and recorded check")
        result.append({"id": lid, "manuscript_id": did, "venue_profile_id": pid,
                       "manuscript_version_id": reviewed})
    return result
