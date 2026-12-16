# Financial methods

Last verified: 2026-12-16
Audience: the owner, the CPA and the estate attorney. How the planner treats taxes, rental property, sale gains
and Roth conversions, which expert decisions it rests on, and which limitation notices it shows.

Merged without rewriting (system review 2026-11-28, W1-05) from the planning-assumptions register, the rental
tax rules, the capital-gains-in-AGI note, the Roth conversion modeling guide, the N8 and N10 notice wording and
the professional review engagement notes. Each part keeps its source's own section numbers and Status lines.
The sources are kept in `documentation/archive/reference/` for history.

## Contents

1. Planning assumptions and expert decisions register (living; maintenance rules inside)
2. Rental property tax rules
3. Capital gains from sales in AGI, MAGI and IRMAA MAGI
4. Roth conversion modeling guide
5. Limitation notice wording N8 and N10
6. Professional review engagement notes
7. Portfolio Draw Forecast scheduling rules
8. Which member's account is drawn (owner draw selection)
9. Tax lot values (lot growth index)

## 1. Planning assumptions and expert decisions register

Source: `documentation/archive/reference/PLANNING_ASSUMPTIONS_AND_EXPERT_DECISIONS_REGISTER.md` (archived; merged here 2026-11-28).

Living document. First written 2026-11-11; the "Last updated" line below says when it was last touched.

One list of every decision, direction and assumption in the system that a person with the right authority has made or still has to make: CPA, estate attorney, financial planner, economist or actuary, legal or security adviser, and the owner as software designer. It has three parts:

- **Part 1, expert decisions (sections A to D):** who decided, who approved, when, how often.
- **Part 2, laws, guidance and rates (section L):** each federal and state law, guidance document and rate the engine depends on, with its update frequency, the next expected update and where the update comes from.
- **Part 3, other assumptions needing review (section R):** modeling shortcuts, defaults and data sets that are not law but still need a person to look at them on a schedule.

**Last updated:** 2026-11-12 (added section N, limitation notices).

### Keeping this document current

This file is only useful if it is maintained. The rules:

1. **Owner of the file:** the plan owner. Claude or any maintainer may propose edits; the owner approves the "Approved by" and "Date" cells.
2. **Update it in the same change** that adds, removes or re-decides any item above: a new reference-data row, a new default, a new limitation notice, a CPA or attorney answer, a changed shortcut in the engine. A decision that is not in this file is not recorded.
3. **Annual pass:** each January, while doing the tax-year checklist in `OPERATIONS_RUNBOOK.md`, walk section L and update "Last reviewed", "Next expected update" and the value in "Used now". In the same sitting, scan sections A to D and R for rows marked TBA and either get the answer or re-date the question.
4. **Event triggers:** a new IRS Revenue Procedure, a CMS or SSA announcement, a new state budget, or a new federal law means a review of the affected section L rows within 30 days.
5. **Dates:** write ISO dates (YYYY-MM-DD). "Owner-reported" means the proof is outside the repository. Never invent an approval; use TBA.
6. **Do not put account numbers, balances or other household facts here.** Defaults and rules only.
7. Update the "Last updated" line above and add a one-line entry to the change log at the bottom.

### How to read this

- **Built-in assumption** is what the system does today, taken from the code, the reference data or the schema defaults.
- **Who decides** is the role that should own the call. **Approved by / source** names who actually approved it and where that is recorded. **Date** is the recorded approval date, or **TBA** when none is recorded in the repository.
- **Owner-reported** means the owner told Claude, and the proof (a table, an email) is kept outside the repository. Nothing is invented: where a sign-off is not on file, the row says TBA.
- **Frequency**: *Annual* (each tax year), *Law change* (re-check only when statute or a published notice changes), *Once* (decide and record), *Per plan* (a household fact), *Per release*.
- **Impact**: High moves projected net worth, tax or estate tax in a way a user would act on; Medium moves numbers or disclosures a reader could rely on; Low is wording, workflow or housekeeping.
- Related ids point to other rows in this file. `FIN-`, `QA-`, `ARC-`, `W-` ids point to `SYSTEM_REVIEW_2026-11-10.md`; `N1`-`N10` are the limitation notices in `src/limitation_notices.py`, listed in section N below.

### Coverage and limits (read before relying on this)

Sources searched: `reference_src/` (tax law, state tax, capital-market, mortality, dashboard), `reference_src/schema.csv` defaults, `src/limitation_notices.py`, `OPERATIONS_RUNBOOK.md`, `BACKLOG.md`, `RENTAL_TAX_RULES.md`, `CAPITAL_GAINS_IN_AGI.md`, the 2026-11-10 system review and its findings file, the Wave 0 decision record, the notice wording files, the engagement notes, and the "open questions" and "decisions" sections of the design specs under `documentation/future/` and `documentation/archive/superpowers/`. Code was searched for "assumption" and "simplification" comments in `src/projection_stages/`.

Not covered line by line: the 3,000-line golden-master changelog, the older archived system reviews, `src/module_catalog.py`, the frontend files and the roughly 190 "Other Assets" schema rows. The rows drawn from spec open questions (C14 to C18) come from older design documents; Claude did not check each one against the current code, so **status "unknown" means unchecked, not open**. Treat this as the first complete pass, not a certified inventory.

Dates: 2026-11-11 CPA answers were relayed by the owner in chat; the CPA has not put them in writing.

---

### A. Federal and state income tax (CPA)

| ID | Decision / assumption | Built-in assumption today | Who decides | Approved by / source | Date | Frequency | Impact | Alternatives | Related | Comment |
|---|---|---|---|---|---|---|---|---|---|---|
| A1 | Specified service trade or business (SSTB) status for QBI | `qbi_sstb` input; household is an SSTB. Below the income threshold it changes nothing today | CPA | CPA via owner; engagement notes section 3, BACKLOG | 2026-11-11 | Annual (business facts change) | Medium now, High above $403,500 MFJ | Not SSTB (no phase-out above threshold) | A2, A3, A4 | Owner must set `qbi_sstb` TRUE in the live plan; not yet done. Re-ask if services mix changes |
| A2 | QBI method: 20% of QBI, taxable-income cap, W-2 wage / UBIA limit, $400 minimum, one business | Built W3-02; owner salary is the full W-2 wage base (CPA yes) | CPA | CPA, first answers 2026-11 and 2026-11-11; N8 wording | 2026-11-11 | Annual (thresholds) | High | Aggregate several businesses; per-business limits | A1, A16, N8 | N8 stays until planner approves wording. Second entity would break "one business" |
| A3 | QBI thresholds and phase-in widths | $403,500 / $201,750 start; $150,000 / $75,000 width from 2026; indexed after 2026 | CPA (source: Rev. Proc.) | Reference rows, status legislated/verified | Reviewed 2026-09-29 to 2026-10-20 | Annual | Medium | None; statutory | A16, A17 | 2027 rows TBA until Rev. Proc. published |
| A4 | OBBBA senior deduction ($6,000 per person) phase-out threshold for joint filers | Applied per CPA reading: joint threshold; per-person reduction | CPA | CPA, first answers (FIN-002) | 2026-11 (exact day not recorded) | Law change (sunsets after 2028) | Medium | Per-person thresholds | A16 | Re-confirm each year through 2028 |
| A5 | SALT deduction base | State tax computed from the engine (retirement income and Social Security excluded), not AGI x flat rate | CPA | CPA, first answers (FIN-003) | 2026-11 | Once, then law change | Medium | Prior-year amount paid (cash-basis timing) | A6, A7 | CPA settled it; timing of payments not modeled beyond that |
| A6 | SALT cap and phase-down schedule | Cap schedule by absolute year, phase-down at high income | CPA | Reference rows (legislated) | Reviewed 2026-10 | Law change | Medium | None | A5 | Extend the schedule when law changes |
| A7 | Illinois S-corp replacement tax | 1.5% of net income less the $1,000 exemption | CPA | CPA, first answers (FIN-008) | 2026-11 | Law change | Medium | Omit (prior behaviour) | A8 | Prior code comment wrongly said it was already counted |
| A8 | Illinois PTE election | Not modeled for 2026; not elected for 2027; election is annual, made on the timely entity return (April 15); 4.95%; credit equals tax paid | CPA | CPA via owner | 2026-11-11 | Annual | Medium | Elect for 2027 (owner chose No) | A7, A1 | Wave 3 session still to ship the first-year / enable change and the no-carry-forward rule; unverified |
| A9 | Self-employed health insurance with ACA premium credit | One-pass approximation netted against the credit; premiums removed from itemized medical | CPA | CPA via owner ("No change needed") | 2026-11-11 | Law change | Low to Medium | Rev. Proc. 2014-41 iterative method | A10 | Code left as is by owner decision |
| A10 | ACA premium tax credit tables and enhanced-subsidy expiry | Original and enhanced applicable-percentage tables, FPL and benchmark premium are "assumption" rows; enhanced subsidies end after a year field | CPA or enrolled agent | Reference rows; recalled from memory, unverified; owner verified "current ACA enhanced-subsidy law" in WI-003 | 2026-10-19 (owner-reported) | Annual | High for bridge-year households | Zero credit; manual premium entry | A9, A21 | Verify against Rev. Proc. 2025-25; per-row table is held by the owner, not in the repo |
| A11 | Non-itemizer charitable deduction (IRC 170(p)) | $1,000 single / $2,000 joint from 2026, excludes DAF and QCDs, compared against itemizing | CPA | CPA via owner | 2026-11-11 | Annual (confirm no change) | Low to Medium | Ignore the deduction | A16 | Built from secondary commentary until the CPA confirmed |
| A12 | Wash-sale rules W1 to W5 | W1 buys in the same sale are not replacements; W2 oldest-first matching; W3 proportional disallowance; W4 basis add-back (lost in IRA/Roth/HSA); W5 chains | CPA | W1 confirmed by CPA via owner; W2 to W5 not asked | W1 2026-11-11; W2-W5 TBA | Once, then law change | Medium (tax reporting) | Manual disallowance only (today) | A13 | Automatic disallowance is not built (BACKLOG). Ask the CPA W2-W5 before building |
| A13 | Early distributions before 59.5 (IRC 72(t)) | 10% additional tax modeled; SEPP amount input; exceptions limited | CPA | Owner scope decision (WI-002a); CPA review of exceptions | Scope 2026-10-19; exceptions review TBA | Law change | Medium | Model all exceptions | A12 | N3 retired when WI-039 shipped |
| A14 | Social Security earnings test | Modeled (WI-040); annual limits in reference rows | Benefits counselor or CPA | Owner scope decision (WI-002b), reviewed `income.py` | 2026-10-19; professional review TBA | Annual | Medium | Ignore (prior behaviour) | A16 | SSA publishes new limits each autumn |
| A15 | Brokerage-gain MAGI phasing | Phase 1 IRMAA MAGI; Phase 2 NIIT, ACA MAGI and Social Security taxation | Financial planner; CPA for phase 2 | Owner decision (WI-002c); planner sign-off before each golden re-pin | 2026-10-19; phase 2 status unverified | Once | High (plans funded by appreciated assets) | IRMAA only | N1 | Check N1 wording against what has shipped |
| A16 | Federal reference tables (brackets, standard deduction, LTCG, IRMAA, SS wage base, AMT, QLAC/QCD, estate exclusion, earnings test, RMD divisors) | Dated rows; 139 verified, 88 "assumption", 34 legislated, 20 historical; each dashboard row reviewed 2026-09-29 to 2026-10-21 | CPA (or maintainer against primary source) | Maintainer against IRS, CMS and SSA documents; AMT and WI-003 checks owner-reported | 2026-09-29 to 2026-10-21 | Annual (mid to late January) | High | Pull live from an API | A17, A18, A3 | Never overwrite a row, add dated rows. State and AMT are flagged in N7 |
| A17 | 2027 reference rows (FIN-011) | Tables stop at 2026 | CPA; maintainer | BACKLOG row, engagement notes | TBA | Annual | High at 2027 start | Run 2027 on 2026 values with a notice | A16 | Waits on the IRS Rev. Proc. and CMS fact sheet; W2-10 warning is the stop-gap |
| A18 | State income and estate tax rows (IL, FL, TX, TN, NC, AZ, CO, NV, CA, NY, IN, SD, WY) | Rates and exemptions in `state_tax.csv`; dashboard `REVIEW_REQUIRED_BY_STATE`, blocking TRUE | CPA | Owner verified NC, IN, CA, NY and the NY estate exclusion (WI-003); other states unreviewed | 2026-10-19/20 | Each legislative session | High for a moving household | Fewer states supported | B1, B6 | One banner covers all states; no per-row review date |
| A19 | Tax-law scenario and bracket inflator | `current_law`; brackets inflate 2% a year | Financial planner or economist | Defaults, no approval recorded | TBA | Annual | Medium | Higher-rates scenario from a chosen year | C2 | Sunset of laws and chained CPI differ from 2% |
| A20 | Medicare premiums and IRMAA | Part B defaults to the dated CMS row ($202.90 in 2026, $209.40 in 2027) when blank; Part D $55 and out-of-pocket $10,000 schema defaults; IRMAA tiers 2-year lookback, tiers 1-5 | Maintainer against CMS | CMS 2026 fact sheet (IRMAA verified), premiums entered per household | IRMAA 2026-09-29 | Annual (September/October) | Medium | Reference-backed premiums | A16, A21 | Nothing flags stale premiums; runbook says update each autumn |
| A21 | Qualified dividend stacking | Taxed at ordinary rates (conservative) per N2 | CPA | Disclosed in N2 | 2026-10-20 | Once | Low to Medium | Use the 0/15/20% stack | N2 | Fix status unverified |
| A22 | Rental property tax rules (14 constants, depreciation tables, 25% recapture cap, passive loss rules) | Constants verified against 2025 rules, not 2026 | Tax preparer | Household tax preparer, `RENTAL_TAX_RULES.md` | 2026-10-13 | Annual re-check, 2026 values due | High for rental owners | Fewer simplifications | A23, B8 | Re-check the 2026 values at the next tax update |
| A23 | Rental simplifications | MFS assumes lived together (allowance $0); improvements, sale and conversion in month 7; one land share; no K-1 passive income unless entered | Owner and tax preparer | Owner decisions section 6 | 2026-10-13 | Once | Low to Medium | Month fields; land value at conversion | A22 | Section 5 questions 5 and 6 (land share, other passive income) have no recorded answer |
| A24 | Home and rental sale gains in AGI (IRMAA, NIIT, ACA lookback) | Home and rental sales only; other AGI-keyed rules unchanged; IRMAA two-year lookback confirmed | Owner and tax preparer | `CAPITAL_GAINS_IN_AGI.md` | 2026-10-13 | Once | Medium | Extend to all gains (see A15) | A15 | Overlaps A15 phase 1 |
| A25 | Rental H3 move-back (nonqualified use order, suspended losses stay, mid-month convention) | Built; one rental period; reversion month 7 | Tax preparer | Header says owner and tax preparer approved; questions 10.6 listed | 2026-10-13 | Once | Low | Allow several periods | A22 | Confirm questions 10.6(a) to (c) have a written answer |
| A26 | Installment-sale gain tax | Note-installment tax design exists | CPA | Not read for this register | TBA | Once | Unknown | | | Add a row once reviewed |
| A27 | Survivor Social Security start age and switch (FIN-03, W4-10) | `survivor_benefit_start`: `earliest` (default; max(60, age the year after the death), reduction locked for life), `own_first_switch_at_fra` (own benefit first, unreduced survivor benefit from survivor FRA), `best` (larger undiscounted total over the plan) | Benefits counselor | Owner decision 2026-12-16 to build ahead of the W0-04 review; default left at the prior behaviour so no golden re-pin | 2026-12-16; counselor review TBA | Once | Medium (about $220 a month after survivor FRA in the V-F3 switch case) | Change the default to `best` after the counselor's answer | C5 | If the counselor confirms the switch, changing the default re-pins survivor fixtures (W4-10 second FIN-03 re-pin) with planner sign-off under D8 |

