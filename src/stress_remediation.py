"""Stress-remediation optimizer: suggest plan changes that would make a failing stress test pass.

Item #329 backlog row "General stress-remediation optimizer". A deterministic stress test
(the LTC scenarios, the surviving-spouse LTC case, the divorce split) re-runs ``project()``
with one assumption made worse and says whether the plan survives (``_funding_success``:
no unfunded gap and liquid assets above the floor in every year). When it does not, this
module searches a small set of levers the household controls and reports, for each lever,
the smallest change that makes that stressed plan pass again.

Suggestions only. Every trial runs on a deep copy through ``run_scenario``; nothing here
writes to the plan, the caller's config, or the plan rows. A person decides whether to act.

It is general in two directions:

* any stress case: a :class:`StressCase` is just ``overrides`` and/or ``mutate`` for
  ``run_scenario``, the same shape every stress sheet already uses;
* any lever: a :class:`Lever` says when it applies, which candidate values to try (from
  the smallest change to the largest), how to apply one to a config copy, and how to
  describe it. ``DEFAULT_LEVERS`` holds the three built in: cut spending, retire later,
  claim Social Security later.

Search: candidates are ordered smallest change first. The largest is tried first; if even
that does not rescue the plan the lever is reported as not sufficient. Otherwise a
bisection over the ordered candidates finds the smallest passing one (spending changes are
monotone; for the integer levers the lists are short). Every reported value was itself run
and passed, never interpolated. A run budget bounds the cost per stress case.

The Monte Carlo stress (Market Luck) is not covered here: its rescue analysis is the
required spending cut on failing paths (``_mc_required_cut_distribution``), which already
answers this question for the probabilistic test.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

from .planning_engines import _funding_success, run_scenario

#: Largest spending cut the optimizer will suggest, as a fraction of base spending.
MAX_SPEND_CUT = 0.40
#: Spending-cut search grid, as a fraction (half a percent).
SPEND_CUT_STEP = 0.005
#: Longest delay to retirement the optimizer will suggest, in years.
MAX_RETIRE_DELAY_YEARS = 5
#: Latest Social Security claiming age (benefits stop growing at 70).
MAX_SS_CLAIM_AGE = 70
#: Default projection runs allowed per stress case (all levers plus the combined check).
DEFAULT_MAX_RUNS = 30

NOT_APPLIED_NOTE = ('Suggestions only. Each one was tested on a copy of the plan under this stress; '
                    'none has been applied to the plan.')


@dataclass(frozen=True)
class StressCase:
    """One deterministic stress: what ``run_scenario`` changes to make the plan worse."""

    name: str
    overrides: Mapping[str, Any] | None = None
    mutate: Callable[[dict], None] | None = None


@dataclass(frozen=True)
class Lever:
    """A change the household could make, searched from the smallest candidate to the largest."""

    key: str
    label: str
    #: ``available(c) -> (bool, reason)``; the reason is shown when it is False.
    available: Callable[[Mapping[str, Any]], tuple[bool, str]]
    #: ``candidates(c) -> [value, ...]`` ordered from the smallest change to the largest.
    candidates: Callable[[Mapping[str, Any]], Sequence[Any]]
    #: ``apply(c2, value)`` changes the config copy in place (after the stress is applied).
    apply: Callable[[dict, Any], None]
    #: ``describe(c, value) -> str``: the suggestion in plain words.
    describe: Callable[[Mapping[str, Any], Any], str]
    #: ``size(c, value) -> float`` in 0..1: share of the lever's range the change uses.
    size: Callable[[Mapping[str, Any], Any], float] = field(default=lambda c, v: 0.0)


# ── Built-in levers ────────────────────────────────────────────────────────────

def _spend_available(c):
    if float(c.get('spend_base', 0.0) or 0.0) <= 0:
        return False, 'The plan has no base spending to cut.'
    return True, ''


def _spend_candidates(c):
    steps = int(round(MAX_SPEND_CUT / SPEND_CUT_STEP))
    return [round(i * SPEND_CUT_STEP, 6) for i in range(1, steps + 1)]


def _spend_apply(c2, cut):
    c2['spend_base'] = float(c2.get('spend_base', 0.0) or 0.0) * (1.0 - cut)


def _spend_describe(c, cut):
    amount = float(c.get('spend_base', 0.0) or 0.0) * cut
    return f"Cut base spending by {cut:.1%} (about ${amount:,.0f} a year in today's dollars)."


def _members(c):
    return len(c.get('members') or []) or 1


def _retire_available(c):
    if float(c.get('earned', 0.0) or 0.0) <= 0:
        return False, 'No earned income in the plan, so there is no retirement date to move.'
    if c.get('earn_end') in (None, ''):
        return False, 'The plan has no work end year.'
    return True, ''


def _retire_candidates(c):
    return list(range(1, MAX_RETIRE_DELAY_YEARS + 1))


def _retire_apply(c2, years):
    end = int(c2['earn_end'])
    # Same shape as the Scenario Analysis "Retire later" row: base_earn_end marks the original
    # end so the income stage extends earnings with the scenario's salary and growth settings.
    c2['base_earn_end'] = int(c2.get('base_earn_end', end) or end)
    c2['earn_end'] = end + int(years)


def _retire_describe(c, years):
    end = int(c['earn_end'])
    unit = 'year' if years == 1 else 'years'
    return f'Keep working {years} more {unit} (last working year {end + years} instead of {end}).'


def _ss_keys(c):
    keys = ['h_ss_claim_age']
    if _members(c) > 1:
        keys.append('w_ss_claim_age')
    return keys


def _ss_ages(c):
    return [int(float(c.get(k, MAX_SS_CLAIM_AGE) or MAX_SS_CLAIM_AGE)) for k in _ss_keys(c)]


def _ss_available(c):
    if not any(age < MAX_SS_CLAIM_AGE for age in _ss_ages(c)):
        return False, 'Social Security is already claimed at 70.'
    return True, ''


def _ss_candidates(c):
    return list(range(1, MAX_SS_CLAIM_AGE - min(_ss_ages(c)) + 1))


def _ss_apply(c2, years):
    for k in _ss_keys(c2):
        age = int(float(c2.get(k, MAX_SS_CLAIM_AGE) or MAX_SS_CLAIM_AGE))
        c2[k] = min(MAX_SS_CLAIM_AGE, age + int(years))


def _ss_describe(c, years):
    names = [str(c.get('h_nick') or c.get('h_name') or 'Member 1'),
             str(c.get('w_nick') or c.get('w_name') or 'Member 2')]
    parts = []
    for name, key in zip(names, _ss_keys(c)):
        age = int(float(c.get(key, MAX_SS_CLAIM_AGE) or MAX_SS_CLAIM_AGE))
        new = min(MAX_SS_CLAIM_AGE, age + int(years))
        if new != age:
            parts.append(f'{name} at {new} instead of {age}')
    return 'Claim Social Security later: ' + '; '.join(parts) + '.'


DEFAULT_LEVERS: tuple[Lever, ...] = (
    Lever('spend_cut', 'Cut spending', _spend_available, _spend_candidates, _spend_apply,
          _spend_describe, size=lambda c, v: v / MAX_SPEND_CUT),
    Lever('retire_later', 'Retire later', _retire_available, _retire_candidates, _retire_apply,
          _retire_describe, size=lambda c, v: v / MAX_RETIRE_DELAY_YEARS),
    Lever('delay_social_security', 'Claim Social Security later', _ss_available, _ss_candidates,
          _ss_apply, _ss_describe,
          size=lambda c, v: v / max(1, MAX_SS_CLAIM_AGE - min(_ss_ages(c)))),
)


# ── Search ─────────────────────────────────────────────────────────────────────

class _Runner:
    """Runs a stress case with optional lever changes on a copy, counting runs against a budget."""

    def __init__(self, c, case: StressCase, threshold: float, max_runs: int):
        self.c = c
        self.case = case
        self.threshold = threshold
        self.max_runs = max_runs
        self.runs = 0

    @property
    def exhausted(self) -> bool:
        return self.runs >= self.max_runs

    def passes(self, changes: Sequence[tuple[Lever, Any]] = ()) -> bool:
        self.runs += 1
        case = self.case

        def _mutate(c2):
            if case.mutate is not None:
                case.mutate(c2)
            for lever, value in changes:
                lever.apply(c2, value)

        _c2, rows = run_scenario(self.c, dict(case.overrides or {}), mutate=_mutate)
        return bool(rows) and _funding_success(rows, self.threshold)


def _smallest_passing(runner: _Runner, lever: Lever, candidates: Sequence[Any]) -> dict:
    """Bisect the ordered candidates for the smallest one that passes; the largest is tried first."""
    if not runner.passes([(lever, candidates[-1])]):
        return {'status': 'not_sufficient'}
    lo, hi = -1, len(candidates) - 1  # candidates[hi] is known to pass; lo is "not known to pass"
    while hi - lo > 1:
        if runner.exhausted:
            break
        mid = (lo + hi) // 2
        if runner.passes([(lever, candidates[mid])]):
            hi = mid
        else:
            lo = mid
    return {'status': 'fixes', 'value': candidates[hi], 'exact': hi - lo == 1}


def suggest_remediations(c: Mapping[str, Any], case: StressCase, threshold: float | None = None,
                         levers: Sequence[Lever] | None = None,
                         max_runs: int = DEFAULT_MAX_RUNS) -> dict[str, Any]:
    """Suggest the smallest change per lever that makes ``case`` pass. Never changes ``c``.

    Returns ``{'stress', 'fails', 'suggestions', 'unavailable', 'combined', 'runs', 'note'}``.
    ``suggestions`` lists the levers that fix the stress, smallest relative change first, each
    ``{'lever', 'label', 'value', 'text', 'size', 'exact'}``; ``exact`` is False when the run
    budget ended the search early (the value still passed, a smaller one might too).
    ``unavailable`` lists ``{'lever', 'label', 'reason'}`` for levers that do not apply or that
    cannot fix it on their own. ``combined`` is set when no single lever fixes it: whether all
    the levers at their largest change together would.
    """
    if threshold is None:
        threshold = float(c.get('mc_success_liquid_floor', 0.0) or 0.0)
    levers = tuple(DEFAULT_LEVERS if levers is None else levers)
    runner = _Runner(c, case, threshold, max_runs)
    result: dict[str, Any] = {'stress': case.name, 'fails': True, 'suggestions': [],
                              'unavailable': [], 'combined': None, 'runs': 0,
                              'note': NOT_APPLIED_NOTE}
    if runner.passes():
        result['fails'] = False
        result['runs'] = runner.runs
        return result

    at_max: list[tuple[Lever, Any]] = []
    for lever in levers:
        ok, reason = lever.available(c)
        candidates = list(lever.candidates(c)) if ok else []
        if not ok or not candidates:
            result['unavailable'].append({'lever': lever.key, 'label': lever.label,
                                          'reason': reason or 'Nothing to change.'})
            continue
        if runner.exhausted:
            result['unavailable'].append({'lever': lever.key, 'label': lever.label,
                                          'reason': 'Not searched: the run budget was used up.'})
            continue
        at_max.append((lever, candidates[-1]))
        found = _smallest_passing(runner, lever, candidates)
        if found['status'] == 'fixes':
            value = found['value']
            result['suggestions'].append({
                'lever': lever.key, 'label': lever.label, 'value': value,
                'text': lever.describe(c, value), 'size': float(lever.size(c, value)),
                'exact': found['exact'],
            })
        else:
            result['unavailable'].append({
                'lever': lever.key, 'label': lever.label,
                'reason': 'Not enough on its own, even at the largest change searched ('
                          + lever.describe(c, candidates[-1]).rstrip('.') + ').',
            })

    result['suggestions'].sort(key=lambda s: s['size'])
    if not result['suggestions'] and len(at_max) > 1 and not runner.exhausted:
        result['combined'] = {
            'passes': runner.passes(at_max),
            'text': ' '.join(lever.describe(c, value) for lever, value in at_max),
        }
    result['runs'] = runner.runs
    return result


def suggest_for_failing(c: Mapping[str, Any], cases: Sequence[StressCase], threshold: float | None = None,
                        levers: Sequence[Lever] | None = None, max_cases: int = 3,
                        max_runs: int = DEFAULT_MAX_RUNS) -> dict[str, Any]:
    """Run :func:`suggest_remediations` for up to ``max_cases`` stress cases, in the order given.

    Callers pass only the cases they already know fail, mildest first, so the budget goes to
    the stresses a plan change can most plausibly fix. Returns ``{'results', 'skipped'}``,
    where ``skipped`` names the failing cases left out by ``max_cases``.
    """
    results = [suggest_remediations(c, case, threshold, levers, max_runs) for case in cases[:max_cases]]
    return {'results': results, 'skipped': [case.name for case in cases[max_cases:]]}


__all__ = ['DEFAULT_LEVERS', 'Lever', 'NOT_APPLIED_NOTE', 'StressCase', 'suggest_for_failing',
           'suggest_remediations']
