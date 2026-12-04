"""Four lot-accounting gaps found while building the lot growth index (PR 579).

1. Harvest trading costs left the account but not the ACCOUNT_RECON roll-forward.
2. Lots stayed under the deceased member's account id after a death transition.
3. Highest-cost-first compared cost per share across symbols (meaningless between a $10 and a $100 stock).
4. A withdrawal from an underwater lot realized no loss.
"""
from __future__ import annotations

import copy

import pytest

from src.core import LotEngine, TaxLot
from src.parsing.validation import validate_projection
from src.planning_engines import apply_death_transition, project
from src.projection_stages.withdrawal_cascade_investment_tax import _realize_taxable_gain
from src.reporting.sheets_qc_reference import account_reconciliation_rows
from tests.plan_fixture import make_plan


def _engine(lots, prices, method="HIFO"):
    return LotEngine(lots, prices, fallback_gain_fraction=0.5, method=method)


# ── (3) highest cost first is by basis per dollar of value ────────────────────

def test_hifo_ranks_lots_across_symbols_by_basis_per_dollar_not_per_share():
    lots = {"t": {"BIG": [TaxLot("BIG", 10.0, 500.0, "2020-01-01")],     # $50/share on a $100 stock: 50% basis
                  "SML": [TaxLot("SML", 100.0, 900.0, "2020-01-01")]}}    # $9/share on a $10 stock: 90% basis
    recs = _engine(lots, {"BIG": 100.0, "SML": 10.0}).gain_on_withdrawal_detail("t", 500.0, current_year=2026)
    assert [r["symbol"] for r in recs] == ["SML"]            # the 90%-basis lot realizes less gain per dollar sold
    assert recs[0]["gain"] == pytest.approx(50.0)


def test_the_same_symbol_keeps_cost_per_share_order():
    lots = {"t": {"X": [TaxLot("X", 10.0, 500.0, "2020-01-01"), TaxLot("X", 10.0, 900.0, "2021-01-01")]}}
    recs = _engine(lots, {"X": 100.0}).gain_on_withdrawal_detail("t", 1000.0, current_year=2026)
    assert [r["basis"] for r in recs] == [pytest.approx(900.0)]


# ── (4) losses on ordinary withdrawals are realized ──────────────────────────

def _underwater():
    return _engine({"t": {"X": [TaxLot("X", 10.0, 1500.0, "2020-01-01")]}}, {"X": 100.0})   # $1,000 lot, $1,500 basis


def test_a_sale_from_an_underwater_lot_reports_a_negative_gain():
    e = _underwater()
    recs = e.gain_on_withdrawal_detail("t", 500.0, current_year=2026)
    assert recs[0]["gain"] == pytest.approx(-250.0)
    assert e.gain_on_withdrawal("t", 500.0, current_year=2026, mutate=False)[0] == pytest.approx(-250.0)


def test_realize_taxable_gain_separates_gains_from_losses():
    lots = {"t": {"A": [TaxLot("A", 10.0, 1500.0, "2020-01-01")],         # $1,000 lot, $500 loss
                  "B": [TaxLot("B", 10.0, 400.0, "2020-01-01")]}}         # $1,000 lot, $600 gain
    c = {"lot_engine": _engine(lots, {"A": 100.0, "B": 100.0})}
    r = _realize_taxable_gain(c, {}, 2026, {"t": 2000.0})
    gain, loss = r.lt_gain, r.lt_loss
    assert (gain, loss) == (pytest.approx(600.0), pytest.approx(500.0))


# ── (2) lots follow the account at a death transition ────────────────────────

def _registry():
    return [{"id": "A_Trust", "owner_idx": 0, "tax": "taxable", "acct_type": "trust"},
            {"id": "B_Trust", "owner_idx": 1, "tax": "taxable", "acct_type": "trust"}]


def _death_config(engine):
    return {"household_size": 2, "members": [{"name": "Alex"}, {"name": "Blair"}], "h_nick": "Alex", "w_nick": "Blair",
            "h_death_yr": 2040, "w_death_yr": 2050, "basis_step_up_at_death": False,
            "basis_step_up_property_regime": "COMMON_LAW", "account_registry": _registry(), "account_titling": {},
            "lot_engine": engine, "lots_by_account": engine.lots, "taxable_ids": ["A_Trust", "B_Trust"]}


def _two_accounts():
    lots = {"A_Trust": {"X": [TaxLot("X", 10.0, 400.0, "2020-01-01")]},
            "B_Trust": {"X": [TaxLot("X", 20.0, 1000.0, "2021-01-01")]}}
    return _engine(lots, {"X": 100.0})


def test_the_survivor_inherits_the_decedents_lots_at_the_same_value():
    e = _two_accounts()
    e.record_year_end("A_Trust", 2039, price_return=0.10)     # the decedent's account grew 10%
    e.record_year_end("B_Trust", 2039, price_return=0.20)     # the survivor's grew 20%
    value_before = e.price_for("A_Trust", "X", 2040) * 10.0
    balance = {"A_Trust": value_before, "B_Trust": 2400.0}
    apply_death_transition(_death_config(e), balance, 2040, h_alive=False, w_alive=True, basis_free={})
    assert balance["A_Trust"] == 0.0 and balance["B_Trust"] == pytest.approx(2400.0 + value_before)
    assert not e._has_lots("A_Trust")
    assert sum(lot.cost_basis for lot in e.lots["B_Trust"]["X"]) == pytest.approx(1400.0)       # basis never moves
    held = sum(lot.qty for lot in e.lots["B_Trust"]["X"]) * e.price_for("B_Trust", "X", 2040)
    assert held == pytest.approx(balance["B_Trust"])                                            # lots equal the balance


