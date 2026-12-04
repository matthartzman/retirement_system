# Portfolio Draw Forecast — Design

Status: implemented (merged to main in PRs #560 to #564 and #570; owner answers in §12, Phase 0 findings in §5.1; optional Phase 8 not built, see BACKLOG.md. Current behavior: `DESIGN.md` §4.20 and `FINANCIAL_METHODS.md` §7)

Last verified: 2026-12-02

## 1. Problem

The projection already decides **how much** comes out of each account each year: the
withdrawal cascade writes `row['_account_withdrawals']` (account → dollars) on every projection
row, and the taxable pass sells lots through `LotEngine.gain_on_withdrawal` (HIFO with a
long-term preference). The household cannot act on that. It is annual, it names an account but
not a holding, and the lots the engine sold are thrown away (`_realize_taxable_gain` keeps the
gain and drops the `consumed` list).

The Portfolio Draw Forecast turns the plan's annual draws into a schedule the household can
follow:

- **When**: the month of each draw, for the near term.
- **From where**: the account.
- **What to sell**: the holding or tax lot, with an estimated amount, gain and holding period.
- **Why**: the rule that set the month and the holding (cash need, RMD deadline, a lot turning
  long-term, rebalancing).

## 2. Principles

1. **The engine decides amounts. The forecast only schedules and itemizes them.** For each
   year and account, the forecast's draws add up to the engine's `_account_withdrawals` exactly.
   This is an invariant with a test. The forecast never changes a projected number, a tax or
   a golden master.
2. **The forecast sells the same taxable lots the engine taxed.** It does not run its own lot
   choice for taxable accounts. The engine records what it sold, and the forecast reads that.
   The two cannot disagree. This is the same "shared selection" rule as TLH and gain harvesting
   (DESIGN Part A §6.6).
3. **It is read-only and runs after the build.** It reads the newest saved result snapshot,
   like `cash_view.plan_year_withdrawals`. It does not run the engine. A plan with no build
   shows "Build the plan to see the draw forecast."
4. **Detail drops off with distance.** Monthly and lot-level detail for the near term, where
   holdings and prices are real. Annual by account and asset class after that. Later years are
   labelled as estimates.
5. **Separate feature.** It has its own page, service, route and Plan Features switch, which is
   **on by default**. A plan with the switch off runs exactly as it does today. Its dependencies
   on other optional features are declared in the module catalog and enforced (§13).

## 3. Scope

In scope:

- Deterministic baseline projection only.
- Accounts the cascade draws from: taxable/trust, pre-tax/IRA (RMDs included), Roth, HSA.
  Cash/checking is the destination, not a source.
- A **rolling monthly window**: 24 months from the current month (setting
  `draw_forecast_window_months`, 6 to 36, default 24). It moves forward each month, so it
  usually spans three calendar years. The window's last partial year is covered monthly up to
  the window's end and annually after that.
- An **annual view** from the first full year after the monthly window to the plan's end year.
- Current year: subtract what has already been withdrawn year to date (the cash ledger's
  `external_withdrawal`, `cash_view.withdrawals_by_status`), so the page shows what is **left
  to draw**.

Out of scope (listed in §10):

- Monte Carlo paths or percentile draw bands.
- Placing trades, or any link to a broker.
- Changing the cascade order or amounts. That is the Withdrawal Sequencing lever.
- Intra-year market timing.

## 4. Inputs

| Input | Source | Used for |
| --- | --- | --- |
| Per-year, per-account draws | newest result snapshot, `projection_rows[*]._account_withdrawals` | annual amounts to schedule |
| RMD, Roth conversion, QCD and HSA figures | same rows (`rmd*`, `roth_conv*`, `qcd*`, `hsa_wd`) | timing rules |
| Account balances by year | same rows | scaling holdings for later years |
| Lot sales the engine made | **new** `EvLotSale` events in the snapshot's `event_log_json` (§5) | taxable "what to sell" |
| Current holdings and lots | `holdings_lots` dataset (account, symbol, purchase date, shares, price) plus the price cache | today's holdings, long-term dates |
| Target allocation | `target_allocation` dataset, `allocation_policy.canonical_asset_class` | rebalancing choice in tax-advantaged accounts |
| Cash on hand and reserve floor | Checking & Savings balances; the plan's cash-reserve setting | when cash runs low |
| Monthly income and outflows | plan rows: salary, Social Security start month, pensions and annuities, Medicare premiums, estimated-tax dates | monthly cash need |
| Year-to-date withdrawals | cash ledger (`cash_view.withdrawals_by_status`) | current-year remaining |
| Birth dates | household members | 59½, RMD start age |

## 5. Engine change: record the lots it sells

This is the only engine change. It adds a record and changes no number.

- New event type in `src/core.py`, next to `EvWithdraw`:
  `EvLotSale = namedtuple('EvLotSale', ['year', 'acct', 'symbol', 'purchase_date', 'amount', 'basis', 'gain', 'long_term', 'reason'])`.
  `reason` is `withdrawal`, `tlh` or `gain_harvest`.
- `LotEngine` gets `gain_on_withdrawal_detail(...)`. It runs the same selection as
  `gain_on_withdrawal` and returns rich records (lot, amount sold, basis, gain, term).
  `gain_on_withdrawal` becomes a thin wrapper so its return value is unchanged for every
  existing caller.
- `_realize_taxable_gain`, `_apply_tax_loss_harvesting` and `_apply_gain_harvesting` in
  `withdrawal_cascade_investment_tax.py` emit `EvLotSale` through the existing `emit` sink.
  They emit only when `c.get('_record_lot_sales')` is true.
- `report_compute` sets `_record_lot_sales` only for the build's baseline projection, and only
  while `feature_enabled(c, 'draw_forecast')` is true. Monte Carlo
  paths, stress scenarios, `run_scenario` and the optimizers never set it, so they do no extra
  work.
- Events are not row keys. `golden_compare.diff` flags any new row key as "unexpected key".
  Because events stay out of the rows, `engine_rows` goldens do not move. Events already reach
  `result_snapshots.event_log_json` through `save_result_snapshot`.
- **Fixed-point caveat.** The investment-tax cascade can re-run the gain stack within a year. The
  emit must happen only on the mutating pass (`mutate=True`), never on a preview, so each lot
  sale is recorded once. A test checks that the `EvLotSale` amounts for an account and year
  add up to the taxable draw realized through the lot engine.

When lot coverage is below 10% (`LotEngine.use_lots` is false), the engine uses the flat gain
fraction and no lot events exist. The forecast then shows the taxable draw by asset class,
using the rebalancing rule in §7.2, and says that lot data is too thin.

### 5.1 Phase 0 findings (2026-12-02)

Checked with Grep and targeted reads. Items 1 to 3 hold; items 4 to 6 change the design or the plan.

1. **Event log path.** `report_compute.py:274` stores `pipeline_result.event_log()`, which is
   `[e.__dict__ for e in self.events]` over `StageEvent` objects. The engine's `emit` appends
   whatever it is given to a local `event_log` list (`deterministic_engine.py:1386`). The
   rows are not touched. `save_result_snapshot` writes the log as `event_log_json`.
   **Open for Phase 2:** the log is built from `StageEvent` and dataclass `__dict__`, so check
   how `EvWithdraw` namedtuples are converted before choosing the `EvLotSale` shape.
2. **Goldens.** `projection_event_log` is read only by `result_contract.py:339` and one test. No
   `src/reporting/` sheet renders it. A new event type moves no workbook sheet or KPI.
3. **Sinks.** There is no no-op sink. Every run, Monte Carlo paths included, appends to its own
   local `event_log`. The `_record_lot_sales` gate is therefore needed for cost, not only for
   tidiness: without it every Monte Carlo path would build lot records and keep them.
4. **Call sites (changes Phase 2).** `LotEngine.gain_on_withdrawal` has exactly one caller,
   `_realize_taxable_gain` (`withdrawal_cascade_investment_tax.py:223`), with `mutate=True`.
   It is called twice, from the fixed-point loop (lines 402 and 427). It takes **no `emit`**,
   so Phase 2 adds an `emit` parameter and passes it from both call sites. **The harvesting
   functions do not use `gain_on_withdrawal`**: `_apply_tax_loss_harvesting` and
   `_apply_gain_harvesting` select lots through `gain_harvest.py` and the TLH helpers. Their
   `EvLotSale` emission needs its own look in Phase 2 and is not a one-line addition.
5. **Dependencies (changes §13.1).**
   - **Asset Allocation is not a switch.** `asset_allocation` is a core, always-on module
     (`optional` is false). `validate()` rejects a `degrades_without` on a core module. It
     cannot be a hard or soft dependency. The target allocation is plan data, read whatever
     the module does. It is declared as the input `_in("planning_levers", "targets")` in
     `requires_inputs`, and §13.2 lists it as a degrading input.
   - **The harvesting toggles gate sheets only.** The engine reads `tlh_policy` and
     `gain_harvest_policy` (`apply` mode), never the `tax_loss_harvesting` or
     `gain_harvesting` toggles. They are not dependencies. The forecast shows whatever the
     engine did.
   - **Reserve Requirements** is `optional`, `csv_row=False`, default on, and owns no sheet.
     Nothing in `src/` reads its toggle: it only gates the `assets_home_cash` nav step. The
     engine's reserve is `liquidity_buffer_for_year(c, year)` (years of spending held in a
     named bucket) and `liquidity_reserve_floor(...)` in `engine_kernels.py:1582`. That floor
     is per bucket and may name a non-cash bucket. §6.2 must read the **cash** floor from
     the same settings and say which bucket it is when it is not cash. Settled in Phase 3.
   - **The resolver ignored sheetless modules (changes Phase 1).**
     `effective_enabled_modules()` and `module_status()` iterated `OPTIONAL_MODULE_SHEETS`, the
     keys that own a workbook sheet. Neither `draw_forecast` nor `reserve_requirements` has
     one, so the hard dependency would never have been enforced and `required_by` would
     never have appeared. Phase 1 adds `PREREQ_SWITCH_KEYS` (sheet owners plus sheetless
     optional modules that stand in a hard-prerequisite relation) and uses it in those
     two functions. Today it adds exactly two keys, so no
     other module's status changes.
   - `prerequisite_outputs("draw_forecast")` returns `["reserve_requirements"]`, resolved the
     same way as `life_insurance_need` and `survivor_stress_test`.
   - `qcd_giving` is a plan flag (`gate_kind` plan flag), a valid soft target.
     `account_import` is an optional module, also valid.
