"""The housing-engine chain: "Where to live" feeds "When to move".

Design: documentation/archive/superpowers/specs/2026-12-17-housing-engine-chain-design.md.

The location search (this package) picks where, what and roughly when; the
schedule search (``src/housing_comparison.py``, workbook Sheet 38) holds the
location fixed and sweeps the timing on the lifetime-value (LCV) basis with a
Monte Carlo refine pass. With ``chain_schedule_search`` on, the location
search's rank-1 candidate becomes the sweep's starting trajectory, and the
sweep's answer comes back in the same response.

Two seams keep the two engines honest with each other:

* every sweep point is written into the config by ``plan_variant._apply_candidate``
  (the location search's own writer), so the chosen ZIP's price, the request's
  down payment and mortgage rate, the residency move and the rental all carry
  through, instead of Sheet 38's state-level repricing; and
* every sweep point passes the location search's own rules first
  (``_chain_rules``), so the sweep cannot recommend a timing the location
  search would have refused.

Pure orchestration: no new tax or pricing logic.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .. import housing_comparison as _hc
from .. import planning_engines as _pe
from .candidates import dual_ownership_ok, no_housing_gap_ok
from .constraints import family_presence_ok
from .models import (
    FamilyPresence,
    HousingCandidate,
    Move,
    OriginalHome,
    RENTAL_DISPOSITIONS,
    ScoredCandidate,
)
from .plan_variant import _apply_candidate
from .rent_out import RentOutPlan

# The refine pass ranks at most nine points (the pick plus its neighbours);
# the cap is here only so a future change to the sweep cannot balloon the
# response.
MAX_CHAIN_CANDIDATES = 9

_ACTION_TO_TYPE = {'buy': 'purchase', 'rent': 'rent'}
_TYPE_TO_ACTION = {'purchase': 'buy', 'rent': 'rent'}


@dataclass(frozen=True)
class ChainRequest:
    """The parts of the location-search request the chained sweep must obey."""

    dispositions: tuple[str, ...]
    move1_action: str = 'auto'
    move2_action: str = 'auto'
    no_dual_ownership: bool = True
    family_presence: FamilyPresence | None = None
    family_coords: dict[str, tuple[float, float]] | None = None
    down_payment_pct: float | None = None
    mortgage_rate_pct: float | None = None
    rent_out: RentOutPlan | None = None


def trajectory_from_candidate(cand: HousingCandidate) -> _hc.Trajectory:
    """The sweep's view of a location-search candidate."""
    home = cand.original_home
    sale_year = 0 if home.sale_year is None else int(home.sale_year)

    def _step(move: Move | None):
        if move is None:
            return None
        return (_ACTION_TO_TYPE[move.action], int(move.acquisition_year))

    return _hc.Trajectory(sale_year=sale_year, step1=_step(cand.move1), step2=_step(cand.move2))


def candidate_from_trajectory(pick: HousingCandidate, traj: _hc.Trajectory) -> HousingCandidate:
    """``pick`` with its timing (and buy/rent per move) replaced by ``traj``.

    Locations and move-2 mode never change: the chain varies when, not where.
    Sale year 0 is the engine's "never sold" sentinel, so it reads as Keep; a
    rental disposition keeps its own name, and ``_chain_rules`` holds its sale
    year where the location search put it.
    """
    disposition = pick.original_home.disposition
    if disposition not in RENTAL_DISPOSITIONS:
        disposition = 'sell' if traj.sale_year else 'keep'
    home = OriginalHome(disposition=disposition, sale_year=int(traj.sale_year) or None)

    moves = []
    for move, axis_value in ((pick.move1, traj.step1), (pick.move2, traj.step2)):
        if move is None or axis_value is None:
            continue
        typ, year = axis_value
        moves.append(Move(index=move.index, acquisition_year=int(year),
                          action=_TYPE_TO_ACTION[typ], location=move.location, mode=move.mode))
    return HousingCandidate(original_home=home, moves=tuple(moves), anchor_of=pick.anchor_of)


