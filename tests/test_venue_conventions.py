"""Contested writing conventions are decided by the target venue (#90)."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "scripts"))
sys.path.insert(0, str(TESTS))
import planning_records  # noqa: E402
import selfcheck  # noqa: E402
import venue_conventions as vc  # noqa: E402
from workflow_fixtures import SCRIPT, WorkflowFixtures  # noqa: E402


def exemplar(eid, observations, access="full_text"):
    return {"id": eid, "access": access, "observations": observations}


def official(sid, sets, status="current"):
    return {"id": sid, "kind": "official", "status": status, "sets": sets}


class DerivationTest(unittest.TestCase):
    def test_official_beats_exemplars_beats_archetype_beats_default(self):
        ladder = {"exemplars": [exemplar("E1", {"limitations": "inline", "future_work": "list"}),
                                exemplar("E2", {"limitations": "inline", "future_work": "list"}),
                                exemplar("E3", {"limitations": "discussion_paragraph"})]}
        review = {"selected_profile": "P", "profiles": [{"id": "P", "sources": [official("S1", {"limitations": "section"})]}]}
        record = vc.derive(ladder, review, archetypes=["premier-conference"])
        rows = record["conventions"]
        self.assertEqual((rows["limitations"]["value"], rows["limitations"]["basis"]), ("section", "official"))
        self.assertEqual(rows["limitations"]["source_ids"], ["S1"])
        self.assertEqual((rows["future_work"]["value"], rows["future_work"]["basis"]), ("list", "exemplars"))
        self.assertEqual(rows["future_work"]["counts"], {"list": 2})
        self.assertEqual((rows["citation_style"]["value"], rows["citation_style"]["basis"]), ("numeric", "default"))
        no_official = vc.derive(None, None, archetypes=["premier-conference"])["conventions"]["limitations"]
        self.assertEqual((no_official["value"], no_official["basis"]), ("section", "archetype"))
        vc.validate(record)

    def test_ties_abstract_only_and_unselected_profiles_do_not_decide(self):
        ladder = {"exemplars": [exemplar("E1", {"related_work_position": "early"}),
                                exemplar("E2", {"related_work_position": "late"}),
                                exemplar("E3", {"citation_style": "author_year"}, access="abstract")]}
        review = {"selected_profile": "P", "profiles": [
            {"id": "Q", "sources": [official("S9", {"voice": "impersonal"})]},
            {"id": "P", "sources": [official("S2", {"voice": "impersonal"}, status="outdated")]}]}
        rows = vc.derive(ladder, review)["conventions"]
        self.assertEqual((rows["related_work_position"]["basis"], rows["related_work_position"]["value"]), ("default", "late"))
        self.assertIn("tied", rows["related_work_position"]["reason"])
        self.assertEqual(rows["citation_style"]["basis"], "default")
        self.assertEqual(rows["voice"]["basis"], "default")

    def test_changing_one_observation_changes_the_derived_value(self):
        base = [exemplar("E1", {"section_titles": "standard"}), exemplar("E2", {"section_titles": "standard"}),
                exemplar("E3", {"section_titles": "informative"})]
        self.assertEqual(vc.resolve(vc.derive({"exemplars": base}))["section_titles"], "standard")
        base[0]["observations"]["section_titles"] = "informative"
        self.assertEqual(vc.resolve(vc.derive({"exemplars": base}))["section_titles"], "informative")

    def test_conflicting_official_sources_and_unknown_values_are_rejected(self):
        review = {"profiles": [{"id": "P", "sources": [official("S1", {"limitations": "section"}),
                                                       official("S2", {"limitations": "inline"})]}]}
        with self.assertRaisesRegex(ValueError, "official sources disagree on limitations"):
            vc.derive(None, review)
        with self.assertRaisesRegex(ValueError, "unknown convention key"):
            vc.check_values({"tone": "bold"}, "obs")
        with self.assertRaisesRegex(ValueError, "must be one of"):
            vc.check_values({"limitations": "footnote"}, "obs")

    def test_exemplar_observations_are_validated_in_the_r03_record(self):
        sha = "a" * 64
        row = {"id": "E1", "identity": "Synthetic exemplar", "source_version": "v1", "access": "abstract",
               "observations": {"limitations": "nowhere"}}
        with self.assertRaisesRegex(ValueError, "limitations must be one of"):
            planning_records.exemplar_ladder({"version": "1", "research_map_sha256": sha, "exemplars": [row]}, sha)
        row["observations"] = {"limitations": "inline"}
        planning_records.exemplar_ladder({"version": "1", "research_map_sha256": sha, "exemplars": [row]}, sha)


class OppositeProfilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        long_para = " ".join(["Synthetic sentence about the bounded fixture."] * 24)
        lines = ["\\documentclass{article}", "\\begin{document}", "\\section{Results}", "Synthetic opening line.", "",
                 "\\cite{prior2020} showed that synthetic bounds hold.", "", long_para, "\\end{document}"]
        (self.root / "main.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def checks(self, values):
        report = selfcheck.run_checks(self.root, ["main.tex"], conventions=values)
        return {f["check_id"] for f in report["findings"]}

    def test_citation_subject_and_paragraph_length_follow_the_profile(self):
        numeric = vc.resolve({"version": "1", "conventions": {
            "citation_style": {"value": "numeric", "basis": "official"},
            "paragraph_lines": {"value": "short", "basis": "default"}}})
        author_year = vc.resolve({"version": "1", "conventions": {
            "citation_style": {"value": "author_year", "basis": "exemplars"},
            "paragraph_lines": {"value": "long", "basis": "exemplars"}}})
        first, second = self.checks(numeric), self.checks(author_year)
        self.assertIn("check:lint.citation_subject", first)
        self.assertNotIn("check:lint.citation_subject", second)
        self.assertIn("check:l3.paragraph_length", first)
        self.assertNotIn("check:l3.paragraph_length", second)

    def test_existing_draft_audit_applies_a_conventions_file(self):
        record = {"version": "1", "conventions": {"citation_style": {"value": "author_year", "basis": "official"}}}
        (self.root / "conv.json").write_text(json.dumps(record), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPT), "audit", str(self.root), "--existing", "--entry", "main.tex",
                               "--wording", "--conventions", str(self.root / "conv.json")],
                              text=True, encoding="utf-8", capture_output=True)
        report = json.loads(proc.stdout)
        self.assertEqual(report["wording"]["suppressed_by_conventions"], {"check:lint.citation_subject": 1})
        self.assertNotIn("check:lint.citation_subject", report["wording"]["counts_by_check"])

    def test_plan_task_carries_venue_context_to_scoped_tasks(self):
        def plan(task, *options):
            proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "plan-task", "--task", task,
                                   "--goal", "Synthetic goal", *options], encoding="utf-8", capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return json.loads(proc.stdout)

        archetype = ("--venue-type", "premier-conference")
        upstream = plan("venue", *archetype)
        view = upstream["venue_conventions"]
        self.assertEqual(view["values"]["limitations"], "section")
        self.assertEqual(view["basis"]["limitations"], "archetype")
        record = upstream["venue_conventions_record"]
        vc.validate(record)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "venue.json"
            path.write_text(json.dumps(record), encoding="utf-8")
            writing = plan("writing", "--conventions", str(path), "--venue-type", "soundness-first")
        self.assertEqual(writing["venue_conventions"], view)
        self.assertNotIn("venue_conventions_record", writing)
        for task in ("writing", "figures", "review", "revise"):
            with self.subTest(task=task):
                plain = plan(task)
                scoped = plan(task, *archetype)
                self.assertNotIn("venue_conventions", plain)
                self.assertNotIn("venue_conventions_record", plain)
                self.assertEqual(scoped["venue_conventions"], view)
                self.assertEqual(scoped["principles"], plain["principles"])


class WorkflowConventionsTest(WorkflowFixtures, unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.work = self.root / "paper"

    def through_r03(self, *flags):
        self.cli("init", "--project-root", str(self.root), "--cadence", "strict", *flags)
        for number in range(1, 4):
            out = self.deliver()
            self.approve()
        return out

    def test_r03_freezes_derived_conventions_and_later_packets_carry_them(self):
        out = self.through_r03()
        self.assertEqual(out["venue_conventions"]["values"]["citation_style"], "numeric")
        r03 = next(n for n in self.state()["nodes"] if n["id"] == "R03")
        self.assertIn("venue_conventions", {a["role"] for a in r03["artifacts"]})
        self.cli("start")
        packet = self.cli("packet")
        self.assertEqual(packet["venue_conventions"]["targets"], {"paragraph_target_lines": 8})
        view = subprocess.run([sys.executable, str(SCRIPT), "render", str(self.work), "--node", "R03"],
                              text=True, encoding="utf-8", capture_output=True, check=True).stdout
        self.assertIn("写作惯例", view)

    def test_legacy_directories_have_no_record_and_unchanged_packets(self):
        self.through_r03("--legacy-v1")
        r03 = next(n for n in self.state()["nodes"] if n["id"] == "R03")
        self.assertNotIn("venue_conventions", {a["role"] for a in r03["artifacts"]})
        self.cli("start")
        self.assertNotIn("venue_conventions", self.cli("packet"))

    def test_hand_written_conventions_are_rejected(self):
        self.cli("init", "--project-root", str(self.root), "--cadence", "strict")
        for _ in range(2):
            self.deliver()
            self.approve()
        hand = self.work / "hand.json"
        hand.write_text(json.dumps(vc.derive()), encoding="utf-8")
        self.cli("start")
        value = self.cli("form")
        value.update(summary="Synthetic", self_check={"performed": True, "summary": "Synthetic"},
                     artifacts=[{"role": "venue_conventions", "path": "hand.json"}])
        manifest = self.work / "manual.json"
        manifest.write_text(json.dumps(value), encoding="utf-8")
        failed = self.cli("submit", "--result", str(manifest), ok=False)
        self.assertIn("derived by the controller", failed["error"])


if __name__ == "__main__":
    unittest.main()
