# Contributing

Start at the [repository development entry](AGENTS.md). Use the original GitHub issue for the goal, scope, dependencies, acceptance criteria, and progress. Record who owns the issue and any prerequisite work. Start from the verified upstream default branch or name the prerequisite branch when work must stack. Use a dedicated branch or worktree and keep each PR small enough to verify on its own.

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

Use a GitHub public noreply address for commit identities and attribution, and sign off new contributions with `git commit -s`. Keep commit subjects and messages portable.

Link the original issue from the PR. Use `Closes` when the change satisfies its acceptance criteria and `Refs` when work remains. Record the tested commit, commands and results, and any pending acceptance item. Before merging, verify that the exact reviewed revision passed the required checks, including the cross-platform CI matrix. Pull request runs are the gate for feature branches, which are not tested again on push, and every run completes the full matrix. Re-run any job that GitHub cancels for lack of runner capacity; do not merge on a partial matrix. Verify the default-branch checks after merge. Record the handoff on the original issue if work pauses, with the branch, last verified result and remaining work.

## Public content

Keep the repository limited to reusable code, portable configuration and guidelines, documentation, and synthetic fixtures. Store real manuscripts, research data and results, private reference material, personal skills and settings, credentials, logs, generated outputs, and workflow state outside the public checkout. Keep machine-specific paths, accounts and hosts out of files, commit messages, issues, PRs and attachments. Shared examples and benchmark summaries may use synthetic materials and portable environment details such as operating system and Python version.

Review the actual draft text and every attachment selected for publication. Run the preflight from the repository. Stage only the intended public files and scan the outgoing commits before pushing.

~~~sh
python3 scripts/check_public_content.py - < review-draft.md
python3 scripts/check_public_content.py --tracked --commit-range origin/main..HEAD
~~~

Use the current upstream base for the outgoing range. For a stacked PR, scan against the upstream base if pushing its prerequisite commits too. The range check reviews identities, commit messages and introduced file versions, including content removed in later commits. Stage and commit the intended changes before relying on the range check.

For manuscript names or other local identifiers, use `--terms-file` with a list stored outside the checkout, one term per line. The CI suite scans UTF-8 text and paths in the Git index for common private patterns and local-only files. The checker reports locations and rule names without repeating the matched content. Review binary attachments and project-specific details separately before publication.
