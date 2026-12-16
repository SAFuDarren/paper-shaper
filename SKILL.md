---
name: paper-shaper
description: Plan, review or revise a research manuscript with PaperShaper criteria. Use for “what is wrong with this draft?”, “review my paper”, “看看这篇文章有什么问题” or “帮我审稿”, and for venue fit, contribution, narrative, results, strengthening, figures, authorized writing, rebuttal drafting or checking whether a reply matches the actual manuscript changes. The agent selects and applies relevant criteria without waiting for the user to name them. Standalone literature search and grammar-only copyediting are separate tasks. 默认只规划，已有稿可只读审查。
metadata:
  runtime: "Python 3.9+; Windows, macOS, Linux; standard library only. Run doctor with the intended interpreter."
---

# PaperShaper

从已有成果与最近可比工作出发，找出站得住的核心贡献，再按读者有限的注意力组织成稿。评估沿用[成稿评估标准](references/manuscript-evaluation.md)与[成稿决策流程](references/planning-records.md#成稿决策流程)。作者决定贡献重点、方案与正文授权。

所有命令用 Python 3.9+ 调用 `<本skill>/scripts/framework.py`（Windows 用 `py -3`/`python`，macOS/Linux 用 `python3`）。首次或换环境先运行 `doctor`，不额外安装包。

## 按用户意图进入

| 用户想要 | 入口 |
| --- | --- |
| 先聊聊这些成果能写成什么 | `plan-task --task shaping --goal 问题`；单个问题用 `--task venue`、`contribution`、`narrative`、`results`、`strengthening` 或 `writing`。不建工作目录。谈定后用 `init --seed 笔记` 带入正式流程。 |
| 诊断结果硬伤、桥接漏洞或替代解释 | `plan-task --task diagnose --goal 问题`，按需传 `--contribution`、`--domain`。不建工作目录，先查跨接口桥接、最脆前提与最小破坏性对照。 |
| 看已有稿有什么问题（只读） | 先从稿件判断贡献类型和学科。LaTeX 用 `audit <稿件目录> --existing --review --entry main.tex`，应用 `review_brief` 和程序发现。其他可读稿件用 `plan-task --task review --goal 问题`。两者均按需传 `--contribution`、`--domain`。详见[审稿步骤](references/manuscript-audit.md#read-only-manuscript-review)。 |
| 继续已有工作 | `status <工作目录>`，跟随 `next_steps`。 |
| 把成果写成论文 | `init <工作目录> --project-root <项目>`，之后跟随每次返回的 `next_steps`。 |
| 修改已有 LaTeX 草稿 | `revise-draft <稿件目录> --entry main.tex` 给出四遍修改方案。获授权后按当前遍的 `pass_checklists` 执行，用 `check-edit --pass` 核对范围。 |
| 拆解一篇范文 | `plan-task --task xray --goal 范文与关注点` |
| 决定用文字、表格还是作图 / 出图 | `plan-task --task figures --goal 问题 --discover-skills`。先按 `craft-carrier` 区分正文、表格、数据图与示意图，再选图型或交适用已安装 skill 出图并验图。 |
| 起草或核对审稿回复 | `plan-task --task rebuttal --goal 问题`。起草按意见与证据逐条组织。只要要求核对实际改动（含起草加核对），就执行[程序审计](references/manuscript-audit.md#check-responses-to-reviewer-comments)，再判断证据是否支持回复。 |

用户只问一个问题时，用对应 `plan-task`。把返回的原则、适用模板和步骤用于当前稿件或成果。审稿逐项给出优先级、稿件位置、判据及最小修正，缺证据的判断标待核。已有证据审计规格时用 `--spec` 代替 `--entry`。有具体首投或备选时，按 `venue_steps` 核对来源，填返回的证据模板，执行 `--venue-evidence` 再给建议。已有投稿评估时，将 `plan-task --task venue` 返回的 `venue_conventions_record` 存为 JSON，并在后续任务传 `--conventions`。

## 完整流程

1. **执行当前任务。** 用任务包的原则、模板和 `craft_checklist` 准备交付，有 `more` 时按列出的规则 ID 查阅，再跟随 `next_steps`。每条都是可直接运行的命令，只替换列出的占位符：作者原话、消息引用或文件路径。`start --prepare` 生成草稿夹并填好已知哈希与 ID，`to_fill` 列出剩余内容；`submit --render` 预检、自检（也可单独运行 `selfcheck`）、冻结并返回作者视图。
2. **作者只在四个决策点回复**：立项与焦点、成稿方案与骨架、章节规划与写作授权、成稿终审。把 `render` 的作者视图给作者看，再用作者原话记录 `review`；选项用 `--select 决策=选项`，R02 重点用 `--focus`，不代选。作者没选推荐项时，据此做的后续交付会被标为过期并重做。
3. **结构化记录**：R02/R04 读[研究记录契约](references/research-records.md)并用 `research_map.py`；只加载当前任务、已定决定和选定材料。返修、重开、迁移、外接能力绑定和逐轮审批（`init --cadence strict`）见 `help --advanced`。

状态、版本、依赖、审批绑定与上下文预算由程序检查，不在提示词重演。默认只规划，写作须作者授权。外接 skill 的结果（含自查通过）都交作者复核；缺少 skill 时说明缺项，由用户决定是否安装。
