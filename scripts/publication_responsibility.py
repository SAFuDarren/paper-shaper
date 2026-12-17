"""Validate evidence references for responsibility and disclosure without reading private material."""

from datetime import date
import re

from research_map import keyed, require
from workflow_state import nonempty

AUTHORSHIP_CRITERIA = {"contribution", "writing", "approval", "accountability"}
MODEL_ID = re.compile(
    r"\b(?:(?:generative|artificial)[ _-]+(?:ai|model)|"
    r"llm|chatgpt(?:[- ]\w+)?|gpt[- ]?\d[\w.-]*|claude[- ](?:sonnet|opus|haiku|\d)[\w.-]*|"
    r"gemini[- ](?:pro|flash|\d)[\w.-]*)\b|生成式(?:模型|工具)|大语言模型", re.I)


def basis(row, keys):
    return all(nonempty(row.get(name)) for name in keys)


def authors(record, pending, denied, current_policy):
    start = len(pending) + len(denied)
    people = keyed(record.get("authors", []), "authors")
    if not people:
        pending.append("author_records")
    for aid, person in people.items():
        roles = person.get("roles", [])
        require(isinstance(roles, list) and roles and all(nonempty(role) for role in roles),
                aid + ": specify contribution roles")
        require(nonempty(person.get("accountability")), aid + ": specify author responsibility")
        kind = person.get("entity_type")
        require(kind in (None, "human", "organization", "model", "tool"), aid + ": unknown author entity type")
        description = " ".join(str(person.get(name, "")) for name in ("id", "name"))
        if kind in {"model", "tool"}:
            denied.append(aid + ": generative models and tools are not authors")
        elif MODEL_ID.search(description) and not (
                kind in {"human", "organization"} and basis(person, ("identity_basis", "identity_reference"))):
            pending.append(aid + ": verify the accountable author type")
        if person.get("approved_version_id") != record["version_id"]:
            pending.append(aid + ": version approval")
    review = record.get("authorship_review")
    if review is None:
        if "review_scope" in record or "authorship_review" in record:
            pending.append("record individual authorship review against the applicable policy")
        return {"status": "not_checked", "author_count": len(people)}
    require(isinstance(review, dict), "authorship review must be an object")
    if not current_policy(review.get("policy")):
        pending.append("current_authorship_policy")
    criteria = review.get("criteria")
    require(isinstance(criteria, list) and criteria and set(criteria) <= AUTHORSHIP_CRITERIA,
            "list the applicable authorship criteria")
    for aid, person in people.items():
        dimension = person.get("eligibility", {})
        require(isinstance(dimension, dict) and set(dimension) <= AUTHORSHIP_CRITERIA,
                aid + ": unknown authorship criterion")
        if person.get("entity_type") not in {"human", "organization"}:
            pending.append(aid + ": identify accountable author type")
        elif person["entity_type"] == "organization" and not nonempty(person.get("accountable_human_reference")):
            pending.append(aid + ": identify the human accepting group accountability")
        for name in criteria:
            item = dimension.get(name, {})
            require(isinstance(item, dict), aid + ": author criterion requires evidence fields")
            status = item.get("status", "unknown")
            require(status in {"yes", "no", "unknown"}, aid + ": unknown author criterion assessment")
            if status == "no":
                denied.append(aid + ": authorship criterion " + name)
            elif status != "yes" or not basis(item, ("basis", "evidence_reference")):
                pending.append(aid + ": support authorship criterion " + name)
    contributors = keyed(review.get("contributors", []), "contributor inventory")
    for cid in sorted(set(people) - set(contributors)):
        pending.append(cid + ": reconcile author with contributor inventory")
    for cid, contributor in contributors.items():
        disposition = contributor.get("disposition", "unresolved")
        require(disposition in {"author", "acknowledge", "not_eligible", "unresolved"},
                cid + ": unknown contributor disposition")
        if not basis(contributor, ("basis", "evidence_reference")) or disposition == "unresolved":
            pending.append(cid + ": verify contributor disposition")
        elif disposition == "author" and cid not in people:
            denied.append(cid + ": qualifying contributor omitted from authors")
        elif cid in people and disposition != "author":
            denied.append(cid + ": author differs from recorded contributor disposition")
    order = review.get("ordering", {})
    require(isinstance(order, dict), "ordering agreement must be an object")
    if not basis(order, ("basis", "decided_on")):
        pending.append("authorship_ordering_agreement")
    else:
        require(date.fromisoformat(order["decided_on"]) <= date.today(), "author order date is in the future")
    shared = order.get("shared_first_author_ids", [])
    require(isinstance(shared, list) and (not shared or len(shared) >= 2)
            and len(set(shared)) == len(shared) and shared == list(people)[:len(shared)],
            "shared first authors must be the leading authors in recorded order")
    return {"status": "recorded" if start == len(pending) + len(denied) else "needs_review",
            "author_count": len(people), "contributor_count": len(contributors), "shared_first_author_ids": shared}


