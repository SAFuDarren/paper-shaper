# 按压缩阶梯组织的写作工艺与统一流程（Writing Craft）

本文件按 L0–L4 压缩阶梯组织**生成式规则**（“按此写法一次写对”）及四项统一操作流程（`xray`、`assembly`、`revision-passes`、`compression-failure`）。根模型见 [reader-model.md](reader-model.md)，检查状态与默认阈值见 [config/reader-checks.json](../config/reader-checks.json)。每条规则均注明推导约束（Derivation）、默认阈值（Default）、豁免情形（Exceptions）与对应检查 ID（Check）。

## L0 · 核心主张与可引用陈述

<!-- principle: craft-l0 -->
1. **写一句核心主张（One-sentence claim）**：用一句带明确边界的句子表达全文核心增量，使社区读者经两次转述仍不失真。
   - Derivation: 社区转述稳定性与工作记忆上限（Layered Access）。Default: 1 句核心 L0；冷读两轮转述需保持一致。Exceptions: 综合综述/多方向基准可用“主问题 + 分类核心发现”复合单句。Check: `check:l0.single_claim`, `check:retelling.l0_chain`.
2. **为每条导出结果写可引用陈述（Citable statements with inline premises）**：每条供他人引用的定理、界或实证结论必须把成立前提直接写在同一陈述内，避免复用者断章取义。
   - Derivation: 复用者单句引用保真度（Fidelity / Layered Access）。Default: 每条导出结果均有独立 `statement` 且前提留在正文。Exceptions: 完整形式化定义可在相邻定义块展开，但前提名称与条件须在陈述内显式点名。Check: `check:l0.exported_inline_premises`.
3. **坚持单一核心概念（One central concept）**：围绕一个统领全文的核心概念组织叙事，不把两套互不从属的概念塞进同一主线。
   - Derivation: 避免工作记忆分裂（Attention & Trust）。Default: 每套方案 1 个 `central_concept`。Exceptions: 明确以“建立两领域桥梁”为目标的论文可定义为两概念的单一映射。Check: `check:l0.central_concept`.
4. **把零散引理归并为少量主定理（Consolidate lemmas）**：正文只突出少量承载主主张的定理或核心结论，将技术过渡引理下沉至证明或附录。
   - Derivation: 限制审稿人速览负担（Layered Access）。Default: 2–4 条主结果进入 L1。Exceptions: 分类定理或完整公理化长文可按主题分组。Check: `check:l0.theorem_consolidation`.
<!-- /principle -->

## L1 · 白板版、注意力预算与载体分配

<!-- principle: craft-l1 -->
1. **先组装白板版（Whiteboard version）**：动笔前写出可在白板上五分钟讲完的结构：1 个核心概念、2–4 条主结果、至多 4 个主展示项（display）、1 张总览表。
   - Derivation: 工作记忆容量约束（Cowan 2001；Layered Access）。Default: ≤4 主结果、≤4 主展示项、1 总览表。Exceptions: 存档长文或大型基准按 R03 范例调整上限并在记录中说明。Check: `check:l1.whiteboard_budget`.
2. **先定展示项再写正文（Displays before prose）**：先完成主图、总览表或主定理陈述的设计与核验，再围绕已定展示项写正文解释。
   - Derivation: 防止图文错位与返工（Layered Access / Fidelity）。Default: R05 冻结 `figure_plan` 且展示项先于 R06/R07 产出核验。Exceptions: 纯综述/观点文章可无数值图表，改以结构对照表或主命题替代。Check: `check:l1.displays_before_prose`.
3. **按主张角色分配注意力预算（Attention allocation by role）**：核心主张与承重证据占正文主体空间；反驳性检查在正文给结论、细节进附录；旁支结果占极少空间或移出正文。
   - Derivation: 读者注意力稀缺（Attention & Trust）。Default: 任意节篇幅不超过其注意力预算的 1.5×；旁支或防御性节占比不得高于核心节。Exceptions: 方法定义极其复杂的系统/实验论文可在方法节记录显式预算权重。Check: `check:l1.attention_budget`, `check:l1.section_share`.
