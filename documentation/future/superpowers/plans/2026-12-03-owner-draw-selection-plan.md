# Owner Draw Selection Implementation Plan

Status: approved 2026-12-03; Phases 0 to 3 merged to main (PRs #568, #569, #571, #572); Phase 5 will not be built; Phase 4 awaiting a later owner decision (design section 12)

Last verified: 2026-12-03

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `account_draw_priority` change draws, then let the plan choose which member's account of a tax type is drawn.

**Architecture:** One tiered splitter in the kernels, fed by a `rank` mapping built in a new policy module. A user priority fixes a tax type; otherwise a named policy, optionally selected by a small sweep scored with the Roth optimizer's criteria.

**Tech Stack:** Python engine (`src/`), pytest, existing plan-data and module-catalog machinery, vanilla JS planner page.

**Spec:** `documentation/future/superpowers/plans/2026-12-03-owner-draw-selection-design.md`

## Global Constraints

- No priority and mode `pro_rata`: output byte-identical to `main`. Never re-pin a golden master to make a phase pass.
- The policy changes only the split between accounts of one tax type, never the amount sized.
- RMD amounts stay per member.
- `account_draw_priority` beats any policy for its tax type.
- New module `owner_draw_selection`: optional, default off.
- `optimize` mode adds at most 60 s to a sample-plan build.
- Run pytest with `-v -rfE`, redirected to a scratchpad log; run `python tools/fast_gates.py` before pushing.

## Review Focus

- A priority naming an unknown or closed account: ignored, other ranks still apply (Task 1.1).
- The top tier cannot cover the draw: the rest spills to the next tier and the total equals the proportional total (Task 1.1).
- Saved Account Order rows in an existing plan: a build notice says draws now follow them (Task 1.3).
- Single-member household in `optimize`: skips with a notice, no error (Task 2.2).
- Taxable draw with tax top-ups: every pass uses the same rank, and the cash bridge reconciles (Task 2.1).

## Usage overview

Estimates are relative, not measured. **Check `/usage` at the end of each phase** against the rating. If a phase passes about 1.5 times its rating, stop and rescope. Start each phase in a fresh session with only the spec, this plan and the named files.

| Phase | What | Model / effort | Usage (5-hour Pro session) | Main token drivers |
| --- | --- | --- | --- | --- |
| 0 | Owner answers; two confirmations | Sonnet / low | Light | a few greps |
| 1 | Priority fix | Sonnet / medium | Moderate | `engine_kernels.py` sections, golden runs |
| 2 | Policies and `rules` mode | Sonnet / high | Moderate to heavy | cascade call sites, parser, catalog, golden runs |
| 3 | `optimize` selection | Opus / high | **Heavy** (flagged) | `planning_engines.py` (about 3,000 lines), repeated slow sweep runs |
| 4 | Conversion source owner (optional) | Opus / medium | Moderate | conversion kernel and guardrail tests |
| 5 | Page, workbook block, documents | Sonnet / medium | Moderate to **heavy** if browser tests loop | large frontend files, size ratchet, navigation baseline |

**Scoping down the expensive steps**

- Phase 3: never print a whole candidate table or projection row; write sweep output to a scratchpad file and read the tail. Unit-test the selector with a fake `evaluate` function, and run the real sweep in one test marked `slow`, in the background. Read `planning_engines.py` only at `_roth_strategy_metrics`, `optimize_roth_conversion_strategy` and `engine_sections/roth_conversion.py::_roth_candidate_sweep`.
- Golden runs (Phases 1 to 4): run the frozen gate while iterating; run the phase golden test once at the end, in the background.
- Phase 5: Grep for the function, Read with offset and limit; add the control in `dashboard_decomp_misc.js`, not `dashboard.js`.

---

## Phase 0: Decisions and confirmations

### Task 0.1: Record owner answers and confirm two facts

**Files:** Modify: the design document (section 12 becomes a decisions section; status `approved`).

- [ ] **Step 1:** Record the answers to Q1 to Q11. If Q10 says stop after the fix, mark Phases 3 and 4 deferred.
- [ ] **Step 2:** Confirm whether turning `market_luck_stress_test` off suppresses the Roth sweep's `monte_carlo` calls. Record the answer in design section 9.
- [ ] **Step 3:** Confirm where the build runs the Roth optimizer (Grep `optimize_roth_conversion_strategy` under `src/`) and record the file for Task 3.2.
- [ ] **Step 4:** Commit.

## Phase 1: Make `account_draw_priority` change draws

### Task 1.1: Tiered splitter and rank from priority

**Files:** Modify: `src/engine_kernels.py` (next to `_draw_pro_rata_accounts`). Create: `src/owner_draw_policy.py`. Test: `tests/test_owner_draw_priority_unit.py`.

**Interfaces (produces):**
- `draw_across_accounts(bal, ids, amount: float, rank: Mapping[str, int] | None = None) -> Dict[str, float]` in `engine_kernels`.
- `priority_rank(c: Mapping, tax_type: str) -> dict[str, int]` in `owner_draw_policy`: only ids of that tax type that have a priority; `{}` otherwise.

- [ ] **Step 1: Failing tests.** With balances `a=100, b=200, c=300`:
  - `test_empty_rank_equals_pro_rata`: `draw_across_accounts(bal, ids, 60, {})` equals `{'a': 10, 'b': 20, 'c': 30}`.
  - `test_lowest_tier_drains_first_then_spills`: rank `{'c': 1}`, amount 360, equals `{'c': 300, 'a': 20, 'b': 40}`.
  - `test_equal_ranks_share_pro_rata`: rank `{'a': 1, 'b': 1}`, amount 30, equals `{'a': 10, 'b': 20}`.
  - `test_unknown_id_in_rank_is_ignored`: rank `{'zz': 1}` equals the empty-rank result.
- [ ] **Step 2:** Run, expect failure on import.
- [ ] **Step 3:** Implement. An empty effective rank must call `_draw_pro_rata_accounts` and return its result.
- [ ] **Step 4:** Run, expect 4 passed. Commit.

### Task 1.2: Wire the kernels and call sites

**Files:** Modify: `src/engine_kernels.py` (`withdraw_pretax_elective`, `withdraw_taxable_trust`, `withdraw_roth`, `withdraw_hsa_gap`, `fund_contingent_liability_from_hsa`, `withdraw_hsa_window` spend-as-needed branch, `donate_taxable_in_kind` no-lots branch, `apply_roth_conversion` if Q3 is yes). Test: `tests/test_owner_draw_priority_functional.py`.

**Interfaces:** each listed kernel computes `priority_rank(c, <tax type>)` and gains `rank: Mapping[str, int] | None = None`; a non-empty user priority wins over the passed `rank`.

- [ ] **Step 1: Failing tests**, one per kernel, on the two-member, two-accounts-per-type registry: with priority `{'W_<type>2': 1}` and a 50,000 draw, `by_account == {'W_<type>2': 50000}`. For `apply_rmds`: identical with and without priority.
- [ ] **Step 2:** Run, expect the kernel tests to fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the new tests, the frozen golden gate (`tests/test_frozen_sample_plan_golden_master_regression.py`) and, in the background, `tests/test_phase_golden_equality_regression.py`. All pass with no re-pin. Commit.

### Task 1.3: Destinations, editor default, notice

**Files:** Modify: `src/core.py` (`accounts`, and `draw_order` removed if still unused), `src/server_services/strategy_asset_service.py`, `frontend/js/dashboard_decomp_misc.js`, `frontend/js/help_registry.js`, the build notice site, `documentation/DESIGN.md` and a release note. Tests: extend `tests/test_owner_draw_priority_functional.py` and `tests/test_plan_rows_strategy_policy_functional.py`.

Skip the destination part if Q2 is no.

- [ ] **Step 1: Failing tests.** `core.first_taxable` returns the same id with and without a priority. The account-order payload returns an empty `priority` for accounts with no saved row. Saving an empty list removes all Account Order rows. A plan with saved rows produces a notice containing "Withdrawal order".
- [ ] **Step 2:** Run, expect failure.
- [ ] **Step 3:** Implement; "Reset to default order" posts an empty list. Update help text to describe tiers.
- [ ] **Step 4:** Run tests, front-end tests for the page, `python tools/fast_gates.py`. Commit and open the pull request for Phase 1.

## Phase 2: Policies and `rules` mode

### Task 2.1: Named policies and the once-a-year rank

**Files:** Modify: `src/owner_draw_policy.py`, `src/projection_stages/withdrawal_cascade_ira_true_up.py` (three pre-tax calls), `withdrawal_cascade_taxable_trust.py`, `withdrawal_cascade_investment_tax.py` (top-up call). Tests: `tests/test_owner_draw_policy_unit.py`, `tests/test_owner_draw_policy_functional.py`.

**Interfaces (produces):**
- `POLICIES: dict[str, tuple[str, ...]]` = `{'pre_tax': ('pro_rata','member_1_first','member_2_first','rmd_pressure'), 'taxable': ('pro_rata','member_1_first','member_2_first','low_gain_first')}`.
- `draw_rank(c, tax_type: str, year: int, bal, *, h_age, w_age, h_alive: bool, w_alive: bool, basis_free: Mapping[str, float] | None = None, amount: float = 0.0) -> dict[str, int]`: reads `c['owner_draw_policy'][tax_type]`; returns `priority_rank` when that is non-empty; `{}` for `pro_rata`, a single member, or the switch off.

- [ ] **Step 1: Failing tests.** `member_2_first` ranks owner 1 ids 1 and owner 0 ids 2. `rmd_pressure` puts a 57-year-old member with no exception last and otherwise the earlier RMD start year first. `low_gain_first` with account gain fractions 0.6 and 0.1 ranks the 0.1 account first and does not change any lot. Switch off returns `{}`. Functional: with member 2 aged 57, `member_1_first` gives lower early-distribution tax than `pro_rata`; in a year with a tax top-up, taxable draws all come from tier 1 while it lasts and the row's cash bridge reconciles as in the baseline.
- [ ] **Step 2:** Run, expect failure.
- [ ] **Step 3:** Implement. Compute the taxable rank once before the first taxable draw and keep it for the year; store non-empty ranks in `row['_owner_draw_rank']`. A policy that draws an under-59½ member first appends a build notice.
- [ ] **Step 4:** Run new tests plus both golden tests. Commit.

### Task 2.2: Lever, module switch, dependencies

**Files:** Modify: `src/module_catalog.py`, `src/parsing/withdrawal_order.py`, `reference_src/` schema, field tiers and field help (then rebuild the reference database), the module toggle call-site enforcement test. Test: `tests/test_owner_draw_policy_dependencies_functional.py`.

**Interfaces (produces):** `c['owner_draw_mode']` in `{'pro_rata','rules','optimize'}` (default `pro_rata`); `c['owner_draw_policy']` = `{'pre_tax': str, 'taxable': str}`. Plan rows: `[Withdrawal Policy][Owner Selection][mode|pre_tax_policy|taxable_policy]`. Catalog entry per design section 9, key `owner_draw_selection`.

- [ ] **Step 1: Failing tests.** Switch off with rows set: projection equals baseline. Unknown mode or policy raises a parse warning and falls back to `pro_rata`. Single member: notice, no change. No lots: `low_gain_first` falls back to `pro_rata` with a notice.
- [ ] **Step 2:** Run, expect failure.
- [ ] **Step 3:** Implement; regenerate the feature catalog and other generated documents.
- [ ] **Step 4:** Run tests and fast gates. Commit and open the pull request for Phase 2.

## Phase 3: `optimize` selection (heavy)

### Task 3.1: The selector, tested with a fake evaluator

**Files:** Create: `src/owner_draw_optimizer.py`. Test: `tests/test_owner_draw_optimizer_unit.py`.

**Interfaces (produces):** `select_owner_policies(c, evaluate: Callable[[dict, str], dict], available: Mapping[str, Sequence[str]]) -> dict` where `evaluate(overrides, variant)` returns `score`, `after_tax_terminal_nw`, `lifetime_tax`, `roth_wd_while_nonroth`; `variant` is `'neutral'` or `'swapped_deaths'`. Returns `{'policy': {...}, 'candidates': [...], 'rejected': {label: reason}}`. Constants: `LEAKAGE_ALLOWANCE = 1000.0`, `MIN_GAIN = 5000.0` (or the Q6 and Q8 answers).

- [ ] **Step 1: Failing tests** with canned results: ranks on `score + 10 * roth_wd_while_nonroth`; rejects a candidate that raises leakage by 1,001; keeps `pro_rata` on a gain of 4,999 or on lower net worth; rejects a winner that loses under swapped deaths; searches taxable with the pre-tax winner held; skips a tax type fixed by user priority.
- [ ] **Step 2:** Run, expect failure.
- [ ] **Step 3:** Implement (design 5.2, steps 1, 2, 4, 5).
- [ ] **Step 4:** Run, expect pass. Commit.

### Task 3.2: Real evaluation, feasibility gate, Roth re-check

**Files:** Modify: `src/planning_engines.py` (new `optimize_owner_draw_policy(c) -> dict` after the Roth optimizer), the build call site from Task 0.1. Test: `tests/test_owner_draw_optimizer_functional.py` (one test marked `slow`).

**Interfaces:** consumes `select_owner_policies`; sets `c['owner_draw_policy']` and `c['owner_draw_optimization']`.

- [ ] **Step 1: Failing tests.** Return-neutral variant gives equal returns within each tax type. On the frozen plan: mode `pro_rata` leaves the result unchanged; mode `optimize` records candidates and never lowers after-tax terminal net worth under neutral returns; Monte Carlo runs at most twice for owner selection; added time under 60 s.
- [ ] **Step 2:** Run in the background, expect failure.
- [ ] **Step 3:** Implement design 5.2 steps 3, 6 and 7. Monte Carlo sweeps and scenario runs must not re-enter the selector.
- [ ] **Step 4:** Run tests and both golden tests. Commit and open the pull request for Phase 3.

## Phase 4 (optional, awaiting a later owner decision): Conversion source owner

### Task 4.1: Make the conversion order a policy

**Files:** Modify: `src/engine_kernels.py` (`_conversion_order`, `apply_roth_conversion`), `src/owner_draw_policy.py`, `src/owner_draw_optimizer.py`. Test: `tests/test_owner_draw_conversion_source_unit.py`.

**Interfaces:** `c['owner_draw_policy']['conversion_source']` in `{'member_2_first' (default), 'member_1_first', 'rmd_pressure'}`.

- [ ] **Step 1: Failing tests.** Default converts from member 2 first; `member_1_first` converts from member 1; a forced source is honored over any policy; each conversion lands in the same owner's Roth.
- [ ] **Steps 2 to 4:** fail, implement, pass with golden tests, commit.

## Phase 5 (will not be built): Page, workbook block, documents

Declined by the owner on 2026-12-03 (design section 12, item 10). Do not execute the task below; it is kept as the record of what was proposed.

### Task 5.1: Show and set the choice

**Files:** Modify: `frontend/js/dashboard_decomp_misc.js`, `frontend/js/help_registry.js`, the Retirement Strategy sheet builder under `src/reporting/`, `src/draw_forecast.py` (policy name in the reason), `documentation/DESIGN.md`, `documentation/reference/GOLDEN_MASTER_CHANGELOG.md` only if a pin moved. Tests: a front-end unit test and a workbook content test.

- [ ] **Step 1: Failing tests.** The page shows mode and per-type policy and disables a type fixed by user priority. The sheet block lists mode, chosen policies, candidates and rejection reasons, and is absent when off.
- [ ] **Steps 2 to 4:** fail, implement, pass; check the page once in the browser; run fast gates; commit and open the pull request.
- [ ] **Step 5:** Move this plan and its design to the archive once all kept phases are merged.