def test_a_second_death_consolidates_lots_into_the_estate_account():
    e = _two_accounts()
    c = _death_config(e)
    c.update(h_death_yr=2030, w_death_yr=2040)
    balance = {"A_Trust": 1000.0, "B_Trust": 2000.0}
    apply_death_transition(c, balance, 2040, h_alive=False, w_alive=False, basis_free={})
    held = [(a, round(sum(lot.cost_basis for ls in syms.values() for lot in ls))) for a, syms in e.lots.items()
            if e._has_lots(a)]
    assert len(held) == 1 and held[0][1] == 1400


# ── (1) harvest trading costs foot in the account roll-forward ───────────────

@pytest.fixture(scope="module")
def harvest_rows(tmp_path_factory):
    plan = make_plan(tmp_path_factory.mktemp("lotfix") / "ws")
    mp = pytest.MonkeyPatch()
    mp.setenv("RETIREMENT_SYSTEM_WORKSPACE_ROOT", str(plan.root))
    for var in ("RETIREMENT_SYSTEM_PLAN_DB", "RETIREMENT_SYSTEM_CONFIG_FILE"):
        mp.delenv(var, raising=False)
    try:
        from src.active_plan import active_plan_data
        from src.report_compute import prepare_config_from_sectioned_data
        c = prepare_config_from_sectioned_data(active_plan_data(), "", optimize_roth=False, skip_live_pricing=True)
        c = copy.deepcopy(c)
        acct = c["taxable_ids"][0]
        symbol = next(s for s, ls in c["lots_by_account"][acct].items() if ls and c["lot_engine"].prices.get(s))
        c["lots_by_account"][acct][symbol].append(TaxLot(symbol, 1000.0, 1000.0 * c["lot_engine"].prices[symbol] * 1.5,
                                                         "2024-06-01"))
        c.update(tlh_policy="apply", tlh_transaction_cost_bps=50.0, tlh_min_loss_dollars=500.0,
                 tlh_min_loss_pct=0.0, tlh_annual_ceiling=0.0,
                 gain_harvest_policy="apply", gain_harvest_transaction_cost_bps=50.0)
        yield c, project(c)
    finally:
        mp.undo()


def test_harvest_costs_do_not_break_the_account_roll_forward(harvest_rows):
    c, rows = harvest_rows
    cost = sum(float(r.get("tlh_transaction_cost", 0) or 0) + float(r.get("gain_harvest_transaction_cost", 0) or 0)
               for r in rows)
    assert cost > 50.0, "the scenario must actually pay a trading cost"
    assert [f for f in validate_projection(rows, c) if f[2] == "ACCOUNT_RECON"] == []
    recs, max_abs_delta = account_reconciliation_rows(c, rows)
    assert max_abs_delta < 10
    assert any(r["trading_costs"] > 0 for r in recs)


def test_the_row_ledger_records_what_left_each_account(harvest_rows):
    """The ledger holds what the account actually paid. The injected lot is not backed by balance, so once an
    account is empty a harvest cannot be charged to it: the ledger never exceeds the cost, and is the whole cost
    while the account can pay it."""
    _, rows = harvest_rows
    charged = 0.0
    for r in rows:
        paid = float(r.get("tlh_transaction_cost", 0) or 0) + float(r.get("gain_harvest_transaction_cost", 0) or 0)
        ledger = sum((r.get("_account_trading_costs") or {}).values())
        assert ledger <= paid + 1e-6
        charged += ledger
    first = next(r for r in rows if r.get("_account_trading_costs"))
    assert sum(first["_account_trading_costs"].values()) == pytest.approx(
        float(first.get("tlh_transaction_cost", 0) or 0) + float(first.get("gain_harvest_transaction_cost", 0) or 0))
    assert charged > 50.0


def test_a_loss_realized_by_an_ordinary_withdrawal_reaches_the_capital_loss_pool(harvest_rows):
    c, _ = harvest_rows
    c = copy.deepcopy(c)
    c.update(tlh_policy="off", gain_harvest_policy="off")
    acct = c["taxable_ids"][0]
    symbol = next(s for s, ls in c["lots_by_account"][acct].items() if c["lot_engine"].prices.get(s) and ls)
    c["lots_by_account"][acct][symbol].append(TaxLot(symbol, 500.0, 500.0 * c["lot_engine"].prices[symbol] * 2.0,
                                                     "2024-06-01"))
    rows = project(c)
    assert any(float(r.get("cap_loss_used", 0) or 0) + float(r.get("cap_loss_carryforward", 0) or 0) > 0 for r in rows)
    credited = [r for r in rows if float(r.get("tlh_ordinary_credit", 0) or 0) > 0]
    assert credited, "the scenario must earn an ordinary-income credit"
    for r in credited:                      # the credit is cash the year no longer has to find: it foots to surplus
        bd = r["cashflow_breakdown"]
        in_out = (sum(bd["income"].values()) + sum(bd["draws"].values())
                  - sum(bd["expense"].values()) - sum(bd["tax"].values()))
        assert in_out == pytest.approx(bd["surplus"] - bd["unfunded_gap"], abs=1.0), r["year"]


def test_a_draw_split_into_cent_rounded_lot_pieces_is_not_flagged_as_uncovered():
    """Each lot piece is rounded to the cent, so a draw split over several lots can sit a cent under the draw."""
    from src.draw_forecast import lots_cover_draw
    pieces = [{"amount": 18765.65}, {"amount": 421.09}, {"amount": 0.02}]       # events 18765.6522 + 421.0919 + 0.0228
    assert lots_cover_draw(19186.77, pieces)
    assert not lots_cover_draw(19186.77, pieces[:2])                            # a real 2-cent shortfall still flags
    assert not lots_cover_draw(19200.00, pieces)
