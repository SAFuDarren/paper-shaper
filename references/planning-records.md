# Evidence-linked planning

Add a JSON artifact with the named role to the current result from `form`. The controller checks each version, source reference and required field before it freezes the delivery. The author reviews substantive judgments and decisions. Existing stage requirements still apply.

Use the literature-search and paper-reading capabilities to locate original prior work, official venue requirements and representative papers. Use the existing paper-review capability for reviewer perspectives. Send one bounded request at a time when a provider is needed.

## R02 prior comparisons

Add `prior_comparisons` with `version: "1"`, `research_map_sha256`, `search_scope`, `coverage_limits`, and a `comparisons` list. Record the closest grounded comparator for the claim.

Each comparison has `id`, `claim_id`, prior work `identity`, `source_version`, and the compared `task`, `assumptions`, `result`, `scope_fit`, and supported or unresolved `increment`. Use `matched_scope` values `matched`, `mismatched` and `unresolved`. Use `relation` values `equivalent`, `prior_stronger_assumptions`, `extension` and `unresolved`. Full text needs `access: "full_text"` and a `passage` with a project-relative POSIX path, SHA-256 and one-based start/end lines. For abstract-only or inaccessible work, set `access` to `abstract` or `inaccessible` and keep the comparison unresolved.

When the author explicitly confirms an individual comparison, `author_review` records `message_ref`, the actual `quote` and `sha256`. Compute the hash with `workflow_state.packed` over `{"research_map_sha256": "...", "comparison": {...}}`, excluding `author_review` from the comparison. R04 inherits the frozen artifact. Read the reviewed comparisons for its selected claims and explain material scope differences. Present the rest as proposals or unresolved comparisons.

## R03 venue and reviewer organization

Add `venue_review` with `version: "1"`, `reviewed_artifacts` (SHA-256 by role for the approved `goal_brief` and this delivery's `target_requirements` and `exemplar_analysis`), `as_of` (ISO date), `selected_profile` (the current profile under consideration), and `profiles`.

Each profile has `id`, a `scope` object with `venue`, `year`, `track` and `submission_type`, and lists of `sources` and `recommendations`. A source records `id`, `kind` (`official` or `exemplar`), its HTTPS `url`, `status` (`current`, `outdated`, `unavailable` or `conflicting`), `checked_on`, and scope `applicability`. Current sources include their matching `scope`, hashed `passage` and `valid_until` when that date is published.

A recommendation has `id`, `anchor` and a `claim_id` or `section`. Record the precise suggested `change`, `rationale` and `tradeoff` for readers or available space. `basis: "requirement"` needs a current official `source_id`. `basis: "exemplar"` needs a current exemplar. `basis: "reviewer"` names a `perspective`, such as significance, correctness, evidence quality or reader accessibility. Report the effect of a proposal on the argument, with the passage or result that would change. When the target changes, reopen R01. R03 and its downstream outline decisions return through the existing review flow.

## R04 evidence-linked narratives

When asked to compare narratives, each `mainline_options` entry adds `narrative` with `opening` question, `reader_payoff`, `tradeoff`, and ordered `reader_path`. Use one feasible path when only one meets the research and author focus. Compare genuinely different orders where the evidence allows them, such as previewing a result before its proof or letting the evidence lead readers to it.

A reader-path entry has `id`, `section`, `role`, `transition`, `reader_gain`, `claim_id`, `stance` (`preview`, `explain`, `establish`), existing `step_ids`, `assumptions`, and `evidence` (existing claim source locations by path/start/end). Established results carry the applicable premises and assumptions. Use a preview when the reader has yet to see the reasoning. R05 and R06 receive the selected path in order and the artifact reference. Translate that path into section roles and explanation order using the frozen plan.

## R04 targeted research strengthening

Add `strengthening_plan` with `version: "1"`, `research_map_sha256`, `author_focus_sha256`, `gaps` and `ranked_ids`. Each item has `id`, `claim_ids`, mapped `evidence`, the exact `gap`, consequence `kind` (`blocker`, `enhancement`, `presentation`), `decision` it affects, and `status` (`proposed`, `resolved` or `revised`).

For proposed and revised items, specify the smallest discriminating `check` with `action`, `input`, comparable `baseline`, `stop` condition, decisions for `positive` and `negative` outcomes, and `claim_narrowing` option or its applicability. Use a same-condition baseline for an empirical comparison. In theory, prefer a small counterexample, missing premise or check that would change the statement. Order open IDs by consequence, `diagnostic_strength` (3 to 1), `cost_hours` ascending, then ID. A revised or resolved item carries the mapped `outcome_evidence` and `outcome`. Keep item IDs when reevaluating after new evidence and update their version binding through the review flow. Author selection governs whether to run new research.
