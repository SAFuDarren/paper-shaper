---
name: paper-shaper
description: Plan, review or revise a research manuscript with PaperShaper criteria. Use for “what is wrong with this draft?”, “review my paper”, “看看这篇文章有什么问题” or “帮我审稿”, and for venue fit, contribution, narrative, results, strengthening, figures, authorized first drafts from results (一键成文、直接写一版), rebuttal drafting or checking whether a reply matches the actual manuscript changes. The agent selects and applies relevant criteria without waiting for the user to name them. Standalone literature search and grammar-only copyediting are separate tasks. 默认只规划，已有稿可只读审查。
metadata:
  runtime: "Python 3.9+; Windows, macOS, Linux; standard library only. Run doctor with the intended interpreter."
---

# PaperShaper

从已有成果与最近可比工作出发，找出站得住的核心贡献，再按读者有限的注意力组织成稿。评估沿用[成稿评估标准](references/manuscript-evaluation.md)与[成稿决策流程](references/planning-records.md#成稿决策流程)。作者决定贡献重点、方案与正文授权。

用 Python 3.9+ 调用 `<本skill>/scripts/framework.py`（Windows 用 `py -3`/`python`，macOS/Linux 用 `python3`）；首次或换环境先跑 `doctor`，不额外安装包。

## 按用户意图进入

| 用户想要 | 入口 |
| --- | --- |
| 聊聊成果能写成什么 | `plan-task --task shaping --goal 问题`；单项用 `--task venue`/`contribution`/`narrative`/`results`/`strengthening`/`writing`。无状态；谈定后 `init --seed 笔记` 转正式流程。 |
| 诊断硬伤、桥接漏洞或替代解释 | `plan-task --task diagnose --goal 问题`，按需加 `--contribution`/`--domain`，先找最脆前提与最小破坏性对照。 |
| 审查已有稿问题（只读） | 先判贡献类型与学科。LaTeX 用 `audit <目录> --existing --review --entry main.tex`（应用 `review_brief` 与发现）；其他稿用 `plan-task --task review --goal 问题`，按需加 `--contribution`/`--domain`，见[审稿步骤](references/manuscript-audit.md#read-only-manuscript-review)。 |
| 继续已有工作 | `status <工作目录>`，跟随 `next_steps`。 |
| 明确要直接出完整初稿、少来回确认 | 无在途流程时按[初稿步骤](references/first-draft.md)用 `first-draft 项目 --source 材料`，自行填评估、写独立初稿、核稿并返修。已有流程按原审批继续。 |
| 把成果写成论文 | `init <工作目录> --project-root <项目>`，之后跟随 `next_steps`。 |
| 修改已有 LaTeX 草稿 | `revise-draft <目录> --entry main.tex` 给四遍方案；授权后按当前遍 `pass_checklists` 修改，用 `check-edit --pass` 核对范围。 |
| 拆解范文 | `plan-task --task xray --goal 范文与关注点` |
| 决定文字/表格/作图或出图 | `plan-task --task figures --goal 问题 --discover-skills`。先按 `craft-carrier` 与三秒否决测试选载体，再选图型或交已安装 skill 出图验图。 |
| 起草或核对审稿回复 | `plan-task --task rebuttal --goal 问题`；凡需核对实际改动（含起草加核对），跑[程序审计](references/manuscript-audit.md#check-responses-to-reviewer-comments)再判证据是否支撑回复。 |

单问用对应 `plan-task`（长任务加 `--compact` 省上下文；`audit --review` 与 `revise-draft` 也支持 `--compact`），把原则、模板和步骤落到当前材料。审稿逐项给优先级、位置、判据与最小修正，缺证标待核；有审计规格用 `--spec` 代 `--entry`。涉具体期刊时按 `venue_steps` 填模板跑 `--venue-evidence`；已有评估时将 `venue_conventions_record` 存 JSON 供后续 `--conventions`。

## 完整流程

1. **执行任务**：按任务包原则、专项 editorial_checks、模板和 `craft_checklist` 准备交付（有 `more` 按规则 ID 查），再跟 `next_steps` 替换占位符执行。`start --prepare` 生成草稿夹并填已知哈希/ID，`to_fill` 列余项；`submit --render` 预检、自检（也可单独跑 `selfcheck`）、冻结并返回作者视图。
2. **四个作者决策点**：立项与焦点、成稿方案与骨架、章节规划与写作授权、成稿终审。将 `render` 作者视图交作者，用原话记 `review`（`--select 决策=选项`，R02 重点用 `--focus`，不代选）；未选推荐项会使后续暂定交付过期重做。
3. **结构化记录**：R02/R04 读[研究记录契约](references/research-records.md)并用 `research_map.py`，只加载当前任务、已定决定和选定材料。返修、重开、迁移、能力绑定与逐轮审批（`init --cadence strict`）见 `help --advanced`。

状态、版本、依赖、审批绑定与预算由程序校验。默认只规划，写作须作者授权；外接 skill 结果交作者复核，缺 skill 说明缺项由用户决定。
