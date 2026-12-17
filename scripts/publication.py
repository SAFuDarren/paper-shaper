"""Validate scoped publication decisions from metadata supplied by the responsible person."""
from collections import deque
from datetime import date
import os
from urllib.parse import urlsplit

import planning_records
import publication_responsibility
import publication_submission
from publication_intent import route as route
from publication_tasks import AUTHOR, INVITATION, SUBMISSION, TASKS
from publication_tasks import OUTREACH as OUTREACH, REPLY as REPLY
from research_map import keyed, require
from workflow_state import nonempty, packed

GUIDE = "references/publication.md"

INSTRUCTIONS = {
    "review-intake": (
        "Decide from invitation metadata and publisher policy before handling any manuscript or attachments.",
        "Confirm expertise, time, relevant conflicts, confidentiality, and authorization for each co-reviewer "
        "and for the specific agent/tool and data handling. An author or editor decides unresolved items.",
        "After permission, reread the claims, sources, statistics and supplement. Record whether approved code "
        "could be checked and what was rerun. For a tool, try an approved minimal input, verify install steps, "
        "expected output and tolerance, note access or setup barriers, and test an independent input when permitted. "
        "Verify every objection for accuracy, specificity and bias.",
        "Give authors a neutral summary and separate major and minor issues. Keep recommendations, confidential "
        "conflicts and concerns for the editor in a distinct deliverable. Disclose authorized joint review "
        "contributions to the editor. Check the venue's opt-in process for reviewer invitations or contribution "
        "records, including what public credit may reveal before sharing it.",
    ),
    "submission": (
        "Separate planned submission, pre-inquiry, public preprint, and active formal review. Use the current "
        "official rules for venue, year, track and manuscript type, together with any applicable funder terms.",
        "Check the publisher identity and editorial structure. Separately assess editor interest and whether the "
        "scientific evidence will withstand peer review. Keep published exemplars separate from official rules.",
        "Compare related drafts by shared claims, data and text. Check method validation and publication as "
        "separate facts. Record policy-dependent timing, any required disclosures and editorial exceptions.",
        "For concurrent related drafts, ask whether the same venue or publisher offers coordinated review. "
        "For distinct venues, identify the related draft and version each editor must see. Verify specific disclosure "
        "and attachment requirements, and ask for written exceptions where applicable.",
        "Before a pre-inquiry, confirm allowed materials such as a concise summary or abstract, parallel inquiry "
        "policy and whether a public preprint must be disclosed in the cover letter. A pre-inquiry does not "
        "authorize a formal submission.",
        "Compare method details already disclosed in a discovery paper against the proposed method paper. "
        "If remaining novelty is insufficient, consolidate or plan new validation, workflows or application evidence "
        "that changes the contribution. Check venue criteria before treating prior disclosure as disqualifying.",
        "For a method, check distinct novelty, characterization, controls, fair benchmarks and transfer across "
        "relevant scenarios. For a discovery, check the inference and dependence on validated methods. For a "
        "short communication, check the problem advanced, its interest beyond the immediate specialty, and "
        "the decisive evidence that fits the scope. Confirm the specific venue criteria before using them.",
    ),
    "responsibility": (
        "Record each contributor's actual work, accountable author commitments, ordering rationale and version "
        "approval. Match each person to contributions, drafting or revision, approval and responsibility under "
        "the target's policy. Check omitted contributors and shared first authors. Keep model or tool use in "
        "disclosures, and leave sign-off to humans who can accept responsibility.",
        "Trace key claims, cited text and reused material to sources. Recheck adverse results and exclusions. "
        "Compare original records with the versioned analysis and reported results, including all exclusions "
        "and unfavorable outcomes. Compare the actual old and new text. Cite the source and rewrite close "
        "patchwork. For reproduced text, check attribution, licensing and any methods-specific exception only "
        "where it actually applies.",
        "Record each tool use, input permission, retention or sharing restrictions, output verification and "
        "required disclosure and its location under the current policy. Review the factual statements and trace "
        "citations to the original sources. Keep restricted material outside unapproved tools.",
    ),
    "public-reply": (
        "Use audit-rebuttal to map the original editor and reviewer requests to evidence and exact revisions. "
        "Summarize substantive changes, retain the original points, and mark unsupported or open replies.",
        "Keep restricted evidence and editor-only content out of the public draft. Confirm permission for each "
        "reused visual or passage, or use a permitted source reference. Verify redaction in the final version.",
        "For an appeal, isolate the consequential factual or procedural error, cite the record, state the requested "
        "reconsideration and check the venue's route. If a request cannot be met, explain the scope and evidence. "
        "Verify the exact locations in the clean manuscript and whether the venue also requires a marked version.",
    ),
    "correction": (
        "Identify the exact public version, verified error and evidence. Preserve originals. Trace downstream "
        "claims, displays, data and versions. Separate confirmed errors, dependent claims needing recheck, "
        "and conclusions with no recorded dependency on the issue.",
        "Draft an account for coauthors and editors with the affected material, what still holds, and what remains "
        "uncertain. Investigate uncertain findings. If conclusions may be unreliable, escalate to the editor for "
        "a decision under current policy. Use the editor's approved route for public corrections.",
    ),
    "outreach": (
        "Use an authorized, released record and link to its current version and any correction. Write the plain "
        "language result, the decisive evidence and material limits. Keep restricted information out of the draft.",
        "Prepare a separately reviewable draft for the intended audience. Leave publication to its owner.",
    ),
}



