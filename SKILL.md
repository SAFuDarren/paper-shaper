---
name: paper-shaper
description: Author-led paper planning and section-by-section collaboration from research files. Use to inventory findings, implementation, evidence and references, adapt journal or conference goals, compare mainlines and outlines, and support explicitly authorized writing units. The author controls value, structure, emphasis and wording. 默认只规划，逐轮人审。
metadata:
  runtime: "Python 3.9+; Windows, macOS, Linux; standard library only. Run doctor with the intended interpreter."
---

# PaperShaper

AI先梳理成果、证据和价值分析，可推荐；作者明确确认重点后才规划主线，并决定目标、结构、详略和最终措辞。先讲清有依据的贡献与建议，适用条件随对应结论说明，避免反复自我辩护。每轮交付由作者复核；讨论和交付使用用户要求的语言。

首次选择当前环境的 Python 3.9+：虚拟环境优先用`python`；Windows常用`py -3`或`python`；macOS/Linux常用`python3`。以下命令均调用所选解释器与`<本skill>/scripts/framework.py`；首次使用或换环境先运行`doctor`，不要额外安装包。

1. 复用项目工作目录。首次用`init <工作目录> --project-root <项目>`；已有进度直接运行`packet <工作目录>`恢复当前任务。返回等待人审、等待授权或完成停止时，按该状态停止，不重做前轮。
2. 只加载当前任务、返修意见、已定决定、选定材料及所需能力，不读取全部阶段/历史/skill。材料不足用`attach`登记；超限可同ID重选较短片段，或用`detach`移出片段（保留来源哈希）。文件移动/移除时先`reopen`最早受影响轮，再用`retire-input --path <旧路径> --reason <原因>`留存旧哈希并退役当前输入，然后登记替代材料。基础任务超限须重定范围或明确增预算，不自动拆任务或截断内容。
3. 外接能力先`discover`、`bind`；用`bind --resource <相对路径>`登记实际使用的其他入口文件，再用`start`冻结版本。`request`可为单个能力、选定材料和一个输出生成小任务包，具体参数见`help`；逐项处理，成果纳入本轮artifacts，不一次读入所有原文。只读选中skill的适用入口，不启动整套管线或改变人审状态。中途换版本需`reopen`并重新绑定；大型入口需更轻提供者或另定任务，不能省略必读指令。
4. R02/R04按当前包指针读`references/research-records.md`，用`research_map.py`索引实际入口、逐项记录成果去向和推理依据；程序检查来源、覆盖、关系及主线绑定，不能替代科学判断。R02另交价值分析，由作者显式选择value_focus（单项推荐也须选）；R03起及外接request继承author_focus的具体成果、理由与复核版本，重心变化回R02重审。其余轮不加载该说明。完成当前任务，用 `form <工作目录>` 获取结果格式；提交真实成果及自查，再运行 `submit <工作目录> --result <结果JSON>`。程序检查角色、文件、选择项和依赖，输出复核包，然后停止等待。
5. 展示送审包时保留其 `delivery_id` 与展示消息的对应关系。收到针对该版本的真实回复后，用 `review ... --delivery-id ... --decision approve --message-ref ... --quote ...` 记录；版本不明时先展示待审版本，请作者明确决定；多方案及R02重点确认用 `--selection-file`，不能代选；只记录作者实际给出的理由。旧目录在主线前用`reopen --node R02 --adopt-value-focus --reason ...`补做重点复核；极旧契约另建目录。修改意见同样绑定该标识，用 `review --decision revise`；上游/输入变化用 `reopen`处理受影响节点。重开R05或其上游会退役旧写作节点并撤销旧授权，新架构确认后须重新授权。不会因“继续讨论”自动批准。

接手已有 LaTeX 稿件时，先从项目现有入口确认工作稿或冻结基线。用 `audit <稿件目录> --existing --spec <清单>` 直接核对指定段落、主张和证据。局部修订用 `check-edit` 核对改动范围，再用 `audit --previous` 查受影响项。使用项目原有构建入口，交付时核对源文件版本和 PDF。格式见[稿件审计](references/manuscript-audit.md)。

换机或整个项目移动后，先用 `relocate <工作目录> --project-root <新项目根>` 预检，移位的外接能力用 `--provider CAPABILITY=PATH` 指明入口。通过后加 `--apply`，再恢复任务。

`help`列命令和结果契约。所有状态写入、版本检查、依赖、缺项、审批绑定、任务选择与上下文大小由程序处理，不在提示词中重演。默认`plan_only`；明确写作授权用`authorize`登记到指定单元。规划通过不自动授权正文。

外接skill交回当前任务成果，统一提交作者复核；缺少skill时用可用工具或列明缺项，安装由用户选择。模型与联网调用由宿主提供，投稿由作者另行决定。程序核对记录与版本，作者判断研究与表达，宿主管理会话上下文。外接skill自查或PASS也须经作者复核。
