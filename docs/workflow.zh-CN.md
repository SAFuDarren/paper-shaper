# 人与 AI 如何协同

[返回首页](../README.zh-CN.md) · [English](workflow.md)

**AI 把复杂材料整理成可判断、可写作的方案；作者决定什么值得讲、怎样组织、哪里展开和如何表达。每轮看具体成果，确认后推进。** 程序保存进度、依据与选择，帮助双方接续工作。

## 从项目资料到文章定稿

```mermaid
---
config:
  theme: base
  look: classic
  layout: dagre
  themeCSS: ".edgeLabel rect, .labelBkg { opacity: 1 !important; }"
  themeVariables:
    fontFamily: 'Arial, "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif'
    fontSize: 16px
    primaryColor: '#ffffff'
    primaryTextColor: '#24292f'
    primaryBorderColor: '#8c959f'
    lineColor: '#8c959f'
    textColor: '#24292f'
    edgeLabelBackground: '#f6f8fa'
  flowchart:
    htmlLabels: false
    nodeSpacing: 24
    rankSpacing: 24
    padding: 12
    wrappingWidth: 180
    curve: linear
---
flowchart LR
    A["资料与目标<br/>人：确定目标<br/>AI：初读项目"]
    B["成果与证据<br/>人：核对补充<br/>AI：梳理成果"]
    C["主线与提纲<br/>人：决定取舍<br/>AI：提供方案"]
    D["逐节协作<br/>人：确认写作<br/>AI：规划反馈"]
    E["复核与定稿<br/>人：修改定稿<br/>AI：整合检查"]

    A --> B --> C
    C -->|确认| D
    D -->|完成| E
    D -.->|调方案| C
    E -.->|改章节| D
```

每轮交付经作者复核后推进，修改意见带回对应步骤。从主线与提纲开始，再由作者逐节选择：自己写并获取反馈、获得表达支持，或授权 AI 起草指定内容。

## 每轮的输入、交付与人的决定

AI 先从已提供的项目与可访问来源获取材料，只向人索取仍缺的信息、偏好和决策。下表中的人审必须对应本轮的具体交付版本。

| 阶段 | 人提供什么 | AI 获取和处理什么 | 本轮具体交付 | 人判断和决定什么 |
| --- | --- | --- | --- | --- |
| **R01 明确目标** | 项目入口、不可自行获得的硬约束、目标偏好；也可以说目标未定 | 初读项目和已有结果；比较期刊、会议或暂定类别，核对适用年份、track 与文章类型 | **目标简报**：文章要达到的目的、读者、投稿目标或暂定类别、范围、约束、未知项与回补时点 | 选定目标、读者与范围；暂定目标同时约定回看时点 |
| **R02 成果、证据与价值分析** | 补充查找后仍缺的私有材料，指定冲突材料的权威版本，纠正研究理解，明确选择希望突出的成果和重点 | 读取定义、证明、实现、输入输出、结果、图表和文献；区分已证、有限实例、实验、条件结论与待证事项；应用 `rigor` 清单（跨接口桥接、障碍与执行拆因、泄漏排雷、防伪同构与破坏性对照） | **项目理解、证据地图、参考文献与价值分析卡**：成果 ID、推理链、实际检查与缺口；附来源索引、候选去向和关系记录供程序核对 | 研究是否被准确理解，有无遗漏或过度主张；缺口是否影响后续；明确选择重点后再规划主线，AI 推荐单独标示 |
| **R03 目标原则与范例** | 不可访问的内部要求，以及对范例做法的取舍 | 查当前官方要求；分析少量互补同类论文如何组织贡献、结果、关键图表和技术内容 | **目标要求、范例分析、建议原则**：来源与核查日期、可借鉴做法及不适用之处；硬要求、范例归纳、AI 建议分开写 | 选择采用哪些组织原则与范例做法；确认适用的官方要求 |
| **R04 价值与主线** | 在已确认重点下选择主线、主例和范围 | 继承作者确认的重点，基于已确认证据比较主线；说明读者意义、已有工作的准确增量、突出什么、弱化什么及代价 | **主线候选与推荐**：每个方案的核心问题、主张、成果／推理步骤 ID、比较依据和缺口；按证据给出实际可行的选项 | 明确选定核心贡献、主线、主例与结论范围；AI 可以推荐，选择由人作出 |
| **R05 架构与详略** | 对阅读节奏、正文／附录、篇幅和章节处理顺序的选择 | 将主线落实为各节的问题、作用、入口／出口理解、主张与证据；按 `craft-carrier` 与画图三秒否决测试分配文字、表格、数据图与示意图；检查覆盖、重复和预算 | **提纲、详略分配与单元计划**：重点展开／正常解释／简述／附录／不纳入，以及理由；章节列表与处理顺序 | 决定先讲什么、哪里展开、哪里快速带过；选择“全部先规划”或“逐节规划后写作” |
| **R06 逐节规划** | 对当前单元内容、顺序和深度的判断；可选口述、例子或表达偏好 | 只读本单元必要的定义、结果、证明、实现、图表与引用，按 `craft-carrier` 为证据块定主载体并安排内容块衔接 | **本单元写作路线**：要回答的问题、必含内容、解释顺序、证据／引用、术语与图表作用、展开／压缩提示、缺口，供作者据此写作 | 本节写什么、怎样组织、讲多深；批准仅绑定当前单元的当前版本 |
| **R07 授权后协同写作** | 明确指定单元和方式；人写反馈模式下提供文本或口述 | 使用已批准章节包与相邻文本，按约定做人写反馈、局部表达支持或指定草稿，标出实质修改 | **当前单元文本或反馈**；按选定范围与方式，保留已定贡献、结构、详略与科学条件 | 是否准确传达本人意思，详略、语气、措辞是否合适；人决定最终表达 |
| **R08 全文复核** | 对整体价值、重心、阅读效果以及是否完成的判断 | 核内容、结构、引用、语言与目标适配；记录实际覆盖和未检查项，执行任务实际需要的格式／渲染检查 | **完整稿与检查结果**：已检查内容、剩余问题及需回退的位置 | 决定完成或继续修改，并安排后续投稿 |

