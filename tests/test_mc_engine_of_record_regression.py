"""The displayed Monte Carlo headline uses the exact engine below about 95% or on a shortfall.

Owner decision R1214 W0-03 (2026-12-16): option A now, option B (funded-as-asked replay)
later. A plan whose fast headline earns the tolerance label keeps the fast result; any
other plan is re-run on the exact scalar engine, which then supplies the headline.
"""
from __future__ import annotations

import contextlib
import io

from src import planning_engines as pe
from src.governance import model_risk_rating
from tests.golden_pricing import frozen_holdings_prices
from tests.paired_path_harness import build_config

N = 40
SEED = 11


def _of_record(shape: str) -> dict:
    with frozen_holdings_prices():
        c = build_config(shape, "fill_to_bracket", N)
        with contextlib.redirect_stdout(io.StringIO()):
            return pe.monte_carlo_of_record(c, n_sims=N, seed=SEED)


def test_funded_plan_keeps_the_fast_engine():
    result = _of_record("baseline_balanced_couple")
    assert result["mc_approximation_status"] == "TOLERANCE_BOUNDED"
    assert "mc_exact_escalation" not in result


def test_plan_in_shortfall_is_rerun_on_the_exact_engine():
    result = _of_record("pressure:0.6:150000")
    assert result["mc_engine"] == "exact_scalar"
    assert result["mc_approximation_status"] == "EXACT"
    escalation = result["mc_exact_escalation"]
    assert escalation["reason"] == "BASE_PLAN_SHORTFALL"
    # The fast engine reads optimistic for this shape (WI-036); the exact figure is the lower one.
    assert result["success_rate"] < escalation["vectorized_success_rate"]
    # Fields only the fast engine computes are kept and named.
    assert "sustainable_spending_solve" in result
    assert "sensitivity" in result["mc_fast_engine_fields"]
    assert "sustainable_spending_solve" in result["mc_fast_engine_fields"]
    assert result["terminal_measured_at"] == "second_death"
    assert model_risk_rating(result)["label"] == "Exact scalar Monte Carlo (engine of record for this plan)"


def test_exact_mode_plan_is_not_run_twice(monkeypatch):
    calls = []
    real = pe.monte_carlo_exact_scalar
    monkeypatch.setattr(pe, "monte_carlo_exact_scalar", lambda *a, **k: calls.append(1) or real(*a, **k))
    with frozen_holdings_prices():
        c = build_config("pressure:0.6:150000", "fill_to_bracket", 10)
        c["mc_engine_mode"] = "exact_scalar"
        with contextlib.redirect_stdout(io.StringIO()):
            result = pe.monte_carlo_of_record(c, n_sims=10, seed=SEED)
    assert result["mc_engine"] == "exact_scalar"
    assert "mc_exact_escalation" not in result
    assert len(calls) == 1