ADVICE = {
    "authorship": (
        "Apply the target's criteria to each person's contribution, opportunity to review, "
        "accountability and approval of the reviewed version. Agree ordering and credit with the contributors.",
        "For a manuscript-specific review, use publication --task responsibility with review_scope authorship.",
    ),
    "disclosure": (
        "Distinguish writing help, analysis and asset generation. Check the target's current rules and actual tool use "
        "before stating whether a declaration is required or where it belongs.",
        "To check a specific draft, record tool uses and the checked declaration location in publication "
        "--task responsibility with review_scope disclosure.",
    ),
    "tool-input": (
        "Use metadata to assess the proposed input. Verify the material owner's permission, the applicable policy "
        "and the tool's data handling before accessing or transferring protected content.",
        "For review of an actual use, record the approved tool, narrow input scope and handling limits in "
        "publication --task responsibility with review_scope disclosure.",
    ),
    "ai-figure": (
        "Identify whether the proposed tool will generate, edit or render the asset and whether it depicts data "
        "or an illustration. Check the target's image policy, source permissions and disclosure for that case.",
        "For a specific asset, record provenance and restrictions before use. Until permission is established, "
        "prepare a source-linked or author-created alternative when needed.",
    ),
    "integrity": (
        "Trace each questioned finding from raw evidence through analysis, exclusions and reporting, including adverse "
        "results. Compare versions and check deviations from the recorded protocol and funding declarations when relevant.",
        "For a real draft use publication --task responsibility with review_scope integrity, and audit --spec for "
        "pinned citation or passage evidence. Keep unsupported concerns open.",
    ),
    "venue-credibility": (
        "Match the journal identity and identifiers to independent indexing or membership sources where claimed; "
        "check publisher ownership, editorial contacts, review, fees and preservation. Investigate conflicting signals.",
        "If assessing a named target, attach checked official sources and comparable articles using "
        "plan-task --task venue --venue-evidence. Identify what each source actually establishes.",
    ),
    "review-mode": (
        "Check identity visibility for each party, publication of reports, replies and decisions, consent for "
        "collaboration, and whether reviews or decisions travel with a transfer.",
        "Use the target's current author and reviewer policy to record each applicable condition; keep unknowns open.",
    ),
    "cover-letter": (
        "Verify the exact journal, submission type, editor role and current instructions. Ground fit and contribution "
        "in the manuscript, and state only disclosures and approvals you can substantiate.",
        "For an actual letter, verify its named target and version with the manuscript against the selected venue "
        "profile; use publication --task submission when checking the record.",
    ),
    "preflight": (
        "Check the actual journal and article type, required files, figures, references, permissions and disclosures. "
        "Record outside feedback only when obtained and identify simulated reader checks as such.",
        "Use the current instructions for the target and mark missing files, approvals or evidence before preparing "
        "the final submission package.",
    ),
    "editorial-appeal": (
        "Separate a factual or procedural issue from scientific disagreement. Locate the decision, the issue and "
        "its evidence, check the journal's route and ask for a bounded remedy.",
        "Keep the appeal for the responsible editor distinct from reviewer replies; only prepare it for author approval.",
    ),
    "public-reply-permission": (
        "Verify the actual license or permission for the figure in a public reply. If this use is not established, "
        "give a source link and exact figure number; keep confidential material in the appropriate editor-only record.",
        "For a specific reply, use publication --task public-reply to verify the approved version, original requests, "
        "permissions and redactions.",
    ),
    "outreach": (
        "Confirm the released source version, claim scope and permission for any reused materials. Link to the "
        "record and convey the supported finding and its limitation for the intended audience.",
        "When checking a real release, use publication --task outreach with the approved version and source link.",
    ),
}

