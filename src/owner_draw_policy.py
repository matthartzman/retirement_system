"""Which accounts of one tax type are drawn first (owner draw selection).

The withdrawal cascade fixes how many dollars each tax type must raise; this
module only decides the split between accounts of that type. It returns a
``rank`` mapping (account id -> tier, lower drains first) that
``engine_kernels.draw_across_accounts`` consumes. An empty mapping means the
historical pro-rata split. Nothing here changes an amount.
"""
from __future__ import annotations

from typing import Dict, Mapping, Optional


def priority_rank(c: Mapping, tax_type: str) -> Dict[str, int]:
    """Rank from the user's ``account_draw_priority`` for one tax type.

    Only ids of ``tax_type`` that carry a priority appear; unknown ids are
    dropped. ``{}`` means the user fixed nothing for this type.
    """
    priority = c.get('account_draw_priority') if c else None
    if not priority:
        return {}
    ids = {a.get('id') for a in (c.get('account_registry') or []) if a.get('tax') == tax_type}
    return {aid: int(p) for aid, p in priority.items() if aid in ids}


# Named policies per tax type. ``pro_rata`` is the historical split.
POLICIES: dict[str, tuple[str, ...]] = {
    'pre_tax': ('pro_rata', 'member_1_first', 'member_2_first', 'rmd_pressure'),
    'taxable': ('pro_rata', 'member_1_first', 'member_2_first', 'low_gain_first'),
}
MODES = ('pro_rata', 'rules', 'optimize')
_EARLY_AGE = 59.5
_GAIN_TIE = 1e-6


def _owner_ids(c: Mapping, tax_type: str) -> Dict[int, list]:
    out: Dict[int, list] = {}
    for a in (c.get('account_registry') or []):
        if a.get('tax') == tax_type:
            out.setdefault(int(a.get('owner_idx', 0) or 0), []).append(a['id'])
    return out


def _rank_owners(by_owner: Mapping[int, list], order: list) -> Dict[str, int]:
    """Tier 1 for the first owner in ``order``, 2 for the next, and so on; equal keys share a tier."""
    rank: Dict[str, int] = {}
    for tier, owner in enumerate(order, start=1):
        for aid in by_owner.get(owner, ()):
            rank[aid] = tier
    return rank


def _early_exposed(c: Mapping, owner: int, age: float, year: int) -> bool:
    """Under 59 1/2 with no modeled exception (disability, SEPP, separation) this year."""
    if age >= _EARLY_AGE:
        return False
    ex = (c.get('early_dist_exceptions') or {}).get(owner) or {}
    for key in ('disability_year', 'sepp_year', 'separation_year'):
        y = int(ex.get(key, 0) or 0)
        if y and y <= year:
            return False
    return True


def _rmd_pressure_rank(c: Mapping, by_owner: Mapping[int, list], year: int, bal: Mapping[str, float],
                       ages: Mapping[int, float]) -> Dict[str, int]:
    default_start = int(c.get('rmd_start_age', 75) or 75)
    start_age = {0: int(c.get('h_rmd_start_age', default_start) or default_start),
                 1: int(c.get('w_rmd_start_age', default_start) or default_start)}

    def key(owner: int):
        age = float(ages.get(owner, 70))
        start_year = year + (start_age.get(owner, default_start) - age)
        held = sum(max(0.0, float(bal.get(a, 0.0) or 0.0)) for a in by_owner.get(owner, ()))
        return (1 if _early_exposed(c, owner, age, year) else 0, start_year, -held)

    owners = sorted(by_owner, key=key)
    rank: Dict[str, int] = {}
    tier = 0
    prev = None
    for owner in owners:
        k = key(owner)
        if k != prev:
            tier += 1
            prev = k
        for aid in by_owner[owner]:
            rank[aid] = tier
    return rank


