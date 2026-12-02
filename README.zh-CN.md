<div align="center">

# PaperShaper

**把原始研究成果塑造成清晰、站得住的论文，关键取舍始终由你掌控。**

[English](README.md) · [协同工作流指南](docs/workflow.zh-CN.md) · [验证与边界](docs/validation.md) · [环境覆盖](docs/environment.md) · [贡献规范](CONTRIBUTING.md)

[![Tests](https://github.com/SAFuDarren/paper-shaper/actions/workflows/tests.yml/badge.svg)](https://github.com/SAFuDarren/paper-shaper/actions/workflows/tests.yml)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B%20%E9%9B%B6%E4%BE%9D%E8%B5%96%E6%A0%87%E5%87%86%E5%BA%93-2563EB)
![Entry Size](https://img.shields.io/badge/SKILL.md-%3C%203%20KB-0D9488)
[![License: MIT](https://img.shields.io/badge/license-MIT-475569)](LICENSE)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/hero-zh-light.svg">
  <img alt="PaperShaper 全景图：面向多领域的三档按需入口与确定性护栏" src="assets/hero-zh-light.svg" width="100%">
</picture>

PaperShaper 是一个面向跨学科研究者的 Agent Skill 与零依赖 Python 控制器。你可以用它来**组织散乱成果、分析最小补强与升档代价、打磨叙事弧与选刊梯队、对已有 LaTeX 稿件做证据与机械体检，或逐条核对审稿意见回复**——同时杜绝 AI 编造卖点、悄然扩大结论范围或越权改写未授权段落。

---

## 为什么用 PaperShaper，而不是直接裸问大模型？

| 论文写作中的高频风险 | 直接裸问大模型 | PaperShaper |
| --- | --- | --- |
| **过度主张与口径漂移** | 容易把有限条件、特例或观测相关润色成无条件突破。 | 强制区分 `proved` / `conditional` / `finite_check` / `open`；用 `audit --render-md` 把已登记边界与稿件段落并排核对。 |
| **忽视学科与期刊差异** | 不管学科和期刊档位，套用同一种通用写法。 | 按需正交加载 **5 大学科透镜 × 6 种贡献方法 × 6 类出版物评价范式**，对齐编辑初筛与硬核专家视角。 |
| **越权乱改未授权段落** | 润色或改稿时顺手改坏已定公式、前提或未授权段落。 | 用 `check-edit` 锁定修改行范围与锚点标记，并在交付时核对 PDF 与源码快照字节一致。 |
| **上下文膨胀失控** | 每轮塞进大段规范提示词，挤占正文与证据空间。 | 常驻入口 `SKILL.md` 严控在 **3 KB 以内**（≤ 3,200 字符），按需加载当前任务原则与选定片段（默认 8,000 字符上限）。 |
| **AI 替作者做科学决定** | 自动选定“最炫卖点”直接开写全文。 | 默认规划模式，强制作者显式拍板（`value_focus`、`delivery_id`），写作须逐单元授权。 |

---

## 核心四步成稿策展链路

当你手头有一批研究成果，想先理顺成稿策略——**无需初始化任何状态文件**——直接运行无状态四步策展契约（`plan-task --task shaping`）：

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/shaping-pipeline-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/shaping-pipeline-zh-light.svg">
  <img alt="PaperShaper 核心四步成稿策展链路：AI 准备分析与作者主导拍板双泳道" src="assets/shaping-pipeline-zh-light.svg" width="100%">
</picture>

### 跨学科透镜 × 出版物评价范式图谱

PaperShaper 将**学科共同体证据标准**（`--domain`）、**贡献方法**（`--contribution`）与**出版物评价范式**（`--venue-type`）正交解耦；交叉学科可多选组合，具体单刊格式与政策仍由 R03 核查当届官方原文。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/domain-venue-map-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/domain-venue-map-zh-light.svg">
  <img alt="5 个学科证据透镜、6 种贡献方法与 6 类出版物评价范式全景图" src="assets/domain-venue-map-zh-light.svg" width="100%">
</picture>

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

### 真实输出效果预览

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/workbench-preview-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/workbench-preview-zh-light.svg">
  <img alt="PaperShaper 工作台效果预览：左侧四步策展策略，右侧主张与段落并排审校及机械体检" src="assets/workbench-preview-zh-light.svg" width="100%">
</picture>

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
| **1 · 单项规划提问** | 零配置咨询单一问题（选刊、贡献、叙事、成果取舍、补强、写作、图表、审稿回复）。 | `plan-task --task TASK --goal 问题 [--domain ...] [--contribution ...] [--venue-type ...]` |
| **2 · 无状态四步策展** | 把一批新成果快速理顺为成果分工、补强权衡、2 套叙事弧与投稿梯队，交作者决策。 | `plan-task --task shaping --goal 问题 [...]` |
| **3 · 已有 LaTeX 审校与回复** | 核对主张/数值/运行记录/引用，扫多文件 `\input`/`.bib`/双盲/符号/编译日志，锁局部改动并核对 Rebuttal。 | `audit 目录 --existing --spec audit.json --hygiene [--double-blind] [--notation ...] [--build-log ...] [--render-md]`、`check-edit`、`audit --previous`、`audit-rebuttal --existing` |
| **4 · 完整 R01–R08 协同成稿** | 严肃投稿或多人协作：版本冻结、作者显式 `value_focus`、逐单元写作授权、`template` / `validate` / `render`、`reopen` 与跨机 `relocate`。 | `init`、`packet`、`start`、`form`、`template`、`validate`、`submit`、`render`、`review`、`authorize`、`discover`/`bind`/`request` |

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