DRAFT_PREVIEWS = {
    "authorship": "Draft the requested contribution statement from confirmed roles and leave undecided credit open.",
    "disclosure": "Draft the requested description from confirmed tool uses. Mark any unresolved requirement or location.",
    "cover-letter": "Draft the requested cover letter as a preview. Mark missing target details or declarations.",
    "editorial-appeal": "Draft the requested private appeal preview with the decision, evidence and bounded request.",
    "outreach": "Draft the requested public explanation as a preview, with the verified source, finding and limit.",
}


def guidance(selected, *, draft=False):
    """Return only the requested preparation focus; record validation remains a separate entry."""
    advice, next_step = ADVICE[selected.focus]
    preview = DRAFT_PREVIEWS.get(selected.focus) if draft else None
    return {"task": selected.task, "focus": selected.focus,
            "deliverable": "draft_preview" if preview else "advice",
            "actions": [advice, preview] if preview else [advice],
            "next_step": next_step, "guide": GUIDE, "status": "unresolved", "executed": False}


def blank_checks(names):
    return {name: {"status": "unknown", "basis": None} for name in names}


def note_checks(record, names, optional=()):
    """Missing entries stay unresolved. A recorded judgment has to cite a basis."""
    checks = record.get("checks", {})
    require(isinstance(checks, dict) and set(checks) <= set(names), "unknown check in record")
    denied, pending = [], []
    for name in names:
        row = checks.get(name, {})
        require(isinstance(row, dict), name + ": expected a check object")
        status = row.get("status", "unknown")
        require(status in ("yes", "no", "unknown", "not_applicable"), name + ": invalid check status")
        require(status == "unknown" or nonempty(row.get("basis")), name + ": include a basis")
        if status == "no":
            denied.append(name)
        elif status == "unknown" or (status == "not_applicable" and name not in optional):
            pending.append(name)
    return denied, pending


def check_status(denied, pending):
    return "needs_action" if denied else "unresolved" if pending else "recorded"


def policy(record, today=None):
    if not record:
        return False
    require(isinstance(record, dict), "policy evidence must be an object")
    href = record.get("url") or ""
    parsed = urlsplit(href)
    require(parsed.scheme == "https" and parsed.hostname, "policy needs an HTTPS source")
    require(nonempty(record.get("rule")), "policy needs the specific provision and applicability")
    checked = date.fromisoformat(record["checked_on"])
    today = today or date.today()
    require(checked <= today, "policy check date is in the future")
    return not record.get("valid_until") or date.fromisoformat(record["valid_until"]) >= today


def intake(record, work=None, entry=None):
    """Evaluate metadata before resolving or opening the manuscript directory."""
    denied, pending = note_checks(record, INVITATION, ("co_review_authorized",))
    scope = record.get("scope", {})
    need = ["invitation_id", "venue", "track", "mode", "bundle", "entry"]
    pending.extend("scope." + name for name in need if not nonempty(scope.get(name)))
    if scope.get("mode") and scope["mode"] != "local_agent":
        denied.append("scope.mode")
    if not policy(record.get("policy")):
        pending.append("current_review_policy")
    if work is not None:
        # Metadata compared without realpath/stat or directory enumeration.
        if not scope.get("bundle") or os.path.normcase(os.path.abspath(scope["bundle"])) != (
                os.path.normcase(os.path.abspath(work.expanduser()))):
            denied.append("scope.bundle_mismatch")
        if not entry or scope.get("entry") != entry:
            denied.append("scope.entry_mismatch")
    status = check_status(denied, pending)
    return {"status": status, "needs_action": denied, "unresolved": pending,
            "scope_matches": not any(name.endswith("_mismatch") for name in denied),
            "local_review_permitted_as_recorded": status == "recorded",
            "human_decision_required": True, "external_tool_permission": False}


