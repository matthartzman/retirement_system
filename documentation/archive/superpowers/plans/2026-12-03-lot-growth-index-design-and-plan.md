# Lot Growth Index: Design and Implementation Plan

Status: implemented (approved 2026-12-03; merged 2026-12-04 in PR #579, release note `2026-12-lot-growth-index.md`)

Last verified: 2026-12-03

## 1. Problem

`LotEngine` (`src/core.py`) values every tax lot at today's price in every projection year, while account
balances grow at the account's return (limitation L1, `documentation/FINANCIAL_METHODS.md` section 7.6).
So in a later year a lot is worth too little: a sale of a given dollar amount consumes too large a fraction of
it, the gain per dollar sold is too small, tax-loss harvesting and gain harvesting look at today's gain, the
in-kind charitable gift picks by today's appreciation, and the terminal deferred-gain estimate
(`after_tax._lot_mv_basis_for_account`) applies today's basis ratio to a grown balance.

## 2. Goals and non-goals

Goals: a lot's value in year Y follows the price return its account earned up to Y; cost basis does not move;
money that enters a taxable account becomes lots at cost; the old behaviour is available by a plan setting.

Non-goals: per-symbol or per-asset-class return paths; allocation drift (L2); realizing losses on ordinary
withdrawals; changing HIFO ordering; lot growth for pre-tax, Roth and HSA accounts (a sale there has no tax
effect); annual rebalancing trades in the projection (it makes none).

## 3. Design

### 3.1 Growth source: one price index per taxable account

| Option | For | Against |
|---|---|---|
| **A. Per account (chosen)**: each taxable account's index compounds the price return its balance actually earned that year | Lots and balances cannot disagree; picks up account tilts, per-year and per-account Monte Carlo returns with no new assumption | All holdings of an account appreciate alike |
| B. Per asset class: capital-market class returns, rescaled so each account matches | Bonds appreciate less than equities | The engine has no class return path; the balances do not drift by class (L2), so this invents dispersion they do not have |
| C. Per symbol | Finest | No per-symbol return assumption exists anywhere in the plan |

Price return of account `a` in year `Y`: `r(a, Y) - d(a)`, where `r` is the rate
`apply_end_of_year_growth` used for the balance and `d` is the account's distribution yield (the part of the
return paid out as dividends and interest, taxed as income each year, so not price). `d` is zero when
`portfolio_income_reduces_growth` is off.

`index(a, plan_start) = 1`; `index(a, Y+1) = index(a, Y) * max(0, 1 + r(a, Y) - d(a))`. A sale in year Y uses
`index(a, Y)`: the engine draws before end-of-year growth. Today's prices (`LotEngine.prices`) are never
changed; `LotEngine.price_for(account, symbol, year)` returns `price * index`. Cash and money-market symbols
(`CASH*`, five-letter tickers ending `XX`, `SGOV`, `BIL`) stay at their price: they have no capital gain.

### 3.2 Basis

Unchanged by growth. Only a sale, a gift (both reduce quantity and basis together) and a harvest (resets
basis to the grown market value) move it.

### 3.3 Reinvestment and new money (new lots)

Only for a taxable account that already holds a non-cash lot; accounts without lot data keep the flat
`trust_gain_fraction` path untouched. New lots take the account's largest non-cash holding as their symbol
(the symbol does not affect any gain, since the index is per account), are dated January 1 of the year (the
same convention as harvest resets) and have basis equal to the money.

- **Reinvested distributions** (`reinvest_dividends`): `invested balance * d(a)` becomes a lot bought at the
  year-end price. Without this the reinvested value, already taxed as income, would have no basis.
- **Distributions not reinvested** stay in the account's cash sub-balance, outside the lots, as today.
- **Deposits** (year-end surplus sweep, equity and Other Asset sale proceeds, working-balance transfers) become
  a lot bought at that year's price, so it earns the year's growth like the balance does.
- **Deposits already tracked as basis-free** (home and rental sale proceeds, death step-up) are not turned
  into lots; they would be counted twice. They are recorded on the row as `_account_basis_free_deposits`.

### 3.4 Interaction with the rest of the engine

| Area | Effect |
|---|---|
| Withdrawals (`gain_on_withdrawal_detail`) | Lot market value and gain use the year's price. HIFO order is by basis per share, unchanged |
| Tax-loss harvesting, gain harvesting | Selection uses the year's price: fewer losses, more gain per lot. The 0% bracket headroom rule is unchanged |
| In-kind charitable gift (DAF) | Donatable value and embedded gain use the year's price |
| Owner draw selection `low_gain_first` | Ranks on grown gain ratios (same preview call) |
| Taxes | Realized gain feeds LTCG, NIIT, state, Social Security taxation, IRMAA and ACA as before |
| Terminal after-tax net worth, Roth objective | Basis ratio is taken at the price of the year after the terminal year; the step-up at death rules are unchanged |
| Rebalancing | The projection makes no rebalancing trades. The workbook's rebalancing tax estimate scores the starting lots at today's prices and is unchanged |
| Monte Carlo | Scalar paths build their own index from the path's returns (the same rates their balances use). The vectorized engine scales from deterministic rows and gets the effect only through them |
| Draw Forecast | Recorded sales are in grown dollars; first-year share estimates use index 1, so shares are right. The "fraction" shown for later years is of the engine's sale record and is unaffected |