### B. Estate and legal (estate attorney)

| ID | Decision / assumption | Built-in assumption today | Who decides | Approved by / source | Date | Frequency | Impact | Alternatives | Related | Comment |
|---|---|---|---|---|---|---|---|---|---|---|
| B1 | Illinois estate tax method (FIN-004) | Adjusted estate = taxable estate - $60,000; credit = lesser of old 2011(b) table and federal tax on a $4M exclusion; interrelated deduction | Estate attorney | Attorney signed off on the method | 2026-11-11 | Law change | High (was $269k vs about $40k at $4.1M) | Illinois AG calculator | B2, B3, A18 | Test values are hand-derived, not matched to the AG calculator. The backlog row still reads "Awaits attorney" and should be updated |
| B2 | DSUE and portability treatment (FIN-007, FIN-02, IRC 2058) | Deceased spouse's unused exemption frozen at first-death year; timely election assumed when `portability_enabled` TRUE (default). When FALSE (W4-09): after the first death the survivor keeps only their own indexed exclusion, and the funded credit-shelter trust is kept out of the survivor's federal estate (post-funding trust growth stays in, conservative) | Estate attorney | Owner decision 2026-12-16 to build W4-09 ahead of written sign-off; Illinois part signed off; DSUE, 2058 and the portability-off arithmetic not yet confirmed | 2026-12-16; attorney sign-off TBA | Once | High after first death | Index DSUE; no portability | B1, B3 | Built in W4-02 and W4-09 before written sign-off. Pins: $25M survivor estate $4.0M off / $0 on; $35M $8.0M off / $2.0M on; $35M with a $5M trust $6.0M off / $2.0M on. Needs the attorney's yes, including trust growth |
| B3 | Federal exemption derived from the household (WI-002e) | One-person household uses single exemption; couples need a portability election | Estate attorney | Owner decision | 2026-10-19; attorney sign-off TBA | Once | High | Default married exemption | B2, N6 | The credit-shelter arithmetic review is a separate attorney task (WI-003 note) |
| B4 | Basis step-up property regime | `COMMON_LAW` (50% step-up on joint property) vs community property | Estate attorney or CPA | Plan setting; no approval recorded | TBA | Per plan | Medium | Community property | A25, B8 | Matters if the household ever lives in a community-property state |
| B5 | Life insurance proceeds and estate inclusion (FIN-005) | Module toggle default OFF; when on, proceeds pay the survivor and join the estate base | Estate attorney or planner | Owner decision to build W4-04; N10 wording draft | Built 2026-11; wording TBA | Per plan | High for policy owners | Inventory only | N10, B1 | Inclusion depends on ownership and control (IRC 2042), not modeled by owner. Planner wording review pending |
| B6 | Other states' estate tax (NY exclusion $7.35M and others) | Rows in `state_tax.csv` | Estate attorney | Owner verified NY (WI-003) | 2026-10-19/20 | Law change | Medium | | A18 | Same dashboard flag as state income tax |
| B7 | Business succession value in estate | Module toggle; value added to taxable estate when on | Estate attorney and valuation expert | Not recorded | TBA | Per plan | Medium | Remove from estate | | No real inputs yet (BACKLOG) |
| B8 | Rental death handling (H5): decedent share by owner, step-up, depreciation restart, suspended-loss release | Sole 100%/0%, joint 50% (community property 100%); month 7 death | Tax preparer; estate attorney | Tax preparer approved the examples; section 12.4 questions listed | 2026-10-13 | Once | Low | | A22, B4 | Converted-home first-death step-up is not modeled |
| B9 | Heir assumptions for pre-tax inheritance | `heir_filing_status` Single; `heir_other_taxable_income` $200,000; SECURE 10-year rule | Financial planner; estate attorney | Defaults | TBA | Per plan | Medium (Roth optimizer terminal tax) | Per-heir inputs | C13 | Feeds the Roth optimizer objective |
| B10 | HSA beneficiary and consume-by rules | `hsa_beneficiary_type` spouse; consume by second-death 90th percentile | Planner; CPA | Defaults | TBA | Per plan | Low to Medium | Non-spouse (taxable at death) | | |
| B11 | Divorce stress scenario (FIN-009) | Option A: scenario label widened; splits assets, keeps joint filing | Owner (scope); planner | Owner chose option A for FIN-009 | 2026-11-10/11 | Once | Medium | Option B: Single filing, per-member accounts, divorced-spouse SS | C5 | Option B only if divorce planning is in scope |

### C. Financial planning, economics and actuarial assumptions (financial planner, economist, actuary)

| ID | Decision / assumption | Built-in assumption today | Who decides | Approved by / source | Date | Frequency | Impact | Alternatives | Related | Comment |
|---|---|---|---|---|---|---|---|---|---|---|
| C1 | Capital-market assumptions: expected return, volatility, correlation, yield by asset class and horizon | CSV presets (conservative etc.); refreshed 2026-06-09; "not a forecast" | Economist or planner | No approval recorded; dashboard row CURRENT_WITHIN_POLICY | 2026-06-09 (refresh) | Annual | High | Vendor CMA set | C2, C3 | Longest-lived assumption with no named approver |
| C2 | Macro defaults | Inflation 2.5%, COLA 2.0%, portfolio return 6%, cash yield 2%, annuity dividend 5% | Planner or economist | Defaults only | TBA | Annual | High | Per-asset path | A19, C1 | Bracket inflator 2% differs from 2.5% inflation; confirm intent |
| C3 | Monte Carlo design | 300 paths, 12% sigma, vectorized "quick" mode default; success floor $0; wellness shocks 3%/year at $150,000 | Planner | Headline "Funded as asked" decided by owner; planner reviews the displayed definition | 2026-10-19 | Once | High | Exact scalar mode; fatter tails | C4 | Owner decision 2026-12-16 (R1214 W0-03, option A now, B later): the exact scalar engine is the engine of record for the displayed headline when the fast result is under 95% or the base plan projects a shortfall (`monte_carlo_of_record`, W4-07). The fast engine still supplies the sensitivity grid and spending-cut statistics. The Roth and claim-age optimizers search on the fast engine and re-check their pick (up to 3 candidates) against the 95% essential-funding gate on the exact engine. Paired-path study 2026-12-16: funded plans at 87 to 97% read within 1.5 points of exact; plans in shortfall read 7 to 20 points high (`MC_PARITY_MEASUREMENT_WI036.md`). Each exact path ends at its sampled second death, so terminal net worth is measured then and labelled "at Second Death" (owner decision 2026-12-16) |
| C4 | Success definition and floor | Success = funded as asked with no liquid floor | Planner | Owner decision WI-002d | 2026-10-19 | Once | High | Add a reserve floor | C3 | Secondary "without Roth for extras" figure removed |
| C5 | Social Security | Benefits cut 22% from 2032 (trust-fund shortfall); survivor keeps 100%; spousal top-up approximate | Planner or economist | Defaults; stress scenario suggests about 21% | TBA | Annual | High | No cut; later cut | B11 | Phase 6 design asked whether the cut should phase in; status unknown |
| C6 | Mortality | SSA table; simulated deaths use the male table for member 1 and the female table for member 2 (FIN-012 fixed in W4-03: per-member sex) | Actuary or planner | Owner verified the table (WI-003) | 2026-10-19 | Periodic (new SSA table) | High | Sex-neutral; longevity multiplier | N7 | Per-member sex needs entry for both members |
| C7 | Spending policy | Core spending grows with CPI; spending stops inflating in 2040; 15% of spending inflation-sensitive; real-estate taxes +2.5% a year | Planner | Defaults | TBA | Per plan, annual review | High | Declining real spending; manual growth | C8 | |
| C8 | Healthcare and long-term care | Pre-65 premium input, out-of-pocket cap $10,000, LTC premium classified as an essential tier | Planner; insurance adviser | LTC reclassification spec (2026-08); no approval line | TBA | Annual | Medium | | A20 | |
| C9 | Asset allocation and glide path | 85% equity, 10% commodity, 5% cash defaults; target-date glide; risk score auto | Planner | Defaults | TBA | Per plan | Medium | Static allocation | C1 | |
| C10 | Roth conversion policy | Optimize terminal tax; 22% target bracket; 95% headroom usage; discount rate 6.5%; terminal pre-tax haircut 24%; IRMAA tier 2 target; 10 conversion years | Financial planner | Defaults; planner sign-off before golden re-pins | TBA | Annual | High | Fill-to-bracket; fixed dollar | B9, A16 | Objective weights (1.0 / 0.25) have no recorded rationale |
| C11 | Tax-loss and gain harvesting | Policy off by default; $500 minimum, 5% minimum, 2 bps cost, 50% of replacement sold before death | Planner; CPA | Defaults | TBA | Per plan | Low to Medium | Apply mode | A12 | Interacts with wash-sale rules |
| C12 | RMD age and QCD | Member RMD age 75 override; QCD capped at RMD and the annual limit | CPA | Divisors verified against Pub. 590-B | 2026-09-29 | Law change | Medium | Age 73 | A16 | Birth-year rule differs by member |
| C13 | Withdrawal cascade and HSA draws | Fixed order across account types; HSA draws "spend as needed"; blank bank means unlimited; non-qualified draws blocked | Planner | HSA specs 2026-08; owner chose bank-capped, income tax only (2026-11-03) | 2026-11-03 | Once | Medium | Optimize mode | B10 | Whether the HSA double-dip correction ships ungated was flagged for planner review |
| C14 | Annuity pricing and mortality credit | Five-segment payout curve; 1.29 mortality-credit boost; reserve decay 0.975 | Actuary | None recorded | TBA | Annual | Medium | Quoted prices | | Calibration, not market quotes |
| C15 | Housing assumptions | 6% selling cost; home-equity contingency 20% haircut, 1-year lag; optimizer uses 3BR/2BA default and no forced purchase | Planner; real estate adviser | Housing designs 2026-09 | TBA | Per plan | Medium | | | |
| C16 | Stress scenarios | Spending x1.2, 4.5% inflation, 4% return, $5,000 rent after home sale, delay-retirement and salary overrides | Planner | Phase 6 design (open questions needed sign-off) | TBA | Once | Medium | | B11 | Sign-off on divorce parameters is open |
| C17 | Adaptive spending guardrails and ELTR metric | Design open questions: which guardrail rule, per-household configurable, ELTR discount rate and denominator | Planner | Phase 3 and Phase 5 specs | Status unknown | Once | Medium | Guyton-Klinger full rule set | C10 | Check whether built before answering |
| C18 | Cash pair-status tax floor | Rule built, default OFF; forced draw credited as cash, displaces planned draws; extend to taxable, Roth, HSA later | Owner; CPA | Owner approved mechanism and scope; turn-on not approved | Mechanism 2026-11-03; turn-on TBA | Once | Medium | Add on top (strict floor) | C13 | Test on real data first; no golden change |

### D. Owner as software designer, security and compliance (owner; legal and security advisers where noted)

| ID | Decision / assumption | Built-in assumption today | Who decides | Approved by / source | Date | Frequency | Impact | Alternatives | Related | Comment |
|---|---|---|---|---|---|---|---|---|---|---|
| D1 | Limitation notice wording N1 to N7 | Owner-approved text shown in preflight, Tax Assumptions page, workbook, advisor report | Owner; planner reviews rendered text | Owner, `NOTICE_WORDING_2026-10-19` | 2026-10-20 | Per release | High (disclosure) | Legal review of disclaimers | D2 | A legal review of "not advice" wording is not recorded |
| D2 | Notice wording N8 and N10 | Draft | Owner; financial planner | Draft by maintainer | TBA | Per release | Medium | | A2, B5 | Planner wording review pending |
| D3 | Account number protection | Last four digits only; redaction tool built, not run on the live plan | Owner; security adviser | Phase 5 checklist; BACKLOG owner task | TBA | Once | High (privacy) | | D4 | Dry run first, then `--apply` |
| D4 | Public repository and history purge | Remote visibility public; history purged 2026-10-19; GitHub Support request reported complete | Owner; legal adviser if sensitive | Owner decision WI-001 | 2026-10-19 / 2026-10-20 | Once | High | Private repository | D3 | Not independently verified from the repo. Confirm repo stays free of plan data |
| D5 | Hosted use | Hosting needs authentication, Host allow-list, no unauthenticated mode (ARC-001/009) | Owner; security adviser | Owner decision | 2026-10-19 | Once | High | Stay local only | D6 | Required before any hosted deployment |
| D6 | Trends remote access | Remote guests can edit account mappings and start refreshes | Owner | Trends remote-access design | 2026-10-27 | Once | Medium | Read-only guests | D5 | |
| D7 | Vendor naming | Monarch may be named; extraction described vendor-neutral | Owner; legal adviser | Owner decision | 2026-10-19 | Once | Low | | | Vendor terms of service not reviewed (recommend) |
| D8 | Golden-master discipline | Re-pins only via `regen_golden_master.py` with a reason; measure first; hand-check one delta | Owner; planner sign-off | `CLAUDE.md`, runbook | Standing | Per release | High | | A15, C10 | Planner sign-off before each re-pin (WI-002c) |
| D9 | Document status reconciliation | Status lines updated; three rows left for the owner (Roth gap design, modularization designs, housing panel fixes) | Owner | Owner approved the table | 2026-11-11 | Once | Low | | | Three "owner to decide" rows open |
| D10 | Wave scope decisions | FIN-009 and FIN-010 option A only; Concepts Guide as in-app HTML (b); no ceiling raises | Owner | W4-07 and review decisions | 2026-11-10/11 | Once | Medium | Option B for both | B11, C16 | FIN-010 option B (per-member 401(k) limits) deferred |
| D11 | Removal triggers for legacy code | Excel fallback, parse-time migration, `legacy_conversion`, `USER_AGENT` fallback each wait on a trigger | Owner | BACKLOG, W3-11 | TBA | Once | Low | | | `legacy_conversion` removed 2026-11-30 (owner confirmed no pre-v10 plans remain) |
| D12 | Sales ledger and broker data | Brokers Fidelity, E*Trade, Vanguard; ledger starts at the current tax year; carryforward entered; trade date = prior business day for Monarch rows; specific-lot only; state tax on gains by residence | Owner; CPA | Owner answers | 2026-10-28 | Once | Medium | Average-cost funds (dropped) | A12 | Fidelity 1099-B parser waits for a real sample about February 2027 |
| D13 | Transfer kind in broker importers | Deferred until a real file shows an in-kind transfer | Owner | Owner | 2026-11-02 | Once | Low | Manual transfers | | |
| D14 | Year-end close rules | Close warns (does not block) if broker files are old; a year with no plan figure can close | Owner | Open questions 1 and 2, "Claude's call" defaults | TBA (owner answer not recorded) | Annual | Low | Block the close | | Confirm these two defaults |
| D15 | Annual maintenance cadence | January household checklist; mid-January tax-year update; September/October SSA and CMS update | Owner | `OPERATIONS_RUNBOOK.md` | Standing | Annual | High | Calendar reminders | A16, A20 | Nothing enforces it; the app only flags stale rows |

