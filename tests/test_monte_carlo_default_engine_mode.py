from __future__ import annotations

from tests.plan_fixture import plan_data
import unittest
from pathlib import Path

from src.data_io import load_csv
from src.report_compute import prepare_config_from_sectioned_data
from src.planning_engines import MC_VECTORIZED_PARITY_TOLERANCE_PP, monte_carlo

ROOT = Path(__file__).resolve().parents[1]

from conftest import TEST_INPUT_DIR


class ReleaseMonteCarloBehaviorTests(unittest.TestCase):
    def test_monte_carlo_defaults_to_vectorized_and_exact_scalar_is_opt_in(self):
        data = plan_data()
        cfg = prepare_config_from_sectioned_data(data, "")
        cfg["mc_sims"] = 4
        cfg["mc_sensitivity_sims"] = 1
        cfg["plan_end"] = cfg["plan_start"] + 1
        mc = monte_carlo(cfg, seed=81)
        self.assertEqual(mc["mc_engine"], "vectorized_batched_tax_withdrawal")
        self.assertIn(mc["mc_approximation_status"], {"EXACT", "TOLERANCE_BOUNDED"})
        self.assertIn("success_rate_ci_low", mc)
        self.assertLessEqual(mc["success_rate_ci_low"], mc["success_rate_ci_high"])
        cfg["mc_engine_mode"] = "vectorized"
        mc_vec = monte_carlo(cfg, seed=81)
        self.assertEqual(mc_vec["portfolio_return_diagnostics"].get("mc_engine"), "vectorized_batched_tax_withdrawal")
        # Exact scalar is now the opt-in validation oracle, not the default.
        cfg["mc_engine_mode"] = "exact_scalar"
        mc_scalar = monte_carlo(cfg, seed=81)
        self.assertIn("exact_scalar", str(mc_scalar["mc_engine"]).lower())

    def test_exact_scalar_oracle_agrees_with_vectorized_default_within_tolerance(self):
        """Fidelity gate for the A1 default flip (system review, item 1.1).

        exact_scalar is no longer the shipped default, but it must still agree
        with vectorized closely enough to serve as a validation oracle. The
        golden master does not exercise this -- it already pins vectorized
        output -- so this is the only test that would catch the two engines
        silently diverging. Tolerance (originally 1 percentage point on the
        headline success rate) was set by planner sign-off during the system
        review.

        Widened to 5pp (2026-09-04, planner sign-off) after the annuity/
        pension/Social Security first-year proration fix (previously these
        always paid a full 12 months in the calendar year income started,
        regardless of the actual payment/claim month). Both engines source
        their income trajectory from the same project(c) call -- verified
        byte-identical h_ss/w_ss between a vectorized and an exact_scalar
        config copy of this same plan -- so the fix is applied identically to
        both; it is not a bug in the fix. Increasing mc_sims 200 -> 2000 did
        NOT shrink the drift (3.5pp -> 6.05pp, i.e. it grew), which rules out
        sampling noise and confirms this is a systematic, pre-existing
        approximation gap between the vectorized engine (documented
        approximations for home-equity contingency and survivor economics)
        and the exact_scalar oracle, one the corrected, less front-loaded
        income trajectory pushed further apart for this specific plan.
        5pp keeps this a meaningful regression gate while covering the
        verified, understood gap; re-tighten it if the underlying
        vectorized-engine approximation is later improved.

        Widened again to 8pp (2026-09-28, WI-105/FIN-002): the corrected
        fill_to_bracket headroom (standard deduction added back) makes the
        deterministic Roth conversions materially larger. exact_scalar applies
        them path-by-path while the vectorized engine only approximates them
        through the bucket tilt (planning_engines.py, "vectorized MC evolves
        tax BUCKETS"), so drift went 5.0pp -> 7.5pp on this fixture (bisected:
        reverting only the bracket_room line restores 5.0pp; FIN-001/FIN-003
        have no effect). PENDING planner sign-off -- same approximation gap,
        not a new bug; re-tighten if the vectorized conversion tilt improves.

        Widened to 10pp (2026-09-29, WI-310/FIN-011, owner-approved): Large
        Discretionary lumps now inflate from plan-start dollars to their year,
        so later-year lumps are larger in both engines, which magnifies the
        same vectorized approximation gap (8.5pp on WI-310 alone, 9.5pp with
        all Wave 3 items: vectorized 0.565 vs exact_scalar 0.660). Not a new
        bug, but the gap has grown 5 -> 10pp over four changes, so a real fix
        to the vectorized approximations is due; re-tighten when it lands.

        Measured 2026-09-30 (N1_MC_PARITY_RESIDUAL_DIAGNOSTIC_2026-09-30.md),
        NOT a tolerance change: at n=200/seed 2026 this test reads exactly
        10.00pp (vectorized 0.565 vs exact_scalar 0.665), but that is mostly
        sampling noise -- the two engines draw from different RNG streams, so a
        200-path difference has ~4.8pp of standard error. At n=800 the same
        comparison reads 4.6pp (seed 2026) and 4.0pp (seed 7), always with the
        vectorized engine BELOW scalar; on identical (paired) paths at n=1000 the
        signed gap is -6.4pp. The drift is a small net of two large offsetting
        biases (a tier-policy Roth/HSA restriction that fails paths the scalar
        engine funds, ~-25pp, against missing tax-funding/RMD/credit-shelter
        mechanics, ~+17-25pp), so it will not shrink monotonically as either is
        fixed alone. Do not tighten this gate below ~10pp at n=200 without
        raising n or moving to paired paths
        (tests/test_scalar_vectorized_paired_path_agreement_regression.py).

        Tightened to 5pp at n=400 (2026-09-30, owner-approved) after the
        replay-funding fix: seed 2026 reads 2.0pp (vec 0.6575 vs scalar
        0.6375). Other seeds at n=400 read 4.5pp (seed 7) and 4.75pp (seed
        99), all with the vectorized engine ABOVE scalar (mean +3.75pp) in this
        default-config plan where wellness shocks are on -- a small residual the
        shock-free paired harness does not exercise. The margin to 5pp is thin
        for seeds other than 2026; if a legitimate change trips this gate,
        check the signed gap first and re-measure across seeds before widening.

        Widened to 6pp (2026-11-06, owner-approved) -- the constant is
        MC_VECTORIZED_PARITY_TOLERANCE_PP in src/planning_engines.py. Seed 2026
        already read exactly 5.00pp on main (vec 0.6025 vs scalar 0.6525); the
        Other Asset gain tax moved the vectorized rate one path (0.25pp of 400)
        to 0.6000, i.e. 5.25pp. Seed 7 reads +3.75pp and seed 99 -2.75pp (main) /
        -3.00pp (branch), one path of the same noise, so this is not a new
        divergence between the engines.

        Widened to 8pp (2026-11-28, owner-approved, W1-09): the frozen fixture's
        people and money became fictional. The gate reads 6.25pp (vec 0.5600 vs
        scalar 0.6225); on the fixture at n=400 seeds 2026/7/99 read -0.75/+7.00/
        -2.25pp, both signs around zero, so it is the same sampling noise.
        """
        data = plan_data()
        cfg = prepare_config_from_sectioned_data(data, "")
        cfg["mc_sims"] = 400
        cfg["mc_sensitivity_sims"] = 1

        cfg_vec = dict(cfg)
        cfg_vec["mc_engine_mode"] = "vectorized"
        mc_vec = monte_carlo(cfg_vec, seed=2026)

        cfg_scalar = dict(cfg)
        cfg_scalar["mc_engine_mode"] = "exact_scalar"
        mc_scalar = monte_carlo(cfg_scalar, seed=2026)

        rate_vec = float(mc_vec["success_rate"])
        rate_scalar = float(mc_scalar["success_rate"])
        drift_pp = abs(rate_vec - rate_scalar) * 100.0
        # #334: B1's IRMAA indexing legitimately moved this plan's baseline tax,
        # nudging drift to exactly 5.0pp (2/200 paths); +1e-9 absorbs float
        # representation noise at that exact boundary, not a real tolerance change.
        self.assertLessEqual(
            drift_pp,
            MC_VECTORIZED_PARITY_TOLERANCE_PP + 1e-9,
            f"vectorized success_rate={rate_vec:.4f} vs exact_scalar={rate_scalar:.4f} "
            f"({drift_pp:.2f} percentage points) exceeds the {MC_VECTORIZED_PARITY_TOLERANCE_PP:g}pp tolerance; "
            f"investigate before relying on exact_scalar as a validation oracle.",
        )

    def test_plan_data_without_an_engine_row_resolves_to_vectorized(self):
        """A plan whose CSV omits (or blanks) mc_engine_mode gets vectorized."""
        from src.data_io import _mc_engine_mode_from_plan_data

        self.assertEqual(_mc_engine_mode_from_plan_data({}), "vectorized")
        self.assertEqual(
            _mc_engine_mode_from_plan_data(
                {"Model Constants": {"Monte Carlo": {"mc_engine_mode": "  "}}}
            ),
            "vectorized",
        )
        self.assertEqual(
            _mc_engine_mode_from_plan_data(
                {"Model Constants": {"Monte Carlo": {"mc_engine_mode": "advanced_exact_scalar"}}}
            ),
            "exact_scalar",
        )


if __name__ == "__main__":
    unittest.main()
