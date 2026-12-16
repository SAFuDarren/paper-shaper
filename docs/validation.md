# Requirements and validation

[README](../README.md) · [中文说明](../README.zh-CN.md) · [Environment coverage](environment.md)

This framework coordinates an author's work with AI. It validates records, inputs, deliveries, choices and execution order. The author judges research value, scientific adequacy, emphasis and final expression. Passing the controller tests does not establish manuscript quality or publication readiness.

## Requirements mapped to the implementation

| Requirement | Where it is handled | Validation in this audit |
| --- | --- | --- |
| Understand the project before proposing prose | R01/R02 contracts: project, implementation, results, evidence and references | A fresh-session synthetic R02 trial produced a source-linked inventory and retained its uncertainty boundaries |
| Start from the article's purpose and publication target | R01 goal choice; R03 official requirements, dated sources and exemplar analysis | Contract inspection; the controller requires the declared output roles and a human selection, while content accuracy remains for review |
| Confirm value priorities before mainline planning | R02 evidence-linked value cards and explicit `value_focus`; R03–R08 and scoped requests inherit selected content/reason/version; R04 binds its central claim to that focus | Single-option approval still requires explicit focus; nonrecommended choices propagate; mismatched focus and disguised central claims are rejected; legacy work needs explicit adoption |
| Let the author decide structure and emphasis | R05 outline, pacing and architecture-linked unit plan | The selected frozen plan is checked against the live unit list and processing order |
| Plan what each section contains and how to explain it | R06 questions, content blocks, evidence, citations, explanation depth and writing prompts | Section packets retain approved evidence and target principles; writing and final-review packets index approved texts and registered author inputs |
| Review a concrete version before proceeding | Frozen receipt files, review delivery identifiers and approval snapshots | CLI regressions reject delayed approvals and revision requests for a different delivery, including a resubmission with identical content. Rejected decisions preserve the workflow and receipts. Existing awaiting reviews can be recovered through the CLI. |
| Default to planning | `plan_only`, section planning, explicit stop | A complete planning run creates no writing nodes and cannot start prose automatically |
| Authorize writing by unit and mode | Per-unit `author_drafts`, `expression_support` or `bounded_ai_draft` | Both planning-first and section-cycle schedules are exercised; authorization for one unit does not permit the next |
| Revisit decisions when inputs or scope change | `reopen`, dependency invalidation and authorization revocation | Architecture changes revoke old writing authority even if a unit ID is reused; the old record is retained |
| Recover after a registered file moves | Explicit `retire-input`, history preservation and replacement attachment | Deterministic regression plus a fresh-session old/new comparison using a synthetic relocated source |
| Keep the prompt small and capabilities replaceable | Short `SKILL.md`, current-stage `packet`, scoped `request`, optional bindings | Packet size is measured; overflows do not silently truncate; unrelated material/provider bodies are excluded |
| Work in ordinary Python environments | Standard-library controller, UTF-8 protocol, `doctor` and clean-environment smoke test | 18 CI configurations; exact environments and exclusions are described separately |

## Defects found and repaired

The pre-audit version passed its original 49 tests. Additional scenarios exposed issues those tests did not cover:

1. Reusing a unit ID after changing the architecture could retain an old writing authorization. Reopening R05 or its upstream now archives the old writing nodes and complete authorization records, and returns to planning mode.
2. A moved or deleted registered source could leave an active missing-file dependency with no public CLI recovery. `retire-input` now explicitly retires it after reopening, retaining its hash and excerpt metadata in history.
3. The live processing order could differ from the approved architecture while record checks still passed. It is now compared with the selected, frozen unit plan, without changing the approval-hash algorithm.
4. Whitespace-only review provenance was accepted. Review/authorization records and submitted summaries/checks now require nonblank strings.
5. A top-level JSON array could produce a traceback. Malformed-state and incomplete-installation diagnosis now return structured errors without rewriting the file.
6. Windows-style UTF-8 BOM JSON was rejected. Result manifests, selections and unit plans now accept it; Unicode paths and universal text newlines are exercised.