4. **写作前为每条证据选定唯一主载体（Planned carrier, no duplication）**：趋势、对比或边界用图（figure）；4 个及以上可比数值或需查表精确值用表（table）；因果、前提与至多 1 个关键数用正文（prose）。同一组数字不在两个载体中重复堆砌。
   - Derivation: 降低外在认知负荷（Sweller；Momentary Load）。Default: 单段正文 ≤4 个数字；≥4 个可比数值入表；禁止正文复述表中全部数字。Exceptions: 正文可提炼 1 个代表比值/极值并直接指向表号。Check: `check:l1.carrier_assignment`, `check:l1.duplicate_carrier`, `check:l3.numbers_in_prose`.
5. **展示公式与列表的载体分工（Math & list discipline）**：正文展示公式（display math）承载读者必须看到的定义、关系或定理陈述，长串机械推导移入附录；列表只承载并列条目，因果推导留在连贯散文中。
   - Derivation: 防止符号墙与碎片化（Momentary Load）。Default: 连续无正文展示公式 ≤3 个；单节列表词数占比 ≤40%；列表中避免因果连接链。Exceptions: 附录完整证明可放宽连续公式限制；算法伪代码环境不计入普通列表。Check: `check:l3.display_math_run`, `check:l3.list_share`, `check:l3.list_causal`.
6. **把材料分配到四个抽屉（Drawers within the honesty boundary）**：显式决定每项结果进入 `main`、`appendix`、`reserve`（审稿回复储备）或 `next_paper`。维持结论有效性与可复现性所需的前提必须留在正文。
   - Derivation: 控制篇幅同时守住科学诚实（Fidelity / Attention & Trust）。Default: `placements` 逐项写明抽屉与理由；有效前提不得移出正文。Exceptions: 无豁免——核心有效性前提不可隐藏。Check: `check:l1.drawer_honesty`.
<!-- /principle -->

## L2 · 速览层（Skim Layer）

<!-- principle: craft-l2 -->
1. **标题与图注首句直陈结论（Informative titles & caption leads）**：节标题和每个浮动体图注的第一句直接给出该部分或该图证明了什么，而不是空泛的“结果展示”。
   - Derivation: 支持审稿人非顺序速览（Rayner 1998；Layered Access）。Default: 每个正文图注首句为简洁结论陈述。Exceptions: 期刊硬性规定采用固定标准节名（如 Methods / Results）时保留标准节名，改由小节标题与段首句承载结论。Check: `check:l2.informative_caption_lead`.
2. **跨分辨率主张一致（Cross-layer consistency）**：标题、摘要、贡献列表、主图表/主定理陈述与结论必须在各自精度下表达同一核心主张与同一适用边界，禁止某一层悄悄放宽范围。
   - Derivation: 阶梯保真度核心约束（Fidelity）。Default: 速览层各构件与 L0 无范围冲突。Exceptions: 无豁免。Check: `check:l2.cross_layer_consistency`, `check:retelling.skim_path`.
3. **主主张与最强证据进入前 1–2 页及目标速览路径（Early placement on skim path）**：在论文前 1–2 页和目标期刊的典型速览路径（理论类常为定理陈述+技术概览；实证类常为图 1+主表）呈现主主张与最有说服力的证据。
   - Derivation: 审稿人前 3 分钟决策窗口（Layered Access）。Default: 主主张与首个主展示项/主定理出现在第 1–2 页（无 `.aux` 时按源顺序前置检查）。Exceptions: 纯数学长文允许先用极短预备记号铺垫，但主定理仍须在引言陈述。Check: `check:l2.early_skim_placement`.
4. **段首句形成可独立阅读的结论链（Lead-sentence chain）**：正文每段首句陈述该段核心判断；把一节的段首句按顺序摘出，读者应能直接重述整节论证路线。
   - Derivation: 分层扫读可达性（Gopen & Swan 1990；Layered Access）。Default: R06 冻结每块 `lead_sentence`；结果段不以“图 X 展示了……”开头。Exceptions: 过渡性例子或极短过渡段可豁免，但不可连续出现。Check: `check:l2.lead_chain`, `check:l2.result_para_lead`.
