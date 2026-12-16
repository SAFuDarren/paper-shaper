# Evidence-linked planning

Add a JSON artifact with the named role to the current result from `form`. The controller checks each version, source reference and required field before it freezes the delivery. The author reviews substantive judgments and decisions. Existing stage requirements still apply.

Use `template WORK --role ROLE [--out PATH]` for an editable JSON starter. Current frozen hashes and approved focus IDs are populated when available. Nulls and empty lists identify missing inputs or open content for the author and agent to complete before validation. Replace the starter strengthening gap with an empty gaps list when no gap remains. Output is JSON on stdout. `--out` additionally creates a new WORK-relative file and any missing parent directories. Use the research map index command to generate a source inventory.

Use `render WORK [--node R04|R08]` for a deterministic Markdown review. The default is the current pending delivery. The read-only view shows the exact author choice IDs and labels and the structured records for the frozen stage. This includes value and venue options, unit order, figures and notation, option statuses, open blockers and unresolved comparisons, then fatal or major objections and checklist findings when present. A recorded R08 checklist adds `readiness_summary` (counts and open item IDs) to `validate`, `submit` and pending `status`.

Use the literature-search and paper-reading capabilities to locate original prior work, official venue requirements and representative papers. Use the existing paper-review capability for reviewer perspectives. Send one bounded request at a time when a provider is needed.

## 成稿决策流程

已有一批结果、尚未进入正式成稿工作流时，用 `plan-task --task shaping` 生成四步讨论契约。可重复选择 `--domain`、`--contribution`、`--venue-type`。依次盘点成果、比较补强、并排检查叙事、列投稿梯队和作者决定。契约只组织现有材料。作者确认后要进入正式流程时，再按现有 R01–R08 入口记录。

完整规划先按[成稿评估标准](manuscript-evaluation.md)评估同一批候选方案，并用[评估方法与标准](evaluation-methods.md)确定适用规范和证据口径。读项目的在用结果、复核状态和最近可比工作，尽早提出可行写法。用户只问一个问题时，通过 `plan-task` 接收适用的原则片段，再查影响该决定的材料。

1. **投哪里。** R01 先确认读者、文章目的和硬约束。R03 比较少量真正适配的期刊或会议方向。核对具体场所、年份、类型的官方要求，用同类稿件和模拟审稿意见判断读者价值、必要证据与篇幅取舍。目标可暂定。官方要求、范例惯例和评审判断各有出处。
2. **怎么讲。** 从作者确认的贡献重点出发，先说明读者关心什么、相对最近工作多得到什么。安排读者从问题走到结果的顺序，明确何处预告、何处给出论证、关键假设在哪里出现。用 `narrative.reader_path` 绑定已有主张和证据。
3. **放什么。** 先按主张筛成果。正文给直接支撑主线且值得展开的结果，附录给需要可核查的证明、补充实验或细节。把尚待证据或批准的成果标为暂缓，并说明哪些结果可以舍去及理由。各方案用同一份确有取舍的候选成果比较。
4. **怎么补强。** 先定位稿件中哪句话或哪幅图会受影响。区分阻断成立的证据缺口、可增强说服力的检查和表达问题。对研究缺口给出最小可区分检验、匹配基线、时间成本、停止条件，以及正负结果分别会如何改写主张。检查需要满足质量前提时，写清无法解释结果的条件和处理。现有证据已足够时可给出直接成稿方案。

R04 汇总有实质差异的候选，每个方案用一行比较「投向和读者 → 一句话主张 → 正文及附录 → 首个补强和取舍」。比较当前证据就能支持的方案，以及有充分理由时值得补强再写的方案。根据证据、受众匹配和补强成本给推荐。用 `tradeoffs` 写明哪个证据、成本或截止条件改变时会换方案，以及情况未明时采用的方案。只剩一条可行路线时直接说明。把会改变贡献边界、目标或投入的决定留给作者。