### L. Laws, guidance and rates the system depends on (Part 2)

"Next expected update" is the usual publication window for that kind of source, not a promise. Rows marked *verify* hold a value I recalled from general knowledge and did not find in the repository: confirm against the primary source before relying on them. "Used now" comes from the dashboard (`reference_src/tax_update_dashboard.csv`) and the reference data. Stored in `reference_src/tax_law_v10.json` unless stated; rebuild `src/reference/reference.db` with `python tools/build_reference_db.py` after any edit.

| ID | Law, guidance or rate | Jurisdiction | Used now | Last reviewed | Frequency | Next expected update | Update source | Stored as / how to update | Impact if stale | Related |
|---|---|---|---|---|---|---|---|---|---|---|
| L1 | Ordinary income brackets and standard deduction (incl. 65+ and OBBBA amounts) | Federal | Rev. Proc. 2026-35 sec. 3.01 and 3.15 (tax year 2027; 2026 rows kept from Rev. Proc. 2025-32) | 2026-11-28 | Annual | Oct to Nov 2027 (Rev. Proc. for 2028) | IRS Revenue Procedure | Dated rows, brackets array; never overwrite | High | A16, A17 |
| L2 | Long-term capital gains 0% and 15% thresholds | Federal | Rev. Proc. 2026-35 sec. 3.03 (2027) | 2026-11-28 | Annual | Oct to Nov 2027 | IRS Revenue Procedure | Dated rows | High | A16 |
| L3 | Net investment income tax (3.8%, $250,000 joint threshold) | Federal | Statutory, not indexed | Verified in the 2026 review; reconfirm yearly | Law change | Only if Congress changes it | IRC 1411 | `niit_threshold` rows | Medium | A15 |
| L4 | Alternative minimum tax exemption, phase-out, rate break | Federal | Rev. Proc. 2026-35 sec. 3.11 (2027) | 2026-11-28 | Annual | Oct to Nov 2027 | IRS Revenue Procedure | `amt_*` rows, one per filing status | Medium | A16 |
| L5 | Medicare IRMAA tiers (2-year lookback) and Part B / Part D premiums | Federal | CMS 2027 fact sheet dated 2026-11-17 (Part B $209.40); Part D national base premium $41.33 (CMS, 2026-07-28) | 2026-11-28 | Annual | Part D base: late July 2027; Part B and IRMAA: Oct to Nov 2027 | CMS fact sheet | Dated rows for IRMAA; household premiums are Plan Data rows (not reference-backed) | Medium | A20 |
| L6 | Social Security wage base, COLA, earnings-test limits and rates | Federal | SSA 2027 wage base $192,300 and earnings-test limits $25,560 / $67,920 (2027 COLA fact sheet; COLA 3.6%) | 2026-11-28 | Annual | Mid-October 2027 (COLA release) | SSA COLA fact sheet and wage-base page | Dated rows; household wage base is a separate Plan Data row | Medium | A14, A16 |
| L7 | QLAC premium limit, QCD annual limit, student-loan interest phase-out | Federal | IRS Notice 2026-66 (2027: QLAC $220,000, QCD $114,000); Rev. Proc. 2026-35 sec. 3.31 | 2026-11-28 | Annual | Oct to Nov 2027 (IRS cost-of-living notice) | IRS Notice and Rev. Proc. | Dated rows | Low to Medium | A16, C12 |
| L8 | RMD Uniform Lifetime Table and start-age rules (SECURE 2.0 birth-year ages) | Federal | Pub. 590-B (2025) Table III, effective 2022; member RMD age override 75 | 2026-09-29 | Law change; confirm yearly | Only on a statutory or IRS table change | IRS Pub. 590-B, SECURE 2.0 | RMD divisor table; per-member age in Plan Data | Medium | C12 |
| L9 | Federal estate and gift exclusion; portability; estate rate schedule 2001(c) | Federal | IRC 2010(c)(3) as amended by P.L. 119-21; Rev. Proc. 2026-35 sec. 3.44 ($15,480,000 for 2027) | 2026-11-28 | Annual (indexed) | Oct to Nov 2027 | IRS Revenue Procedure; statute | `federal_estate_basic_exclusion` row; rate schedule in `src/core.py` | High at death | B2, B3 |
| L10 | OBBBA senior deduction ($6,000 per person, phase-out) | Federal | CPA reading: joint threshold | 2026-11 | Law change | Scheduled to end after 2028 (*verify*) | P.L. 119-21; IRS guidance | Engine constants and Plan Data | Medium | A4 |
| L11 | SALT cap and phase-down schedule | Federal | Cap schedule keyed to absolute years, 7 rows | 2026-10 | Law change | Next scheduled step each January; reverts under P.L. 119-21 around 2030 (*verify*) | P.L. 119-21; IRS | `salt_cap`, `salt_phasedown_*` rows | Medium | A5, A6 |
| L12 | QBI deduction (IRC 199A): threshold, phase-in width, $400 minimum | Federal | Threshold $416,600 joint / $208,300 other for 2027; width $150,000 / $75,000; minimum deduction $415 on $1,030 of QBI for 2027 | 2026-11-28 | Annual (threshold and minimums indexed) | Oct to Nov 2027 | IRS Revenue Procedure (2026-35 sec. 3.28); Treas. Reg. 1.199A | `qbi_*` rows | Medium | A1 to A3 |
| L13 | Non-itemizer charitable deduction (IRC 170(p)) | Federal | $1,000 / $2,000 from 2026, fixed | 2026-11-11 | Law change; confirm yearly | None expected | P.L. 119-21; IRS | `nonitemizer_charitable_cap` rows | Low | A11 |
| L14 | Itemized deduction limit (the "2/37" limit under P.L. 119-21) | Federal | Not modeled (deferred) | TBA | Law change | 2026 tax year onward (*verify*) | P.L. 119-21; CPA | Not stored | Medium for high earners | R17 |
| L15 | ACA premium tax credit: applicable-percentage tables, enhanced-subsidy status, FPL | Federal | Original-regime table for 2027 from Rev. Proc. 2026-26 (2.15% to 10.22%, cliff at 400% FPL); 2026 table kept; enhanced subsidies end after a year field | 2026-11-28 (2027 table) | Annual; also on any Congressional action | Rev. Proc. for 2028 in summer 2027; FPL each January | IRS Rev. Proc. (2025-25 for 2026); HHS poverty guidelines; Congress | `aca_*` rows; Plan Data FPL and benchmark premium | High for bridge-year households | A10 |
| L16 | Early-distribution tax (10%, IRC 72(t)) and its exceptions | Federal | 10% rate; SEPP input | 2026-10 | Law change | None expected | IRC 72(t) | `early_distribution_additional_tax_rate` | Medium | A13 |
| L17 | Rental rules: 27.5-year recovery, passive loss allowance and phase-out, 25% recapture, section 121 | Federal | Constants verified against 2025 rules | 2026-10-13 | Law change; re-check yearly | Re-check at the 2027 update | IRC; Pubs. 527, 925, 946, 523, Form 8582 | `passive_rental_*`, `section_121_*` rows; `RENTAL_TAX_RULES.md` | Medium | A22 |
| L18 | Wash-sale statute (IRC 1091) and broker reporting | Federal | Rules W1 to W5 in the sales-ledger design | 2026-11-11 (W1 only) | Law change | None expected | IRC 1091; CPA | Code rules, design spec | Medium | A12 |
| L19 | 401(k), IRA and HSA contribution limits | Federal | Per-household Plan Data fields with an index toggle; 401(k) default $32,500 includes a catch-up assumption | Per plan | Annual | HSA: May (Rev. Proc.); 401(k) and IRA: Oct to Nov | IRS Rev. Proc. and Notice | Plan Data, not reference data | Medium | R16 |
| L20 | Social Security Trustees Report (depletion date, share payable) | Federal | 22% cut from 2032 default | TBA | Annual | Spring to summer 2027 | SSA Trustees Report | `ss_funding_discount_*` Plan Data | High | C5 |
| L21 | SSA period life table | Federal | Table in `mortality_table.csv` | 2026-10-19 (owner-reported) | Periodic | When SSA publishes a new table | SSA Actuarial Life Table | Reference CSV | Medium | C6 |
| L22 | Illinois individual income tax 4.95% flat, retirement income exempt | Illinois | 35 ILCS 5/203; reviewed in state table | 2026-10 | Each legislative session | Spring 2027 session; effective January | Illinois Department of Revenue; General Assembly | `state_tax.csv` | High (primary state) | A18 |
| L23 | Illinois pass-through entity tax (4.95%) and replacement tax (1.5%, $1,000 exemption) | Illinois | PTE not elected 2026 or 2027; replacement tax modeled | 2026-11-11 | Annual (election); law change (rates) | Election due on the timely entity return, April 15 | CPA; IL DOR | Plan Data `pte_*`; engine constant | Medium | A7, A8 |
| L24 | Illinois estate tax ($4M exclusion, $60,000 adjustment, 2011(b) credit table) | Illinois | Method signed off 2026-11-11 | 2026-11-11 | Law change | None scheduled | Illinois Attorney General calculator; statute | Code in `src/core.py` | High | B1 |
| L25 | Other states' income tax (NC 3.99%, IN 2.95%, AZ 2.5%, CO 4.4%, CA 9.3% graduated, NY 6.85% graduated; FL, TX, TN, NV, SD, WY none) | State | 13 states in `state_tax.csv`; dashboard `REVIEW_REQUIRED_BY_STATE`, blocking | 2026-10-20 (partial: NC, IN, CA, NY) | Each legislative session | Jan 1 changes each year; check each state's revenue-department release in Dec to Jan | State departments of revenue | `state_tax.csv` | High if moving states | A18 |
| L26 | State retirement-income and Social Security exemptions | State | Columns `exempt_retirement`, `exempt_ss`, `retirement_exempt_over_65` | 2026-10-20 | Each legislative session | With L25 | State departments of revenue | `state_tax.csv` | Medium | L25 |
| L27 | State estate and inheritance taxes (IL, NY exclusion $7.35M; others) | State | `estate`, `estate_exempt`, `estate_calc` columns | 2026-10-20 | Law change | With L25 | State statutes; attorney | `state_tax.csv`; `src/core.py` | Medium | B6 |
| L28 | State property and sales tax rates | State | `prop_rate`, `sales_rate` columns; housing data from ZIP metrics | TBA | Annual | Year start | State and local revenue departments; data vendor | `state_tax.csv`, `zip_metrics.csv.gz` | Low to Medium | R9 |
| L29 | State HSA conformity (CA and NJ do not recognize HSAs) | State | `hsa_state_conformity` default TRUE | TBA | Law change | Rare | State statute | Plan Data | Low | B10 |

### R. Other assumptions needing review (Part 3)

Not law and not a single expert's decision: modeling shortcuts, defaults and data sets. Each needs a named reviewer on a schedule. "Reviewer" is the role that should look; nobody is named yet unless stated.

