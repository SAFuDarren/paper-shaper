"""Route only the checks and templates needed for the current decision."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "framework.py"
sys.path.insert(0, str(CLI.parent))

import editorial
import craft_checklists
import writing_templates
import planning_tasks


class EditorialRouting(unittest.TestCase):
    def cli(self, *args, code=0):
        p = subprocess.run([sys.executable, "-B", str(CLI), *map(str, args)],
                           encoding="utf-8", capture_output=True, timeout=30)
        self.assertEqual(p.returncode, code, p.stderr or p.stdout)
        return p.stderr if code else p.stdout

    def write(self, section, kind, *extra):
        return json.loads(self.cli("plan-task", "--task", "writing", "--goal", "Synthetic unit",
                                   "--section", section, "--contribution", kind, *extra))

    def test_section_templates_and_rules_stay_within_scope(self):
        for name, spec in editorial.SECTIONS.items():
            with self.subTest(section=name):
                plan = self.write(name, "theory", "--compact")
                self.assertEqual([p["id"] for p in plan["templates"]],
                                 ["craft-template-" + key for key in spec.templates])
                self.assertTrue(all(p["text"] for p in plan["templates"]))
                self.assertNotIn("selection", plan["editorial_checks"])
        abstract = self.write("abstract", "theory")
        self.assertIn("Draft the requested text", abstract["next"])
        self.assertEqual([p["id"] for p in abstract["principles"]], ["theory"])
        self.assertEqual(set(abstract["editorial_checks"]), {"abstract"})
        self.assertIn("局部", self.write("proof", "theory")["editorial_checks"]["proof"])
        mixed = self.write("results", "empirical", "--contribution", "causal", "--compact")
        self.assertEqual(set(mixed["editorial_checks"]), {"selection", "compare", "mechanism", "story", "stat-report"})
        self.assertIn("--section", self.cli("plan-task", "--task", "venue", "--goal", "Test",
                                            "--section", "proof", code=2))

    def test_review_articles_and_titles_have_dedicated_templates(self):
        report = self.write("review-article", "theory", "--compact")
        ids = [row["id"] for row in report["templates"]]
        self.assertEqual(ids, ["craft-template-synthesis"])
        self.assertIn("定向综述", report["editorial_checks"]["review-scope"])
        self.assertIn("定向取样不能声称系统覆盖", report["editorial_checks"]["synthesis"])
        self.assertEqual([row["id"] for row in self.write("title", "empirical")["templates"]],
                         ["craft-template-title"])
        for goal in ("Draft a review article", "Draft a systematic review", "帮我写一篇综述"):
            inferred = json.loads(self.cli("plan-task", "--task", "writing", "--goal", goal, "--compact"))
            self.assertEqual(inferred["section"], "review-article")
            self.assertEqual([row["id"] for row in inferred["templates"]], ["craft-template-synthesis"])
        for goal in ("Draft a benchmark report", "Draft a paper on systematic review methods",
                     "写一篇关于综述方法的原创论文"):
            control = json.loads(self.cli("plan-task", "--task", "writing", "--goal", goal,
                                          "--venue-type", "review-perspective-benchmark", "--compact"))
            self.assertNotIn("review-scope", control["editorial_checks"])

    def test_review_article_synonym_keeps_synthesis(self):
        yes = json.loads(self.cli("plan-task", "--task", "writing", "--goal", "这篇综述该怎么写？", "--compact"))
        no = json.loads(self.cli("plan-task", "--task", "writing", "--goal", "这篇综述方法论文该怎么写？", "--compact"))
        self.assertEqual(yes["section"], "review-article")
        self.assertEqual([t["id"] for t in yes["templates"]], ["craft-template-synthesis"])
        self.assertNotIn("review-scope", no["editorial_checks"])

    def test_review_outline_does_not_replace_explicit_scope_or_start_manuscript(self):
        for goal in ("给系统综述定个大纲", "想写个综述，帮忙定个大纲吧。", "想写篇综述，列一份提纲",
                     "Outline a systematic review article", "Draft an outline for our review article"):
            plan = json.loads(self.cli("plan-task", "--task", "writing", "--goal", goal, "--compact"))
            self.assertEqual((plan["section"], plan["deliverable"]), ("review-article", "outline"))
            self.assertIn("Expand to manuscript prose only when requested", plan["next"])
        for goal in ("写一篇综述检索方法的原创论文", "Draft an article on systematic review search methods",
                     "Write a systematic review search tool"):
            control = json.loads(self.cli("plan-task", "--task", "writing", "--goal", goal, "--compact"))
            self.assertNotIn("section", control)
        full = json.loads(self.cli("plan-task", "--task", "writing", "--goal",
                                   "Write a review article on project planning and evaluation", "--compact"))
        self.assertNotIn("deliverable", full)
        scoped = json.loads(self.cli("plan-task", "--task", "writing", "--section", "supplement",
                                     "--goal", "给系统综述定个大纲", "--compact"))
        self.assertEqual(scoped["section"], "supplement")

    def test_ordinary_scoped_writing_without_explicit_section(self):
        for task, goal, section, deliverable in (
            ("writing", "根据结果写一个简短的英文摘要，最多65词，只要四句。", "abstract", None),
            ("writing", "Draft a 65-word abstract from the results.", "abstract", None),
            ("writing", "Draft the abstract based on the outline.", "abstract", None),
            ("writing", "给我这篇稿子的 methods 列个提纲", "methods", "outline"),
            ("writing", "帮我想三个英文标题，每个不超过十个词。", "title", None),
            ("writing", "请写一下引言", "intro", None),
            ("revise", "把引理的证明写清楚", "proof", None),
            ("writing", "不要给我写提纲，只交摘要正文。", "abstract", None),
            ("writing", "不要给我提纲，直接写出引言。", "intro", None),
            ("writing", "I need a methods section, just the outline.", "methods", "outline"),
            ("writing", "Could you give me an outline for the methods section?", "methods", "outline"),
            ("writing", "帮我想想这里的摘要怎么写", "abstract", "approach"),
            ("revise", "帮我改这篇论文的讨论末段，不用改结果。", "discussion", None),
            ("revise", "Just rewrite the discussion, don't edit the results.", "discussion", None),
            ("revise", "把结果的第一段改一下，保留所有数值", "results", None),
            ("review", "Check the introduction against the results.", "intro", None),
        ):
            with self.subTest(task=task, goal=goal):
                plan = json.loads(self.cli("plan-task", "--task", task, "--goal", goal,
                                          "--contribution", "empirical", "--compact"))
                self.assertEqual(plan.get("section"), section)
                self.assertEqual(plan.get("deliverable"), deliverable)
                if section == "discussion":
                    self.assertIn("discussion", plan["editorial_checks"])
                    self.assertIn("preserve protected meaning", plan["next"])
                if deliverable:
                    self.assertIn("Stop at", plan["next"])

    def test_scope_guards_and_abstract_requirement_precedence(self):
        for goal in (
            "Write the abstract and introduction",
            "写摘要和引言，长度都要短",
            "帮我只改摘要和技术概览",
            "写一篇原创论文，摘要控制在65词内",
            "Draft a complete manuscript. Write the abstract in 65 words.",
            "Rework the paragraph containing 'draft the abstract'.",
            "Write an abstract mathematical proof",
            "Write a proof-of-concept paper",
        ):
            with self.subTest(goal=goal):
                plan = json.loads(self.cli("plan-task", "--task", "writing", "--goal", goal, "--compact"))
                self.assertNotIn("section", plan)
        goal = ("按这组结果写摘要，最多65词，只要四句，要用 ‘guided threshold’，"
                "不要用 ‘unprecedented’，只给正文。")
        plan = json.loads(self.cli("plan-task", "--task", "writing", "--goal", goal,
                                   "--contribution", "empirical", "--compact"))
        self.assertEqual([rule["id"] for rule in plan["principles"]], ["empirical"])
        self.assertEqual(set(plan["editorial_checks"]), {"abstract"})
        self.assertEqual([t["id"] for t in plan["templates"]], ["craft-template-abstract"])
        self.assertNotIn("一句", plan["templates"][0]["text"])
        self.assertIn("保留会改变推断的条件", plan["editorial_checks"]["abstract"])
        for marker in ("before template defaults", "count words or sentences", "required or forbidden wording"):
            self.assertIn(marker, plan["next"])
        self.assertLess(len(json.dumps(plan, ensure_ascii=False, separators=(",", ":")).encode("utf-8")), 3600)
        override = json.loads(self.cli("plan-task", "--task", "writing", "--section", "title",
                                       "--goal", goal, "--compact"))
        self.assertEqual(override["section"], "title")

    def test_recognized_explicit_section_aliases_use_the_same_guidance(self):
        for alias, section in (("introduction", "intro"), ("引言", "intro"), ("related work", "related-work")):
            with self.subTest(alias=alias):
                plan = json.loads(self.cli("plan-task", "--task", "revise", "--section", alias,
                                           "--goal", "Retain the example on the known domain.", "--compact"))
                self.assertEqual(plan["section"], section)
                if section == "intro":
                    self.assertIn("确认演示与结论前提可同时成立", plan["editorial_checks"]["focus"])
                    self.assertIn("缺证明或对照时缩小结论", plan["editorial_checks"]["focus"])

    def test_whole_paper_outline_or_approach_is_advice(self):
        for goal, expected in (
            ("先别动正文，帮我捋下论文的故事", "approach"),
            ("先不要写论文，帮我理清楚文章的故事线。", "approach"),
            ("先别写，讨论一下怎么安排。", "approach"),
            ("不要替我写正文，看看怎么讲这篇文章的故事。", "approach"),
            ("请只给全篇的写作计划，不写正文。", "approach"),
            ("Give me an outline for the paper.", "outline"),
        ):
            with self.subTest(goal=goal):
                plan = json.loads(self.cli("plan-task", "--task", "writing", "--goal", goal, "--compact"))
                self.assertNotIn("section", plan)
                self.assertEqual(plan["deliverable"], expected)
                self.assertIn("prewrite", plan["editorial_checks"])
                self.assertEqual([p["id"] for p in plan["principles"]], ["argument"])
                self.assertNotIn("Draft the requested text", plan["next"])
                self.assertNotIn("templates", plan)
                self.assertNotIn("writing_requirements", plan)

    def test_venue_and_rebuttal_keep_scoped_decision_rules_in_compact_output(self):
        methods = json.loads(self.cli("plan-task", "--task", "venue", "--goal",
                                      "按 Nature Methods 评估方法论文够不够验证", "--compact"))
        self.assertIn("资助开放要求", methods["editorial_checks"]["venue"])
        self.assertIn("可控模拟与实际数据", methods["editorial_checks"]["venue-methods"])
        self.assertNotIn("venue-letter", methods["editorial_checks"])
        letter = json.loads(self.cli("plan-task", "--task", "venue", "--goal", "PRL 初筛",
                                     "--compact"))
        self.assertIn("解决关键问题", letter["editorial_checks"]["venue-letter"])
        plain = json.loads(self.cli("plan-task", "--task", "venue", "--goal", "选刊建议", "--compact"))
        self.assertEqual(set(plain["editorial_checks"]), {"venue"})
        reply = json.loads(self.cli("plan-task", "--task", "rebuttal", "--goal", "回复审稿修改", "--compact"))
        for marker in ("逐字保留原意见", "标记版和清洁版", "另附给编辑的说明"):
            self.assertIn(marker, reply["editorial_checks"]["reply"])

    def test_named_supplement_and_general_workflow_get_applicable_checks(self):
        plan = json.loads(self.cli("plan-task", "--task", "writing", "--section", "supplement",
                                   "--goal", "用 stepFD 核补充材料", "--compact"))
        self.assertIn("来源、版本", plan["editorial_checks"]["named-template"])
        control = self.write("supplement", "empirical", "--compact")
        self.assertNotIn("named-template", control["editorial_checks"])
        benchmark = self.write("methods", "benchmark", "--domain", "cs-ai-systems", "--compact")
        self.assertIn("划分、基准", benchmark["editorial_checks"]["selection"])
        self.assertIn("试跑多步工作流", benchmark["editorial_checks"]["reuse"])
        resources = self.write("methods", "empirical", "--domain", "bio-med", "--compact")
        terms = resources["editorial_checks"]["resource-report"]
        self.assertTrue(all(s in terms for s in ("PRO-MaP", "EQUATOR", "DOI")))

    def test_readback_inherits_selected_study_and_method_checks(self):
        readback = editorial.groups("readback", ["empirical", "tool"],
                                     features={"discussion"}, reporting=("dome",))
        self.assertTrue({"compare", "selection", "reuse", "stat-report", "analysis-plan", "release",
                         "dome", "discussion"} <= set(readback))
        theory = editorial.groups("readback", ["theory"], features=set())
        self.assertEqual(set(theory), {"appraise", "adverse", "proof", *editorial.DRAFT_CHECKS})

    def test_first_draft_retains_all_selected_writing_rules_for_all_contributions(self):
        import test_first_draft as drafts

        for kind in planning_tasks.CONTRIBUTIONS:
            with self.subTest(contribution=kind):
                example = drafts.FirstDraft()
                example.setUp()
                try:
                    brief = example.brief()
                    brief["claims"][0]["kind"] = kind
                    before = example.check(brief, "--compact")
                    self.assertEqual(before["action"], "draft")
                    example.paper.write_text(drafts.PAPER, encoding="utf-8")
                    after = example.check(brief, "--entry", example.paper.name, "--compact")
                    self.assertTrue({"title", "abstract", "credit"} <= after["editorial_checks"].keys())
                    for group, text in before["editorial_checks"].items():
                        self.assertEqual(after["editorial_checks"].get(group), text, group)
                    self.assertFalse({"display", "supplement"} & after["editorial_checks"].keys())
                finally:
                    example.doCleanups()

    def test_section_discussion_requires_previously_reported_evidence(self):
        for task in ("writing", "review"):
            plan = json.loads(self.cli("plan-task", "--task", task, "--goal", "Fix the discussion",
                                       "--section", "discussion", "--compact"))
            self.assertIn("讨论不首报新证据", plan["editorial_checks"]["discussion"])
            self.assertIn("外部证据与假设分别标明", plan["editorial_checks"]["discussion"])
        features = editorial.manuscript_features({"sections": [{"title": "Discussion"}]})
        self.assertIn("discussion", editorial.groups("readback", (), features=features))
        self.assertTrue(any("发现错误追查影响" in item for item in craft_checklists.for_stage("R08")["items"]))

    def test_reporting_rules_follow_declared_scope_and_design(self):
        target = json.loads(self.cli("plan-task", "--task", "writing", "--section", "methods", "--compact",
                                     "--goal", "Assess DOME, AIMe, and TOP guidelines",
                                     "--contribution", "benchmark", "--contribution", "tool", "--domain", "bio-med"))
        checks = target["editorial_checks"]
        self.assertTrue({"dome", "aime", "transparency", "resource-report", "stat-report", "analysis-plan",
                         "selection", "release", "reuse"} <= checks.keys())
        self.assertIn("独立单位", checks["stat-report"])
        self.assertIn("零假设、检验统计量、参考分布和前提", checks["stat-report"])
        self.assertIn("版本化数据、预处理和分析命令", checks["stat-report"])
        self.assertIn("排除规则", checks["analysis-plan"])
        self.assertIn("许可", checks["release"])
        self.assertIn("报告透明度", checks["transparency"])
        theory = self.write("proof", "theory", "--compact")["editorial_checks"]
        self.assertTrue(set(theory).isdisjoint(checks))
        benchmark = self.write("methods", "benchmark", "--compact")["editorial_checks"]
        self.assertTrue({"stat-report", "analysis-plan", "selection"} <= benchmark.keys())
        self.assertTrue({"dome", "aime", "transparency", "resource-report", "release"}.isdisjoint(benchmark))

    def test_reporting_routes_apply_with_design_description_and_no_standard_name(self):
        scenarios = (
            ("在生物数据上用监督学习", "bio-med", {"dome", "resource-report"}),
            ("Report biomedical AI using deep learning for microscopy", "bio-med",
             {"aime", "bioimage-report", "resource-report"}),
            ("用深度学习处理显微图像", "bio-med", {"bioimage-report", "resource-report"}),
            ("说明非监督学习和材料来源", "bio-med", {"resource-report"}),
            ("Report top-k retrieval using supervised learning", "cs-ai-systems", set()),
            ("按DOME检查", "bio-med", {"dome", "resource-report"}),
            ("基于TOP 2025报告", "cs-ai-systems", {"transparency"}),
        )
        topics = {"dome", "aime", "bioimage-report", "resource-report", "transparency"}
        for goal, domain, expected in scenarios:
            with self.subTest(goal=goal, domain=domain):
                result = json.loads(self.cli("plan-task", "--task", "writing", "--section", "methods",
                                             "--domain", domain, "--goal", goal, "--compact"))
                self.assertEqual(topics & result["editorial_checks"].keys(), expected)

    def test_display_and_supplement_recover_their_conditions(self):
        figures = json.loads(self.cli("plan-task", "--task", "figures", "--goal", "Synthetic figure", "--compact"))
        display = figures["editorial_checks"]["display"]
        for term in ("目标栏宽", "灰度", "未处理原图", "选择性增强", "饱和", "缺原图时标待核"):
            self.assertIn(term, display)
        self.assertNotIn("supplement", figures["editorial_checks"])
        plan = self.write("supplement", "theory", "--compact")
        attachment = plan["editorial_checks"]["supplement"]
        for term in ("文件目录", "双向跳转", "机读格式", "仓库版本", "动态附件"):
            self.assertIn(term, attachment)
        self.assertTrue({"display", "odmap", "odd", "trace"}.isdisjoint(plan["editorial_checks"]))
        species = json.loads(self.cli("plan-task", "--task", "writing", "--section", "supplement",
                                      "--goal", "Document a species distribution model", "--compact"))
        self.assertIn("ODMAP", species["editorial_checks"]["odmap"])
        self.assertNotIn("odd", species["editorial_checks"])

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "main.tex"
            text = (r"\documentclass{article}\title{Synthetic study}\begin{document}"
                    r"\section{Results}The interval is bounded.")
            args = ("audit", temp, "--entry", path.name, "--existing", "--review", "--compact")
            path.write_text(text + r"\end{document}", encoding="utf-8")
            bare = json.loads(self.cli(*args))["review_brief"]["editorial_checks"]
            self.assertFalse({"supplement", "display"} & bare.keys())
            path.write_text(text + r"\section{Supporting Information}Calibration data.\end{document}",
                            encoding="utf-8")
            supplement = json.loads(self.cli(*args))["review_brief"]["editorial_checks"]
            self.assertIn("双向跳转", supplement["supplement"])
            self.assertNotIn("display", supplement)

    def test_supplement_selects_systematic_review_reporting_only_when_applicable(self):
        plan = json.loads(self.cli("plan-task", "--task", "writing", "--section", "supplement",
                                   "--goal", "整理系统综述附录", "--compact"))
        self.assertIn("筛选流向", plan["editorial_checks"]["prisma-supplement"])
        control = self.write("supplement", "empirical", "--compact")
        self.assertNotIn("prisma-supplement", control["editorial_checks"])

    def test_contribution_and_phase_select_lenses(self):
        for kind, keys in editorial.KIND_CHECKS.items():
            checks = planning_tasks.editorial_checks(ROOT / "references", "diagnose", [kind], compact=True)
            self.assertTrue(set(keys) <= checks.keys())
            self.assertTrue(all(checks.values()))
        self.assertEqual(editorial.groups("prepare", ()), ("focus", "prewrite", "adverse"))
        self.assertEqual(set(editorial.groups("readback", (), features=set())),
                         {"appraise", "adverse", *editorial.DRAFT_CHECKS})
        self.assertIn("supplement", editorial.groups("readback", (), features={"supplement"}))
        self.assertNotIn("proof", editorial.groups("rebuttal", ["theory"]))

    def test_formal_units_select_checks_without_guessing_unknown_roles(self):
        abstract = {"id": "part1", "title": "摘要"}
        self.assertEqual(writing_templates.stage_ids("R07", abstract), ["craft-template-abstract"])
        checks = craft_checklists.for_stage("R07", section=editorial.unit_section(abstract))
        self.assertIn("edit-abstract", checks["principles"])
        self.assertNotIn("craft-template-theorem", checks["principles"])
        self.assertIsNone(editorial.unit_section({"id": "proof", "title": "Abstract"}))
        self.assertIsNone(editorial.unit_section({"title": "A proof of an abstract result"}))

    def test_compact_markdown_includes_alerts_and_selected_principles(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "main.tex"
            source = (r"\documentclass{article}\title{Distribution shifts}\begin{document}" "\n"
                      r"\begin{abstract}Calibration reduces error for every distribution.\end{abstract}" "\n"
                      r"\section{Results}\begin{theorem}Calibration reduces error only for a fixed distribution."
                      r"\end{theorem}\end{document}")
            path.write_text(source, encoding="utf-8")
            args = ("audit", temp, "--entry", path.name, "--existing", "--review", "--compact",
                    "--contribution", "theory", "--section", "proof")
            brief = json.loads(self.cli(*args))["review_brief"]
            self.assertEqual(set(brief["editorial_checks"]), {"appraise", "proof"})
            md = self.cli(*args, "--render-md")
            self.assertIn("check:l2.scope_shift", md)
            self.assertIn(brief["editorial_checks"]["proof"], md)
            self.assertEqual(path.read_text(encoding="utf-8"), source)
