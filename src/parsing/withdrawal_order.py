"""withdrawal_order.py — per-account withdrawal-order override parsing.

Extracted from src/data_io.py's parse_client() per ticket 312 (see
documentation/archive/superpowers/plans/2026-09-09-parse-client-remaining-sections-design.md,
section 5, "Per-account withdrawal-order overrides"). src/data_io.py
re-exports parse_account_draw_priority for backward compatibility with
existing callers.

Plan Data rows: [Withdrawal Policy][Account Order][<account_id>] = priority
(lower draws first). Uses the same generic Section/Subsection/Label CSV
convention as every other plan-data field (so the existing generic field
editor/autosave UI can manage it with no new endpoint), rather than a
bespoke file. Absent/empty by default, in which case every draw is split
pro rata across the accounts of its tax type. Account IDs are taken as
free-form strings straight from the CSV rows, with no cross-check against
the account registry at parse time; ``owner_draw_policy.priority_rank``
drops ids the registry does not know, and ``draw_across_accounts`` drains
lower numbers first, with equal numbers sharing the draw.
"""
from __future__ import annotations


def parse_account_draw_priority(data):
    """Parse the "Withdrawal Policy > Account Order" input section (#276).

    Reads the already-loaded sectioned ``data`` dict (``{section:
    {subsection: {label: value}}}``) and returns the per-account
    withdrawal-order override that parse_client merges into the engine
    config ``c``: ``account_draw_priority``, a dict mapping account id
    (str) to priority (int, lower draws first). Blank/unparseable priority
    values are skipped rather than raising.
    """
    account_draw_priority = {}
    for _aid, _pr in (data.get('Withdrawal Policy', {}).get('Account Order', {}) or {}).items():
        _pr = str(_pr or '').strip()
        if _pr:
            try:
                account_draw_priority[str(_aid).strip()] = int(float(_pr))
            except (TypeError, ValueError):
                pass

    return {
        'account_draw_priority': account_draw_priority,
    }


def parse_owner_draw_selection(data, c):
    """Parse ``[Withdrawal Policy][Owner Selection][mode|pre_tax_policy|taxable_policy]``.

    Sets ``c['owner_draw_mode']`` (``pro_rata`` | ``rules`` | ``optimize``) and
    ``c['owner_draw_policy']`` (``{'pre_tax': str, 'taxable': str}``). Anything unknown falls
    back to ``pro_rata`` with a ``config_contract_warnings`` entry. With the
    ``owner_draw_selection`` switch off the rows are kept but ignored, so a plan builds as
    it did before the feature existed. Must run after ``c['members']``, ``c['opt']`` and
    ``c['lot_engine']`` are set.
    """
    from ..module_catalog import feature_enabled
    from ..owner_draw_policy import MODES, POLICIES

    section = (data.get('Withdrawal Policy', {}) or {}).get('Owner Selection', {}) or {}
    warnings = c.setdefault('config_contract_warnings', [])

    def _norm(key):
        return str(section.get(key, '') or '').strip().lower().replace(' ', '_').replace('-', '_')

    mode = _norm('mode') or 'pro_rata'
    policy = {'pre_tax': _norm('pre_tax_policy') or 'pro_rata',
              'taxable': _norm('taxable_policy') or 'pro_rata'}
    if mode not in MODES:
        warnings.append(f"Owner draw selection: unknown mode '{mode}'; using pro_rata.")
        mode = 'pro_rata'
    for tax_type, name in list(policy.items()):
        if name not in POLICIES[tax_type]:
            warnings.append(f"Owner draw selection: '{name}' is not a {tax_type.replace('_', '-')} "
                            f"policy; using pro_rata.")
            policy[tax_type] = 'pro_rata'
    if mode == 'optimize':
        # The build's selector (planning_engines.optimize_owner_draw_policy) fills these in;
        # until it runs, draws stay proportional rather than following the saved rows.
        policy = {'pre_tax': 'pro_rata', 'taxable': 'pro_rata'}
    c['owner_draw_mode'] = mode
    c['owner_draw_policy'] = policy
    if mode == 'pro_rata':
        return
    if not feature_enabled(c, 'owner_draw_selection'):
        warnings.append('Owner draw selection: the module is switched off, so the saved mode and '
                        'policies are ignored and draws stay proportional.')
        c['owner_draw_mode'] = 'pro_rata'
        return
    members = c.get('members') or []
    if len(members) < 2:
        warnings.append('Owner draw selection: the household has one member, so there is no '
                        'owner to choose and draws stay proportional.')
        return
    if mode == 'rules' and policy['taxable'] == 'low_gain_first':
        engine = c.get('lot_engine')
        if not (engine and getattr(engine, 'use_lots', False)):
            warnings.append('Owner draw selection: low_gain_first needs holdings lots with cost '
                            'basis; none were found, so taxable draws stay proportional.')
            policy['taxable'] = 'pro_rata'
    if mode == 'rules':
        from ..early_distribution import early_fraction
        for idx, name in enumerate(('member_1_first', 'member_2_first')):
            if policy['pre_tax'] != name or idx >= len(members):
                continue
            m = members[idx]
            if early_fraction(int(c.get('plan_start', 0) or 0), m['dob_yr'], m.get('dob_month') or 1) > 0:
                warnings.append(f"Owner draw selection: {name} draws pre-tax money first from a member "
                                f"under 59 1/2, so the 10% early-distribution tax may apply.")
