<div align="center">

# PaperShaper

**From raw research to a clear, defensible paper — with you in charge.**

[中文说明](README.zh-CN.md) · [Workflow Guide](docs/workflow.md) · [Validation](docs/validation.md) · [Environment](docs/environment.md) · [Contributing](CONTRIBUTING.md)

[![Tests](https://github.com/SAFuDarren/paper-shaper/actions/workflows/tests.yml/badge.svg)](https://github.com/SAFuDarren/paper-shaper/actions/workflows/tests.yml)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B%20stdlib%20only-2563EB)
![Entry Size](https://img.shields.io/badge/SKILL.md-%3C%203%20KB-0D9488)
[![License: MIT](https://img.shields.io/badge/license-MIT-475569)](LICENSE)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero-en-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/hero-en-light.svg">
  <img alt="PaperShaper overview: 3 progressive entry modes across 5 domains, 6 contribution types, and 6 venue archetypes" src="assets/hero-en-light.svg" width="100%">
</picture>

PaperShaper is a cross-disciplinary agent skill and zero-dependency Python controller for researchers. Use it to **organize raw results into a coherent story, prioritize minimal strengthening checks, compare venue archetypes, audit existing LaTeX manuscripts, or verify reviewer rebuttals** — without letting AI invent claims, silently expand scope, or rewrite unapproved paragraphs.

---

## Why PaperShaper instead of bare prompting?

| Concern in real manuscripts | Bare LLM prompting | PaperShaper |
| --- | --- | --- |
| **Overclaiming & scope drift** | Smooths conditional or finite findings into headline breakthroughs. | Separates `proved`, `conditional`, `finite_check`, and `open` claims; renders registered scope beside manuscript passages (`audit --render-md`). |
| **Field & venue blindness** | Gives one generic outline regardless of discipline or journal tier. | Combines **5 domain lenses × 6 contribution types × 6 venue archetypes** on demand so framing matches editorial triage vs. specialist review. |
| **Unapproved rewrites** | Quietly edits untouched paragraphs or drops caveats during revision. | Enforces line-range and marker edit locks (`check-edit`) and pins PDF delivery bytes to the declared source snapshot. |
| **Prompt & context bloat** | Pastes huge checklists into every turn. | Keeps `SKILL.md` under **3 KB** (`<= 3,200` chars); loads only the current task's principles, excerpts, and decisions (default 8,000-char packet cap). |
| **Author ownership** | Picks the "best" sell and jumps straight to prose. | Defaults to planning, requires explicit author decisions (`value_focus`, `delivery_id`), and authorizes writing one unit at a time. |

---

## Core 4-step shaping pipeline

When you have a batch of results and need to turn them into a paper plan — **without initializing a stateful workflow** — run the stateless 4-step shaping contract (`plan-task --task shaping`).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/shaping-pipeline-en-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/shaping-pipeline-en-light.svg">
  <img alt="Core 4-step shaping pipeline separating AI preparation from author decisions" src="assets/shaping-pipeline-en-light.svg" width="100%">
</picture>

### Cross-disciplinary & venue evaluation map

PaperShaper decouples **disciplinary standards** (`--domain`), **contribution method** (`--contribution`), and **publication paradigm** (`--venue-type`). Mix multiple lenses for interdisciplinary work; concrete per-journal rules are still verified against current official primary sources.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/domain-venue-map-en-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/domain-venue-map-en-light.svg">
  <img alt="5 domain lenses, 6 contribution methods, and 6 venue evaluation archetypes" src="assets/domain-venue-map-en-light.svg" width="100%">
</picture>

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

### What the output looks like

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/workbench-preview-en-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/workbench-preview-en-light.svg">
  <img alt="Workbench output preview showing stateless 4-step shaping and read-only claim-vs-passage LaTeX audit" src="assets/workbench-preview-en-light.svg" width="100%">
</picture>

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
| **1 · Focused question** | Check one decision (venue, contribution, narrative, results, strengthening, writing, figures, rebuttal) with zero setup. | `plan-task --task TASK --goal TEXT [--domain ...] [--contribution ...] [--venue-type ...]` |
| **2 · Stateless shaping** | Organize a batch of results into packaging, strengthening trade-offs, 2 narrative arcs, and a venue ladder before committing to prose. | `plan-task --task shaping --goal TEXT [...]` |
| **3 · Existing LaTeX audit & rebuttal** | Audit claims, numbers, runs, citations, multi-file `\input`/`.bib` hygiene, double-blind leaks, notation drift, and build logs; lock bounded edits and verify rebuttals. | `audit DIR --existing --spec audit.json --hygiene [--double-blind] [--notation ...] [--build-log ...] [--render-md]`, `check-edit`, `audit --previous`, `audit-rebuttal --existing` |
| **4 · Full R01–R08 workflow** | High-stakes collaborative planning and unit-by-unit authorized writing with frozen receipts, `value_focus`, `template`, `validate`, `render`, `reopen`, and `relocate`. | `init`, `packet`, `start`, `form`, `template`, `validate`, `submit`, `render`, `review`, `authorize`, `discover`/`bind`/`request` |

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