<!-- /principle -->

## L3 · 段落、数学、论证、实验与句子工艺

<!-- principle: craft-l3-paragraphs -->
1. **控制段落预算与视觉锚点（Paragraph budget & anchors）**：按目标版式控制单段长度，避免整页无锚点的密实文字墙。
   - Derivation: 眼动扫视与工作记忆分段（Rayner 1998；Momentary Load）。Default: 单段 ≤12 渲染行（双栏约 11 英文词/行或 22 中文字符/行；单栏约 22 英文词/行），连续无视觉锚点段落不形成长文字墙。Exceptions: 附录证明段落可放宽；单栏长刊可按版式配置。Check: `check:l3.paragraph_length`, `check:l3.unanchored_prose_run`.
2. **数字入表，正文讲原因（Numbers out of prose）**：把多组对比数据放进表格，正文只写趋势、倍率、阈值及其机理原因。
   - Derivation: 降低数字工作记忆过载（Momentary Load）。Default: 单段正文 ≤4 个非年份/非编号数值（`\SI`、`\num` 计入）。Exceptions: 报告精确实验超参清单时可改为紧凑参数表或方法附录。Check: `check:l3.numbers_in_prose`.
3. **避免前向承诺与长距前提跳转（No forward promises or distant premises）**：不要频繁写“后文第 X 节再定义/证明”；引用远处假设或定义时就地用半句话重述关键条件。
   - Derivation: 避免跨页翻查打断阅读流（Momentary Load）。Default: 禁止不必要的前向节引用；引用前提/定义距当前位置超过 2 页（无 `.aux` 时超过 1 节）需就地重述。Exceptions: 引言对正文结构的路线预告（roadmap）不视作有害前向依赖。Check: `check:l3.forward_refs`, `check:l3.distant_premise`.
4. **就近定义术语并控制新符号速率（Local definitions & symbol budget）**：首次使用专业术语或缩写前先用白话或全称解释；限制单节引入的新符号数量。
   - Derivation: 降低符号记忆负荷（Momentary Load）。Default: 缩写与术语首用前展开；按 `notation_ledger` 或导言宏追踪每节新增符号数。Exceptions: 本学科人尽皆知的通用符号（如 $O(\cdot)$、$\mathbb{R}$）与固定标准缩写可豁免。Check: `check:l3.new_symbols_per_section`, `check:lint.explain_first`, `check:lint.definition_before_use`.
5. **旧信息在前、新信息在后（Old before new）**：句首承接上文已引入的对象或结论（主题位置），句尾落在新发现、转折或核心强调点（焦点位置）。
   - Derivation: 读者句法预期（Gopen & Swan 1990；Momentary Load）。Default: 句首承接已知概念，不突然抛出未铺垫的新对象再回补背景。Exceptions: 开篇第一句或刻意引入反常现象的转折句可豁免。Check: `check:lint.old_before_new`.
<!-- /principle -->

<!-- principle: craft-l3-math -->
1. **公式作为带标点的完整句子成分（Punctuated equations）**：每个行间公式都属于所在句子的语法成分，按语法补齐逗号、句号及衔接词，并在首次出现时交代所有新变量含义。
   - Derivation: 保持数学文本语法连贯（Momentary Load）。Default: 行间公式带正确标点且正文连贯；连续无正文展示公式 ≤3 个。Exceptions: 附录长推导块可允许连续多行对齐推导。Check: `check:l3.display_math_run`, `check:human.math_punctuation`.
2. **定理后紧跟直觉解释（Intuition after theorem）**：每条主定理或主命题陈述后紧接一段白话直觉：解释它在说什么、关键假设为何不可缺、直觉上为何成立，再展开证明或技术概览。
   - Derivation: 服务跨子领域审稿人与快速理解（Layered Access）。Default: 每条正文主定理紧随直觉段。Exceptions: 紧邻且结构完全平行的简短推论可共享直觉解释。Check: `check:human.theorem_intuition`.
<!-- /principle -->

