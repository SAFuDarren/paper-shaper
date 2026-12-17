"""Layer and revision-pass checklists inside packets (#95)."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "scripts"))
sys.path.insert(0, str(TESTS))
import craft_checklists as cc  # noqa: E402
import revise_draft  # noqa: E402
import venue_conventions as vc  # noqa: E402
from workflow_fixtures import WorkflowFixtures  # noqa: E402


class GenerationTest(unittest.TestCase):
    def test_every_configured_principle_yields_imperative_lines_within_the_cap(self):
        config = cc.load_config()
        blocks = cc.principles()
        specs = list(config["stages"].values()) + list(config["passes"].values())
        for spec in specs:
            for pid in spec["principles"]:
                lines = cc.rule_lines(pid, blocks)
                self.assertTrue(lines, pid)
                for line in lines:
                    self.assertIn("：", line, pid)
                    self.assertLessEqual(len(line), cc.MAX_LINE, line)
                    self.assertNotIn("{", line, line)
        for stage in config["stages"]:
            self.assertLessEqual(len(cc.for_stage(stage)["items"]), config["cap"], stage)
        for name, view in cc.for_passes().items():
            self.assertLessEqual(len(view["items"]), config["cap"], name)

    def test_editorial_conditions_survive_compact_and_staged_guidance(self):
        blocks = cc.principles()
        checks = cc.planning_tasks.editorial_checks(
            cc.ROOT / "references", "review", ["benchmark"], compact=True
        )
        self.assertIn("另换一组输入试用", checks["reuse"])
        self.assertIn("预设、探索和事后调整", checks["selection"])
        for key, body in blocks.items():
            if not key.startswith("edit-"):
                continue
            for _, instruction in cc.planning_tasks.NUMBERED_RULE.findall(body):
                self.assertTrue(any(instruction in rule for rule in cc.rule_lines(key, blocks)), key)
        stage = cc.for_stage("R08")
        self.assertIn("references/editorial-practice.md", stage["more"])
        result = {}
        cc.reserve(result, stage)
        self.assertIn("references/editorial-practice.md", result["craft_checklist"]["more"])

    def test_unknown_or_ruleless_principles_fail_loudly(self):
        with self.assertRaisesRegex(ValueError, "unknown principle"):
            cc.rule_lines("no-such-principle")
        with self.assertRaisesRegex(ValueError, "no numbered rule"):
            cc.rule_lines("plain", {"plain": "Prose without a bold rule."})

    def test_every_principle_of_a_layer_is_represented(self):
        view = cc.for_stage("R07")
        blocks = cc.principles()
        for pid in view["principles"]:
            first = cc.rule_lines(pid, blocks)[0]
            self.assertIn(first, view["items"], pid)

    def test_checklists_show_the_resolved_convention_values(self):
        record = {"version": "1", "conventions": {
            "future_work": {"value": "list", "basis": "exemplars"},
            "paragraph_lines": {"value": "long", "basis": "exemplars"}}}
        values = vc.resolve(record)
        r04 = cc.for_stage("R04", values)["items"][0]
        self.assertIn("list", r04)
        passes = cc.for_passes(values)
        self.assertIn("段落目标 14 行", passes["paragraphs"]["items"][0])
        self.assertTrue(any("记号启发式：表达式出现 3 次" in line for line in passes["sentences"]["items"]))

    def test_revise_draft_carries_a_checklist_per_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.tex").write_text("\\documentclass{article}\n\\begin{document}\n\\section{Results}\n"
                                           "Synthetic result paragraph.\n\\end{document}\n", encoding="utf-8")
            report = revise_draft.run_revise_draft(root, "main.tex")
        self.assertEqual(set(report["pass_checklists"]), {"skeleton", "displays", "paragraphs", "sentences"})
        skeleton = report["pass_checklists"]["skeleton"]
        self.assertTrue(any("必需" in line for line in skeleton["items"]))
        self.assertTrue(any("复述不出主张" in line for line in skeleton["items"]))
        self.assertTrue(any("读者对主题提不起兴趣" in line for line in skeleton["items"]))
        self.assertEqual(len(cc.rule_lines("edit-reader-repair")), 9)
        self.assertIn("references/editorial-practice.md", skeleton["more"])

    def test_carrier_principles_keep_figure_table_prose_and_schematic_intact(self):
        blocks = cc.principles()
        carrier_lines = cc.rule_lines("craft-carrier", blocks)
        self.assertEqual(len(carrier_lines), 7)
        for item in carrier_lines:
            self.assertLessEqual(len(item), cc.MAX_LINE, item)
            self.assertFalse(item.endswith("…"), item)
        joined = "\n".join(carrier_lines)
        for marker in ("连贯文字", "数据图", "示意图", "表格", "展示公式", "唯一主载体", "一票否决"):
            self.assertIn(marker, joined)
        l1_carrier = next(line for line in cc.rule_lines("craft-l1", blocks) if "主载体" in line)
        for token in ("用图", "用表", "用正文"):
            self.assertIn(token, l1_carrier)
        self.assertFalse(l1_carrier.endswith("…"), l1_carrier)

    def test_no_configured_stage_or_pass_checklist_line_is_truncated(self):
        config = cc.load_config()
        for stage in config["stages"]:
            view = cc.for_stage(stage)
            for item in view["items"]:
                self.assertFalse(item.endswith("…"), f"{stage} truncated: {item}")
        for name, view in cc.for_passes().items():
            for item in view["items"]:
                self.assertFalse(item.endswith("…"), f"pass:{name} truncated: {item}")
        r05_text = "\n".join(cc.for_stage("R05")["items"])
        for marker in ("连贯文字", "数据图", "示意图", "表格"):
            self.assertIn(marker, r05_text)


class PacketChecklistTest(WorkflowFixtures, unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.work = self.root / "paper"

    def to_r04_packet(self, *flags):
        self.cli("init", "--project-root", str(self.root), "--cadence", "strict", *flags)
        for _ in range(3):
            self.deliver()
            self.approve()
        self.cli("start")
        return self.cli("packet")

    def test_new_contract_packets_carry_the_layer_checklist_within_budget(self):
        packet = self.to_r04_packet()
        block = packet["craft_checklist"]
        self.assertTrue(block["items"][0].startswith("本稿惯例"))
        self.assertIn("craft-l0", block["principles"])
        self.assertLessEqual(packet["chars"], packet["budget_chars"])

    def test_legacy_packets_are_unchanged(self):
        packet = self.to_r04_packet("--legacy-v1")
        self.assertNotIn("craft_checklist", packet)


if __name__ == "__main__":
    unittest.main()