def submission(record):
    denied, pending = note_checks(record, SUBMISSION, ("funder_open_access", "related_disclosure",
                                                       "method_publication_policy"))
    evidence = record.get("venue_evidence")
    venues = planning_records.scoped_venue_evidence(evidence)
    current = {item["id"] for item in venues["profiles"] if item["status"] == "documented"}
    if not current:
        pending.append("current_venue_evidence")
    drafts = keyed(record.get("manuscripts", []), "manuscripts")
    if not drafts:
        pending.append("manuscript_relationships")
    formal_or_planned = []
    statuses = ("planned", "pre_inquiry", "preprint", "under_review", "withdrawn", "accepted", "published")
    targets = {draft["venue_profile_id"] for draft in drafts.values()
               if draft.get("status") in {"planned", "pre_inquiry", "under_review"} or draft.get("method_dependency")
               if nonempty(draft.get("venue_profile_id"))}
    profiles = keyed(evidence["profiles"], "venue profiles") if evidence is not None else {}
    method_rules_by_venue = publication_submission.method_rules(record, profiles, targets)
    for did, draft in drafts.items():
        status = draft["status"]
        require(status in statuses, did + ": invalid submission status")
        require(nonempty(draft.get("work_id")), did + ": record stable work identity")
        shared = draft.get("shared_material", [])
        require(isinstance(shared, list) and all(nonempty(item) for item in shared),
                did + ": use a list of shared material identifiers")
        if status in {"planned", "pre_inquiry", "under_review"} and draft.get("venue_profile_id") not in current:
            pending.append(did + ": target venue evidence")
        if status in {"planned", "under_review"}:
            formal_or_planned.append((did, draft))
        if draft.get("method_dependency") is not None:
            method_id = draft["method_dependency"]
            require(method_id in drafts and method_id != did, did + ": unknown method manuscript")
            profile = draft.get("venue_profile_id")
            rule = method_rules_by_venue.get(profile, (None, False)) if profile in current else (None, False)
            publication_submission.method_check(did, drafts[method_id], rule, denied, pending)
    distribution = publication_submission.check_distribution(record, drafts, profiles, denied, pending)
    related = publication_submission.check_related_reviews(record, drafts, profiles, pending)
    letters = publication_submission.check_cover_letters(record, drafts, profiles, denied, pending)
    pairs = []
    exemptions = keyed(record.get("exceptions", []), "editorial exceptions")
    for eid, grant in exemptions.items():
        pair = grant.get("manuscripts", [])
        require(isinstance(pair, list) and len(pair) == 2 and len(set(pair)) == 2 and set(pair) <= set(drafts),
                eid + ": identify both drafts")
    for i, (did, draft) in enumerate(formal_or_planned):
        for other_id, other in formal_or_planned[:i]:
            active = draft["status"] == other["status"] == "under_review"
            both_planned = draft["status"] == other["status"] == "planned"
            same_work = draft["work_id"] == other["work_id"]
            shared = sorted(set(draft.get("shared_material", [])) & set(other.get("shared_material", [])))
            if not (same_work or shared):
                continue
            pair = {did, other_id}
            consent = any(set(grant["manuscripts"]) == pair and nonempty(grant.get("authorization"))
                          and policy(grant.get("policy")) for grant in exemptions.values())
            pairs.append({"manuscripts": sorted(pair), "same_work": same_work,
                          "both_under_review": active, "both_planned": both_planned,
                          "shared_material": shared, "exception_recorded": consent})
            if both_planned:
                pending.append("overlapping planned submissions: " + ", ".join(sorted(pair)))
            elif not consent:
                (denied if same_work and active else pending).append(
                    "potential concurrent submission: " + ", ".join(sorted(pair)))
    return {"status": check_status(denied, pending), "needs_action": denied, "unresolved": pending,
            "related_active_submissions": pairs, "venue_evidence": venues,
            "distribution_review": distribution, "related_reviews": related,
            **({"cover_letter_reviews": letters} if "cover_letter_reviews" in record else {})}


def verify_version(record, expected):
    require(nonempty(record.get("version_id")), "identify the exact draft or published version")
    if expected is not None:
        require(record["version_id"] == expected, "decision record is for a different version")



AUTHOR_REVIEW_SCOPES = {
    "authorship": ("contributions", "ordering", "all_authors_approved", "accountability", "competing_interests"),
    "integrity": ("source_provenance", "adverse_findings", "text_reuse", "material_permissions"),
    "disclosure": ("tool_input_permission", "tool_disclosure"),
    "full": AUTHOR,
}