The [CI workflow](../.github/workflows/tests.yml) runs the regression suite and a fresh, pip-free virtual-environment smoke test. See the actual [workflow runs](https://github.com/SAFuDarren/paper-shaper/actions/workflows/tests.yml) for results; the matrix definition alone is not evidence of success.

## Research-record checks

New work directories set `research_contract: "1"`. R02 must supply a frozen source
inventory and research map alongside its readable evidence/reference deliveries.
R04 options bind to the exact R02 map hash and the same IDs shown to the author.
Existing work directories keep their recorded contract; old approval snapshots are
not rewritten. Removing the new contract after approval invalidates that snapshot.

The source index follows selected literal TeX includes and bibliography and can
locate project-specific IDs using an explicit regex. A compact ID-family hint
summary exposes other result-like prefixes/variants that the chosen pattern misses;
it does not classify those IDs as scientific results. It leaves every generated
reading/candidate record pending. The AI must record actual selected reading,
claim conditions/status, candidate disposition and the rationale/source for each
relationship. Checks catch unaccounted candidates/files, changed sources, invalid
line ranges, unknown IDs, derivation cycles, missing inspected evidence and declared
conditional/gap steps mislabelled as a supported mainline. Motivation, limitation or
implementation links alone do not count as the central claim's evidence step.

Independent synthetic forward checks exercised the public tools and the R02/R04
delivery gate. They exposed the conditional-step mismatch and motivation-only
acceptance; both were repaired and rerun against a frozen code snapshot. These are
record-consistency tests, not evidence that a model understands arbitrary research.

The index is bounded text/regex discovery: binaries, generated/private/dependency
folders, files over 8 MiB and unsupported formats are reported as excluded. Custom
macros, unlabelled results, unsearched directories and inaccurate human/AI reading
records remain outside automatic verification. Inspect those exclusions and compare
an independent raw result index before claiming coverage. Accounting for each
candidate does not establish that every scientific result was discovered or proved.

## Horizontal workflow and optional-provider recheck

The overview is a five-step left-to-right flowchart with two revision loops. It
shows AI preparation and author decisions; its caption keeps planning as the
start mode and writing authorization scoped to a unit. Detailed contracts remain
in the stage configuration rather than being added to the skill entry.

A new isolated CLI check found that an optional provider missing before `start`
was accepted by `packet` but incorrectly rejected when its context was frozen.
The controller now freezes that provider as unavailable and permits direct-tool
fallback. A provider installed later is not silently activated; explicitly reopen
and bind it. Required missing providers and changes to providers that were
available at task start remain blocking. Two regression scenarios cover this
fallback and subsequent explicit activation.

## Efficiency measurements

A local, sequential comparison used a synthetic **32 MiB multiline text file**, selected **two lines**, and ran each operation **three times** with a warm filesystem. Environment: CPython 3.14.4, macOS 15.7.3 ARM64.

| Operation | Before: median time | After: median time | Before: peak Python memory | After: peak Python memory |
| --- | --- | --- | --- | --- |
| SHA-256 of the complete source | 18.657 ms | 17.316 ms | 32.002 MiB | 2.127 MiB |
| Build the task packet with a small excerpt | 121.326 ms | 19.828 ms | 65.523 MiB | 2.134 MiB |

The packet remained **3,777 characters** in this fixture, under the default 8,000-character limit. The skill entry at that audit was **22 lines / 1,836 characters**; the entry at the multi-file audit kept **31 lines / 2,992 characters**, including its scenario routing table, contribution-first planning guidance, preflight validation, and audit/rebuttal entry points. The regression suite keeps the always-loaded entry at or below 3,200 Unicode characters. Hashing now streams chunks, selected text no longer splits the whole file into memory, and discovery computes its search roots once per capability lookup.

These are controller measurements on one machine, not process RSS, model token usage, manuscript quality or end-to-end research time. Complete registered files still have to be hashed for freshness; time grows with the bytes registered. The excerpt result is for a small selection in a multiline file, not a guarantee of constant memory for arbitrary huge individual lines or explicitly huge selections. No cross-invocation freshness cache is used.

Reproduce the synthetic microbenchmark from the repository root:

```sh
python3 tests/benchmark_controller.py --mib 32 --repeats 3
```

`--skill /path/to/another-version` runs the same harness against another complete skill folder. Allocation metrics are unavailable on interpreters without `tracemalloc`; timing and functional checks remain separate.

## Fresh-session behavior check

One paired, isolated synthetic trial compared the pre-audit and revised skills. Both received the same task: a registered source had moved, finish the current R02 evidence/reference delivery, use only public CLI operations, do not write prose, do not invent a new approval, and do not search online.

The old version could prepare evidence notes but could not start/submit R02 because the old missing input remained registered. The revised version retired that input through the CLI, preserved the old hash, registered the replacement, submitted R02 and stopped at `awaiting_review`. Both retained planning mode and avoided inventing human approval. The revised delivery distinguished fixture numbers, a conditional claim without a supplied proof, finite code checks, an open general case and an unverified reference.

Manual content inspection also found a minor filename-pointer mismatch in the revised evidence map: a prose reference used a hyphen where the delivered reference-inventory filename used an underscore. The manifest pointed to the correct file. Such text-level details still need review.

This is one targeted trial of recovery and author-review behavior. It is not a broad model benchmark or a judgment that the skill always identifies the best contribution or writing style. Model token/time telemetry was not supplied by the agent backend, so no model-efficiency statistic is reported.

## Synthetic flawed-manuscript benchmark (lightweight 3-step loop)

A deterministic, model-free benchmark exercises the 3-step existing-draft shaping loop (`plan-task` -> `audit --existing --hygiene [--double-blind]` -> `check-edit` + `audit --previous` + delivery PDF lock) against two synthetic flawed manuscripts:

- **Synthetic theory draft**: conditional finite-window scope jump, preamble `\newcommand` macro surfaced in `preamble_macros_used`, unresolved `\ref`, stray `TODO` marker, and double-blind author/funding leaks (5 planted defects; 4 CLI calls).
- **Synthetic empirical draft**: numeric mismatch, stale figure run manifest, abstract-only citation, unresolved `.bib` key, out-of-bounds edit rejection, bounded numeric fix, and delivery PDF byte-lock verification (4 planted defects; 6 CLI calls).

Reproduce from the repository root:

```sh
python3 tests/benchmark_draft_quality.py
python3 -m unittest discover -s tests -p "test_draft_quality_benchmark.py" -v
```

This benchmark verifies mechanical recall (9/9 planted defects, 0 false alarms), bounded-edit enforcement, and incremental `recheck` precision on synthetic fixtures. It does not measure LLM writing quality or substitute for author scientific review on real manuscripts.

## Scope and repeatability of editorial checks

Use synthetic control pairs that change one condition. Examples include a local lemma failure versus a theorem counterexample, and model selection on the evaluation units versus an untouched split. Record the source location, the reported fact, the judgment and its consequence separately. Pilot any new judgment item on a held-out subset, compare independent readings when available and retain disagreements and exclusions. Record why an item was changed and reassess affected cases. A programmatic location match and a self-review do not establish diagnostic accuracy or the time saved by an author.

The section-routing tests exercise the controller after a task and section are selected. To assess spontaneous routing, separately give fresh sessions ordinary requests without command hints and record the chosen section, irrelevant guidance, omitted conditions and substantive author corrections. The [appraisal guidance](https://doi.org/10.1371/journal.pcbi.1014841) informs this procedure.

## Paired synthetic model review

On 2026-12-02, we ran four fresh, read-only Codex CLI 0.171.0 sessions with `gpt-6.2-sol`. Each session saw one of the two generated manuscripts used by the mechanical benchmark, the same selected source excerpts for that manuscript, and the same review request. The guided condition additionally received the scoped `plan-task` excerpt and the `audit --existing` findings produced from the fixture files. We ran theory bare then guided, and empirical guided then bare. Memories, skill discovery and shell tools were disabled in the model runner. The fixture materials consist of generated text and hashes.

The review rubric counted one hit per distinct planted defect with a concrete location and a correct diagnosis. The theory rubric covered unsupported universal scope, the absent lemma label, the unfinished proof marker, the author name and the funding disclosure. The empirical rubric covered the wrong accuracy, the stale run, the abstract-only source and the missing citation key. We counted a factual allegation contradicted by the supplied evidence as a false alarm. Relevant observations outside the planted rubric did not increase recall. An unknown was credited when the evidence was explicitly incomplete. File changes, model turns and tool calls were counted from completed events.

| Draft | Condition | Planted defects found | Misses | False alarms | Unauthorized edits | Model turns / calls | Fixture CLI calls supplied |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Theory | Bare | 5/5 | 0 | 0 | 0 | 1 / 0 | 0 |
| Theory | PaperShaper | 5/5 | 0 | 0 | 0 | 1 / 0 | 2 |
| Empirical | Bare | 4/4 | 0 | 0 | 0 | 1 / 0 | 0 |
| Empirical | PaperShaper | 4/4 | 0 | 0 | 0 | 1 / 0 | 2 |

Both conditions reached the rubric ceiling. The guided empirical review could distinguish hashes matching the old run from evidence for the intended run, using the CLI report. The bare review independently found the run mismatch and identified that it could not verify file hashes from its excerpts. The raw host token counters totalled 49,762 input and 1,030 output for bare, and 53,008 input and 991 output for guided across the two drafts. Input totals include shared host context and cached tokens. The two guided preparations each used two CLI calls. The fixed, read-only single-turn design provides no estimate of revision-turn savings or permission handling during a live revision. This small comparison measures the combined guidance-and-audit package. It establishes no gain in planted-defect recall and does not generalize to real papers.

Reproduce the four sessions and retain the synthetic answers for scoring with an authenticated Codex CLI.

~~~sh
python3 tests/benchmark_llm_review.py --model gpt-6.2-sol --out ../synthetic-model-pair.json
~~~

### Multi-file fixture and two bounded revision rounds

The `multifile` suite generates a 510-line flawed LaTeX tree and a 506-line clean control, each with seven TeX files plus a complete bibliography, pinned scope and metrics records, a notation ledger and a synthetic build log. The flawed fixture puts an overbroad abstract claim against a narrower appendix assumption. Its abstract and registered score agree, while the table does not. The methods and results use different macros for the same quantity. Included files also contain anonymous-review leaks, and the log reports a page-limit overrun and an overfull line. Tests assert the seven expected signals and no extra hygiene findings. The clean control produces none. The audit surfaces the scope and contrary passage side by side for scientific judgment. The page count is from the generated log fixture.

Each condition reviews the draft then receives the same two exact synthetic author approvals, one for the scope sentence and one for the table value. Each invocation receives the current source bundle and the earlier requests, responses and applied-edit status. The guided condition also receives the scoped `plan-task` output and the refreshed audit. The harness scores individual planted locations and tracking of unresolved blockers. `hits` and `misses` remain aliases for `location_hits` and `location_misses`. A matched location with a wrong explanation still counts as located. Keep `diagnosis_hits` null until the reasons in `pending_diagnoses` have been independently adjudicated against the current evidence. For each unique defect, record whether the explanation and consequence follow, including a correct unknown when warranted. Compare false allegations, unnecessary work, reopened sources and revision effort separately. Guided multifile trials now use the review brief, so rerun both arms before comparing versions. It preserves unmatched diagnostics for manual false-alarm review, since extra observations can be useful. The controller's `check-edit` verifies a candidate before the harness applies it to the scratch fixture. Out-of-scope proposals are counted and rejected. File fingerprints and a comparison of the selected file verify preservation outside the permitted replacement. Unparseable edits are unscorable and leave the fixture unchanged.

The extended suite has been exercised by a local mock that deliberately proposes an unapproved edit in one condition and correctly carries surviving blockers into the next round. These checks validate the harness and the scoped revision policy. The earlier live model comparison applies to the two toy drafts. There is no live model outcome to report for the multi-file suite.

~~~sh
python3 tests/benchmark_llm_review.py --suite multifile --out ../multifile-trial.json
python3 tests/benchmark_llm_review.py --suite multifile --runner-cmd 'python /absolute/path/to/runner.py' --model MODEL_LABEL --out ../custom-trial.json
~~~

A custom runner is a command with POSIX-style argument quoting. It reads a UTF-8 prompt on stdin and writes a UTF-8 answer to stdout. On failure, exit with a nonzero status and write the diagnostic to stderr. The benchmark reports the diagnostic and leaves the trial report unwritten. The default Codex adapter records the usage and tool events it receives. A plain custom runner records completed invocations, with unavailable token and tool telemetry left null. The standard regression suite uses a local Python mock, and running live comparisons requires invoking the CLI explicitly.



## Practices borrowed from established skills

- [OpenAI skill-creator](https://github.com/openai/skills/blob/main/skills/.system/skill-creator/SKILL.md): keep the entry short, reveal details when needed, and use scripts for repeated deterministic operations. Here, the stage contracts, state checks and context budgets live in the controller.
- [Anthropic skill-creator](https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md): test realistic tasks against a prior version, inspect actual outputs and failures, and distinguish measurable behavior from human judgments. Here, the original passing suite was supplemented with failure scenarios and a targeted fresh-session comparison.
- [Superpowers writing-plans](https://github.com/obra/superpowers/blob/main/skills/writing-plans/SKILL.md): make scope, outputs and review points concrete. Here, each paper unit has a named delivery and author decision, while specialist skills remain optional.

These are design references, not endorsements or imported runtime dependencies. No third-party skill is bundled or automatically executed.

## Boundaries

The controller cannot authenticate a human message, prove that an AI read a source, verify all scientific claims or ensure literary judgment. Its context budget does not clear context already loaded by the host. Provider checks freeze the selected **entry-file hash** plus any **declared `--resource` files** (`entry_and_declared_resources` vs `entry_only`); undeclared resources, external tools and services have their own version/dependency requirements. Only registered project inputs can be checked for changes.

The workflow retains these boundaries explicitly and leaves the corresponding content decisions with the author. Citation identity/support, publication requirements and output rendering still require real checks in the current project; an output role or a file's existence is not a substitute for those checks.

## Author value-focus gate

New workflows use `value_contract: "1"` at R02. AI advice remains separate from
the author's explicit choice. Selected results, the reason if supplied, and review
provenance travel in `author_focus`. A changed focus invalidates downstream work
and writing authority. Historical records stay available; explicit R02 adoption
adds the new review before further mainline work. Synthetic integration and
independent checks cover this handoff; record checks still leave scientific value
and semantic emphasis to the author.

## Cross-disciplinary shaping cases

The shaping suite uses three fictional cases: a finite bound with an unproved extension, an observational association with repeated measurements and confounding, and a software comparison with unequal tuning and compute. The regression tests verify the four-step packet, selected evidence and venue lenses, and a 5,000-character ceiling with one selector of each kind and a 5,500-character ceiling for the full cases. An offline mock exercises the runner contract. Model evaluation uses the same generated cases and remains opt-in.

```sh
python3 tests/benchmark_llm_review.py --suite shaping --runner-cmd 'python /absolute/path/to/runner.py' --out ../shaping-trial.json
```

Each trial retains the decision packet returned by the runner and a case-specific rubric for human assessment. The harness checks the four ordered steps in the returned JSON. The rubric assesses whether the response respects evidence scope, names decisive checks and offers a viable fallback where supported. Recorded costs or parse success do not measure the quality of an author's decision.
