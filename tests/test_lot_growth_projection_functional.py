"""The lot growth index inside the projection: balances and lots grow together, and every reader of a lot's
value sees the year's price (design 2026-12-03)."""
from __future__ import annotations

import copy

import pytest

from src import after_tax, gain_harvest, tlh
from src.core import LotEngine, TaxLot
from src.engine_kernels import apply_end_of_year_growth
from src.lot_growth import record_growth
from src.planning_engines import _clone_for_mc, project
from tests.plan_fixture import make_plan


def _c(*, reinvest=False, setting=None, basis=600.0):
    lots = {"t": {"AAA": [TaxLot("AAA", 100.0, basis, "2020-01-01")]}}
    c = {"invest_ids": ["t", "ira"], "taxable_ids": ["t"], "ret": 0.10, "lots_by_account": lots,
         "lot_engine": LotEngine(lots, {"AAA": 10.0}),
         "account_taxable_income_assumptions": {"t": {"total_distribution_yield": 0.02,
                                                      "reinvest_dividends": reinvest}}}
    if setting:
        c["lot_growth"] = setting
    return c


def _grow(c, bal, year=2026, deposits=None, basis_free=None):
    result = apply_end_of_year_growth(c, bal, year=year)
    record_growth(c, year, result, deposits or {}, basis_free or {})


def test_the_lot_grows_at_the_price_return_while_dividends_stay_in_cash():
    c, bal = _c(), {"t": 1000.0, "ira": 1000.0}
    _grow(c, bal)
    engine = c["lot_engine"]
    assert engine.price_for("t", "AAA", 2027) == pytest.approx(10.8)       # 10% return less 2% yield
    assert engine.price_for("ira", "AAA", 2027) == 10.0                    # taxable accounts only
    assert bal["t"] == pytest.approx(1080.0 + 20.0)                        # lot value plus the cash dividend
    rec = engine.gain_on_withdrawal_detail("t", 540.0, current_year=2027)[0]
    assert (rec["basis"], rec["gain"]) == (pytest.approx(300.0), pytest.approx(240.0))


def test_reinvested_dividends_keep_lots_equal_to_the_balance():
    c, bal = _c(reinvest=True), {"t": 1000.0}
    _grow(c, bal)
    engine = c["lot_engine"]
    value = sum(lot.qty for lot in engine.lots["t"]["AAA"]) * engine.price_for("t", "AAA", 2027)
    assert value == pytest.approx(bal["t"]) == pytest.approx(1100.0)
    assert sum(lot.cost_basis for lot in engine.lots["t"]["AAA"]) == pytest.approx(620.0)


def test_a_deposit_becomes_a_lot_but_a_basis_free_one_does_not():
    c, bal = _c(), {"t": 1700.0}
    _grow(c, bal, deposits={"t": 700.0}, basis_free={"t": 500.0})
    assert [round(lot.cost_basis) for lot in c["lot_engine"].lots["t"]["AAA"]] == [600, 200]


def test_the_flat_setting_keeps_todays_prices():
    c, bal = _c(setting="flat", reinvest=True), {"t": 1000.0}
    _grow(c, bal, deposits={"t": 100.0})
    engine = c["lot_engine"]
    assert engine.price_for("t", "AAA", 2027) == 10.0
    assert len(engine.lots["t"]["AAA"]) == 1


def test_harvest_selection_sees_the_grown_price():
    c = _c(basis=1050.0)
    assert tlh.select_harvest_lots(c, 2026, min_loss_dollars=1.0, min_loss_pct=0.0)
    _grow(c, {"t": 1000.0})
    assert tlh.select_harvest_lots(c, 2027, min_loss_dollars=1.0, min_loss_pct=0.0) == []
    gain = gain_harvest.select_gain_harvest_lots(c, 2027, headroom=1e9)
    assert [round(g["gain"], 2) for g in gain] == [30.0]


def test_terminal_basis_ratio_uses_the_price_after_the_last_year():
    c = _c()
    _grow(c, {"t": 1000.0})
    assert after_tax._lot_mv_basis_for_account(c, "t", 2027) == (pytest.approx(1080.0), pytest.approx(600.0))


def test_a_monte_carlo_clone_harvests_its_own_lots():
    clone = _clone_for_mc(_c())
    assert clone["lots_by_account"] is clone["lot_engine"].lots


@pytest.fixture(scope="module")
def sample_config(tmp_path_factory):
    plan = make_plan(tmp_path_factory.mktemp("lotgrowth") / "ws")
    mp = pytest.MonkeyPatch()
    mp.setenv("RETIREMENT_SYSTEM_WORKSPACE_ROOT", str(plan.root))
    for var in ("RETIREMENT_SYSTEM_PLAN_DB", "RETIREMENT_SYSTEM_CONFIG_FILE"):
        mp.delenv(var, raising=False)
    try:
        from src.active_plan import active_plan_data
        from src.report_compute import prepare_config_from_sectioned_data
        yield prepare_config_from_sectioned_data(active_plan_data(), "", optimize_roth=False, skip_live_pricing=True)
    finally:
        mp.undo()


def _run(c, setting):
    c2 = copy.deepcopy(c)
    c2["lot_growth"] = setting
    c2["_record_lot_sales"] = True
    rows = project(c2)
    return c2, rows, c2.pop("_lot_sale_events", [])


def test_the_plan_row_defaults_to_account_growth(sample_config):
    assert sample_config["lot_growth"] == "account"


def test_later_years_realize_more_gain_per_dollar_and_the_first_year_is_unchanged(sample_config):
    _, flat_rows, flat = _run(sample_config, "flat")
    grown_c, grown_rows, grown = _run(sample_config, "account")

    def share(events, years):
        sales = [e for e in events if e["reason"] == "withdrawal" and e["year"] in years]
        return sum(e["gain"] for e in sales) / sum(e["amount"] for e in sales)

    start = sample_config["plan_start"]
    first = {e["year"] for e in flat}
    assert share(grown, {min(first)}) >= share(flat, {min(first)}) - 1e-9
    assert [e for e in grown if e["year"] == start] == [e for e in flat if e["year"] == start]
    assert share(grown, first - {start}) > share(flat, first - {start})
    taxable = grown_c["taxable_ids"]
    assert any(grown_c["lot_engine"].growth_index(a, "AAA", start + 2) > 1.0 for a in taxable)


def test_a_second_run_on_the_same_engine_starts_from_todays_prices(sample_config):
    c2, rows, _ = _run(sample_config, "account")
    bought = [lot for _, _, lot in c2["lot_engine"]._bought]
    assert bought
    project(c2)
    still_held = [lot for syms in c2["lot_engine"].lots.values() for lots in syms.values() for lot in lots]
    assert not any(old is lot for old in bought for lot in still_held)