def responsibility(task, record, expected):
    verify_version(record, expected)
    if task != "responsibility":
        optional = ("reuse_permissions",) if task == "public-reply" else ()
        denied, pending = note_checks(record, TASKS[task], optional)
        return {"status": check_status(denied, pending), "needs_action": denied, "unresolved": pending,
                "version_id": record["version_id"]}
    scope = record.get("review_scope", "full")
    require(scope in AUTHOR_REVIEW_SCOPES, "unknown responsibility review scope")
    names = AUTHOR_REVIEW_SCOPES[scope]
    checks = record.get("checks", {})
    require(isinstance(checks, dict) and set(checks) <= set(AUTHOR), "unknown check in responsibility record")
    optional = ("competing_interests", "text_reuse", "material_permissions", "tool_input_permission", "tool_disclosure")
    denied, pending = note_checks({"checks": {key: value for key, value in checks.items() if key in names}},
                                  names, optional)
    evidence = {}
    if scope in {"full", "authorship"} or record.get("authors"):
        evidence["authorship_evidence"] = publication_responsibility.authors(record, pending, denied, policy)
    if scope in {"full", "disclosure"}:
        evidence["tool_disclosure_evidence"] = publication_responsibility.tool_use(record, pending, denied, policy)
    if scope in {"full", "integrity"}:
        evidence["integrity_evidence"] = publication_responsibility.research_integrity(record, pending, denied, policy)
    return {"status": check_status(denied, pending), "needs_action": denied, "unresolved": pending,
            "version_id": record["version_id"], "review_scope": scope,
            "structured_record": "review_scope" in record, **evidence}


def public_reply(record, expected, report, target_sha256):
    result = responsibility("public-reply", record, expected)
    denied, pending = result["needs_action"], result["unresolved"]
    mode = record.get("review_mode")
    require(mode in (None, "audit_rebuttal", "manual"), "unknown public reply review mode")
    if mode == "audit_rebuttal":
        if report is None or target_sha256 is None:
            pending.append("current_rebuttal_report_and_target")
        else:
            require(report.get("version") == "1", "unsupported rebuttal report version")
            observed_digest = packed(report)
            if record.get("rebuttal_audit_sha256") != observed_digest:
                denied.append("rebuttal_report_changed")
            target = report.get("target", {})
            if target.get("current") is not True or target.get("artifact", {}).get("sha256") != target_sha256:
                denied.append("revised_manuscript_changed")
            coverage = report.get("coverage", {})
            if coverage.get("status") != "mapped":
                pending.append("rebuttal_request_coverage")
            comments = keyed(report.get("comments", []), "reply audit findings")
            fidelity = coverage.get("request_fidelity", {})
            if set(fidelity) != set(comments) or any(value not in {"verified", "redacted"}
                                                       for value in fidelity.values()):
                pending.append("rebuttal_original_wording")
            open_ids = [cid for cid, row in comments.items() if row.get("status") != "resolved"]
            if open_ids or not comments:
                pending.append("rebuttal_items_open")
            result["reply_evidence"] = {"mode": mode, "coverage": coverage.get("status", "unknown"),
                                        "open_ids": open_ids, "rebuttal_audit_sha256": observed_digest}
    elif mode == "manual":
        require(report is None and target_sha256 is None, "manual reply check does not use audit inputs")
        review = record.get("manual_review") or {}
        rows = keyed(review.get("requests", []), "manual requests")
        if review.get("version_id") != record["version_id"] or not nonempty(review.get("original_ref")) or not rows:
            pending.append("current_original_request_mapping")
        open_ids = []
        for rid, row in rows.items():
            require(nonempty(row.get("request_location")), rid + ": locate the original request")
            require(row.get("status") in {"checked", "open"}, rid + ": invalid response status")
            if row["status"] == "open" or not nonempty(row.get("reply_location")) or not nonempty(row.get("basis")):
                open_ids.append(rid)
        if open_ids:
            pending.append("manual_rebuttal_items_open")
        result["reply_evidence"] = {"mode": mode, "coverage": "recorded_by_reviewer", "open_ids": open_ids}
    else:
        pending.append("reply_evidence_mode")
    result["status"] = check_status(denied, pending)
    return result