<!-- principle: craft-l3-argument -->
1. **相关工作按与本文的差异组织（Difference-driven related work）**：按核心思路、假设或瓶颈分类比较既有工作，逐类说明与本文的准确差异，不写按作者逐篇罗列的流水账。
   - Derivation: 帮助审稿人迅速定位增量（Attention & Trust）。Default: 每段相关工作明确指出“既有边界 → 本文差异”。Exceptions: 系统性综述可按完整分类法展开。Check: `check:human.related_work_diff`.
2. **结论增加边界与开放问题（Conclusion adds boundaries & open questions）**：结论不是摘要的同义复述，必须凝练适用边界、尚未解决的问题及改变结论的条件。
   - Derivation: 提升终读信息增量与科学诚实（Attention & Trust）。Default: 结论段显式含边界与开放问题。Exceptions: 极短快讯（如 4 页 Letters）可将总结与局限合并在末段。Check: `check:human.conclusion_value`.
3. **质疑出现处就地回应，不按时间流水账写研究过程（Answer objections locally, no chronology）**：在读者最可能产生怀疑的位置直接给出解释或指向防御性检验；按逻辑依赖组织全文，不写“我们一开始试了 A 失败了，后来试了 B”。
   - Derivation: 维护信任与注意力效率（Attention & Trust）。Default: 按逻辑论证顺序展开，关键反驳就近回应。Exceptions: 明确以故障排查案例或否定性探索为题的报告可说明探索路径。Check: `check:human.local_objection_and_no_chronology`.
<!-- /principle -->

<!-- principle: craft-l3-experiments -->
1. **先写预期趋势、测试参数与标准基线（Expectation before results）**：呈现每组实验前，先声明预期观察到什么趋势、变化哪个控制参数、对照哪条标准基线以及什么结果会证伪该预期。
   - Derivation: 防止事后合理化并提升辨识力（Fidelity / Attention & Trust）。Default: 每组主实验段落前具备预期、变量与基线三要素。Exceptions: 纯探索性观测研究需显式标明“探索性观察”而非假装事前假设。Check: `check:human.experiment_setup_before_results`.
2. **结果段解释展示项而非机械复述（Interpret, do not narrate the display）**：结果段落首句直接给科学结论，随后解释图/表趋势背后的原因、边界与异常点，不逐条朗读图表已有数字。
   - Derivation: 消除双载体冗余与低信息密度（Layered Access）。Default: 结果段不以“Figure X shows…”或“图 X 展示了……”开头，且不重复表中 ≥4 个数字。Exceptions: 引入复杂新可视化编码时，可用半句说明坐标读法后再给结论。Check: `check:l2.result_para_lead`, `check:l1.duplicate_carrier`.
<!-- /principle -->

<!-- principle: craft-l3-sentences -->
1. **主张措辞严格匹配证据等级（Evidence-matched wording）**：`significant(ly)` 附近须有统计检验依据；`prove` 仅用于形式证明或定理语境；避免无依据的 `always`、`never`、`first`、`novel`、`state of the art`；避免堆叠弱化词（如 `might possibly suggest`）。
   - Derivation: 审稿人信任与学术保真度（Fidelity / Attention & Trust）。Default: 命中上述过强或堆叠措辞即触发提示。Exceptions: 引用既有定理或明确界定搜索范围的“据我们所知”经作者确认可保留。Check: `check:lint.claim_wording`, `check:lint.stacked_hedges`.
2. **清除内部标识、套话与空指代（No internal IDs, boilerplate, or unanchored pronouns）**：正文严禁出现内部编号/项目代号；删除中英文空洞套话；句首 `This`/`These`/`It` 后必须跟明确名词而非直接接动词；控制单句长度。
   - Derivation: 消除低投入信号与指代歧义（Momentary Load / Attention & Trust）。Default: 内部编号命中数必须为 0；单句 ≤40 英文词或 ≤80 中文字符；禁止句首无锚定 `This/These/It + verb`。Exceptions: 极少数并行定义的数学长句经作者确认可保留。Check: `check:lint.internal_ids`, `check:lint.boilerplate`, `check:lint.unanchored_this`, `check:lint.sentence_length`.
