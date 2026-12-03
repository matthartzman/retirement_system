# Portfolio Draw Forecast — Implementation Plan

Status: approved (in progress; see Status of phases. Design: `2026-12-02-portfolio-draw-forecast-design.md`, owner decisions in its §12)

Last verified: 2026-12-03

## Status of phases

As of 2026-12-03. "Done" means committed, not necessarily merged.

| Phase | State | Where |
| --- | --- | --- |
| 0 Spike | Done, merged | `main` (design §5.1, pull request 561) |
| 1 Switch and dependencies | Done, merged | `main` (pull request 561) |
| 2 Lot-sale recording | Partly done, merged | `main` (pull requests 560 and 561). **Not done:** `report_compute` does not set `_record_lot_sales`, and the engine's `_lot_sale_events` are not added to the saved event log |
| 3 Pure forecast core | Done, merged | `main` (pull request 561) |
| 4 Service and route | Done, merged | `main`. A follow-up supplies the rule inputs the plan and engine rows hold; what is still not supplied is in `FINANCIAL_METHODS.md` §7.3 |
| 5 Planner page | Done, merged | `main` (pull request 563) |
| 6 Insights card | Done, merged | `main`. Browser-checked on a sample build on 2026-12-03 (standalone mode, which shows no link) |
| 7 Documentation | Done, merged | `main`. DESIGN §4.20 rechecked against the built page on 2026-12-03 |

Do not archive this plan or its design until Phase 2 is finished and merged.

> **Usage check.** The estimates below are relative, not measured. Check `/usage` at the end of
> each phase against the rating given. If a phase runs more than about 1.5× its rating, stop
> and rescope before starting the next one.

## Overview

| Phase | What | Model / effort | Usage (5-hour Pro session) |
| --- | --- | --- | --- |
| 0 | Confirm assumptions (spike, no product code) | Sonnet / medium | Light |
| 1 | Feature switch and dependency enforcement (catalog) | Sonnet / high | Light to moderate |
| 2 | Engine records lot sales (`EvLotSale`) | Opus / high | Moderate |
| 3 | Pure forecast core (timing, selection, assembly, readiness) | Opus / high | Heavy |
| 4 | Service and route | Sonnet / medium | Moderate |
| 5 | Planner page | Sonnet / high | Moderate to heavy |
| 6 | Financial Insights "Next draw" card | Sonnet / medium | Moderate |
| 7 | Documentation | Sonnet / low | Light |
| 8 | (Optional, later) Workbook sheet, lot growth index | — | — |

Order: 0 → 1 → 2 → 3 → 4 → 5 → 6 → 7. Some work can overlap:

- Phase 3's selection and timing modules (3a, 3b) depend only on the design, so they can run
  in parallel with Phases 1 and 2.
- Phase 3c (assembly) needs Phase 2's event shape and Phase 1's catalog key.
- Phases 5 and 6 both need Phase 4 but not each other.

Each phase is one PR off `main`. Run `python tools/fast_gates.py` before every push.

---

## Phase 0: Confirm assumptions (spike)

**Goal.** Check the things the design relies on before writing code.

1. `report_compute.py:274` stores `pipeline_result.event_log()`. Confirm that every emitted
   namedtuple reaches it, including a new type, and how it is serialized.
2. Find whether any **required** workbook sheet, KPI or `golden_compare.capture` field renders
   the event log. If one does, a new event type would move a golden. Grep `src/reporting/` for
   `projection_event_log` and `event_log`.
3. Find whether Monte Carlo, `run_scenario` and the optimizers pass a real `emit` sink or a
   no-op. This decides whether the `_record_lot_sales` gate is strictly needed or only saves
   time.
4. In `withdrawal_cascade_investment_tax.py`, find every call of `gain_on_withdrawal` and
   whether it is the mutating pass (the fixed-point loop around lines 300–500).
5. **Dependencies (design §13.1):**
   - Is the target-allocation input present and read while `asset_allocation` is off? If not,
     make it a hard dependency.
   - Do the `tax_loss_harvesting` and `gain_harvesting` toggles gate the engine's harvesting or
     only their sheets? If only the sheets, drop them from the soft list.
   - Is `reserve_requirements` default-on, and where is the floor value read
     (`cash_tax_floor.py`, `cash_accounts.py`)?
   - Does `prerequisite_outputs()` resolve a module key such as `reserve_requirements` the way
     `life_insurance_need` resolves `survivor_stress_test`?
