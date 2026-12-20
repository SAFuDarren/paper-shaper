#!/usr/bin/env python3
"""Deterministic paper-workflow controller. No model/API/network execution."""
import json
import sys
import workflow_state as core
import edit_scope
import rebuttal_audit
import planning_tasks
import planning_records
import review_render
import revise_draft
import review_trace
import next_steps
import venue_conventions
import writing_templates
import craft_checklists
from workflow_base import CAPS, CONFIG_ERROR, ROOT, WorkflowError, get_node, load, locked, write
from workflow_routing import doctor, ensure, next_id, route
from workflow_providers import active_caps, discover, discover_for_task, relocation
from workflow_packets import form, packet
from workflow_audit import audit_manuscript
from workflow_delivery import run_selfcheck_cmd, template_artifact, validate_result
from workflow_review import render_review
from workflow_commands import init, mutate
from cli_spec import CORE_COMMANDS, parser

# Public names kept on this module for callers that import framework directly.
from workflow_base import core, load, write  # noqa: E402,F401
from workflow_commands import init, mutate  # noqa: E402,F401
from workflow_packets import packet  # noqa: E402,F401
from workflow_delivery import fill_same_delivery_hashes  # noqa: E402,F401


MUTATIONS = {"start", "attach", "detach", "retire-input", "submit", "review", "reopen", "authorize", "bind"}


NEXT_STEP_COMMANDS = {"init", "status", "packet", "start", "validate", "submit", "review", "authorize", "reopen"}


def workflow_next_steps(work, command, result, result_path=None):
    """Attach runnable next commands to a workflow response (#76)."""
    if command == "validate":
        return next_steps.for_validation(work, result, result_path)
    try:
        state = load(work / "workflow-state.json")
        return next_steps.for_route(work, route(state, work))
    except (WorkflowError, OSError, ValueError, KeyError, TypeError):
        return []


def plan_command(args):
    from publication_intent import plan as publication_plan, requests_draft

    draft_file = getattr(args, "draft_file", None)
    if draft_file and (getattr(args, "publication_task", None) or getattr(args, "review_role", None)):
        raise WorkflowError("--draft-file is for a local prose check, without publication or review flags")
    selected = publication_plan(
        args.task, args.goal, getattr(args, "review_role", None), getattr(args, "publication_task", None))
    publication_task = selected.task if selected else None
    if publication_task == "review-intake":
        import publication

        return publication.packet(publication_task)
    if selected and selected.focus and not draft_file:
        import publication

        guidance = publication.guidance(selected, draft=requests_draft(args.goal))
        if args.venue_evidence:
            if args.task != "venue":
                raise WorkflowError("--venue-evidence is available for the venue task")
            guidance["venue_evidence"] = planning_records.scoped_venue_evidence(load(args.venue_evidence))
        return guidance
    if publication_task in {"correction", "outreach"} and not draft_file:
        import publication

        return publication.packet(publication_task)
    compact = bool(getattr(args, "compact", False))
    result = planning_tasks.packet(
        ROOT / "references", args.task, args.goal, args.contribution,
        domains=args.domain, venue_types=args.venue_type, compact=compact, section=args.section)
    if args.venue_evidence and args.task != "venue":
        raise WorkflowError("--venue-evidence is available for the venue task")
    if args.task == "venue":
        evidence = load(args.venue_evidence) if args.venue_evidence else None
        result["venue_evidence"] = planning_records.scoped_venue_evidence(evidence)
    record = None
    if args.conventions or args.venue_type:
        record = load(args.conventions) if args.conventions else venue_conventions.derive(
            archetypes=args.venue_type)
        venue_conventions.validate(record)
        result["venue_conventions"] = venue_conventions.packet_view(record)
        if args.task == "venue":
            result["venue_conventions_record"] = record
    section = result.get("section")
    exploratory = result.get("deliverable") in {"outline", "approach"}
    if draft_file:
        if exploratory:
            raise WorkflowError("--draft-file validates prose. Use plain plan-task for an outline or approach.")
        import section_draft

        return section_draft.verify(args.task, args.goal, section, draft_file, plan=result)
    if args.task in {"writing", "revise"} and section and not exploratory:
        import section_draft

        requirements = section_draft.requirements(args.goal, section)
        if requirements is not None:
            result["writing_requirements"] = requirements
    if args.task in writing_templates.load_config()["plan_tasks"] and (section or not exploratory):
        template_scope = {"sections": result["sections"]} if result.get("sections") else {"section": section}
        templates = writing_templates.plan_view(venue_conventions.resolve(record), kinds=args.contribution,
                                                **template_scope)
        if compact:
            templates = [{"id": t["id"], "text": writing_templates.compact(t["text"])} for t in templates]
        result["templates"] = templates
    if args.task == "diagnose":
        result["checklist"] = craft_checklists.rule_lines("rigor")
    if args.task == "figures":
        result["carrier_checklist"] = craft_checklists.rule_lines("craft-carrier")
        if compact:
            for item in result["principles"]:
                if item["id"] == "craft-carrier":
                    item["text"] = "See carrier_checklist (7 rules); full text in references/writing-craft.md."
    if args.discover_skills:
        if CONFIG_ERROR:
            raise WorkflowError(CONFIG_ERROR)
        proj = args.project_root.expanduser().resolve() if args.project_root else None
        result["recommended_capabilities"] = discover_for_task(args.task, args.skill_root, project_root=proj)
        result["skill_routing_note"] = "pointers only; external skills are never loaded or auto-executed"
    if publication_task:
        import publication

        result["publication"] = publication.packet(publication_task)
    return result


