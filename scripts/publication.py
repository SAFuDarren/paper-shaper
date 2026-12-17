"""Validate scoped publication decisions from metadata supplied by the responsible person."""
from collections import deque
from datetime import date
import os
import re
from urllib.parse import urlsplit

import planning_records
import publication_submission
from research_map import keyed, require
from workflow_state import nonempty, packed

GUIDE = "references/publication.md"
INVITATION = ("expertise", "time", "conflicts_clear", "confidentiality", "review_authorized",
              "co_review_authorized", "agent_use_authorized")
AUTHOR = ("contributions", "ordering", "all_authors_approved", "accountability",
          "competing_interests", "source_provenance", "adverse_findings", "text_reuse",
          "material_permissions", "tool_input_permission", "tool_disclosure")
REPLY = ("original_requests", "revision_locations", "editor_private_separated", "public_redaction",
         "reuse_permissions", "author_approved")
SUBMISSION = ("venue_identity", "funder_open_access", "related_disclosure",
              "method_publication_policy", "distribution_policy")
OUTREACH = ("version_public", "authorized_scope", "claims_checked", "record_link", "author_approved")

TASKS = {
    "review-intake": INVITATION, "submission": SUBMISSION, "responsibility": AUTHOR,
    "public-reply": REPLY, "correction": (), "outreach": OUTREACH,
}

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
        "approval. Use the target's authorship or role scheme if applicable. Leave approval to each author.",
        "Trace key claims, cited text and reused material to sources. Recheck adverse results and exclusions. "
        "Verify attribution, licensing and any applicable text-reuse policy. Request evidence for unclear claims.",
        "Record each tool use, input permission, retention or sharing restrictions, output verification and "
        "required disclosure. Keep restricted material outside unapproved tools.",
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
            "distribution_review": distribution, "related_reviews": related}


def verify_version(record, expected):
    require(nonempty(record.get("version_id")), "identify the exact draft or published version")
    if expected is not None:
        require(record["version_id"] == expected, "decision record is for a different version")


def responsibility(task, record, expected):
    verify_version(record, expected)
    optional = {"responsibility": ("competing_interests", "text_reuse", "material_permissions",
                                   "tool_input_permission", "tool_disclosure"),
                "public-reply": ("reuse_permissions",)}.get(task, ())
    denied, pending = note_checks(record, TASKS[task], optional)
    if task == "responsibility":
        authors = keyed(record.get("authors", []), "authors")
        if not authors:
            pending.append("author_records")
        for aid, author in authors.items():
            roles = author.get("roles", [])
            require(isinstance(roles, list) and roles and all(nonempty(role) for role in roles),
                    aid + ": specify contribution roles")
            require(nonempty(author.get("accountability")), aid + ": specify author responsibility")
            if author.get("approved_version_id") != record["version_id"]:
                pending.append(aid + ": version approval")
    return {"status": check_status(denied, pending), "needs_action": denied, "unresolved": pending,
            "version_id": record["version_id"]}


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


