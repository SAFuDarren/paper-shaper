# Audit selected manuscript evidence

Run the controller with `audit WORK --spec audit.json`. The controller reads the frozen R02 source inventory and research map, then compares the selected project files. Its JSON output reports each use and recorded fingerprint. With `--previous report.json`, it highlights changed or newly selected findings and removed use IDs. Keep specifications, reports and review references with the private project.

The input is a JSON object with `"version": "1"` and a `uses` list. Each use has a unique `id`, a research-map `claim_id`, an `anchor`, and a `question` that identifies the semantic judgment for the author. An anchor has a project-relative POSIX `path`, a literal LaTeX `label`, and inclusive one-based `start` and `end` lines in that file. The range includes the label and relevant assertion. Use a plain source input. Macro definitions, verbatim markup and generated labels require a different review path in v1.

An optional `number` names a hashed `source` passage and a `manuscript` field descriptor. A source passage has `path`, `sha256`, `start` and `end`. The numeric source passage is JSON with `metric`, `unit`, `context`, `value` and `tolerance`. Record the last two as bounded decimal strings. The manuscript descriptor repeats the metric, unit and context and identifies exactly one field with a literal `prefix` and `suffix`. Give each independent comparison a use ID.

An optional `run` has a hashed `manifest` (`path`, `sha256`), the expected `run_id`, the project-relative `output`, and `kind` (`figure` or `table`). The run manifest contains `version` (`"1"`), `run_id`, `code_version`, a `parameters` object and `files` with `role`, `path` and `sha256` for data, code, configuration and outputs. The figure passage includes one literal `\includegraphics` or the table passage includes one literal `\input` using the recorded path. Use the producer project's own reproduction command to create or verify the run records.

An optional `citation` records the literal citing `key`, source `identity` and `source_version`, `access` (`full_text`, `abstract`, or `inaccessible`), a `question`, and the proposed support assessment (`full`, `partial`, `background`, `conflict`, or `unknown`). Supply `passage` as a hashed source passage if available. Use the existing citation-verification and paper-reading capabilities to retrieve originals, identify passages, and propose a support assessment. After the author reviews both passages, an optional `author_review` can record `review_sha256` from the report, `support`, the author message reference `message_ref` and actual `quote`. A changed statement or source requires a fresh review key. A DOI, abstract or inaccessible original leaves semantic support unverified.

A mechanical check reports what it could establish and keeps semantic questions visible. For a pilot, have the author mark a small reference set before inspecting the output. Compare actual findings with that reference, record misses and false alarms, and count the passages the author had to reopen.

## Check responses to reviewer comments

Run the controller with `audit-rebuttal WORK --spec rebuttal.json`. The v1 input records `baseline_delivery_id`, `target_delivery_id`, and `comments`. Use the exact final-review delivery IDs. Keep the original comments and response draft in the project. The response-writing capability can prepare prose from this report.

Each comment records a stable `id`, its `comment` text, the proposed `response`, the `target_delivery_id` reviewed for that response, and a `kind`:

- `change` provides `change.before` and `change.after` with inclusive one-based line ranges of the corresponding change. An insertion or deletion can use an empty range such as `[4, 3]`.
- `result` names a frozen deliverable with `result.role` and `result.sha256`.
- `explanation` records the response with no manuscript change required. A round containing explanations can use the same delivery as the baseline and target.
- `follow_up` records an open item and its proposed `next_action`.

The author can record a `resolved` or `open` decision under `author_decision` using the matching `review_sha256`, `message_ref` and `quote`. Changing the target, response or evidence affects that exact review record. The summary counts resolved and open items, and each diff finding includes the actual selected text and locations.
