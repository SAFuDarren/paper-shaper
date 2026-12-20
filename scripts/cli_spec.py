"""Command-line parser and the core command list."""
import argparse
from pathlib import Path
import re
from publication_tasks import TASKS as PUBLICATION_TASKS
import planning_tasks
import editorial
import artifact_templates
import cadence
from workflow_base import STAGES


CORE_COMMANDS = {
    "first-draft": "guide an agent through an authorized preview and verify its evidence records",
    "plan-task": "focused principles or a light shaping discussion, without creating a workflow",
    "init": "create a work directory for the full paper workflow (--seed carries an agreed discussion)",
    "status": "where the workflow stands, with next_steps to run",
    "start": "start the current task; --prepare returns its packet and writes its draft folder",
    "submit": "self-check and freeze a delivery for the author; --render returns the author view",
    "review": "record the author's reply to the delivery or checkpoint shown",
    "authorize": "record the author's permission to write",
    "revise-draft": "four-pass revision of an existing LaTeX draft",
    "audit": "review an existing draft with --existing --review --entry main.tex, or choose individual checks",
}



def add_evidence_scope(parser):
    parser.add_argument("--section", type=editorial.section_name, choices=editorial.SECTIONS,
                        help="focus on one unit; recognizable names such as introduction also work")
    parser.add_argument("--contribution", choices=planning_tasks.CONTRIBUTIONS, action="append", default=[])
    parser.add_argument("--domain", action="append", default=[], metavar="DOMAIN",
                        help="repeatable evidence lens: " + ", ".join(planning_tasks.DOMAINS))


