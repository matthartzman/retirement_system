from __future__ import annotations

from tests.plan_fixture import plan_config
from tests._decomp_dashboard import dashboard_js_text
import unittest
from pathlib import Path

from src.data_io import parse_client

ROOT = Path(__file__).resolve().parents[1]

from conftest import TEST_INPUT_DIR


class AllocationTableAndLoadPathTests(unittest.TestCase):
    def test_ui_first_allocation_table_has_target_and_existing_asset_source_dropdown(self):
        html = dashboard_js_text()  # the frontend source; index.html's test-only component manifest is gone (CODE-02)
        self.assertIn('Asset-class allocation policy', html)
        self.assertIn('<th>Subcategory</th><th>Asset class</th><th>Selection</th><th>User Target %</th><th>Existing asset/source credited to this class</th>', html)
        self.assertIn('targetPctInput', html)
        self.assertIn('alternateAssetSourceOptions', html)
        self.assertIn('Guaranteed income + note receivable', html)
        self.assertIn('Home Equity', html)
        self.assertIn('Cash / checking', html)
        self.assertIn('assetCategory(asset)', html)

    def test_cash_target_and_existing_asset_credits_parse_from_first_table(self):
        cfg = plan_config()
        self.assertAlmostEqual(cfg['cash_target_pct'], cfg['allocation_target_pct']['Cash'], places=8)
        self.assertIn(cfg['allocation_source_target_class']['Guaranteed income + note receivable'], {'Bonds', 'Short-Term Bonds', 'TIPS', 'Municipal Bonds'})
        self.assertEqual(cfg['allocation_source_target_class']['Home Equity'], 'REITs')
        self.assertTrue(cfg['allocation_coverage']['social_security_satisfies_fixed_income_target'])
        self.assertTrue(cfg['allocation_coverage']['pension_satisfies_fixed_income_target'])
        self.assertTrue(cfg['allocation_coverage']['annuities_satisfy_fixed_income_target'])
        self.assertTrue(cfg['allocation_coverage']['note_receivable_satisfies_fixed_income_target'])
        self.assertTrue(cfg['allocation_coverage']['home_equity_satisfies_reit_target'])

    def test_load_existing_plan_data_prompts_for_editable_server_path(self):
        server = (ROOT / 'src' / 'server' / 'plan_routes.py').read_text(encoding='utf-8')
        # The "Import Plan Data CSV set" / "Browse..." markup these lines used to check existed only in index.html's
        # test-only component manifest (deleted, CODE-02); no page renders it. The server route below is what remains.
        # System review 4.5: the previous assertion here checked for
        # "Server-side path loading is disabled in local-only package" --
        # dead-branch messaging gated on cfg.app_mode == "SAAS", which could
        # never be true (VALID_APP_MODES = {LOCAL}) and so could never
        # actually reach a user. The real, reachable restriction for this
        # local-only package is the allowlist check below: unrestricted from
        # loopback, allowlisted-roots-only when the dashboard is exposed
        # beyond loopback (e.g. on a home LAN).
        self.assertIn('local_plan_data_roots allowlist', server)


if __name__ == '__main__':
    unittest.main()