6. **Financial Insights (changes Phase 6).** `financial_trends_reporter/projections.py` does not
   read `result_snapshots`. It reads a projections file that sits beside the plan's workbook,
   located through the build results (`read_build_results`, `snapshot.artifacts`) and checked
   against the build id. The card's data path in §14 must follow that, or the build must
   write the lot events and holdings the card needs into a file Insights can read. Settled in
   Phase 6.

## 6. When: the monthly schedule

### 6.1 Monthly cash need

For each month in the window:

```
need[m] = outflows[m] − inflows[m]
outflows = spending / 12 (plus dated large purchases in their month)
         + Medicare and health premiums (monthly)
         + estimated tax payments (Apr 15, Jun 15, Sep 15, Jan 15), sized from the row's
           total tax minus withholding
         + property tax and insurance in their due months, where dated; otherwise spread evenly
inflows  = net salary, Social Security from its start month, pensions and annuities,
           note receipts, rental net (monthly)
```

The months come from the plan's own dates: retirement month, Social Security claim month,
pension start. A stream with no month spreads evenly over the year. The monthly needs for a
year are scaled so they add up to that row's cash gap. The schedule then funds the same
dollars the engine funded.

### 6.2 Draw trigger: the floor and a one-month look-ahead

The cash balance is simulated month by month, starting from today's checking and savings
balances. There is one trigger policy, and it looks one month ahead. A draw is scheduled in
month `m` when either of these is true:

