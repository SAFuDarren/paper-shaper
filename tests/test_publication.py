"""Synthetic CLI tests for role-specific review and publication decisions."""
from copy import deepcopy
from datetime import date, timedelta
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from framework_cli_fixture import CLI, run_framework

PAPER = r"\documentclass{article}\begin{document}\section{Results}A bounded result.\end{document}"
TODAY = date.today().isoformat()
POLICY = {"url": "https://example.org/policy", "rule": "Synthetic scoped authorization.", "checked_on": TODAY}


class PublicationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="review fixture ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def cli(self, *args, code=0, process=False):
        if process:
            result = subprocess.run([sys.executable, "-B", str(CLI), *map(str, args)],
                                    capture_output=True, encoding="utf-8", cwd=self.root, timeout=30)
        else:
            result = run_framework(*args, cwd=self.root)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return json.loads(result.stderr if code == 2 else result.stdout)

    def record(self, task):
        return self.cli("publication", "--task", task)["template"]

    def evaluate(self, task, data, *extra, code=0):
        return self.cli("publication", "--task", task, "--record", self.write(data), *extra, code=code)

    def write(self, data):
        path = self.root / "decisions.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    @staticmethod
    def attest(data):
        for item in data["checks"].values():
            item.update(status="yes", basis="Synthetic corroborating metadata.")

    def test_plan_routes_author_and_invited_review_before_discovery(self):
        for goal in ("期刊邀请我评审一篇文章", "我刚收到审稿邀请", "I have a review invitation.",
                     "期刊请我当审稿人，帮我看看能不能接", "我是期刊的审稿人，要给这篇未公开的稿子提意见",
                     "I was invited to review it for a journal",
                     "期刊邀请我担任审稿人，但和我的论文有重叠，应该接吗？",
                     "I was invited to review a paper that overlaps with my paper",
                     "我收到审稿邀请，跟我的论文有重合。",
                     "I received a review invitation and it overlaps with my paper.",
                     "期刊刚找我审稿，能接吗？",
                     "我刚接到一个外审邀请，帮我确认一下。",
                     "编辑让我评一下这篇稿，看看能不能接。",
                     "I have been asked to referee a submitted paper."):
            with self.subTest(goal=goal):
                result = self.cli("plan-task", "--task", "review", "--goal", goal,
                                  "--conventions", "absent.json", "--discover-skills",
                                  "--project-root", "absent")
                self.assertEqual(result["task"], "review-intake")
                self.assertNotIn("recommended_capabilities", result)
        for goal in ("我的论文收到外审意见，帮我看看。", "我的稿子想请你模拟外审",
                     "My manuscript has received reviewer comments. Could you review our response?",
                     "期刊邀请我的同事审我的论文。先帮我自己过一遍。",
                     "My journal invited another expert to review my manuscript. Please help me read my draft."):
            result = self.cli("plan-task", "--task", "review", "--goal", goal, "--compact")
            self.assertIn("review_steps", result)
            self.assertNotIn("publication", result)


    def test_clear_invitation_precedes_uncertain_role_but_own_draft_remains_self_review(self):
        given = self.cli("plan-task", "--task", "review", "--review-role", "author", "--compact", "--goal",
                         "The editor has asked me to referee another team's submitted paper.")
        self.assertEqual(given["task"], "review-intake")
        own = self.cli("plan-task", "--task", "review", "--compact", "--goal",
                       "The editor asked me to review my own draft before resubmission.")
        self.assertIn("review_steps", own)

    def test_invited_audit_fails_closed_before_bundle_access(self):
        cli = partial(self.cli, process=True)
        bundle = self.root / "nonexistent"
        flags = ["audit", bundle, "--existing", "--review", "--entry", "main.tex",
                 "--review-role", "invited", "--compact"]
        missing = cli(*flags, "--render-md", code=1)
        self.assertEqual(missing["manuscript_access"], "blocked")
        record = cli("publication", "--task", "review-intake")["template"]
        record.update(scope={"invitation_id": "synthetic", "venue": "Mock venue", "track": "Methods",
                             "bundle": str(bundle), "entry": "main.tex", "mode": "local_agent"},
                      policy=POLICY)
        self.attest(record)
        checks = record["checks"]
        checks["agent_use_authorized"]["status"] = "no"
        blocked = cli(*flags, "--review-intake", self.write(record), code=1)
        self.assertIn("agent_use_authorized", blocked["needs_action"])
        checks["agent_use_authorized"]["status"] = "yes"
        checks["co_review_authorized"]["status"] = "unknown"
        blocked = cli(*flags, "--review-intake", self.write(record), code=1)
        self.assertIn("co_review_authorized", blocked["unresolved"])
        checks["co_review_authorized"]["status"] = "not_applicable"
        record["policy"] = dict(POLICY, valid_until=(date.today() - timedelta(days=1)).isoformat())
        blocked = cli(*flags, "--review-intake", self.write(record), code=1)
        self.assertIn("current_review_policy", blocked["unresolved"])
        record["policy"] = POLICY
        bundle.mkdir()
        (bundle / "main.tex").write_text(PAPER, encoding="utf-8")
        record["scope"]["entry"] = "another.tex"
        blocked = cli(*flags, "--review-intake", self.write(record), code=1)
        self.assertIn("scope.entry_mismatch", blocked["needs_action"])
        record["scope"]["entry"] = "main.tex"
        checks["co_review_authorized"]["status"] = "yes"
        allowed = cli(*flags, "--review-intake", self.write(record))
        self.assertTrue(allowed["review_intake"]["local_review_permitted_as_recorded"])
        self.assertFalse(allowed["review_intake"]["external_tool_permission"])
        author = cli("audit", bundle, "--existing", "--review", "--entry", "main.tex", "--compact")
        self.assertNotIn("review_intake", author)
        self.assertEqual(allowed["review_brief"], author["review_brief"])

    def submission(self):
        spec = self.record("submission")
        self.attest(spec)
        profile = spec["venue_evidence"]["profiles"][0]
        scope = {"venue": "Test Journal", "year": "2026", "track": "Methods", "submission_type": "article"}
        profile.update(id="target", scope=scope)
        for source in profile["sources"]:
            source.update(scope=scope, status="current", url="https://example.org/venue",
                          checked_on=TODAY, applicability="Synthetic criteria for the exact track.")
        spec["venue_evidence"]["as_of"] = TODAY
        spec["method_first_required"] = False
        spec["manuscripts"] = [
            {"id": "method", "work_id": "method", "status": "preprint", "validation": "confirmed"},
            {"id": "finding", "work_id": "finding", "status": "under_review", "venue_profile_id": "target",
             "method_dependency": "method"},
            {"id": "mirror", "work_id": "finding", "status": "pre_inquiry", "venue_profile_id": "target"},
        ]
        return spec

    def test_submission_preprint_inquiry_overlap_and_matching_venue(self):
        spec = self.submission()
        self.assertEqual(self.evaluate("submission", spec)["status"], "recorded")
        spec["manuscripts"][2]["status"] = "planned"
        proposed = self.evaluate("submission", spec)
        self.assertEqual(proposed["status"], "unresolved")
        self.assertFalse(proposed["related_active_submissions"][0]["both_under_review"])
        spec["manuscripts"][2]["status"] = "under_review"
        conflict = self.evaluate("submission", spec)
        self.assertEqual(conflict["status"], "needs_action")
        self.assertTrue(conflict["related_active_submissions"][0]["same_work"])
        spec["exceptions"] = [{"id": "approval", "manuscripts": ["finding", "mirror"],
                               "authorization": "Synthetic written authorization from the editors.", "policy": POLICY}]
        self.assertEqual(self.evaluate("submission", spec)["status"], "recorded")
        spec["manuscripts"][2]["venue_profile_id"] = "unrelated"
        self.assertIn("mirror: target venue evidence", self.evaluate("submission", spec)["unresolved"])
        spec["manuscripts"][2]["venue_profile_id"] = "target"
        spec["method_first_required"] = True
        self.assertIn("finding: cited method still unpublished", self.evaluate("submission", spec)["needs_action"])
        for goal in ("我想同时投两本期刊", "I want to submit the same study to two journals at once"):
            plan = self.cli("plan-task", "--task", "venue", "--goal", goal, "--compact")
            self.assertEqual(plan["publication"]["task"], "submission")
            self.assertIn("venue_evidence", plan)


    def test_submission_method_policies_follow_the_exact_target(self):
        spec = self.submission()
        second = deepcopy(spec["venue_evidence"]["profiles"][0])
        second["id"] = "alternative"
        second["scope"]["venue"] = "Second Journal"
        spec["venue_evidence"]["profiles"].append(second)
        spec["checks"]["method_publication_policy"]["basis"] = "The two venues have different rules."
        discovery = spec["manuscripts"][1]
        mirror = spec["manuscripts"][2]
        mirror.update(status="planned", venue_profile_id="alternative", method_dependency="method")
        discovery["status"] = "planned"

        res = self.evaluate("submission", spec)
        self.assertEqual(res["status"], "unresolved")
        self.assertIn("finding: venue method publication rule", res["unresolved"])
        self.assertIn("mirror: venue method publication rule", res["unresolved"])
        self.assertIn("overlapping planned submissions: finding, mirror", res["unresolved"])
        self.assertTrue(res["related_active_submissions"][0]["both_planned"])
        self.assertFalse(res["related_active_submissions"][0]["both_under_review"])

        mirror["work_id"] = "different-work"
        spec["method_publication_rules"] = {
            "target": {"required": True, "source_id": "official", "basis": "Synthetic publication-first rule."},
            "alternative": {"required": False, "source_id": "official", "basis": "Synthetic preprint exception."},
        }
        res = self.evaluate("submission", spec)
        self.assertIn("finding: cited method still unpublished", res["needs_action"])
        self.assertNotIn("mirror: cited method still unpublished", res["needs_action"])
        spec["method_publication_rules"]["target"]["source_id"] = "exemplar"
        res = self.evaluate("submission", spec, code=2)
        self.assertIn("requires an official source", res["error"])
        spec["method_publication_rules"]["target"].update(source_id="official", required=False)
        discovery["shared_material"] = mirror["shared_material"] = ["common input measurements"]
        res = self.evaluate("submission", spec)
        self.assertEqual(res["status"], "unresolved")
        self.assertFalse(res["related_active_submissions"][0]["same_work"])
        self.assertIn("overlapping planned submissions: finding, mirror", res["unresolved"])
        for source in second["sources"]:
            if source["kind"] == "official":
                source["status"] = "unavailable"
        res = self.evaluate("submission", spec)
        self.assertIn("mirror: venue method publication rule", res["unresolved"])

    def test_approval_and_redaction_apply_to_the_exact_version(self):
        spec = self.record("responsibility")
        for key in ("review_scope", "authorship_review", "claim_provenance", "reuse_review",
                    "reuse_scope", "tool_uses", "tool_inventory"):
            del spec[key]  # Legacy record with the original author approval fields.
        self.attest(spec)
        spec["version_id"] = "draft-v2"
        spec["authors"] = [{"id": "contributor", "roles": ["Analysis", "Writing"],
                            "accountability": "Analysis", "approved_version_id": "draft-v1"}]
        self.assertIn("contributor: version approval", self.evaluate("responsibility", spec)["unresolved"])
        spec["authors"][0]["approved_version_id"] = "draft-v2"
        ready = self.evaluate("responsibility", spec, "--version-id", "draft-v2")
        self.assertEqual(ready["status"], "recorded")
        self.assertFalse(ready["structured_record"])
        self.assertEqual(ready["authorship_evidence"]["status"], "not_checked")
        self.assertIn("different version", self.evaluate("responsibility", spec, "--version-id",
                                                         "draft-v3", code=2)["error"])
        reply = self.record("public-reply")
        self.attest(reply)
        reply["version_id"] = "response-v1"
        reply["checks"]["public_redaction"]["status"] = "no"
        self.assertIn("public_redaction", self.evaluate("public-reply", reply)["needs_action"])
        self.assertIn("reply_evidence_mode", self.evaluate("public-reply", reply)["unresolved"])
        for goal in ("这次公开回信，帮我逐条核对。", "这些意见会公开，帮我审核回复信"):
            plan = self.cli("plan-task", "--task", "rebuttal", "--goal", goal)
            self.assertEqual(plan["publication"]["task"], "public-reply")
            self.assertIn("rebuttal_steps", plan)

    def test_public_reply_requires_a_current_rebuttal_report_or_manual_mapping(self):
        spec = self.record("public-reply")
        self.attest(spec)
        spec.update(version_id="response-v1", review_mode="audit_rebuttal")
        self.assertIn("current_rebuttal_report_and_target", self.evaluate("public-reply", spec)["unresolved"])

        for name, content in [("a.tex", "Old"), ("b.tex", "New"), ("review.txt", "Editor: Scope?")]:
            (self.root / name).write_text(content, encoding="utf-8")
        template = self.cli("template", self.root, "--role", "rebuttal_existing",
                            "--before", "a.tex", "--after", "b.tex", "--requests", "review.txt")
        row = {"id": "reply", "request_ids": ["L1"], "comment": "Editor: Scope?",
               "kind": "explanation", "response": "The bounds hold only at fixed scale."}
        template["comments"] = [row]
        local_spec = self.root / "rebuttal.json"
        report_path = self.root / "rebuttal-report.json"
        digest = sha256((self.root / "b.tex").read_bytes()).hexdigest()
        compare = ["--rebuttal-report", report_path, "--target-sha256", digest]

        def redo():
            local_spec.write_text(json.dumps(template), encoding="utf-8")
            report = self.cli("audit-rebuttal", self.root, "--existing", "--spec", local_spec)
            report_path.write_text(json.dumps(report), encoding="utf-8")
            return report

        report = redo()
        first = self.evaluate("public-reply", spec, *compare)
        self.assertIn("rebuttal_items_open", first["unresolved"])
        self.assertIn("rebuttal_report_changed", first["needs_action"])
        self.assertNotIn("The bounds hold only at fixed scale.", json.dumps(first))
        row["author_decision"] = {"decision": "resolved", "quote": "Approved synthetic reply.",
                                  "message_ref": "test only", "review_sha256": report["comments"][0]["review_sha256"]}
        redo()
        checked = self.evaluate("public-reply", spec, *compare)
        spec["rebuttal_audit_sha256"] = checked["reply_evidence"]["rebuttal_audit_sha256"]
        self.assertEqual(self.evaluate("public-reply", spec, *compare)["status"], "recorded")
        old_report = redo()
        del old_report["coverage"]["request_fidelity"]
        report_path.write_text(json.dumps(old_report), encoding="utf-8")
        previous_schema = self.evaluate("public-reply", spec, *compare)
        self.assertIn("rebuttal_original_wording", previous_schema["unresolved"])
        redo()
        row["comment"] = "Editor: What was the weather?"
        redo()
        self.assertIn("rebuttal_original_wording", self.evaluate("public-reply", spec, *compare)["unresolved"])
        row["comment"] = "Editor: Scope?"
        redo()
        stale = self.evaluate("public-reply", spec, "--rebuttal-report", report_path, "--target-sha256", "0" * 64)
        self.assertIn("revised_manuscript_changed", stale["needs_action"])
        spec.update(review_mode="manual", manual_review={"version_id": "response-v1", "original_ref": "editor note",
                    "requests": [{"id": "scope", "request_location": "p1", "reply_location": "p2",
                                  "basis": "Synthetic cross-check of the revised calculation.", "status": "checked"}]})
        self.assertEqual(self.evaluate("public-reply", spec)["status"], "recorded")
        spec["manual_review"]["version_id"] = "response-v0"
        self.assertIn("current_original_request_mapping", self.evaluate("public-reply", spec)["unresolved"])


    def test_accepted_method_stage_and_distribution_specific_records(self):
        spec = self.submission()
        method = spec["manuscripts"][0]
        method.update(version_id="method-v2", status="accepted")
        spec["method_publication_rules"] = {
            "target": {"minimum_status": "accepted", "source_id": "official",
                       "basis": "The synthetic policy allows formal acceptance."}}
        prepared = self.evaluate("submission", spec)
        self.assertIn("finding: verify method manuscript stage and version", prepared["unresolved"])
        method["status_evidence"] = {"version_id": "method-v2", "reference": "Synthetic acceptance notice"}
        self.assertEqual(self.evaluate("submission", spec)["status"], "recorded")
        method["status"] = "preprint"
        self.assertIn("finding: cited method lacks formal acceptance",
                      self.evaluate("submission", spec)["needs_action"])
        method["status"] = "accepted"
        spec["distribution_review"] = [
            {"id": "short-inquiry", "manuscript_id": "mirror", "action": "pre_inquiry", "source_id": "official",
             "status": "allowed", "basis": "Synthetic inquiry policy.", "scope": "Abstract and summary question.",
             "parallel_intended": True, "parallel_allowed": None, "preprint_disclosure_required": True}]
        spec["related_reviews"] = [
            {"id": "method-disclosure", "target": "finding", "related": "method", "source_id": "official",
             "basis": "Synthetic related manuscript policy.", "attach_required": True,
             "attachment_version_id": "method-v1", "disclosure_location": "Cover letter paragraph 3.",
             "method_novelty": {"recommendation": "add_evidence", "exposed_method_details": "The selection rule.",
                                "remaining_contribution": "Performance under load.", "evidence_reference": "Figure 2."}}]
        review = self.evaluate("submission", spec)
        self.assertIn("short-inquiry: parallel pre-inquiry", review["unresolved"])
        self.assertIn("short-inquiry: locate preprint disclosure in the proposed document", review["unresolved"])
        self.assertIn("method-disclosure: identify the exact related draft to disclose", review["unresolved"])
        spec["distribution_review"][0].update(parallel_allowed=True, disclosure_location="Inquiry note section 1")
        spec["related_reviews"][0]["attachment_version_id"] = "method-v2"
        review = self.evaluate("submission", spec)
        self.assertEqual(review["status"], "recorded")
        self.assertEqual(review["related_reviews"][0]["novelty_recommendation"], "add_evidence")

    def test_plan_task_selects_context_and_preserves_ordinary_work(self):
        for task, text, expected in (
            ("venue", "考虑预咨询和先放预印本", "submission"),
            ("venue", "Could we send a presubmission inquiry first?", "submission"),
            ("writing", "谁应该署名，怎样确定共同一作？", "responsibility"),
            ("writing", "用了 AI，怎么披露？", "responsibility"),
            ("writing", "How should I disclose the use of a generative model?", "responsibility"),
            ("rebuttal", "回复信也会公开，按要求核一下。", "public-reply"),
            ("rebuttal", "Our rebuttal will be made public.", "public-reply"),
            ("rebuttal", "把回复写清楚，我们的数据已经公开。", "rebuttal"),
            ("review", "发表后发现数字错了，要怎么做？", "correction"),
            ("review", "I found an error in my published paper.", "correction"),
            ("review", "帮我参考已经发表的文章把自己的初稿错误更正一下。", "review"),
            ("review", "编辑部发来一篇稿子，想让我做审稿人，我可以接吗？", "review-intake"),
            ("review", "我收到审稿邀请，能接吗？", "review-intake"),
            ("review", "我刚收到审稿邀请，能不能接？", "review-intake"),
            ("venue", "方法稿和发现稿准备并行投稿，怎么安排？", "submission"),
            ("venue", "方法稿和发现稿该先投哪篇，能一起投吗？", "submission"),
            ("venue", "方法稿和发现稿哪一篇应该先发？", "submission"),
            ("venue", "一个工作写了方法和应用两篇稿件，能不能同时送审？", "submission"),
            ("venue", "Which should we submit first, the methods paper or its companion discovery paper?", "submission"),
            ("venue", "关联稿并行投稿，如何安排？", "submission"),
            ("writing", "作者贡献声明要怎么写？", "responsibility"),
            ("writing", "这篇文章作者顺序怎么排，谁应该署名？", "responsibility"),
            ("writing", "这篇论文里用了 AI，怎么披露？", "responsibility"),
            ("rebuttal", "回复信会公开，能直接用论文里的图吗？", "public-reply"),
            ("rebuttal", "这家期刊会把回信发出来，我能直接用别人论文里的图吗？", "public-reply"),
            ("rebuttal", "评审结束后期刊将公开我们的答复，帮我检查一下。", "public-reply"),
            ("review", "已经发表，发现关键结果需要纠正。", "correction"),
            ("review", "论文发表后发现有个数字错了，怎么更正？", "correction"),
            ("review", "已经刊出的文章有个表的数值错了，怎么勘误？", "correction"),
            ("review", "这篇论文已经发表，发现数据有误，怎么更正？", "correction"),
            ("venue", "参考方法稿的引用定位，帮我给这个初稿挑三本刊。", "venue"),
            ("writing", "帮我写这篇关于生成式模型的论文摘要。", "writing"),
        ):
            with self.subTest(text=text):
                plan = self.cli("plan-task", "--task", task, "--goal", text, "--compact")
                self.assertEqual(plan.get("publication", plan)["task"], expected)


    def test_responsibility_rejects_models_and_checks_each_contributor_at_the_reviewed_version(self):
        spec = self.record("responsibility")
        self.attest(spec)
        spec.update(version_id="draft-v3", review_scope="authorship")
        eligibility = {name: {"status": "yes", "basis": "Synthetic review by the authors.",
                             "evidence_reference": "Approval and contribution log."}
                       for name in ("contribution", "writing", "approval", "accountability")}
        spec["authors"] = [
            {"id": "first", "entity_type": "human", "roles": ["Analysis"], "accountability": "Analysis",
             "approved_version_id": "draft-v3", "eligibility": deepcopy(eligibility)},
            {"id": "second", "entity_type": "human", "roles": ["Writing"], "accountability": "Methods",
             "approved_version_id": "draft-v3", "eligibility": deepcopy(eligibility)},
        ]
        spec["authorship_review"] = {
            "criteria": list(eligibility), "policy": POLICY,
            "contributors": [{"id": i, "disposition": "author", "basis": "Synthetic contributor decision.",
                              "evidence_reference": "Contribution log."} for i in ("first", "second")],
            "ordering": {"basis": "Synthetic equal lead roles.", "decided_on": TODAY,
                         "shared_first_author_ids": ["first", "second"]},
        }
        ready = self.evaluate("responsibility", spec)
        self.assertEqual(ready["status"], "recorded")
        self.assertEqual(ready["authorship_evidence"]["shared_first_author_ids"], ["first", "second"])
        spec["authors"][1]["eligibility"]["writing"]["evidence_reference"] = ""
        self.assertIn("second: support authorship criterion writing", self.evaluate("responsibility", spec)["unresolved"])
        spec["authorship_review"]["contributors"].append(
            {"id": "omitted", "disposition": "author", "basis": "Synthetic eligibility decision.",
             "evidence_reference": "Project log."})
        spec["authors"].append({"id": "synthetic-model", "entity_type": "model", "name": "Synthetic LLM",
                                "roles": ["Writing"], "accountability": "Draft", "approved_version_id": "draft-v3"})
        gaps = self.evaluate("responsibility", spec)
        self.assertIn("omitted: qualifying contributor omitted from authors", gaps["needs_action"])
        self.assertIn("synthetic-model: generative models and tools are not authors", gaps["needs_action"])
        spec["authors"][-1].pop("entity_type")
        unclear = self.evaluate("responsibility", spec)
        self.assertIn("synthetic-model: verify the accountable author type", unclear["unresolved"])
        self.assertNotIn("synthetic-model: generative models and tools are not authors", unclear["needs_action"])
        spec["authors"][-1]["entity_type"] = "human"
        unclear = self.evaluate("responsibility", spec)
        self.assertIn("synthetic-model: verify the accountable author type", unclear["unresolved"])
        spec["authors"][-1].update(identity_basis="Ambiguous team alias, mapped to a human in the approval log.",
                                  identity_reference="Synthetic staff and authorship register.")
        clarified = self.evaluate("responsibility", spec)
        self.assertNotIn("synthetic-model: verify the accountable author type", clarified["unresolved"])
        self.assertIn("synthetic-model: reconcile author with contributor inventory", clarified["unresolved"])

    def test_responsibility_tracks_workflow_evidence_and_disclosure_items(self):
        spec = self.record("responsibility")
        self.attest(spec)
        spec.update(version_id="draft-v3",
                    authors=[{"id": "author", "roles": ["Analysis"], "accountability": "Analysis",
                              "approved_version_id": "draft-v3"}],
                    tool_uses=[{"id": "tool", "purpose": "Style edits", "tool_version": "Synthetic 1",
                                "input_permission": "allowed", "input_scope": "Approved synthetic text.",
                                "permission_reference": "Team authorization.", "handling_limits": "Local only.",
                                "policy": POLICY, "disclosure_required": True, "disclosure_location": None,
                                "output_checks": {"facts": {"status": "verified", "basis": "Compared values.",
                                                            "evidence_reference": "Verification sheet."}}}],
                    claim_provenance=[{"id": "result", "reviewed_version_id": "draft-v2",
                                       "original_reference": "Raw sample record", "analysis_reference": "Analysis step",
                                       "manuscript_location": "Table 2", "exclusion_basis": "No exclusions",
                                       "adverse_result_basis": "Negative subset retained"}],
                    reuse_review=[{"id": "text", "reviewed_version_id": "draft-v3", "prior_location": "Report section 2",
                                   "current_location": "Draft section 1", "similarity": "close_rephrasing",
                                   "comparison_basis": "Same sentences with local synonym substitutions."}])
        empty = self.record("responsibility")
        empty["version_id"] = "draft-v3"
        self.attest(empty)
        empty["authors"] = spec["authors"]
        missing = self.evaluate("responsibility", empty)
        self.assertEqual(missing["status"], "unresolved")
        self.assertIn("record individual authorship review against the applicable policy", missing["unresolved"])
        self.assertIn("document applicable tool uses or the basis for none", missing["unresolved"])
        self.assertIn("record evidence trace for the principal reported claim", missing["unresolved"])

        spec["tool_inventory"] = {"status": "listed", "basis": "One tool used as declared.",
                                  "evidence_reference": "Synthetic project log."}
        out = self.evaluate("responsibility", spec)
        self.assertIn("tool: record whether and where disclosure belongs", out["unresolved"])
        self.assertIn("tool: citations check", out["unresolved"])
        self.assertIn("result: trace reported result through original and processed evidence", out["unresolved"])
        self.assertIn("text: rewrite patchworked text and cite its source", out["needs_action"])
        self.assertEqual(out["authorship_evidence"]["status"], "not_checked")
        spec["tool_uses"][0].update(disclosure_location="Acknowledgments")
        spec["tool_uses"][0]["output_checks"]["citations"] = {"status": "not_applicable",
                                                             "basis": "No citations in edited fragments."}
        spec["claim_provenance"][0]["reviewed_version_id"] = "draft-v3"
        spec["reuse_review"][0].update(similarity="verbatim", section="results", methods_exception=True,
                                      attribution_location="Draft citation 2", permission_basis="Synthetic permission.",
                                      policy=POLICY)
        self.assertIn("text: methods exception outside the methods section",
                      self.evaluate("responsibility", spec)["needs_action"])
        spec["reuse_review"][0]["section"] = "methods"
        repaired = self.evaluate("responsibility", spec)
        self.assertEqual(repaired["needs_action"], [])
        self.assertEqual(repaired["unresolved"], ["record individual authorship review against the applicable policy"])
        spec["review_scope"] = "disclosure"
        spec["authors"] = []
        limited = self.evaluate("responsibility", spec)
        self.assertEqual(limited["status"], "recorded")
        self.assertEqual(limited["review_scope"], "disclosure")
        self.assertNotIn("authorship_evidence", limited)

    def test_correction_traces_version_specific_impact_and_uncertainty(self):
        spec = self.record("correction")
        spec.update(version_id="published-v1",
                    items=[{"id": "A", "location": "Table 1"},
                           {"id": "B", "location": "Conclusion", "depends_on": ["A"], "central": True},
                           {"id": "C", "location": "Figure 1", "version_id": "supplement-v3", "depends_on": ["B"]},
                           {"id": "D", "location": "Appendix table"},
                           {"id": "E", "location": "Section 4"}],
                    errors=[{"id": "e1", "item": "A", "status": "confirmed", "evidence": "Synthetic sign reversal"},
                            {"id": "e2", "item": "E", "status": "suspected", "evidence": "Pending synthetic replay"}])
        assessment = self.evaluate("correction", spec, "--version-id", "published-v1")
        self.assertEqual(assessment["action"], "seek_editorial_decision_on_reliability")
        self.assertEqual(assessment["recheck_dependents"], ["B", "C"])
        self.assertEqual(assessment["suspected_or_dependent"], ["E"])
        self.assertEqual(assessment["no_recorded_dependency"], ["D"])
        self.assertFalse(assessment["executed"])
        self.assertEqual(assessment["send_status"], "requires_authorization")
        note = assessment["draft_note"]
        for term in ("public version published-v1", "Confirmed issue at Table 1", "Synthetic sign reversal",
                     "Suspected issue at Section 4", "Figure 1 (version supplement-v3)",
                     "Recheck these dependent or explicitly pending locations", "whether the reported issue changes the main conclusion"):
            self.assertIn(term, note)
        self.assertNotIn("Confirmed issue at Conclusion", note)
        self.assertNotIn("D", assessment["affected_locations"])
        self.assertNotIn("Proposed change", note)
        typo = deepcopy(spec)
        typo["errors"] = [dict(typo["errors"][0], severity="typographic", impact_basis="Label spelling only.")]
        self.assertEqual(self.evaluate("correction", typo)["action"], "prepare_typographic_correction")
        uncertain = deepcopy(spec)
        uncertain["errors"][0]["status"] = "suspected"
        self.assertEqual(self.evaluate("correction", uncertain)["action"], "investigate")

        scope = deepcopy(spec)
        scope["impact_review"] = [
            {"id": "B", "status": "still_supported", "version_id": "published-v1", "considered_errors": ["e1"],
             "basis": "The corrected interval still excludes zero.", "evidence_reference": "Independent replay Table 2"},
            {"id": "C", "status": "still_supported", "version_id": "stale-v1", "considered_errors": ["e1"],
             "basis": "Unverified old figure.", "evidence_reference": "Old review"},
        ]
        out = self.evaluate("correction", scope)
        self.assertEqual(list(out["verified_still_supported"]), ["B"])
        self.assertIn("C", out["items_needing_recheck"])
        self.assertNotIn("B", out["items_needing_recheck"])
        self.assertNotIn("D", out["verified_still_supported"])
        self.assertIn("D", out["no_recorded_dependency"])
        self.assertIn("Independent replay Table 2", out["draft_note"])
        self.assertIn("validity was not rechecked", out["draft_note"])
        scope["impact_review"].append({**scope["impact_review"][0], "id": "A"})
        self.assertIn("confirmed error cannot", self.evaluate("correction", scope, code=2)["error"])
        plan = self.cli("plan-task", "--task", "review", "--goal", "这篇文章已经发表，数据分析有误，怎么更正？")
        self.assertEqual(plan["task"], "correction")
        outreach = self.record("outreach")
        self.attest(outreach)
        outreach["version_id"] = "published-v1"
        outreach["checks"]["version_public"]["status"] = "unknown"
        self.assertIn("version_public", self.evaluate("outreach", outreach)["unresolved"])
        plan = self.cli("plan-task", "--task", "writing", "--goal", "我想把刚发表的结果写个解读帖")
        self.assertEqual(plan["task"], "outreach")
