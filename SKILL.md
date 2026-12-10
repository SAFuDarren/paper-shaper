---
name: paper-shaper
description: Turn research results into an author-led manuscript plan, audit LaTeX claims against evidence, or verify reviewer rebuttals. Use to choose venues, shape narrative, place results in main text or appendix, prioritize minimal evidence gaps, support authorized section writing/scoped edits, or audit drafts and rebuttals. Do not use for standalone literature searches or grammar-only copyediting without manuscript planning or evidence auditing. 用于选刊、叙事、成果取舍、补强、稿件证据审计与审稿回复核对。默认只规划，作者在四个决策点拍板。
metadata:
  runtime: "Python 3.9+; Windows, macOS, Linux; standard library only. Run doctor with the intended interpreter."
---

# PaperShaper

从已有成果与最近可比工作出发，找出站得住的核心贡献，再按读者有限的注意力组织成稿。评估沿用[成稿评估标准](references/manuscript-evaluation.md)与[成稿决策流程](references/planning-records.md#成稿决策流程)。作者决定贡献重点、方案与正文授权。

所有命令用 Python 3.9+ 调用 `<本skill>/scripts/framework.py`（Windows 用 `py -3`/`python`，macOS/Linux 用 `python3`）。首次或换环境先运行 `doctor`，不额外安装包。

## 按用户意图进入

| 用户想要 | 入口 |
| --- | --- |
| 先聊聊这些成果能写成什么 | `plan-task --task shaping --goal 问题`；单个问题用 `--task venue`、`narrative`、`results`、`strengthening`、`writing` 或 `figures`。不建工作目录。谈定后用 `init --seed 笔记` 带入正式流程。 |
| 把成果写成论文 | `init <工作目录> --project-root <项目>`，之后只跟着每次返回的 `next_steps` 走。 |
| 修改已有 LaTeX 草稿 | `revise-draft <稿件目录> --entry main.tex` 按四遍由粗到细修改，`check-edit --pass` 核对每遍范围。只做检查用 `audit <稿件目录> --existing --entry main.tex --hygiene --ladder --wording`，证据核对见[稿件审计](references/manuscript-audit.md)。 |
| 拆解一篇范文 | `plan-task --task xray --goal 范文与关注点` |
| 核对审稿回复 | 先取 `plan-task --task rebuttal` 的原则，再用 `audit-rebuttal`（既有稿加 `--existing`）。 |

## 完整流程

1. **跟着 `next_steps`。** 每条都是可直接运行的命令，只替换列出的占位符：作者原话、消息引用或文件路径。`start --prepare` 生成草稿夹并填好已知哈希与 ID，`to_fill` 列出剩余内容；`submit --render` 预检、自检（也可单独运行 `selfcheck`）、冻结并返回作者视图。
2. **作者只在四个决策点回复**：立项与焦点、成稿方案与骨架、章节规划与写作授权、成稿终审。把 `render` 的作者视图给作者看，再用作者原话记录 `review`；选项用 `--select 决策=选项`，R02 重点用 `--focus`，不代选。作者没选推荐项时，据此做的后续交付会被标为过期并重做。
3. **结构化记录**：R02/R04 读[研究记录契约](references/research-records.md)并用 `research_map.py`；只加载当前任务、已定决定和选定材料。返修、重开、迁移、外接能力绑定和逐轮审批（`init --cadence strict`）见 `help --advanced`。

状态、版本、依赖、审批绑定与上下文预算由程序检查，不在提示词重演。默认只规划，写作须作者授权。外接 skill 的结果（含自查通过）都交作者复核；缺少 skill 时说明缺项，由用户决定是否安装。