1. **The floor is hit now.** Cash at the start of `m` is below the reserve floor.
2. **Next month's need would hit it.** Cash at the start of `m`, minus the forecast net need of
   `m` and `m+1`, would fall below the floor.

```
draw in m  if  cash[m] < floor
           or  cash[m] − need[m] − need[m+1] < floor
size       =   floor − (cash[m] − Σ need[m .. m+k−1])   for k = draw_forecast_cover_months
               (default 3, range 1 to 12), rounded up to $500, never below 0
```

So a draw lands at least one month before the floor would be breached. This leaves time to
settle a sale (T+1) and move the money. A big dated outflow, such as an April estimated-tax
payment, triggers a draw in March. The floor is the Reserve Requirements floor (§13).

The look-ahead uses `need[m+1]` even when `m+1` is past the window's end. The last window month
reads the first month of the next year's row, scaled the same way as §6.1.

Each triggered draw is funded from the year's remaining per-account budget in the order set by
§6.3. A trigger in a year whose budget is used up is shown with the flag "plan has no more draws
budgeted this year". The engine's annual amounts are not changed (principle 1).

### 6.3 Which account funds a draw in a given month

The order follows the cascade. These timing rules can move dollars between months but never
between accounts or years:

| Rule | Effect |
| --- | --- |
| **RMD first** | Dollars that count toward the RMD fund the earliest draws, since they must come out anyway. Any RMD left unused is scheduled in **December**, which leaves it invested longest. The first RMD may wait until **April 1** of the next year. The page shows this as an option, and the forecast assumes the RMD is taken in the year the engine took it. |
| **QCD before RMD** | A planned QCD is scheduled before any RMD cash draw in the year, because the first dollars out count toward the RMD. |
| **Roth conversion** | A transfer, not a draw. It is scheduled in **December**, once the year's income is known, and the tax on it goes into the January 15 estimated payment. |
| **Short-term to long-term** | A taxable lot the engine sold as long-term that is still short-term today is held until the month after its first anniversary (`holding_period` rules, long-term after the anniversary). The draw uses other budget first. If no other budget can cover it, the lot is flagged "sell after <date> to keep long-term treatment". |
| **Gain harvesting** | **December**, after the year's income is clear. |
| **Tax-loss harvesting** | Not dated. Shown as "when the lot is below basis". The engine's TLH lots are listed with the year only. |
| **59½** | A pre-tax draw before the member reaches 59½ (birth date plus 59 years 6 months) is moved to the 59½ month or later. If it cannot be moved, it is flagged as a possible early-withdrawal penalty. The engine's `early_distribution` exceptions, such as the rule of 55, are respected when present. |
| **HSA reimbursement** | Any month. It is matched to the months of the qualified expenses in the HSA expense bank when known. |
| **Roth** | Last, as in the cascade. Contributions come out before earnings (ordering rules). The first-contribution year from Account Tax Basis gives the 5-year date. A draw of earnings before that date is flagged. |