6. How Financial Insights reads the planner's newest build (`financial_trends_reporter/projections.py`)
   and its plan config, for Phase 6.

**Output.** A short note added to design §5 and §13. Change the design wherever an
assumption fails.

- Model: Sonnet, medium effort.
- Usage: **light**. Grep-driven, with targeted reads of about 300 lines.
- What drives it: `deterministic_engine.py` (1,600 lines), `module_catalog.py` (about 2,000
  lines) and `withdrawal_cascade_investment_tax.py` (511 lines). Read them with Grep plus
  `offset`/`limit` only. Never open a whole file of that size; the large-file hook refuses it
  anyway.

---

## Phase 1: Feature switch and dependency enforcement

This phase comes first so every later phase can gate on the switch through `feature_enabled()`.

**Files.**
- `src/module_catalog.py`: a new `OutputModule("draw_forecast", "Draw Forecast", ...)` entry
  with these fields:
  - `optional=True, csv_row=False, default_on=True, dashboard_step="draw_forecast"`
  - `requires_outputs=("reserve_requirements",)`, the hard dependency
  - `degrades_without=(...)`, one `_soft(...)` per soft row that Phase 0 confirms
    (`account_import` and `qcd_giving` only: Phase 0 found `asset_allocation` is a core module and the harvesting toggles gate only sheets, see design §5.1), each
    with its "what is lost" text from design §13.1
  - `requires_inputs=(_in("holdings", "lots", "basis"), _in("pricing"), _in("assets", "cash"), _in("household", "dob"))`, plus `_in("planning_levers", "targets")`
  - `engine_participation=False`, because it changes no projected number
- Resolver fix (Phase 0 finding): `PREREQ_SWITCH_KEYS` in `src/module_catalog.py`, so sheetless modules take part in prerequisite auto-selection and `module_status`.
- Any frontend or backend gate lists that enumerate modules. Find them with
  `grep -rn "reserve_requirements" src frontend/js`.
- Tests: `tests/test_draw_forecast_dependencies_functional.py` (design §13.4):
  - With Draw Forecast on, Reserve Requirements is auto-enabled and the status shows
    `required_by`.
  - With Draw Forecast off, Reserve Requirements follows its own switch.
  - `soft_dependents()` names Draw Forecast for each soft row.
  - `FORCE_DISABLE` of `draw_forecast` wins.

**Steps.**
1. Write the dependency tests first. They fail because there is no key yet.
2. Add the catalog entry.
3. Run the existing catalog suites, which carry the validate() and toggle-row rules:
   `pytest tests -k "module_catalog or module_toggle or optional_module" -v -rfE` (log to the
   scratchpad).
4. Check whether the reverse soft-dependency warning already renders on the other switches from
   the catalog. If it is data-driven, there is nothing to add. If not, record that for Phase 5.

**Done when.** The dependency tests pass, the catalog and toggle suites are green, and
`fast_gates` passes. A default plan with the new key still produces the same goldens: the
feature adds no sheet, and `reserve_requirements` was already on.

- Model: Sonnet, high effort. The catalog's precedence ladder is subtle.
- Usage: **light to moderate**. The catalog file is large but read only by section.
- ⚠ Watch: `default_on=True` with a `dashboard_step` adds a nav step to every plan. That
  changes the `wi015-navigation-baseline` e2e recording. Re-record it in Phase 5, when the step
  exists, not here.

---

## Phase 2: Engine records lot sales

**Files.**
- `src/core.py`: the `EvLotSale` namedtuple, added to `__all__`;
  `LotEngine.gain_on_withdrawal_detail`. `gain_on_withdrawal` wraps it, with its return value
  unchanged.
- `src/engine_kernels.py`: re-export `EvLotSale`, as it does `EvWithdraw`.
- `src/projection_stages/withdrawal_cascade_investment_tax.py`: emit from
  `_realize_taxable_gain`, `_apply_tax_loss_harvesting` and `_apply_gain_harvesting` when
  `c.get('_record_lot_sales')`.