EDITORIAL_NEXT_STEPS = {
    "seek_editorial_decision_on_reliability": "Please review whether the reported issue changes the main conclusion and advise on the appropriate editorial action.",
    "prepare_correction_for_author_and_editor": "Please review the evidence and affected locations, and advise on the appropriate correction procedure.",
    "prepare_typographic_correction": "Please confirm that the recorded changes leave the scientific inference unchanged and advise on correcting the publication.",
    "investigate": "Please review the suspected issue and the outstanding checks before deciding whether a correction is warranted.",
}


def correction_note(record, changes, locations, recheck, possible, verified, no_dependency, action):
    """Prepare a local review draft from the record, with no claims about unverified impact."""
    lines = [f"Draft for author and editor review of public version {record['version_id']}.", ""]
    for error in changes.values():
        ref = locations[error["item"]]
        lines.extend((f"{error['status'].capitalize()} issue at {ref['location']} (version {ref['version_id']}).",
                      f"Recorded evidence: {error['evidence']}"))
        if nonempty(error.get("original_statement")):
            lines.append(f"Recorded wording: {error['original_statement']}")
        if nonempty(error.get("proposed_change")):
            lines.append(f"Proposed change for verification: {error['proposed_change']}")
        if error.get("severity") == "typographic" and nonempty(error.get("impact_basis")):
            lines.append(f"Recorded basis for no change to inference: {error['impact_basis']}")
        lines.append("")
    for heading, ids in (("Recheck these dependent or explicitly pending locations", recheck),
                         ("Investigate these suspected or potentially affected locations", possible)):
        if ids:
            lines.append(heading)
            for iid in sorted(ids):
                ref = locations[iid]
                lines.append(f"- {ref['location']} (version {ref['version_id']})")
            lines.append("")
    if verified:
        lines.append("Rechecked statements that still hold as recorded")
        for iid in sorted(verified):
            ref = locations[iid]
            review = verified[iid]
            lines.append(f"- {ref['location']} (version {ref['version_id']}): {review['basis']} "
                         f"Evidence: {review['evidence_reference']}")
        lines.append("")
    if no_dependency:
        lines.append("No recorded dependency was found for the following items. Their validity was not rechecked here.")
        for iid in sorted(no_dependency):
            ref = locations[iid]
            lines.append(f"- {ref['location']} (version {ref['version_id']})")
        lines.append("")
    lines.append(EDITORIAL_NEXT_STEPS[action])
    return "\n".join(lines)


def verify_impact(record, items, changes, confirmed, reachable):
    """Require an exact version and rationale for separately rechecked items."""
    rechecks = keyed(record.get("impact_review", []), "correction impact reviews")
    require(set(rechecks) <= set(items), "impact review references an unregistered publication item")
    change_impact = {eid: reachable({row["item"]}) for eid, row in changes.items()}
    still_supported, affected, pending = {}, set(), set()
    for iid, review in rechecks.items():
        status = review.get("status", "needs_review")
        require(status in {"still_supported", "affected", "needs_review"}, iid + ": invalid correction impact status")
        considered = review.get("considered_errors", [])
        require(isinstance(considered, list) and set(considered) <= set(changes),
                iid + ": reference registered error IDs")
        relevant = {eid for eid, reached in change_impact.items() if iid in reached}
        covered = bool(considered) and relevant <= set(considered)
        current_version = items[iid].get("version_id", record["version_id"])
        complete = (review.get("version_id") == current_version and covered
                    and all(nonempty(review.get(name)) for name in ("basis", "evidence_reference")))
        if status == "needs_review" or not complete:
            pending.add(iid)
        elif status == "still_supported":
            require(iid not in confirmed, iid + ": a confirmed error cannot be listed as an unchanged result")
            still_supported[iid] = {"basis": review["basis"], "evidence_reference": review["evidence_reference"],
                                    "version_id": current_version, "location": items[iid]["location"]}
        else:
            affected.add(iid)
    return still_supported, affected, pending


