# Chaining the two housing engines — Design

Status: implemented 2026-12-17 (item #329 backlog row "Chain the two housing engines"; built in the same change as this document)

Last verified: 2026-12-17

## 1. The problem

The planner has two housing engines that answer two halves of one decision.

- **"Where to live"** (`src/housing/`, module `housing_location_search`, the Optimize screen's Next Housing Move panel)
  screens ZIP codes, then searches each move's location, action (buy or rent) and year inside the windows the
  user typed, and ranks candidates on net worth, lifetime housing cost or Monte Carlo success.
- **"When to move"** (`src/housing_comparison.py`, module `housing_trajectory_comparison`, workbook Sheet 38)
  holds the location fixed and sweeps the timing: the current home's sale year, and each step's type and year
  in a window of 3 years either side, by coordinate descent from two axis orderings, then refines the winner and
  its neighbours with real Monte Carlo and ranks on the lifetime-value (LCV) score.

Today the only link is manual: apply the location result to the plan, rebuild the workbook, and read Sheet 38.
Sheet 38 also reprices every moved step with the state-level estimator at default house characteristics, so it
loses the ZIP-level price the location search chose.

## 2. What chaining does

An opt-in switch on the location search, **"Then refine the timing"** (request field `chain_schedule_search`,
default off). When it is on and the search returns at least one candidate, the location search's rank-1
candidate is handed to the "When to move" sweep as its starting trajectory, and the sweep's result comes back in
the same response as a `schedule_search` block that the panel shows under the results table.

Off (the default), the request, the engine runs and the response are exactly what they were: no new key, no extra
engine run. Sheet 38 is not touched at all: its call passes neither new argument.

## 3. Design

### 3.1 The sweep gains two optional hooks (`housing_comparison.sweep_housing_trajectories`)

- `apply_trajectory(c2, trajectory)`: when given, replaces the sweep's own way of writing a trajectory into the
  config (setting `home_sale_yr` and repricing `next_housing_steps` with `priced_step`). The chain passes a hook
  that rebuilds a location-search candidate and writes it with `plan_variant._apply_candidate`, so every point of
  the sweep keeps the chosen ZIP's price, the search's own down payment and mortgage rate, the residency schedule
  (the state move follows the new move year), the second-sale pathway, and the keep-and-rent-out rental.
- `is_allowed(trajectory)`: when given, a point it refuses is never scored, in the coarse pass or the refine pass.
  The chain passes the location search's own rules, so the sweep cannot recommend a timing the location search
  would have refused.

Both default to `None`, and with both `None` the code path is the existing one, so Sheet 38's output does not move.

### 3.2 What the chained sweep may vary (`src/housing/chain.py`)

The rules the chain enforces through `is_allowed`, all taken from the user's own location-search request:

| Rule | Source |
|---|---|
| A sequential move 2 starts after move 1 | the search's `move_order` rule |
| No year with no housing between a sale and move 1 | `candidates.no_housing_gap_ok` |
| Never own two homes at once, when that box is on (not for a concurrent move 2) | `candidates.dual_ownership_ok` |
| Family presence, when it is on | `constraints.family_presence_ok` |
| A move's buy or rent flip only when the request's action for that move is Auto | `move1.action`, `move2.action` |
| Sell versus keep only among the dispositions the request searched | `original_home.disposition` |
| Keep and rent out, and rent out then sell: the sale year is held where the location search put it | the rental's own conversion and sale logic stays the location search's |

The sweep's year windows stay its own (3 years either side, inside the plan), not the location search's windows.
That is deliberate: the location search has already searched its own windows on its objective; the sweep's job is
a second opinion on timing on the LCV basis with Monte Carlo refinement, which is what Sheet 38 does.

The sweep is never handed a module that is off. When `housing_trajectory_comparison` is off for the plan, the API
refuses `chain_schedule_search: true` with a message that names the switch, and the panel does not show the box.

### 3.3 The response block

`schedule_search` (present only when chaining was requested):

- `ran` (bool), and `reason` when it did not run (no candidate to refine).
- `from`: the location search's pick as a trajectory; `recommended`: the sweep's pick. Each is
  `{sale_year, sale_label, step1, step2, label}` with `step1`/`step2` as `{type, year, label}` or `null`.
- `timing_changed` (bool), `objective` (`"lcv"`), `lcv_change` (the recommended point's LCV score less the
  location pick's, both from the sweep's deterministic pass, so the two numbers are on one basis).
- `candidates`: the refine pass's ranked points (at most 9), each with its trajectory, `lcv_score`,
  `mc_success_rate`, `feasibility_gate_met`, `rank_score` and `is_location_pick`.
- `deterministic_calls`, `mc_calls`, `all_infeasible`, and `locations` (the ZIP, city and state held fixed).

The **Apply** button is unchanged: it still applies the location search's recommended candidate. The refined
timing is shown, not applied, because it is ranked on a different objective (LCV with Monte Carlo) than the one
the user chose for the search, and an apply that silently swapped objectives would mislead. Applying the refined
timing is a possible follow-up.

### 3.4 Cost

The sweep's own bound: at most about 72 deterministic projections (two orderings, cached) and 6 to 9 Monte Carlo
runs at the plan's own path count capped at 200. It runs only when the box is on.

## 4. Tests

- `tests/test_housing_engine_chain_unit.py`: the sweep with no hooks is unchanged (same calls, same pick);
  `is_allowed` keeps refused points out of both passes; the chain's rule set (move order, gap, dual ownership,
  action and disposition limits, rental sale year held); the trajectory and candidate round trip; the response
  block's shape; `optimize_housing` without the flag returns no `schedule_search` key and makes no extra runs.
- `tests/test_housing_api_validation_contract.py`: the API refuses the flag while Housing Comparison is off.
- Golden masters: no engine or workbook output changes, so no pin moves; the golden equality and frozen-sample
  tests are run to confirm.
