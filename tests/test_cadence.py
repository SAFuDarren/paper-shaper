"""Compact cadence: four author checkpoints instead of one review per delivery (#79)."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_framework as tf  # noqa: E402  (module import keeps its TestCase out of this module)

QUOTE = tf.QUOTE
UNITS = ["intro", "setting", "results", "discussion", "conclusion"]


class CompactCadenceTest(unittest.TestCase):
    cli = tf.FrameworkCLI.cli
    state = tf.FrameworkCLI.state
    research_fixture = tf.FrameworkCLI.research_fixture
    planning_fixture = tf.FrameworkCLI.planning_fixture
    deliver = tf.FrameworkCLI.deliver

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.work = self.root / "paper"
        self.reviews = 0

    def start(self, cadence):
        out = self.cli("init", "--project-root", str(self.root), "--cadence", cadence)
        self.assertEqual(out["cadence"], cadence)

    def review(self, *args, ok=True):
        status = self.cli("status")
        self.assertEqual(status["action"], "wait_for_human_review", status)
        out = self.cli("review", "--decision", "approve", "--message-ref", "test-fixture-only", "--quote", QUOTE,
                       "--delivery-id", status["delivery_id"], *args, ok=ok)
        if ok:
            self.reviews += 1
        return out

    def plans(self):
        return {"A": {"units": [{"id": u, "title": u.title()} for u in UNITS], "order": "all_plans_first"}}

    def deliver_until_review(self, **kwargs):
        """Deliver every node the agent may work on before the author must answer."""
        delivered = []
        while True:
            status = self.cli("status")
            if status["action"] != "work_current_node":
                return delivered, status
            node = status["current"]
            self.deliver(plans=self.plans() if node == "R05" else None, **kwargs.get(node, {}))
            delivered.append(node)

    def run_compact_paper(self):
        delivered, status = self.deliver_until_review()
        self.assertEqual(delivered, ["R01", "R02"])
        self.assertEqual(status["checkpoint"]["members"], ["R01", "R02"])
        self.review("--focus", "A", "--focus-reason", "Synthetic fixture priority only")

        delivered, status = self.deliver_until_review()
        self.assertEqual(delivered, ["R03", "R04", "R05"])
        self.review()

        delivered, status = self.deliver_until_review()
        self.assertEqual(delivered, ["R06:" + u for u in UNITS])
        self.assertTrue(any("--authorize-writing" in s["command"] for s in status["next_steps"]))
        out = self.review("--authorize-writing")
        self.assertEqual(set(out["writing_authority"]["authorized_units"]), set(UNITS))

        delivered, status = self.deliver_until_review()
        body_first = [u for u in UNITS if u != "intro"] + ["intro"]
        self.assertEqual(delivered, ["R07:" + u for u in body_first] + ["R08"])
        self.review()
        return self.cli("status")

    def test_five_unit_paper_needs_four_author_reviews_under_compact(self):
        self.start("compact")
        final = self.run_compact_paper()
        self.assertEqual(self.reviews, 4)
        self.assertEqual(final["action"], "manuscript_review_complete_no_submission")
        self.assertTrue(all(n["status"] == "approved" for n in self.state()["nodes"]))
        r02 = next(n for n in self.state()["nodes"] if n["id"] == "R02")
        self.assertEqual(r02["approval"]["checkpoint"], ["R01", "R02"])

    def test_checkpoint_view_names_the_decision_without_internal_ids(self):
        import re
        import subprocess
        self.start("compact")
        self.deliver_until_review()
        run = subprocess.run([sys.executable, str(tf.SCRIPT), "render", str(self.work)],
                             text=True, encoding="utf-8", capture_output=True, check=True)
        author_part, footer = run.stdout.rsplit("Agent reference (not for the author)", 1)
        self.assertTrue(author_part.startswith("# 决策点 1/4：立项与焦点"))
        author_part = re.sub(r"Synthetic research fixture for R0\d", "", author_part)
        self.assertIsNone(re.search(r"\bR0[1-8]\b", author_part.replace("Agent reference", "")
                                    .split("<sub>")[0]))
        self.assertIn(self.cli("status")["delivery_id"], footer)

    def test_strict_keeps_one_review_per_delivery(self):
        self.start("strict")
        for number in range(1, 6):
            self.assertEqual(self.cli("status")["current"], f"R{number:02d}")
            self.deliver(plans=self.plans() if number == 5 else None)
            args = ["--focus", "A"] if number == 2 else []
            self.review(*args)
        self.assertEqual(self.reviews, 5)
        self.assertEqual(self.cli("status")["current"], "R06:intro")

    def test_divergent_choice_makes_provisional_work_stale(self):
        self.start("compact")
        self.deliver_until_review()
        self.review("--focus", "A")
        delivered, status = self.deliver_until_review(R04={"multiple": True, "recommended": "A"})
        self.assertEqual(delivered, ["R03", "R04", "R05"])
        r05 = next(n for n in self.state()["nodes"] if n["id"] == "R05")
        self.assertEqual(r05["provisional_basis"], {"R04": {"mainline": "A"}})
        out = self.review("--select", "R04.mainline=B")
        self.assertEqual(out["approved"], ["R03", "R04"])
        self.assertEqual(out["stale"], ["R05"])
        by_id = {n["id"]: n for n in self.state()["nodes"]}
        self.assertEqual(by_id["R05"]["status"], "stale")
        self.assertEqual(by_id["R05"]["history"][-1]["event"], "provisional_basis_changed")
        self.assertEqual(self.cli("status")["current"], "R05")

    def test_ambiguous_choice_stops_for_review_early(self):
        self.start("compact")
        self.deliver_until_review()
        self.review("--focus", "A")
        delivered, status = self.deliver_until_review(R04={"multiple": True})
        self.assertEqual(delivered, ["R03", "R04"])
        self.assertEqual(status["checkpoint"]["members"], ["R03", "R04"])
        ambiguous = self.review("--select", "mainline=A", "--select", "R09.x=A", ok=False)
        self.assertIn("not part of the checkpoint", ambiguous["error"])
        self.review("--select", "mainline=A")
        self.assertEqual(self.cli("status")["current"], "R05")

    def test_checkpoint_approval_needs_the_current_checkpoint_id(self):
        self.start("compact")
        self.deliver_until_review()
        member = next(n for n in self.state()["nodes"] if n["id"] == "R01")
        status = self.cli("status")
        self.assertNotEqual(status["delivery_id"], tf.research_map.core.snapshot(self.state(), "R01"))
        wrong = self.cli("review", "--decision", "approve", "--message-ref", "test-fixture-only", "--quote", QUOTE,
                         "--delivery-id", tf.research_map.core.snapshot(self.state(), "R01"),
                         "--focus", "A", ok=False)
        self.assertIn("does not match the checkpoint", wrong["error"])
        self.assertEqual(member["status"], "awaiting_review")

    def test_revising_one_member_invalidates_work_built_on_it(self):
        self.start("compact")
        self.deliver_until_review()
        status = self.cli("status")
        out = self.cli("review", "--decision", "revise", "--message-ref", "test-fixture-only", "--quote", QUOTE,
                       "--delivery-id", status["delivery_id"], "--node", "R01")
        self.assertEqual(out["node"], "R01")
        self.assertEqual(out["stale"], ["R02"])
        self.assertEqual(self.cli("status")["current"], "R01")


if __name__ == "__main__":
    unittest.main()
