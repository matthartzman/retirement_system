from __future__ import annotations

from tests.plan_fixture import plan_data
import copy
import unittest
from pathlib import Path

from src.data_io import parse_client
from src.planning_engines import project
from src import allocation_policy as ap
from conftest import TEST_INPUT_DIR

ROOT = Path(__file__).resolve().parents[1]



class AllocationPolicyCleanupTests(unittest.TestCase):
    def test_no_packaged_plan_data_or_schema_ships_legacy_count_inputs(self):
        forbidden = [
            '_'.join(parts) for parts in [
                ('count', 'social', 'security', 'toward', 'fixed', 'income', 'target'),
                ('count', 'pension', 'toward', 'fixed', 'income', 'target'),
                ('count', 'annuity', 'toward', 'fixed', 'income', 'target'),
                ('count', 'note', 'receivable', 'toward', 'fixed', 'income', 'target'),
                ('count', 'home', 'equity', 'toward', 'reit', 'target'),
            ]
        ]
        roots = [ROOT / 'input', ROOT / 'multi_user', ROOT / 'reference_data', ROOT / 'frontend']
        for base in roots:
            if not base.exists():
                continue
            for path in base.rglob('*'):
                if path.is_dir() or path.suffix.lower() in {'.db', '.xlsx', '.pdf', '.png'}:
                    continue
                text = path.read_text(encoding='utf-8', errors='ignore')
                for token in forbidden:
                    self.assertNotIn(token, text, f'{token} remained in {path.relative_to(ROOT)}')

    def test_switching_allocation_mode_changes_projection_assumptions_and_terminal_value(self):
        data = plan_data()
        user_cfg = parse_client(copy.deepcopy(data), '')
        opt_data = copy.deepcopy(data)
        opt_data.setdefault('Asset Allocation Policy', {}).setdefault('Global', {})['allocation_selection_mode'] = ap.ALLOCATION_MODE_OPTIMIZER
        opt_cfg = parse_client(opt_data, '')

        self.assertEqual(user_cfg['allocation_projection_mode'], ap.ALLOCATION_MODE_USER)
        self.assertEqual(opt_cfg['allocation_projection_mode'], ap.ALLOCATION_MODE_OPTIMIZER)
        # User-defined mode remains calibrated to the configured economic return;
        # optimizer mode applies only the relative optimizer-vs-user allocation delta.
        self.assertAlmostEqual(user_cfg['ret'], user_cfg['configured_portfolio_nominal_return'], places=8)
        self.assertNotAlmostEqual(user_cfg['ret'], opt_cfg['ret'], places=6)
        self.assertNotAlmostEqual(user_cfg['mc_sigma'], opt_cfg['mc_sigma'], places=6)

        user_rows = project(user_cfg)
        opt_rows = project(opt_cfg)
        user_terminal = user_rows[-1]['total_nw']
        path_delta = max(abs(u['total_nw'] - o['total_nw']) for u, o in zip(user_rows, opt_rows))
        self.assertLess(user_terminal, 15_000_000.0)
        self.assertGreater(path_delta, 1000.0)


if __name__ == '__main__':
    unittest.main()