def _low_gain_rank(c: Mapping, bal: Mapping[str, float], ids: list, basis_free: Optional[Mapping[str, float]],
                   amount: float, year: int) -> Dict[str, int]:
    """Taxable accounts by realized-gain share of a ``amount`` sale, lowest first.

    Previews through ``LotEngine.gain_on_withdrawal(..., mutate=False)`` so no lot changes;
    basis-free dollars count as zero gain. Empty (pro rata) without lots.
    """
    engine = c.get('lot_engine')
    if not (engine and getattr(engine, 'use_lots', False)):
        return {}
    live = [a for a in ids if float(bal.get(a, 0.0) or 0.0) > 0]
    total = sum(float(bal[a]) for a in live)
    if len(live) < 2 or total <= 0:
        return {}
    sale = min(max(0.0, float(amount or 0.0)) or total, total)
    frac: Dict[str, float] = {}
    for a in live:
        probe = min(float(bal[a]), sale)
        free = min(probe, max(0.0, float((basis_free or {}).get(a, 0.0) or 0.0)))
        taxed = probe - free
        gain = engine.gain_on_withdrawal(a, taxed, current_year=year, mutate=False)[0] if taxed > 0 else 0.0
        frac[a] = gain / probe if probe > 0 else 0.0
    rank: Dict[str, int] = {}
    tier = 0
    prev = None
    for a in sorted(live, key=lambda x: frac[x]):
        if prev is None or frac[a] - prev > _GAIN_TIE:
            tier += 1
        prev = frac[a]
        rank[a] = tier
    return rank


def draw_rank(c: Mapping, tax_type: str, year: int, bal: Mapping[str, float], *,
              h_age: float, w_age: float, h_alive: bool = True, w_alive: bool = True,
              basis_free: Optional[Mapping[str, float]] = None, amount: float = 0.0) -> Dict[str, int]:
    """The tier mapping for this year's draw of ``tax_type``; ``{}`` means pro rata.

    A user ``account_draw_priority`` for the type wins. Otherwise a named policy applies only in
    mode ``rules`` or ``optimize``, with the ``owner_draw_selection`` switch on and two members
    holding accounts of the type. Pure: nothing is mutated and no amount changes.
    """
    user = priority_rank(c, tax_type)
    if user:
        return user
    if str(c.get('owner_draw_mode') or 'pro_rata') == 'pro_rata':
        return {}
    from .module_catalog import feature_enabled
    if not feature_enabled(c, 'owner_draw_selection'):
        return {}
    policy = str((c.get('owner_draw_policy') or {}).get(tax_type) or 'pro_rata')
    if policy == 'pro_rata' or policy not in POLICIES.get(tax_type, ()):
        return {}
    by_owner = _owner_ids(c, tax_type)
    if len(by_owner) < 2:
        return {}
    alive = {0: h_alive, 1: w_alive}
    live_owners = [o for o in sorted(by_owner) if alive.get(o, True)]
    if len(live_owners) < 2:
        return {}
    if policy == 'member_1_first':
        return _rank_owners(by_owner, [0] + [o for o in sorted(by_owner) if o != 0])
    if policy == 'member_2_first':
        return _rank_owners(by_owner, [1] + [o for o in sorted(by_owner) if o != 1])
    if policy == 'rmd_pressure':
        return _rmd_pressure_rank(c, by_owner, year, bal, {0: h_age, 1: w_age})
    if policy == 'low_gain_first':
        return _low_gain_rank(c, bal, [a for ids in by_owner.values() for a in ids], basis_free, amount, year)
    return {}


def year_rank(c: Mapping, row: dict, tax_type: str, year: int, bal: Mapping[str, float], *,
              basis_free: Optional[Mapping[str, float]] = None, amount: float = 0.0) -> Dict[str, int]:
    """``draw_rank`` computed once per year and per tax type, then reused by every pass.

    The first call of a year fixes the rank (and stores it in ``row['_owner_draw_rank']`` when it
    is non-empty); later passes, such as the tax top-up draws, get the same mapping, so a tier
    that runs out spills the same way each time and the fixed-point loop stays monotone.
    """
    cached = (row.get('_owner_draw_rank') or {}).get(tax_type)
    if cached is not None:
        return cached
    rank = draw_rank(c, tax_type, year, bal, h_age=float(row.get('h_age', 0) or 0),
                     w_age=float(row.get('w_age', 0) or 0), h_alive=bool(row.get('h_alive', True)),
                     w_alive=bool(row.get('w_alive', True)), basis_free=basis_free, amount=amount)
    if rank:
        row.setdefault('_owner_draw_rank', {})[tax_type] = rank
    return rank
