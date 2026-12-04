"""IRC 1222 netting inside the withdrawal cascade: short-term and long-term gains and losses keep their character.

Short-term losses offset short-term gains first, long-term losses long-term gains first, then the buckets net
across; a net loss takes up to $3,000 ($1,500 MFS) off ordinary income, short-term first, and the rest carries
forward by character. The net short-term gain is ordinary income.
"""
from __future__ import annotations

import pytest

from src.core import LotEngine, TaxLot
from src.projection_stages.withdrawal_cascade_investment_tax import (
    _InvestmentTaxState, _net_capital_result, _realize_taxable_gain, _refresh_investment_taxes)
from src.projection_stages.year_state import create_initial_year_state
from src.realized_seed import build_realized_seed

C = {"ltcg_0_top": 98_900.0, "ltcg_15_top": 613_700.0, "plan_start": 2026, "brk_inf": 0.02}


def _net(st_gain=0.0, lt_gain=0.0, st_loss=0.0, lt_loss=0.0, filing="MFJ"):
    return _net_capital_result(st_gain, lt_gain, st_loss, lt_loss, filing)


# ── the pure netting ─────────────────────────────────────────────────────────

def test_short_term_loss_alone_takes_the_ordinary_offset_and_carries_short_term():
    n = _net(st_loss=5_000.0)
    assert (n.ordinary_offset, n.carry_st, n.carry_lt) == (3_000.0, 2_000.0, 0.0)


def test_both_buckets_losing_the_deduction_eats_short_term_first():
    n = _net(st_loss=2_000.0, lt_loss=4_000.0)
    assert (n.ordinary_offset, n.carry_st, n.carry_lt) == (3_000.0, 0.0, 3_000.0)


def test_a_long_term_loss_offsets_a_short_term_gain_across_buckets():
    n = _net(st_gain=1_000.0, lt_loss=6_000.0)
    assert (n.net_st_gain, n.net_lt_gain, n.used_vs_gain) == (0.0, 0.0, 1_000.0)
    assert (n.ordinary_offset, n.carry_st, n.carry_lt) == (3_000.0, 0.0, 2_000.0)


def test_a_short_term_loss_larger_than_the_long_term_gain_leaves_a_short_term_remainder():
    n = _net(lt_gain=1_500.0, st_loss=2_000.0)
    assert (n.net_lt_gain, n.used_vs_gain, n.ordinary_offset, n.carry_st, n.carry_lt) == (0.0, 1_500.0, 500.0, 0.0, 0.0)


def test_losses_net_within_their_own_bucket_before_crossing():
    # ST: +4,000 gain, -1,000 loss = +3,000.  LT: +500 gain, -2,000 loss = -1,500.  Cross-net: ST 1,500 stays ordinary.
    n = _net(st_gain=4_000.0, st_loss=1_000.0, lt_gain=500.0, lt_loss=2_000.0)
    assert (n.net_st_gain, n.net_lt_gain, n.used_vs_gain) == (pytest.approx(1_500.0), 0.0, pytest.approx(3_000.0))
    assert (n.ordinary_offset, n.carry_st, n.carry_lt) == (0.0, 0.0, 0.0)


def test_married_filing_separately_offset_is_half():
    n = _net(lt_loss=4_000.0, filing="MFS")
    assert (n.ordinary_offset, n.carry_lt) == (1_500.0, 2_500.0)


def test_a_single_character_matches_the_old_single_pool():
    # All long-term: gains 10,000, pool 14,000 -> 4,000 left, 3,000 offset, 1,000 carried. Same as one pool.
    n = _net(lt_gain=10_000.0, lt_loss=14_000.0)
    assert (n.net_lt_gain, n.used_vs_gain, n.ordinary_offset, n.carry_lt, n.carry_st) == (0.0, 10_000.0, 3_000.0, 1_000.0, 0.0)


# ── realized lots keep their holding period ──────────────────────────────────

def test_realize_taxable_gain_splits_gains_and_losses_by_holding_period():
    lots = {"t": {"LTG": [TaxLot("LTG", 10.0, 400.0, "2020-01-01")],     # long-term, $600 gain
                  "LTL": [TaxLot("LTL", 10.0, 1500.0, "2020-01-01")],    # long-term, $500 loss
                  "STG": [TaxLot("STG", 10.0, 700.0, "2026-03-01")],     # short-term, $300 gain
                  "STL": [TaxLot("STL", 10.0, 1250.0, "2026-03-01")]}}   # short-term, $250 loss
    prices = {s: 100.0 for s in ("LTG", "LTL", "STG", "STL")}
    c = {"lot_engine": LotEngine(lots, prices, fallback_gain_fraction=0.5, method="HIFO")}
    r = _realize_taxable_gain(c, {}, 2026, {"t": 4000.0})
    assert (r.lt_gain, r.lt_loss, r.st_gain, r.st_loss) == tuple(pytest.approx(v) for v in (600.0, 500.0, 300.0, 250.0))


