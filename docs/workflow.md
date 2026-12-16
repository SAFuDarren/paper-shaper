# How the author and AI work together

[Back to the README](../README.md) · [中文](workflow.zh-CN.md)

**AI turns complex materials into work you can assess and use. The author decides what matters, how the argument unfolds, where to spend the reader's attention and how to express it. Review concrete work at each step, then move forward.** The controller saves progress, sources and decisions so the work is easy to resume.

## From project materials to the final manuscript

```mermaid
---
config:
  theme: base
  look: classic
  layout: dagre
  themeCSS: ".edgeLabel rect, .labelBkg { opacity: 1 !important; }"
  themeVariables:
    fontFamily: 'Arial, "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif'
    fontSize: 16px
    primaryColor: '#ffffff'
    primaryTextColor: '#24292f'
    primaryBorderColor: '#8c959f'
    lineColor: '#8c959f'
    textColor: '#24292f'
    edgeLabelBackground: '#f6f8fa'
  flowchart:
    htmlLabels: false
    nodeSpacing: 24
    rankSpacing: 24
    padding: 12
    wrappingWidth: 180
    curve: linear
---
flowchart LR
    A["Sources & goal<br/>Author: set goal<br/>AI: read project"]
    B["Evidence map<br/>Author: check facts<br/>AI: trace results"]
    C["Argument & plan<br/>Author: decide<br/>AI: offer options"]
    D["Section cycle<br/>Author: write, review<br/>AI: support"]
    E["Final paper<br/>Author: finalize<br/>AI: checks"]

    A --> B --> C
    C -->|Agree| D
    D -->|Done| E
    D -.->|Replan| C
    E -.->|Revise| D
```

Confirm the value focus after the evidence inventory, then compare mainlines. Each later task and specialist request carries the selected results, your supplied reason and the review version. Review each delivery, carry your decisions forward, and return to the relevant step for revisions. Start with the argument and outline, then choose support for each unit: feedback on your own writing, expression support, or an AI draft you authorize.

## Inputs, deliveries and decisions at every stage

AI first checks the supplied project and accessible sources. The author provides still-missing information, preferences and decisions. Each approval refers to a specific delivery version.

| Stage | What the author provides | What AI acquires and does | Concrete delivery | What the author decides |
| --- | --- | --- | --- | --- |
| **R01 Set the goal** | Project entry, unavailable constraints and target preferences; the target may be undecided | Read the project and existing results; compare journals, conferences or provisional categories, checking year, track and article type | **Goal brief:** purpose, reader, target or provisional category, scope, constraints, unknowns and when to revisit them | Choose the goal, audience and scope; set a time to revisit a provisional target |
| **R02 Evidence and value analysis** | Still-missing private materials, authoritative versions where sources conflict, corrections to AI's understanding; explicit choice of value priorities | Read definitions, proofs, implementation, inputs/outputs, results, figures and references; separate proved, finite-instance, empirical, conditional and unresolved claims; apply the `rigor` checklist (cross-interface bridges, barrier vs. execution, leakage checks, false isomorphism, destructive controls) | **Project brief, evidence map, references and value cards:** results, reasoning chain, checks and gaps; source index, candidate dispositions and relationship records for program checks | Confirm that the research is understood accurately, without omissions or overclaims; assess gaps and explicitly select priorities before mainline planning; AI recommendations stay separate |
| **R03 Study the target and examples** | Unavailable internal requirements and preferences about exemplar practices | Check current official rules; analyze a few complementary relevant papers and their argument, results, figures and technical organization | **Requirements, exemplar analysis and proposed principles:** dated sources, transferable practices and relevant differences; distinguish rules, observations and AI advice | Choose which practices and principles to adopt; confirm the applicable official requirements |
| **R04 Choose the central argument** | Choose the mainline, example and scope within the confirmed priorities | Build on the inherited author focus; compare evidence-backed narratives, reader relevance, the precise advance over prior work, emphasis, tradeoffs and gaps | **Mainline options and recommendation:** question, claims, result/step IDs and comparison; offer the options that the evidence supports | Select the central contribution, argument, example and claim scope; AI may recommend, the author chooses |
| **R05 Plan structure and emphasis** | Choices about pacing, main text/appendix, space and unit order | Define each section's question, role, entry/exit understanding, claims and evidence; allocate prose, tables, data figures, and schematics with `craft-carrier` (including the 3-second figure litmus test); check coverage, repetition and space | **Outline, emphasis map and unit plan:** expand, explain, summarize, append or omit, with reasons; units and processing order | Choose the structure, where to slow down or move quickly, and all plans first versus a section cycle |
| **R06 Plan each section** | Judgment about this unit's content, order and depth; optional spoken ideas, examples or expression preferences | Read only this unit's necessary definitions, results, proofs, implementation, figures and references; assign each evidence block's primary carrier (`craft-carrier`) and order the content blocks | **This unit's writing route:** questions, required content, explanation order, evidence/citations, terms, figure roles, expansion/compression prompts and gaps, ready to guide the author’s writing | Approve what belongs here, the explanation order and depth; approval binds only this version of this unit |
| **R07 Write together, when authorized** | An explicit unit and support mode; text or spoken material for author-writing feedback | Use the approved section plan and adjacent text; give feedback, expression support or a scoped draft; identify material changes | **This unit's text or feedback**, preserving the approved contribution, structure, emphasis and scientific conditions | Review meaning, depth, voice and wording; the author decides the final expression |
| **R08 Review the manuscript** | Judgment about overall value, emphasis, reading experience and completion | Check content, structure, citations, language and target fit; report actual coverage and unchecked items; perform applicable format/render checks | **Manuscript and check results:** actual checks, remaining issues and where to return | Decide to finish or revise, then arrange submission |