## 每一轮都经过同一个交接循环

R02 的价值重点需要显式选择，即使只有一个推荐；后续每轮与外接 skill 请求带上选中成果的具体内容、作者实际给出的理由和确认版本。调整重点回 R02 复核，再更新后续规划。

每轮复核包包含**具体成果、依据、变化与待补项、需要选择的事项**。展示待审包时保留其 `delivery_id`，记录作者对这一版的选择或修改意见时传给 `review --delivery-id`。回复所指版本不清时，重新展示待审版本请作者决定。重新提交会生成新标识。恢复包带回最近修改意见和前版成果指针，后续章节与全文复核按需索引已确认文本及作者输入。需要调整上游取舍时，作者确认变化及影响范围，再用 `reopen` 接回相应任务。

## 一部分一部分地推进

R05 的 `unit_plan` 确定单元列表与顺序。单元可以是一节或其他明确范围，作者按自己的节奏推进，并为不同单元选择合适的支持方式。

默认 `plan_only` 交付完整章节规划。准备进入协同写作时，作者选定单元与支持方式，用 `authorize` 记录明确授权。程序按已授权范围推进；其余单元保留为待决定事项。

## 审查已有稿件

用户想知道稿件有什么问题时，走[只读审稿入口](../references/manuscript-audit.md#read-only-manuscript-review)，用返回的原则逐项核对稿件。作者要求进一步修订时，再进入下面的流程。

## 已有 LaTeX 初稿的三步轻量塑形闭环

若项目已有可编译的工作稿、需要在有限时间内完成聚焦修改或投稿前核查，而无需重走完整 R01–R08 状态机，可直接走无状态三步闭环：

1. **诊断**：用 `plan-task --task TASK --goal ... [--contribution TYPE] [--domain DOMAIN]` 只加载当前问题所需的评估、诊断或载体/写作原则（例如用 `diagnose` 查跨接口桥接与最小破坏性对照，用 `figures` 取 `craft-carrier` 与 `carrier_checklist`），再运行 `audit <稿件目录> --existing --spec audit.json --hygiene [--double-blind]` 锁定源文件快照，同步检查选定段落、数值、图表运行记录、引用、未解析 `\ref`/`\cite`、草稿标记及双盲匿名风险。
2. **受控局部修订**：经作者确认修改范围后执行改写，并用 `check-edit <稿件目录> --before 旧稿 --after 新稿 --lines 起始:结束`（或 `--target-begin`/`--target-end`）核对未授权段落保持不变且满足必含/禁用措辞要求。
3. **增量复核与交付锁定**：用 `audit <稿件目录> --existing --spec audit.json --previous report1.json [--hygiene]` 仅复核受改动影响的条目，并在本地构建后核对 PDF 与声明的 `source_sha256` 字节一致。

## 专业 skill 如何接入

检索、论文精读、引用核查、写作、绘图、审稿和文档输出都是可选能力。每次只交给选中 skill **当前目标、必要材料、一个明确输出**，再把成果纳入当前轮交付；由当前轮统一交人复核。外接能力围绕已确认目标完成本次任务；发现需要调整方向的问题时，提交建议，由作者决定。

例如，将反防御性写作以 `narrative-review` 绑定到 R04 或 R06。宿主 AI 按 `request` 的目标和选定材料执行，将输出纳入本轮 `artifacts`。新增绑定放在本轮 `start` 前；已开始时先 `reopen` 再绑定。

```sh
python3 scripts/framework.py discover --stateless
python3 scripts/framework.py plan-task --task shaping --goal "..." --discover-skills
python3 scripts/framework.py bind ./paper-work \
  --capability paper-reading \
  --from-discovered nature-paper-card \
  --hint "只分析指定论文并输出一张参考卡。"
```

单项图表任务用 `plan-task --task figures --goal "..." --discover-skills`。选图时按返回的原则匹配主张、证据和呈现方式。需要交付成图时，将数据、主张和验收要求交给选定的能力，并核对实际渲染结果。已安装的 `scientific-figure-workflow` 会列在候选中。

单项选刊核对稿件类型适用的官方标准和可比的已发表文章。[单项证据检查](../references/planning-records.md#scoped-venue-evidence)把证据缺失或冲突的候选标为暂定。`plan-task --task venue --goal "..." --venue-type TYPE` 可取得期刊或会议类别的起始惯例。将返回的 `venue_conventions_record` JSON 对象另存为文件，交给后续任务的 `--conventions FILE`。`venue_conventions` 是惯例摘要。单项写作、图表、审稿和修改也可直接用 `--venue-type` 获取起始惯例，并沿用当前任务的原则。显式传入的 `--conventions` 优先。

若外接能力除入口文件外还需冻结配套文件，按文件重复使用 `bind --resource relative/path`。中途更换能力版本须先 `reopen` 再重绑。

## 控制器常用操作（R01–R08）

以下流程可用于烟雾测试；真实项目请将工作目录放在公开源码树之外，并传入实际项目根目录：

```sh
python3 scripts/framework.py doctor
python3 scripts/framework.py init ./paper-work --project-root .
python3 scripts/framework.py start ./paper-work --prepare
```

每次返回都带 `next_steps`：按顺序可直接运行的命令，只需替换列出的占位符（作者原话、消息引用或文件路径）。`start --prepare` 生成 `drafts/<节点>/`，其中的 `result.json` 和各 JSON 骨架已填好冻结哈希与 ID，`to_fill` 列出剩余内容。补完后运行：

```sh
python3 scripts/framework.py submit ./paper-work --result ./paper-work/drafts/R01/result.json --render
```

`submit` 先做与 `validate` 相同的预检，用同一交付中的草稿补全空的 `research_map_sha256`、`manuscript_sha256`，按契约生成并绑定自检报告，`--render` 直接返回作者视图。

在写作规范契约 2 下，R03–R08 的任务包带有 `craft_checklist`，包含当前阶段的规则 ID 和最多 12 条要点。放不下的要点按 `more` 里的引用查阅。程序先为规则 ID 和引用预留预算，再取可选内容。如需补看省略的模板，用更大的 `--max-chars` 重跑同一个 `packet`，保留章节和投稿惯例。`revise-draft` 的每一遍也各带一份检查清单。

新工作目录默认用阶梯契约和**紧凑节奏**：作者只在四个决策点回复（立项与焦点；成稿方案与骨架；章节规划与写作授权；成稿终审）。在一个决策点内，若前一交付的每个选择只有一个选项或有一个标为 `"recommended": true` 的推荐项，agent 可以接着做下一项。把 `render` 的作者视图给作者看，再用 `review --delivery-id <决策点 ID> --decision approve|revise --message-ref ... --quote ...` 一次记录。选项用 `--select 决策=选项`（或 `节点.决策=选项`），R02 重点用 `--focus ID[,ID] [--focus-reason ...]`，作者规则用 `--prefer`，在章节规划决策点可加 `--authorize-writing` 一并记录写作授权。作者选了非推荐项时，据此做的后续交付会被标为过期重做。`init --cadence strict` 保留逐项审批，`--legacy-v1` 保留旧契约。`help` 列核心命令，`help --advanced` 列全部。

## 复杂项目理解与小上下文控制

R02 在提出主线前，先通过标准库索引器追踪源码入口并交付项目理解、研究地图（[研究记录契约](../references/research-records.md)）、推理链及价值分析卡，核对版本、候选覆盖、跨记录引用、推导环与已声明缺口。旧工作目录可通过 `reopen --node R02 --adopt-value-focus` 显式升级。

- `packet` 只装载当前轮次、相关已批摘要与决策、选定材料片段及已绑能力，默认上限 **8,000 字符**（超限显式报错，不静默截断）。
- `attach` 选定文件行范围，`detach` 移出片段并保留哈希，`retire-input` 在 `reopen` 后退役已移动或删除的输入并留存历史记录。

## 受控局部改稿与项目迁移

- **局部改稿核对**：用 `check-edit WORK --before 旧稿 --after 新稿` 配合可重复 `--lines 起始:结束`、`--require-text`/`--forbid-text` 或 `--target-begin`/`--target-end` 核对未授权区域未被修改；写作交付可在 `start` 时附加 `--edit-spec` 绑定基线与边界。
- **跨目录/换机迁移**：完整复制项目与工作目录后，先运行 `relocate ./paper-work --project-root ./moved-project`（移动外接能力时加 `--provider CAPABILITY=PATH`）做只读预检，通过后再加 `--apply` 应用并恢复进度。

程序维护流程、版本和记录，作者复核研究与表达。图和本页供读者了解协作方式；阶段契约见 [`config/stages.json`](../config/stages.json)，顺序与状态检查由 [`scripts/framework.py`](../scripts/framework.py) 和 [`scripts/workflow_state.py`](../scripts/workflow_state.py) 实现。使用时按当前轮加载必要材料，保持上下文集中。
