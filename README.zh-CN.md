# PaperShaper

**把原始研究成果塑造成清晰、站得住的论文，关键取舍始终由你掌控。**

[English](README.md) · [协同工作流指南](docs/workflow.zh-CN.md) · [验证与边界](docs/validation.md) · [环境覆盖](docs/environment.md) · [贡献规范](CONTRIBUTING.md)

[![Tests](https://github.com/SAFuDarren/paper-shaper/actions/workflows/tests.yml/badge.svg)](https://github.com/SAFuDarren/paper-shaper/actions/workflows/tests.yml)

![两张散页上是研究曲线和数据表，红色校样笔迹把选中的结果连到排好的论文页面。](assets/editorial-proof.svg)

PaperShaper 是一个面向跨学科研究者的 Agent Skill 与零依赖 Python 控制器。你可以用它来**组织散乱成果、分析最小补强与升档代价、打磨叙事弧与选刊梯队、对已有 LaTeX 稿件做证据与机械体检，或逐条核对审稿意见回复**——同时杜绝 AI 编造卖点、悄然扩大结论范围或越权改写未授权段落。

---

## 为什么用 PaperShaper，而不是直接裸问大模型？

| 论文写作中的高频风险 | 直接裸问大模型 | PaperShaper |
| --- | --- | --- |
| **过度主张与口径漂移** | 容易把有限条件、特例或观测相关润色成无条件突破。 | 强制区分 `proved` / `conditional` / `finite_check` / `open`；用 `audit --render-md` 把已登记边界与稿件段落并排核对。 |
| **忽视学科与期刊差异** | 不管学科和期刊档位，套用同一种通用写法。 | 按需正交加载 **5 大学科透镜 × 6 种贡献方法 × 6 类出版物评价范式**，对齐编辑初筛与硬核专家视角。 |
| **越权乱改未授权段落** | 润色或改稿时顺手改坏已定公式、前提或未授权段落。 | 用 `check-edit` 锁定修改行范围与锚点标记，并在交付时核对 PDF 与源码快照字节一致。 |
| **上下文膨胀失控** | 每轮塞进大段规范提示词，挤占正文与证据空间。 | 常驻入口 `SKILL.md` 上限为 3,200 字符，按需加载当前任务原则与选定片段（默认 8,000 字符上限）。 |
| **AI 替作者做科学决定** | 自动选定“最炫卖点”直接开写全文。 | 默认规划模式，作者在四个决策点显式拍板（含 `value_focus`），写作须作者授权。 |

---

受托审稿、关联投稿、署名与披露、公开回复和刊后纠错按需使用[出版任务](references/publication.md)。受托审稿先核权限，再接触保密稿件。

## 一次请求完成初稿

可以直接说“根据这批成果写一版完整初稿，自己检查并修好再给我”。Agent 按[初稿流程](references/first-draft.md)核对来源、评估五项成稿条件、组织结果并写出独立预览，复读后自行返修。写作要求随初稿保留到复读，程序可核对摘要字数和指定用语。`first-draft --compact` 省去复核时重复的证据长段。默认仍只规划，已有流程保留原作者决策点。

只改某一节时，Agent 先选任务、章节和贡献类型。例如“帮我把这个界写进摘要”可用 `plan-task --task writing --section abstract --contribution theory --goal "说明界的条件" --compact`，只取摘要模板和相关判据。需要例外与依据时，在相同范围内去掉 `--compact`。审稿时 `audit --existing --review` 也支持 `--section`，专项意见聚焦该节，程序仍检查全稿以核对跨节引用。

## 从研究成果到投稿计划

当你手头有一批研究成果，想先理顺成稿策略——**无需初始化任何状态文件**——直接运行无状态四步策展契约（`plan-task --task shaping`）：

| 步骤 | PaperShaper 准备 | 作者决定 |
| --- | --- | --- |
| **成果取舍** | 整理主张和证据，建议哪些结果放正文，哪些放附录。 | 把哪项贡献放在前面，用哪些证据支撑。 |
| **补强** | 分开影响结论有效性的缺口与有助于投稿的补充验证。 | 哪些要补，哪些应收窄，哪些值得继续投入。 |
| **叙事** | 比较证据支持的叙事，并检查标题、摘要和首图能否讲清主线。 | 选哪条主线，结论讲到什么范围。 |
| **投稿** | 比较冲刺、首选和备选渠道，列出各自所需的证据。 | 选哪个渠道，还是先继续打磨稿件。 |

### 学科证据标准与投稿适配

交叉学科可以组合下列标准。具体期刊的要求和政策以当前官方原文为准。

- **学科**（`--domain`）决定[怎么核对证据](references/domain-lenses.md)，例如物理结果是否恢复正确极限、机器学习对照的算力预算是否一致。
- **贡献**（`--contribution`）按理论、实证、因果、工具、基准或否定结果选用评估标准。
- **投稿类型**（`--venue-type`）决定[从什么审稿视角评估](references/venue-archetypes.md)，例如旗舰刊的编辑初筛、学科长文的专家审查或方法有效性优先的评审。

---

## 60 秒上手

仅需 **Python 3.9+**（纯标准库、无需 `pip install`）与任意支持读取 `SKILL.md` 和执行本地 Python 命令的 Agent 宿主。详见[环境覆盖说明](docs/environment.md)。

**安装到 Codex（或将完整仓库放入兼容宿主的 skills 目录）：**

```sh
mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills"
git clone https://github.com/SAFuDarren/paper-shaper.git "${CODEX_HOME:-$HOME/.codex}/skills/paper-shaper"
python3 "${CODEX_HOME:-$HOME/.codex}/skills/paper-shaper/scripts/framework.py" doctor
```

<details>
<summary>Windows PowerShell 安装方式</summary>

```powershell
$paperSkillRoot = if ($env:CODEX_HOME) { Join-Path $env:CODEX_HOME "skills" } else { Join-Path $HOME ".codex\skills" }
New-Item -ItemType Directory -Force -Path $paperSkillRoot | Out-Null
git clone https://github.com/SAFuDarren/paper-shaper.git (Join-Path $paperSkillRoot "paper-shaper")
py -3 (Join-Path $paperSkillRoot "paper-shaper\scripts\framework.py") doctor
```

</details>

**在你的研究项目中直接用自然语言启动：**

- **筹备新论文（四步策展）：**
  > 用 `$paper-shaper` 的 `plan-task --task shaping` 梳理这批物理理论与数值结果：按角色区分正文/附录、拆出基础补强与升档补强、给两套候选叙事弧，并列出三级投稿梯队交我拍板。
- **体检已有 LaTeX 稿件：**
  > 用 `$paper-shaper` 对 `./manuscript` 运行 `--existing --hygiene --double-blind --render-md`，逐条核对主张范围与证据、查双盲泄露和跨文件引用，不要改原文件。
- **核对审稿意见回复（Rebuttal）：**
  > 用 `$paper-shaper`（`plan-task --task rebuttal` 与 `audit-rebuttal --existing`）核对每条审稿回复是否与提交稿和修订稿的真实改动一致。

### 一条实际的合成稿审计示例

在[合成理论稿基准](tests/benchmark_draft_quality.py)中，审计把登记的主张和引用它的稿件段落并排显示。

| 已登记的主张 | 稿件表述 |
| --- | --- |
| `C1` · 条件性上界，适用于有限窗口 `m <= 4` | “Our bound […] holds for all regimes”（上界对所有情形成立） |

审计将 `C1` 标为需要判断证据。作者可以把段落收回到已登记的范围，或为更广的结论补充证据。

<details>
<summary>直接体验只读 CLI（零状态写入）</summary>

```sh
# 1. 无状态四步策展契约（--domain、--contribution、--venue-type 均可重复选择）
python3 scripts/framework.py plan-task --task shaping \
  --goal "有限尺寸严格上界与小规模数值验证；比较学科存档长文与综合旗舰" \
  --domain physics-math --contribution theory \
  --venue-type archival-disciplinary --venue-type multidisciplinary-flagship

# 2. 单项问题原则提取
python3 scripts/framework.py plan-task --task strengthening \
  --goal "含重复测量的观察性临床关联研究，存在混杂因素" \
  --domain bio-med --contribution causal --contribution empirical

# 3. 运行内置缺陷合成 LaTeX 稿件的确定性体检基准
python3 tests/benchmark_draft_quality.py
```

</details>

---

## 按需求选择使用深度

| 使用深度 | 适用场景 | 核心命令 |
| --- | --- | --- |
| **1 · 单项规划提问** | 零配置咨询单一问题（诊断硬伤、选刊、贡献、叙事、成果取舍、补强、写作、文字/表格/图表载体分配、审稿、审稿回复）。 | `plan-task --task TASK --goal 问题 [--domain ...] [--contribution ...] [--venue-type ...]` |
| **2 · 无状态四步策展** | 把一批新成果快速理顺为成果分工、补强权衡、2 套叙事弧与投稿梯队，交作者决策。 | `plan-task --task shaping --goal 问题 [...]` |
| **3 · 已有 LaTeX 审校与回复** | 核对主张/数值/运行记录/引用，扫多文件 `\input`/`.bib`/双盲/符号/编译日志，锁局部改动并核对 Rebuttal。 | `audit 目录 --existing --spec audit.json --hygiene [--double-blind] [--notation ...] [--build-log ...] [--render-md]`、`check-edit`、`audit --previous`、`audit-rebuttal --existing` |
| **4 · 完整 R01–R08 协同成稿** | 版本冻结、作者在四个决策点拍板、授权后写作。agent 跟着 `next_steps` 走：`start --prepare` 填好已知哈希，`submit --render` 自检并返回作者视图。 | `init`、`status`、`start --prepare`、`submit --render`、`review`、`authorize`（其余见 `help --advanced`） |

完整 R01–R08 操作步骤、外接专业 skill 绑定（`discover`/`bind`/`request`）、`--edit-spec` 与跨目录迁移 `relocate` 见[协同工作流指南](docs/workflow.zh-CN.md)；稿件审计与回复格式见[稿件审计契约](references/manuscript-audit.md)。

---

## 验证覆盖、边界与开发

- **零依赖跨平台 CI**：覆盖 18 组环境矩阵（Linux/Windows/macOS 上的 CPython 3.11–3.15，以及 Linux 上的 CPython 3.9/3.10 与 PyPy 3.11），每组均跑无 `pip` 的独立虚拟环境冒烟测试与 `CP1252` 管道兼容测试。
- **诚实的能力边界**：程序保证记录一致性、文件哈希、修改行界和机械 TeX/Bib 核查；**不替代**作者判断科学价值、证明正确性或投稿决定。详细实测数据与合成基准见[需求与验证记录](docs/validation.md)。
- **本地运行测试**：

```sh
python3 -m unittest discover -s tests -v
python3 tests/smoke_venv.py
python3 scripts/check_public_content.py --tracked
```

真实论文原稿、私有结果与运行工作目录请放在公开源码树之外；提交复现前请阅[贡献说明](CONTRIBUTING.md)。

**许可证：** [MIT](LICENSE)。可选第三方 skill 按各自许可证独立安装。