**Invariant.** For every year in the window and every account, the scheduled months add up to
the engine's amount. Months already past in the current year hold the year-to-date actuals,
not forecasts.

## 7. What: the assets to sell

### 7.1 Taxable and trust accounts

These come from the engine's `EvLotSale` records for that year and account:

- Shown per lot: symbol, purchase date, estimated dollars, estimated gain, short- or long-term,
  reason.
- **Estimated shares** for the first year: amount ÷ today's price.
- **Later years**: shown as a fraction of the lot ("about 40% of the 2019-03 VTI lot") rather
  than shares. The engine's `LotEngine.prices` are today's prices held flat, while account
  balances grow (§10, limitation L1), so later-year share counts would be false precision.
- The engine's draws for a year are split across that year's monthly draws in lot order, HIFO
  with long-term first, which is the engine's own order. The short-to-long-term rule in §6.3
  can only move a lot later within the year.

### 7.2 Tax-advantaged accounts (pre-tax, Roth, HSA)

A sale inside these accounts has no tax effect, so the choice is about **rebalancing**. A new
pure function, `select_rebalancing_sales(holdings_by_class, targets, amount)`, does this:

1. Use any cash or money-market position in the account first.
2. Then sell from the asset classes most **over target**, measured against the household's
   target allocation and applied to that account's holdings. This is a greedy fill, bringing the
   most overweight class down to the next-most overweight, then both together, and so on.
3. Within a class, sell the largest position first. It is listed by symbol.

The first year uses today's holdings and prices. Later years scale each account's holdings in
proportion to the engine's start-of-year account balance. Asset classes grow at the same rate,
so drift is not modeled (limitation L2). Later years are therefore shown **by asset class**, not
by symbol.

### 7.3 Asset location note

