# 写作、图表与终审表达标准

适用于 R05（架构与详略）、R06（章节规划）、R07（授权写作）与 R08（全文复核），也支持通过 `plan-task --task writing` 或 `plan-task --task figures` 按需加载。本标准提炼跨期刊/会议的共性表达底线，与[读者模型](reader-model.md)和按层组织的[写作工艺](writing-craft.md)互补协同，不替代具体目标在 R03 `venue_review` 中核实的当届官方格式、篇幅与政策要求。

## 1. 首屏与主张边界（Title / Abstract / Introduction）

<!-- principle: frontmatter -->
标题与摘要只承诺正文已证明或已验证的范围，不把有限条件、特例或待检假说扩大为一般结论。引言在首屏面向目标读者交代五个要素：要解决的问题、最近可比工作的瓶颈、本文核心增量及成立条件、主要结果与直觉路线、以及核心局限与边界。不要把跨方向读者需要理解的核心突破埋在过多子领域术语之后；凡在首屏预告的主张，均须在正文对应位置给出完整前提与证据。速览层与跨分辨率一致性细则见 `writing-craft.md`（`craft-l0` / `craft-l2`）。[NeurIPS Reviewer Guidelines](https://neurips.cc/Conferences/2026/ReviewerGuidelines) · [APS Physical Review Letters Criteria](https://journals.aps.org/prl/info/infoL.html)
<!-- /principle -->

## 2. 理论与实证叙述分层

<!-- principle: exposition -->
按主要贡献形态分层组织正文，使审稿人在有限时间内先看懂“成立什么与为什么成立”，再核查细节（段落、数学、论证与实验生成细则见 `writing-craft.md` `craft-l3-*`）：

- **理论、证明或界**：主文先给技术概览（Technical Overview）——正式陈述主定理与前提、说明直接套用已有技术会卡在何处、勾勒关键证明思路，再展开形式化引理与完整证明。每条定理显式绑定所依赖的假设编号与量词边界，避免正文叙述悄然放宽前提。
- **实证、系统、因果或基准**：主文说明实验设计如何区分本文主张与最强替代解释；同步报告样本量、重复次数或随机种子、中心趋势与不确定性（标准差、置信区间或精确检验统计量与精确 $p$ 值）、计算与调参预算、以及同口径基线设置。
- **诚实局限性**：集中或随结果显式交代方法失效边界、未满足的理想条件与开放问题，不靠模糊措辞掩盖短板；具体证明细节与长篇辅助实验归入附录并保持可追溯。

[STOC/FOCS 评审与技术概览惯例](https://acm-stoc.org/) · [Nature Portfolio Reporting Summary](https://www.nature.com/nature/for-authors/editorial-policies) · [Mensh 与 Kording 论文结构指南](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1005619)
<!-- /principle -->

## 3. 图表与视觉叙事

<!-- principle: figures -->
每张主图或主表只承载一个明确论点，直接绑定它所支撑的核心主张及数据/代码来源；若删去后不削弱读者理解或证据链，移入附录或舍去。图注必须自洽（self-contained）：读者不回查正文即可读懂坐标轴、单位、误差棒含义、比较对象与核心结论。基于认知特性的文字、表格、数据图与示意图分配原则见 `writing-craft.md`（`craft-carrier`），视觉工艺、尺寸角色、字号缩放与总览表细则见 `writing-craft.md`（`craft-displays`）。[Rougier et al., Ten Simple Rules for Better Figures](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1003833)
<!-- /principle -->

## 4. 符号与术语一致性

<!-- principle: notation -->
在架构与章节规划阶段固定核心符号、定义、单位与术语映射；跨章节复用既有记号，不为行文美观改名或让同一符号在不同章节承担冲突含义。引言、定理陈述、图表标签与附录证明须保持同一套符号与假设口径；若某节或证明引入局部记号，须在该节显式声明其作用域。
<!-- /principle -->

## 5. 可选结构化记录（R05 / R06）

需要跨章节硬约束图表规划或符号一致性时，可在 R05 或 R06 随交付附上以下可选 JSON 产物，均须带 `"version": "1"` 并绑定已批准 R02 `research_map` 的 `research_map_sha256`：

- **`figure_plan`**：`items` 列表，每项含唯一 `id`、`kind`（`figure` 或 `table`）、`placement`（`main` 或 `appendix`）、`claim_ids`（须属于 R02 `research_map`）、`message`（一句话核心结论）、`comparison`（对比口径或对象）、`caption_requirements`（自洽图注必含要素）与 `source`（数据/脚本/证明来源）。
- **`notation_ledger`**：`entries` 列表，每项含 `symbol`、`meaning`、`scope`（如 `global` 或具体章节作用域）与 `first_defined_in`；同一 `scope` 内不允许重复定义冲突符号。

已批准的 `figure_plan` 与 `notation_ledger` 会以精简索引（条目 ID、符号清单与冻结文件路径）自动继承到后续 R06、R07、R08 的任务包中，不把整份 JSON 直接塞入上下文预算。

## Rebuttal

<!-- principle: rebuttal -->
Lead with the questions that determine whether the central claim holds. When several reviewers raise the same issue, provide a short common response, then keep a separately identifiable reply to every comment. Start each reply with the direct answer. Name the evidence added, the claim narrowed, or the clarification made, and give the exact revised section, line range or artifact. If a point remains open, state what the current evidence supports and keep the proposed follow-up separate from completed work. Spend the response budget on evidence and the resulting decision. Use the original review and compare the exact submitted and revised manuscripts before describing a change.
<!-- /principle -->
