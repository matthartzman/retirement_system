from __future__ import annotations

from tests.plan_fixture import plan_config
import copy
import tempfile
import unittest
from pathlib import Path

from src import allocation_policy as ap
from src import optimization as opt
from src.data_io import load_csv, parse_client
from src.market_data import MarketDataProvider

ROOT = Path(__file__).resolve().parents[1]

from conftest import TEST_INPUT_DIR


class CoveredAllocationTargetsTests(unittest.TestCase):
    def _config(self):
        return plan_config()

    def test_selected_user_targets_exclude_fully_covered_fixed_income_from_active_liquid_recommendation(self):
        cfg = self._config()
        out = opt.compute_optimal_allocation(cfg)
        liquid = out.get('liquid_targets') or {}
        self.assertAlmostEqual(sum(liquid.values()), 1.0, places=8)
        self.assertNotIn('Bonds', liquid)
        self.assertNotIn('Short-Term Bonds', liquid)
        coverage = out['diagnostics'].get('coverage_adjustments') or {}
        self.assertIn('Bonds', coverage)
        self.assertIn('Short-Term Bonds', coverage)
        self.assertTrue(coverage['Bonds']['fully_covered'])
        self.assertTrue(coverage['Short-Term Bonds']['fully_covered'])

    def test_user_targets_exclude_fully_covered_alternate_classes_from_liquid_total(self):
        cfg = self._config()
        out = opt.compute_optimal_allocation(cfg, force_mode=ap.ALLOCATION_MODE_USER)
        liquid = out.get('liquid_targets') or {}
        self.assertAlmostEqual(sum(liquid.values()), 1.0, places=8)
        self.assertNotIn('Bonds', liquid)
        self.assertNotIn('Short-Term Bonds', liquid)
        self.assertAlmostEqual(out['total_targets'].get('Bonds', 0.0), 0.15, places=8)
        self.assertAlmostEqual(out['total_targets'].get('Short-Term Bonds', 0.0), 0.05, places=8)
        coverage = out['diagnostics'].get('coverage_adjustments') or {}
        self.assertIn('Bonds', coverage)
        self.assertIn('Short-Term Bonds', coverage)
        self.assertTrue(coverage['Bonds']['fully_covered'])
        self.assertTrue(coverage['Short-Term Bonds']['fully_covered'])
        self.assertEqual(coverage['Bonds']['coverage_scope'], 'fixed_income_sleeve')
        self.assertEqual(coverage['Short-Term Bonds']['coverage_scope'], 'fixed_income_sleeve')
        self.assertAlmostEqual(coverage['Bonds']['liquid_target_pct'], 0.0, places=8)
        self.assertAlmostEqual(coverage['Short-Term Bonds']['liquid_target_pct'], 0.0, places=8)

    def test_optimizer_excludes_home_equity_covered_reits_from_liquid_recommendation(self):
        cfg = self._config()
        cfg['allocation_selection_mode'] = ap.ALLOCATION_MODE_OPTIMIZER
        out = opt.compute_optimal_allocation(cfg)
        liquid = out.get('liquid_targets') or {}
        self.assertAlmostEqual(sum(liquid.values()), 1.0, places=8)
        self.assertNotIn('REITs', liquid)
        covered = out['diagnostics'].get('covered_existing_asset_classes') or []
        self.assertIn('REITs', covered)
        self.assertIn('Short-Term Bonds', covered)
        self.assertIn('TIPS', covered)
        self.assertIn('Municipal Bonds', covered)
        self.assertGreater(out['total_targets'].get('REITs', 0.0), 0.0)

    def test_excluded_classes_remain_out_after_coverage_normalization(self):
        cfg = self._config()
        cfg['asset_class_selection_action'] = dict(cfg.get('asset_class_selection_action') or {})
        cfg['asset_class_selection_action']['US Mid Cap'] = ap.SELECTION_EXCLUDE
        cfg['asset_class_enabled'] = dict(cfg.get('asset_class_enabled') or {})
        cfg['asset_class_enabled']['US Mid Cap'] = False
        out = opt.compute_optimal_allocation(cfg, force_mode=ap.ALLOCATION_MODE_USER)
        self.assertNotIn('US Mid Cap', out.get('liquid_targets') or {})
        self.assertAlmostEqual(sum((out.get('liquid_targets') or {}).values()), 1.0, places=8)


    def test_explicit_short_term_bond_alternate_is_removed_from_optimizer_liquid_targets(self):
        cfg = self._config()
        cfg['allocation_selection_mode'] = ap.ALLOCATION_MODE_OPTIMIZER
        cfg['asset_class_selection_action'] = dict(cfg.get('asset_class_selection_action') or {})
        cfg['asset_class_alternate_first'] = dict(cfg.get('asset_class_alternate_first') or {})
        cfg['asset_class_selection_action']['Short-Term Bonds'] = ap.SELECTION_ALTERNATE_FIRST
        cfg['asset_class_alternate_first']['Short-Term Bonds'] = 'Guaranteed income + note receivable'
        out = opt.compute_optimal_allocation(cfg)
        self.assertNotIn('Short-Term Bonds', out.get('liquid_targets') or {})
        self.assertIn('Short-Term Bonds', out['diagnostics'].get('covered_existing_asset_classes') or [])
        self.assertAlmostEqual(sum((out.get('liquid_targets') or {}).values()), 1.0, places=8)

    def _allocation_sheet_text(self, mode):
        from openpyxl import Workbook

        from src.plan_config import ensure_engine_config
        from src.reporting.sheets_allocation_helpers import build_sheet_asset_allocation
        from tests.golden_pricing import FROZEN_GOLDEN_MASTER_PRICES, frozen_holdings_prices

        c = ensure_engine_config(self._config(), source='test')
        c['allocation_selection_mode'] = mode
        ws = Workbook().active
        with frozen_holdings_prices(FROZEN_GOLDEN_MASTER_PRICES):
            build_sheet_asset_allocation(ws, c)
        return ws, [str(v) for row in ws.iter_rows(values_only=True) for v in row if v not in (None, '')]

    def test_allocation_sheet_explains_covered_initial_targets(self):
        _ws, cells = self._allocation_sheet_text('user_target')
        self.assertTrue(any(v.startswith('Orange italic percentages show the initial target') and 'excluded from the 100% liquid target completeness' in v for v in cells))

    def test_non_liquid_row_without_a_target_is_context_not_under(self):
        from src.reporting.sheets_allocation_helpers import _after_status_for_total_mix

        self.assertEqual(_after_status_for_total_mix('Home Equity', 'Non-liquid', 0.2, 0, False, False), 'Shown for context; no liquid target')
        self.assertEqual(_after_status_for_total_mix('Home Equity', 'Non-liquid', 0.2, 0.1, False, False), '✓ Covered')

    def test_allocation_sheet_names_the_selected_recommendation_source(self):
        for mode, label in (('user_target', 'User-defined allocation'), (ap.ALLOCATION_MODE_OPTIMIZER, 'Optimizer-defined allocation')):
            ws, cells = self._allocation_sheet_text(mode)
            self.assertEqual(ws.cell(row=2, column=1).value, 'Asset Allocation Recommendation Source')
            self.assertEqual(ws.cell(row=3, column=1).value, label)
            self.assertEqual(ws.cell(row=4, column=1).value, 'Workbook Pricing Source')
            self.assertTrue(any(v.startswith(f'Asset allocation recommendation source: {label}.') for v in cells), mode)

    def test_market_data_summary_reports_cache_as_of_timestamp(self):
        with tempfile.TemporaryDirectory() as td:
            provider = MarketDataProvider(cache_path=Path(td) / 'cache.json', diagnostics_path=Path(td) / 'diag.json')
            provider.configure_holdings_pricing(mode='CACHE', cache_hours=24)
            provider.cache['VTI'] = {
                'symbol': 'VTI',
                'price': 100.0,
                'source': 'yahoo',
                'timestamp_iso': '2026-06-09T12:34:56+00:00',
                'timestamp_epoch': 1781008496,
            }
            provider.sources['VTI'] = 'fresh_cache_24h_from_yahoo'
            summary = provider.pricing_source_summary()
            self.assertEqual(summary['category'], 'CACHE')
            self.assertIn('2026-06-09T12:34:56+00:00', summary['cache_as_of_utc'])
            self.assertRegex(summary['cache_as_of_local'], r'\d{2}/\d{2}/\d{4} \d{2}:\d{2} (AM|PM)')
            self.assertIn(summary['cache_as_of_local'], summary['note'])
            self.assertNotIn('T12:34:56+00:00', summary['note'])
            self.assertRegex(summary['note'], r'\d{2}:\d{2} (AM|PM)')
            self.assertIn('Cached quotes were used as of', summary['note'])

    def test_executive_summary_names_the_workbook_pricing_source(self):
        from unittest import mock

        from openpyxl import Workbook

        from src.planning_engines import project
        from src.plan_config import ensure_engine_config
        from src.reporting import sheets_allocation_helpers as sah
        from src.reporting.sheets_summary_builder import build_sheet_executive_summary
        from tests.golden_pricing import FROZEN_GOLDEN_MASTER_PRICES, frozen_holdings_prices

        c = ensure_engine_config(self._config(), source='test')
        ws = Workbook().active
        with frozen_holdings_prices(FROZEN_GOLDEN_MASTER_PRICES), \
                mock.patch.object(sah, 'pricing_source_summary', return_value={'category': 'LIVE'}):
            build_sheet_executive_summary(ws, c, project(c), {})
        cells = [str(v) for row in ws.iter_rows(values_only=True) for v in row if v not in (None, '')]
        label = 'LIVE — provider quote(s) used during workbook build'
        self.assertIn('Workbook Pricing Source', cells)
        self.assertIn(label, cells)
        self.assertTrue(any(v.startswith(f'Workbook pricing source: {label}.') for v in cells))

    def _unrepresented_bonds_trades(self, holdings):
        """A one-account fixture whose 50% Bonds target has no holding (an unrepresented sleeve), sized by the
        account-level heuristic rebalancer with every quote at $100."""
        from unittest import mock

        from src.reporting import sheets_allocation_helpers as sah

        etfs = ap.ETF_CANDIDATES
        bucket_map = {s: b for b, syms in etfs.items() for s in syms if b != 'Cash'}
        cfg = {'trade_optimizer_mode': 'HEURISTIC', 'cash_target_pct': 0.0,
               'account_registry': [{'id': 'IRA_A', 'tax': 'pre_tax'}]}
        with mock.patch.object(sah, 'fetch_price', return_value=100.0):
            out = sah._plan_rebalancing_trades(
                bucket_map, {'International': 0.5, 'Bonds': 0.5}, etfs, {'IRA_A': holdings},
                {'International': 1.0}, cfg, 100000.0, ['Bonds'], '')
        return [t for t in out[2] if t['bucket'] == 'Bonds']

    def test_rebalancing_collapses_unrepresented_sleeves_to_one_etf_per_account(self):
        bond_trades = self._unrepresented_bonds_trades({'VEA': 1000.0})
        self.assertEqual(len(bond_trades), 1, bond_trades)  # one ETF, not BND/AGG/SCHZ starter positions
        (buy,) = bond_trades
        self.assertEqual((buy['action'], buy['sym'], buy['amount']), ('BUY', 'BND', 50000))
        self.assertIn('single ETF selected for this account', buy['note'])

    def test_rebalancing_keeps_the_sleeve_etf_the_account_already_holds(self):
        bond_trades = self._unrepresented_bonds_trades({'VEA': 990.0, 'AGG': 10.0})
        self.assertEqual({t['sym'] for t in bond_trades}, {'AGG'}, bond_trades)

    def test_workbook_pricing_source_label_names_the_category(self):
        from unittest import mock

        from src.reporting import sheets_allocation_helpers as sah

        cases = [
            ({'category': 'CACHE', 'cache_as_of_local': '06/09/2026 07:34 AM'}, 'CACHE — as of 06/09/2026 07:34 AM'),
            ({'category': 'LIVE'}, 'LIVE — provider quote(s) used during workbook build'),
            ({'category': 'OFFLINE', 'pricing_mode': 'LIVE'}, 'OFFLINE — cost-basis/cash fallback pricing (configured mode: LIVE)'),
        ]
        for summary, label in cases:
            with mock.patch.object(sah, 'pricing_source_summary', return_value=summary):
                self.assertEqual(sah._workbook_pricing_source_label()[0], label)


if __name__ == '__main__':
    unittest.main()
