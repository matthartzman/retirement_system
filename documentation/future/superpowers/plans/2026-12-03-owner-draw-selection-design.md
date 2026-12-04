# Owner Draw Selection — Design

Status: approved 2026-12-03 (owner decisions in section 12; Phases 0 to 3 merged to main in PRs #568, #569, #571 and #572, measured value in section 7.1; Phase 5 will not be built; Phase 4 awaits a later owner decision. Companion plan: `2026-12-03-owner-draw-selection-plan.md`)

Last verified: 2026-12-03

## 1. Problem

When the withdrawal cascade needs dollars of one tax type (pre-tax, taxable, Roth, HSA), it
splits the draw across every account of that type **in proportion to balance**, across both
household members (`_draw_pro_rata_accounts` and `_owner_tax_ids_pro_rata_order` in
`src/engine_kernels.py`). The split ignores who owns the account, although owners differ in
age, RMD start, early-distribution exposure, and the basis in their taxable accounts.

The request: choose **which member's account** of a given tax type is drawn, based on the sales
needed to meet the optimization criteria the Roth optimizer uses.

A related setting, `account_draw_priority` (#276), was expected to control this already. It does
not (section 2).

## 2. Finding: `account_draw_priority` does not change any draw

Confirmed by running on 2026-12-03 against `origin/main` at `f9f04660`.

### 2.1 Elective draws ignore it

Synthetic registry (two members, two accounts per member per tax type), priority set to draw
member 2's second account first. Every result was identical with and without the priority:

| Path | Function | Honors priority |
| --- | --- | --- |
| Pre-tax elective draw (all three passes) | `withdraw_pretax_elective` | No |
| Taxable draw (first pass and tax top-ups) | `withdraw_taxable_trust` | No |
| Roth draw | `withdraw_roth` | No |
| HSA gap fill | `withdraw_hsa_gap` | No |
| HSA long-term care and wellness shock | `fund_contingent_liability_from_hsa` | No |
| HSA scheduled draw (`spend_as_needed`, `annual_pct`) | `withdraw_hsa_window` | No (`smooth_window` and `optimize` use the same split; read, not run) |
| In-kind donor-advised fund gift, no lots | `donate_taxable_in_kind` | No (with lots it ranks by long-term gain; read, not run) |
| RMDs | `compute_rmds`, `apply_rmds` | No |
| Roth conversion source, automatic and forced without a source | `apply_roth_conversion` | No (fixed order: member 2, then member 1) |

Cause: these paths read `account_registry`, `owner_account_ids` or `c['taxable_ids']` and the
other id lists, which are built with `ids_by_tax`. None of them calls `core.accounts()`, the only
function that applies the priority. Even if the id list were re-sorted, a pro-rata split does not
depend on list order. `core.draw_order()` has no caller.

### 2.2 What it changes instead: where money is deposited

`core.accounts()` is reached through `first_account`, `first_taxable`, `first_hsa` and
`first_pretax`, which choose **destinations**:

| Destination | Site |
| --- | --- |
| Year-end surplus sweep | `projection_stages/withdrawal_cascade_final_draws.py` |
| Other-asset (start-up equity) sale proceeds | `projection_stages/appreciation_divorce_qlac.py` |
| Home sale proceeds when no sale account is set | `projection_stages/home_sale.py` |
| Rental proceeds | `projection_stages/rental_property.py` |
| Equity-compensation tax true-up | `projection_stages/amt_equity_comp_true_up.py` |
| Working-balance transfer | `projection_stages/working_balance_transfer.py` |
| Life-insurance proceeds and estate account fallback | `projection_stages/life_insurance_proceeds.py`, `projection_stages/deaths_and_spousal_rollover.py` |
| HSA contributions | `projection_stages/income.py` |
| 401(k) contributions, and 401(k) rollover source and destination | `projection_stages/income.py` |

`reporting/sheets_stress.py` calls `accounts()` only to sum balances, so order has no effect.

### 2.3 Whole-plan run (frozen sample plan)

| Override | Terminal net worth | Lifetime tax |
| --- | --- | --- |
| none | 4,189,206.24 | 830,452.61 |
| `Member_2_Trust = 1` | 4,201,572.34 | 828,933.62 |
| one pre-tax account `= 1`, or one Roth account `= 1` | unchanged | unchanged |

The taxable override moves the 2030 start-up equity sale (54,780) from `Member_1_Trust` to
`Member_2_Trust`. Later draws differ only because the balances differ. Control run: with the same
override but `first_taxable` made to ignore it, **no year differs** from the default. The same
result was reached when the priority was supplied as a plan row and read by the parser.

### 2.4 Why users believe it works

- The Withdrawal order editor says "Account (drawn top to bottom)", and its help text says
  accounts nearer the top are drawn first within their account type.
- The comment in `server_services/strategy_asset_service.py` says the same.
- Tests cover parsing and plan rows only. No test checks that a draw changes.
- The editor shows ids in alphabetical order as the "default", while the registry is sorted by
  owner, tax type, id. Saving stores a priority for **every** account, so saving the default order
  can change which account receives deposits.

### 2.5 Proposed fix

1. **Draws honor the priority, as tiers.** A new kernel draws tiers in ascending priority and
   splits pro-rata inside a tier; accounts with no priority form the last tier. With no priority
   there is one tier, and the existing pro-rata function is called unchanged, so output is
   byte-identical. It applies to the pre-tax, taxable, Roth, HSA gap, HSA contingent, HSA
   `spend_as_needed` and no-lots in-kind gift paths.
2. **Not applied to:** RMD amounts per member (statutory), scheduled HSA modes (the schedule is
   the user's statement), forced conversions with a named source, the in-kind gift with lots.
3. **Destinations stop reading the draw priority.** `first_account` keeps registry order. A draw
   order should not silently redirect contributions or sale proceeds. (Owner question Q2.)
4. **Automatic Roth conversions** use the priority among the pre-tax accounts, falling back to
   today's member order. (Q3.)
5. **Editor:** the default order must mean "no priority" (proportional split). Store rows only
   after the user sets an order, make "Reset to default order" delete them, and say that accounts
   given the same rank share the draw. (Q1.)
6. **This changes numbers for any plan with saved Account Order rows.** Release note and a
   one-time build notice.

## 3. Feasibility of choosing the owner

Feasible with a small engine seam: each elective kernel already receives a gross dollar amount
and only then splits it. Replacing the split does not change how the amount is sized, apart from
the follow-on effects in section 6. Whether it is **worth it** is less clear.

### 3.1 Measured value on the sample plan

Experiment: force one member's accounts of one tax type to be drawn first (monkeypatched
splitter, differences against pro-rata).

| Scenario | Tax type, drawn first | Roth objective score | After-tax terminal net worth | Lifetime tax | Lifetime RMD |
| --- | --- | --- | --- | --- | --- |
| As stored (born 1962 / 1961) | pre-tax, member 1 | -60,643 | -7,679 | -633 | +13,652 |
| | pre-tax, member 2 | +47,164 | +5,978 | +523 | -8,379 |
| | taxable, member 1 | +90,521 | +11,574 | -310 | +179 |
| | taxable, member 2 | -97,875 | -12,515 | +2,408 | -121 |
| | Roth, member 1 | **-3,828,371** | -335 | +1,103 | 0 |
| | Roth, member 2 | +7 | +11 | 0 | 0 |
| Member 2 born 1972 | pre-tax, member 1 | -75,427 | -9,115 | -547 | -133,213 |
| | pre-tax, member 2 | +41,820 | +5,069 | +1,365 | +55,624 |
| | taxable, member 1 | +82,159 | +10,070 | -518 | +97 |
| Born 1972, member 1 dies 2045 | pre-tax, member 1 | **+920,939** | -6,559 | +540 | -128,162 |

Reading:

- Real effects are small: about 0.1% to 0.3% of terminal net worth on this plan. A ten-year age
  gap moves lifetime RMDs a lot but terminal wealth little.
- **Per-account returns confound the result.** The sample plan gives each account its own return
  (`Member_1_Trust` 5.01%, `Member_2_Trust` 5.21%; pre-tax 4.14% to 4.98%). The winning choices
  are the ones that drain the lower-return account first. That is a statement about holdings, not
  about owners.
- **The Roth objective cannot rank these choices as it stands.** `_roth_strategy_metrics`
  subtracts `10 × roth_wd_while_nonroth`, and that counts a year's whole Roth draw when more than
  $1 of non-Roth money remains at year end. A change worth a few hundred dollars of wealth can
  move the score by millions. Section 5.2 handles this.

## 4. Where choice has real tax meaning

| Tax type | What differs between members | Expected value |
| --- | --- | --- |
| Taxable | basis and embedded gain per account (today's realized gain, NIIT, IRMAA two years later, 0% bracket room); basis step-up at the first death, driven by titling | Highest, when lots exist |
| Pre-tax | age under 59½ (10% additional tax, per owner, with rule-of-55 and other exceptions); RMD start and divisor, including the more-than-ten-years-younger sole-beneficiary table; QCD age and the QCD cap at own RMD | Medium with an age gap; high when one member is under 59½ |
| Roth | owner age and five-year clock | Near zero in this model |
| HSA | owner age 65 for the non-qualified penalty (today one scalar age for all HSAs) | Low |

State retirement exclusions are counted per qualifying person but applied to pooled
distributions, so the model cannot reward an owner choice there.

## 5. Design

### 5.1 Selection modes

New planning lever, Plan Data `[Withdrawal Policy][Owner Selection][mode]`:

| Mode | Behavior |
| --- | --- |
| `pro_rata` (default) | today |
| `rules` | the named per-type policy the user picks |
| `optimize` | the build scores the named policies and picks per tax type |

Policies (a policy turns a year's accounts into draw tiers, and amounts are never changed by it):

| Policy | Tax types | Order |
| --- | --- | --- |
| `pro_rata` | all | one tier |
| `member_1_first`, `member_2_first` | pre-tax, taxable | that member's accounts, then the other's |
| `rmd_pressure` | pre-tax | members under 59½ (no exception) last; then the member with the earlier RMD start year; then larger balance over divisor |
| `low_gain_first` | taxable | accounts ordered by taxable gain per dollar for this draw (lot preview without mutating; basis-free dollars count as zero gain). Needs lots |

Roth and HSA stay proportional in the first version (Q5). "Sales needed" enters twice: the
cascade fixes the dollars each type must raise that year, and `low_gain_first` ranks accounts by
the gain those sales would realize.

### 5.2 Choosing in `optimize` mode

After the Roth optimizer has selected its strategy:

1. **Coordinate descent, not a cross product.** Pre-tax policies first, then taxable with the
   pre-tax winner held. About 7 candidates.
2. **Same criteria, made usable.** Rank on the Roth objective with the leakage term added back
   (`score + 10 × roth_wd_while_nonroth`), and apply leakage as a constraint: a candidate may not
   raise it by more than $1,000. (Q6.)
3. **Return-neutral scoring.** Score candidates with returns equalized inside each tax type
   (balance-weighted), so a policy cannot win by draining the lower-return holdings. The reported
   projection uses the real returns. (Q7.)
4. **Death-order check.** Re-score the winner with the modeled first and second deaths swapped.
   Reject it if it is worse than pro-rata there. This limits reliance on knowing who dies first.
5. **Hurdle.** Keep `pro_rata` unless after-tax terminal net worth is not lower and the ranked
   score gains at least $5,000 present value. (Q8.)
6. **Feasibility gate.** Monte Carlo, the same 200 paths and seed as the Roth sweep, for the
   baseline and the final winner only.
7. **One re-check of Roth.** Re-score the top three Roth candidates under the chosen owner policy.
   If the Roth winner changes, take it and stop (no further loop).

### 5.3 Engine seam

- `draw_across_accounts(bal, ids, amount, rank)` in `src/engine_kernels.py`. Empty `rank` calls
  `_draw_pro_rata_accounts` directly.
- The elective kernels take a `rank` mapping (account id to tier). They do not read policy
  settings themselves.
- `src/owner_draw_policy.py` (new) turns priority plus policy plus year state into `rank`.
- **Precedence:** a user `account_draw_priority` on any account of a tax type fixes that whole
  type. The selector neither overrides nor searches it, and the report says so.

## 6. Interactions

- **RMDs.** Each member's RMD is computed from that member's balances and taken before elective
  draws. The choice never moves an RMD between members. It changes only later years' RMD bases.
  The split of one member's RMD across that member's accounts stays proportional (Q9).
- **QCDs.** Capped at the member's own RMD, so draining the QCD-using member's pre-tax balance
  lowers later QCD capacity. `rmd_pressure` does not model this; the sweep's score captures it.
- **Early distributions.** `early_distribution_tax` already works per owner, so the sweep prices
  it. Explicit policies that draw an under-59½ member first produce a build notice.
- **Bracket and IRMAA caps.** The pre-tax cap is a household AGI ceiling and does not depend on
  owner; this year's pre-tax tax is unchanged unless the early-distribution tax or a state rule
  differs. The Roth conversion's reserve for the pre-tax draw is also a household figure.
- **Taxable draws and the fixed-point loop.** Owner choice changes realized gain, so LTCG, NIIT,
  ACA and IRMAA two years later move, and the top-up passes change size. The rank is computed
  once per year, before the first taxable draw, and reused by every top-up, so the loop stays
  monotone. A tier running out spills into the next.
- **Liquidity reserve.** The floor applies to the tax-type total and is unchanged.
- **Roth conversions.** Source order is a second owner choice, fixed today (member 2 first). It
  is a later phase, because it changes destination Roth balances and conversion guardrails.
- **Survivor years.** The spousal rollover moves the decedent's accounts to the survivor, so for
  retirement accounts the choice matters mainly before the first death and in the death year.
  Taxable step-up follows titling (JTWROS half, community property full), and basis-free dollars
  are consumed first. An HSA with no survivor HSA stays as its own account.
- **Single-member household.** Every policy reduces to one owner. `optimize` skips and says so.
- **Monte Carlo.** Paths replay the baseline's bucket flows. Only pre-tax is split by owner;
  taxable, Roth and HSA owner differences are invisible except through totals, so the feasibility
  gate barely responds. Disclosed, not fixed here.
- **Withdrawal strategy comparison sheet.** A separate lower-fidelity model with pooled buckets;
  unaffected.
- **Draw Forecast.** It schedules the engine's `_account_withdrawals`, so it follows the new
  split without change. Its "why" text gains the policy name.

## 7. Performance

Measured on this machine, frozen sample plan: `project()` 0.24 s for 31 years; the Roth
optimizer 26 s with 4 candidates (about 6.5 s each, dominated by Monte Carlo and survivor runs).

| Approach | Projections | Estimated added build time | Verdict |
| --- | --- | --- | --- |
| Cross owner policies with every Roth candidate, full scoring | up to ~30 × 7 | many minutes | rejected |
| Per-year greedy search with re-projection | years × types × options, per pass | minutes, and path-dependent | rejected |
| Whole-horizon optimizer (linear program) | n/a | a second tax model | rejected |
| **Coordinate descent of 5.2** | about 7 candidates × 2 (return-neutral, swapped death) plus 2 Monte Carlo runs plus 3 Roth re-checks | about 25 to 35 s, only in `optimize` mode | chosen |

Budget: fail the phase if `optimize` adds more than 60 s on the sample plan. First cut if needed:
drop the Roth re-check, then Monte Carlo for the baseline (reuse the Roth sweep's).

### 7.1 Measured (Phase 3, 2026-12-03)

Frozen sample plan, `optimize` mode, this container: one `project()` 0.05 s; the selector 0.18 s
when it keeps `pro_rata` (7 neutral-return candidates plus baseline, no Monte Carlo) and about 5 s
when a winner goes through the two 200-path Monte Carlo runs. Far inside the 60 s budget; nothing
was cut.

Value of the selection on the frozen plan, returns equalized within each tax type (what `optimize`
scores), change against `pro_rata`:

| Candidate | Ranked gain | After-tax terminal net worth | Outcome |
| --- | --- | --- | --- |
| pre-tax `member_1_first` | -63 | -104 | lowers net worth |
| pre-tax `member_2_first`, `rmd_pressure` | +16 | +27 | below the $5,000 hurdle |
| taxable `member_1_first` | +1,038 | +1,812 | below the $5,000 hurdle |
| taxable `member_2_first` | -2,696 | -4,404 | Roth leakage +3,254 |
| taxable `low_gain_first` | -1,043 | -1,747 | Roth leakage +1,274 |

`optimize` keeps `pro_rata`: the measured value of the selection on this plan is **$0**. With
real per-account returns (for comparison only) taxable `member_1_first` would gain +6,620 ranked
and +11,574 net worth, so about 85% of the apparent gain is the return difference between the two
taxable accounts, as section 3.1 suspected.

## 8. Golden masters and output compatibility

- Default mode `pro_rata` and no priority: byte-identical. The frozen sample plan has no Account
  Order rows, so its pins do not move in the priority fix or in this feature.
- New row keys (`_owner_draw_rank`) exist only when a rank is non-empty.
- Plans with saved Account Order rows change after the priority fix (intended). Synthetic cases
  need one two-account-per-type scenario so the new behavior is pinned by its own test, not by
  editing existing pins.
- Every engine phase runs the frozen gate and `tests/test_phase_golden_equality_regression.py`
  locally, because PR CI runs the latter only for engine paths.

## 9. Dependencies on other features

New catalog module `owner_draw_selection` (optional, default off, `engine_participation=True`).

| Dependency | Kind | Enforcement |
| --- | --- | --- |
| Two household members, birth dates | required input | `requires_inputs` (`household`, `dob`); single member: selector skips with a notice |
| Accounts and balances | required input | `requires_inputs` (`assets`) |
| `roth_conversion_plan` | soft | the objective is core code and still runs; without conversions the Roth re-check is skipped |
| Holdings lots with basis | soft input | `low_gain_first` is not offered; `optimize` drops that candidate and says so |
| `market_luck_stress_test` | soft | no feasibility gate; the result is labelled unchecked |
| `survivor_stress_test` | none | the death-order check uses engine runs, not that module |
| `qcd_giving`, `gain_harvesting` | soft | their interactions simply do not arise |
| `draw_forecast` | dependent | declares a soft dependency back: loses the policy explanation |

The switch off, or mode `pro_rata`, must leave a plan exactly as today. Reads of the switch are
added to the module toggle call-site enforcement test. Whether `market_luck_stress_test`
actually gates the feasibility Monte Carlo is confirmed in the plan's first task.

## 10. Output

Not built: Phase 5 was declined (section 12, item 10). The workbook block and page control below are the design as proposed.

- Workbook: a block on the Retirement Strategy sheet: mode, chosen policy per tax type,
  candidates with score, net worth, tax and rejection reason, and which types a user priority
  fixed.
- UI: the mode and per-type policy beside the Withdrawal order editor.
- Per year: the account split already shows in the account flow tables.

## 11. Limitations to state in the product

- Deterministic baseline only.
- Death years are assumptions; the swapped-order check reduces, but does not remove, reliance.
- Roth and HSA are not optimized.
- Differences are usually small; the report shows the dollar value so the user can judge.

## 12. Owner decisions (approved 2026-12-03)

The owner approved every recommendation.

1. **Priority semantics.** Strict top-to-bottom drain; equal ranks share pro-rata.
2. **Deposits.** Deposits stop following the draw priority (`first_account` keeps registry order).
3. **Conversions.** The priority also orders automatic Roth conversion sources among pre-tax accounts.
4. **Existing saved orders.** Apply them to draws, with a build notice.
5. **Roth and HSA owner choice.** Not in the first version.
6. **Leakage guard.** Rank owner candidates without the 10x leakage term; reject any candidate that raises `roth_wd_while_nonroth` by more than $1,000. The Roth optimizer's own guard is unchanged.
7. **Return differences.** Equalize returns within a tax type when scoring.
8. **Hurdle.** $5,000 present value minimum to leave pro-rata.
9. **RMD within one member.** Stays proportional.
10. **Scope.** Build Phases 0 to 3, then decide. **Phase 5 (page, workbook block, documents) will not be built** (owner decision, 2026-12-03, after Phase 3 was merged), so the output in section 10 does not exist. Phase 4 (conversion source owner) is **awaiting a later owner decision** and is not built.
11. **Default.** `pro_rata` stays the default.

### Confirmations made while starting (plan Task 0.1)

- **Does turning `market_luck_stress_test` off suppress the Roth sweep's Monte Carlo?** No.
  `optimize_roth_conversion_strategy._score_candidate` calls `monte_carlo` unconditionally
  (`src/planning_engines.py`); only the workbook's own headline run is gated by
  `module_enabled(c, 'market_luck_stress_test')` (`reporting/workbook_builder.py`). So the owner
  selector must check that module itself before running its feasibility Monte Carlo, otherwise
  turning Monte Carlo off would not turn the gate off. Section 9's "no feasibility gate; the
  result is labelled unchecked" is therefore implemented as an explicit check in Task 3.2.
- **Where the build runs the Roth optimizer.** `src/report_compute.py`:
  `prepare_config_from_sectioned_data` and `prepare_config_from_json` call
  `optimize_roth_conversion_strategy` (the workbook build reaches it from
  `reporting/workbook_builder.py` through `prepare_config_from_sectioned_data`; the forecast
  server through `prepare_config_from_json`). Task 3.2 adds the owner selection call after it in
  both functions.