- `src/report_compute.py`: set `_record_lot_sales = feature_enabled(c, 'draw_forecast')` on the
  baseline build config only.
- Tests:
  - `tests/test_lot_engine_detail_unit.py`: the detail and wrapper results agree; HIFO with
    long-term first; preview calls do not mutate.
  - `tests/test_lot_sale_events_functional.py`: event sums equal the taxable lot draw for each
    account and year; no events without the flag or with the switch off; the TLH and
    gain-harvest reasons are present.

**Steps (TDD).**
1. Write the wrapper-equality test first, then add `gain_on_withdrawal_detail`.
2. Write the event-sum test on the frozen sample plan (`tests/fixtures/csv_exchange/sample_plan_frozen/`),
   then add the emits.
3. Run the fast tier. Then run `pytest tests/test_phase_golden_equality_regression.py -v -rfE`
   **once, in the background**, with the log in the scratchpad, as CLAUDE.md requires. It must
   pass with **no** re-record. If it drifts, the change leaked into the rows. Fix the change;
   never re-record.

**Done when.** The goldens are equal, the new tests pass and `fast_gates` is green.

- Model: Opus, high effort. The engine's fixed-point passes make it easy to emit twice.
- Usage: **moderate**. The edits are small, but there is one slow golden run of several minutes,
  plus reading the cascade module.
- ⚠ Expensive: the phase golden test is slow. Run it once at the end, not in a fix loop. Use the
  fast unit and functional tests to iterate.

---

## Phase 3: Pure forecast core

Three new modules, all pure, with no store or clock access.

### 3a: `src/draw_asset_selection.py` (start here: small and independent)
- `split_taxable_lots(lot_events, scheduled_draws) -> per-draw lot list`. It keeps HIFO order
  and applies the short-to-long-term defer.
- `select_rebalancing_sales(holdings_by_class, targets, amount) -> list[(class, symbol, amount)]`
  (design §7.2). When `targets` is `None` (Asset Allocation off, a soft dependency), it splits
  in proportion to holdings.
- `scale_holdings(holdings, balance_ratio)` for later years.
- Tests, `tests/test_draw_asset_selection_unit.py`:
  - cash first
  - greedy overweight fill
  - ties
  - an amount larger than the account
  - no lot data (the coverage fallback)
  - no targets (the pro-rata fallback)

### 3b: `src/draw_timing.py`
- `monthly_need(row, next_row, plan_facts, months) -> list[float]`, scaled so each year's
  months add up to that row's gap (design §6.1). It takes the next year's row so the window can
  cross into a third calendar year, and so the look-ahead can read past the window.
- `simulate_floor_trigger(needs, cash_start, floor, cover_months) -> list[DrawTrigger]`. It
  draws when `cash < floor`, or when `cash − need[m] − need[m+1] < floor`. The size covers
  `cover_months` and is rounded up to $500 (design §6.2).
- `schedule_year(triggers, account_budgets, rules_ctx) -> list[ScheduledDraw]`. It applies the
  §6.3 rules in a fixed order: QCD, RMD, then the cascade order, then 59½, short-to-long-term,
  December items and the Roth 5-year rule. A trigger with no budget left gets the flag "plan has
  no more draws budgeted this year".
- Tests, `tests/test_draw_timing_unit.py`:
  - one test per §6.3 rule
  - the trigger fires below the floor now
  - the trigger fires one month early on a large next-month need, for example an April
    estimated-tax payment
  - no trigger when neither condition holds
  - a 24-month window from December crossing three calendar years
  - window settings of 6 and 36 months
  - the month-sum invariant
  - the first-RMD April 1 case
  - the 59½ boundary month

### 3c: `src/draw_forecast.py`
- `build_draw_forecast(rows, lot_events, holdings, targets, cash, ytd, members, features, settings, as_of) -> dict`
  in the `draw_forecast_v1` shape (design §8.1), with notices, limitations and `readiness`.
  `features` is a plain dict of the soft-dependency switch states, passed in so the module stays
  pure.
- `readiness(...)`: blocking and degrading inputs, plus the soft features that are off (design
  §13.2).
