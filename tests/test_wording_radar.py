"""Verify the tone and wording radar: families, placement, severity gating, residual reasons and the guard (#92)."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import selfcheck
import wording_lint as wl
import wording_radar as wr

FAMILIES = ("grand_opening", "apology", "self_exposure", "puffery", "empty_frame", "suitcase_term", "number_phrasing")
BLOCKING = {"grand_opening", "apology", "self_exposure", "puffery", "empty_frame"}

EN_FLAWED = {
    "grand_opening": "With the rapid development of graph learning, caching matters.",
    "apology": "Admittedly, this is only a toy task.",
    "self_exposure": "We have not yet validated the cache at scale.",
    "puffery": "Clearly, the bounded cache wins.",
    "empty_frame": "It can be seen that tail latency drops.",
    "suitcase_term": "The cache improves interpretability of the index.",
    "number_phrasing": "The cache uses 3 times fewer bytes.",
}
ZH_FLAWED = {
    "grand_opening": "随着大语言模型的飞速发展，缓存愈发重要。",
    "apology": "诚然，这只是一个简化的任务。",
    "self_exposure": "需要指出的是，本文尚未在大规模集群上验证。",
    "puffery": "显然，有界缓存更快。",
    "empty_frame": "由此可见，尾部延迟下降。",
    "suitcase_term": "该缓存提升了索引的可解释性。",
    "number_phrasing": "缓存的内存占用减少了3倍。",
}
EN_CLEAN = ("Bounded caching keeps tail latency under 12 ms on three standard benchmarks. "
            "A fixed 64 MB budget isolates eviction cost from memory growth. "
            "The single-node probe removes network jitter, so the remaining variance comes from eviction alone.")
ZH_CLEAN = "有界缓存在三个标准基准上把尾部延迟控制在 12 毫秒以内。固定的 64 MB 内存预算把淘汰开销与内存增长分开。"
DISCUSSION_LIMIT = "We have not yet validated the cache beyond 64 GB of memory."

# Shared precision fixture: (sentence, family expected or None). Negatives are near misses a careful reader accepts.
PRECISION_FIXTURE = [
    ("With the rapid development of sensors, logs grow.", "grand_opening"),
    ("Caching has attracted increasing interest from practitioners.", "grand_opening"),
    ("In the era of large language models, retrieval matters.", "grand_opening"),
    ("随着硬件的快速发展，缓存更加重要。", "grand_opening"),
    ("该问题受到了广泛的关注。", "grand_opening"),
    ("The rapid growth of the queue triggers eviction.", None),
    ("We track the development of the cache over ten releases.", None),
    ("Admittedly, the benchmark is small.", "apology"),
    ("This is only a toy example of the method.", "apology"),
    ("We hope this paper offers a starting point.", "apology"),
    ("希望本文能为后续研究提供参考。", "apology"),
    ("本文只是一个初步的探索。", "apology"),
    ("We study a toy model of ferromagnetism that isolates the exchange term.", None),
    ("The minimal setting isolates eviction from network effects.", None),
    ("We have not tested the cache on GPUs.", "self_exposure"),
    ("A limitation of this work is the single dataset.", "self_exposure"),
    ("Our method does not scale to streaming graphs.", "self_exposure"),
    ("本文尚未考虑动态图的情形。", "self_exposure"),
    ("We have tested the cache on three workloads.", None),
    ("Obviously, the bound is tight.", "puffery"),
    ("The result is remarkable.", "puffery"),
    ("The scheme can easily be extended to trees.", "puffery"),
    ("显而易见，该方法更优。", "puffery"),
    ("不难看出，误差随规模下降。", "puffery"),
    ("The figure shows a clear gap between the two curves.", None),
    ("Users remark that the cache is fast.", None),
    ("It can be seen that the error shrinks.", "empty_frame"),
    ("In this section, we describe the protocol.", "empty_frame"),
    ("This shows that eviction dominates.", "empty_frame"),
    ("可以看出，误差下降。", "empty_frame"),
    ("本节介绍实验设置。", "empty_frame"),
    ("The section on eviction gives the protocol.", None),
    ("Eviction dominates the tail of the latency distribution.", None),
]


def write(root, rel, body):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\\documentclass{article}\n\\begin{document}\n" + body + "\n\\end{document}\n", encoding="utf-8")


def radar(report, family=None):
    return [f for f in report["findings"] if f["check_id"].startswith("check:radar.")
            and (family is None or f["family"] == family)]


class RadarFamiliesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def lint(self, body, rel="main.tex", **kw):
        write(self.root, rel, body)
        return wl.lint(self.root, [rel], **kw)

    def test_each_family_flags_its_planted_english_and_chinese_hit(self):
        for lang, planted in (("en", EN_FLAWED), ("zh", ZH_FLAWED)):
            for family in FAMILIES:
                with self.subTest(lang=lang, family=family):
                    rep = self.lint("\\section{Introduction}\n" + planted[family], rel=f"{lang}_{family}.tex")
                    hits = radar(rep, family)
                    self.assertTrue(hits, f"{family} missed")
                    self.assertEqual(hits[0]["location"]["line"], 4)
                    self.assertEqual(hits[0]["severity"], "medium" if family in BLOCKING else "low")
                    self.assertTrue(hits[0]["fix_form"])

    def test_clean_controls_have_no_radar_findings_and_no_new_report_fields(self):
        for rel, body in (("en.tex", EN_CLEAN), ("zh.tex", ZH_CLEAN)):
            with self.subTest(rel=rel):
                rep = self.lint("\\section{Introduction}\n" + body, rel=rel)
                self.assertEqual(radar(rep), [])
                self.assertNotIn("limitation_statements", rep)
                sc = selfcheck.run_checks(self.root, [rel], craft_contract="2")
                self.assertTrue(sc["passed"], sc["findings"])
                self.assertNotIn("limitation_statements", sc)

    def test_blocking_families_meet_precision_on_shared_fixture(self):
        body = "\\section{Introduction}\n" + "\n\n".join(s for s, _ in PRECISION_FIXTURE)
        rep = self.lint(body)
        by_line = {}
        for f in radar(rep):
            by_line.setdefault(f["location"]["line"], set()).add(f["family"])
        config = wr.load_config()
        for family in BLOCKING:
            with self.subTest(family=family):
                tp = fp = 0
                for idx, (_, label) in enumerate(PRECISION_FIXTURE):
                    if family in by_line.get(4 + 2 * idx, set()):
                        tp, fp = (tp + 1, fp) if label == family else (tp, fp + 1)
                expected = sum(1 for _, label in PRECISION_FIXTURE if label == family)
                self.assertEqual(tp, expected, f"{family} recall on fixture")
                self.assertGreaterEqual(tp / max(1, tp + fp), 0.9)
                self.assertNotEqual(config["families"][family]["severity"], "low")
        for family in ("suitcase_term", "number_phrasing"):
            self.assertEqual(config["families"][family]["severity"], "low")

    def test_suitcase_term_once_and_skipped_when_defined_or_in_term_file(self):
        rep = self.lint("\\section{Introduction}\nInterpretability helps. Interpretability matters.")
        self.assertEqual(len(radar(rep, "suitcase_term")), 1)
        rep = self.lint("\\section{Introduction}\nInterpretability (the share of decisions traced to one rule) helps.")
        self.assertEqual(radar(rep, "suitcase_term"), [])
        rep = self.lint("\\section{Introduction}\nInterpretability helps.",
                        terms={"terms": [{"term": "interpretability", "plain_definition": "rule share"}]})
        self.assertEqual(radar(rep, "suitcase_term"), [])

    def test_number_phrasing_flags_precision_and_percent_bases(self):
        rep = self.lint("\\section{Results}\nAccuracy reaches 93.4521\\% on the probe.\n\n"
                        "Accuracy rises by 5\\% from 80\\% to 85\\%.\n\nLatency is 0.012 s.")
        tokens = [f["token"] for f in radar(rep, "number_phrasing")]
        self.assertEqual(len(tokens), 2, tokens)
        self.assertIn("93.4521", tokens)

    def test_terms_file_and_author_preferences_extend_and_exempt(self):
        body = "\\section{Introduction}\nThis humble probe sheds light. Clearly the cache wins."
        rep = self.lint(body, terms={"radar": {"apology": ["sheds light"]}, "radar_allow": ["clearly"]})
        self.assertEqual([f["token"] for f in radar(rep, "apology")], ["sheds light"])
        self.assertEqual(radar(rep, "puffery"), [])
        prefs = {"rules": [{"category": "radar", "family": "puffery", "pattern": "humble probe", "confirmed": True}]}
        rep = self.lint(body, author_preferences=prefs)
        self.assertIn("humble probe", [f["token"] for f in radar(rep, "puffery")])
        with self.assertRaisesRegex(ValueError, "unknown radar family 'tone'.*grand_opening"):
            self.lint(body, terms={"radar": {"tone": ["x"]}})

    def test_existing_boilerplate_is_not_reported_twice(self):
        rep = self.lint("\\section{Introduction}\nCaching has attracted increasing attention.")
        self.assertIn("check:lint.boilerplate", rep["counts_by_check"])
        self.assertEqual(radar(rep, "grand_opening"), [])


class PlacementTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def run_lint(self, body, value):
        write(self.root, "main.tex", body)
        return wl.lint(self.root, ["main.tex"], conventions={"limitations": value})

    def test_limitation_accepted_inside_configured_location_and_flagged_outside(self):
        cases = [
            ("\\section{Limitations}\n" + DISCUSSION_LIMIT, {"section": True, "discussion_paragraph": True,
                                                              "inline": True, "checklist_item": True}),
            ("\\section{Discussion}\n" + DISCUSSION_LIMIT, {"section": False, "discussion_paragraph": True,
                                                             "checklist_item": False}),
            ("\\section{Method}\n\\paragraph{Limitations.} " + DISCUSSION_LIMIT, {"section": False,
                                                                                  "discussion_paragraph": True}),
            ("\\section{Paper checklist}\n" + DISCUSSION_LIMIT, {"checklist_item": True, "section": False}),
            ("\\section{Method}\nThe bound only holds for graphs below 64 GB; we have not tested larger ones.",
             {"inline": True, "section": False}),
            ("\\section{Introduction}\n" + DISCUSSION_LIMIT, {"section": False, "discussion_paragraph": False,
                                                               "inline": True, "checklist_item": False}),
            ("\\section{Introduction}\n" + EN_FLAWED["self_exposure"], {"section": False, "inline": False,
                                                                        "discussion_paragraph": False}),
            ("\\section{Method}\nLimitations: " + EN_FLAWED["self_exposure"], {"discussion_paragraph": True,
                                                                                "section": False}),
            ("\\begin{abstract}\n" + DISCUSSION_LIMIT + "\n\\end{abstract}\n\\section{Discussion}\nDone.",
             {"discussion_paragraph": False}),
        ]
        for body, expect in cases:
            for value, accepted in expect.items():
                with self.subTest(body=body[:30], value=value):
                    rep = self.run_lint(body, value)
                    flagged = radar(rep, "self_exposure")
                    self.assertEqual(not flagged, accepted, flagged)
                    self.assertEqual(bool(rep.get("limitation_statements")), accepted)
                    if flagged:
                        self.assertIn(value, flagged[0]["message"])

    def test_subsection_inherits_its_section_for_placement(self):
        body = "\\section{Discussion}\n\\subsection{Scaling}\n" + DISCUSSION_LIMIT
        self.assertEqual(radar(self.run_lint(body, "discussion_paragraph"), "self_exposure"), [])

    def test_one_finding_per_limitation_sentence(self):
        rep = self.run_lint("\\section{Introduction}\n需要指出的是，本文尚未在大规模集群上验证。", "section")
        self.assertEqual(len(radar(rep, "self_exposure")), 1)


class GatingAndResidualsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        write(self.root, "main.tex", "\\section{Introduction}\n" + EN_FLAWED["apology"] + " " + EN_FLAWED["puffery"]
              + " " + EN_FLAWED["number_phrasing"])

    def test_radar_blocks_only_under_craft_contract_two(self):
        legacy = selfcheck.run_checks(self.root, ["main.tex"])
        self.assertTrue(legacy["passed"])
        self.assertTrue(all(f["severity"] == "low" for f in radar(legacy)))
        current = selfcheck.run_checks(self.root, ["main.tex"], craft_contract="2")
        self.assertFalse(current["passed"])
        families = {r["family"] for r in current["residuals"] if "family" in r}
        self.assertEqual(families, {"apology", "puffery"})

    def test_residual_reason_is_recorded_once_per_family(self):
        reasons = {"apology": "Quoted reviewer wording kept verbatim.", "puffery": "Author keeps the opener."}
        rep = selfcheck.run_checks(self.root, ["main.tex"], craft_contract="2", residual_reasons=reasons)
        self.assertTrue(rep["passed"], rep["residuals"])
        rows = [r for r in rep["residuals"] if r.get("family") == "apology"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["count"], 2)
        self.assertEqual(rows[0]["reason"], reasons["apology"])
        selfcheck.validate_delivery_selfcheck(rep)
        partial = selfcheck.run_checks(self.root, ["main.tex"], craft_contract="2", residual_reasons={"apology": "x"})
        self.assertFalse(partial["passed"])
        with self.assertRaisesRegex(ValueError, "non-empty reason"):
            selfcheck.validate_delivery_selfcheck(partial)

    def test_bad_residual_reasons_name_the_fix(self):
        with self.assertRaisesRegex(ValueError, "unknown radar family 'tone'; choose from"):
            selfcheck.run_checks(self.root, ["main.tex"], residual_reasons={"tone": "x"})
        with self.assertRaisesRegex(ValueError, "residual_reasons.apology needs a non-empty reason"):
            selfcheck.run_checks(self.root, ["main.tex"], residual_reasons={"apology": " "})


class RevisionGuardTest(unittest.TestCase):
    BEFORE = ("\\section{Introduction}\nAdmittedly, the probe is small. The cache halves tail latency.\n"
              "\\section{Discussion}\n" + DISCUSSION_LIMIT)
    GOOD = ("\\section{Introduction}\nThe single-node probe isolates eviction. The cache halves tail latency.\n"
            "\\section{Discussion}\n" + DISCUSSION_LIMIT)
    BAD = ("\\section{Introduction}\nThe single-node probe isolates eviction. The cache halves tail latency.\n"
           "\\section{Discussion}\nThe cache is ready.")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def report(self, body):
        write(self.root, "main.tex", body)
        return selfcheck.run_checks(self.root, ["main.tex"], craft_contract="2")

    def test_guard_rejects_apology_removal_that_deletes_required_limitation(self):
        before = self.report(self.BEFORE)
        self.assertEqual(len(before["limitation_statements"]), 1)
        good, bad = self.report(self.GOOD), self.report(self.BAD)
        ok = selfcheck.check_metric_gaming(before["findings"], good["findings"], before_report=before, after_report=good)
        self.assertFalse(ok["gamed"], ok)
        gamed = selfcheck.check_metric_gaming(before["findings"], bad["findings"], before_report=before, after_report=bad)
        self.assertTrue(gamed["gamed"])
        violation = gamed["violations"][0]
        self.assertEqual(violation["removed_check"], "check:radar.apology")
        self.assertIn("main.tex:", violation["reason"])
        self.assertIn("Restore the limitation", violation["reason"])

    def test_loop_keeps_the_limitation_when_a_round_deletes_it(self):
        write(self.root, "main.tex", self.BEFORE)

        def check_fn(_):
            return selfcheck.run_checks(self.root, ["main.tex"], craft_contract="2")

        def revise_fn(rnd, _):
            write(self.root, "main.tex", self.BAD if rnd == 1 else self.GOOD)

        outcome = selfcheck.run_loop(check_fn, revise_fn, max_rounds=2)
        self.assertEqual([r["round"] for r in outcome["rejected_metric_gaming"]], [1])
        self.assertTrue(outcome["passed"])
        self.assertEqual(len(outcome["report"]["limitation_statements"]), 1)


class WorkflowWiringTest(unittest.TestCase):
    def test_selfcheck_command_reads_contract_and_residual_reasons(self):
        from workflow_fixtures import WorkflowHarness
        harness = WorkflowHarness()
        harness.setUp()
        try:
            st = harness.state()
            st["craft_contract"] = "2"
            (harness.work / "workflow-state.json").write_text(json.dumps(st, indent=2), encoding="utf-8")
            harness.cli("start")
            proj_root = Path(harness.state()["project_root"])
            write(proj_root, "draft.tex", "\\section{Introduction}\n" + EN_FLAWED["apology"])
            failing = harness.cli("selfcheck", "--draft", "draft.tex")
            self.assertFalse(failing["passed"])
            reasons = harness.work / "reasons.json"
            reasons.write_text(json.dumps({"apology": "The author keeps the quoted disclaimer."}), encoding="utf-8")
            passing = harness.cli("selfcheck", "--draft", "draft.tex", "--residual-reasons", str(reasons))
            self.assertTrue(passing["passed"])
            reasons.write_text(json.dumps({"tone": "x"}), encoding="utf-8")
            refused = harness.cli("selfcheck", "--draft", "draft.tex", "--residual-reasons", str(reasons), ok=False)
            self.assertIn("unknown radar family", json.dumps(refused))
        finally:
            harness.doCleanups()


if __name__ == "__main__":
    unittest.main()