### 3.5 State and repeat runs

The index and the lots the projection creates live on the `LotEngine`, so `deepcopy` (scenarios, Monte Carlo)
carries them. `LotEngine.begin_run()`, called at the start of `project()`, clears the index and removes the
created lots, so a second run on one config does not inherit a first run's prices or purchases. (Quantities
sold by an earlier run stay sold, as today.) `_clone_for_mc` must keep `lots_by_account` pointing at the
cloned engine's lots; today it keeps pointing at the base config's, so a harvest inside a path reaches the
caller's lots, which grown prices would make worse.

### 3.6 Setting and default

Plan row `Withdrawal Policy,,lot_growth`: `account` (default) or `flat` (the old behaviour: index 1, no new
lots). Read like `lot_method`, with no page control. Default `account` because flat prices understate gains in
every year after the first. A config built without the key behaves as `account`.

### 3.7 Performance

One index update per taxable account per year and an O(1) lookup per lot read. At most two new lots per
taxable account per year (about 70 over a 35-year plan against dozens of imported lots). No new projection
runs. Measure the deterministic projection time before and after on the frozen plan.

### 3.8 Error and edge cases

Price return of -100% or less floors the index at 0 (value 0, no sale). A symbol with no price stays at 0, as
today. `year=None` means today's price. A year past the last recorded one uses the last index.

## 4. Known limitations left

- All non-cash holdings of one account appreciate alike (option B not built).
- A loss on an ordinary withdrawal is still not realized (gain is floored at zero); under falling-market Monte
  Carlo paths this overstates tax slightly.
- At the first death the balance moves to the survivor's account but the lots stay under the old account id
  (unchanged behaviour).
- HIFO compares basis per share across different symbols (unchanged behaviour).

## 5. Implementation plan

Estimates are relative to a 5-hour Pro-plan session. Check `/usage` against them as the plan runs.

| Phase | Work | Model, effort | Usage | Drives context | Expensive step, and how to scope it |
|---|---|---|---|---|---|
| 1 | `src/lot_growth.py` (index, `price_for`, `begin_run`, year-end purchases), `LotEngine` reads through it; unit tests first | Sonnet, medium | light | `core.py` LotEngine region only | none |
| 2 | Wire growth: `GrowthResult` price returns, growth stage, basis-free deposit record at three sites, `lot_growth` parse, `_clone_for_mc` alias, TLH, gain harvest, after-tax; projection-level tests first | Sonnet, medium | moderate | `engine_kernels.py` and stage regions | Reading `deterministic_engine.py`: Grep and read regions only |
| 3 | Run targeted and fast tiers; fix fallout; time the projection | Sonnet, medium | moderate | test logs | Repeated full runs: run named files first, one fast-tier pass at the end, few workers |
| 4 | `regen_golden_master.py measure`, hand-verify one delta, merge `origin/main`, record pins and phase baseline | Sonnet, medium | moderate to heavy | build-time tests (about 90 s per build), baseline diffs | Phase golden and slow tier: run only those files; never loop regenerate-run |
| 5 | `FINANCIAL_METHODS.md` L1, `DESIGN.md` if it describes lots, diagram, changelog, fast gates, PR | Haiku or Sonnet, low | light | doc Greps | none |

### Tasks and tests

1. `tests/test_lot_growth_unit.py`: index is 1 at plan start; compounds `r - d`; basis unchanged; sale in a
   later year consumes the right fraction and gain; cash symbol flat; `flat` setting records nothing;
   `begin_run` removes created lots; reinvested and deposited money create lots with basis equal to the money;
   account without lots untouched; `deepcopy` independent.
2. `tests/test_lot_growth_projection_functional.py`: a projection of a synthetic taxable account realizes the
   hand-computed gain in year 2; running `project` twice on copies gives equal rows; `flat` reproduces the old
   gain; harvest selection sees grown price; terminal basis ratio uses grown prices.
3. Goldens: `python tools/regen_golden_master.py measure`, hand check, then `regen --reason` and
   `python tools/golden_compare.py record --reason ...`; `pytest tests/test_phase_golden_equality_regression.py -v`.

Commit after phases 1 to 3 (code and tests), then phase 4 (pins), then phase 5 if separate.

## 6. Test strategy and verification

Hand case: one taxable account, one lot of 100 shares, price 10, basis 600; return 10%, distribution yield 2%,
not reinvested. Year 1 price 10, year 2 price 10.8. Selling 540 in year 2 sells half: basis 300, gain 240
(today's engine: sells 54%, basis 324, gain 216).

## 7. Open questions for the owner

Asked with measured numbers before goldens are recorded (section 3.6 default).
