# Contributing

Start at the [repository development entry](AGENTS.md). Use the original GitHub issue for the goal, scope, dependencies, acceptance criteria, and progress. For overlapping or parallel work, record who owns the task and work from a dedicated branch or worktree based on the verified default branch.

## Develop and verify

Keep the distinction between the author, the AI, and the controller explicit. Preserve author review and the default planning-only mode. Keep SKILL.md short and put deterministic requirements in the controller or configuration. Describe compatibility and failure behavior when changing a public command or saved record.

Specialist skills remain optional and separately licensed. Add a capability binding or a scoped task interface when an external skill is needed. Prefer the standard library for the base runtime.

Use a small synthetic project to reproduce a defect. Record the command, expected and actual behavior, Python version, and operating system. Label fictional approvals as test fixtures. A reproducible defect should have a regression fixture that fails before the fix. Test meaningful behavior and state transitions.

~~~sh
python3 -m unittest discover -s tests -v
python3 tests/smoke_venv.py
~~~

The smoke test exercises the installed CLI from a separate, pip-free environment with a synthetic project. It checks that a new process can resume the current work after it has started. The existing CI matrix covers routine regression on supported platforms.

## Review and handoff

Link the issue from the PR. In the PR record the tested commit, commands and results, and each acceptance item still pending. Before marking a task complete, verify that the checks and acceptance refer to the revision being delivered. If work pauses, use the original issue to record the branch, last verified result, remaining work, and where to resume.

## Public content

Keep real manuscripts, results, credentials, machine paths, local logs, and runtime state in the local workspace. Use synthetic materials for reports and fixtures. Review the issue or PR text and every file or attachment selected for publication. Run the preflight with the actual draft and staged files before publishing.

~~~sh
python3 scripts/check_public_content.py - < review-draft.md
python3 scripts/check_public_content.py --tracked
~~~

For manuscript names or other local identifiers, supply an optional local list with the --terms-file option. Use one term per line. The existing CI suite checks UTF-8 text and paths in the Git index for common machine paths and credential patterns. It reports locations and rule names without printing the matched content. The manual review also covers unlisted private details and binary attachments.
