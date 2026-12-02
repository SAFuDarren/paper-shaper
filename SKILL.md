---
name: paper-shaper
description: Turn research results into an author-led manuscript plan, audit LaTeX claims against evidence, or verify reviewer rebuttals. Use to choose venues, shape narrative, place results in main text or appendix, prioritize minimal evidence gaps, support authorized section writing/scoped edits, or audit drafts and rebuttals. Do not use for standalone literature searches or grammar-only copyediting without manuscript planning or evidence auditing. 用于选刊、叙事、成果取舍、补强、稿件证据审计与审稿回复核对。默认只规划，逐轮人审。
metadata:
  runtime: "Python 3.9+; Windows, macOS, Linux; standard library only. Run doctor with the intended interpreter."
---

# PaperShaper

从已有成果与最近可比工作出发，找出站得住的核心贡献。完整成稿规划将投稿对象、读者路径、成果去向和补强作为同一方案比较；可暂定目标，先明示现有证据支持的写法与扩大主张所需检查。沿用[成稿评估标准](references/manuscript-evaluation.md)与[成稿决策流程](references/planning-records.md#成稿决策流程)。作者决定贡献重点、方案与正文授权。

## 场景入口

所有命令调用 Python 3.9+（虚拟环境用 `python`；Windows 用 `py -3`/`python`；macOS/Linux 用 `python3`）与 `<本skill>/scripts/framework.py`。首次或换环境先运行 `doctor`，不额外安装包。

| 场景 | 入口命令与说明 |
| --- | --- |
| 单一规划问题 | `plan-task --task TASK --goal 问题 [--contribution TYPE]`（`venue\|contribution\|narrative\|results\|strengthening\|writing\|figures\|rebuttal`；`theory\|empirical\|causal\|tool\|benchmark\|negative` 可重复或省略），只用返回原则与当前问题所需材料。 |
| 完整规划与协同写作 | 按下文 1–5 步走 `init` / `packet` / `start` / `validate` / `submit` / `review`。 |
| 核对已有 LaTeX 稿件或局部修订 | 先确认工作稿或冻结基线，用 `audit <稿件目录> --existing --spec <清单> [--hygiene] [--double-blind]` 核对段落/主张/证据，`check-edit` 查局部改动，`audit --previous` 增量复核，交付时核对源快照与 PDF，详见[稿件审计](references/manuscript-audit.md)。 |
| 核对审稿意见回复与稿件改动 | `audit-rebuttal`（既有稿可用 `--existing`）；先按需取 `plan-task --task rebuttal` 的原则。格式见[稿件审计](references/manuscript-audit.md#check-responses-to-reviewer-comments)。 |

## 完整工作流

1. **恢复与停机**：首次 `init <工作目录> --project-root <项目>`，已有进度运行 `packet <工作目录>` 恢复当前任务。返回等待人审、等待授权或完成停止时即停，不重做前轮。
2. **上下文与输入**：只加载当前任务、返修意见、已定决定、选定材料和所需能力。用 `attach`/`detach` 管片段；文件移动或移除时先 `reopen` 最早受影响轮，再用 `retire-input` 留存旧哈希后登记替代材料。超限须重选范围或显式调预算，不自动拆任务或截断。
3. **外接能力**：先 `discover`、`bind`（`--resource` 冻结额外入口；无默认阶段的能力须带 `--stage`），再 `start` 冻结版本（可加 `--emit-packet --emit-form` 合并输出）。`request` 为单个能力与选定材料生成小任务包，只读适用入口，不启动整套管线或改人审状态；中途换版本须 `reopen` 重绑。
4. **结构化记录与交稿**：R02/R04 按当前包指针读[研究记录契约](references/research-records.md)并用 `research_map.py`；R02 须由作者显式选 `value_focus`（单项推荐亦须选），R03 起继承 `author_focus`。用 `form` 取结果格式，`template` 取带版本绑定的 JSON 骨架；交稿前可先用 `validate` 只读预检，再 `submit` 冻结复核包并停止等待。`render` 输出作者复核表。
5. **人审、重开与迁移**：展示送审包时保留 `delivery_id`；收到针对该版本的真实回复后用 `review --delivery-id ... --decision approve|revise --message-ref ... --quote ...` 记录（多选项及 R02 重点用 `--selection-file`，不代选；旧目录补重点用 `reopen --node R02 --adopt-value-focus`）。上游变化用 `reopen`（重开 R05 及上游会退役旧写作节点并撤销授权）。换机或移目录先 `relocate --project-root <新根>`（移位能力加 `--provider CAP=PATH`）预检通过再 `--apply`。

`help` 列全部命令与契约。状态写入、版本校验、依赖、缺项、审批绑定与上下文预算由程序处理，不在提示词重演。默认 `plan_only`，写作须用 `authorize` 授权到具体单元。外接 skill 结果（含自查或 PASS）统一交作者复核；缺少 skill 时用可用工具或列明缺项，由用户决定安装与投稿。