def _chain_rules(pick: HousingCandidate, req: ChainRequest):
    """``is_allowed`` for the sweep: the location search's own refusals plus
    the request's limits (design §3.2)."""
    pick_traj = trajectory_from_candidate(pick)
    rental = pick.original_home.disposition in RENTAL_DISPOSITIONS
    allowed_dispositions = set(req.dispositions)

    def allowed(traj: _hc.Trajectory) -> bool:
        if rental and traj.sale_year != pick_traj.sale_year:
            return False
        if not rental:
            wanted = 'sell' if traj.sale_year else 'keep'
            if wanted not in allowed_dispositions:
                return False
        for action, pick_step, step in ((req.move1_action, pick_traj.step1, traj.step1),
                                        (req.move2_action, pick_traj.step2, traj.step2)):
            if action != 'auto' and step is not None and pick_step is not None \
                    and step[0] != pick_step[0]:
                return False
        cand = candidate_from_trajectory(pick, traj)
        m2 = cand.move2
        concurrent = m2 is not None and m2.mode == 'concurrent'
        if m2 is not None and not concurrent \
                and m2.acquisition_year <= cand.move1.acquisition_year:
            return False
        if not no_housing_gap_ok(cand):
            return False
        if req.no_dual_ownership and not concurrent and not dual_ownership_ok(cand):
            return False
        covered, _via_rental = family_presence_ok(
            cand, req.family_presence, dict(req.family_coords or {}))
        return bool(covered)

    return allowed


def _describe(traj: _hc.Trajectory) -> dict[str, Any]:
    def _step(value):
        if value is None:
            return None
        return {'type': value[0], 'year': int(value[1]),
                'label': _hc.describe_trajectory_step(value)}

    step1 = _step(traj.step1)
    step2 = _step(traj.step2)
    sale_label = _hc.describe_sale_year(traj.sale_year)
    parts = [f'Sale: {sale_label}']
    if step1:
        parts.append(f"Move 1: {step1['label']}")
    if step2:
        parts.append(f"Move 2: {step2['label']}")
    return {
        'sale_year': int(traj.sale_year), 'sale_label': sale_label,
        'step1': step1, 'step2': step2, 'label': ' · '.join(parts),
    }


def _locations(pick: HousingCandidate) -> list[dict[str, Any]]:
    return [{'move': m.index, 'zip_code': m.location.zip_code, 'city': m.location.city,
             'state': m.location.state} for m in pick.moves]


def chain_schedule_search(c0: dict[str, Any], pick: ScoredCandidate | None,
                          req: ChainRequest | None) -> dict[str, Any]:
    """Run the "When to move" sweep from the location search's pick and
    return the response's ``schedule_search`` block (design §3.3)."""
    if pick is None or req is None:
        return {'ran': False,
                'reason': 'The location search found no candidate, so there is no timing to refine.'}
    cand = pick.candidate

    def _apply(c2: dict[str, Any], traj: _hc.Trajectory) -> None:
        _apply_candidate(c2, candidate_from_trajectory(cand, traj),
                         down_payment_pct=req.down_payment_pct,
                         mortgage_rate_pct=req.mortgage_rate_pct, rent_out=req.rent_out)

    # The sweep reads its starting trajectory and axes off the config, so it
    # is handed the plan with the pick already written in.
    c_pick, rows = _pe.run_scenario(c0, mutate=lambda cc: _apply_candidate(
        cc, cand, down_payment_pct=req.down_payment_pct,
        mortgage_rate_pct=req.mortgage_rate_pct, rent_out=req.rent_out))
    sweep = _hc.sweep_housing_trajectories(
        c_pick, rows, apply_trajectory=_apply, is_allowed=_chain_rules(cand, req))
    if sweep is None:  # pragma: no cover - every candidate has a move 1
        return {'ran': False, 'reason': 'The location pick has no move to time.'}

    start = sweep['configured']
    best = sweep['recommended']['trajectory']
    candidates = []
    for row in sweep['refine_candidates'][:MAX_CHAIN_CANDIDATES]:
        traj = row['trajectory']
        candidates.append({
            **_describe(traj),
            'lcv_score': float(row['lcv_score']),
            'mc_success_rate': row['mc_success_rate'],
            'feasibility_gate_met': bool(row['feasibility_gate_met']),
            'rank_score': int(row.get('rank_score', 0)),
            'is_location_pick': traj == start,
        })
    return {
        'ran': True,
        'objective': 'lcv',
        'from': _describe(start),
        'recommended': _describe(best),
        'timing_changed': best != start,
        'lcv_change': float(sweep['recommended']['objective_value'])
        - float(sweep['configured_objective_value']),
        'candidates': candidates,
        'locations': _locations(cand),
        'all_infeasible': bool(sweep['all_infeasible']),
        'deterministic_calls': int(sweep['deterministic_calls']),
        'mc_calls': int(sweep['mc_calls']),
    }
