# PaperShaper

**From raw research to a clear, defensible paper — with you in charge.**

[中文说明](README.zh-CN.md) · [Workflow Guide](docs/workflow.md) · [Validation](docs/validation.md) · [Environment](docs/environment.md) · [Contributing](CONTRIBUTING.md)

[![Tests](https://github.com/SAFuDarren/paper-shaper/actions/workflows/tests.yml/badge.svg)](https://github.com/SAFuDarren/paper-shaper/actions/workflows/tests.yml)

![A research plot and table on loose sheets, with a red proofreader’s mark tracing a selected result into a typeset paper.](assets/editorial-proof.svg)

PaperShaper is a cross-disciplinary agent skill and zero-dependency Python controller for researchers. Use it to **organize raw results into a coherent story, prioritize minimal strengthening checks, compare venue archetypes, audit existing LaTeX manuscripts, or verify reviewer rebuttals** — without letting AI invent claims, silently expand scope, or rewrite unapproved paragraphs.

---

## Why PaperShaper instead of bare prompting?

| Concern in real manuscripts | Bare LLM prompting | PaperShaper |
| --- | --- | --- |
| **Overclaiming & scope drift** | Smooths conditional or finite findings into headline breakthroughs. | Separates `proved`, `conditional`, `finite_check`, and `open` claims; renders registered scope beside manuscript passages (`audit --render-md`). |
| **Field & venue blindness** | Gives one generic outline regardless of discipline or journal tier. | Combines **5 domain lenses × 6 contribution types × 6 venue archetypes** on demand so framing matches editorial triage vs. specialist review. |
| **Unapproved rewrites** | Quietly edits untouched paragraphs or drops caveats during revision. | Enforces line-range and marker edit locks (`check-edit`) and pins PDF delivery bytes to the declared source snapshot. |
| **Prompt & context bloat** | Pastes huge checklists into every turn. | Limits `SKILL.md` to 3,200 characters. The current task selects principles, excerpts and decisions (default 8,000-character workflow packet cap). |
| **Author ownership** | Picks the "best" sell and jumps straight to prose. | Defaults to planning, asks the author at four checkpoints with explicit choices (including `value_focus`), and writes only with the author's permission. |

---

For an invited peer review, related submissions, author responsibilities, a public reply or a correction, use the scoped [publication tasks](references/publication.md). Confirm review permission before opening a confidential manuscript.

## A complete first draft in one request

Ask the agent to draft from the supplied results, check the claims and return an independent preview file. The [first-draft guide](references/first-draft.md) connects source passages, five assessments, a results sequence, prose and a final readback. The agent writes and revises. The local controller checks LaTeX, carries the requested scope into the final reading and can flag abstract length or wording violations. `first-draft --compact` leaves repeated passages out of subsequent checks. Planning remains the default, and existing author checkpoints are unchanged.

For a single section, the agent chooses the task, section and contribution type before requesting details. For instance, `plan-task --task writing --section abstract --contribution theory --goal "State the bound" --compact` returns just the abstract template and relevant checks. Use the same scope without `--compact` for the full rules. On `audit --existing --review`, `--section` focuses the review brief. The scans still follow cross-references throughout the manuscript.

## Four steps from results to a submission plan

When you have a batch of results and need to turn them into a paper plan — **without initializing a stateful workflow** — run the stateless 4-step shaping contract (`plan-task --task shaping`).

| Step | PaperShaper prepares | Author decides |
| --- | --- | --- |
| **Results** | Maps claims to evidence and proposes what belongs in the main text or appendix. | Which contribution to lead with and what it needs. |
| **Strengthening** | Separates gaps that threaten validity from checks that could strengthen the submission. | What to fix, what to narrow, and what merits more work. |
| **Narrative** | Compares supported storylines and checks how they carry through the title, abstract, and first figure. | Which argument to tell and where its scope ends. |
| **Submission** | Compares reach, primary, and fallback venues and identifies what each would require. | Where to submit or whether to develop the paper further. |

### Evidence standards and venue fit

Combine these criteria for interdisciplinary work. Verify journal-specific requirements against current official sources.

- **Discipline** (`--domain`) sets the [evidence tests](references/domain-lenses.md), such as checking limiting cases in physics or matching compute budgets in ML.
- **Contribution** (`--contribution`) selects theory, empirical, causal, tool, benchmark, or negative-result criteria.
- **Venue** (`--venue-type`) selects a [review context](references/venue-archetypes.md), from flagship editorial triage to archival or soundness-first review.

---

## 60-second quick start

Requires **Python 3.9+** (standard library only — no `pip install`) and any agent host that reads `SKILL.md` and runs local Python commands. See [environment coverage](docs/environment.md).

**Install into Codex (or place the repository in your host's skills directory):**

```sh
mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills"
git clone https://github.com/SAFuDarren/paper-shaper.git "${CODEX_HOME:-$HOME/.codex}/skills/paper-shaper"
python3 "${CODEX_HOME:-$HOME/.codex}/skills/paper-shaper/scripts/framework.py" doctor
```

<details>
<summary>Windows PowerShell install</summary>

```powershell
$paperSkillRoot = if ($env:CODEX_HOME) { Join-Path $env:CODEX_HOME "skills" } else { Join-Path $HOME ".codex\skills" }
New-Item -ItemType Directory -Force -Path $paperSkillRoot | Out-Null
git clone https://github.com/SAFuDarren/paper-shaper.git (Join-Path $paperSkillRoot "paper-shaper")
py -3 (Join-Path $paperSkillRoot "paper-shaper\scripts\framework.py") doctor
```

</details>

**Start in your research project with plain language:**

- **Shape fresh results:**
  > Use `$paper-shaper` (`plan-task --task shaping`) for our physics/theory results. Classify what belongs in the main text vs. appendix, separate validity blockers from venue-upgrade checks, compare two narrative arcs, and propose a 3-tier venue ladder for me to choose from.
- **Audit an existing LaTeX draft:**
  > Use `$paper-shaper` to audit `./manuscript` in `--existing` mode with `--hygiene --double-blind` and `--render-md`. Check our claims against the recorded evidence without modifying any files.
- **Verify a reviewer rebuttal:**
  > Use `$paper-shaper` (`plan-task --task rebuttal` and `audit-rebuttal --existing`) to verify that every reviewer response matches the actual diff between our submitted and revised drafts.

### A finding from the synthetic benchmark

In the [synthetic theory benchmark](tests/benchmark_draft_quality.py), the audit places the registered claim beside the passage that uses it.

| Registered claim | Manuscript wording |
| --- | --- |
| `C1` · Conditional bound for the finite window `m <= 4` | “Our bound […] holds for all regimes” |

The audit flags `C1` for an evidence decision. The author can narrow the passage to the recorded scope or supply evidence for the extension.

<details>
<summary>Try the stateless CLI commands directly (read-only, no files written)</summary>

```sh
# 1. Stateless 4-step shaping contract (repeatable --domain, --contribution, --venue-type)
python3 scripts/framework.py plan-task --task shaping \
  --goal "Finite-size theoretical bound with small-scale numerical checks; compare archival vs. flagship" \
  --domain physics-math --contribution theory \
  --venue-type archival-disciplinary --venue-type multidisciplinary-flagship

# 2. Focused single-question principle lookup
python3 scripts/framework.py plan-task --task strengthening \
  --goal "Observational clinical association with repeated participant readings" \
  --domain bio-med --contribution causal --contribution empirical

# 3. Deterministic benchmark on built-in flawed synthetic LaTeX manuscripts
python3 tests/benchmark_draft_quality.py
```

</details>

---

## Choose the depth you need

| Depth | When to use | Key commands |
| --- | --- | --- |
| **1 · Focused question** | Check one decision (diagnose, venue, contribution, narrative, results, strengthening, writing, figures/carrier allocation, review, rebuttal) with zero setup. | `plan-task --task TASK --goal TEXT [--domain ...] [--contribution ...] [--venue-type ...]` |
| **2 · Stateless shaping** | Organize a batch of results into packaging, strengthening trade-offs, 2 narrative arcs, and a venue ladder before committing to prose. | `plan-task --task shaping --goal TEXT [...]` |
| **3 · Existing LaTeX audit & rebuttal** | Audit claims, numbers, runs, citations, multi-file `\input`/`.bib` hygiene, double-blind leaks, notation drift, and build logs; lock bounded edits and verify rebuttals. | `audit DIR --existing --spec audit.json --hygiene [--double-blind] [--notation ...] [--build-log ...] [--render-md]`, `check-edit`, `audit --previous`, `audit-rebuttal --existing` |
| **4 · Full R01–R08 workflow** | Collaborative planning and authorized writing with frozen receipts and four author checkpoints. The agent follows `next_steps`; `start --prepare` fills known hashes; `submit --render` self-checks and returns the author view. | `init`, `status`, `start --prepare`, `submit --render`, `review`, `authorize` (`help --advanced` for the rest) |

Operational walkthroughs for R01–R08, optional specialist skill bindings (`discover`/`bind`/`request`), `--edit-spec`, and cross-machine `relocate` live in [the workflow guide](docs/workflow.md). Audit and rebuttal schemas live in [references/manuscript-audit.md](references/manuscript-audit.md).

---

## Verification, boundaries & development

- **Zero dependencies & cross-platform CI**: tested across 18 CI environments (CPython 3.11–3.15 on Linux/Windows/macOS, plus Linux CPython 3.9/3.10 and PyPy 3.11), including pip-free `venv` smoke tests and CP1252 pipe encoding checks.
- **Honest boundaries**: the controller verifies record structure, hashes, edit bounds, and mechanical TeX/Bib consistency. It does **not** authenticate human messages, prove scientific correctness, or guarantee publication — the author judges research value and final submission. See [requirements & validation](docs/validation.md) for measured controller performance and opt-in synthetic model comparisons.
- **Run tests locally**:

```sh
python3 -m unittest discover -s tests -v
python3 tests/smoke_venv.py
python3 scripts/check_public_content.py --tracked
```

Keep real manuscripts, private results, and runtime work directories outside the public source tree; see [CONTRIBUTING.md](CONTRIBUTING.md).

**License:** [MIT](LICENSE). Optional third-party skills are installed separately under their own licenses.
