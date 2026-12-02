"""Regression test exercising the synthetic flawed-manuscript 3-step benchmark."""

import unittest

import benchmark_draft_quality as bench


class DraftQualityBenchmarkTest(unittest.TestCase):
    def test_synthetic_theory_and_empirical_cases_detect_all_planted_defects(self):
        report = bench.run_all()
        summary = report["summary"]
        self.assertEqual(summary["cases"], 2)
        self.assertEqual(summary["detected_defects"], summary["planted_defects"])
        self.assertEqual(summary["false_alarms"], 0)
        theory, empirical = report["cases"]
        self.assertTrue(theory["bounded_edit_pass"])
        self.assertTrue(theory["unchanged_preserved"])
        self.assertTrue(empirical["out_of_bounds_rejected"])
        self.assertTrue(empirical["bounded_edit_pass"])
        self.assertTrue(empirical["delivery_verified"])
        self.assertTrue(empirical["numeric_fixed"])


if __name__ == "__main__":
    unittest.main()