When the same rebalancing need could be met more cheaply in another account, for example
selling an overweight bond fund in the IRA instead of an equity lot with a gain in the taxable
account, the page shows a one-line note. It never changes the engine's account split. That
remains the cascade's job.

## 8. Output

### 8.1 Service result (`draw_forecast_v1`)

```json
{
  "schema": "draw_forecast_v1",
  "as_of": "2026-12-02",
  "snapshot": {"created_at": "...", "first_year": 2026},
  "settings": {"window_months": 24, "cover_months": 3, "floor": 0},
  "readiness": {"ready": true, "missing": [], "degraded": []},
  "months": [
    {"month": "2027-01", "cash_start": 0, "need": 0, "draws": [
      {"account": "...", "type": "taxable", "amount": 0, "rule": "cash_floor",
       "assets": [{"symbol": "VTI", "purchase_date": "2019-03-11", "amount": 0,
                   "est_shares": 0, "est_gain": 0, "long_term": true}],
       "flags": []}
    ], "cash_end": 0}
  ],
  "years": [
    {"year": 2029, "by_account": {"...": 0}, "by_asset_class": {"US Equity": 0},
     "realized_gain": 0, "estimate": true}
  ],
  "current_year": {"planned": {"...": 0}, "withdrawn_ytd": {"...": 0}, "remaining": {"...": 0}},
  "notices": ["..."],
  "limitations": ["L1", "L2"]
}
```

All dollars are rounded to cents at the boundary (`money.py` conventions).

### 8.2 Planner page

The page is **Draw Forecast**, in the **Analyze** nav group, gated by a Plan Features switch
(**on by default**). It has three parts, under a readiness strip that lists missing inputs and
features that are off (§13):

1. **Next 24 months** (the window setting): a calendar table with the month, the cash need, each draw (account,
   amount, what to sell) and the reason. Flags are shown as notices. Each draw expands to its
   lots.
2. **By year**: an annual table by account to the plan's end, with an asset-class column for
   tax-advantaged accounts and the realized gain for taxable accounts. Years past the monthly
   window are marked as estimates.
3. **This year so far**: planned, withdrawn and remaining by account.

The page also offers a CSV export. A workbook sheet is a later, optional phase.

Wording follows the UI vocabulary lint. Use "Build", not "Rebuild". Failures use
`showFailure(...)`.

### 8.3 Route

`GET /api/draw-forecast` lives in a new module, `src/server/draw_forecast_routes.py`, declared
`writes=READ, remote=REMOTE_OK`. Optional query parameters: `window_months`, `cover_months`.
When the switch is off, the route returns `{"enabled": false}` with the click path to turn it
on, not an error. The request values are saved as plan settings only when the household changes
them on the page, through the existing settings write path, not this route.

## 9. Module layout

| Module | Kind | Responsibility |
| --- | --- | --- |
| `src/core.py` | edit | `EvLotSale`; `LotEngine.gain_on_withdrawal_detail` |
| `src/projection_stages/withdrawal_cascade_investment_tax.py` | edit | emit `EvLotSale` (gated) |
| `src/report_compute.py` | edit | set `_record_lot_sales` for the baseline build while the switch is on |
| `src/module_catalog.py` | edit | the `draw_forecast` entry with its hard and soft dependencies (§13) |
| `src/draw_forecast.py` | new, pure | build the result from rows, events, holdings, settings; owns the invariant and `readiness` |
| `src/draw_timing.py` | new, pure | monthly cash need, floor and look-ahead trigger, timing rules (§6) |
| `src/draw_asset_selection.py` | new, pure | taxable lot split; `select_rebalancing_sales` (§7) |
| `src/server_services/draw_forecast_service.py` | new | loads the snapshot, datasets, cash ledger; calls `draw_forecast` |
| `src/server/draw_forecast_routes.py` | new | the GET route |
| `frontend/js/dashboard_decomp_draw_forecast.js` | new | the page |
| `financial_trends_reporter/next_draw.py` (plus the Current Snapshot view) | new | the Insights card (§14) |

The three pure modules take plain dicts and lists and return plain dicts. They have no store or
clock access; `as_of` is passed in. That keeps them unit-testable, the same pattern as `tlh.py`
and `gain_harvest.py`.

## 10. Limitations (shown on the page)