def tool_use(record, pending, denied, current_policy):
    rows = keyed(record.get("tool_uses", []), "tool uses")
    inventory = record.get("tool_inventory")
    if "review_scope" in record or "tool_uses" in record:
        complete = isinstance(inventory, dict) and basis(inventory, ("basis", "evidence_reference"))
        if not complete or inventory.get("status") != ("listed" if rows else "none"):
            pending.append("document applicable tool uses or the basis for none")
    for tid, item in rows.items():
        require(basis(item, ("purpose", "tool_version")), tid + ": specify the tool and purpose")
        scope = item.get("input_permission", "unknown")
        require(scope in {"allowed", "prohibited", "unknown"}, tid + ": invalid input permission")
        if scope == "prohibited":
            denied.append(tid + ": tool input use not authorized as recorded")
        elif scope != "allowed" or not basis(item, ("input_scope", "permission_reference", "handling_limits")):
            pending.append(tid + ": verify input permission, scope and handling limits")
        if not current_policy(item.get("policy")):
            pending.append(tid + ": verify applicable disclosure policy")
        required = item.get("disclosure_required")
        require(required is None or type(required) is bool, tid + ": invalid disclosure requirement")
        if required is None or (required and not nonempty(item.get("disclosure_location"))):
            pending.append(tid + ": record whether and where disclosure belongs")
        publications = item.get("output_checks", {})
        require(isinstance(publications, dict), tid + ": output checks must be an object")
        for kind in ("facts", "citations"):
            review = publications.get(kind, {})
            require(isinstance(review, dict), tid + ": output check requires evidence fields")
            status = review.get("status", "unknown")
            require(status in {"verified", "not_applicable", "unknown"}, tid + ": unknown output check")
            if status == "unknown" or not nonempty(review.get("basis")) or (
                    status == "verified" and not nonempty(review.get("evidence_reference"))):
                pending.append(tid + ": " + kind + " check")
    return {"recorded_tool_uses": len(rows), "tool_inventory_supplied": isinstance(inventory, dict)}



INTEGRITY_ITEMS = {"protocol", "funding", "image_processing", "quotation_format"}


def additional_integrity_checks(record, pending, denied):
    """Record observed deviations or unresolved comparisons for the selected version."""
    rows = keyed(record.get("additional_integrity_checks", []), "additional integrity checks")
    for iid, row in rows.items():
        require(row.get("kind") in INTEGRITY_ITEMS, iid + ": unknown integrity check kind")
        status = row.get("status")
        require(status in {"checked", "unresolved", "mismatch", "not_applicable"},
                iid + ": unknown comparison status")
        if (row.get("reviewed_version_id") != record["version_id"] or status == "unresolved"
                or not basis(row, ("basis", "evidence_reference"))
                or (status != "not_applicable" and not nonempty(row.get("manuscript_location")))):
            pending.append(iid + ": locate and recheck the comparison for the current version")
        elif status == "mismatch":
            denied.append(iid + ": resolve the recorded difference")
    return len(rows)


def research_integrity(record, pending, denied, current_policy):
    rows = keyed(record.get("claim_provenance", []), "claim provenance")
    if ("review_scope" in record or "claim_provenance" in record) and not rows:
        pending.append("record evidence trace for the principal reported claim")
    for cid, row in rows.items():
        if row.get("reviewed_version_id") != record["version_id"] or not basis(
                row, ("original_reference", "analysis_reference", "manuscript_location",
                      "exclusion_basis", "adverse_result_basis")):
            pending.append(cid + ": trace reported result through original and processed evidence")
    reuse = keyed(record.get("reuse_review", []), "reuse review")
    if ("review_scope" in record or "reuse_review" in record) and not reuse:
        reuse_scope = record.get("reuse_scope")
        if not isinstance(reuse_scope, dict) or not basis(reuse_scope, ("basis", "evidence_reference")):
            pending.append("identify text reuse or record the basis for none")
    for rid, item in reuse.items():
        kind = item.get("similarity", "unknown")
        require(kind in {"verbatim", "close_rephrasing", "independent", "unknown"}, rid + ": unknown reuse kind")
        if (item.get("reviewed_version_id") != record["version_id"] or kind == "unknown"
                or not basis(item, ("prior_location", "current_location", "comparison_basis"))):
            pending.append(rid + ": compare prior and current wording")
        if kind == "close_rephrasing":
            denied.append(rid + ": rewrite patchworked text and cite its source")
        elif kind == "verbatim":
            if not basis(item, ("attribution_location", "permission_basis")) or not current_policy(item.get("policy")):
                pending.append(rid + ": document attribution and applicable policy for reproduced text")
            if item.get("methods_exception") is True and item.get("section") != "methods":
                denied.append(rid + ": methods exception outside the methods section")
    result = {"provenance_rows": len(rows), "reuse_rows": len(reuse)}
    if "additional_integrity_checks" in record:
        result["additional_checks"] = additional_integrity_checks(record, pending, denied)
    return result
