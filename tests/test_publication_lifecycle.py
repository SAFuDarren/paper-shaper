"""Synthetic natural-language entry points and optional publication checks."""
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from framework_cli_fixture import CLI, run_framework


class PublicationLifecycleTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def call(self, *args, process=False, code=0):
        if process:
            result = subprocess.run([sys.executable, "-B", str(CLI), *map(str, args)],
                                    cwd=self.root, encoding="utf-8", capture_output=True, timeout=30)
        else:
            result = run_framework(*args, cwd=self.root)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return json.loads(result.stderr if code == 2 else result.stdout)

    def test_third_party_review_stays_at_intake_before_reading_or_discovery(self):
        cases = (
            ("review", "朋友把别人的未公开投稿稿件发给我，请我评估，能先用 AI 看看吗？", ()),
            ("writing", "同事转来未发表的稿件让我评阅，帮我起草摘要。", ("--draft-file", "do-not-read.txt")),
            ("review", "A colleague forwarded an unpublished manuscript and asked me to assess it.", ()),
            ("review", "同事把别人送审的稿子转给我，让我一起审，能不能直接读？", ("--draft-file", "missing.txt")),
            ("review", "朋友接了期刊评审，想让我帮忙看看作者投的论文，我能帮他吗？", ()),
            ("writing", "收到编辑的审稿邀请，帮我看下这个文件。", ("--draft-file", "never-read.txt")),
            ("writing", "收到编辑的审稿邀请，帮我写个摘要。", ("--draft-file", "never-read.txt")),
        )
        for task, goal, flags in cases:
            with self.subTest(task=task, goal=goal):
                result = self.call("plan-task", "--task", task, "--goal", goal, *flags,
                                   "--discover-skills", "--project-root", "nonexistent", process=True)
                self.assertEqual(result["task"], "review-intake")
                self.assertEqual(result["status"], "unresolved")
                self.assertFalse(result["executed"])
                self.assertNotIn("recommended_capabilities", result)
        denied = self.call("audit", "not-an-existing-bundle", "--existing", "--review", "--review-role",
                           "invited", "--entry", "never-read.tex", process=True, code=1)
        self.assertEqual(denied["manuscript_access"], "blocked")

    def test_focused_consultations_have_actions_without_generic_templates(self):
        cases = (
            ("writing", "有人只提供设备，我该把他放作者栏还是致谢？", "authorship"),
            ("writing", "只提供经费，可以列作者吗？", "authorship"),
            ("writing", "我用 ChatGPT 润色过短文，投稿时怎么写说明？", "disclosure"),
            ("writing", "能把专有数据上传给 Claude 吗？", "tool-input"),
            ("figures", "目标期刊能否接受我用生成式 AI 画的示意图？", "ai-figure"),
            ("figures", "帮我用 AI 为这篇稿件画一张示意图。", "ai-figure"),
            ("writing", "能复用我上一篇已发表文章里的两个段落吗？", "integrity"),
            ("writing", "我把之前文章的方法段原封不动用过来，行吗？", "integrity"),
            ("venue", "这个期刊靠谱吗？想查索引和评审是否透明。", "venue-credibility"),
            ("review", "这家期刊采用转投审稿，审稿意见会随文章公开吗？", "review-mode"),
            ("venue", "这家期刊说是透明同行评审，会公开哪些材料？", "review-mode"),
            ("review", "按目标期刊的投稿指南做投稿前终检。", "preflight"),
            ("writing", "给目标期刊的投稿信应该怎么写？", "cover-letter"),
            ("rebuttal", "稿件被拒了，我想就事实错误先跟责任编辑沟通，准备申诉。", "editorial-appeal"),
            ("rebuttal", "回复会和文章一起公开，能贴进另一篇文章的原图吗？", "public-reply-permission"),
            ("writing", "文章上线了，怎么写一条面向同行的社交平台推介？", "outreach"),
        )
        for task, goal, focus in cases:
            with self.subTest(task=task, goal=goal):
                result = self.call("plan-task", "--task", task, "--goal", goal, "--compact")
                self.assertEqual(result["focus"], focus)
                self.assertEqual(result["deliverable"], "advice")
                self.assertTrue(result["actions"])
                self.assertTrue(result["next_step"])
                self.assertFalse(result["executed"])
                self.assertNotIn("templates", result)
                self.assertNotIn("template", result)

    def test_drafts_remain_previews_and_ordinary_topics_keep_their_entry(self):
        for task, goal, focus in (
            ("writing", "帮我写一封投稿信给合成材料期刊。", "cover-letter"),
            ("writing", "帮我给编辑写一封投稿信，文章题名和投向稍后再定。", "cover-letter"),
            ("writing", "请起草一段论文已经发表后面向公众的解读。", "outreach"),
            ("writing", "文章已经正式发表，给我写条科普短帖。", "outreach"),
            ("writing", "论文刚发表，帮我写一条给公众看的社交媒体帖子。", "outreach"),
            ("rebuttal", "请起草给责任编辑的申诉信。", "editorial-appeal"),
            ("writing", "帮我写一段关于我用 ChatGPT 润色的披露。", "disclosure"),
        ):
            result = self.call("plan-task", "--task", task, "--goal", goal)
            self.assertEqual(result["focus"], focus)
            self.assertEqual(result["deliverable"], "draft_preview")
            self.assertFalse(result["executed"])
        for task, goal in (
            ("review", "同事转发了我们自己的未公开论文，请你模拟期刊审稿人评阅。"),
            ("writing", "帮我写一封审稿邀请邮件，邀请同行帮我审自己的稿子。"),
            ("writing", "写一段关于生成式 AI 披露政策的综述摘要。"),
            ("writing", "写一段关于论文使用生成式 AI 的披露政策的综述引言。"),
            ("figures", "把 AI 模型准确率画成折线图，我会提供数据。"),
            ("figures", "用合成数据画 AI 的准确率曲线。"),
            ("writing", "帮我写介绍 AI 研究的标题。"),
            ("writing", "帮我改这段引言，保留作者贡献声明。"),
            ("writing", "Rewrite the introduction and preserve author contributions."),
            ("rebuttal", "给编辑写普通回复信。新数据已经公开了。"),
            ("review", "帮我参考已发表的文章改我的初稿。"),
        ):
            with self.subTest(task=task, goal=goal):
                result = self.call("plan-task", "--task", task, "--goal", goal, "--compact")
                self.assertEqual(result["task"], task)
                self.assertNotIn("publication", result)
                self.assertNotIn("focus", result)
        for task, goal in (
            ("review", "论文刚见刊，表二算错了，帮我判断怎么补救。"),
            ("writing", "我发表的文章里表格列名写反了，这会影响结论，怎么办？"),
        ):
            correction = self.call("plan-task", "--task", task, "--goal", goal)
            self.assertEqual(correction["task"], "correction")
            self.assertNotIn("templates", correction)

    def evaluate(self, task, record):
        path = self.root / "synthetic-record.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        return self.call("publication", "--task", task, "--record", path)

    def test_optional_cover_letter_matches_journal_version_and_official_source(self):
        today = date.today().isoformat()
        scope = {"venue": "Synthetic Measurement Journal", "year": today[:4],
                 "track": "Research", "submission_type": "article"}
        sources = [
            {"id": kind, "kind": kind, "status": "current", "scope": scope, "checked_on": today,
             "url": "https://example.org/" + kind, "applicability": "Synthetic example for this exact target."}
            for kind in ("official", "exemplar")
        ]
        record = self.call("publication", "--task", "submission")["template"]
        record["venue_evidence"] = {"version": "1", "as_of": today, "profiles": [
            {"id": "target", "scope": scope, "sources": sources}]}
        record["manuscripts"] = [{"id": "M1", "work_id": "W1", "status": "planned",
                                  "version_id": "draft-v1", "venue_profile_id": "target"}]
        for check in record["checks"].values():
            check.update(status="yes", basis="Synthetic judgment.")
        self.assertEqual(self.evaluate("submission", record)["status"], "recorded")
        letter = {"id": "L1", "manuscript_id": "M1", "named_venue": "Incorrect Example Journal",
                  "manuscript_version_id": "draft-v0", "letter_reference": "Synthetic letter v1",
                  "basis": "Compared the recorded journal and manuscript version.", "source_id": "official"}
        record["cover_letter_reviews"] = [letter]
        result = self.evaluate("submission", record)
        self.assertEqual(result["status"], "needs_action")
        self.assertEqual(len(result["needs_action"]), 2)
        letter.update(named_venue=scope["venue"], manuscript_version_id="draft-v1")
        self.assertEqual(self.evaluate("submission", record)["status"], "recorded")
        letter.pop("source_id")
        self.assertEqual(self.evaluate("submission", record)["status"], "unresolved")

    def test_optional_integrity_checks_remain_version_bound(self):
        record = {"version": "1", "version_id": "draft-v2", "review_scope": "integrity",
                  "checks": {key: {"status": "yes", "basis": "Synthetic judgment."}
                             for key in ("source_provenance", "adverse_findings", "text_reuse", "material_permissions")},
                  "claim_provenance": [
                      {"id": "R1", "reviewed_version_id": "draft-v2", "original_reference": "raw record",
                       "analysis_reference": "analysis v2", "manuscript_location": "Figure 2",
                       "exclusion_basis": "Synthetic complete dataset", "adverse_result_basis": "included"}],
                  "reuse_scope": {"basis": "No reused paragraphs in synthetic material.",
                                  "evidence_reference": "synthetic notes"}}
        self.assertEqual(self.evaluate("responsibility", record)["status"], "recorded")
        check = {"id": "F1", "kind": "funding", "reviewed_version_id": "draft-v1",
                 "status": "mismatch", "basis": "The synthetic funder ID differs.",
                 "evidence_reference": "Synthetic grant metadata", "manuscript_location": "Funding declaration"}
        record["additional_integrity_checks"] = [check]
        self.assertEqual(self.evaluate("responsibility", record)["status"], "unresolved")
        check["reviewed_version_id"] = "draft-v2"
        self.assertEqual(self.evaluate("responsibility", record)["status"], "needs_action")
        check["status"] = "checked"
        self.assertEqual(self.evaluate("responsibility", record)["status"], "recorded")
