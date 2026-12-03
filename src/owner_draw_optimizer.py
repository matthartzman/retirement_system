"""Choose the owner draw policy per tax type by scoring the named policies.

Pure selection logic: ``evaluate`` (supplied by the caller) runs a scenario and returns the
Roth optimizer's metrics. Coordinate descent, not a cross product: pre-tax policies first, then
taxable with the pre-tax winner held (design 2026-12-03 section 5.2, steps 1, 2, 4 and 5).

* Ranking uses ``score + 10 * roth_wd_while_nonroth``. The Roth objective subtracts that leakage
  term with a 10x weight, which swamps owner effects worth a few hundred dollars (design 3.1), so
  it is added back and applied instead as a constraint: a candidate may not raise the leakage by
  more than ``LEAKAGE_ALLOWANCE``.
* The winner must not lower after-tax terminal net worth and must gain at least ``MIN_GAIN``
  present value; otherwise ``pro_rata`` stays.
* The winner is re-scored with the modeled deaths swapped and dropped if that is worse than
  ``pro_rata`` there, so the choice does not hang on knowing who dies first.
"""
from __future__ import annotations

from typing import Callable, Dict, Mapping, Sequence

from .owner_draw_policy import priority_rank

LEAKAGE_ALLOWANCE = 1000.0
MIN_GAIN = 5000.0
LEAKAGE_WEIGHT = 10.0
TAX_TYPES = ('pre_tax', 'taxable')
_NEUTRAL, _SWAPPED = 'neutral', 'swapped_deaths'


def _ranked(res: Mapping[str, float]) -> float:
    return float(res['score']) + LEAKAGE_WEIGHT * float(res.get('roth_wd_while_nonroth', 0.0) or 0.0)


def select_owner_policies(c: Mapping, evaluate: Callable[[dict, str], dict],
                          available: Mapping[str, Sequence[str]]) -> dict:
    """Return ``{'policy', 'candidates', 'rejected', 'fixed', 'baseline'}``.

    ``available`` maps a tax type to the policies worth testing (``pro_rata`` may be omitted).
    A tax type the user fixed with ``account_draw_priority`` is skipped and listed in ``fixed``.
    """
    cache: Dict[tuple, dict] = {}

    def ev(policy: Mapping[str, str], variant: str) -> dict:
        key = (tuple(sorted(policy.items())), variant)
        if key not in cache:
            cache[key] = evaluate({'owner_draw_policy': dict(policy)}, variant)
        return cache[key]

    chosen: Dict[str, str] = {t: 'pro_rata' for t in TAX_TYPES}
    candidates: list = []
    rejected: Dict[str, str] = {}
    fixed = [t for t in TAX_TYPES if priority_rank(c, t)]
    base_overall = ev(chosen, _NEUTRAL)

    for tax in TAX_TYPES:
        if tax in fixed:
            continue
        base = ev(chosen, _NEUTRAL)
        base_ranked = _ranked(base)
        scored = []
        for name in available.get(tax, ()):
            if name == 'pro_rata':
                continue
            res = ev({**chosen, tax: name}, _NEUTRAL)
            rec = {'label': f'{tax}:{name}', 'tax_type': tax, 'policy': name,
                   'score': float(res['score']), 'ranked_score': _ranked(res),
                   'after_tax_terminal_nw': float(res['after_tax_terminal_nw']),
                   'lifetime_tax': float(res['lifetime_tax']),
                   'roth_leakage': float(res.get('roth_wd_while_nonroth', 0.0) or 0.0),
                   'gain': _ranked(res) - base_ranked, 'status': 'considered'}
            leak_up = rec['roth_leakage'] - float(base.get('roth_wd_while_nonroth', 0.0) or 0.0)
            if leak_up > LEAKAGE_ALLOWANCE:
                rec['status'] = 'rejected'
                rejected[rec['label']] = f'raises Roth withdrawals while other money remains by ${leak_up:,.0f}'
            candidates.append(rec)
            scored.append(rec)
        for rec in sorted((r for r in scored if r['status'] != 'rejected'), key=lambda r: -r['ranked_score']):
            reason = None
            if rec['after_tax_terminal_nw'] < float(base['after_tax_terminal_nw']):
                reason = 'lowers after-tax terminal net worth'
            elif rec['gain'] < MIN_GAIN:
                reason = f"gain ${rec['gain']:,.0f} is below the ${MIN_GAIN:,.0f} minimum"
            else:
                swapped = ev({**chosen, tax: rec['policy']}, _SWAPPED)
                swapped_base = ev(chosen, _SWAPPED)
                if _ranked(swapped) < _ranked(swapped_base):
                    reason = 'loses to pro_rata when the modeled deaths are swapped'
            if reason:
                rec['status'] = 'rejected'
                rejected[rec['label']] = reason
                continue
            rec['status'] = 'selected'
            chosen[tax] = rec['policy']
            break

    final = ev(chosen, _NEUTRAL)
    return {'policy': chosen, 'candidates': candidates, 'rejected': rejected, 'fixed': fixed,
            'baseline': dict(base_overall), 'final': dict(final)}


# ---- scenario helpers for the real evaluation (Task 3.2) ---------------------------

PRO_RATA = {'pre_tax': 'pro_rata', 'taxable': 'pro_rata'}


def available_policies(c: Mapping) -> tuple[dict, list]:
    """Policies worth testing per tax type, and notes on what was dropped and why."""
    from .owner_draw_policy import POLICIES
    avail = {t: tuple(POLICIES[t]) for t in TAX_TYPES}
    notes = []
    engine = c.get('lot_engine')
    if not (engine and getattr(engine, 'use_lots', False)):
        avail['taxable'] = tuple(p for p in avail['taxable'] if p != 'low_gain_first')
        notes.append('low_gain_first not tested: no holdings lots with cost basis')
    return avail, notes


def return_neutral(c: Mapping) -> dict:
    """A shallow copy of ``c`` whose accounts of each tax type share one expected return.

    The shared rate is the balance-weighted mean of that type's account rates (an account with
    no rate of its own uses the plan return), so a policy cannot win by draining the
    lower-return holdings first. Types where no account has its own rate are already equal.
    """
    rates = dict(c.get('account_returns') or {})
    out = dict(c)
    if not rates:
        return out
    plan_ret = float(c.get('ret', 0.0) or 0.0)
    bal = c.get('balances') or {}
    by_type: Dict[str, list] = {}
    for a in (c.get('account_registry') or []):
        by_type.setdefault(a.get('tax'), []).append(a['id'])
    for ids in by_type.values():
        if not any(i in rates for i in ids):
            continue
        weights = [max(0.0, float(bal.get(i, 0.0) or 0.0)) for i in ids]
        vals = [float(rates.get(i, plan_ret)) for i in ids]
        total = sum(weights)
        mean = (sum(w * v for w, v in zip(weights, vals)) / total) if total > 0 else sum(vals) / len(vals)
        for i in ids:
            rates[i] = mean
    out['account_returns'] = rates
    return out


def swapped_deaths(c: Mapping) -> dict:
    """A shallow copy of ``c`` with the two members' modeled death years exchanged."""
    out = dict(c)
    if 'h_death_yr' in c and 'w_death_yr' in c:
        out['h_death_yr'], out['w_death_yr'] = c['w_death_yr'], c['h_death_yr']
    return out