3. **术语、引文与排版风格全稿统一（Consistent terms, citations & style）**：同一概念全稿固定单一术语不漂移；不把引文编号当作句子主语（如 `[1] showed`）；控制单处引文簇规模；统一 `Fig.`/`Figure`、`Section` 大小写、`\ref`/`\cref`/`\autoref` 及美式/英式拼写。
   - Derivation: 消除加工摩擦与低投入印象（Attention & Trust）。Default: 单处引文簇 ≤4 个键；概念同义词组全稿只用 1 个首选名；风格混用即标警。Exceptions: 综述性总览句确实需要列举一类工作时可放宽引文簇上限。Check: `check:lint.concept_drift`, `check:lint.citation_subject`, `check:lint.citation_bundle`, `check:lint.style_consistency`.
<!-- /principle -->

## L3 · 语气与措辞雷达（Tone Radar）

<!-- principle: craft-l3-tone -->
1. **进攻式减法（Offensive subtraction）**：刻意选的最小设定是探针，不是缺陷。点名它是什么探针、隔离了什么变量、为什么更大的设定会混入干扰；不为它道歉，不写宏大开场，不写“显然”“remarkable”之类的自我评价，删掉“It can be seen that”“本节将介绍”这类空框架。
   - Derivation: 道歉、宏大开场和自夸都是低投入信号，消耗审稿人的信任，却不增加证据（Attention & Trust）。Default: 词表、严重度和可阻断的族见 `config/wording-radar.json`；只有在共享夹具上实测精度达标的词表族默认阻断，其余仅提示。Exceptions: 引用他人原话、讨论措辞本身时，经术语文件的 `radar_allow` 或作者偏好 `radar_allow` 豁免。Check: `check:radar.grand_opening`, `check:radar.apology`, `check:radar.puffery`, `check:radar.empty_frame`.
2. **局限只写一次，写在会场规定的位置（Limitations once, in place）**：限定主张的局限直白地写一次，放在 `venue_conventions.limitations` 决定的位置（单独一节、讨论段，或主张句内写明适用边界）；不限定任何主张的假想弱点不主动暴露；会场要求的披露一定写。改写语气时不得删掉必需的局限。
   - Derivation: 先行自曝把读者注意力引向不构成主张边界的弱点，而散落各处的局限又让真正的边界难以找到（Fidelity）。Default: 位置规则见 `config/wording-radar.json` 的 `placement`；位置内的局限句记入报告的 `limitation_statements`，删掉它同时减少语气命中的修订会被自检拒绝。Exceptions: 会场无局限要求且主张不受限时可不写局限。Check: `check:radar.self_exposure`.
3. **硬动词，概念作主语（Hard verbs, concept as subject）**：让概念或对象作主语，用可检验的动词（`bounds`、`halves`、`removes`、“降低”“排除”），不用“我们发现……”“这表明……”之类的空主语与空动词；手提箱式术语（interpretability、reasoning、generalization、“理解”）和拟人说法在首次出现时给出可测量的操作定义；数字写比值或绝对值，百分数之差写成百分点，只保留可复现的位数。
   - Derivation: 主语和动词承载主张，模糊的主语和拟人动词让读者无法判断主张测量的是什么（Momentary Load / Fidelity）。Default: 手提箱术语每个只在首次出现时提示，已在术语文件中定义或附近有定义的不提示；数字措辞规则见 `config/wording-radar.json`；两族都只提示不阻断。Exceptions: 领域内已有精确定义的术语写入术语文件即可。Check: `check:radar.suitcase_term`, `check:radar.number_phrasing`.

自检规则：在 `craft_contract: "2"` 的工作目录中，阻断族的命中必须改写，或在 `self_check.residual_reasons`（也可用 `selfcheck --residual-reasons`）里按族写一条理由；旧目录中这些命中只提示。
<!-- /principle -->

## Displays · 图表与总览表工艺