def check_manuscript_intake(args):
    """Check the intake before resolving project files, audit specs, or providers."""
    if args.command not in {"audit", "revise-draft"}:
        return None
    from publication_intent import requires_intake

    role = getattr(args, "review_role", None)
    intake = getattr(args, "review_intake", None)
    sensitive = requires_intake((args.goal or "").casefold(), role,
                                ambiguous_review=True, manuscript_operation=True)
    if role != "invited" and not intake and not sensitive:
        return None
    import publication

    if args.command == "revise-draft":
        # A review intake authorizes read-only access within the recorded scope.
        return publication.packet("review-intake")
    entry = args.entry
    if not args.work or not args.review or not entry or any(
            (args.spec, args.previous, args.terms, args.conventions, args.aux,
             args.notation, args.build_log)):
        raise WorkflowError("invited audit needs --existing --review --entry and a self-contained approved bundle")
    if not args.existing:
        raise WorkflowError("invited audit requires --existing to avoid unrelated workflow state")
    record = load(intake) if intake else None
    return publication.packet("review-intake", record, work=args.work, entry=entry)


def scoped_audit(args):
    return args.command == "audit" and (
        args.existing or args.review or args.domain or args.contribution or args.section or args.goal is not None
    )


def publication_command(args):
    import publication

    return publication.packet(args.task, load(args.record) if args.record else None,
                              version_id=args.version_id,
                              rebuttal_report=load(args.rebuttal_report) if args.rebuttal_report else None,
                              target_sha256=args.target_sha256)