- `assert_matches_engine(result, rows)`: the invariant, used by the tests and as a debug check.
- Tests:
  - `tests/test_draw_forecast_unit.py`: hand-built two-year rows; the readiness cases (no build,
    a build without lot events, low lot coverage, no cash balances, each soft feature off).
  - `tests/test_draw_forecast_invariant_functional.py`: the frozen sample and demo plans; the
    schedule equals `_account_withdrawals` within one cent for each year and account.

- Model: Opus, high effort. The timing rules interact, and the invariant needs careful design.
- Usage: **heavy**. This is the most logic and the most red/green cycles.
- ⚠ Expensive: test-fix loops on the timing rules. To scope it down:
  - Land 3a first.
  - Then build 3b one rule at a time, running only that module's unit file while iterating
    (`pytest tests/test_draw_timing_unit.py -v -rfE`).
  - Run the functional invariant test only at the end.
  - If the phase passes 1.5× its rating, split 3b into its own PR.

---

## Phase 4: Service and route

**Files.**
- `src/server_services/draw_forecast_service.py`. It loads:
  - the newest result snapshot (`local_store.latest_result_snapshot`) and its event log
  - `holdings_lots` and `target_allocation`
  - Checking & Savings balances and the Reserve Requirements floor
  - the cash ledger year to date (`cash_view.withdrawals_by_status`)
  - the members, the settings and the switch states through `feature_enabled()`

  All plan reads go through `active_plan_data()` and the store layer
  (`test_no_data_file_io_enforcing`).
- `src/server/draw_forecast_routes.py`: `GET /api/draw-forecast`, `writes=READ`,
  `remote=REMOTE_OK`. When the switch is off it returns `{"enabled": false, ...}` with the
  enable click path from the catalog's `gate_enable_label`.
- `src/server/__init__.py` import (the import order is the dispatch order), and
  `retirement_planner.spec` hiddenimports.
- Settings rows `draw_forecast_window_months` (6 to 36, default 24) and
  `draw_forecast_cover_months` (1 to 12, default 3), in the existing plan-settings section,
  with field help. Range checks go in validation.
- Regenerate `python tools/generate_route_manifest.py`, `python tools/generate_api_routes.py`
  and `python tools/generate_system_diagram.py`. Commit the outputs in the same PR.
- Tests, `tests/test_draw_forecast_route_contract.py`:
  - the response shape
  - the no-build response
  - the switch-off response
  - query overrides, including values out of range
  - the remote declaration

- Model: Sonnet, medium effort.
- Usage: **moderate**. Mostly wiring, with several generators and CI gates.
- Watch: the route-manifest, diagram-freshness and docs-impact gates, and the field-help
  ratchet for the two new settings. Run `fast_gates.py` before pushing, not after a CI failure.

---

## Phase 5: Planner page

**Files.**
- `frontend/js/dashboard_decomp_draw_forecast.js`. It renders:
  - the readiness strip
  - the three sections (design §8.2)
  - the CSV export
  - the window and cover-month controls
- `frontend/js/dashboard.js`: one `STEPS` entry, id `draw_forecast`, in the **Analyze** group,
  kept contiguous with that group. Find the group with Grep; never read the file linearly.
  `visibleSteps()` hides it through the catalog's `dashboard_step`, with no hand-written `if`.
- The Plan Features switch row comes from the catalog. Check that the "Required by Draw
  Forecast" note shows on Reserve Requirements and the soft warnings show on the other switches.
  If Phase 1 found the warnings are not data-driven, add them here.
- `tests/e2e/draw-forecast.spec.js`: a Playwright smoke test:
  - The page renders against a built sample plan.
  - Turning the switch off hides the step.
  - Reserve Requirements cannot be left off while Draw Forecast is on.
- Re-record `tests/e2e/wi015-navigation-baseline` (`WI015_RECORD=1`). The step is on by
  default, so the baseline changes.

- Model: Sonnet, high effort.
- Usage: **moderate to heavy**.
- ⚠ Expensive: `test_frontend_size_ratchet` sets a total line ceiling, and `frontend/js` is about
  40,000 lines now. The new page needs an equal number of lines removed or extracted elsewhere
  **in the same PR**. Never raise the ceiling.
  - Budget the page at 250 lines or fewer.
  - Find the offset **before** writing it, for example a duplicated table helper that can be
    shared.
  - Also watch the design-token ceiling (no new hex colors or inline `style=`) and the 11 px
    minimum text size.
