"""Verify scoped acquisition of writing and evidence checks via the normal CLI."""
import json
from pathlib import Path
import tempfile
import unittest

from framework_cli_fixture import run_framework
import test_first_draft as fixtures


class WritingLifecycle(unittest.TestCase):
    def plan(self, goal, *, task="writing", args=(), compact=True):
        flags = ("--compact",) if compact else ()
        result = run_framework("plan-task", "--task", task, "--goal", goal, *args, *flags)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        return json.loads(result.stdout)

    def test_chinese_requests_keep_the_requested_scope(self):
        scenarios = (
            ("帮我写一下论文的引言，领域外同事也得看懂。", "intro", None),
            ("帮我写一篇领域外同事也能读懂的叙述性综述。", "review-article", None),
            ("把支持信息补一下。", "supplement", None),
            ("帮我写这个物种分布模型的补充材料，给数据索引。", "supplement", None),
            ("帮我拟三个标题和一个不超过120词的摘要。", None, None),
            ("我已经有初步结果，怎样安排标题、图表和正文比较高效？", None, "approach"),
            ("结果还没全出来，我该从哪里开始写？", None, "approach"),
            ("说说论文应该怎么安排写作顺序，暂时不动笔。", None, "approach"),
            ("帮我写一篇关于如何安排数据处理的论文。", None, None),
        )
        for goal, section, deliverable in scenarios:
            with self.subTest(goal=goal):
                plan = self.plan(goal)
                self.assertEqual(plan.get("section"), section)
                self.assertEqual(plan.get("deliverable"), deliverable)
                self.assertEqual(plan["goal"], goal)
                if deliverable == "approach":
                    self.assertIn("Stop at advice", plan["next"])
                    self.assertIn("prewrite", plan["editorial_checks"])
                    self.assertIn("writing-sequence", plan["editorial_checks"])

    def test_frontmatter_intent_keeps_quantified_and_qualified_sections(self):
        from writing_intent import frontmatter_requested, goal_text

        for goal in ("请给我一个标题和一段 100 词的摘要。",
                     "根据合成结果帮我写论文标题和摘要。", "只需要把题名和摘要一起起草。",
                     "帮我拟 AI 评测论文的标题和摘要开头。"):
            with self.subTest(goal=goal):
                self.assertTrue(frontmatter_requested(goal_text(goal)))
                plan = self.plan(goal)
                self.assertEqual(set(plan["sections"]), {"title", "abstract"})
                self.assertEqual({row["id"] for row in plan["templates"]},
                                 {"craft-template-title", "craft-template-abstract"})
        for goal in ("写一篇完整论文，包括标题和摘要。",
                     "写标题、摘要和方法。", "重写论文的摘要开头。", "不要把题名和摘要一起起草。"):
            with self.subTest(goal=goal):
                self.assertFalse(frontmatter_requested(goal_text(goal)))
                self.assertNotIn("sections", self.plan(goal))
        self.assertEqual(self.plan("重写 AI 评测论文的摘要开头。")["section"], "abstract")
        locked = self.plan("改一下摘要里“已正式发表的论文”几个字，别改其他地方。", task="revise")
        self.assertEqual(locked["section"], "abstract")
        limit = self.plan("摘要不超过 100 词，请保留“author contributions”。")
        self.assertEqual(limit["section"], "abstract")
        self.assertEqual(limit["writing_requirements"]["checks"]["max_words"], 100)

    def test_figure_guidance_follows_the_declared_panel_and_provenance(self):
        study = "帮我画带误差棒的箱线图、荧光显微图和对数热图，另一张图由已发表结果改绘。"
        scoped = {"display-stat", "display-distribution", "display-microscopy", "display-heatmap", "figure-provenance"}
        for compact in (True, False):
            with self.subTest(compact=compact):
                plan = self.plan(study, task="figures", compact=compact)
                self.assertTrue(scoped <= plan["editorial_checks"].keys())
                self.assertNotIn("display-blot", plan["editorial_checks"])
                self.assertIn("对数", plan["editorial_checks"]["display-heatmap"])
                self.assertIn("许可", plan["editorial_checks"]["figure-provenance"])
                fallback = self.plan("画一张概览图", task="figures", compact=compact)
                self.assertEqual(set(fallback["editorial_checks"]), {"display"})
        goal = "帮我写热图的图注。"
        # An explicit selector also supports captions on figures with custom names.
        args = ("--section", "caption")
        plan = self.plan(goal, args=args)
        self.assertEqual(plan["section"], "caption")
        self.assertEqual(plan.get("templates", []), [])
        with tempfile.TemporaryDirectory() as directory:
            draft = Path(directory) / "caption.txt"
            draft.write_text("Color represents the logged score.", encoding="utf-8")
            check = self.plan(goal, args=(*args, "--draft-file", str(draft)))
        self.assertIn("display-heatmap", check["editorial_checks"])
        self.assertTrue(check["writer_review_required"])
        self.assertEqual(self.plan("写图注，说明对数热图的色标。")["section"], "caption")
        self.assertEqual(self.plan(goal)["section"], "caption")
        for goal, expected in (
            ("给这个 heatmap 写图例", "display-heatmap"),
            ("帮我写一段热图图注，数值做过归一化。", "display-heatmap"),
            ("需要写一条英文图注，横线是组平均，竖线是 95% CI，圆点是每个实验室的结果。", "display-stat"),
        ):
            legend = self.plan(goal)
            self.assertEqual(legend["section"], "caption")
            self.assertEqual(legend.get("templates", []), [])
            self.assertIn(expected, legend["editorial_checks"])
        aggregate = self.plan("横线是组平均，竖线是 95% CI，圆点是每个实验室的结果。", task="figures")
        self.assertIn("实验室", aggregate["editorial_checks"]["display-stat"])
        pairs = self.plan("八对观测展示个体差异，图怎么做？", task="figures")
        self.assertIn("每对及其变化", pairs["editorial_checks"]["display-distribution"])

    def test_method_standards_follow_scope_and_negative_statements(self):
        methods = ("--section", "methods")
        explicit = self.plan("按 CONSORT 标明分配过程与缺失，说明数据和代码开放程度。", args=methods)
        self.assertTrue({"report-guideline", "transparency"} <= explicit["editorial_checks"].keys())
        training = (*methods, "--domain", "bio-med")
        self.assertIn("dome", self.plan("生物医学的监督学习。", args=training)["editorial_checks"])
        for goal in ("不是监督学习，只用聚类。帮我写方法。", "Describe semi-supervised learning.",
                     "无监督学习。", "没有使用监督学习。", "未用监督学习。", "没做监督学习。",
                     "并未采用监督学习。", "纯聚类。"):
            self.assertNotIn("dome", self.plan(goal, args=training)["editorial_checks"])
        self.assertNotIn("report-guideline",
                         self.plan("不适用 CONSORT，写方法即可。", args=methods)["editorial_checks"])
        tool = self.plan("给稿件报告评估工具设计独立评估者和一致性检查。", task="review")
        self.assertIn("report-assessment", tool["editorial_checks"])
        for goal in ("帮我做一份核查报告完整性的评估表，怎么验证评审间一致性？",
                     "做一个给编辑用的报告质量核查工具，怎样让不同人打分一致？"):
            plan = self.plan(goal, task="review")
            self.assertIn("一致性系数", plan["editorial_checks"]["report-assessment"])
        usual = self.plan("帮我审查这份稿子的报告是否完整。", task="review")
        self.assertNotIn("report-assessment", usual["editorial_checks"])