| ID | Assumption | Where it lives | Why it matters | Reviewer | Last review | Frequency | Trigger for an earlier review | Impact | Related | Comment |
|---|---|---|---|---|---|---|---|---|---|---|
| R1 | Schema defaults that look like one household's figures: first-retire year 2029, rollover year 2030, spending freeze 2040, home-sale year 2045, post-sale rent $5,000, proceeds account name, HSA window 2031 to 2040, scenario salary $50,000 | `reference_src/schema.csv` | A blank plan projects numbers nobody entered (the W1-04 problem) | Owner | TBA | Per release | Any new plan section | Medium | D8 | W1-04 removed some; these remain. Decide: blank, or neutral defaults |
| R2 | Roth conversion estimate is deliberately simplified: assumes no conversion when estimating Social Security, SALT uses a one-year approximation, gross income = AGI | `src/projection_stages/roth_conversion_and_agi_tax.py` | Drives conversion size | Planner; CPA | TBA | Annual | Any tax-law change in L1 to L13 | High | C10 | Comment in code calls it a "deliberate simplified estimate" |
| R3 | Other-asset sale tax uses the stage-9 ordinary income as the federal stack base | `src/projection_stages/other_asset_sale_tax.py` | Sale-year tax | CPA | TBA | Annual | Large sales | Low to Medium | A15 | Approximations listed in the module docstring |
| R4 | Business income base: net business income after salary and employer FICA | `src/projection_stages/income.py` | S-corp income tax and QBI | CPA | TBA | Annual | Business changes | Medium | A1, A2 | |
| R5 | Social Security early-claim factors are linear between age 60 and full retirement age | `src/projection_stages/social_security_factors.py` | Early-claim benefit | Planner | TBA | Once; after SSA rule change | SSA change | Low | C5 | Code says the error is small |
| R6 | QCD larger than the current year's RMD is capped (phase 1 scope) | `src/projection_stages/spending_and_rmd.py` | QCD planning | CPA | TBA | Annual | QCD law change | Low | L7 | |
| R7 | Rental simplifications: owner split, change of use, MFS living-apart default | `src/projection_stages/rental_property.py`; `RENTAL_TAX_RULES.md` | Rental tax | Tax preparer | 2026-10-13 | Annual | New property | Low to Medium | A23 | |
| R8 | Home sale: estate sale at market value; selling cost 6%; home appreciation | `src/projection_stages/home_sale.py`; schema | Estate and sale year | Planner; real estate adviser | TBA | Annual | Market change | Medium | C15 | |
| R9 | ZIP metrics, top cities and housing optimizer data (no documented source or refresh date) | `reference_src/zip_metrics.csv.gz`, `top_cities.csv` | Housing optimizer outputs | Owner | TBA | Annual | Data vendor change | Low to Medium | L28 | Document the source and the refresh date |
| R10 | Real-loss probability curves | `reference_src/real_loss_probability.csv` | Monte Carlo and optimizer | Planner or actuary | TBA | Annual | Methodology change | Medium | C3 | No source or approval recorded |
| R11 | Per-asset distribution yield, qualified-dividend fraction and tax-exempt yield | `capital_market_assumptions.csv` | Taxable income from investments | Planner; CPA | 2026-06-09 | Annual | CMA refresh | Medium | C1 | Qualified dividends are taxed at ordinary rates today (N2) |
| R12 | Annual earned-income increase 3%; real-estate tax growth 2.5%; core-spending growth with CPI | Plan Data defaults | Cash-flow path | Planner | TBA | Annual | Inflation regime change | High | C2, C7 | |
| R13 | Monte Carlo tuning: 300 paths, parity tolerance between vectorized and exact engines, widened drift gate | schema; tests | Reliability of the success rate | Planner; owner | TBA | Per release | Engine change | High | C3 | Headline of record is exact below 95% or on a shortfall (owner decision 2026-12-16, W0-03 option A; see C3). Funded-as-asked replay (option B) is in BACKLOG as the later speed fix |
| R14 | Price and balance feeds (Monarch import mapping, price cache) | `src/monarch_*`, `src/market_data.py` | Starting balances | Owner | TBA | Monthly spot check | Vendor change | Medium | D7 | Mapping redesign is on a separate branch |
| R15 | Help text, Concepts Guide and glossary wording | `documentation/future/`, `.docx` guide | A reader acts on stale text | Owner; planner | TBA | Annual and per release | Any rule change in L | Medium | D1 | Concepts Guide to become in-app HTML |
| R16 | 401(k) model: one earner, one limit, no age-based catch-up (FIN-010 option A) | `src/projection_stages/income.py`; `src/parsing/client_sections.py` | Contribution planning | Planner; owner | 2026-11-10 | When priorities change | Second earner added | Medium | D10, L19 | Option B deferred |
| R17 | 2/37 itemized limit not modeled | Engine | High earners' tax | CPA | TBA | Annual | Itemizing households | Medium | L14 | Deferred in Wave 3 |
| R18 | Estate-tax objective mode and heir assumptions inside the Roth optimizer | schema (`estate_tax_objective_mode`, `heir_*`) | Conversion size near estate-tax range | Planner; estate attorney | TBA | Annual | Estate near the exclusion | Medium | B9 | |
| R19 | Frozen sample plan and frozen holdings prices used for golden tests | `tests/fixtures/` | A drift means engine change | Owner | Standing | Per release | Any engine output change | Medium | D8 | Do not point scripts at the live plan |

### N. Limitation notices (what the "Related" column means by N1 to N10)

The notices are the in-product disclosures defined in `src/limitation_notices.py` (`NOTICES`), shown in preflight, the Tax Assumptions page, the workbook and the advisor report. This section lists them so a Related id can be looked up here. The code is the source for the exact wording and the removal conditions; wording for N1 to N7 is row D1 and for N8 and N10 row D2. N9 (Illinois estate tax, FIN-004 method) was removed once the attorney confirmed the method (row B1). Status is as of 2026-11-12.

| Id | Finding | Severity | Shown when | What it tells the reader | Status | Related rows |
|---|---|---|---|---|---|---|
| N1 | FIN-001 | warning | Plan sells taxable holdings at a gain | Gains from taxable sales were not counted in IRMAA, NIIT, ACA and Social Security taxation | Both removal triggers (WI-024 phases 1 and 2) are marked shipped, so the notice is retired | A15, D1 |
| N2 | FIN-003 | info | Plan has taxable equity holdings | Qualified dividends taxed at ordinary rates (conservative) | Retired: the stacking fix (WI-023) shipped | A21, R11, D1 |
| N3 | FIN-004 | warning | Pre-tax draws before age 59½ | The 10% early-distribution tax was not included | Retired: modeled (WI-039) | A13, D1 |
| N4 | FIN-010 | info | Joint taxable accounts | The survivor's step-up on a spouse's joint account was not modeled | Retired: symmetric step-up shipped (WI-025) | D1 |
| N5 | FIN-007 | warning | Claim before full retirement age with wages | The Social Security earnings test was not modeled | Retired: modeled (WI-040) | D1 |
| N6 | FIN-009 | warning | One-person household with a couple-sized estate exemption | Estate tax may be understated | Active until saved plans no longer carry an explicit couple-sized exemption (a blank exemption is already derived from the household) | B3, D1 |
| N7 | FIN-005, FIN-006 | info | Always | Reference data status by family: verified, assumption or unreviewed | Always on; the status changes as data families are verified | A16, C6, D1 |
| N8 | FIN-001 | warning | QBI on and the plan has an S-corp or sole-proprietor business | QBI treats the business as one business; `qbi_sstb` and `qbi_ubia` come from Plan Data | Active: the CPA's answer is recorded (A1), but `qbi_sstb` is still to be set in the live plan, so the notice stays (see `NOTICE_WORDING_2026-11_WAVE2.md`) | A1, A2, D2 |
| N10 | FIN-005 | info | The Existing Life Insurance module has a policy | Policies are an inventory only; proceeds do not reach the survivor or the estate | Active until policy proceeds are integrated (W4-04) | B5, D2 |
| N11 | FIN-05 | info | A retirement account's name suggests it was inherited | Inherited IRAs are treated as the household's own: no 10-year rule or beneficiary RMDs | Active. Owner decision W0-05 (2026-12-16): inherited accounts are disclosed, with a manual income stream to come (W4-05 option B); full modeling (option A) only if that scope changes | D2 |

Rows retire their notice only when every "remove" trigger in the code is marked shipped (`Notice.retired`). Check the code before relying on the Status column above, which was read from it on the date given.

### E. Engagement status

| Engagement | Status |
|---|---|
| CPA | Answers relayed 2026-11-11; firm and engagement date not recorded. Open: written confirmation, W2-W5 wash-sale rules, 2027 rows, state rows |
| Estate attorney | Illinois method signed off 2026-11-11. Open: DSUE and IRC 2058 (B2, including the portability-off arithmetic built 2026-12-16 as W4-09), federal exemption derivation (B3), life insurance inclusion (B5) |
| Benefits counselor | W0-04 questions open: survivor formula (W1-03), start age and the own-benefit-first switch (A27, built 2026-12-16 as an opt-in) |
| Financial planner | No sign-off recorded for C1 to C10; planner wording review of N8 and N10 pending |
| Economist / actuary | No named reviewer for C1, C5, C6, C14 |
| Legal / security adviser | None engaged; D1, D3, D4, D5, D7 have owner decisions only |

The question wording for the professionals, the original per-finding questions and the eleven numbered CPA answers (relayed 2026-11-11, not yet in writing) are kept in `PROFESSIONAL_REVIEW_ENGAGEMENT_NOTES_2026-11.md`. That file is not folded into this register because the register holds one row per decision and has no place for ready-to-send question text or the answer-to-question trail; fold it in once the CPA's written confirmation arrives and the questions are closed.

### F. Most useful next steps

1. Ask the CPA in writing for W2 to W5, the 2026 re-check of the rental constants (A22) and the 2027 rows (A17).
2. Ask the estate attorney to confirm B2, B3 and B5 in the same note as B1.
3. Name an approver and a review date for C1, C2 and C5. These drive every projection and have no recorded sign-off.
4. Set `qbi_sstb` in the live plan (A1) and run the redaction tool (D3).
5. Fix the stale statement on the owner's three "owner to decide" document rows (D9). (The backlog's Illinois estate row, B1, was corrected 2026-11-12.)

### Change log

- 2026-11-11: first version (sections A to F), then split into three parts and added sections L and R, the maintenance rules and this log.
- 2026-11-12: added section N (limitation notices N1 to N10), which the Related column already referred to.
- 2026-12-16: B2 updated and A27 added. Owner decision to build W4-09 (portability-off arithmetic) and W4-10 (survivor start policy) ahead of the W0-04 estate-attorney and benefits-counselor answers. Default plans are unchanged.

## 2. Rental property tax rules

Source: `documentation/archive/reference/RENTAL_TAX_RULES.md` (archived; merged here 2026-11-28).

> **Verification:** Verified by the household's tax preparer on 2026-10-13, against tax year 2025 rules (not 2026). The 14 constants, the Table A-6 percentages and examples R01-R24 are covered. The 2026 values (the app's reference tax year) must be re-checked at the next annual tax update (see `OPERATIONS_RUNBOOK.md`). The feature stays default OFF.

Status: **verified and in use.** Reviewed by the household's tax preparer on 2026-10-13 (see the verification note above); the engine integration (WP12.2 and later H1 to H6) is merged.
Design: `documentation/archive/superpowers/specs/2026-10-05-rental-property-module-design.md` sections 1, 2 and 4.

| What | Where |
|---|---|
| Pure functions (no I/O, no engine imports) | `src/rental_tax.py` |
| Constants (dated rows, `status` = `legislated`) | `reference_src/tax_law_v10.json`, carried into `src/reference/reference.db` |
| Worked examples (inputs and expected outputs) | `tests/fixtures/irs_style_examples.json` -> `rental_property_examples` |
| Tests | `tests/test_rental_tax_core_unit.py` (every example ID below must appear in this file) |

The rules here are wired into the projection (`src/projection_stages/rental_property.py`, with the parse
boundary and home-conversion hooks). Amounts are unrounded dollars (tax forms round to whole dollars).

### 1. Constants