def correction(record, expected):
    verify_version(record, expected)
    items = keyed(record.get("items", []), "public record items")
    changes = keyed(record.get("errors", []), "reported errors")
    require(items and changes, "record affected items and at least one suspected or confirmed error")
    reverse = {iid: [] for iid in items}
    for iid, item in items.items():
        deps = item.get("depends_on", [])
        require(isinstance(deps, list) and not set(deps) - set(items), iid + ": unregistered dependency")
        require(nonempty(item.get("location")), iid + ": cite a public version location")
        for dep in dict.fromkeys(deps):
            reverse[dep].append(iid)
    confirmed, suspected, editorial_only = set(), set(), set()
    for iid, error in changes.items():
        require(error.get("item") in items, iid + ": unknown affected item")
        require(error.get("status") in ("confirmed", "suspected"), iid + ": unknown error status")
        require(nonempty(error.get("evidence")), iid + ": describe corroboration or unresolved evidence")
        severity = error.get("severity", "unknown")
        require(severity in ("typographic", "substantive", "unknown"), iid + ": invalid error severity")
        if error["status"] == "confirmed" and severity == "typographic":
            require(nonempty(error.get("impact_basis")), iid + ": explain why inference is unchanged")
            editorial_only.add(error["item"])
        else:
            (confirmed if error["status"] == "confirmed" else suspected).add(error["item"])

    def reachable(starts):
        queue, seen = deque(starts), set(starts)
        while queue:
            for downstream in reverse[queue.popleft()]:
                if downstream not in seen:
                    queue.append(downstream)
                    seen.add(downstream)
        return seen

    verified, separately_affected, recheck = verify_impact(record, items, changes, confirmed, reachable)
    affected, possible = reachable(confirmed | separately_affected), reachable(suspected)
    recheck.update(affected - confirmed - set(verified))
    possible = possible - affected - set(verified)
    no_dependency = set(items) - affected - possible - editorial_only - recheck - set(verified)
    central = {iid for iid, item in items.items() if item.get("central") is True}
    action = ("seek_editorial_decision_on_reliability" if central & (affected - set(verified))
              else "prepare_correction_for_author_and_editor" if affected
              else "investigate" if suspected else "prepare_typographic_correction")
    locations = {}
    for iid in sorted(items):
        row = items[iid]
        version = row.get("version_id", record["version_id"])
        require(nonempty(version), iid + ": identify the affected version")
        locations[iid] = {"version_id": version, "location": row["location"]}
    return {"status": "review_required", "action": action,
            "confirmed_locations": sorted(confirmed | editorial_only),
            "typographic_only_locations": sorted(editorial_only - confirmed - suspected),
            "recheck_dependents": sorted((affected - confirmed) - set(verified)),
            "suspected_or_dependent": sorted(possible), "items_needing_recheck": sorted(recheck | possible),
            "affected_locations": {iid: locations[iid] for iid in sorted((affected | possible | editorial_only) - set(verified))},
            "verified_still_supported": verified, "rechecked_and_affected": sorted(separately_affected),
            "no_recorded_dependency": sorted(no_dependency),
            "version_id": record["version_id"],
            "draft_note": correction_note(record, changes, locations, recheck, possible, verified, no_dependency, action),
            "send_status": "requires_authorization"}


def packet(task, record=None, *, version_id=None, work=None, entry=None,
           rebuttal_report=None, target_sha256=None):
    require(task == "public-reply" or (rebuttal_report is None and target_sha256 is None),
            "rebuttal evidence is available for public-reply")
    result = {"task": task, "guide": GUIDE, "actions": list(INSTRUCTIONS[task]), "executed": False}
    if record is None:
        template = {"version": "1", "checks": blank_checks(TASKS[task])}
        if task == "review-intake":
            template.update(scope=dict.fromkeys(("invitation_id", "venue", "track", "bundle", "entry", "mode")),
                            policy={"url": None, "rule": None, "checked_on": None})
        elif task == "submission":
            template.update(venue_evidence=planning_records.scoped_venue_evidence()["template"],
                            manuscripts=[], exceptions=[], method_publication_rules={},
                            distribution_review=[], related_reviews=[])
        else:
            template["version_id"] = None
            if task == "responsibility":
                template.update(review_scope="full", authors=[], authorship_review=None, tool_uses=[],
                                tool_inventory=None, claim_provenance=[], reuse_review=[], reuse_scope=None)
            if task == "correction":
                template.update(items=[], errors=[], impact_review=[])
            if task == "public-reply":
                template.update(review_mode=None, rebuttal_audit_sha256=None)
        return {**result, "status": "unresolved", "template": template}
    require(record["version"] == "1", "unsupported publication record version")
    evaluator = {"review-intake": lambda: intake(record, work, entry),
                 "submission": lambda: submission(record), "correction": lambda: correction(record, version_id),
                 "public-reply": lambda: public_reply(record, version_id, rebuttal_report, target_sha256)}
    checks = evaluator[task]() if task in evaluator else responsibility(task, record, version_id)
    return {**result, **checks}