- Playwright: run the single spec, not the full e2e suite.

---

## Phase 6: Financial Insights "Next draw" card

**Files.**
- `financial_trends_reporter/next_draw.py`. It reads the planner's newest build and plan config
  the way `projections.py` does, checks `feature_enabled(c, 'draw_forecast')` and `readiness`,
  calls `draw_forecast.build_draw_forecast` with the snapshot's live prices, and returns the next
  two draws.
- The Current Snapshot view's server payload and its front end: the card, the "plan built
  <date>; numbers may be stale" line, and a link to the Planner page (design §14).
- The design-token and copy rules apply to the Insights pages too. Check whether the Insights
  front end is inside the `frontend/js` size ratchet; if it is, it needs its own offset.
- Tests:
  - `tests/test_insights_next_draw_functional.py`: hidden when the switch is off; hidden when
    not ready; the stale-build line; the share estimate at live prices.
  - An Insights Playwright smoke test, if that app has e2e coverage.

- Model: Sonnet, medium effort.
- Usage: **moderate**. A separate app with its own routes and listeners. Read only the Current
  Snapshot path.
- Watch: Insights runs remote (port 5058 behind the Funnel). The card adds data to an existing
  payload, not a new route. If a new route turns out to be needed, it needs an explicit remote
  decision.

---

## Phase 7: Documentation

- `DESIGN.md`:
  - Part B, new §4.20 "Portfolio Draw Forecast", including its dependencies
  - Part B §4.10, the Insights card
  - Part C, the contract for `/api/draw-forecast`
  - Part A §6.6, one line on `EvLotSale` as shared selection
  - Bump `Last verified`.
- `FINANCIAL_METHODS.md`: a section on the floor and look-ahead trigger, the timing rules (§6.3)
  and the rebalancing rule (§7.2), with the limitations.
- `src/glossary.py`: a "Draw forecast" entry.
- Regenerate `FEATURE_CATALOG.md`, `API_ROUTES.md` and `DOCUMENTATION_INDEX.md`.
- Move this plan and its design to `documentation/archive/superpowers/plans/` with
  `Status: implemented`. The freshness test fails if `future/` holds implemented work.

- Model: Sonnet, low effort.
- Usage: **light**. Docs only, so CI is not waited on (CLAUDE.md docs-only rule), unless this
  ships in the same PR as code.
- Watch: the copy lint (reading grade 8 or lower, no snake_case in help text) and the UI
  vocabulary lint.

---

## Phase 8 (optional, later)

- A workbook sheet, "Draw Forecast", built from the same service result. It would need a
  `sheet=` on the catalog entry and a golden re-record for the sheet list.
- **Lot growth index (limitation L1).** A per-symbol or per-class growth factor in `LotEngine`,
  so later-year lot gains are real. This changes engine output: run
  `tools/regen_golden_master.py measure` and hand-verify a delta before recording. It is its
  own PR and needs its own design.

## Risks

| Risk | Mitigation |
| --- | --- |
| An emit inside the fixed-point loop records a sale twice | Emit only on `mutate=True`; event-sum test against the lot-engine draw |
| The event log feeds a golden or a required sheet | Phase 0 item 2; filter `EvLotSale` out of that consumer if found |
| A hard dependency auto-enables a feature the household turned off on purpose | Only Reserve Requirements is hard; its switch says "Required by Draw Forecast"; turning Draw Forecast off releases it |
| A soft feature is off and the page looks wrong instead of thinner | The readiness strip names each off feature and what it costs; unit tests for each |
| Timing rules conflict, for example 59½ versus the cash floor | A fixed rule order and a flag, never a silent move across accounts or years; the invariant test |
| A default-on nav step moves the nav baseline and its e2e | Re-record in Phase 5, in the same PR as the step |
| The page breaks the frontend size ratchet | Find the offset before writing; 250-line budget |
| The Insights card shows numbers from a stale build | The "plan built <date>" line; hidden when not ready |
| The household reads it as advice | The limitations block and "not advice" wording on the page and the card |