用 R04 的原有主线选择确认整套方案。R05、R06 继承选定投向、读者路径、成果位置和阻塞项，落实到提纲、篇幅和先后顺序。有缺口的方案可以先作为研究规划，确认方案沿用原有写作与研究授权。新增证据影响已定主张时，回到实际受影响最早的阶段重新比较。

### R04 成稿方案记录

程序要求每个 `mainline_options` 选项提供 `paper_plan`、五项评估和 `narrative`，并提交独立的 `strengthening_plan`。已完成的旧审批保持有效。缺评估的旧待审稿先发回修改，再重新送审。

- `venue_profile_id` 引用已批准 R03 `venue_review.profiles` 中的 ID。方向暂定时用 `null`，并在 `audience_fit` 写明读者、适配依据及尚待确认的条件。
- `placements` 列出相同的短名单，每项含 `claim_id`、`where` 和 `reason`。位置使用 `main`、`appendix`、`hold`、`omit`。`main` 和 `appendix` 必须与该方案的 `claim_ids` 一致，核心主张放在正文。新目录（`craft_contract: "2"`）中，不在 `main` 或带提议改动 `change` 的条目还要写 `boundary` 三问与 `card`，见[取舍决策卡](writing-craft.md#decision-cards)。
- `gap_ids` 按 `strengthening_plan.ranked_ids` 的次序引用本方案还需处理的条目。写出关联已采用主张的全部适用开放阻塞项。仅某些方案需要的补强在该条目的 `option_ids` 写出方案 ID，省略时适用于相关成果的各个方案。有明确的暂无补强结论时，提供空的 `gaps` 与 `ranked_ids`。

- `assessment` 按同一套标准评估每个完整方案。使用 `venue`、`contribution`、`evidence`、`narrative`、`strengthening` 五个键。每项写 `status` 和 `basis`，待处理时加 `next`。状态为 `supported`（已支持）、`conditional`（有条件）、`unverified`（待核）、`blocked`（受阻）。投稿适配判为已支持时，通过 `source_ids` 引用本画像中已核的官方条目。程序会拒绝把待证的主张或存在开放主张阻塞项的方案标为证据已支持。R02 有中心主张的最近工作对比记录时，在 `assessment.contribution.closest_comparison_id` 引用其 ID。已支持的判断需要关联同一中心主张的已读原文对比，且对比已有明确结论。没有结构化对比记录时，把已核原文位置和区别写在 `basis`，对比仍不足时写清待核条件。
- 阻塞项可在 `strengthening_plan` 记录 `gate: "claim"` 或 `gate: "submission"`。省略时按主张能否成立处理。把目标特有的额外举证要求记为投稿阻塞，并沿用 `option_ids` 限定方案。R05、R06 继承逐项结论、成稿可行性和投稿适配度。补强项的评估用于比较下一步投入。

## R02 prior comparisons

按需取[学科证据视角](domain-lenses.md)核查最近比较是否对齐定义、前提、实验单位或预算。跨学科逐条主张选择相关视角，并保留当前比较的证据等级。

Add `prior_comparisons` with `version: "1"`, `research_map_sha256`, `search_scope`, `coverage_limits`, and a `comparisons` list. Record the closest grounded comparator for the claim. Optionally add `search_protocol` (`snowballing`, `recent_window`, nonempty lists `terminology_variants` and `databases`) to document minimum prior-work coverage before R04 positioning.

Each comparison has `id`, `claim_id`, prior work `identity`, `source_version`, and the compared `task`, `assumptions`, `result`, `scope_fit`, and supported or unresolved `increment`. Use `matched_scope` values `matched`, `mismatched` and `unresolved`. Use `relation` values `equivalent`, `prior_stronger_assumptions`, `extension` and `unresolved`. Full text needs `access: "full_text"` and a `passage` with a project-relative POSIX path, SHA-256 and one-based start/end lines. For abstract-only or inaccessible work, set `access` to `abstract` or `inaccessible` and keep the comparison unresolved.

When the author explicitly confirms an individual comparison, `author_review` records `message_ref`, the actual `quote` and `sha256`. Run `framework.py validate WORK --result RESULT_JSON` to preflight the candidate delivery and read the exact `comparison_review_hashes` (computed by `planning_records.comparison_review_sha256` over `{"research_map_sha256": "...", "comparison": {...}}`, excluding `author_review`). R04 inherits the frozen artifact. Read the reviewed comparisons for its selected claims and explain material scope differences. Present the rest as proposals or unresolved comparisons.

## R03 venue and reviewer organization

用[投稿类型与编辑筛选](venue-archetypes.md)比较冲刺、首选和备选投向，说明各自的读者、初筛短说明和转投改动。R03 仍以实际目标当前官方原文为依据，R04 用已核画像比较候选和转投成本。

Add `venue_review` with `version: "1"`, `reviewed_artifacts` (SHA-256 by role for the approved `goal_brief` and this delivery's `target_requirements` and `exemplar_analysis`), `as_of` (ISO date), `selected_profile` (the current profile under consideration), and `profiles`. Submit `venue_review` at R03 whenever R04 will reference a `venue_profile_id` or mark `assessment.venue` as `supported`.

Each profile has `id`, a `scope` object with `venue`, `year`, `track` and `submission_type`, and lists of `sources` and `recommendations`. A source records `id`, `kind` (`official` or `exemplar`), its HTTPS `url`, `status` (`current`, `outdated`, `unavailable` or `conflicting`), `checked_on`, and scope `applicability`. Current sources include their matching `scope`, hashed `passage` and `valid_until` when that date is published.

A recommendation has `id`, `anchor` and a `claim_id` or `section`. Record the precise suggested `change`, `rationale` and `tradeoff` for readers or available space. `basis: "requirement"` needs a current official `source_id`. `basis: "exemplar"` needs a current exemplar. `basis: "reviewer"` names a `perspective`, such as significance, correctness, evidence quality or reader accessibility. Report the effect of a proposal on the argument, with the passage or result that would change. R04 can compare the venue profiles preserved in R03. Reopen R01 when a confirmed goal or constraint changes. Reopen R03 when venue requirements or principles change.

### R03 venue conventions

Some writing conventions differ by venue: how limitations are presented, how much future work is written, how many numbers the abstract carries, abstract and introduction shape, where related work goes, informative or standard section titles, citation style, paragraph length, an informal theorem in the introduction, a first-page figure and voice. Record what you see; the controller decides.

- In `exemplar_ladder`, give each full-text exemplar optional `observations` with the values it uses (keys and values in `config/venue-conventions.json`). Abstract-only exemplars do not count.
- In `venue_review`, a current official source may add `sets` with the values the venue requires.
- Under the ladder contract, R03 submission derives `venue_conventions`: official requirement first, then the majority of observations, then an archetype starting value, then the default. Ties fall back to the default. Never write this record by hand; the render shows each value and its basis.

Later packets carry the values that differ from the defaults and the writing targets. `audit`, `selfcheck`, `revise-draft` and `plan-task` accept `--conventions FILE` for drafts outside a workflow; `plan-task --venue-type` returns archetype starting values.

### Scoped venue evidence

For a short venue decision, first use `plan-task --task venue`. Compare the intended audience, article type, and the level of evidence in a closely comparable published article. For each candidate, record the same `scope` and source fields described above in a JSON object with `version: "1"`, `as_of` and `profiles`. Each profile needs its `id`, `scope` and `sources`. Summarize why each source applies in `applicability`. Passage files, R03 artifact hashes and the recommendations array are only needed for the full bound review.

Rerun `plan-task --task venue --goal ... --venue-evidence FILE`. A candidate stays provisional if the applicable current official source or published exemplar is missing, or if the evidence is recorded as conflicting. The command checks the recorded scope and dates. Verify the original sources and use your reading of the evidence to explain the fit and the smallest remaining strengthening step.


## R04 evidence-linked narratives

用[叙事与成果取舍](evaluation-methods.md#2-把论证转成正文取舍)比较可行叙事弧。先在短名单写核心主张、承重证据、反驳性检查和旁支，按作用解释 `paper_plan.placements`，再核对标题到局限的读者路径。

When asked to compare narratives, each `mainline_options` entry adds `narrative` with `opening` question, `reader_payoff`, `tradeoff`, and ordered `reader_path`. Use one feasible path when only one meets the research and author focus. Compare genuinely different orders where the evidence allows them, such as previewing a result before its proof or letting the evidence lead readers to it.

A reader-path entry has `id`, `section`, `role`, `transition`, `reader_gain`, `claim_id`, `stance` (`preview`, `explain`, `establish`), existing `step_ids`, `assumptions`, and `evidence` (existing claim source locations by path/start/end). Established results carry the applicable premises and assumptions. Use a preview when the reader has yet to see the reasoning. R05 and R06 receive the selected path in order and the artifact reference. Translate that path into section roles and explanation order using the frozen plan.

## R04 targeted research strengthening

按[补强标准](evaluation-methods.md#5-设计最小补强与反馈)区分主张有效性的基础阻塞项与针对选刊的升档投入。用现有 `gate`、`option_ids` 和方案 `tradeoffs` 记录影响范围、停止条件及当前可行路线。按需要用[学科证据视角](domain-lenses.md)追查最会改变决定的缺口。

Add `strengthening_plan` with `version: "1"`, `research_map_sha256`, `author_focus_sha256`, `gaps` and `ranked_ids`. Each item has `id`, `claim_ids`, mapped `evidence`, the exact `gap`, consequence `kind` (`blocker`, `enhancement`, `presentation`), `decision` it affects, and `status` (`proposed`, `resolved` or `revised`).

For proposed and revised items, specify the smallest discriminating `check` with `action`, `input`, comparable `baseline`, `stop` condition, decisions for `positive` and `negative` outcomes, and `claim_narrowing` option or its applicability. When results depend on the check meeting validity conditions, record both `check.quality_guard` (the quality requirement) and `check.inconclusive` (what changes or stays undecided when that requirement is unmet or the result cannot be interpreted). Use a same-condition baseline for an empirical comparison. In theory, prefer a small counterexample, missing premise or check that would change the statement. Record `diagnostic_strength` (integer `1` to `3`) and `cost_hours` (nonnegative number), and order open IDs in `ranked_ids` by consequence, `diagnostic_strength` descending, `cost_hours` ascending, then ID. A revised or resolved item carries `outcome` and `outcome_evidence` mapped to sources already registered in R02 `research_map` (reopen R02 first to register new evidence). Keep item IDs when reevaluating after new evidence and update their version binding through the review flow. Author selection governs whether to run new research.

## R03 / R08 multi-role adversarial mock review

用[学科证据视角](domain-lenses.md)与[跨接口桥接和通用诊断反射](evaluation-methods.md#跨接口桥接与通用诊断反射)按贡献与研究设计提出最强反对意见。重点查跨接口桥接缺口、障碍与执行归因、异常收益的泄漏/口径风险、跨概念伪同构，以及证据是否排他地堵死最强替代解释；将意见落到一条具体主张或一个证据位置，并用可区分的验证或收窄方式回应。

Optionally add `mock_review` with `version: "1"`, `research_map_sha256`, `target_context`, `roles`, and a nonempty `decisive_questions` list. `roles` separates three review perspectives: `editor_triage` (audience fit, significance and desk-reject risk), `domain_novelty` (originality, closest prior work and incrementalism risk), and `method_soundness` (proof/assumption gaps, baseline fairness, statistical validity and overclaiming). Each role records `verdict_summary` and a nonempty `findings` list where each item has `id`, `severity` (`fatal`, `major` or `minor`), `anchor`, an existing `claim_id` or `section`, concrete `objection`, and actionable `decisive_question` stating what evidence or narrowing would resolve it. Simulated reviews inform author decisions and never predict acceptance.

## R04–R08 claim integrity

These fields are optional. A plan with no component claim, no main-text theorem and no shown example adds none of them. Cue lists, value sets and the advisory severity live under `claim_integrity` in [config/reader-checks.json](../config/reader-checks.json).

- **Matched conditions.** Record the two actual values in common units for each axis. Example: `{"claim":"scoped","axes":{"task":["classification","classification"],"access":["split A","split A"],"metric":["accuracy","accuracy"],"resources":["1 GPU","1 GPU"],"tuning":["100 trials","1 trial"]},"limit":"Compare only the observed systems under unequal tuning."}`. Add axes for other relevant constraints such as oracle calls, assumptions, stopping rules or implementation versions. Use null for unknowns. The `matched` claim requires exact equality on every recorded axis and the five core axes. This checks records only. Verify baseline competence, source passages and whether the controls isolate the asserted gain. Use `scoped` with a limit when an axis is unavailable or differs.
- **Sources of gains (R04).** When the paper says a component matters, list it in `strengthening_plan.components` with `id`, `component` and the research-map `claim_ids` that say so. Its `isolation` records `kind` (`ablation`, `isolated_test` or `reason`). A test cites `evidence` mapped to the named claims. Supply `isolation.protocol` for comparisons. Legacy `baseline_tuning` is a description with unknown alignment. A `reason` records why no isolation is possible. Under `craft_contract: "2"` a component without `isolation` is rejected (`check:integrity.component_isolation`).
- **Theorem relevance (R05/R06).** `figure_plan` or JSON `section_plan` may carry `theorem_support` rows: `id` (the theorem's LaTeX label), `placement` (`main`, `appendix` or `drop`), the `claim_id` it supports, and `statement` (`formal` or `informal`). A main-text row needs a claim; otherwise move the theorem to the appendix or drop it (`check:integrity.theorem_support`). Informal statements carry an `[Informal]` title in the draft.
- **Selection and timing (R05/R06).** A `figure_plan` item may record `example_selection` (`method`: `random`, `all` or `criterion`; a criterion also states `criterion` and `why_not_random`) and `timing` (`pre_specified` or `post_hoc`). A post hoc item names the label in `caption_requirements` (`check:integrity.selection_timing`).
- **Red team (R08).** `mock_review.roles.red_team` records `verdict_summary`, a `findings` list (may be empty) and `strongest_contrary`: the `claim_id`, the contrary `result`, mapped `evidence` and its `bearing` (`refutes`, `narrows` or `explained`), or `bearing: "none_found"` with what was `searched`. It is required at R08 under `craft_contract: "2"` (`check:integrity.red_team`); `template` prepares it.

The self-check and `audit --existing --wording` list unsupported mechanism claims, unattributed gains, orphan theorems, unlabelled informal statements and unexplained example picks once per family (`check:integrity.mechanism_unsupported`, `check:integrity.unattributed_gain`, `check:integrity.orphan_theorem`, `check:integrity.informal_label`, `check:integrity.example_selection`). These listings are advisory and never block.

### Selection and evaluation

For a claim about generalization, put an optional `selection` object on the first-draft claim or R04 component isolation. For example, `{"claim":"independent","selected_on":["development"],"evaluated_on":["holdout"],"basis":"Protocol fixed on development units before examining held-out units"}`. Record independent group IDs from the actual split manifest, including units that influenced feature, threshold or benchmark choices. Use an empty selection list only when no choice used the data. For nested evaluation check each outer split separately.

An independent claim rejects overlapping or unknown recorded IDs. With overlap, retain the observation as `exploratory` and explain its limits. ID comparison ignores case and surrounding spaces. Different labels alone cannot rule out leakage, shared subjects or prior inspection. Missing records do not verify independence.