REPORT_TEXT = {
    "review-synthesis": "The evidence table distinguishes assumptions and groups studies by the question addressed.",
    "review-coverage": "The search scope is the fictional calibration collection covering both methods.",
    "review-screening": "The selection register records the search, exclusions and appraisal steps.",
    "report-guideline": "The protocol lists the supplied guideline version and marks the applicable sections.",
    "supplement-delivery": "Supporting information contains the linked design and synthetic artifact index.",
    "supplement-method": "The species modeling record identifies the inputs, predictors, settings and evaluation split.",
    "figure-caption-heatmap": "Calibration error for a fixed distribution. Color encodes logged error; blank entries are missing.",
    "figure-caption-microscopy": "Calibration setup for the fixed distribution. The marker and scale identify the field.",
    "figure-provenance": "The fictional adapted panel is attributed to the supplied synthetic source under its reuse record.",
}


class CompleteDraftLifecycle(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.FirstDraft()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.notes.write_text(
            "Only a fixed distribution gives zero drift.\n" + "\n".join(REPORT_TEXT.values()) + "\n",
            encoding="utf-8",
        )
        self.brief = self.fixture.brief()
        self.fixture.paper.write_text(fixtures.PAPER.replace(r"\end{document}",
            "\\appendix\n\\section{Supporting Information}\n" + "\n".join(REPORT_TEXT.values()) +
            "\n\\end{document}"), encoding="utf-8")

    def complete(self, preview, omitted=None, compact=True):
        record = preview["readback_template"]
        record["readings"]["skim_path"].update(
            problem="Error", claim="Fixed window under stationarity", evidence="Theorem",
            matches_l0=True, quoted_passages=["fixed distribution"],
        )
        for row in record["judgments"]:
            row.update(support="supported", reason="The synthetic note supports the exact theorem scope.")
        record["goal_check"] = {"met": True, "basis": "Synthetic delivery declaration for the gate check."}
        reporting = []
        for row in record["reporting_checks"]:
            key = row["id"]
            if key == omitted:
                continue
            line = tuple(REPORT_TEXT).index(key) + 2
            reporting.append({"id": key, "status": "verified", "basis": REPORT_TEXT[key],
                              "anchors": [{"path": self.fixture.paper.name, "quote": REPORT_TEXT[key]}],
                              "sources": [{"path": self.fixture.notes.name, "start": line, "end": line}]})
        record["reporting_checks"] = reporting
        review = self.fixture.root / "readback.json"
        review.write_text(json.dumps(record), encoding="utf-8")
        flags = ("--compact",) if compact else ()
        return self.fixture.check(self.brief, "--entry", self.fixture.paper.name, "--readback", review, *flags)

    def test_review_and_supplement_require_applicable_source_bound_evidence(self):
        scenarios = (
            ("写一份系统综述及补充材料，说明检索、筛选与证据冲突。",
             "Systematic review.", {"synthesis", "review-scope", "prisma-supplement"}, "review-screening"),
            ("用这些结果写论文和物种分布模型补充材料。",
             "Species distribution model.", {"supplement", "odmap"}, "supplement-method"),
        )
        for goal, methods, groups, required in scenarios:
            for compact in (False, True):
                with self.subTest(goal=goal, compact=compact):
                    self.brief.update(goal=goal, method_context=methods)
                    flags = ("--compact",) if compact else ()
                    plan = self.fixture.check(self.brief, *flags)
                    self.assertTrue(groups <= plan["editorial_checks"].keys())
                    preview = self.fixture.check(self.brief, "--entry", self.fixture.paper.name, *flags)
                    self.assertTrue(groups <= preview["editorial_checks"].keys())
                    held = self.complete(preview, omitted=required, compact=compact)
                    self.assertEqual(held["action"], "revise")
                    self.assertEqual([item["id"] for item in held["reporting_evidence"]["pending"]], [required])
                    preview = self.fixture.check(self.brief, "--entry", self.fixture.paper.name, *flags)
                    accepted = self.complete(preview, compact=compact)
                    self.assertEqual(accepted["action"], "deliver_preview")
                    self.assertFalse(accepted["approved"])
                    self.assertFalse(accepted["reporting_evidence"]["pending"])

    def test_figure_provenance_reaches_full_draft_readback(self):
        self.brief["goal"] = "把已发表的图改绘成热图，也写这张显微图的图注。"
        (self.fixture.root / "heat.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">'
            '<rect width="40" height="40" fill="black"/></svg>', encoding="utf-8")
        (self.fixture.root / "field.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">'
            '<circle cx="20" cy="20" r="10" fill="green"/></svg>', encoding="utf-8")
        figure = ("\\begin{figure}\n\\includegraphics{heat.svg}\n"
                  f"\\caption{{{REPORT_TEXT['figure-caption-heatmap']}}}\\label{{fig:heat}}\n"
                  "\\end{figure}\n"
                  r"See Figure~\ref{fig:heat}." + "\n" + REPORT_TEXT["figure-provenance"]
                  + "\n\\begin{figure}\n\\includegraphics{field.svg}\n"
                  + f"\\caption{{{REPORT_TEXT['figure-caption-microscopy']}}}\\label{{fig:field}}\n"
                  + "\\end{figure}\n" + r"See Figure~\ref{fig:field}.")
        self.fixture.paper.write_text(fixtures.PAPER.replace(r"\end{document}",
            figure + "\n" + r"\end{document}"), encoding="utf-8")
        preview = self.fixture.check(self.brief, "--entry", self.fixture.paper.name, "--compact")
        self.assertTrue({"figure-provenance", "display-heatmap", "display-microscopy"}
                        <= preview["editorial_checks"].keys())
        for required in ("figure-provenance", "figure-caption-microscopy"):
            held = self.complete(preview, omitted=required)
            self.assertEqual(held["action"], "revise")
            self.assertEqual([item["id"] for item in held["reporting_evidence"]["pending"]], [required])
            preview = self.fixture.check(self.brief, "--entry", self.fixture.paper.name, "--compact")
        accepted = self.complete(preview)
        self.assertEqual(accepted["action"], "deliver_preview")
        self.assertFalse(accepted["approved"])
        self.assertFalse(accepted["reporting_evidence"]["pending"])

    def test_ordinary_appendix_does_not_activate_specialist_evidence(self):
        report = self.fixture.check(self.brief, "--entry", self.fixture.paper.name, "--compact")
        self.assertEqual(report["action"], "read_back")
        self.assertIn("supplement", report["editorial_checks"])
        self.assertNotIn("reporting_checks", report["readback_template"])
