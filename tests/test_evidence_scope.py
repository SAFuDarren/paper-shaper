"""Adversarial controls for claim-bound evidence and reporting."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts")]
import benchmark_llm_review as benchmark
import claim_integrity as ci
import planning_records as records
import synthetic_multifile_review as fixture


class EvidenceScope(unittest.TestCase):
    def test_component_cannot_borrow_another_claim(self):
        a = {"path": "a", "start": 1, "end": 1}
        b = {**a, "path": "b"}
        claims = {"A": {"sources": [a]}, "B": {"sources": [b]}}
        isolation = {"kind": "ablation", "evidence": [b], "baseline_tuning": "same"}
        row = {"id": "filter", "component": "filter", "claim_ids": ["A"], "isolation": isolation}
        with self.assertRaisesRegex(ValueError, "research map"):
            ci.components({"components": [row]}, claims, "2")
        isolation["evidence"] = [a]
        ci.components({"components": [row]}, claims, "2")
        isolation["protocol"] = {"axes": {"tuning": ["100", "1"]}, "claim": "matched"}
        with self.assertRaisesRegex(ValueError, "tuning"):
            ci.components({"components": [row]}, claims, "2")

    def test_protocol(self):
        axes = {k: ["same value", "same value"] for k in ci.COMPARISON_AXES}
        self.assertEqual(ci.protocol({"claim": "matched", "axes": axes})["status"], "aligned_as_recorded")
        for pair in (["100", "1"], ["unknown", "unknown"], ["10", None]):
            axes["tuning"] = pair
            with self.assertRaisesRegex(ValueError, "tuning"):
                ci.protocol({"claim": "matched", "axes": axes})
            result = ci.protocol({"claim": "scoped", "axes": axes, "limit": "Observed systems only"})
            self.assertNotEqual(result["status"], "aligned_as_recorded")

    def test_no_diagnosis_inferred_from_position(self):
        rows = [dict(vars(d), reason="Everything is correct.") for d in fixture.DEFECTS.values()]
        result = benchmark.score_findings(rows, set(fixture.DEFECTS))
        self.assertEqual(len(result["location_hits"]), 7)
        self.assertIsNone(result["diagnosis_hits"])
        self.assertEqual(len(result["pending_diagnoses"]), 7)

    def test_reporting_requires_real_quotes_for_checked_locations(self):
        rows = [{"id": k, "category": k, "question": "Is it reported?", "answer": "unknown",
                 "justification": "No materials"} for k in sorted(records.READINESS_CATEGORIES)]
        data = {"version": "1", "manuscript_sha256": "h", "venue_context": "Synthetic", "items": rows}
        rows[0].update(answer="yes", anchor={"quote": "Unsupported"})
        rows[1].update(answer="partial", anchor="Appendix A")
        with self.assertRaisesRegex(ValueError, "matches"):
            records.readiness_checklist(data, "h", manuscript="Measured")
        rows[0]["anchor"]["quote"] = "Measured"
        summary = records.readiness_checklist(data, "h", manuscript="Measured")
        self.assertEqual(summary["located"], [rows[0]["id"]])
        self.assertEqual(summary["counts"]["unknown"], 3)
        self.assertEqual(len(summary["open_items"]), 4)