<!-- principle: craft-displays -->
1. **图题直陈结论，坐标轴与正文同口径（Result titles & matched axes）**：图题或图注首句直说结果；坐标轴写明“物理量 / 对象 vs 变量（含单位）”，符号与术语必须和正文及 `notation_ledger` 一致。
   - Derivation: 图表独立可读（Layered Access）。Default: 所有轴标签含单位且匹配正文术语；图注首句为结论。Exceptions: 无量纲比值注明 `(dimensionless)` 或省略单位。Check: `check:display.visual_axes_and_title`, `check:l2.informative_caption_lead`.
2. **直接标注、面板合并与顺序一致（Direct labels, merged panels & order）**：优先直接在线/点旁标注而非查找图例；信息稀疏的单图合并为多面板图；跨图统一色彩语义与样式；图面板顺序、表行顺序与正文讨论顺序一致；按首次引用顺序编号，不留未引用的子图。
   - Derivation: 减少眼动往返查找（Rayner 1998；Momentary Load）。Default: 单面板短图注列为合并候选；浮动体编号与首次引用顺序一致；0 未引用子图。Exceptions: 超过 6 条曲线导致直接标注重叠时可保留紧凑图例。Check: `check:display.numbering_order`, `check:display.unreferenced_subfigures`, `check:display.sparse_single_panel`, `check:display.visual_style_and_labels`.
3. **矢量输出、印刷字号与无障碍配色（Vector, legibility & accessible palettes）**：统计/函数图优先矢量格式，禁止保留绘图库默认粗糙样式；按角色分配图宽（仅承载核心主张的展示项可用全宽，辅助图用单栏），避免过度缩放导致图内文字缩至不可读；采用色盲安全且灰度可分辨的配色。
   - Derivation: 印刷可读性与专业可信度（Attention & Trust）。Default: 矢量格式优先；缩放比 `< 0.6` 标警；全宽仅限核心展示项；图注正文默认 ≤3 句。Exceptions: 显微/实拍/高密度热图允许高分辨率光栅图（标注 DPI）。Check: `check:display.vector_and_scale`, `check:display.size_follows_role`, `check:display.caption_length`, `check:display.visual_legibility_palette`.
4. **总览表规范与自动溯源（Overview tables from sources）**：正文总览表只放正文真正讨论的对比并高亮核心比较（在图注说明高亮规则），完整超参/网格表移入附录；禁竖线、单位进表头、同列小数位一致、数值逐格绑定已登记数据源。
   - Derivation: 速览可比性与数值保真（Fidelity / Layered Access）。Default: 正文表 ≤8 行 × 6 列；无竖线；小数位一致；浮动体距首次引用不超过合理页距。Exceptions: 综述对比表或期刊模板规定表型可在记录中说明豁免。Check: `check:display.table_size`, `check:display.table_style`, `check:display.table_cell_numbers`, `check:display.float_distance`, `check:display.missing_caption`.
<!-- /principle -->

## L4 · 附录独立性

<!-- principle: craft-l4 -->
1. **主张层面正文自洽（Main text stands without appendix at claim level）**：读者不翻附录也必须能看懂核心主张、全部成立前提、主机制直觉与主要证据；附录仅承载完整长证明、全量消融网格、额外控制细节与复现材料，并与正文保持双向可追溯。
   - Derivation: 审稿人常只精读正文（Layered Access / Fidelity）。Default: 正文完整覆盖 L0–L2 所需全部前提与核心证据。Exceptions: 无豁免——不得把使主结论成立的关键假设藏在附录。Check: `check:l1.drawer_honesty`, `check:l0.exported_inline_premises`.
<!-- /principle -->

## Decision cards

<!-- principle: decision-cards -->
取舍决策卡（keep, move or drop）：默认倾向是把每个能想到的扩展、对照和辩护都塞进正文。凡**有争议的条目**——`where` 不是 `main`，或代理提议增删（`change: add|remove`）——先过三道边界问题，再写成作者几秒钟能拍板的决策卡。正文中且无提议改动的条目不需要任何新字段。