def parser(*, prog=None):
    p = argparse.ArgumentParser(prog=prog, description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ["init", "doctor", "status", "packet", "request", "start", "form", "validate", "template", "render", "attach", "detach", "retire-input", "submit", "review", "reopen", "authorize", "bind", "discover", "relocate", "check-edit", "audit", "audit-rebuttal", "selfcheck", "revise-draft", "first-draft", "help"]:
        s = sub.add_parser(name)
        s.add_argument("work", type=Path, nargs="?" if name in {"help", "doctor", "discover"} else None)
        if name == "help":
            s.add_argument("--advanced", action="store_true", help="list every command and detailed contracts")
        if name == "init":
            s.add_argument("--project-root", type=Path, default=Path.cwd())
            s.add_argument("--author-voice", choices=["bounded_ai_draft", "author_drafts", "expression_support"],
                           help="default writing method for voice-sensitive units (abstract, intro, section leads)")
            s.add_argument("--ladder-v2", action="store_true",
                           help="accepted for compatibility; the ladder contract is the default for new directories")
            s.add_argument("--legacy-v1", action="store_true",
                           help="previous contract: no ladder gates or self-check binding, strict cadence")
            s.add_argument("--seed", help="project-relative note from an agreed discussion, attached to R01")
            s.add_argument("--intro-order-reason", help="explicit author reason to write intro/abstract before body units")
            s.add_argument("--cadence", choices=list(cadence.CADENCES),
                           help="strict: one review per delivery; compact: four author checkpoints")
        if name == "start":
            s.add_argument("--max-chars", type=int, default=None)
            s.add_argument("--edit-spec", type=Path)
            s.add_argument("--emit-packet", action="store_true")
            s.add_argument("--emit-form", action="store_true")
            s.add_argument("--prepare", action="store_true",
                           help="return the task packet and write drafts/<node>/ with result.json and JSON starters; never overwrites files")
        if name in {"packet", "request"}:
            s.add_argument("--max-chars", type=int, default=None)
        if name == "first-draft":
            s.add_argument("--goal", help="carry the requested deliverable and constraints into the brief")
            s.add_argument("--compact", action="store_true", help="omit repeated passages after drafting")
            s.add_argument("--source", action="append", default=[], help="pin a root-relative evidence file for a new brief")
            s.add_argument("--spec", type=Path, help="completed author-requested preview brief")
            s.add_argument("--entry", help="check the written root-relative LaTeX preview against the brief")
            s.add_argument("--readback", type=Path, help="review record bound to the current preview and brief")
            s.add_argument("--conventions", type=Path, help="previously derived venue conventions")
        if name == "audit-rebuttal":
            s.add_argument("--spec", type=Path, required=True)
            s.add_argument("--existing", action="store_true", help="audit explicit hashed drafts without workflow state")
        if name in {"audit", "revise-draft"}:
            s.add_argument("--readback", type=Path, help="located reviewer checks for this draft (JSON file or - for stdin)")
        if name == "audit":
            s.add_argument("--review-role", choices=["author", "invited"], default="author",
                           help="invited review requires a scoped intake before reading the bundle")
            s.add_argument("--review-intake", type=Path, help="invited-review metadata and policy record")
            s.add_argument("--spec", type=Path, help="audit specification JSON (optional with --existing --entry)")
            s.add_argument("--entry", help="root-relative .tex entry for mechanical-only --existing checks without --spec")
            s.add_argument("--previous", type=Path)
            s.add_argument("--existing", action="store_true", help="treat WORK as a draft source root; no workflow state")
            s.add_argument("--review", action="store_true",
                           help="with --existing, run standard scans and attach a scoped review brief")
            add_evidence_scope(s)
            s.add_argument("--goal", help="carry the requested review focus and constraints (requires --review)")
            s.add_argument("--hygiene", action="store_true", help="run read-only LaTeX ref/cite/draft-marker hygiene scan")
            s.add_argument("--double-blind", action="store_true", help="include double-blind anonymity leakage scan (implies --hygiene)")
            s.add_argument("--notation", help="project-relative notation ledger; implies --hygiene")
            s.add_argument("--build-log", help="project-relative log from an existing TeX build")
            s.add_argument("--max-pages", type=int, help="page limit to compare with --build-log")
            s.add_argument("--ladder", action="store_true", help="extract compression ladder and measure reader cost (advisory)")
            s.add_argument("--aux", help="project-relative .aux file from an existing TeX build for page positions")
            s.add_argument("--all-findings", action="store_true", help="return all ladder-scan findings instead of only the top N")
            s.add_argument("--wording", action="store_true", help="run read-only terminology, claim-wording, and style lint (advisory)")
            s.add_argument("--terms", type=Path, help="optional local terms JSON file for --wording")
            s.add_argument("--render-md", action="store_true", help="display a claim-versus-passage or ladder Markdown view")
            s.add_argument("--conventions", type=Path, help="venue_conventions JSON for drafts outside a workflow")
            s.add_argument("--compact", action="store_true", help="return compact review_brief and trimmed ladder summary (requires --review)")
        if name == "check-edit":
            s.add_argument("--before", required=True, help="original file relative to work")
            s.add_argument("--after", help="revised file relative to work, optional for source-only --readback")
            s.add_argument("--readback", type=Path,
                           help="local JSON with dependencies and/or preserve literals for check-edit")
            s.add_argument("--lines", action="append", default=[], metavar="FIRST:LAST",
                           help="allow changes within these inclusive source lines (1-based, repeatable)")
            for option in ("require-text", "forbid-text", "target-require-text", "target-forbid-text"):
                s.add_argument("--" + option, action="append", default=[])
            s.add_argument("--target-begin")
            s.add_argument("--target-end")
            s.add_argument("--pass", dest="revision_pass",
                           choices=["1", "2", "3", "4", "skeleton", "displays", "paragraphs", "sentences"],
                           help="verify edits stay within the named four-pass revision boundary")
        if name == "revise-draft":
            add_evidence_scope(s)
            s.add_argument("--goal", help="carry the requested revision scope and constraints")
            s.add_argument("--entry", required=True, help="root-relative main .tex entry file")
            s.add_argument("--aux", help="optional root-relative .aux file for page positions")
            s.add_argument("--terms", type=Path, help="optional local terms JSON for wording lint")
            s.add_argument("--passes", type=Path,
                           help="full-manuscript pass files as JSON; use plan-task for scoped text")
            s.add_argument("--out-dir", type=Path, help="optional directory to write revised draft and per-pass diffs")
            s.add_argument("--severity", choices=["high", "medium", "low"], default="medium")
            s.add_argument("--conventions", type=Path, help="venue_conventions JSON (defaults apply otherwise)")
            s.add_argument("--decisions", type=Path, help="proposed keep/move/drop changes with decision cards for pass 1")
            s.add_argument("--compact", action="store_true", help="return concise ladder/selfcheck summaries alongside candidates, repair_plan and pass_checklists")
        if name == "request":
            s.add_argument("--capability", required=True)
            s.add_argument("--goal", required=True)
            s.add_argument("--material-id", action="append", default=[])
            s.add_argument("--output-role", required=True)
            s.add_argument("--output", required=True)
            s.add_argument("--blind", action="store_true", help="omit inherited project context; include only the layer under test")
            s.add_argument("--image", action="append", default=[], help="rendered display image path to include in a blinded cold-reader request")
        if name == "selfcheck":
            s.add_argument("--node", help="target workflow node (defaults to current node)")
            s.add_argument("--draft", help="project-relative LaTeX entry to scan")
            s.add_argument("--aux", help="project-relative .aux file for page positions")
            s.add_argument("--visual-checks", type=Path, help="JSON file of visual-check record(s)")
            s.add_argument("--retelling", type=Path, help="JSON file of cold-reader retelling readings")
            s.add_argument("--severity", choices=["high", "medium", "low"], default="medium")
            s.add_argument("--out", help="WORK-relative path to write the self-check report JSON")
            s.add_argument("--conventions", type=Path, help="venue_conventions JSON overriding the frozen R03 record")
            s.add_argument("--residual-reasons", type=Path,
                           help='JSON {"<radar family>": "reason"} keeping flagged tone hits of that family (#92)')
        if name == "attach":
            s.add_argument("--path", required=True)
            s.add_argument("--material-id", required=True)
            s.add_argument("--start", type=int)
            s.add_argument("--end", type=int)
            s.add_argument("--optional", action="store_true")
            s.add_argument("--note", default="")
        if name == "detach":
            s.add_argument("--material-id", required=True)
        if name == "retire-input":
            s.add_argument("--path", required=True)
            s.add_argument("--reason", required=True)
        if name in {"submit", "validate"}:
            s.add_argument("--result", type=Path, required=True)
        if name == "submit":
            s.add_argument("--render", action="store_true", help="include the author review Markdown in the response")
        if name == "template":
            s.add_argument("--role", choices=artifact_templates.ROLES, required=True)
            s.add_argument("--requests", help="rebuttal: root-relative text with complete editor and reviewer requests")
            s.add_argument("--before", help="rebuttal_existing: source-relative original LaTeX draft")
            s.add_argument("--after", help="rebuttal_existing: source-relative revised LaTeX draft")
            s.add_argument("--out", help="create a new WORK-relative JSON file")
        if name == "render":
            s.add_argument("--node", help="explicit frozen node, for example R04 or R08")
        if name in {"review", "authorize"}:
            s.add_argument("--message-ref", required=True)
            s.add_argument("--quote", required=True)
        if name == "review":
            s.add_argument("--decision", choices=["approve", "revise"], required=True)
            s.add_argument("--delivery-id", help="required identifier from the delivery shown to the author")
            s.add_argument("--selection-file", type=Path)
            s.add_argument("--preferences-file", type=Path, help="optional author_preferences JSON to propose or confirm")
            s.add_argument("--confirm-preferences", action="store_true", help="confirm pending/supplied author preferences")
            s.add_argument("--select", action="append", default=[], metavar="DECISION=OPTION[,OPTION]",
                           help="record the author's choice inline; repeatable")
            s.add_argument("--focus", metavar="ID[,ID]", help="R02 value focus the author explicitly chose")
            s.add_argument("--focus-reason", help="the author's stated reason for the value focus")
            s.add_argument("--prefer", action="append", default=[], metavar="RULE",
                           help="record a confirmed author preference from this reply; repeatable")
            s.add_argument("--node", help="checkpoint member to revise (default: the last one)")
            s.add_argument("--authorize-writing", action="store_true",
                           help="at the section-plan checkpoint, also record writing permission for all units")
        if name == "reopen":
            s.add_argument("--node", required=True)
            s.add_argument("--reason", required=True)
            s.add_argument("--adopt-value-focus", action="store_true")
        if name == "authorize":
            s.add_argument("--unit", required=True)
            s.add_argument("--method", choices=["author_drafts", "expression_support", "bounded_ai_draft"])
            s.add_argument("--author-voice", choices=["bounded_ai_draft", "author_drafts", "expression_support"],
                           help="update project author_voice setting for voice-sensitive units")
        if name == "bind":
            s.add_argument("--capability", required=True)
            s.add_argument("--entry", help="explicit path to the selected skill's SKILL.md")
            s.add_argument("--from-discovered", help="resolve an installed skill by folder name from searched skill roots")
            s.add_argument("--root", action="append", default=[], help="extra skill search root for --from-discovered")
            s.add_argument("--resource", action="append", default=[], help="relative provider file to freeze")
            s.add_argument("--hint", default="only the current task; no full pipeline or approval authority")
            s.add_argument("--stage", choices=[r for r in STAGES if re.fullmatch(r"R\d\d", r)])
            s.add_argument("--required", action="store_true")
        if name == "relocate":
            s.add_argument("--project-root", type=Path, required=True)
            s.add_argument("--provider", action="append", default=[], help="repoint CAPABILITY=PATH")
            s.add_argument("--apply", action="store_true")
        if name == "discover":
            s.add_argument("--capability")
            s.add_argument("--root", action="append", default=[])
            s.add_argument("--stateless", action="store_true", help="discover installed skills without a workflow directory")
            s.add_argument("--project-root", type=Path, help="optional project root to include with --stateless")
    publication_parser = sub.add_parser("publication", help="check metadata for review and publication decisions")
    publication_parser.add_argument("--task", choices=PUBLICATION_TASKS, required=True)
    publication_parser.add_argument("--record", type=Path, help="local decision metadata JSON, without manuscript text")
    publication_parser.add_argument("--version-id", help="expected draft or publication version identifier")
    publication_parser.add_argument("--rebuttal-report", type=Path,
                                    help="current audit-rebuttal JSON report for a public reply")
    publication_parser.add_argument("--target-sha256", help="current revised manuscript digest for a public reply")

    scoped = sub.add_parser("plan-task", help="select focused principles or a stateless shaping contract")
    scoped.add_argument("--task", choices=planning_tasks.TASKS, required=True)
    scoped.add_argument("--goal", required=True)
    add_evidence_scope(scoped)
    scoped.add_argument("--draft-file", type=Path,
                        help="check a single written/revised section in a UTF-8 .txt or plain .md file")
    scoped.add_argument("--review-role", choices=["author", "invited"],
                        help="explicit review role when a goal is ambiguous")
    scoped.add_argument("--publication-task", choices=PUBLICATION_TASKS,
                        help="explicitly request a scoped publication decision packet")
    scoped.add_argument("--venue-type", action="append", default=[], metavar="TYPE",
                        help=("repeatable for " + ", ".join(planning_tasks.VENUE_CONTEXT_TASKS)
                              + "; choices: " + ", ".join(planning_tasks.VENUE_TYPES)))
    scoped.add_argument("--venue-evidence", type=Path,
                        help="check recorded official and exemplar sources for a scoped venue recommendation")
    scoped.add_argument("--conventions", type=Path,
                        help="venue_conventions JSON to apply; with --venue-type only, archetype starting values")
    scoped.add_argument("--compact", action="store_true",
                        help="return concise imperative principles and templates to save context tokens")
    scoped.add_argument("--discover-skills", action="store_true",
                        help="attach lightweight pointers to installed specialist skills matching this task")
    scoped.add_argument("--skill-root", action="append", default=[],
                        help="extra skill search root when --discover-skills is set")
    scoped.add_argument("--project-root", type=Path,
                        help="optional project root to scan when --discover-skills is set")
    return p