def main(argv=None):
    core.configure_stdio()
    args = parser(prog=None if argv is None else "framework.py").parse_args(argv)
    try:
        if sys.version_info < (3, 9) and args.command != "doctor":
            raise WorkflowError("Python 3.9 or newer is required; run doctor with the intended interpreter")
        invited = check_manuscript_intake(args)
        if invited is not None and not invited.get("local_review_permitted_as_recorded"):
            result = {**invited, "ok": False, "manuscript_access": "blocked"}
        elif args.command == "doctor":
            result = doctor(args.work.expanduser().resolve() if args.work else None)
        elif args.command == "help" and not args.advanced:
            result = {"core_commands": CORE_COMMANDS,
                      "start_here": "Run status WORK (or init WORK --project-root PROJECT) and follow next_steps; "
                                    "each step is a runnable command with only the author's reply or your file paths left to fill.",
                      "more": "help --advanced lists every command and the detailed contracts"}
        elif args.command == "help":
            result = {"commands": ["init", "doctor", "status", "packet", "request", "start", "form", "validate", "template", "render", "attach", "detach", "retire-input", "submit", "review", "reopen", "authorize", "bind", "discover", "relocate", "check-edit", "audit", "audit-rebuttal", "selfcheck", "revise-draft", "first-draft", "plan-task", "publication"],
                      "next_steps": "init, status, start, validate, submit, review, authorize and reopen (and packet when it returns a status) return next_steps: runnable commands in order; replace only the listed placeholders with the author's actual reply or your file paths",
                      "craft_checklist": "Under craft_contract 2, R02-R08 packets carry craft_checklist: at most 12 imperative lines for the stage's layer, with a reference when items exceed the budget; revise-draft returns one per pass. Follow these rules while planning or drafting",
                      "result_contract": "form emits the current result schema; artifacts are work-relative; inputs are project-relative",
                      "preflight_validation": "validate WORK --result RESULT_JSON checks a candidate delivery without changing workflow state, fills null research_map_sha256/manuscript_sha256 from sibling draft artifacts, aggregates errors, and emits comparison_review_hashes for R02 prior_comparisons. submit runs the same preflight, generates and binds selfcheck_report when required, and --render adds the author view",
                      "artifact_templates": "start WORK --prepare returns the task packet and writes drafts/<node>/result.json and every JSON starter with frozen hashes filled; to_fill lists what remains. template WORK --role ROLE [--out PATH] writes one starter",
                      "render_review": "render WORK [--node NODE] writes decision-first Markdown from frozen artifacts to stdout without altering state",
                      "review": "supply --delivery-id captured when showing that delivery; record the actual human reply; name choices with --select DECISION=OPTION and the R02 value focus with --focus ID[,ID] [--focus-reason TEXT] (or --selection-file); --prefer RULE records a confirmed preference; --preferences-file/--confirm-preferences capture reusable author preferences",
                      "planning_scope": "init [--author-voice ...] [--seed NOTE] runs full planning with the ladder contract and compact cadence by default; --legacy-v1 keeps the previous contract and strict cadence, --cadence overrides the cadence. At R04 every option needs five assessments and a strengthening_plan. plan-task --task TASK --goal TEXT [--compact] selects focused principles (including diagnose, figures/carrier allocation, xray and revise). Task shaping returns a four-step contract, diagnose returns bridge/reflex/ruler diagnostics, figures returns carrier_checklist, and review provides a manuscript review brief. These calls do not create workflow state.",
                      "cadence": "init --cadence compact groups author reviews into four checkpoints (R01-R02, R03-R05, every R06, every R07 with R08). Inside a checkpoint the agent continues on deliveries whose decisions have one option or one marked recommended:true; review --delivery-id <checkpoint id> records one reply for all, with --select NODE.DECISION=OPTION, --node to revise one member, and --authorize-writing at the section-plan checkpoint. A choice that differs from the recommendation makes later deliveries stale. strict keeps one review per delivery",
                      "venue_conventions": "Contested conventions (limitations form, future work, abstract numbers and shape, intro shape, related-work position, section titles, citation style, paragraph length, informal theorem, figure 1, voice) are decided per target: current official sources that `sets` a value, then the majority of full-text exemplar `observations`, then an archetype value, then the default in config/venue-conventions.json. The controller derives and freezes venue_conventions at R03 under the ladder contract; never write it by hand. Save the plan-task --task venue venue_conventions_record object as JSON for --conventions FILE in audit, selfcheck, revise-draft or plan-task",
                      "value_focus": "R02 explicit author selection precedes mainlines; author_focus carries selected content/reason/version to later packets and requests; old workdirs reopen R02 --adopt-value-focus",
                      "packet_recovery": "same-ID attach with fewer lines; detach excerpt while retaining source hash; retire-input --path OLD --reason TEXT after reopening to explicitly retire a moved/deleted input, then attach its replacement. No automatic task splitting.",
                      "architecture_changes": "reopening R05 or an earlier dependency retires writing nodes and revokes old unit writing authority; authorize --unit all|UNIT [--author-voice ...] authorizes after the new architecture is approved",
                      "provider_versions": "bind before task; --resource pins each selected provider file; changed versions require reopen/rebind",
                      "manuscript_audit": "audit --existing WORK --entry main.tex [--review [--goal GOAL]] [--hygiene] [--ladder [--aux FILE] [--all-findings]] [--wording [--terms FILE]] or --spec SPEC [--previous]",
                      "decision_cards": "Under craft_contract 2, an R04 placement outside main or with change add|remove answers boundary.required/extension/self_defeating (yes|no|n/a with a one-line reason) and carries card {recommendation, rule, tradeoff{benefit,risk,wording}, options[{where,label}]}; adding to main needs required=yes. submit derives the card choices; an unanswered card keeps its recommendation. revise-draft --decisions FILE puts cards in the pass-1 plan",
                      "selfcheck_and_revise_draft": "selfcheck WORK [--draft FILE] [--retelling FILE] [--visual-checks FILE] runs layer checks and binds report_sha256; revise-draft SOURCE_ROOT --entry main.tex [--compact] [--passes FILE] plans or verifies the four-pass revision flow with check-edit --pass skeleton|displays|paragraphs|sentences",
                      "rebuttal_audit": "audit-rebuttal WORK --spec SPEC uses exact R08 deliveries; --existing uses pinned source-root drafts",
                      "publication": "publication --task TASK [--record JSON] validates scoped decision metadata. "
                                     "Invited audit validates --review-intake JSON before resolving the reviewed bundle.",
                      "relocation": "copy records and project files, run relocate --project-root NEW [--provider CAPABILITY=PATH], then add --apply after PASS",
                      "capability_request": "request --capability CAP --goal TEXT --material-id ID --output-role supporting_note --output notes/result.json [--blind] [--image PATH]; emits a small handoff, never executes a model/skill or approves",
                      "unit_plan": {"plans": {"architecture_option_id": {"units": [{"id": "intro", "title": "Introduction"}], "order": "all_plans_first"}}},
                      "limits": "record validation is not human authentication or scientific validation; packet budget cannot clear host context"}
        elif args.command == "publication":
            result = publication_command(args)
        elif args.command == "plan-task":
            result = plan_command(args)
        elif args.command == "discover" and args.stateless:
            if CONFIG_ERROR:
                raise WorkflowError(CONFIG_ERROR)
            proj = args.project_root.expanduser().resolve() if args.project_root else None
            capabilities = ([args.capability] if args.capability
                            else [k for k, v in CAPS.items() if isinstance(v, dict)])
            result = {"mode": "stateless",
                      "capabilities": [discover(c, args.root, project_root=proj) for c in capabilities],
                      "executed": False}
        else:
            if CONFIG_ERROR:
                raise WorkflowError(CONFIG_ERROR)
            if args.work is None:
                raise WorkflowError(args.command + " requires a WORK directory (or --stateless for discover)")
            work = args.work.expanduser().resolve()
            if invited is not None and work != args.work.expanduser().absolute():
                raise WorkflowError("invited audit must use the declared canonical bundle path")
            if args.command == "init":
                result = init(work, args.project_root.expanduser().resolve(),
                              author_voice=args.author_voice, ladder_v2=args.ladder_v2,
                              intro_order_reason=args.intro_order_reason, review_cadence=args.cadence,
                              legacy_v1=args.legacy_v1, seed=args.seed)
            elif args.command == "first-draft":
                import first_draft

                result = first_draft.run(work, args.source, load(args.spec) if args.spec else None, args.entry,
                                         load(args.conventions) if args.conventions else None,
                                         load(args.readback) if args.readback else None, goal=args.goal)
                if args.compact:
                    result = first_draft.compact(result)
            elif args.command == "revise-draft":
                terms_data = load(args.terms) if args.terms else None
                passes_spec = load(args.passes) if args.passes else None
                result = revise_draft.run_revise_draft(
                    work, args.entry, aux_path=args.aux, terms=terms_data,
                    passes_spec=passes_spec, out_dir=args.out_dir, severity_threshold=args.severity,
                    conventions=load(args.conventions) if args.conventions else None,
                    decisions=load(args.decisions) if args.decisions else None,
                    compact=args.compact, readback=review_trace.read_record(args.readback, load),
                    goal=args.goal, section=args.section, contributions=args.contribution, domains=args.domain,
                )
            elif scoped_audit(args):
                result = audit_manuscript(None, work, args)
                if invited is not None:
                    result["review_intake"] = invited
            elif args.command == "audit-rebuttal" and args.existing:
                result = rebuttal_audit.audit_existing(work, load(args.spec))
            elif args.command == "template":
                state_file = work / "workflow-state.json"
                result = template_artifact(load(state_file) if state_file.exists() else None, work, args)
            elif args.command == "check-edit":
                result = edit_scope.check_files(work, args)
            elif args.command in MUTATIONS or (args.command == "relocate" and args.apply):
                with locked(work):
                    state = load(work / "workflow-state.json")
                    result = mutate(state, work, args)
                    if args.command not in {"reopen", "relocate"}:
                        ensure(state, work)
                    write(work / "workflow-state.json", state)
            else:
                state = load(work / "workflow-state.json")
                if args.command == "relocate":
                    result = relocation(state, work, args)
                elif args.command == "audit-rebuttal":
                    result = rebuttal_audit.audit(state, work, load(args.spec))
                elif args.command == "audit":
                    result = audit_manuscript(state, work, args)
                elif args.command == "selfcheck":
                    result = run_selfcheck_cmd(state, work, args)
                elif args.command == "status":
                    result = route(state, work)
                elif args.command == "packet":
                    result = packet(state, work, args.max_chars)
                elif args.command == "request":
                    result = packet(state, work, args.max_chars, request={
                        "capability": args.capability, "goal": args.goal, "materials": args.material_id,
                        "role": args.output_role, "output": args.output,
                        "blind": args.blind, "images": args.image})
                elif args.command == "form":
                    result = form(state, work)
                elif args.command == "validate":
                    result = validate_result(state, work, args.result)
                elif args.command == "render":
                    print(render_review(state, work, args.node), end="")
                    return 0
                elif args.command == "discover":
                    ensure(state, work)
                    nid = next_id(state)
                    capabilities = [args.capability] if args.capability else (
                        active_caps(state, get_node(state, nid)["round"]) if nid else [])
                    result = {"capabilities": [discover(c, args.root, project_root=state["project_root"])
                                               for c in capabilities], "executed": False}
        # A task packet is size-budgeted ("chars"), so its guidance comes from status instead.
        if (args.command in NEXT_STEP_COMMANDS and isinstance(result, dict) and "chars" not in result
                and "next_steps" not in result and "error" not in result):
            result["next_steps"] = workflow_next_steps(work, args.command, result, getattr(args, "result", None))
        if args.command == "audit" and args.render_md and result.get("manuscript_access") != "blocked":
            print(review_render.render_audit_response(result), end="")
            return 0
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get("record_check") == "FAIL" or result.get("ok") is False else 0
    except (OSError, ValueError, KeyError, TypeError, RecursionError, StopIteration) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2



if __name__ == "__main__":
    raise SystemExit(main())