1. **必需（`required`）**：缺了它主结论会错、逻辑会断或工作不可复现吗？是则留在论文里并直白陈述（协议前提、超参数、破坏规律的种子及其统计解释，不挑选结果）。
2. **扩展（`extension`）**：它是"换个指标、协议或规模会怎样"的后续问题吗？是则不进正文：收窄主张范围，按 `venue_conventions.future_work` 的形式提一句，已算出的结果放进 `reserve`。
3. **自损（`self_defeating`）**：它会展示旁支结果胜过核心结果，或主动交代一个不界定任何主张的弱点吗？是则不进论文，有用时留在 `next_paper`。

- 每题答 `yes`、`no` 或 `n/a`，附一行理由，不写长文。按第一个"是"决定抽屉。
- **反惯性规则**：提议往正文加内容，必须以第 1 题为"是"作依据；否则按扩展处理，移到 `reserve`。
- 卡片字段：`recommendation`（main、appendix、reserve、hold、next_paper、drop）、`rule`、`tradeoff`（删去的收益 `benefit`、风险 `risk`、收窄或兜底措辞 `wording`）、两到三个 `options`（`where`、`label`）。选项编号 A/B/C、推荐标记、作者选项和措辞形式（扩展用 `future_work`，其余用 `limitations`）由程序推出，不手写。
- 卡片放在 R04 `paper_plan.placements` 各项和 `revise-draft --decisions` 的第 1 遍计划里。`start --prepare` 为作者焦点之外或状态有争议的主张写好卡片骨架。决策点视图把卡片列为选项；作者未回答的卡片保留推荐项，改选其他项会使依赖它的后续交付失效重做。
- Derivation: 让取舍成为作者的显式决定，而不是代理的默认堆砌或静默删除。Default: 问题、枚举和抽屉见 `config/decision-cards.json`。Exceptions: 旧目录（无 `craft_contract: "2"`）不校验。Check: R04 `validate` 与 `submit`。
<!-- /principle -->

## Counter-Rules · 防止矫枉过正

<!-- principle: craft-counter-rules -->
每条压缩或格式规则都有反向失败模式；修补一个问题时不得制造其反面缺陷，且**冷读复述测试优先于机械阈值**，已获作者明确批准的段落不得仅为了讨好机械指标而被擅自改写：

1. **禁止碎段化**：不要为了压段落行数把连贯论证切成一连串 1–2 句短段。Default: 连续 ≤2 句的短段达到 3 段即触发反指标告警。Check: `check:counter.short_para_run`.
2. **禁止列表淹没正文**：不要把整节散文全改成项目符号列表。Default: 单节列表中词数占比超过 40% 触发告警。Check: `check:l3.list_share`.
3. **禁止微型水表**：不要为了避开“正文数字”而把 2–3 个数字硬拆成一张空洞小表。Default: 正文表格数字总数少于 4 个触发告警。Check: `check:counter.tiny_table`.
4. **禁止浮动体拥挤**：不要在同一页塞入过多图表导致版面破碎。Default: 单页浮动体超过 3 个（或高于目标范例习惯）触发告警。Check: `check:counter.floats_per_page`.
<!-- /principle -->

## 统一流程（Procedures）

<!-- principle: xray -->
### 范例 X 光拆解（`xray` — R03）

读取少量互补目标期刊/会议的**全文**范例（只读摘要不得下全文结论），沿 L0–L4 阶梯反向提取：
1. **L0 / L1**：一句核心主张、主展示项数量与各自承担的角色（图 vs 表 vs 定理）。
2. **L2 速览路径**：审稿人按何种顺序扫读该刊论文（标题 → 摘要 → 图 1/主定理 → 小节标题 → 段首句），主主张与最强证据出现在第几页。
3. **载体与克制计数**：统计正文图表数、每页浮动体数、总览表行列规模、典型段落行数、图注句数及正文/附录切分比例。
4. **可迁移实践**：区分该刊硬要求、范例惯例与不适用于当前稿件的差异。
- Derivation: 以目标读者真实惯例校准默认阈值（Layered Access）。Default: 至少 2 篇互补全文范例。Exceptions: 新兴会议或暂无公开全文范例时标为待核并沿用默认阈值。Check: `check:proc.exemplar_ladder`.
<!-- /principle -->

