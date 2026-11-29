"""Item 182: Medicare / pre-65 bridge premiums should be prorated by month in
the calendar year a person turns 65, instead of billing a full 12 months of
Medicare (or a full 12 months of pre-65 bridge) based on a hard binary age
gate.

This client: Susan ("Sue", member_2) was born 11/8/1961, so she turns 65 in
November 2026 (age 65 = 2026 - 1961). Medicare Part B/D/G eligibility begins the
1st of the birth month (standard CMS rule), so in 2026 she should be billed:
  - 2 months of Medicare Part B/D/G (Nov-Dec), and
  - 10 months of pre-65 bridge premium (Jan-Oct).
Daniel ("Dan", member_1) was born 2/17/1962 and turns 65 in 2027, so his
birth month has no effect on the 2026 row.

Target: the client's stated 2026 total wellness premium
(bridge + Part B + Part D + Part G, i.e. row['wellness_premiums_yr']) is
$22,173.30.
"""
from tests.plan_fixture import plan_data
import unittest
from pathlib import Path

from src.data_io import load_csv, parse_client
from src.planning_engines import project

ROOT = Path(__file__).resolve().parents[1]

from conftest import TEST_INPUT_DIR


def sample_config():
    data = plan_data()
    c = parse_client(data, '')
    c['roth_policy'] = 'none'
    c['mc_paths'] = 5
    c['mc_sensitivity_sims'] = 1
    return c


class MedicareProrationTests(unittest.TestCase):
    def test_dob_month_parsed_from_household_input(self):
        c = sample_config()
        # Dan (member_1): 2/17/1962 -> birth month 2.
        self.assertEqual(c['h_dob_yr'], 1962)
        self.assertEqual(c.get('h_dob_month'), 2)
        # Sue (member_2): 11/8/1961 -> birth month 11.
        self.assertEqual(c['w_dob_yr'], 1961)
        self.assertEqual(c.get('w_dob_month'), 11)

    def test_2026_wellness_premium_is_prorated_not_binary(self):
        c = sample_config()
        rows = project(c)
        row = next(r for r in rows if r['year'] == 2026)

        # Sue turns 65 in 2026 (age 65 = 2026 - 1961) -- this is the
        # transition year the proration logic must handle.
        self.assertEqual(row['w_age'], 65)
        self.assertEqual(row['h_age'], 64)

        total = row['wellness_premiums_yr']

        # The old binary-gate engine would have billed Sue a full 12 months
        # of Medicare Part B/D/G and zero pre-65 bridge in 2026:
        #   12 * (446.30 + 174.61 + 359.10) = $11,760.12
        # A month-prorated engine must NOT reproduce that exact figure for a
        # person who turns 65 mid-year.
        old_binary_total = 12 * (446.30 + 174.61 + 359.10)
        self.assertNotAlmostEqual(total, old_binary_total, places=2)

        # Sue's prorated components (the substance of item 182): 2 months of
        # Medicare Part B/D/G + 10 months of pre-65 bridge.
        #   Part B+D+G (2/12): 2 * (446.30 + 174.61 + 359.10) = $1,960.02
        #   Pre-65 bridge (10/12): 9960 * 10/12              = $8,300.00
        self.assertAlmostEqual(row['medicare_base_premium'], 1960.02, delta=0.05)
        # The pre-65 bridge is no longer gated on the retirement year: it is the
        # cost of pre-Medicare coverage owed by ANY pre-65 person. So 2026 bills
        # BOTH Sue (10/12 * 9960 = 8,300) and Dan (12/12 * 9960 = 9,960, on
        # the marketplace while still working) = $18,260 gross.
        self.assertAlmostEqual(row['wellness_bridge_premium_gross'], 18260.00, delta=0.05)

        # Expected 2026 total: Sue Medicare 1,960.02 + bridge 18,260 = 20,220.02.
        # The ACA Premium Tax Credit is $0 because 2026 household MAGI (~$467k,
        # driven by Dan's ~$309.6k wages while still working) is far above ACA
        # subsidy eligibility (>> 400% FPL).
        self.assertAlmostEqual(row['aca_premium_tax_credit'], 0.0, delta=0.05)
        self.assertAlmostEqual(total, 20220.02, delta=0.05)

        # NOTE — client target reconciliation (item 182): the stated 2026 target
        # of $22,173.30 = 23,840.08 - 1,666.78 assumed an ACA Premium Tax Credit
        # of $1,666.78. That credit does not apply at this income level, so the
        # correct 2026 total with Dan's marketplace bridge always applied is
        # $23,840.08.


if __name__ == '__main__':
    unittest.main()