## The same review loop at every stage

Each review packet contains **the actual work, supporting sources, changes and open items, and decisions to make**. When presenting the frozen packet, retain its `delivery_id` with the presentation. Use it with `review --delivery-id` for either choice or revision. If the reply's version is unclear, present the pending delivery for a new decision. Each resubmission gets its own identifier. Resume packets carry the latest revision request and previous delivery references; later writing and final review include references to approved texts and registered author inputs. When upstream choices need to change, the author confirms the change and its scope, then `reopen` brings the affected work back into the process.

## Work one part at a time

The R05 `unit_plan` names the units and their order. A unit can be a section or another explicit scope. Choose a working pace and support mode that suits each unit.

The default `plan_only` mode delivers all section plans. When ready to write together, the author chooses units and support modes and records explicit authorization with `authorize`. The controller advances through that agreed scope and keeps the remaining units available for a later decision.

## Review an existing manuscript

For a request to find problems in a draft, start with [the read-only review](../references/manuscript-audit.md#read-only-manuscript-review). Use the returned review principles to assess the draft. The following loop applies when the author also requests a bounded revision.

## Lightweight loop for an existing LaTeX draft

When a project already has a working LaTeX manuscript and needs focused shaping or pre-submission revision without initializing the full R01–R08 workflow state, run the 3-step stateless loop:

1. **Diagnose**: load only the needed evaluation, diagnostic, or carrier/writing principles with `plan-task --task TASK --goal ... [--contribution TYPE] [--domain DOMAIN]` (for example `diagnose` for cross-interface bridges and destructive controls, or `figures` for `craft-carrier` and `carrier_checklist`), then run `audit <draft-root> --existing --spec audit.json --hygiene [--double-blind]` to snapshot source files, check selected passages/numbers/runs/citations, and surface unresolved refs, draft markers, or anonymity leaks.
2. **Apply bounded edits**: after author approval of the exact change scope, verify local revisions with `check-edit <draft-root> --before OLD --after NEW --lines FIRST:LAST` (or `--target-begin`/`--target-end`) so untouched text stays intact.
3. **Incremental re-audit and delivery lock**: run `audit <draft-root> --existing --spec audit.json --previous report1.json [--hygiene]` to re-check only changed passages and verify that the compiled PDF matches the declared `source_sha256`.

## Where specialist skills fit

Search, paper reading, citation verification, writing, figures, review and document output are optional capabilities. Give the selected skill **the current goal, necessary materials and one defined output**. Bring its result into the current delivery and use the same author review. Each specialist works toward the approved goal and returns the requested result. If it identifies a reason to revisit an earlier decision, it brings that recommendation to the author.

For example, bind an installed anti-defensive-writing skill as `narrative-review` at R04 or R06. The host AI executes the bounded `request` and includes its output in the stage’s `artifacts`. Add bindings before `start`; use `reopen` when adding one during a working task.

```sh
python3 scripts/framework.py discover --stateless
python3 scripts/framework.py plan-task --task shaping --goal "..." --discover-skills
python3 scripts/framework.py bind ./paper-work \
  --capability paper-reading \
  --from-discovered nature-paper-card \
  --hint "Analyze only the requested paper and return a reference card."
```

For a scoped figure task, run `plan-task --task figures --goal "..." --discover-skills`. For figure selection, use the returned criteria to connect the intended claim and evidence to the display. If the user asks for a finished figure, give the selected provider the data, claim and checks, then inspect its rendered output. The discovery result includes `scientific-figure-workflow` when installed.

For a scoped venue assessment, use the official criteria and a comparable article for the submission type. The [scoped evidence check](../references/planning-records.md#scoped-venue-evidence) marks candidates with missing or conflicting source evidence provisional. `plan-task --task venue --goal "..." --venue-type TYPE` provides archetype starting values. Save the `venue_conventions_record` JSON object as a file and pass it with `--conventions FILE` to downstream tasks. The compact `venue_conventions` view summarizes the resolved conventions. Writing, figures, review and revision also accept `--venue-type` for starting values, keeping their own principles. An explicit `--conventions` record takes precedence.

Use `bind --resource relative/path` once per additional provider file used alongside the entry. An entry-only binding covers only the entry; reopen and rebind to adopt changed provider bytes. Providers are optional and replaceable, with their own licenses and instructions.

## Controller walkthrough (R01–R08)

These commands work from the repository root as a smoke check. For real work, pass your project's root and a work directory outside the public source tree.

```sh
python3 scripts/framework.py doctor
python3 scripts/framework.py init ./paper-work --project-root .
python3 scripts/framework.py start ./paper-work --prepare
```

Every workflow response carries `next_steps`: runnable commands in order, with only the author's reply or your file paths left as listed placeholders. `start --prepare` writes `drafts/<node>/` with `result.json` and each JSON starter, frozen hashes and IDs already filled; `to_fill` lists what remains. Fill those, then:

```sh
python3 scripts/framework.py submit ./paper-work --result ./paper-work/drafts/R01/result.json --render
```

`submit` runs the same preflight as `validate`, fills null `research_map_sha256` and `manuscript_sha256` fields from sibling draft artifacts, generates and binds the self-check report when the contract requires one, and `--render` returns the author view.

R03–R08 task packets under craft contract 2 carry a `craft_checklist` with rule IDs and up to 12 lines for the current stage. When the budget limits inline items, follow `more` to the cited rules. The IDs and recovery reference are reserved before optional content. Rerun the same `packet` with a larger `--max-chars` to recover omitted templates with the same unit and venue context. `revise-draft` returns one checklist per pass.

New work directories use the ladder contract and the **compact cadence**: the author answers at four checkpoints (goal and focus; paper plan and skeleton; section plans and writing permission; the finished manuscript). Inside a checkpoint the agent continues on deliveries whose decisions have one option or one marked `"recommended": true`. Show `render` to the author and record the reply once with `review --delivery-id <checkpoint id> --decision approve|revise --message-ref ... --quote ...`. Name choices with `--select DECISION=OPTION` (or `NODE.DECISION=OPTION`), the R02 value focus with `--focus ID[,ID] [--focus-reason ...]`, author rules with `--prefer`, and writing permission at the section-plan checkpoint with `--authorize-writing`. A choice other than the recommended one marks the deliveries built on it stale for redoing. `init --cadence strict` keeps one review per delivery; `--legacy-v1` keeps the previous contract. `help` lists the core commands and `help --advanced` everything else.

## Understand complex projects & keep context focused

Before proposing mainlines, R02 produces a project brief, a source-indexed research map (`references/research-records.md`), a reasoning chain, and value cards separating baseline, advance, value case, and scope costs. The controller checks source versions, candidate dispositions, cross-record references, derivation cycles, and declared gaps. Existing legacy work directories preserve their recorded contract; use `reopen --node R02 --adopt-value-focus` to adopt explicit value-focus tracking.

- `packet` includes only the current stage, relevant approved summaries and decisions, selected material excerpts, and active capabilities.
- The default packet budget is **8,000 characters** (not tokens). Required content exceeding the limit raises an explicit error; optional omissions are listed.
- `attach` selects source files and line ranges; `detach` drops an excerpt while keeping its source hash; `retire-input` retires a moved/deleted input after `reopen` so its historical hash stays intact.

## Bounded edits & relocating a project

Check explicit revision bounds on work-relative paths with `check-edit WORK --before OLD --after NEW`:

- Repeat `--lines FIRST:LAST` to restrict edits to baseline line ranges; add `--require-text` / `--forbid-text` for whole-file assertions.
- Supply `--target-begin`, `--target-end`, and `--target-require-text` / `--target-forbid-text` to verify wording inside unique whole-line markers.
- For a writing or manuscript delivery, pass `--edit-spec` to `start` (`version: "1"`, `node`, `role`, `sha256`, `begin`/`end` markers, and optional `require`/`forbid` lists).

To resume after moving a project, copy the project and work directory preserving internal paths, preview with `relocate ./paper-work --project-root ./moved-project` (adding `--provider CAPABILITY=PATH` for moved skills), and run again with `--apply` once the preview passes.

The controller maintains records, versions and workflow order; the author reviews the research and expression. This page and its diagrams explain the collaboration. Stage contracts live in [`config/stages.json`](../config/stages.json); ordering and state checks are implemented by [`scripts/framework.py`](../scripts/framework.py) and [`scripts/workflow_state.py`](../scripts/workflow_state.py). During use, the agent loads the materials needed for the current stage to keep context focused.