- **L1 Flat lot prices.** The engine values lots at today's price in every year while account
  balances grow, so later-year lot fractions and gains are approximate. A real fix would add a
  per-symbol growth index to `LotEngine`. That changes engine output and needs a golden
  re-record, so it is a separate follow-up.
- **L2 No drift in later years.** Asset classes are assumed to grow together after the first
  year.
- **L3 Annual engine.** Months are a schedule laid over annual results. Monthly returns,
  sequence risk inside a year and intra-year tax timing are not modeled.
- **L4 Baseline only.** Not a Monte Carlo band. A bad market year changes the right draws.
- **L5 Not advice.** It shows what the plan's own rules imply. Trades are the household's
  decision. Wash-sale and tax questions belong with a tax advisor. This follows the wording
  of the Wash sales page.

## 11. Testing

- **Unit, pure modules**: monthly need adds up to the year's gap; the trigger fires on "below the floor now" and on
  "next month's need would breach it", and does not fire when neither holds; a window that
  crosses into a third calendar year; every timing
  rule in §6.3, with one test per rule; `select_rebalancing_sales` on hand-built holdings,
  including cash-first, ties and an amount larger than the account; the 59½ month boundary;
  the April 1 first-RMD case.
- **Invariant (property-style)**: for the frozen sample plan and the demo plan, the scheduled
  draws per year and account equal `_account_withdrawals` within one cent.
- **Engine**: `EvLotSale` amounts equal the lot-engine taxable draw per account and year; no
  events when `_record_lot_sales` is unset; preview (`mutate=False`) calls emit nothing.
- **No-drift guard**: run `tests/test_phase_golden_equality_regression.py` locally. It is slow
  and nightly only. It must stay equal with no re-record.
- **Contract**: `/api/draw-forecast` response shape; returns "no build" cleanly; a READ route.
- **Frontend**: a Playwright smoke test for the page and its switch. Do not grep frontend
  source (`test_freeze_frontend_source_grep`).

## 12. Owner decisions (2026-12-02)

1. **Monthly window:** rolling 24 months, configurable (`draw_forecast_window_months`, 6 to 36).
2. **Draw trigger:** draw when cash hits the floor, or when next month's forecast need would
   make it hit the floor. This is the only policy. The quarterly and annual options are dropped
   (§6.2).
3. **Financial Insights card:** yes. See §14.
4. **Switch default:** on.
5. **Dependencies:** dependencies on other optional features are noted and enforced. See §13.

## 13. Dependencies on other features