All read through `rental_tax_constants(dataset, year, filing_status, mfs_lived_apart_all_year=...)` from the
tax-law dataset. A filing status without its own row uses the MFJ row (the dataset's lookup rule).

The authoritative values (MFJ, Single or HOH, and MFS where it differs) are the dated rows in
`reference_src/tax_law_v10.json`, carried into `src/reference/reference.db`; this note does not repeat them, so
there is one place to update. The rows are: `residential_rental_recovery_years` (IRC 168(c); Pub. 946 Table A-6),
`passive_rental_special_allowance`, `passive_rental_special_allowance_mfs_not_living_apart`,
`passive_rental_phaseout_start`, `passive_rental_phaseout_rate` (IRC 469(i)), `unrecaptured_1250_max_rate`
(IRC 1(h)), `section_121_exclusion`, `section_121_required_days` and `section_121_lookback_years` (IRC 121).

The values are statutory and not indexed for inflation. They were entered from the statute as recalled, not
re-checked against the primary source; each row's `source` says so.

### 2. Rules

**Depreciation (`macrs_mid_month_percentages`, `annual_depreciation`, `accumulated_depreciation`).**
Residential rental property is depreciated straight line over 27.5 years with the mid-month convention: it is
treated as placed in service, and as sold, in the middle of the month. The function rebuilds the
Pub. 946 Table A-6 column for the placed-in-service month: year 1 = (12 - month + 0.5) / 12 / 27.5, and
each later year = unrecovered percentage / remaining recovery period, rounded to 3 decimals. This gives the
published table exactly: 3.636% in years 2-9, 3.637% and 3.636% alternating from year 10, and a short last
year (year 28 for months 1-6, year 29 for months 7-12). Each column sums to 100%. Basis x percentage gives
the deduction. In the **sale year** the deduction is the full-year amount x (sale month - 0.5) / 12. In the
final, already short, year it is capped at that year's table amount. If the property is sold in the year it
was placed in service, the deduction is (sale month - placed month) / 12 of a full year. Each **capital
improvement** is its own asset, depreciated from its own placed-in-service year and month
(`DepreciableAsset`, `property_depreciation`). Depreciation is "allowed or allowable", so it accrues in loss
years too.

**Depreciable basis.** Purchased: (price + capitalized closing costs) x (1 - land share). Converted home:
lesser of fair market value and adjusted basis on the conversion date, x (1 - land share).

**Schedule E (`schedule_e_net`).** Gross rent x (1 - vacancy) - operating expenses - mortgage interest -
depreciation. A negative result is a loss.

**Passive-activity loss limit (`special_allowance`, `apply_passive_loss_limits`).** This follows the
Form 8582 order:
1. Each property's overall result = this year's Schedule E net + gain on its sale this year - loss carried in.
2. A property sold in full (fully taxable, unrelated buyer) with an overall loss: the whole loss, including
   the carryforward, is allowed (released, IRC 469(g)).
3. A property with an overall gain: all its own losses are allowed, and its net gain is passive income. A sale
   gain counts as passive income here only. It still reaches AGI through the capital-gain path.
4. Overall losses are allowed up to passive income plus the **special allowance**. The allowance is
   25,000 - 50% x (MAGI - 100,000), never below 0, so it is 0 at MAGI 150,000. It needs active participation.
   It is limited to the net loss of the active-participation properties and to the overall net loss
   (Form 8582 line 4).
   For **married filing separately** the figures are 12,500 and 50,000 (0 at 75,000), but only if the spouses
   lived apart all year. Otherwise the allowance is 0.
5. The allowance used is shared among active-participation loss properties in proportion to their losses
   (Worksheet 4). Passive income is then shared among all loss properties in proportion to their remaining
   loss (Worksheet 5). Whatever is not allowed is **suspended** and carried forward per property.
The caller supplies MAGI for this rule. It must be computed before passive losses: AGI without passive
losses, taxable Social Security, IRA deductions and similar items (Pub. 925).

**Sale (`rental_sale`, `split_sale_gain`, `unrecaptured_1250_tax`).** Amount realized = price - selling
costs. Adjusted basis = cost basis (land included) + improvements - accumulated depreciation. Gain = amount
realized - adjusted basis. **Unrecaptured section 1250 gain** = min(gain, accumulated depreciation). It is
taxed at ordinary rates, capped at 25%: stacked on top of ordinary taxable income, each dollar is taxed at the
lower of its bracket rate and 25%. The rest of the gain is section 1231 gain, treated as long-term capital
gain. A loss is a section 1231 loss, which is ordinary.
**Converted home with a loss:** the loss is measured from the lesser of value and adjusted basis on the
conversion date (dual basis). A sale price between the two bases gives neither gain nor loss.

**Section 121 for converted homes only (`section_121_two_of_five`, `section_121_converted_home`).** The home
qualifies if it was owned for at least 730 days and used as the principal residence for at least 730 days
within the 5 years ending on the sale date. The two periods do not have to overlap. Gain equal to the
depreciation taken is never excluded: it is unrecaptured 1250 gain. The exclusion (250,000; 500,000 MFJ)
applies to the rest of the gain, and any gain above that is long-term capital gain. If the test fails, the
whole gain is taxable. Nonqualified use does not apply, because rental use after the last residence use is
not nonqualified use (IRC 121(b)(5)(C)(ii)(I)). Every other home sale in a plan is computed as today.

### 3. Worked examples

Inputs and expected outputs are the fixture cases, and the tests assert every one. "MFJ 2026" means the 2026
constants above.

| ID | Rule | Inputs | Expected | Source |
|---|---|---|---|---|
| R01 | Table A-6 year 1 | placed month 1 / 2 / 3 / 4 / 5 / 6 / 7 / 8 / 9 / 10 / 11 / 12 | 3.485 / 3.182 / 2.879 / 2.576 / 2.273 / 1.970 / 1.667 / 1.364 / 1.061 / 0.758 / 0.455 / 0.152 % | Pub. 946 Table A-6 |
| R02 | Table A-6 later years | (month, year): (1,2) (12,9) (1,10) (6,10) (7,10) (12,10) (1,11) (7,11) (1,28) (6,28) (7,28) (12,28) (7,29) (12,29) | 3.636, 3.636, 3.637, 3.637, 3.636, 3.636, 3.636, 3.637, 1.970, 3.485, 3.636, 3.636, 0.152, 1.667 % | Pub. 946 Table A-6 |
| R03 | Building depreciation | basis 288,000, placed June 2026; years 2026, 2027 | 5,673.60 (1.970%); 10,471.68 (3.636%) | Pub. 946 Table A-6 |
| R04 | Improvement from its own year | roof 27,500 placed Oct 2028; year 2028 | 208.45 (0.758%); building + roof 2028 = 10,680.13 | Pub. 527 ch. 4; Pub. 946 Table A-6 |
| R05 | Sale-year depreciation | R03 building sold March 2031 (recovery year 6) | 2031: 288,000 x 3.636% x 2.5/12 = 2,181.60; accumulated 2026-2031 = 49,741.92 | Pub. 946 ch. 4 "Dispositions" |
| R06 | End of recovery | basis 100,000 placed Jan 2026; years 2053, 2054 | 1,970.00 (year 28); 0 (fully recovered) | Pub. 946 Table A-6 |
| R07 | Schedule E | rent 30,000, vacancy 5%, opex 9,000, interest 12,000, depreciation 10,471.68 | -2,971.68 (loss) | Pub. 527 ch. 3-4; Schedule E |
| R08 | Purchased basis | price 350,000 + closing 10,000, land 20% | 288,000 | Pub. 527 ch. 4; Pub. 551 |
| R09 | Converted-home basis | adjusted basis 340,000, land 25%; value 320,000 / value 450,000 | 240,000 (value lower) / 255,000 (adjusted basis lower) | Pub. 527 ch. 4 "Property Changed to Rental Use"; Reg. 1.168(i)-4(b) |
| R10 | Allowance phase-out | MFJ MAGI 90k / 100k / 125k / 130k / 150k / 175k; Single 125k | 25,000 / 25,000 / 12,500 / 10,000 / 0 / 0; 12,500 | IRC 469(i)(2)-(3); Form 8582 lines 5-8 |
| R11 | MFS allowance | lived apart, MAGI 50k / 60k / 75k; lived together, MAGI 40k | 12,500 / 7,500 / 0; 0 | IRC 469(i)(5) |
| R12 | Loss limit, one property | loss 20,000, MFJ MAGI 100k / 125k / 150k | allowed 20,000 / 12,500 / 0; suspended 0 / 7,500 / 20,000 | IRC 469(i); Form 8582 |
| R13 | Loss limit, MFS | loss 20,000; lived apart MAGI 60k; lived together MAGI 40k | allowed 7,500, suspended 12,500; allowed 0, suspended 20,000 | IRC 469(i)(5); Form 8582 |
| R14 | Passive income first, then allowance | A loss 30,000, B income 10,000, MFJ MAGI 130k | allowance 10,000; A allowed 20,000, suspended 10,000; net to AGI -10,000 | Form 8582 lines 1-10, 15-16 |
| R15 | Carryforward vs own income | A income 4,000, carried 10,000, MAGI 160k | Schedule E to AGI 0; suspended 6,000 | IRC 469(b); Form 8582 Worksheet 1 col. (c) |
| R16 | Release at full sale | A loss 2,000 + carried 18,000, sold in full, MAGI 200k | allowed 20,000 (released), suspended 0 | IRC 469(g)(1)(A); Pub. 925 |
| R17 | Sale gain is passive income | A sold: gain 50,000, loss 2,000, carried 18,000; C loss 12,000; MAGI 200k | A Schedule E -20,000; C allowed 12,000; nothing suspended; net to AGI -32,000 | Reg. 1.469-2T(c)(2); Form 8582 line 1a |
| R18 | Gain above depreciation | price 500,000, selling 30,000, cost 360,000, improvements 27,500, depreciation 60,000 | realized 470,000; adjusted basis 327,500; gain 142,500 = 1250 gain 60,000 + LTCG 82,500 | IRC 1001, 1016, 1(h)(6); Pub. 544 ch. 3; Form 4797 |
| R19 | Gain below depreciation | same, price 380,000, selling 22,800 | gain 29,700 = 1250 gain 29,700, LTCG 0 | IRC 1(h)(6) |
| R20 | Loss | same, price 320,000, selling 20,000 | loss 27,500, section 1231 ordinary | IRC 1231(a)(2); Pub. 544 ch. 3 |
| R21 | Converted home, dual basis | cost 340,000, loss basis 320,000, depreciation 20,000; realized 310,000 / 280,000 | 0 (between the bases) / loss 20,000 | Reg. 1.165-9(b)(2); Pub. 551 |
| R22 | Tax on 1250 gain (MFJ 2026 brackets) | 60,000 on top of 380,000; 20,000 on top of 90,000 | 23,550 x 24% + 36,450 x 25% = 14,764.50; 10,800 x 12% + 9,200 x 22% = 3,320 | IRC 1(h)(1)(E); Schedule D Tax Worksheet |
| R23 | Two-of-five test | owned and lived in 1 Jan 2015 - 1 Jan 2024; sold 30 Jun 2026 / 30 Jun 2027 / 1 Jan 2027 / 2 Jan 2027 | passes (915 days) / fails (550) / passes (730) / fails (729) | IRC 121(a); Reg. 1.121-1(c)(1); Pub. 523 |
| R24 | 121 with depreciation | gain 300,000, depreciation 25,000; MFJ passes / Single passes / fails | 1250 gain 25,000 in each case; excluded 275,000, LTCG 0 / excluded 250,000, LTCG 25,000 / excluded 0, LTCG 275,000 | IRC 121(b), 121(d)(6); Pub. 523 |

The examples are IRS-style: they apply the cited rules to round numbers. They are not copied from IRS
publications. The Table A-6 cells (R01, R02, R06) are the published percentages.

### 4. Assumptions and simplifications

1. Tables, not a formula: depreciation uses the Table A-6 percentages, rounded to 3 decimals as published.
   The unrounded formula would differ by under $1 a year on a $300,000 basis.
2. The sale month and the improvement placed-in-service months come from the caller. The data model has no
   month for improvements yet (WP12.3 decides the default).
3. One land share is used for both the value and the adjusted basis of a converted home. The land part of
   fair market value and of cost are not separated.
4. Only a sale of the whole property, fully taxable to an unrelated buyer, releases suspended losses. There
   are no partial sales, installment sales, related-party sales, gifts, deaths or 1031 exchanges.
5. Other passive activities are not modeled, except as an optional amount of other passive income (no other
   passive losses). Passive credits, the commercial revitalization deduction and former passive activities
   are out of scope.
6. Active participation is a yes/no input per property. Real-estate-professional status, short-term rentals
   (average stay of 7 days or less) and personal use of a dwelling unit (IRC 280A) are out of scope.
7. MAGI for the allowance is a caller input. The Roth-conversion circularity is handled in WP12.2 (design
   section 4).
8. All depreciation is treated as taken after 6 May 1997 (relevant to 121(d)(6)). Only straight line, so there
   is no section 1250 "additional depreciation" recaptured as ordinary income.
9. A section 1231 loss is treated as ordinary in the sale year. The 5-year section 1231 loss lookback
   (1231(c)) and netting with other 1231 gains are not modeled.
10. Section 121 for converted homes: MFJ gets 500,000 when the home qualifies. This does not check that both
    spouses used the home, that either spouse owned it, or the once-in-two-years rule. Reduced exclusions for
    unforeseen circumstances and military or other suspensions of the 5-year period are not modeled. There is
    no nonqualified-use proration, because no rental use before residence use is modeled.
11. State tax follows the design: all of the sale gain is ordinary for state purposes (WP12.2). No
    state-specific passive rules.
12. Amounts are not rounded to whole dollars.

### 5. Open questions for the owner / tax preparer (all answered: see section 6)

1. **MFS default (answered, section 6 item 1):** if a plan says MFS but not whether the spouses lived apart all year, the code assumes
   they lived together, so the allowance is 0. Is that the right default, or should it be a plan field?
2. **Improvement month (answered, section 6 item 2):** improvements have no month in the data model. Which default: mid-year (July),
   January, or a new field?
3. **Sale month (answered, section 6 item 2):** which month should the engine assume for a sale year (design R section 3 has only a sale
   year)? It sets the sale-year depreciation and the two-of-five window.
4. **Converted home dates (answered, section 7):** for the two-of-five test, should the engine take move-out as 1 January of the
   conversion year and the sale as the assumed sale month? (R23 shows a home converted 1 Jan 2024 passes if
   sold by 1 Jan 2027.)
5. **Land share at conversion (answered, section 6 item 3):** is one land share good enough, or should the value at conversion carry its
   own land value?
6. **Passive income from other sources (not recorded as answered here; see `other_passive_income` in Plan Data):** does the household have other passive activities (K-1s) that
   should feed `other_passive_income`?
7. **Constants check (answered, section 6 item 5):** please confirm the statutory figures in section 1 against the current IRC, Form 8582
   instructions and Pub. 527 / 925 / 946 / 523. (Done: see the verification record at the top.)

### 6. Owner decisions (2026-10-13)
1. MFS with unknown living-apart status: assume lived together, allowance $0; a household input is added in 12.4.
2. Improvements, sale and conversion without a month: mid-year (month 7) until 12.4 adds month fields; disclose in the UI later.
3. Converted home: one land share for both value and basis.
4. Reference goldens may be re-recorded for additions-only changes, reviewed in the PR.
5. Verified by the household's tax preparer on 2026-10-13, against tax year 2025 rules (not 2026). A correction lands as a small commit.

### 7. Added in 12.3 (simplifications)
- Converted home: ownership/residence start defaults to January, five years before the conversion; conversion and sale dates are the 1st of the month.
- Converted-home sale year and price are the plan's `home_sale_yr` / `home_sale_px`.
- First-death step-up: the converted sale uses the stepped-up gain basis; the loss basis is not stepped up.
- Estate sale after conversion keeps the step-up (no gain) and drops suspended losses (IRC 469(g)(2) would allow part).
- Shifted carrying costs: mortgage payment, real-estate tax, budget utilities/maintenance/other. Improvement lumps stay personal.
- Later built (H2 to H6, see section 9): owner split, death handling, sale-proceeds split, back to personal use and the loan link to a Liabilities row.

### 8. Workbook (12.7)
New sheet `40. Rental Properties` (section 1 Reports, after Balance Sheet; letter computed per build, `1E` when on), present **only while `rental_property_income` is on**. Sections: A summary by year; B by property and year (collapsible rows); C depreciation schedule; D passive-loss ledger; E sale analysis; F metrics; G assumptions and warnings (this document's sections 4-7 in plain words, constants quoted from the reference data in force). Code: `src/reporting/rental_report_data.py` (figures), `src/reporting/sheets_rental.py` (layout).
- Rental lines (also only when on): Executive Summary block; Cash Flow columns `Rental Cash (net)` (income group) and `Rental Sale Tax` (tax group), so Σ Income and the cash bridge foot; Net Worth `Rental Equity`; Balance Sheet rental value (assets) and rental mortgages (liabilities); Lifetime Taxes columns `Rental Schedule E in AGI` and `Rental Sale Tax`; Charts: `Rental Cash` income series, `Rental Net Cost` and `Rental Sale Tax` spending series, and a Rental Properties chart (net cash flow, Schedule E added to AGI, equity).
- Per-property Schedule E after the passive limit = net Schedule E - opening carryforward + closing carryforward (sums to the plan figure). Accumulated depreciation before the plan start is recomputed from the placed-in-service dates.
- Estimates (labelled on the sheet): estimated tax effect = Schedule E added to AGI x the year's `effective_marginal_rate` (federal, Social Security inclusion, NIIT; no state); tax on the 1250 gain at a sale = gain x the lesser of that rate and 25%; federal and state tax on the long-term part come from the tax stages. The after-tax hold-to-sale return is an annual IRR (not for a converted home). Years after the last rental activity are not listed.
- The plan-file revision (`PlanStore.revision()`), the plan state and the build input fingerprint include the rental tables, so editing a rental marks the last build stale; a plan with no rental keeps its old revision.

### 9. Built extensions H2 to H6

The design material for the five built extensions moved to `documentation/archive/superpowers/specs/2026-10-13-rental-property-h2-h6-extensions-design.md` (its section numbers are the original 9 to 13):

- H2 (section 9): link a rental to an existing liability.
- H3 (section 10): personal-use reversion (rent, then move back in).
- H4 (section 11): owner split between spouses and the sale-proceeds split.
- H5 (section 12): death handling (step-up, depreciation restart, IRC 469(g)(2) release).
- H6 (section 13): optimizer search "rent out, then sell in year X".

## 3. Capital gains from sales in AGI, MAGI and IRMAA MAGI

Source: `documentation/archive/reference/CAPITAL_GAINS_IN_AGI.md` (archived; merged here 2026-11-28).

Status (WI-024 phase 1, 2026-10-20): **investment-sale gains now count in IRMAA MAGI** (net realized brokerage gain after loss usage, read by the two-year lookback; see section 6). Phase 2 (WI-024, 2026-10-20) is also done: brokerage gains now count in NIIT MAGI (inside the cascade fixed-point loop), ACA MAGI and Social Security taxation. Plain-language summary: `documentation/reference/release_notes/2026-10-engine-tax-correctness.md`.

Status: **approved 2026-10-13** (scope: home and rental sales only; other AGI-keyed rules stay as they are; sale-year vs lookback confirmed) and implemented. No golden value moved (no sale in any golden).
Rental constants were verified against 2025 rules by the household's tax preparer on 2026-10-13; this note
adds no new constants. Companion to `RENTAL_TAX_RULES.md` (section 4, the "excluded" simplification).

### 1. Before this change (the gap, for home and rental sales)

> Historical. This section describes the behaviour before H1 was implemented. For home and rental
> sales the engine now adds the taxable gain to AGI, NIIT MAGI and IRMAA MAGI
> (`src/projection_stages/deterministic_engine.py`, `sale_gain_in_agi`). The same gap **still exists** for
> gains realised by selling investments in taxable accounts (the withdrawal cascade's `ltcg_gain`, see
> section 5, decision 1), until that follow-up is built.

Before H1 the engine taxed the gain on a home sale or a rental sale as long-term capital gain (LTCG) in a separate
step (`resolve_home_sale_gain_tax`, `rental_property.apply_sale_tax`). That gain is **not** added to the
year's AGI. Everything that keys off AGI or MAGI therefore sees too little income in the sale year:

| What | Before H1 (home and rental sales) | Law |
|---|---|---|
| Reported AGI (sheets, `agi` column) | ordinary income only | Form 1040 line 11 includes the taxable gain (Schedule D) |
| IRMAA MAGI (`irmaa_magi_current`, read two years later) | AGI + tax-exempt interest, no gain | MAGI = AGI + tax-exempt interest; the gain is in AGI (42 USC 1395r(i); 20 CFR 418.1115) |
| NIIT threshold test (`niit_tax(nii, magi)`) | gain is in NII but not in MAGI, so NIIT is too low | IRC 1411(a)(1): 3.8% x lesser of NII and (MAGI - threshold) |
| Passive-loss phase-out MAGI, ACA MAGI, Social Security taxation | not touched | see section 5 |

Not an issue and unchanged: ordinary tax (the LTCG is stacked on ordinary taxable income and taxed once),
unrecaptured section 1250 gain on a rental sale (already inside ordinary income), a section 1231 loss
(already ordinary).

### 2. The rule

For every sale of the home or of a rental property in year Y:

`gain in AGI` = the **taxable** long-term gain after the section 121 exclusion
(`HomeSaleEconomics.taxable_gain`, plus the LTCG part of a rental sale). It excludes the section 121
excluded amount and the unrecaptured 1250 gain (already ordinary).

* Reported AGI(Y) = ordinary AGI(Y) + gain. The engine keeps the ordinary figure as `agi_ordinary` and uses
  it for the bracket maths (taxable income, std/itemized deduction, ordinary tax), so nothing is taxed twice.
* IRMAA MAGI(Y) = AGI(Y) + tax-exempt interest, now including the gain. The surcharge is assessed on the
  MAGI of the return filed **two years earlier**, so the gain raises the IRMAA tier in **Y+2** (the existing
  lookback, `core.irmaa_lookback_magi_and_filing`). Year Y and Y+1 premiums are unchanged by the sale.
* NIIT(Y) = 3.8% x min(NII incl. the gain, MAGI incl. the gain - threshold). Section 121 excluded gain is not
  NII (IRC 1411(c)(4)); only the taxable gain is.
* Roth-conversion and withdrawal sizing already read `irmaa_magi_current`, so they now see the sale-year
  income and react (the later-year moves in the report are that ripple).

### 3. Worked examples (MFJ, 2026 base-year IRMAA tiers 218k / 274k / 342k / 410k / 750k, NIIT threshold 250k)

| # | Inputs | Before | After | Rule |
|---|---|---|---|---|
| X1 | Home sale, gain 900,000, section 121 MFJ 500,000, ordinary AGI 200,000, other NII 0 | AGI 200,000; MAGI 200,000; NIIT 0; Y+2 tier 0 | taxable gain 400,000; AGI 600,000; NIIT 3.8% x min(400,000, 350,000) = 13,300; Y+2 MAGI 600,000 = tier 4 (410k to 750k) | IRC 61, 121, 1411; 20 CFR 418.1115 |
| X2 | Same but gain 480,000 (fully excluded) | no change | no change: taxable gain 0, nothing enters AGI | IRC 121(a) |
| X3 | Rental sale, gain 300,000 of which depreciation 25,000, ordinary AGI 150,000 | AGI 175,000 (1250 gain only) | AGI 175,000 + 275,000 LTCG = 450,000; Y+2 tier 4 | IRC 1(h)(6), 1250 |
| X4 | Rental sale at a loss | section 1231 loss in AGI | unchanged | IRC 1231 |
| X5 | Sale in 2029 | IRMAA tier in 2031 based on 2029 MAGI without the gain | 2031 uses 2029 MAGI with the gain; 2029 and 2030 premiums unchanged | 20 CFR 418.1115 |
| X6 | MFJ sale in year Y, one spouse dies in Y+1 | survivor Y+2 assessed on joint MAGI of Y vs MFJ table | same lookback, gain included | existing FIN-009 rule |

The fixtures below (section 4) reproduce X1 and X5: converted-home / home sale 2029 gives taxable gain
345,000 (AGI 296,000 to 641,000, NIIT 1,748 to 14,858 = +3.8% x 345,000, Y+2 tier 1 to 4).

### 4. Before / after (fixtures; engine run, `tools/h1_before_after.py`)

Frozen sample plan and demo plan: **no sale in either plan (home_sale_year 0, rental off): 0 moved numbers**;
`tools/golden_compare.py compare` stays green. Sale-year numbers move only in plans with a sale.

| Scenario | Moved cells | Sale-year change | IRMAA effect |
|---|---|---|---|
| home_sale_2029 (sample plan, home sold 2029) | 8 agi, 8 irmaa_magi_current, 25 niit, 28 total_tax, 6 irmaa_magi_used, 1 irmaa, 1 irmaa_tier, ... | AGI 296,000 to 641,000; NIIT 1,748 to 14,858; total tax +13,168 | 2031 tier 1 to 4, surcharge 2,916 to 16,126 |
| home_sale_2045 (home sold 2045) | 6 agi, 8 niit, 12 total_tax, 4 irmaa_magi_used, 1 irmaa, 1 irmaa_tier, ... | AGI 438,000 to 783,000; NIIT 7,144 to 15,332 | 2047 tier 1 to 4, surcharge 6,451 to 35,566 |
| converted_passes (convert 2027, sold 2029, passes 2-of-5) | same sale-year pattern | AGI 296,000 to 641,000 | 2031 tier 1 to 4 |
| converted_fails (sold 2033, fails 2-of-5, no exclusion) | 16 agi, 14 irmaa_magi_used, 24 total_tax | AGI 377,590 to 1,222,590 (+845,000); NIIT 4,848 to 36,958; total tax +32,486 | 2035 tier 2 to 5, surcharge 8,890 to 21,367 |
| rental_sale_recapture (rental sold 2035) | 7 agi, 21 total_tax | AGI 381,675 to 546,094 | 2037 tier 2 to 4, surcharge 9,806 to 21,595 |
| owner_shaped (converted home sold 2029 + rental sold 2035) | 25 agi, 28 total_tax | both sale years as above | 2031 tier 1 to 4; 2037 tier 2 to 4 |

Every moved cell for the fixtures is listed by scenario, year and column in `documentation/archive/reference/H1_BEFORE_AFTER_FIXTURES.txt`
(archived; columns: agi, irmaa_magi_current, irmaa_magi_used, irmaa_tier, irmaa, niit, fed_tax,
state_tax, ltcg_gain, total_tax, taxable_inc). Later-year changes of a few hundred dollars come from the
optimizer re-sizing conversions and withdrawals once the sale-year MAGI is higher.
The same counts for the golden workbook sheets are recorded in
`GOLDEN_MASTER_CHANGELOG.md`; for the owner's real plan only counts and column names were reported.

### 5. Decisions (answered 2026-10-13: 1 home and rental sales only, 2 stay as they are, 3 confirmed)

The questions below are kept as asked; the answers are in the heading and in sections 6 and 7. Where an item says "Proposed" or "Recommendation", read it as the question that was put to the owner.

1. **Scope.** Proposed: home sales and rental sales (the owner's decision). The same gap exists for LTCG
   realised by selling investments in taxable accounts (the cascade's `ltcg_gain`): that gain is also missing
   from AGI, MAGI and the NIIT threshold test. Fixing it moves **every** plan with taxable withdrawals,
   including the frozen sample and demo goldens. Recommendation: do it as a separate follow-up PR so this
   one stays reviewable; say if you want it folded in.
2. **Other AGI-keyed rules.** Proposed to leave unchanged in this PR and list as known simplifications:
   Social Security taxable share (gain belongs in provisional income), ACA premium credit MAGI, the
   passive-loss allowance phase-out MAGI, senior-bonus and student-loan phase-outs, medical 7.5% floor.
   Each would move more numbers; say which you want.
3. **Sale year vs lookback.** Confirm the reading in section 2: IRMAA is assessed two years after (no change
   to Y or Y+1), and the existing "first two plan years use the current year" fallback is unchanged.
4. **State tax.** Unchanged (rental design already taxes the whole gain as ordinary for state purposes; home
   gain state treatment is as today).

Not in scope: section 121 partial exclusions, installment sales, gifts, deaths (H5).

### 6. WI-024 phase 1: brokerage gains in IRMAA MAGI (FIN-001)

The net gain realized by selling taxable holdings in the withdrawal cascade (cascade `ltcg_gain` less capital-loss usage against gains, less the home/rental sale gain already added in H1) is added to `irmaa_magi_current` after the cascade settles (`deterministic_engine.py`, after Priority 4b); recorded on the row as `brokerage_gain_in_irmaa_magi`. Reported AGI, NIIT MAGI, ACA MAGI and Social Security taxation are unchanged (phase 2). The lookback already uses the prior return's own filing status (`irmaa_lookback_magi_and_filing`).

Closed form (`tests/test_wi024_irmaa_magi_brokerage_gain_regression.py`): MFJ, 2026 AGI 200,000 plus a 50,000 brokerage gain gives IRMAA MAGI 250,000; the 2028 tier-1 threshold is 218,000 x 1.025^3 = 234,762, rounded to 2,000 = 234,000, so 2028 is tier 1 (without the gain: tier 0).

Frozen sample plan: financial outputs do not move (terminal NW, lifetime tax, Roth conversions, lifetime IRMAA 86,777.60, every KPI and every IRMAA tier unchanged). Only 16 diagnostic cells per column change: `irmaa_magi_current`, `irmaa_magi_used` and the new `brokerage_gain_in_irmaa_magi` (largest shift +9,855 in 2027 into the 2029 lookback). The golden pins therefore hold; the phase-golden row baseline, which records those diagnostic cells, is stale for them.

### 7. State income tax on capital gains (2026-10-29)

Decision 4 above left state tax "as today", and today was wrong: the stage-9 state base
(`roth_conversion_and_agi_tax.py`, `investment_inc = note_int + portfolio_ordinary + portfolio_qualified`) never
carried a capital gain, and the cascade added only federal LTCG and NIIT. So in a state that taxes gains
(Illinois, 4.95% flat) every simulated taxable sale, every home-sale gain and every realized-ledger gain was
taxed federally only. Only a rental sale's long-term gain was state-taxed (`rental_property.apply_sale_tax`).

The investment-tax cascade now adds state tax on the year's net gain (losses netted first, rental long-term gain
excluded because the rental stage already taxed it), stacked on the stage-9 investment income plus that rental
gain, inside the same fixed point as LTCG/NIIT so the extra draw that pays it is funded. Row field
`state_tax_on_capital_gains`; it is a fixed addend in every later `total_tax_pre_niit` recombination and shows
under `state` in the cash-flow tax itemization. `row['state_tax']` stays the ordinary-income state tax.
Simplification: for graduated states the gain is stacked on the pre-Priority-3 ordinary base (same as the
rental adjustment). Tests: `tests/test_state_tax_on_capital_gains_engine_unit.py`.

## 4. Roth conversion modeling guide

Source: `documentation/archive/reference/roth_conversion_modeling_guide.md` (archived; merged here 2026-11-28).

### Executive Summary

Roth conversion modeling is a quantitative financial planning technique used to determine whether—and to what extent—converting pre-tax retirement assets (Traditional IRA / 401(k)) into post-tax Roth assets is wealth-maximizing over a client's multi-decade horizon. 

This guide consolidates core concepts, mathematical principles, model parameter recommendations, heir tax mechanics, and additional influential financial variables into a unified reference document.

---

### 1. Conceptual Framework & Tax Rate Arbitrage

The foundation of any Roth conversion analysis rests on three core economic mechanisms:

#### A. Tax Rate Arbitrage Delta
The primary mathematical driver of conversion benefit is the differential between the marginal tax rate paid today on the converted amount versus the expected marginal tax rate paid on future distributions in retirement:

$$\text{Tax Arbitrage Delta} = \text{Current Marginal Rate} - \text{Expected Retirement Marginal Rate}$$

* **Delta > 0 (Current Rate > Future Rate):** Traditional pre-tax growth is generally mathematically superior.
* **Delta < 0 (Current Rate < Future Rate):** Roth conversion is mathematically superior.
* **Delta = 0 (Current Rate = Future Rate):** Roth and Traditional yield identical after-tax terminal wealth **if conversion taxes are paid from the IRA**. However, if taxes are paid from **taxable cash**, Roth wins due to the expansion of tax-sheltered capacity.

#### B. Tax Discount Rate Mechanics
The **Tax Discount Rate** adjusts or discounts future tax liabilities and tax savings back to present value. It accounts for:
1. **Time Value of Money & Opportunity Cost:** The rate of return foregone by paying tax dollars to the IRS today rather than keeping them invested.
2. **Legislative & Policy Risk:** Potential future changes in tax law, means-testing, or new surcharges.

#### C. General Discount Rate Rules of Thumb
* **10%–12% Current Federal Bracket:** **0% Discount Needed.** Roth is almost universally optimal due to historically low tax brackets.
* **22%–24% Current Federal Bracket:** **5%–10% Policy Haircut / Hurdle.** Neutral zone requiring detailed multi-year income modeling.
* **32%+ Current Federal Bracket:** **10%+ Discount on Roth Value.** Pre-tax deductions are preferred unless tactical conversions occur in gap years (e.g., early retirement prior to Social Security / RMDs).

---

### 2. Model Parameter Recommendations

For a baseline profile with a **22%–24% current tax bracket**, **equal or higher expected future tax brackets**, a **long time horizon (15+ years)**, a **policy-neutral stance**, and a **balanced legacy goal**, the following configuration parameters should be used:

| Model Parameter | Recommended Value / Setting | Operational Meaning in Financial Model |
| :--- | :--- | :--- |
| **Tax Discount Rate** | **6.5% – 7.0% Nominal** *(or 4.0% – 5.0% Real)* | Set equal to expected long-term portfolio return ($g$). Ensures that when $T_{\text{current}} \le T_{\text{future}}$, the model recognizes the compounding value of locking in current rates. |
| **Optimize Lifetime Tax Rate** | **24.0% Marginal Rate Ceiling** *(Weight: 0.80 – 1.00)* | Directs the solver to "fill up" the 22% and 24% marginal federal brackets each year prior to RMD onset (e.g., ages 60–75) to prevent future spike into 32%+ brackets. |
| **Optimize Terminal Rate** | **0.50 Weight** *(Moderate Priority)* | Balances lifetime retirement consumption with maximizing tax-free terminal net worth passed to heirs (factoring in the SECURE Act 10-Year Rule). |

#### Parameter Rationale & Mathematical Justification
1. **Tax Discount Rate = Portfolio Growth Rate ($g$):** When future tax rates are expected to be equal or higher, discounting future tax savings at a rate higher than portfolio growth would artificially underestimate Roth value. Setting the discount rate equal to expected portfolio return correctly captures tax-free compounding.
2. **Smoothing Lifetime Tax Rates:** Pre-tax accounts are subject to Required Minimum Distributions (RMDs) starting at age 73/75. Unplanned RMDs combined with Social Security can push retirees into significantly higher effective tax brackets. Converting aggressively up to the 24% bracket ceiling flattens the lifetime tax curve.
3. **Terminal Net Worth Weighting:** Roth dollars left in an estate carry a tax premium over Traditional IRA dollars because heirs inherit them 100% tax-free.

---

### 3. Heir Tax Mechanics & Inherited Account Rules

 Roth conversion decisions must factor in how inherited accounts are treated under tax law.

#### Income Tax Rules for Beneficiaries
* **100% Tax-Free Withdrawals:** Heirs pay **$0 in federal or state income tax** on qualified distributions from an inherited Roth account.
* **The 5-Year Requirement:** The original account owner must have established and funded their first Roth IRA at least **5 years prior** to any distribution for earnings to be distributed tax-free. (Principal/contributions are always distributed tax-free).
* **Estate Tax vs. Income Tax:** While exempt from income tax, the total value of a Roth account is included in the deceased owner's gross estate for estate tax evaluation (though federal estate tax exemptions remain high).

#### Distribution Timelines (SECURE Act)

| Beneficiary Category | Mandatory Distribution Rules | Strategic Implication |
| :--- | :--- | :--- |
| **Spouse Beneficiary** | Can roll inherited Roth directly into their own Roth IRA. Exempt from RMDs. | Account continues compounding tax-free for the surviving spouse's lifetime. |
| **Non-Spouse Heirs** *(Children, relatives)* | Subject to the **SECURE Act 10-Year Rule**. Must fully liquidate the account by Dec 31 of the 10th year post-death. | **No required annual distributions in years 1–9.** Heirs can allow 100% of the funds to compound tax-free for 10 full years before taking a single tax-free lump sum in Year 10. |
| **Eligible Designated Beneficiaries** *(Minor children, disabled, chronically ill)* | Exempt from 10-Year Rule. Allowed to stretch distributions over their life expectancy. | Maximizes multi-generational tax-free compounding. |

---

### 4. Influential Model Variables & Recommendations

To build a robust, institutional-grade Roth conversion model, several additional influential variables should be integrated into the planning engine:

#### Variable 1: Conversion Tax Payment Source (Taxable Cash vs. IRA Withholding)
* **Impact:** **Critical Multiplier.**
* **Mechanism:** Paying conversion taxes using funds from a taxable brokerage account preserves 100% of the converted IRA capital inside the Roth tax shield. Furthermore, it reduces the taxable brokerage account (which would otherwise generate ongoing drag from dividends and capital gains). Paying taxes out of the IRA itself severely diminishes conversion benefits and may trigger early withdrawal penalties if under age 59½.
* **Recommendation:** Set the model constraint to **pay conversion taxes exclusively from cash or taxable brokerage assets**.

#### Variable 2: Medicare Part B & D IRMAA Surcharges
* **Impact:** **High (2-Year Lookback Surcharge).**
* **Mechanism:** Income generated by a Roth conversion increases Modified Adjusted Gross Income (MAGI). Crossing Income-Related Monthly Adjustment Amount (IRMAA) thresholds increases Medicare Part B and Part D premiums for both spouses two years later.
* **Recommendation:** Map exact IRMAA tier brackets into the model and establish "bumpers" so that conversion amounts stop just below the next IRMAA cliff (e.g., $206,000 or $258,000 MAGI for married filing jointly) unless the tax bracket savings far outweigh the surcharge.

#### Variable 3: State Income Tax & Residency Arbitrage
* **Impact:** **Moderate to High.**
* **Mechanism:** State tax rates vary dramatically (0% in FL, TX, NV, WA vs. up to 13.3%+ in CA, NY, IL). 
* **Recommendation:** If the client plans to relocate to a lower-tax state in retirement, defer conversions until after the residency change is established. If remaining in a high-tax state, factor combined state + federal marginal rates into the current conversion cost analysis.

#### Variable 4: The Surviving Spouse Tax Trap (Single Filer Compression)
* **Impact:** **Very High for Married Couples.**
* **Mechanism:** Upon the death of the first spouse, the surviving spouse inherits the entire pre-tax IRA portfolio but must file taxes as a **Single Filer**. Single tax brackets are half as wide, effectively doubling the marginal tax rate on the exact same RMD income stream.
* **Recommendation:** Accelerate Roth conversions during joint filing years to protect the surviving spouse from being pushed into top-tier single tax brackets later in life.

#### Variable 5: Social Security Taxation ("Tax Torpedo")
* **Impact:** **Moderate.**
* **Mechanism:** Pre-tax IRA distributions increase Provisional Income, causing up to 85% of Social Security benefits to become taxable (creating effective marginal tax rates up to 1.85x the statutory rate). Roth withdrawals do not count toward Provisional Income.
* **Recommendation:** Model conversions in the gap years between retirement and Social Security claim age (e.g., ages 60–70) to shrink pre-tax balances before Social Security benefits begin.

#### Variable 6: Asset Location & Sequence of Returns Optimization
* **Impact:** **Moderate to High.**
* **Mechanism:** Not all dollars in an IRA should be converted equally. Asset classes with the highest expected growth rates (e.g., equities, high-beta assets) derive the greatest lifetime benefit from being placed in a Roth account.
* **Recommendation:** Integrate asset location rules into the model: convert equity-heavy sleeves to Roth first, leaving fixed income/bonds in Traditional accounts.

---

### 5. Summary Implementation Checklist

1. **Set Baseline Tax Rates:** Input federal and state marginal tax tables (accounting for scheduled TCJA sunsets).
2. **Configure Discount Rate:** Set equal to portfolio expected return (~6.5%–7.0% nominal).
3. **Establish Conversion Ceilings:** Limit conversions to the top of the 24% bracket while capping income below major Medicare IRMAA thresholds.
4. **Source Tax Payments:** Direct conversion tax payments to come from taxable cash reserves.
5. **Optimize Asset Location:** Direct high-growth equity assets into converted Roth accounts.
6. **Account for Legacy Rules:** Factor in the tax-free 10-year compounding rule for non-spouse beneficiaries under the SECURE Act.

## 5. Limitation notice wording N8 and N10

Source: `documentation/archive/reference/NOTICE_WORDING_2026-11_WAVE2.md` (archived; merged here 2026-11-28).

Status: draft. Wording is proposed by the engine maintainer and still needs the financial planner's wording review (FIN-001, FIN-005). N9 (FIN-004, Illinois estate tax) was removed in W4-01 once the attorney confirmed the method; its id is not reused. Companion to `documentation/archive/reports/SYSTEM_REVIEW_2026-10-19_WAVE1_NOTICE_WORDING.md` (N1-N7). Notices change no calculation. The registry is `src/limitation_notices.py`; a test compares the text below with it.

| ID | Finding | Severity | Shown when | Removed when |
|---|---|---|---|---|
| N8 | FIN-001 | warning | QBI is switched on and the plan has an S-corp or sole-proprietor business | W3-02 follow-up: CPA confirms specified-service status and the plan gains screens for it (limits themselves modeled in W3-02, 2026-11-11) |
| N10 | FIN-005 | info | The Existing Life Insurance module has at least one policy | W4-04: policy proceeds are integrated into the projection and estate base |
| N11 | FIN-05 | info | A pre-tax or Roth account's name says inherited, beneficiary or BDA | Reworded when the W4-05 income stream ships; removed only if inherited accounts are modeled (option A) |

**N8.** The qualified business income (QBI) deduction applies the income-threshold phase-in, the W-2 wage limit, the taxable-income cap and the 2026 minimum deduction, but treats the business as one business whose specified-service status and qualified property come from Plan Data (Cashflow, Self-Employment: qbi_sstb and qbi_ubia; the defaults are not a specified service business and no property). If your business is a specified service business (for example consulting, law, accounting or health), set qbi_sstb to TRUE: otherwise the deduction is overstated above the income threshold. Capital gains from withdrawals are not netted in the taxable-income cap. Ask a tax professional to confirm your status.

**N11.** This plan does not handle inherited IRAs or inherited Roth IRAs. If you enter one, the plan treats it as your own account and waits to take money out until you reach your own age for required withdrawals. Most people who inherit an IRA must empty it within 10 years. Some must also take money out each year. So taxes, Medicare premiums (IRMAA) and the room for Roth conversions can be wrong in those years. Ask a tax professional what you must take out each year.

**N10.** Life insurance policies entered in Plan Data are an inventory only. A death in the projection does not pay a death benefit to the survivor, and policy proceeds are not added to the estate tax calculation. Whether proceeds are part of a taxable estate depends on who owns and controls the policy; this plan does not decide that.

### Status of N8's removal condition (2026-11-12)

N8's removal condition has two parts: the CPA confirms specified-service status, and the plan gains screens for it. The first part is met (register row A1, confirmed 2026-11-11: the household is a specified service business). The notice stays, because `qbi_sstb` is still unset in the live plan (the default is FALSE), so the engine still treats the business as not specified-service. Setting the field is step 4 of the register's next steps (section F). Remove or reword N8 only after the field is set in the live plan; that was not checked here against the live file (real data), so confirm it when you set the field.

### Notes

- N10 is worded so it does not imply that every policy outside an irrevocable life insurance trust is in the estate (inclusion follows ownership and control, IRC 2042).

## 6. Professional review engagement notes

Source: `documentation/archive/reference/PROFESSIONAL_REVIEW_ENGAGEMENT_NOTES_2026-11.md` (archived; merged here 2026-11-28).

Prepared in Wave 1 (item W1-07). Starting these engagements is the plan owner's task; Claude cannot do it.
Source findings are in `documentation/archive/reports/SYSTEM_REVIEW_2026-11-10.md` (grep the finding id).
Give the professionals the rule and the question only. Do not send plan files or account numbers.

Start both engagements now. Waves 2 and 3 run in parallel with the waiting time, and the Wave 3 engine changes
(FIN-001, 002, 003, 008) and the Illinois estate-tax rewrite (FIN-004) are gated on the answers.

### 1. One CPA engagement (batch FIN-001, FIN-002, FIN-003, FIN-008, FIN-011, wash-sale W1, optional FIN-006)

| Id | What the engine does today | Question for the CPA |
|---|---|---|
| FIN-001 | QBI deduction is a flat 20% of business income, with no taxable-income cap, threshold, SSTB test or W-2 wage / UBIA limit. | Confirm the 2026 threshold and phase-in values, and whether the household business is an SSTB. Is the plan to model the 20% of (taxable income less net capital gain) cap and the W-2 wage limit correct? |
| FIN-002 | The OBBBA senior deduction phase-out is applied once to the couple's combined $12,000. | Is the $6,000 deduction and its 6% phase-out per person, so that each qualifying spouse is reduced separately? Confirm the MAGI threshold for joint filers. |
| FIN-003 | SALT deduction uses AGI x the flat state rate, which counts income Illinois does not tax. | Should SALT come from the actual state tax computed (retirement income and Social Security excluded), or from the prior-year amount paid, given cash-basis timing? |
| FIN-008 | Illinois 1.5% S-corp replacement tax is not modeled, and a code comment wrongly says it is. | Confirm the base for the replacement tax and how a pass-through entity tax election would interact. The plan will note that PTE elections are not modeled. |
| FIN-011 | Reference tables stop at 2026 and the 2027 plan year is close. | Verify the 2027 rows and the state-tax rows (the dashboard marks states as review required) when the Rev. Proc. and CMS sheet are published. |
| Wash-sale W1 | A purchase made with shares sold in the same sale is not treated as a replacement (`2026-11-09-sales-ledger-v3-design.md`, line 265). | Confirm rule W1 before release. |
| FIN-006 (optional) | Self-employed health insurance deduction is also counted as itemized medical and is not reduced by the ACA premium credit. | Confirm the Rev. Proc. 2014-41 iterative method and that SEHI should be netted out of itemized medical. |

### 2. Estate attorney (or Illinois Attorney General calculator comparison): FIN-004, FIN-007

| Id | What the engine does today | Question |
|---|---|---|
| FIN-004 | Illinois estate tax applies the old state death tax credit table to the whole estate, with no $60,000 adjustment and no limit at the federal tax over a $4M exclusion. | Confirm the Illinois method: adjusted taxable estate = taxable estate - $60,000; credit = lesser of the table amount and the tentative federal tax with a $4M exclusion; and the interrelated deduction. A quicker first step is to run the Illinois Attorney General estate tax calculator at $4.05M, $4.5M, $5M and $10M and record the results as test points. |
| FIN-007 | After the first death, the deceased spouse's unused federal exemption keeps inflating. | Confirm the portability treatment: freeze the DSUE at the first-death year's indexed amount, index only the survivor's own exclusion, assume a timely election, and say how IRC 2058 applies to the state-tax deduction. |

### 3. Questions still open with the CPA (added 2026-11-11, after the first answers)

Send the rule and the question only. The owner fills the bracketed facts; they are not stored in this file.

**QBI: is the household business a specified service trade or business (SSTB)? (sets `qbi_sstb`)**

> Our S-corporation [one-sentence description of what the business sells and who it sells to] is owned [percent] by [owner]. Under IRC 199A(d)(2) and Treas. Reg. 1.199A-5, is it an SSTB, taking into account the "reputation or skill" catch-all and the de minimis rule (10% of gross receipts when receipts are $25 million or less)?
> If we are not an SSTB today, would anything we expect to change in 2027 or later (a new service line, a change in how clients are billed, a second entity) make us one?
> For the 2026 plan year our projected taxable income before the QBI deduction is about [amount]. The 2026 threshold is $403,500 (joint) and the phase-in range ends at $553,500. Does SSTB status change our deduction at that income, or only above the threshold?
> If W-2 wages are the limiting factor, are the wages paid to the owner-employee the only wages counted, and should the plan treat the owner's S-corporation salary as the full W-2 wage base?

Why we ask: the engine only needs a yes or no (`qbi_sstb`) plus the wage and property inputs. Above the threshold a "yes" scales the deduction down to zero across the phase-in range; below it the answer changes nothing today, but the plan projects forward and income can cross the threshold in later years.

**PTE election: timing for the plan year (see `pte_election`)**

> The Illinois pass-through entity tax election was not made for 2026. (a) Confirm that it therefore cannot apply to 2026. (b) For 2027, when and how must the election be made (on a timely filed entity return, or earlier by estimated payment), and what is the deadline? (c) Is the election annual, or does it carry forward until revoked? (d) Confirm the rate and that the owner's Illinois credit equals the tax paid.

#### Answers received 2026-11-11 (relayed by the plan owner, not yet in writing from the CPA)

| # | Question | Answer |
|---|---|---|
| 1 | Business is an SSTB (and would anything make it one later) | Yes: it is an SSTB today (owner confirmed 2026-11-11) |
| 2 | Does SSTB status change the deduction at projected income | No (income is below the threshold, so it does not bind today) |
| 3 | Owner S-corp salary is the full W-2 wage base | Yes |
| 4 | PTE election cannot apply to 2026 | Correct |
| 5 | Election made on the timely-filed entity return; deadline | Yes, April 15 |
| 6 | Election is annual, not carried forward | Annual |
| 7 | 4.95% rate and owner credit equals tax paid | Yes |
| 8 | Elect PTE for 2027 | No |
| 9 | Non-itemizer charitable deduction (IRC 170(p)) as modeled | Yes |
| 10 | SEHI iterative method differs materially / premiums out of itemized medical | No change needed: keep the one-pass approximation and the itemized-medical netting as built (owner confirmed 2026-11-11) |
| 11 | Wash-sale rule W1 | Yes |

Consequences: `qbi_sstb` TRUE (set it in the app: Plan inputs, QBI); `pte_election` stays off for the 2027 plan year, and the election is an annual choice, so the plan should treat it as made year by year, not carried forward.

### Status

- [ ] CPA engaged (date, firm): ____
- [ ] Attorney or AG-calculator comparison started (date): ____
- [ ] Answers recorded and Wave 3 items unblocked: ____

The matching rows are in `documentation/reference/BACKLOG.md`.

## 7. Portfolio Draw Forecast scheduling rules

Status: describes the code as of 2026-12-03. What the feature does for the household is in
`documentation/DESIGN.md` Part B section 4.20. The forecast changes no projected number or tax. The engine
decides each year's draw from each account (cascade priority, bracket and IRMAA caps, the reserve floor,
RMDs); these rules only place those dollars in months and choose what to sell.

### 7.1 Monthly cash need

A year's need is the total the engine draws from accounts that year, less any QCD (it goes to charity), not
a separate budget of spending less income. It is spread to the cent over the months, from the current month in
the current year, or from member 1's retirement month in a year that still has salary. Estimated tax payments
and one-time purchases that name a month sit in their own months and the rest is spread; a payment month
already past is dropped. If the dated payments exceed the need they are scaled to it.

An income that starts during a year (Social Security, a month after the claim month because it pays in
arrears; a pension or annuity from its first payment month) moves need earlier: with a yearly amount *A*
starting in month *s*, each month's share changes by `A/12`, less `A/(13-s)` from month *s* on. No month goes
below zero, and the shares are rescaled to the year's need. Example: a $12,000 need and $6,000 of income
starting in July give $1,500 a month from January to June and $500 from July.

The estimate for a year is total tax less payroll tax and IRMAA, less the share taken as withheld from wages
(wages over gross income), less pension and annuity withholding (gross less net monthly payment) in years the
stream pays. A quarter is due in April, June and September, and the fourth in the following January. Example:
$46,000 total tax, $4,000 payroll tax, $2,000 IRMAA and wages of a quarter of gross income give
$40,000 x 3/4 = $30,000, or $7,500 a quarter.

### 7.2 Floor and look-ahead trigger

- Floor: years of expenses on the Liquidity Buffer row for the current year, times base spending, held flat
  over the window. If that row names a bucket other than cash, a notice says so. The year is read the way the
  engine reads it: a year before the first row takes the first row's years (up to its end year), and with no
  rows the floor is zero.
- Cash starts at the checking and savings balance, or zero if there is none.
- A draw lands at the start of month *m* when `cash < floor`, or `cash - need[m] - need[m+1] < floor`.
- Size: `floor - (cash - need over the next k months)`, rounded up to $500, where *k* is the cover months
  setting (1 to 12, default 3). No draw if there is no shortfall, so with *k* = 1 a draw lands in the month
  whose own need would breach the floor.
- The look-ahead at the end of the window reads the first month of the following year.
- Triggers are walked a year at a time. Each year starts from the cash left by the draws actually scheduled
  in the years before, so a shortfall the plan had no budget for carries into the next year's first draw.

### 7.3 Which account funds a draw

Planned QCD dollars come first, in the month of the year's first trigger (December without one); they count
toward the RMD but fill no trigger, since the money goes to charity. Each trigger is then funded from the
year's remaining budget per account: RMD dollars, then the other accounts in the order of the engine's draws
with Roth accounts last. A rule can move dollars between months, never between accounts or years.

| Rule | What the schedule does |
|---|---|
| QCD before RMD | Each member's QCD is laid over that member's IRAs with an RMD, in proportion to the RMD |
| RMD first | RMD dollars fund the earliest draws. Unused RMD goes to December. In the first RMD year (birth year plus RMD start age) it is flagged as one that may wait until April 1 of the next year (a second is then due that year) |
| Rest of the year | Budget no trigger used is drawn in December |
| Roth conversion | Listed as a December transfer, not a draw; the flag says its tax goes into the January 15 estimated payment |
| Gain harvesting | Listed in December, by account from recorded sales, otherwise as the year's total gain realized |
| Tax-loss harvesting | Listed with no month: "when the lot is below basis"; amounts as for gain harvesting, with the loss |
| Short-term to long-term | A lot the engine sold as long-term that is still short-term in the draw's month is used only if other recorded lots cannot cover the draw, then flagged "sell after <date> to keep long-term treatment" (the first anniversary of purchase) |
| 59½ | A pre-tax draw that is not an RMD or QCD, dated before the month of the 59½ date (birth date plus 59 years 6 months; the 1st of the next month if that month has no such day), moves to that month if it falls in the same year, and is flagged with the day. Otherwise it is flagged as a possible early-withdrawal penalty. The plan's exceptions apply: rule of 55 (401(k) and 403(b)), disability, and substantially equal payments that cover the year's pre-tax draws |
| Roth five-year rule | Before January 1 of the first contribution year plus five (Account Tax Basis), a draw past the entered contribution basis, counting earlier years' draws, is flagged as earnings withdrawn early. With no basis entered the flag asks for it |
| HSA | Labelled as an HSA reimbursement; it is not matched to dated expenses |

A trigger the year's remaining budget cannot cover is shown as "Not covered" in its month with "plan has no
more draws budgeted this year" and totalled by year. A shortfall under $500 on a partly funded draw is only
rounding and is not shown. The engine's amounts are never raised.

The lot sales come from the baseline run of the last build (they are saved with it while Draw Forecast is on).
A build made before that, or with the feature off, has none, and the rules that need lots do nothing.

### 7.4 Owner split

The forecast takes each account's amount from the engine and does not re-split a draw by owner. By default
the engine draws pro-rata by balance across spouses within an account type; an account order you set or an
owner draw selection policy changes that split (section 8). RMD dollars come from the owner who owes them.

### 7.5 What to sell

- **Taxable and trust accounts:** the engine's recorded lot sales for that year and account, in the engine's
  order (highest cost first, long-term preferred), laid over the year's draws. Shares are estimated for the
  first year only; later years show the fraction of the lot. A shortfall is flagged. With no recorded sales,
  the rebalancing rule below is used instead.
- **Tax-advantaged accounts** (pre-tax, Roth, HSA), where a sale has no tax effect: sell cash and money-market
  positions first. Then lower the asset class most over target to the next most over, then both together, and
  so on, with "over" measured against the household's target allocation applied to the account after the sale.
  Within a class, sell the largest position first.
- With no target allocation the whole amount is split in proportion to holdings (cash is not taken first).
- A draw larger than the account's holdings sells everything and is flagged "holdings do not cover this draw".
- Later years scale each account's holdings by its start-of-year balance relative to the first year, and are
  shown by asset class.

### 7.6 Limitations

- **L1 One price path per account.** Lot values follow each account's price return (section 9), so all
  holdings of an account appreciate alike and later-year lot fractions and gains are estimates. With the plan
  row `lot_growth` set to `flat`, lots stay at today's price and gains are understated.
- **L2 No drift.** After the first year, asset classes are assumed to grow together.
- **L3 Annual engine.** Months are a schedule laid over annual results. Monthly returns, sequence risk inside
  a year and intra-year tax timing are not modeled.
- **L4 Baseline only.** This is not a Monte Carlo band; a bad market year changes the right draws.
- **L5 Not advice.** It shows what the plan's own rules imply. Trades are the household's decision; wash-sale
  and tax questions belong with a tax advisor.

## 8. Which member's account is drawn (owner draw selection)

Status: describes the code as of 2026-12-03 (rules and optimize modes). Design: `documentation/future/superpowers/plans/2026-12-03-owner-draw-selection-design.md`.

The withdrawal cascade first fixes how many dollars each tax type (pre-tax, taxable, Roth, HSA) must raise
this year. This section covers only the split of that amount between the accounts of one type, which by default is
proportional to balance across both members. No policy changes an amount, a tax rate or a bracket cap.

- **Account order you set.** A number on an account in the Withdrawal order editor makes that type drain
  lowest number first; equal numbers share in proportion to balance; unnumbered accounts are drawn last. When
  a tier runs out the rest comes from the next, so the total drawn is the proportional total. Roth conversions
  take ranked pre-tax accounts first. RMDs stay per member and proportional.
- **Named policies** (module `owner_draw_selection`, mode `rules`). Pre-tax: `member_1_first`,
  `member_2_first`, `rmd_pressure` (a member under 59 1/2 with no early-distribution exception last, then the
  member who reaches required distributions first, then the larger balance). Taxable: `member_1_first`,
  `member_2_first`, `low_gain_first` (accounts in order of realized gain per dollar of the sale, from a
  preview of the lot selection, with basis-free dollars counted as no gain; needs holdings lots). The rank is
  computed once per year and reused by every tax top-up pass.
- **Optimize mode.** After the Roth optimizer, the build scores the policies with coordinate descent (pre-tax
  first, then taxable with the pre-tax choice held), each account of a type given the same balance-weighted
  return so a policy cannot win on holdings. Ranking is the Roth objective with its 10x leakage term added
  back; a candidate that raises Roth withdrawals while other money remains by more than $1,000 is rejected.
  The winner must not lower after-tax terminal net worth, must gain at least $5,000 present value, must not
  lose to proportional draws with the two death years swapped, and must not lower the Monte Carlo
  essential-funded probability (200 paths; skipped and labelled unchecked when Monte Carlo is off). The top
  three Roth candidates are then re-scored once under the chosen policy. On the frozen sample plan no policy
  clears the $5,000 hurdle, so draws stay proportional.
- **Precedence.** An order you set on any account of a type fixes that whole type; a policy never overrides it.
- **What it cannot see.** The model prices the 10% early-distribution tax per owner, realized gain, NIIT and
  IRMAA two years later. It does not model state retirement exclusions per person, and the Monte Carlo replays
  only the pre-tax owner split.
- **Size of the effect.** Measured on the frozen sample plan, 0.1% to 0.3% of ending net worth, and part of
  that is each account's own return rather than who owns it.

## 9. Tax lot values (lot growth index)

Status: describes the code as of 2026-12-03. Design:
`documentation/archive/superpowers/plans/2026-12-03-lot-growth-index-design-and-plan.md`.

- A lot in a taxable account is worth today's price times its account's index. The index compounds, year by
  year, the return the account's balance earned less its distribution yield (dividends and interest are taxed
  as income each year, so they are not price). Cash and money-market positions hold their price.
- Cost basis does not move with growth. A sale, a gift in kind or a harvest moves it.
- Money that enters a taxable account becomes a lot at cost: reinvested distributions, the year-end surplus,
  Other Asset sale proceeds and working-balance transfers. Home and rental sale proceeds and the step-up at
  death are tracked as gain-free dollars instead. Distributions not reinvested stay as cash.
- Withdrawal gains, tax-loss and gain harvesting, in-kind charitable gifts, the `low_gain_first` draw policy
  and the terminal deferred-gain estimate all read the grown value.
- Plan row `Withdrawal Policy,,lot_growth`: `account` (default) or `flat` (lots stay at today's price).
- Lot selection (HIFO) takes the lots with the most basis per dollar of value first, long-term before
  short-term. Cost per share is not used: it cannot compare lots of different symbols. A gift in kind is the
  mirror image: it takes the long-term lots with the least basis per dollar of value first (the most gain per
  dollar gifted), and ranks accounts by the gain the gift would avoid, not by their total embedded gain.
- A lot sold at a loss in an ordinary withdrawal realizes the loss. Gains and losses keep their holding period
  and are netted as IRC 1222 requires: short-term losses offset short-term gains first, long-term losses
  long-term gains first, then the buckets net across. A net loss takes up to $3,000 ($1,500 married filing
  separately) off ordinary income, short-term first, and the rest carries forward by character
  (`cap_loss_carryforward_st` / `_lt` in the year state; the row's `cap_loss_carryforward` is their sum). The
  pool holds the carryforward, harvested losses and realized losses. The ordinary-income credit lowers the cash
  still to be found that year.
- The net short-term gain is ordinary income: it is taxed at the federal ordinary rate on top of the year's
  taxable income (below the long-term gain in the stack) and shows as `st_gain_tax_from_lot_sales`. It is
  inside Total Tax; the Lifetime Tax sheet adds a last column, `Short-Term Lot Gain Tax`, only in a plan with
  such a year, so the named tax columns can be reconciled to Total Tax. Before
  December 2026 a short-term lot gain was taxed at the long-term rate. A balance-fraction estimate (no lot data)
  is long-term. A realized-sales ledger loss keeps its character when it seeds year 1 (`loss_pool_st` / `_lt`).
  The analysis-only tax-loss-harvesting scan (`src/tlh.py`) is a simpler estimate: it sizes a harvest against
  long-term gain alone and does not net by holding period.
- When an account's money moves at a death (spousal rollover, second-death consolidation) its lots move with it,
  at the same value, with basis and dates unchanged.
- A harvest's trading cost leaves the account and is a line of the account roll-forward (`_account_trading_costs`;
  the Account Reconciliation sheet's "Trading Costs" column).
- Not modeled: different appreciation by holding or asset class inside one account. The vectorized Monte Carlo takes the effect from the deterministic
  rows; scalar paths use their own returns.
- Size of the effect on the frozen sample plan: lifetime tax +$30,285 (+3.6%), ending net worth -$43,804
  (-1.0%).