def correction_note(record, changes, locations, affected, possible, confirmed, action):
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
    for heading, ids in (("Recheck these dependent locations", affected - confirmed),
                         ("Investigate these suspected or potentially affected locations", possible - affected)):
        if ids:
            lines.append(heading)
            for iid in sorted(ids):
                ref = locations[iid]
                lines.append(f"- {ref['location']} (version {ref['version_id']})")
            lines.append("")
    lines.append(EDITORIAL_NEXT_STEPS[action])
    return "\n".join(lines)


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

    affected, possible = reachable(confirmed), reachable(suspected)
    central = {iid for iid, item in items.items() if item.get("central") is True}
    action = ("seek_editorial_decision_on_reliability" if central & affected
              else "prepare_correction_for_author_and_editor" if affected
              else "investigate" if suspected else "prepare_typographic_correction")
    locations = {}
    for iid in sorted(affected | possible | editorial_only):
        row = items[iid]
        version = row.get("version_id", record["version_id"])
        require(nonempty(version), iid + ": identify the affected version")
        locations[iid] = {"version_id": version, "location": row["location"]}
    return {"status": "review_required", "action": action,
            "confirmed_locations": sorted(confirmed | editorial_only),
            "typographic_only_locations": sorted(editorial_only - confirmed - suspected),
            "recheck_dependents": sorted(affected - confirmed),
            "suspected_or_dependent": sorted(possible - affected), "affected_locations": locations,
            "no_recorded_dependency": sorted(set(items) - affected - possible - editorial_only),
            "version_id": record["version_id"],
            "draft_note": correction_note(record, changes, locations, affected, possible, confirmed, action),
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
                template["authors"] = []
            if task == "correction":
                template.update(items=[], errors=[])
            if task == "public-reply":
                template.update(review_mode=None, rebuttal_audit_sha256=None)
        return {**result, "status": "unresolved", "template": template}
    require(record["version"] == "1", "unsupported publication record version")
    evaluator = {"review-intake": lambda: intake(record, work, entry),
                 "submission": lambda: submission(record), "correction": lambda: correction(record, version_id),
                 "public-reply": lambda: public_reply(record, version_id, rebuttal_report, target_sha256)}
    checks = evaluator[task]() if task in evaluator else responsibility(task, record, version_id)
    return {**result, **checks}


AUTHOR_REVIEW = re.compile(r"我(?:们)?(?:的|自己的)(?:稿|论文|文章)|模拟(?:同行)?外审|"
                           r"\b(?:my|our) (?:manuscript|paper|draft)\b|\bmock (?:peer )?review\b")
REVIEW_INVITATION = re.compile(
    r"(?:邀请|请|找)我(?:们)?(?![们的])[^。！？]{0,16}(?:审稿|审稿人|评审|外审)|"
    r"(?:编辑|期刊)[^，。！？]{0,8}(?:约|让|请|邀|找)我(?:们)?(?![们的])[^，。！？]{0,11}"
    r"(?:审稿|评审|评阅|(?:评|审)(?:一下|一篇|这篇|一份|这份|稿子)|给[^，。！？]{0,9}(?:审稿|评审)意见)|"
    r"我(?:们)?[^。！？]{0,9}(?:收到|接到|接获|收到过|接受|拒绝)[^。！？]{0,12}"
    r"(?:审稿|外审|评审)邀请|我是[^。！？]{0,18}(?:审稿人|外审人)|"
    r"\b(?:i (?:was|got|am|have been)|i['’]ve been) (?:invit\w*|ask\w*)\b"
    r"[^.!?]{0,30}\b(?:review|referee|peer[- ]review)\b|"
    r"\b(?:invit\w*|ask\w*) me\b[^.!?]{0,25}\b(?:review|referee|peer[- ]review)\b|"
    r"\bi (?:just |recently )?(?:received|got|accepted|declined)\b[^.!?]{0,24}"
    r"\b(?:peer[- ]?)?review invitation\b")
REVIEW_INVITATION_METADATA = re.compile(r"(?:审稿|外审|评审)邀请|\b(?:peer[- ]?)?review invitation\b")
PUBLISHED = re.compile(r"(?:已经|刚|已)发表|发表后|刊后|\b(?:published|post-publication)\b")
DRAFT_REVISION_FROM_SOURCE = re.compile(
    r"(?:参考|参照|借鉴|对照)[^。！？]{0,18}(?:已发表|已经发表)[^。！？]{0,40}(?:自己的)?(?:初稿|草稿|待投稿件)|"
    r"\b(?:use|consult|compare|based on)\b[^.!?]{0,35}\bpublished\b[^.!?]{0,60}\b(?:my|our|the) draft\b")
PUBLIC_REPLY = re.compile(
    r"(?:公开|透明)(?:的)?同行评(?:审|议)|公开(?:的)?(?:回复|回信|回应)|"
    r"(?:回复信?|回信|回应|评议|评论|意见)(?:稿|信|也|都|一并|之后|将来|和回复|\s){0,7}"
    r"(?:会|将|要|拟|准备|需要|可能|将会)(?:被|一并|同时|在[^，。！？]{0,12})?公开|"
    r"\b(?:public (?:reply|response|rebuttal)|(?:open|transparent) peer review)\b|"
    r"\b(?:replies|reply|review reports?|response letter|responses?|rebuttal)\b"
    r"\s+(?:(?:will|shall|may|can)\s+be|(?:is|are)\s+(?:going\s+to\s+be|to\s+be)|(?:is|are))"
    r"\s+(?:made\s+)?public\b|"
    r"\bpublish\b[^.!?,]{0,14}\b(?:our|the|this)?\s*(?:reply|response letter|rebuttal)\b")
SUBMISSION_GOAL = re.compile(
    r"并行(?:送审|投稿)|关联稿|投稿冲突|同时投|一稿多投|预咨询|投稿前咨询|"
    r"(?:先|发布|放|披露|接受|投递|提交|能否)[^，。！？]{0,14}预印本|"
    r"\b(?:overlapping submissions|companion manuscript|pre[- ]?submission (?:inquir\w*|enquir\w*))\b|"
    r"\b(?:post\w*|submit\w*|disclos\w*|permit\w*)\b[^.!?,]{0,28}\bpreprint\b|"
    r"\bsubmit\b[^.!?]{0,60}\b(?:two|multiple|both)\s+(?:venues|journals)\b")
CORRECTION_GOAL = re.compile(
    r"勘误|纠错|撤稿|更正|有误|需要纠正|(?:发现|报告)[^，。！？]{0,14}(?:错了|错误)|"
    r"\b(?:correction|needs correcting|retract\w*|(?:found|noticed) (?:an? |the )?(?:error|mistake))\b")
OUTREACH_GOAL = re.compile(r"解读(?:帖|稿|文章)|公众解读|对外介绍|\b(?:outreach|public explanation)\b")
RESPONSIBILITY_GOAL = re.compile(
    r"署名责任|作者贡献声明|作者资格|共同一作|共同第一作者|合著者排序|"
    r"(?:谁|哪些人|怎么|如何|是否|能否|应不应该)[^，。！？]{0,12}(?:署名|列为作者)|"
    r"(?:ai|生成式工具|生成式模型|大模型)[^。！？]{0,22}(?:披露|声明)|"
    r"(?:披露|声明)[^。！？]{0,18}(?:ai|生成式工具|生成式模型|大模型)|"
    r"\b(?:authorship statement|author eligibility|co[- ]first authors?|ai disclosure)\b|"
    r"\b(?:who|should)\b[^.!?,]{0,40}\b(?:be listed as|qualif\w* as|be credited as)\b"
    r"[^.!?,]{0,10}\b(?:an? )?authors?\b|"
    r"\b(?:disclos\w*|declar\w*)\b[^.!?]{0,40}\b(?:ai|llms?|generative models?)\b")


def route(task, goal, role=None, explicit=None):
    """Select high-specificity intents. Authorization always comes from the intake."""
    if role == "invited":
        require(task == "review", "invited role is available for the review task")
        return "review-intake"
    words = goal.casefold()
    if task == "review" and role is None:
        invitation = REVIEW_INVITATION.search(words)
        ambiguous = REVIEW_INVITATION_METADATA.search(words) and not AUTHOR_REVIEW.search(words)
        if invitation or ambiguous:
            return "review-intake"
    if explicit:
        return explicit
    if PUBLISHED.search(words):
        if (task in {"review", "diagnose", "revise"} and CORRECTION_GOAL.search(words)
                and not DRAFT_REVISION_FROM_SOURCE.search(words)):
            return "correction"
        if task in {"writing", "review"} and OUTREACH_GOAL.search(words):
            return "outreach"
    if task == "venue" and SUBMISSION_GOAL.search(words):
        return "submission"
    if task == "rebuttal" and PUBLIC_REPLY.search(words):
        return "public-reply"
    if task in {"writing", "review"} and RESPONSIBILITY_GOAL.search(words):
        return "responsibility"
    return None