<!-- principle: assembly -->
### 新稿自顶向下组装（`assembly` — R04–R08）

严格按压缩阶梯自顶向下构建新稿，不在高层未定时提前堆砌底层正文：
1. **L0（R04）**：冻结一句话核心主张、单一核心概念与内联前提的导出结果列表。
2. **L1（R05）**：冻结白板版、注意力预算、载体分配、抽屉分配与展示项规格（`figure_plan` / `table_spec`）。
3. **先产展示项（R05 → R06 之间）**：依据规格生成图表、总览表或定理展示块并完成视觉与数值核验。
4. **L2（R06）**：围绕已验证的展示项规划每节段首句链与内容块载体。
5. **L3（R07）**：先写主体各节正文，默认最后写引言与摘要（作者可记录理由改序），使首屏精准压缩已验证正文。
6. **L4 与终审（R08）**：整理附录并过全阶梯自检与冷读复述。
- Derivation: 消除倒序写作导致的图文漂移与大面积返工（Fidelity / Cost）。Default: 每层经自检后再解锁下层。Exceptions: 作者显式记录理由可调整引言/摘要写作顺序。Check: `check:proc.ladder_order`.
<!-- /principle -->

<!-- principle: revision-passes -->
### 已有稿件四遍自顶向下修订（`revision-passes`）

修订已有草稿时严禁一开始就逐句润色，必须严格按四遍独立受控修改推进（每遍记录独立 diff 与自检）：
1. **Pass 1 · 骨架（L0–L1）**：先抽阶梯并确认核心主张、单一概念、章节角色、注意力预算与抽屉归属（删改或迁移错位节）。
2. **Pass 2 · 展示项与数值（L1–L2）**：重做或校验图表与总览表，把正文堆积的数字移入表格，对齐图题、坐标轴、单位与正文术语。
3. **Pass 3 · 段落与可达性（L2–L3）**：修正段首句链、拆分文字墙、消除前向承诺与长距前提跳转、压平列表占比，且不触发碎段/小表等反规则。
4. **Pass 4 · 句子与风格（L3）**：最后才处理主张措辞、去套话、内部编号清理、句长、引文格式与拼写一致性。
- Derivation: 先修高杠杆结构成本，避免精修将被删改的句子（Cost）。Default: 4 遍独立提交/核对，前 3 遍不做纯修辞改句。Exceptions: 作者明确仅请求单句语言润色且已锁定骨架与图表时，可直接走局部受控编辑。Check: `check:proc.four_pass_revision`.
<!-- /principle -->

<!-- principle: compression-failure -->
### 压缩失败上游路由（`compression-failure`）

当某一层反复无法压缩到标准内时，通常是上游概念、证据或结构问题，**禁止用增加解释性正文来掩盖**，必须记录失败项并路由回最早受影响的阶段（`reopen`）：

| 压缩失败信号 | 常见根因 | 建议回退阶段 |
| --- | --- | --- |
| L0 写不成一句带边界的主张 | 试图塞进两个独立贡献或核心前提未定 | **R02 / R04**（重选 `value_focus` 或拆篇） |
| 找不到单一 `central_concept` | 成果缺少统一机制或只是松散拼盘 | **R04**（重选主线或打包角色） |
| 引理无法归并为少量主定理 | 证明接口未抽象好或缺少关键桥梁引理 | **R02 / R04**（补强分析或重整定理结构） |
| 展示项画不出清晰对比 / 超过白板上限 | 实验控制不足或结果主次未分 | **R04 / R05**（补强或重定载体与抽屉） |
| 某节段首句连不成结论链 | 章节叙事顺序错位或承载了无关旁支 | **R05 / R06**（调整大纲与段落块） |

- Derivation: 压缩失败即诊断信号，防止把结构问题拖成无限润色循环（Fidelity / Cost）。Default: 记录失败类型、疑似根因与最早回退阶段后暂停下游写作。Exceptions: 仅当属纯粹措辞冗余而非概念分裂时，留在当前层压缩。Check: `check:proc.compression_failure_route`.
<!-- /principle -->