The feature's catalog entry is `draw_forecast`. It uses the two relationships the catalog
already has (`src/module_catalog.py`, #330 §3.4), so the enforcement runs through
`feature_enabled()` and the existing prerequisite resolver. This is not new code at each call
site.

- **Hard** (`requires_outputs`): the feature cannot work without it. The resolver
  auto-enables it while Draw Forecast is on, and the module status reports it as
  `required_by: ["draw_forecast"]`.
- **Soft** (`degrades_without`): the feature still works, but says less. The resolver does not
  read it. The page's readiness strip shows it (forward direction), and so does a warning on the
  other feature's switch (reverse, `soft_dependents()`).

### 13.1 Feature switches

| Feature (catalog key) | Kind | Why | When it is off |
| --- | --- | --- | --- |
| Reserve Requirements (`reserve_requirements`) | **Hard** | The draw trigger is the cash floor this feature owns (§6.2). | Kept on by the resolver while Draw Forecast is on. Its switch shows "Required by Draw Forecast". |
| Asset Allocation (`asset_allocation`) | **None (Phase 0)** | It is a core, always-on module with no switch, so it cannot be a dependency. The target allocation that drives the rebalancing choice (§7.2) is plan data and is read regardless. | Not applicable. A missing target allocation is the input `planning_levers/targets` in §13.2. |
| Third-party auto-import (`account_import`) | Soft | Year-to-date withdrawals come from the cash ledger it fills. | The current year shows planned draws only, with no "withdrawn so far" or "remaining", and a notice. |
| Charitable Giving, QCD flag (`qcd_giving`) | Soft | The QCD-before-RMD rule (§6.3). | The rule is skipped. That is correct, since there is no QCD. |
| Tax-Loss Harvesting (`tax_loss_harvesting`), Gain Harvesting (`gain_harvesting`) | **None (Phase 0)** | Their toggles gate only their sheets. The engine follows `tlh_policy` and `gain_harvest_policy`, so the forecast shows whatever the engine did (§6.3). | Nothing. |
| Rental Properties, Equity Compensation, Disability Income, Spending Tracker / YTD | None | They change the engine's amounts, which the forecast reads as given. Rental and equity monthly inflows are used when present. | Nothing. |
| Monte Carlo (`market_luck_stress_test`) | None | The forecast is baseline-only (L4). | Nothing. |

### 13.2 Data inputs (`requires_inputs`)

These are not switches, so the resolver cannot turn them on. The service checks them and
returns `readiness`. The page shows each one as a checklist item with a link to the page where
it is entered.

| Input | Blocking? | When it is missing |
| --- | --- | --- |
| A completed build (result snapshot) | Blocking | "Build the plan to see the draw forecast." |
| A build made while Draw Forecast was on (so it has `EvLotSale` events) | Blocking for lot detail | Accounts and amounts still show. Taxable lots show "Build again to see which lots to sell." |
| Holdings lots with cost basis (≥10% coverage, `LotEngine.use_lots`) | Degrades | Taxable draws are shown by asset class, with a notice (§5). |
| Target allocation (`planning_levers/targets`) | Degrades | Tax-advantaged sales are split in proportion to holdings, with a notice (§7.2). |
| Checking & Savings balances | Degrades | The schedule starts from a cash balance of zero, with a notice. Every month with a need then draws. |
| Member birth dates | Blocking | Needed for the 59½ and RMD-age rules. These dates are already required by the core plan. |

### 13.3 Dependents of Draw Forecast

- **Insights "Next draw" card** (§14): shown only while `feature_enabled(c, 'draw_forecast')`
  is true. Turning Draw Forecast off warns: "Turning Draw Forecast off also removes the Next
  draw card from Financial Insights."
- **Engine lot recording:** `report_compute` sets `_record_lot_sales` only while the feature is
  on. That is the only engine-side effect, and it does not change any number.

### 13.4 Enforcement and tests

- The catalog entry declares `requires_outputs=("reserve_requirements",)`, a
  `degrades_without` entry for each soft row (`account_import` and `qcd_giving` only, per Phase 0), `requires_inputs`, `dashboard_step="draw_forecast"`,
  `optional=True`, `csv_row=False` and `default_on=True`. `validate()` and the existing
  catalog tests cover the shape.
- Every read of the switch goes through `feature_enabled()`.
  `tests/test_module_toggle_call_site_enforcement.py` fails on a raw `c['opt']` read.
- New test `tests/test_draw_forecast_dependencies_functional.py`:
  - With Draw Forecast on and Reserve Requirements saved off, `feature_enabled` reports Reserve
    Requirements on, and the status shows `required_by`.
  - With Draw Forecast off, Reserve Requirements follows its own switch.
  - `soft_dependents()` names Draw Forecast for each soft row.
  - The service's `readiness` lists each missing input and each soft feature that is off.

## 14. Financial Insights "Next draw" card

This card goes on the Current Snapshot view of the Financial Insights app
(`financial_trends_reporter/`):

- One line: "Next planned draw: **March 2027**, **Joint brokerage**, **$18,500**. Sell VTI
  (2019 lot), about 210 shares." A second line shows the month after it.
- Clicking the card opens the Planner's Draw Forecast page. It is a link only. The two apps
  stay separate processes.
- **Data:** Insights already reads the planner's newest build for Recent Projections
  (`financial_trends_reporter/projections.py`). The card calls the same pure
  `draw_forecast.build_draw_forecast`, with the same inputs, through a small reader in
  `financial_trends_reporter/` that imports `src` modules, as `live_snapshot.py` and
  `realized_tax_line.py` already do. There is no HTTP call to the planner.
- **Prices:** the card uses the snapshot's live prices for the share estimate, so it agrees
  with the rest of the snapshot.
- **Gated:** hidden when the switch is off or `readiness.ready` is false. When the build is
  older than the current month, it shows "Plan built <date>; numbers may be stale".
- **Remote mode:** the card follows the Current Snapshot's existing remote rules. It adds no
  new route to the remote allow-list.