def test_the_balance_fallback_without_lots_is_long_term():
    c = {"lot_engine": None, "trust_gain_fraction": 0.5}
    r = _realize_taxable_gain(c, {}, 2026, {"t": 1000.0})
    assert (r.lt_gain, r.st_gain, r.lt_loss, r.st_loss) == (500.0, 0.0, 0.0, 0.0)


# ── the refresh nets by character and taxes the net short-term gain as ordinary ──

def _state(**kw):
    base = dict(ltcg_tax=0.0, ltcg_gain=0.0, niit=0.0, available_losses=0.0, agi=60_000.0, taxable_inc=40_000.0,
                filing="MFJ", base_nii_without_ltcg=0.0, fed_tax_fn=lambda t: 0.22 * t)
    base.update(kw)
    return _InvestmentTaxState(**base)


def test_a_short_term_loss_shelters_a_long_term_gain():
    a = _state(ltcg_gain=20_000.0, st_losses=20_000.0)
    _refresh_investment_taxes(dict(C), a, False, 2026)
    assert a.ltcg_tax == 0.0 and a.st_gain_tax == 0.0


def test_net_short_term_gain_is_taxed_at_the_ordinary_rate_not_the_ltcg_rate():
    s = _state(st_gain=10_000.0)
    delta = _refresh_investment_taxes(dict(C), s, False, 2026)
    assert s.st_gain_tax == pytest.approx(2_200.0) and s.ltcg_tax == 0.0
    assert delta == pytest.approx(2_200.0)


def test_a_long_term_loss_shelters_a_short_term_gain_across_buckets():
    s = _state(st_gain=10_000.0, available_losses=10_000.0)
    _refresh_investment_taxes(dict(C), s, False, 2026)
    assert s.st_gain_tax == 0.0 and s.ltcg_tax == 0.0


def test_the_long_term_gain_stacks_on_top_of_the_ordinary_short_term_gain():
    both = _state(st_gain=60_000.0, ltcg_gain=30_000.0)
    _refresh_investment_taxes(dict(C), both, False, 2026)
    alone = _state(ltcg_gain=30_000.0)
    _refresh_investment_taxes(dict(C), alone, False, 2026)
    assert both.ltcg_tax > alone.ltcg_tax        # 40,000 + 60,000 of ordinary income pushes the gain out of the 0% band


# ── carried state ────────────────────────────────────────────────────────────

def test_year_state_carries_both_characters_and_totals_for_readers():
    st = create_initial_year_state({"realized_seed": {"loss_pool": 5_000.0, "loss_pool_st": 2_000.0, "loss_pool_lt": 3_000.0}})
    assert (st.cap_loss_carryforward_st, st.cap_loss_carryforward_lt, st.cap_loss_carryforward) == (2_000.0, 3_000.0, 5_000.0)


def test_a_seed_without_a_split_is_long_term():
    st = create_initial_year_state({"realized_seed": {"loss_pool": 5_000.0}})
    assert (st.cap_loss_carryforward_st, st.cap_loss_carryforward_lt) == (0.0, 5_000.0)
    assert create_initial_year_state({}).cap_loss_carryforward == 0.0


def _sale(gain, term):
    return {"sale_date": "2026-02-02", "holding_period": term, "gain": gain, "status": "confirmed", "tax_class": "taxable"}


def test_the_ledger_seed_reports_the_character_of_its_loss_pool():
    s = build_realized_seed([_sale(-8_000.0, "short"), _sale(1_000.0, "long")], {}, 2026)
    assert (s["loss_pool"], s["loss_pool_st"], s["loss_pool_lt"]) == (7_000.0, 7_000.0, 0.0)
    s = build_realized_seed([_sale(-2_000.0, "short"), _sale(-4_000.0, "long")], {}, 2026)
    assert (s["loss_pool"], s["loss_pool_st"], s["loss_pool_lt"]) == (6_000.0, 2_000.0, 4_000.0)
    s = build_realized_seed([_sale(500.0, "short")], {}, 2026)
    assert (s["loss_pool_st"], s["loss_pool_lt"]) == (0.0, 0.0)
