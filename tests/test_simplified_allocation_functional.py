"""Default allocation mix and the policy targets that drive the recommendation.

The UI's 100% rule is run in tests/frontend/allocation_validation_redirect.test.mjs.
"""
from __future__ import annotations

from tests.plan_fixture import plan_data
import unittest
from pathlib import Path

from src import allocation_policy as ap
from src.data_io import load_csv, parse_client
from src.optimization import compute_optimal_allocation

ROOT = Path(__file__).resolve().parents[1]
from conftest import TEST_INPUT_DIR


class SimplifiedAllocationTests(unittest.TestCase):
    def test_default_target_mix_includes_cash_and_totals_100(self):
        self.assertIn('Cash', ap.DEFAULT_ALLOCATION_TARGETS)
        self.assertAlmostEqual(sum(ap.DEFAULT_ALLOCATION_TARGETS.values()), 1.0, places=8)
        for cls, examples in ap.ETF_CANDIDATES.items():
            self.assertGreaterEqual(len(examples), 3, cls)

    def test_client_policy_target_pct_drives_recommended_allocation(self):
        data = plan_data()
        c = parse_client(data, '')
        self.assertAlmostEqual(c['allocation_target_sum'], 1.0, places=8)
        opt = compute_optimal_allocation(c)
        self.assertEqual(opt['diagnostics']['allocation_policy_mode'], 'user_target_pct')
        self.assertAlmostEqual(sum(opt['liquid_targets'].values()), 1.0, places=8)
        self.assertAlmostEqual(opt['liquid_targets']['Cash'], 0.0625, places=8)
        self.assertAlmostEqual(opt['liquid_targets']['US Large Cap'], 0.4375, places=4)


if __name__ == '__main__':
    unittest.main()
