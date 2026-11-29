# System Review — Retirement Planning System (2026-11-28)

Status: approved (plan only; nothing in it has been executed). Open questions closed by owner decisions
D1 to D7 on 2026-11-28 (section 11). Revised the same day after an independent audit and an independent
quality review; every reviewer item and its disposition is in section 15.

Scope, in the owner's words: "perform a complete system review. start with user experience. include layout,
color scheme, design, and access to layman help everywhere. next, examine architecture - ensure efficient,
effective and secure. same for coding - focus on performance and ease of maintainability. then documentation,
make sure to identify the smallest set needed to learn, operate and maintain the system. make sure that
automated process force this documentation to stay up-to-date. archive all else. come up with a plan, expand
beyond the scope above as you deem necessary. do not execute the plan."

Finding IDs in this report are prefixed `R1128-` because earlier reviews reused the same short IDs
(`ARC-004`, `QA-001` and `DOC-001` each mean different things in the 2026-09-25 and 2026-11-10 reports,
see R1128-CODE-04). Items of the 2026-11-10 review are written "11-10 W4-05" and so on.

---

## 1. Executive summary

**Assessment.** The planner is functionally rich, heavily tested and better guarded than most projects of
its size: ruff is clean, the static gate set passes (about 890 tests in the source-text-only test files,
99 of 99 regression checks, account-number and text-hygiene scans), security headers are in place, and a
dedicated security review (2026-11-23) has driven three remediation waves. The 2026-11-10 review's waves 1
to 4 were merged (PR #422 and its wave branches). Plain-English help exists for every one of the 28 nav
pages and 102 sections, the Concepts Guide is generated from that same source with a freshness test, and
477 fields have curated purpose, impact and "consider" text.

The weaknesses are now less about correctness and more about **reach, consistency and cost of change**:

1. **Help is not "everywhere".** Page and section help is good. Field help is curated for 436 of the 731
   field labels in the frozen fixture; the other 295 fall back to one generic generated sentence. The
   curated text lives as 2,475 lines of code inside `dashboard.js`, which already sits 17 lines under the
   frontend size ceiling, so the gap cannot be closed where the text lives today. On common laptop widths
   (1181 to 1499 px) the help pane is hidden until a small "?" is pressed, and there is no persistent Help
   control or link to the Concepts Guide in the shell.
2. **Four visual languages.** Planner (warm beige, navy and gold, no dark mode), gateway pages (cool grey,
   dark mode), Financial Insights (340 lines of inline CSS, dark mode) and the Concepts page (its own
   palette). The planner stylesheet alone holds 119 distinct hard-coded colours and 16 different media
   queries beside its 17 tokens.
3. **Frontend maintainability and security are coupled.** About 1,500 to 1,600 names are exported onto
   `window`, and 694 inline event handlers (`onclick`, `onchange`, `oninput` and others) live in template
   strings, plus 19 in `index.html` and 8 in the Admin app. They are why the planner and the Admin app keep
   `script-src 'unsafe-inline'`, which the security review records as a residual.
4. **Documentation has grown past what anyone can keep true by hand.** 71 files in `reference/`, 37
   Markdown files in `future/` (32 of them describe work that has shipped), 191 in `archive/`. The
   end-user README does not explain the Admin app or remote use, and the operating instructions for the
   multi-user server live in a `future/` file marked `draft`. Freshness gates exist but are fixed
   manifests that cannot see a new feature, and the push-time enforcement is an assistant-only hook that
   the owner's own pushes do not pass through.

**Recommendation (one line).** Load the 2027 tax tables in December (Wave 0), then run four waves:
(1) a documentation consolidation to six hand-written living documents plus generated ones, with
registry-derived freshness gates that run in the normal test suite; (2) "help everywhere" with field help
moved out of code into one reviewed data file, and a shared design-token layer for all four UIs; (3)
frontend action delegation that removes the `window` exports and every inline handler, so `unsafe-inline`
can go, plus server route splitting; (4) long-function, legacy-store and supply-chain work. Details in
sections 7 to 9.

**Planner verdict.** Not applicable as a formal sign-off: this run was an inline review at the owner's
request (no expert panel, no financial-planner agent). An independent auditor and an independent quality
expert reviewed the finished report afterwards; both signed off with changes, all of which are applied
(section 15). The financial items below are carried from the 2026-11-10 review and `BACKLOG.md`; only
FIN-01 is re-verified here. See section 14.

---

## 2. Scope and methodology

| Item | Value |
|---|---|
| Date | 2026-11-28 |
| Repository / ref | local checkout, branch `main` at `495172dc` (merge of PR #515), clean tree |
| Depth | standard, inline (the owner chose an inline review over the multi-agent workflow) |
| Roles | one reviewer covering usability, architecture, code, documentation; then an independent auditor (evidence) and an independent quality expert (plan soundness), each with no part in writing the report |
| Runtime validation | (a) `python tools/fast_gates.py --keep-going`: passed, but it rewrote a tracked file (R1128-CODE-07), so it is not read-only; (b) the planner was started with `tools/e2e_server.py` on a **throwaway workspace seeded from the committed frozen fixture** (no live plan touched) and inspected at 1440x900 and 375x812 in the built-in browser |
| GitHub context | open issues: #464 "Nightly full suite is failing" (CI, excluded below); open PRs: none |
| Prior reviews | `SYSTEM_REVIEW_2026-11-10.md` (waves 1 to 4 merged), `reference/SECURITY_REVIEW_2026-11-23.md` (waves 1 to 3 merged; X-1 fixed and verified on the owner's host; other owner checks partly open) |
| CI | CI was intentionally excluded from this review. |

Two project files were touched during the review, both restored: an entry was added to
`.claude/launch.json` to start the fixture server and removed again, and the gate run rewrote
`tools/js_codemod/census_report.json` (R1128-CODE-07), which was restored with `git checkout`.

---

## 3. Coverage matrix

| Area | Status | Evidence opened | Findings | Residual uncertainty |
|---|---|---|---|---|
| Layout and navigation (planner) | Inspected, runtime | `frontend/index.html`, live UI at 1440 and 375 px, nav step list | UX-03, UX-05, UX-06, UX-07 | Only 4 of 28 pages viewed live; no keyboard-only or screen-reader run |
| Colour and typography | Inspected | `frontend/css/dashboard.css` (measured), computed contrast on Household page | UX-02 | Contrast measured on one page only |
| Layman help | Inspected, runtime | `help_registry.js`, `FIELD_GUIDANCE_OVERRIDES` (`dashboard.js:3102-5576`), `dashboard_decomp_field_guidance.js`, `/api/config/rows`, `concepts.html`, help pane behaviour | UX-01, UX-04 | Coverage measured on the fixture's labels, not on every field the catalog can show; inputs in custom panels (housing optimizer, ledgers) not inspected |
| Financial Insights, Admin app, gateway UI | Styling only | their CSS and HTML heads | UX-02 | Flows and help in these apps not reviewed |
| Architecture (planner server) | Inspected | `src/server/*` sizes and route counts, `config_backend.load_active_config`, store list | ARC-01, ARC-02, ARC-03 | No load test |
| Security | Delegated | `SECURITY_REVIEW_2026-11-23.md` sections 3.6, 6a, 6b, 7; response headers observed live | ARC-04 (carried residual), ARC-06 (carried F-16) | Owner checks of sections 9 to 11 not re-run |
| Supply chain | Carried | security review F-16 | ARC-06 | Not re-inspected beyond the audit's check of `requirements*.txt` |
| Backup and restore integrity | Not inspected | — | — | `tools/backup_to_onedrive.py` and about 10 backup and key-rotation tests exist; not reviewed (W4-09) |
| Secrets handling | Not inspected beyond the security review | — | — | — |
| Code maintainability | Inspected | AST scan of `src/` (4,979 functions), file sizes, `tests/` patterns | CODE-01 to CODE-04 | JS function lengths not measured |
| Performance | Sampled | `/api/config/rows` size and timing on the fixture, script loading | CODE-05 | One sample, local loopback only |
| Documentation | Inspected | `DOCUMENTATION_INDEX.md`, every `future/` Status line, doc gate tests, README, Functional Spec, `.claude/CLAUDE.md` | DOC-01 to DOC-08 | Content of most archive files not read |
| Financial correctness | Carried over | `BACKLOG.md`, `reference_src/tax_law_v10.json`, `src/tax_law.py` | FIN-01 | Other items not re-verified |
| Data privacy in the repository | Inspected | committed frozen fixture file list, security review F-18 | ARC-05 | The repository may go public (decision D7); full-tree personal-data scan is W1-10 |
| Developer environment | Inspected | `git worktree list`, `.claude/worktrees/` | CODE-06 | — |

GitHub items: #464 (nightly failure) excluded as CI. No open pull requests.

---

## 4. System health assessment

| Dimension | Rating | Basis |
|---|---|---|
| Usability | Fair to good | Strong page help, curated help for most fields, skip link, live regions, text size to 200%; 295 fields with generic help, banner stacking, mobile header, four save indicators |
| Accessibility | Good with gaps | Computed contrast passes on the Household page except one header label (2.29:1); 9 to 10 px text remains in 13 CSS rules; no keyboard-only or screen-reader run |
| Architecture | Good, heavy | Clear launch modes and stores; 121k lines of `src/` Python, three local apps plus gateway and workers for one household; a legacy SQLite store still read |
| Security | Good, residuals open | Headers, CSRF, allowlist, pinned I/O, X-1 fixed and verified; `unsafe-inline` scripts (planner and Admin app); F-18 and F-16 open |
| Maintainability | Fair | 67 functions over 150 lines; about 1,500 global names; 694 inline handlers; a route file with 203 routes; source-text tests |
| Performance | Adequate for one household | 433 KB rows payload in about 200 ms locally, one GET site; 89 separate scripts with hand-bumped `?v=` |
| Documentation | Fair | Good gates exist, but too many living files, shipped work still in `future/`, Admin app thinly covered, assistant-only push enforcement |
| Financial correctness | Not re-assessed | See 2026-11-10 report and `BACKLOG.md`; 2027 runs on estimates (FIN-01) |

---

## 5. Material findings

Severity: High = harms users or data, or blocks the owner's stated goal; Medium = real cost or risk;
Low = polish. Confidence: Confirmed (seen in code or running app), Plausible (strong evidence, one step
not observed).

### User experience

**R1128-UX-01 — 40% of fields get generic help, and the curated text cannot grow where it lives** · High · Confirmed
- Evidence: field help is `g.purpose || note || "<label> is an input used by the planner."`
  (`frontend/js/dashboard_decomp_field_guidance.js:282`). `g` comes from two curated tables:
  `FIELD_GUIDANCE_OVERRIDES` (`frontend/js/dashboard.js:3102-5576`, 477 entries of purpose, impact and
  consider, 2,475 lines) and `HELP_FIELDS` (`frontend/js/help_registry.js:916-918`, 4 entries, same
  schema, keyed by label with the person number dropped). Fields with no curated entry get the heuristic
  text of `fieldDefaultMeaning` (`dashboard.js:5577`). Of the 731 distinct field labels in the frozen
  fixture's plan files, 436 have a curated entry and **295 do not**. Plan-row `notes` are shown only as a
  "Source note" (`dashboard_decomp_field_guidance.js:298`); on the running fixture 130 of them use
  unexplained shorthand ("SS benefit COLA", "MFJ -> Single in year after first death").
- Constraint: `frontend/js` totals 42,996 lines against `TOTAL_JS_MAX_LINES = 43_013`
  (`tests/test_frontend_size_ratchet.py:707`), and the project forbids raising it. Writing 295 more
  entries in code (about 5 lines each) is impossible without first moving the curated text out of JS.
- Impact: the "layman help everywhere" goal fails exactly where a layperson needs it: at the input.
- Fix direction: one field-help data file outside `frontend/js` holding the 477 + 4 entries, served by
  the API; write the missing entries; a coverage ratchet over the catalog's full field set (8.2).

**R1128-UX-02 — Four separate visual systems and an untokenised planner stylesheet** · Medium · Confirmed
- Evidence: planner `--bg:#f6f5f0`, `--accent:#1f4f8f`, navy header `#1c2f4a`, gold rule `#c9a84c`, no
  `prefers-color-scheme` (`frontend/css/dashboard.css:3`); gateway `--bg:#f4f5f7`, `--accent:#1f5fbf`, dark
  mode (`src/gateway/pages/gateway.css`); Financial Insights 340 lines of inline CSS with its own tokens
  and dark mode (`financial_trends_reporter/frontend/index.html`); Concepts page `--accent:#0b5cad`
  (`frontend/concepts.html:8`). `dashboard.css` has 505 hex literals (119 distinct) against 17 tokens,
  16 distinct media queries over 12 distinct pixel widths, font sizes of 9 px (3 rules) and 10 px (10
  rules). JS adds 217 hex literals and 116 inline `style=` attributes. The header "Plan" label measured
  2.29:1 contrast.
- Impact: moving between apps feels like different products; every colour change is a hunt; dark mode
  exists in two apps and not in the main one.

**R1128-UX-03 — Help is hidden by default on common laptop widths, with no persistent way in** · High · Confirmed
- Evidence: at 1440 px the help aside computes `display:none` (rule `@media(min-width:1181px)` sets
  `aside.card.help{display:none}` until `body.help-open`). It auto-opens only for the 11 `PRE_BUILD_PAGES`
  (`help_registry.js:943`), so Optimize, Stress Test, Build & Results and the reconcile pages open without
  it. The only entry points are small "?" buttons beside headings. The Concepts Guide is linked from one
  card on Data & Backups (`dashboard_decomp_checklist_closeout.js:289`); the help panel and header do not
  link it (0 matches in `help_registry.js` and `index.html`).
- Impact: a first-time user on a 1366 to 1536 px laptop does not discover help.

**R1128-UX-04 — System notices speak in internal identifiers** · Medium · Confirmed
- Evidence (live, fixture plan): "state_tax (State income/estate assumptions) — last confirmed for varies,
  reviewed 2026-10-20: REVIEW_REQUIRED_BY_STATE"; "Inactive values: 3 saved values not used by the next
  build"; the one-time conversion notice mentions `secrets.local.json` and "credential store"; the sidebar
  shows "Database: Local database" and "Version 12" pills.
- Fix direction: a notice-copy pass and a lint that refuses snake_case tokens and ALL_CAPS codes in
  user-visible notice text (extending `test_help_registry_length_and_abbreviations_regression.py`).

**R1128-UX-05 — Banner stacking, an unstyled conversion notice, and destructive actions beside harmless ones** · Medium · Confirmed
- Evidence (1440x900, fixture): above the page title sit the one-time conversion notice (no card styling,
  flush to the window edge, two checkboxes), the "No current report package" banner, then on the page the
  readiness strip and the reference-constant notice. The Welcome page offers seven peer buttons (Start New,
  Open Current, Open Demo, Reset Demo, Save As, Load Saved, Restore From File); Reset Demo and Restore
  look the same as Open.
- Fix direction: one status region with priority ordering and dismiss/snooze; a Welcome page with two
  primary actions plus "More plan actions"; destructive actions styled and confirmed as such.

**R1128-UX-06 — Mobile: the sticky header takes a third of the screen** · Medium · Confirmed
- Evidence: at 375x812 the `position:sticky` header is 260 px tall (32% of the viewport), because the
  text-size select, Save, Download Workbook and Exit wrap onto three rows.
- Fix direction: collapse header actions into a menu below 768 px; keep only title, status and menu.

**R1128-UX-07 — Two numbering schemes and four save indicators** · Low · Plausible
- Evidence: in Maintain mode the nav lists Optimize as 19, while the page header said "Step 15 of 28".
  The header shows "Saves automatically", a disabled "Save Changes", a hidden "Unsaved changes" chip, and
  the page shows "Auto-save on navigation" at the same time.
- Confirm: whether the header uses Set-up order regardless of mode. Fix: one numbering source; one save
  status component.

**R1128-UX-08 — UX areas a layperson needs that were not inspected** · Medium · Not inspected
- First-run onboarding path; an inventory of error messages and empty states; inline form validation;
  undo or revert of edits; one controlled vocabulary (Build/Run/Results, Plan/Scenario); keyboard-only
  and screen-reader use. Raised by the quality review; owned by W2-08 and W2-06.

### Architecture

**R1128-ARC-01 — Frontend relies on ~1,500 global names and 694 inline handlers** · High · Confirmed
- Evidence: source scans find about 1,530 to 1,594 names assigned to `window`/`globalThis` across
  `frontend/js/*.js` (`dashboard.js:6378` ends one such list); 694 inline `on*=` handlers in JS template
  strings (399 `onclick`, 132 `onchange`, 83 `oninput`, 52 `onfocus`, 22 `onblur`, 8 `ontoggle`, others);
  19 more in `index.html` (18 `onclick`, 1 `oninput`); 116 inline `style=`; 89 `<script type="module">`
  tags each with a hand-bumped `?v=N` in `index.html`. The Admin app has 8 inline handlers.
- Impact: any name collision silently overrides behaviour; dead code is invisible; every handler change
  touches HTML strings; it forces ARC-04.
- Fix direction: `data-action="name"` attributes and one delegated listener per root that dispatches to
  an explicit action registry; modules stop exporting to `window`; falling ceilings on both counts.

**R1128-ARC-02 — Two route files hold 243 routes** · Medium · Confirmed
- Evidence: route decorator counts per file: `plan_routes.py` 203 (2,744 lines), `workbook_routes.py` 40
  (942 lines), `base_routes.py` 13, `admin_routes.py` 11, `monarch_routes.py` 6, `import_export_routes.py`
  4. The remote allowlist, CSV-write gate and request limits each keep their own path lists in other files.
- Fix direction: split by domain (sales, cash, YTD, housing, plan files, build) with each module declaring
  its routes' remote-allowlist decision and write class beside the handler, so a new route cannot be added
  without stating them.

**R1128-ARC-03 — A legacy SQLite store is still read alongside the plan file and settings database** · Medium · Confirmed
- Evidence: `src/config_backend.py:75-90` resolves three stores per call: the plan file, the settings
  database and the "legacy local database" (`local_state/retirement_system_v10.db`, still holding flat
  datasets, KPI and build history), and returns the legacy path in `meta`. The reads happen in the
  modules that consume that path; the independent audit names `local_store.py`, `workbook_builder.py`,
  `plan_file_service.py` and `remote_worker.py` (W4-02 confirms the full list). `BACKLOG.md` lists
  removal triggers for related compatibility layers with no dates.
- Fix direction: give each trigger an owner check and a date; move KPI and build history into `app.db`,
  flat datasets into the plan file; delete the legacy store and its readers.

**R1128-ARC-04 — Inline scripts are still allowed (carried residual)** · Medium · Confirmed
- Evidence: live response header `script-src 'self' 'unsafe-inline'`. The security review keeps it on
  purpose and records why: `frontend/index.html` uses inline `onclick=` handlers
  (`SECURITY_REVIEW_2026-11-23.md:257`). The Admin app's CSP also allows `'unsafe-inline'`
  (`admin_app/trust.py:35`).
- Impact: any HTML-injection bug becomes script execution. Escaping is widespread (1,370 calls to escape
  helpers against 83 `innerHTML` sites), so this is defence-in-depth, not a known exploit.
- Fix: falls out of ARC-01 once every inline `on*=` handler is gone in the planner, `index.html` and the
  Admin app; then drop `'unsafe-inline'` from `script-src` in both and pin it with a header test.

**R1128-ARC-05 — Committed test fixture carries real household data** · Medium · Confirmed by the owner (decision D1)
- Evidence: the frozen fixture `tests/fixtures/csv_exchange/sample_plan_frozen/` drives the E2E server and
  golden pins. It shows full names, nicknames and dates of birth on the Household page, and also holds
  about 80 holdings rows, 70 income rows, and liabilities, insurance and estate files. Security review F-18
  names `ytd_account_setup.csv` and two other places, not this fixture. Whether golden pins built from it
  disclose real wealth figures was not inspected.
- Decision (D1, extended): the people are real; replace them, and any real financial values, with
  fictional ones in Wave 1 (W1-09), re-pin golden values through `tools/regen_golden_master.py` (measure
  first, hand-check one delta). 23 test and tool files reference the fixture. Git history still holds the
  old values; because the repository may go public (decision D7), publication happens from a fresh
  repository built from one clean commit, never by flipping this one public (P-01).

**R1128-ARC-06 — Supply chain hardening is only partly done (carried F-16)** · Medium · Confirmed by audit
- Evidence: security review F-16 is "partly done"; `requirements*.txt` carry no `--hash` lines, the
  dependency audit is report-only, and the release build is unsigned and UPX-packed.
- Fix: hashed requirements, a failing audit for known-vulnerable pins, and a signed release (W4-08).
  Because the repository may go public (D7), W4-08 must be done before publication (P-01).

### Code (performance and maintainability)

**R1128-CODE-01 — 67 functions over 150 lines, led by numbered sheet builders** · Medium · Confirmed
- Evidence (AST scan of `src/`): `build_sheet4` 1,446 lines (`src/reporting/sheets_allocation_helpers.py`),
  `run_deterministic_projection_stage` 1,265 (`src/projection_stages/deterministic_engine.py`, down from
  ~1,700 after 11-10 W4-05 but still the core), `build_sheet8` 903, `apply_spending_and_rmd` 665,
  `compute_optimal_allocation` 654, `workbook_builder._main` 586, `create_gateway_app` 578.
- Fix direction: rename sheet builders by what they build, then split by sheet section; keep golden
  equality as the safety net; one function per PR.

**R1128-CODE-02 — Shipping HTML carries a test-only "component manifest"** · Low · Confirmed
- Evidence: `frontend/index.html:8-68` is an HTML comment of code fragments ("stable component markers keep
  packaging/regression checks independent...") served to every user.
- Fix: migrate the tests that read it to the Node vm sandbox or Playwright, then delete it.

**R1128-CODE-03 — Source-text tests remain a large share of the suite** · Medium · Confirmed
- Evidence: 893 test files, 115k lines; 242 files call `read_text`, 42 name `frontend/js`. The freeze test
  stops new ones; old ones still break on harmless refactors and push code into shapes that satisfy greps
  (CODE-02 is an example).
- Fix direction: retire them in batches alongside the ARC-01, UX-01 and CODE-01 work they would
  otherwise block.

**R1128-CODE-04 — Finding and work-item IDs are reused across reviews** · Low · Confirmed
- Evidence: `ARC-004`, `QA-001`, `DOC-001`, `FIN-011` appear in commits from both the 2026-09-25 and
  2026-11-10 waves with different meanings (`git log --grep`). This report hit the same problem with its
  own renumbered W4-05.
- Fix: date-prefixed IDs (as here) in the system-review skill's schema.

**R1128-CODE-05 — Rows payload is large; scripts are many and hand-versioned** · Low · Confirmed
- Evidence: `/api/config/rows` returned 433,017 bytes in about 199 ms on the fixture (loopback). It is
  read by one GET site (`dashboard_decomp_row_model.js:529`); the other three call sites
  (`dashboard.js:1086`, `:5887`, `dashboard_decomp_build_history.js:173`) are POST saves. 89 scripts carry
  hand-bumped `?v=N`.
- Fix direction: content-hashed script URLs generated at build time; an ETag on the rows only if remote
  use through the gateway proves slow.

**R1128-CODE-06 — Orphaned worktree folders** · Low · Confirmed
- Evidence: `.claude/worktrees/` holds eight folders (67 MB); `git worktree list` registers only one of
  them; another worktree lives at `C:\RetirementPlanning\redact_tool` (detached).
- Fix: `git worktree prune` and delete the unregistered folders after checking each has no unpushed work.

**R1128-CODE-07 — Running the static gates rewrites a tracked file** · Low · Confirmed
- Evidence: `tests/test_dashboard_codemod_census_report_regression.py:96`
  (`test_census_report_committed_copy_matches_a_fresh_run`) runs `tools/js_codemod/census.mjs`, which
  writes `tools/js_codemod/census_report.json` in place (`census.mjs:266-267`). The test compares parsed
  JSON, so it passes while leaving the file reordered (187 lines moved) and the tree dirty.
- Fix: write the fresh census to a temp path when called from a test, sort output deterministically, and
  add a "no tracked file changed" check after the gates (W1-00).

### Documentation

**R1128-DOC-01 — `future/` holds 32 documents for shipped work** · High · Confirmed
- Evidence (Status lines of the 37 Markdown files): 9 `implemented`; 18 `draft`; 7 `approved`; 3
  `planned`. Shipped: all 9 implemented ones (for example `admin-app-plan.md`, the Contextual Help Panel
  plan, the realized-sales-ledger and broker-bulk-import plans, `WI-033_*`); 17 of the 18 drafts (all but
  the macOS port) covering the multi-user server, gateway, supervisor, Insights mode, shared view and
  single identity store, merged 2026-11-16 to 2026-11-18 (PRs #431 to #488); and 6 of the 7 approved ones
  (account-number protection "Phases 0 to 4 built and merged", the transaction log, the status
  reconciliation "applied the same day", the admin console integration, the shared-view design and its
  security review). `multi-user-insights-followups-plan.md` says "draft, nothing started" although its
  Phases 7 to 9 merged (PRs #479, #481, #482). `multi-user-server-operations-runbook.md`, the operator's
  manual, is one of the drafts. Non-Markdown working files (`page_help_drafts.json`,
  `page_help_sources.json`, `ui_prose_inventory.csv`, two sales-ledger mockups) are read by
  `tools/page_help_ledger.py`, `tools/extract_ui_prose.py` and their tests. 33 code, test and tool files
  cite `documentation/future/` paths.
- Impact: a reader cannot tell built from planned; operators look in the wrong folder.

**R1128-DOC-02 — End-user documents barely cover the Admin app and remote use** · Medium · Confirmed
- Evidence: "Admin app" appears 0 times in `reference/readme/README.md`; the Financial Insights README
  covers it in one paragraph ("Accounts live in the Admin app", `FINANCIAL_INSIGHTS_README.md:12-20`);
  `FUNCTIONAL_SPEC.md:356` has a section 4.12 "Admin console" that may describe the retired in-planner
  console; the design spec mentions the Admin app 7 times. "gateway", "multi-user" and "remote mode"
  appear 0 times in the README.
- Impact: the household is not told in one place how accounts, sign-in, grants and two-factor work.

**R1128-DOC-03 — Operating knowledge is scattered over at least six places** · Medium · Confirmed
- Evidence: `reference/ANNUAL_MAINTENANCE_RUNBOOK.md`, `reference/TRENDS_REMOTE_ACCESS_RUNBOOK.md`,
  `future/multi-user-server-operations-runbook.md`, owner-check sections 9 to 11 of
  `reference/SECURITY_REVIEW_2026-11-23.md`, `reference/LEGACY_CONVERSION.md`, backup notes in
  `reference/CLAUDE.md`, and the Monarch manual run kept only in assistant memory.

**R1128-DOC-04 — Four overlapping maintainer guides** · Medium · Confirmed
- Evidence: `.claude/CLAUDE.md`, `reference/CLAUDE.md`, `reference/CONTRIBUTING.md` and
  `reference/TESTING_AND_CI.md` each carry commands, test rules or conventions; the root file points to the
  reference one, which points to the design spec.

**R1128-DOC-05 — The agent large-file table is stale again** · Low · Confirmed
- Evidence: `.claude/CLAUDE.md:30` calls `frontend/js/dashboard_decomp_row_model.js` "huge" (it is 822
  lines, medium) and lists `frontend/js/admin.js`, which now lives at `admin_app/frontend/admin.js`
  (563 lines). The 2026-11-10 review raised the same class of problem (its DOC-005). The guard hook
  `.claude/hooks/large_file_guard.py` already measures files when they are opened, so the table is
  redundant.

**R1128-DOC-06 — Freshness gates are fixed manifests, and push-time enforcement is assistant-only** · High · Confirmed
- Evidence: `tests/test_functional_spec_feature_currency_regression.py` and
  `tests/test_readme_end_user_feature_currency_regression.py` say in their docstrings that they check a
  frozen list of marker words and rely on "process discipline" for new features; that discipline missed
  the Admin app (DOC-02). The pre-push gate is a Claude Code hook (`.claude/hooks/pre_push_fast_gates.py`)
  that stops only assistant pushes and is bypassed by `SKIP_FAST_GATES=1` (`:10-11`); the owner's own
  `git push` and web merges never pass through it.
- Good gates to keep: diagram freshness, Concepts page `--check`, index coverage, dead path citations,
  Status-line presence, backlog intake, API contract markers.

**R1128-DOC-07 — Historical material sits in `reference/`** · Low · Confirmed
- Evidence: the superseded `Retirement_Planner_Concepts_Guide.docx` (the index itself says "out of date");
  40 owner-checkpoint PNGs and a mockup in `wp5_screens/` and `wp12_screens/` (index: "historical");
  dated `NOTICE_WORDING_2026-11_WAVE2.md`, `PROFESSIONAL_REVIEW_ENGAGEMENT_NOTES_2026-11.md`,
  `SECURITY_REVIEW_2026-11-23.md`.

**R1128-DOC-08 — Archive and generated files inflate every search** · Low · Confirmed
- Evidence: `archive/` is 191 files and 8.7 MB, prior review reports run to 3,000 lines, and they sit in
  the default search path for people and assistants, which raises the cost of every broad Grep.

### Financial (beyond the requested scope)

**R1128-FIN-01 — 2027 tax tables are not loaded five weeks before the 2027 plan year** · Medium · Confirmed
- Evidence: `reference_src/tax_law_v10.json` mentions 2026 in 378 places and 2027 in 4. The 2026-11-10
  review raised this as its FIN-011 (dated tables stop at 2026); the runbook exists. For a year past the
  latest dated row, `TaxLawDataset.indexed_value` compounds the latest value by the plan's inflation rate
  (`src/tax_law.py:96-104`) and `bracket_table` uses the latest dated table (`src/tax_law.py:55-61`), so
  2027 runs on estimates, not published figures.
- Decision (D5): run the annual refresh in December 2026, before 2027-01-01, as Wave 0 (W0-01).
- Open professional-review items (CPA, estate attorney) remain in `BACKLOG.md` and are not repeated here.

---

## 6. Options and tradeoffs

| Topic | Option A | Option B | Chosen |
|---|---|---|---|
| Documentation size | Keep the current set, fix content | Cut to six hand-written living docs plus generated docs; archive the rest | **B**: content fixes alone have failed three reviews running (DOC-005 class) |
| Freshness enforcement | More fixed-manifest tests behind the assistant push hook | Registry-derived gates written as ordinary pytest files in the normal suite (also run by `fast_gates.py` and, optionally, a real git pre-push hook) | **B**: catches new features without anyone remembering, and binds every push path, not only the assistant's |
| Docs-impact trigger | Any change under a mapped code path | Changes to registries (nav step, route, launcher, app entry point, golden pin, reference data) | **B**: path triggers fire on behaviour-preserving refactors and train people to wave them through |
| Calendar rules (stale drafts, verified dates) | Fail in the push gate | Warn in the push gate; fail only in a scheduled check | **B**: a date must never block an urgent fix |
| Field help source | Keep curated text in `dashboard.js` and `help_registry.js` | One data file outside `frontend/js` (purpose, impact, consider), served by the API | **B**: the only way to close the gap under the size ceiling; also frees about 2,400 JS lines |
| Design system | Restyle each app | One shared `tokens.css` served to all four UIs, apps keep layout CSS only | **B** |
| Frontend handlers | Keep inline handlers, add nonce-based CSP | Delegated `data-action` dispatch, no `window` exports | **B**: nonces do not cover inline event attributes; B also fixes maintainability |
| Bundling | Add a bundler (esbuild) | Keep native modules, add a small build step that writes content-hashed URLs and an import map | **B** for now: smaller change to the PyInstaller packaging |
| Archive location | Move archive out of the repository | Keep it in the repository, exclude it from default search | **B** (owner decision D4) |
| Palette | Keep the planner's navy and gold, or the gateway's cool grey | A design-system recommendation from a Claude design pass, judged on usability, a modern look and a long shelf life | **B** (owner decision D2); the owner approves it before any stylesheet changes |
| Help reading level | Plain for household apps only | Plain for every user-facing text in all three apps, technical wording behind a "Technical detail" fold | **B** (owner decision D3) |

---

## 7. Recommendation

Before anything else, run the **2027 annual tax refresh in December** (Wave 0, decision D5) so the
year-end transition and first 2027 builds use published figures. Wave 1 may start before December; only
its fixture change (W1-09) waits until W0-01 has re-pinned, so golden values move once per cause.

Then the **documentation consolidation** (Wave 1, split into 1a and 1b): it is cheap, it unblocks every
later wave's "update the docs" step, and it sets up the gates that keep everything after it honest. Then
**help everywhere and design tokens** (Wave 2), the owner's first-listed priority: field help moves out of
code first, which also creates room under the frontend size ceiling for the rest of Wave 2. Then the
**frontend action dispatch and route split** (Wave 3), the largest change; Wave 2 introduces the minimal
action dispatcher so no new inline handlers are added in the meantime. **Long-function, legacy-store,
supply-chain and backup work** (Wave 4) runs last and in small PRs because much of it touches engine
output and golden pins.

---

## 8. Target design

### 8.1 Minimal documentation set and archive manifest

Hand-written living documents (six), each with a `Last verified:` line and an owner audience:

| Document | Audience | Absorbs |
|---|---|---|
| `README.md` (repository root; also shipped) | Household users | `reference/readme/README.md`, `FINANCIAL_INSIGHTS_README.md`, `CLEAN_PACKAGE_README.md`, `input/README_*.md`; adds the three apps, sign-in, two-factor, grants, where data lives, backups |
| `documentation/OPERATIONS_RUNBOOK.md` | Owner / operator | `ANNUAL_MAINTENANCE_RUNBOOK`, `TRENDS_REMOTE_ACCESS_RUNBOOK`, `future/multi-user-server-operations-runbook`, security owner checks (sections 9 to 11), `LEGACY_CONVERSION` owner steps, golden-master recovery, Monarch manual run |
| `documentation/CONTRIBUTING.md` | Maintainers and assistants | `reference/CLAUDE.md`, `reference/CONTRIBUTING.md`, `TESTING_AND_CI.md`, `HAPPY_PATH_E2E_TEST_PLAN`, `REFERENCE_DB_SLICES`; `.claude/CLAUDE.md` shrinks to assistant-only rules plus a pointer, and its large-file table is deleted (the guard hook measures files) |
| `documentation/DESIGN.md` | Maintainers | `CURRENT_SYSTEM_DESIGN_SPEC` (renamed), the behaviour chapters of `FUNCTIONAL_SPEC` that the generated catalog cannot hold, the contract and schema narrative of `API_CONTRACTS` |
| `documentation/FINANCIAL_METHODS.md` | Owner, CPA, attorney | `PLANNING_ASSUMPTIONS_AND_EXPERT_DECISIONS_REGISTER`, `RENTAL_TAX_RULES`, `CAPITAL_GAINS_IN_AGI`, `roth_conversion_modeling_guide`, `NOTICE_WORDING_*`, `PROFESSIONAL_REVIEW_ENGAGEMENT_NOTES_*` |
| `documentation/SECURITY_MODEL.md` | Owner, auditors | the living parts of the security review: trust boundaries, controls, open residuals; the dated review moves to `archive/reports/` |

Generated documents (never hand-edited, each with a `--check` test): `SYSTEM_ARCHITECTURE_DIAGRAM.md`
(exists), `FEATURE_CATALOG.md` (replaces the list parts of `FUNCTIONAL_SPEC` and all of
`NAV_FEATURE_MAP`: every nav step with its help summary, gating switch, module key and routes),
`API_ROUTES.md` (from the route registry, with allowlist decision and write class; replaces the route list
in `API_CONTRACTS`), `frontend/concepts.html` (exists) and `DOCUMENTATION_INDEX.md` itself.

Append-only records (not "learning" documents): `release_notes/`, `GOLDEN_MASTER_CHANGELOG.md`,
`BACKLOG.md`. The field-help data file and the help registry are the primary learning material for users;
they are data, covered by the gates in 8.3.

**Archive manifest (W1-01 executes it; each move updates its citers, which the dead-path test lists):**

| From | To | Absorbed by |
|---|---|---|
| `future/`: 9 `implemented`, 17 shipped `draft`, 6 shipped `approved` (section 5, DOC-01) | `archive/superpowers/` or `archive/multi-user/` with a merge reference added to each Status line | `OPERATIONS_RUNBOOK` (operations runbook, measurements), `SECURITY_MODEL` (security reviews), `DESIGN` (gateway, supervisor, identity store, shared view) |
| `future/macos-port-plan.md`, `future/multi-user-multiple-plans-design.md` (decision D6) | `archive/` | one `BACKLOG.md` row each; the multiple-plans row records which parts shipped and which are paused |
| `future/page_help_*.json`, `future/ui_prose_inventory.csv`, `future/superpowers/mockups/*` | `archive/help-work/` with `tools/page_help_ledger.py`, `tools/extract_ui_prose.py` and their tests repointed, or retired if WI-033 needs them no more | — |
| `reference/readme/*`, `input/README_*.md` | archived after merge | root `README.md` (`tools/bump_version.py` and `tests/test_v11_local_only_release_functional.py` repointed) |
| `reference/CLAUDE.md`, `CONTRIBUTING.md`, `TESTING_AND_CI.md`, `HAPPY_PATH_E2E_TEST_PLAN.md`, `REFERENCE_DB_SLICES.md` | archived after merge (after W0-01, which uses the last one) | `CONTRIBUTING.md` |
| `reference/CURRENT_SYSTEM_DESIGN_SPEC.md`, `FUNCTIONAL_SPEC.md`, `API_CONTRACTS.md`, `NAV_FEATURE_MAP.md` | archived after merge | `DESIGN.md`, `FEATURE_CATALOG.md`, `API_ROUTES.md` |
| `reference/` financial notes listed in the table above | archived after merge | `FINANCIAL_METHODS.md` |
| `reference/SECURITY_REVIEW_2026-11-23.md`, `TRENDS_REMOTE_ACCESS_RUNBOOK.md`, `ANNUAL_MAINTENANCE_RUNBOOK.md`, `LEGACY_CONVERSION.md` | archived after merge | `SECURITY_MODEL.md`, `OPERATIONS_RUNBOOK.md` |
| `reference/Retirement_Planner_Concepts_Guide.docx`, `wp5_screens/`, `wp12_screens/` | `archive/reference/` | — (superseded by `concepts.html`) |

After Wave 1, `future/` holds exactly three live plans (decision D6):
`superpowers/plans/2026-11-04-left-nav-redesign-followups.md`,
`superpowers/plans/2026-08-17-roth-conversion-gap-design.md` and
`Add 4 Missing Planning Strategies Implementation plan.md` (confirm each strategy's relevance to the
household before building it).

### 8.2 Help everywhere

- **Shell**: a persistent "Help" button in the header at every width and a "Concepts Guide" link inside
  the help panel, both wired through the minimal action dispatcher (no new inline handlers). The pane
  opens by default on first visit to every page at widths of 1181 px and above, remembering the user's
  choice (the preference store already exists in `help_registry.js`). A `?` keyboard shortcut is allowed
  only if it does not fire inside text inputs and can be turned off (WCAG 2.1.4).
- **Fields**: one data file, `reference_src/field_help.json`, keyed by field label with the person number
  dropped, using the existing `purpose`, `impact` and `consider` schema. It starts as the 477
  `FIELD_GUIDANCE_OVERRIDES` entries plus the 4 `HELP_FIELDS` entries, moved out of `dashboard.js` and
  `help_registry.js` (freeing about 2,400 lines under the frontend ceiling), and is served by the API with
  the rows. Every catalog field gets an entry; the generic `fieldDefaultMeaning` text is removed. Plan-row
  `notes` stay maintainer notes under "Technical detail". Glossary terms inside help are auto-linked.
- **Accuracy**: entries that state a tax, benefit, annuity or estate rule are reviewed by the owner, and
  marked for the CPA or attorney in `BACKLOG.md` where the rule is professional-review-gated. The wording
  lint checks style, not correctness.
- **Notices**: user-visible notice strings move to one module with reviewed copy.
- **Reading level (decision D3)**: every user-facing text in all three apps (page, section and field help,
  notices, errors, empty states) is written for the registry's stated reader, "a high-school reader with
  little financial experience", with a measurable readability ceiling (8.3 item 6). Precise or legal
  wording goes behind a "Technical detail" fold.
- **Other apps**: Financial Insights and the Admin app get the same help panel component, glossary and
  copy lint (W2-07).

### 8.3 Freshness automation

All checks below are ordinary pytest files named by the project's conventions, so they run in the normal
test suite on every path to `main`, not only when an assistant pushes. `tools/fast_gates.py` runs them too,
and an optional real git `pre-push` hook can call it. The first check to land is the clean-tree check, so
gate runs stop dirtying the tree (W1-00).

1. **Registry-derived coverage** (replaces the two fixed-manifest tests): every nav step id appears in the
   help registry (exists) and in `FEATURE_CATALOG.md` (generated, so automatic); every catalog field has a
   field-help entry: a ratchet whose ceiling starts at today's measured gap over the catalog's full field
   set (not the fixture's switched-on subset) and can only fall; every app entry point (`main.py`,
   `admin_app`, `financial_trends_reporter`, `src.gateway`, `launchers/*.bat`, every
   `python -m ... <subcommand>`) is named in `README.md` or `OPERATIONS_RUNBOOK.md`; every route has a
   remote-allowlist decision (exists) and appears in `API_ROUTES.md` (generated). W1-07 owns this whole
   item, including the field-help ratchet; W2-02 only lowers its ceiling.
2. **Docs-impact on registry deltas**: the check diffs the branch against a freshly fetched `origin/main`
   and looks only at registry changes: a new or renamed nav step, route, launcher or app entry point, a
   golden-pin change, or a reference-data change. Each maps to one document (`FEATURE_CATALOG` and
   `README`; `API_ROUTES`; `OPERATIONS_RUNBOOK`; a release note; `FINANCIAL_METHODS` and a release note).
   It fails unless that document changed in the same branch or a commit carries
   `Docs-Impact: <registry item> — <reason>` naming that specific item. The map stays under ten rows.
3. **Lifecycle**: `future/` may not contain `Status: implemented` or `superseded` (fails). A `draft`,
   `approved` or `planned` document whose `Status:` line is older than 60 days by `git log` date warns in
   the push gate and fails in the scheduled check.
4. **Verified date**: each of the six living documents carries `Last verified: YYYY-MM-DD`. The date must
   change when a registry delta maps to that document (fails at push); past 120 days it warns at push and
   fails in the scheduled check.
5. **Generated-file checks**: every generated document has `--check`.
6. **Copy lint**: no snake_case identifiers, ALL_CAPS codes or undefined abbreviations in user-visible
   notice, help and field-help text in all three apps (extends
   `test_help_registry_length_and_abbreviations_regression.py`), plus a readability ceiling (a grade-level
   score of about 8 per entry, exceptions listed).

The scheduled check is a weekly job (a nightly test marker or a local scheduled task) that runs the
calendar-based failures; it never blocks a push.

### 8.4 Design tokens

`frontend/shared/tokens.css` defines colour (light and dark), type scale (minimum 12 px body, 11 px
labels), spacing, radius, shadow and five breakpoints. It is delivered to every app: the planner serves it
directly; the Admin app (`admin_app/main.py:62`) and Financial Insights
(`financial_trends_reporter/main.py:91`) serve their own static folders, so each gets a route to the
shared file (or a build-time copy), and `retirement_planner.spec` packages it. App CSS may reference
tokens only: falling ceilings count hex literals outside `tokens.css` in CSS (505 today) and in JS (217),
and inline `style=` attributes in JS (116). The planner gains dark mode.

Palette (decision D2): not chosen by hand. W2-00 runs a Claude design pass (a Design System artifact
built with the design tools) that recommends one palette, type scale and component look for all four
UIs. Brief: highly usable for a layperson (WCAG AA contrast in light and dark, minimum 12 px body text,
clear focus and state colours, colour never the only signal), a modern app look, and a long shelf life
(restrained palette, system font stack, no trend-dependent effects). The owner approves the result before
W2-04 changes any stylesheet.

Navigation and screen layout (owner addition, 2026-11-28): the same design pass also compares navigation
structures and screen layouts; it is not only a palette exercise. For navigation it shows a few options
across the four UIs (for example the current step navigation, a grouped sidebar and top tabs), each at
desktop and narrow widths, and recommends one with reasons. For screen layout it compares options for the
key screen types (for example a guided single-column flow, a list beside a detail panel and a dashboard of
cards), including where the plain-language help sits, and recommends one per screen type. The artifact
shows mock-ups of the recommended navigation and layouts. The owner approves them with the palette, before
W2-04, W2-01 or W2-05 changes anything. Constraints the pass states up front: a navigation change
re-records the `wi015-navigation-baseline` e2e and regenerates `FEATURE_CATALOG.md`, and the `frontend/js`
line ceiling is not raised to fit a new layout.

Outcome (W2-00, 2026-11-29): the owner said not to wait for their approval, so the pass chose and recorded
its reasons in the Design System artifact (private to the owner;
https://claude.ai/artifact/Mtht7HYH59NC8oyph7NJMZ). Palette: cool blue-biased neutrals, one deep blue accent
(`#1d4f91` light, `#86b4ef` dark), the navy header and its gold rule kept, green, amber and red only for
states; every text pair AA in both themes. Type: system font stack, 12 px floor, sentence-case labels.
Navigation: a compact grouped sidebar (one line per step, groups collapse, current group open), same step
ids and order, so no baseline re-record. Layouts: form and help for input pages, summary cards then detail
for results, list and detail for collections, one centered card for sign-in.

### 8.5 Frontend action dispatch

Templates emit `data-action="saveAll"` and `data-args` instead of any inline `on*=` attribute; one
delegated listener per root (click, change, input, focus, blur, toggle) calls `ACTIONS[name]`. A minimal
version of the dispatcher lands in Wave 2 so new UI never adds inline handlers. Modules export to each
other, not to `window`. Falling ceilings count all inline `on*=` attributes (694 in `frontend/js`, 19 in
`index.html`, 8 in the Admin app) and `window` assignments. When the planner's and the Admin app's counts
reach zero, both CSPs drop `'unsafe-inline'` from `script-src` and header tests pin it.

### 8.6 Server routes and stores

Route modules per domain (from `plan_routes.py` and `workbook_routes.py`), each route declared with its
remote-allowlist decision and write class in one decorator call; `route_manifest.py` and `API_ROUTES.md`
are generated from that. Legacy store retirement follows the triggers already in `BACKLOG.md`, each given
an owner check and a target date.

---

## 9. Implementation waves

Estimates are relative to a 5-hour Claude Code session on the Pro plan (light < 15%, moderate 15 to 40%,
heavy > 40% of a session). They are not token counts. **Check `/usage` after each item against these
bands and re-plan if an item runs one band over.** Items marked ∥ in a wave are independent and can run in
parallel sessions. "Code-touching" items follow normal CI rules; the docs-only rule (no waiting on CI)
applies only to items that change nothing but `.md` files under `documentation/`.

### Wave 0 — 2027 annual tax refresh (December 2026, before 2027-01-01; about half a session)

| Item | Work | Model / effort | Usage | Context drivers |
|---|---|---|---|---|
| W0-01 | Load published 2027 federal brackets, standard deduction, contribution limits, Social Security wage base and COLA, IRMAA and Part B figures per `ANNUAL_MAINTENANCE_RUNBOOK.md` and `REFERENCE_DB_SLICES.md`; rebuild `reference.db`; release note (FIN-01, decision D5). Code-touching | Opus / medium | Moderate; **heavy** if golden drift is wide. Never loop regenerate: `tools/regen_golden_master.py measure` first, hand-check one delta, then `regen --reason` | Reference slice tooling; `pytest tests/test_phase_golden_equality_regression.py -v` locally (slow, run once) |

Exit criteria: `tax_law_v10.json` holds dated 2027 rows for every value the engine indexes; the dataset
freshness notice no longer flags 2027; golden changes recorded with a reason; any agency figure not yet
published is listed in the release note with its follow-up date.

### Wave 1a — Consolidation (about 2 sessions)

| Item | Work | Model / effort | Usage | Context drivers |
|---|---|---|---|---|
| W1-00 | Census test writes to a temp path, deterministic output, and a "no tracked file changed" test after the gates (CODE-07). Code-touching; first item of Wave 1 | Sonnet / low | Light | — |
| W1-01 ∥ | Execute the archive manifest in 8.1, `future/` part first; repoint the 33 citing files (the dead-path test lists them). Code-touching | Sonnet / medium | Moderate | `git mv` plus citation fixes; do not read archived files |
| W1-02 ∥ | Write `OPERATIONS_RUNBOOK.md` from the sources in DOC-03 | Opus / medium | **Heavy**: the multi-user runbook (411 lines) and security sections are long. Scope it: read by heading with Grep, carry commands verbatim, do not re-derive | Large source docs |
| W1-03 ∥ | Root `README.md` for the household, including the Admin app, sign-in and two-factor; repoint `tools/bump_version.py` and its test. Code-touching | Sonnet / medium | Light to moderate | Short sources |
| W1-04 | `CONTRIBUTING.md` merge; shrink `.claude/CLAUDE.md` and delete its large-file table. Code-touching (agent config) | Sonnet / medium | Moderate | Four guides, about 400 lines total |
| W1-05 | `DESIGN.md`, `FINANCIAL_METHODS.md` and `SECURITY_MODEL.md` (merge, do not rewrite; `DESIGN.md` takes the Functional Spec's behaviour chapters and the API contract narrative) | Opus / medium | Moderate | Design spec 913 lines, register 237, security review 395: read by heading |
| W1-08 | Search exclusion for `archive/` (decision D4; verify explicit-path search still works first) and worktree cleanup (CODE-06) | Haiku / low | Light | — |
| W1-09 | After W0-01: replace the real people and any real financial values in the frozen fixture with fictional ones (ARC-05, decision D1); re-pin golden values by the runbook; must land before Wave 2's screenshot baselines. Code-touching | Sonnet / medium | Moderate to heavy (pins move; 23 files reference the fixture) | Golden-master runbook; measure before regen |
| W1-10 | Publication-readiness scan (decision D7): extend `tools/check_no_account_numbers.py` into a personal-data scan of the whole tracked tree, `documentation/archive/` included (household names, birth dates, account and policy numbers, home address, real balances and dollar figures in golden pins, `GOLDEN_MASTER_CHANGELOG.md`, release notes and old reviews, local user paths such as the F-18 items); fix or list every hit; add the scan to `fast_gates.py` with a falling ceiling | Opus / medium | Moderate; **heavy** if the archive holds many real figures. Scope it: pattern scan first, then read only the files it flags | Scan output, not whole files |

### Wave 1b — Generators and gates (about 1 session)

| Item | Work | Model / effort | Usage | Context drivers |
|---|---|---|---|---|
| W1-06 | Generators: `FEATURE_CATALOG.md`, `API_ROUTES.md`, `DOCUMENTATION_INDEX.md`, each with `--check`; retire `NAV_FEATURE_MAP` and the two fixed-manifest tests. Code-touching | Opus / medium | Moderate | `STEPS`, help registry, route registry; use Grep, not whole-file reads of `dashboard.js` or `module_catalog.py` |
| W1-07 | Checks 8.3 items 1 to 6 as pytest files, wired into `fast_gates.py`, plus the weekly scheduled check. Code-touching | Sonnet / medium | Moderate | Test-fix loop: run only the new test files, not the suite |

Exit criteria (Wave 1): the six living documents exist and their predecessors are archived; `reference/`
holds only generated files and records; `future/` holds the three D6 plans; the new checks run in the
normal suite and each was shown failing on a deliberate one-line break (reverted) before being trusted;
`git status` is clean after `fast_gates.py`; the index is generated.

### Wave 2 — Help everywhere and one visual system (about 3 sessions)

| Item | Work | Model / effort | Usage | Context drivers |
|---|---|---|---|---|
| W2-00 ∥ | Claude design pass: one Design System artifact (palette light and dark, type scale, components) for all four UIs to the brief in 8.4, plus compared navigation structures and screen layouts with a recommendation and mock-ups (owner addition, 2026-11-28); owner approval gate (decision D2; waived by the owner on 2026-11-28, see the 8.4 outcome) | Opus / medium, design tools | Moderate to heavy (the navigation and layout comparison adds mock-ups). Scope it: three options for each, key screens only | Current CSS token lists, `STEPS` and screenshots only, not whole stylesheets or `dashboard.js` |
| W2-01a ∥ | Minimal action dispatcher (`data-action`, one delegated listener) used by all new Wave 2 UI | Opus / medium | Light to moderate | `dashboard_shared_helpers.js`, `render_hooks.js` |
| W2-02 ∥ | Field help: move the curated entries (477 + 4, about 479 distinct keys) into `reference_src/field_help.json` served by the API; migrate the tests that read them from JS; write entries for the uncovered fields; remove the generic text; lower the W1-07 ratchet; owner (and CPA where gated) review of rule-stating entries | Opus / high for the copy, Sonnet for the plumbing | **Heavy**: about 300 new entries plus review. Scope it: move first (one PR), then copy batched by section (Annuity Death Benefits and Insurance first), one PR per two or three sections, reuse the glossary | Field list from the catalog, not from reading `module_catalog.py`; `dashboard.js:3102-5576` read in chunks once |
| W2-04 | After W2-00 is approved: `tokens.css` delivered to all four UIs (routes or copy step, PyInstaller spec); replace hex literals in CSS and JS and inline styles behind falling ceilings; dark mode; fix the 2.29:1 label and sub-11 px text | Sonnet / medium | Moderate to heavy. Scope it: mechanical replacement script with `newline=''`, then visual check at three widths | `dashboard.css` is 131 KB on few lines: edit by script, not by Read |
| W2-01 | After W2-04: help shell (Help button, Concepts link, open-by-default rule, guarded `?` shortcut) on the dispatcher | Sonnet / medium | Light to moderate | `help_registry.js`: Grep for the functions |
| W2-05 | After W2-04: mobile header collapse (UX-06) | Sonnet / low | Light | — |
| W2-03 ∥ | Notice copy pass and lint (UX-04), single status region, Welcome simplification and destructive-action styling and confirmation (UX-05), one save indicator and numbering source (UX-07) | Sonnet / medium | Moderate | Playwright check of the changed pages |
| W2-07 ∥ | Plain-language help in Financial Insights and the Admin app: same panel component, glossary and copy lint (decision D3) | Sonnet / medium for plumbing, Opus / high for copy | Moderate to heavy. Scope it: one app per PR; inventory user-facing strings first | `financial_trends_reporter/frontend/index.html` is 1,127 lines: Grep, do not read whole |
| W2-08 | UX-08: first-run onboarding path, error-message and empty-state inventory and rewrite, inline form validation, undo/revert for edits, one controlled vocabulary | Sonnet / medium; Opus / medium for the onboarding design | Moderate to heavy; split per topic | Inspect before designing: each topic starts with a short inventory |
| W2-06 | Accessibility audit with the `design:accessibility-review` skill on six key pages at 1440 and 375 px, including a keyboard-only run and a screen-reader pass | Sonnet / medium | Moderate | Use `read_page` and computed checks where possible |

Exit criteria: help reachable from every page at every width in one action; every rendered input,
including custom panels, has a help control (Playwright); field-help ratchet at 0 or an owner-accepted
floor; the generic field text is gone; one token file delivered to four UIs; colour and inline-style
ceilings lowered; the frontend size ratchet not raised (W2-02 frees the room the rest of Wave 2 uses).

### Wave 3 — Frontend dispatch, CSP and server routes (about 3 sessions)

| Item | Work | Model / effort | Usage | Context drivers |
|---|---|---|---|---|
| W3-01 | Convert all inline `on*=` handlers (planner JS, `index.html`, Admin app) to the dispatcher, module by module with falling ceilings | Opus / high for the plan, Sonnet / medium per module | **Heavy** overall (721 handlers, about 90 files). Scope it: one PR per 5 to 8 modules, Playwright smoke per PR, never read `dashboard.js` whole | Repeated test loops: run `npm test` and the touched e2e specs only |
| W3-02 | Remove `window` exports as their callers move; drop `'unsafe-inline'` from the planner and Admin app CSPs; header tests | Sonnet / medium | Moderate | — |
| W3-03 ∥ | Split `plan_routes.py` and `workbook_routes.py` by domain with co-declared allowlist and write class; generate `route_manifest.py` | Opus / medium | Moderate to heavy | Read the 2,744-line file in `offset`/`limit` chunks; behaviour must not change (route contract tests) |
| W3-04 ∥ | Content-hashed script URLs at build time (PyInstaller spec updated); rows ETag only if remote use proves slow | Sonnet / medium | Moderate | Build test is slow (about 90 s): run it once |
| W3-05 | Delete the `index.html` component manifest after migrating its tests (CODE-02) | Sonnet / low | Light | — |

Exit criteria: zero inline `on*=` handlers in the planner, `index.html` and the Admin app; global-name
count near zero; both CSPs without `unsafe-inline`; route files under 800 lines each; no change to API
contract tests.

### Wave 4 — Long functions, legacy stores, supply chain, backups (rolling, small PRs)

| Item | Work | Model / effort | Usage | Context drivers |
|---|---|---|---|---|
| W4-01 | Rename numbered sheet builders and split the top five long functions, one per PR, golden equality as guard | Opus / high | Moderate per function; **heavy** if golden drift appears. Never loop regenerate: `measure`, hand-check one delta | Engine and workbook files are very large: Grep for the function |
| W4-02 | Legacy store retirement per BACKLOG triggers with owner checks and dates; confirm the full list of readers first | Opus / medium | Moderate | — |
| W4-04 | Retire source-text tests touched by Waves 2 to 4 (CODE-03) | Sonnet / low | Light per batch | — |
| W4-06 | Date-prefixed IDs in the system-review skill schema (CODE-04) | Haiku / low | Light | — |
| W4-08 | Supply chain (ARC-06, carried F-16): hashed requirements, failing audit for known-vulnerable pins, signed release | Sonnet / medium | Moderate | Packaging and build spec; one build run |
| W4-09 | Backup and restore integrity review: restore drill of a plan file and an encrypted data backup on a copy; findings into `OPERATIONS_RUNBOOK.md` | Opus / medium | Moderate | `tools/backup_to_onedrive.py`, backup tests; never the live plan |

W4-03 moved to W1-09, W4-05 to W0-01 and W4-07 to W1-00 by owner decisions and the independent reviews;
the numbers are not reused.

### Publication (only when the owner decides to publish; decision D7)

| Item | Work | Model / effort | Usage | Context drivers |
|---|---|---|---|---|
| P-01 | Create a new public repository from one clean commit of a scrubbed tree: W1-09, W1-10 (scan ceiling at 0) and W4-08 done; `.gitignore`d data, `local_state/`, `input/`, `*.rpx`, keys and logs confirmed absent; secret scan and personal-data scan pass on the snapshot itself; licence and third-party notices present. Today's repository stays private as the archive, is never flipped public, and is never history-rewritten for this purpose. Living docs that cite private PR numbers or commit SHAs say so | Opus / medium | Moderate | Snapshot scan output |

Exit criteria: the public repository has one root commit; both scans report zero findings on it; a second
person (or a fresh assistant session) re-runs the scans on a fresh clone of the public repository before it
is announced.

**Disproportionately expensive steps:** W1-02, W1-09, W2-02, W2-07, W2-08, W3-01 and W4-01, and W0-01 if
golden drift is wide. Each is scoped above into batches; stop and re-plan if any single batch passes a
third of a session.

---

## 10. Validation plan

| Item | Validation |
|---|---|
| W0 | Phase golden test run locally; one 2027 delta (for example the standard deduction or a bracket edge) hand-checked against the published figure; a 2027 build of the fixture compared with the pre-refresh build, differences explained in the release note |
| W1 | Normal test suite and `python tools/fast_gates.py`; each new check shown failing on a deliberate one-line break (reverted) before it is trusted; `git status` clean after the gates; a fresh reader can find how to start each app, sign in, back up and restore using only README and runbook |
| W2 | Owner approval of the W2-00 design recorded before W2-04; Playwright: every nav page at 1440 and 375 px has a visible Help control and every rendered input has a help control; the `?` shortcut does nothing inside a text field; field-help ratchet; copy lint and readability ceiling pass for all three apps; contrast check over six pages shows no text under 4.5:1; a task test with a lay reader (find help for a field, change it, recover from an error); keyboard-only and screen-reader runs; screenshot pairs before and after |
| W3 | `npm test`; full Playwright suite; route contract tests unchanged; CSP header tests for the planner and Admin app; manual click-through of Save, Build, Exit in desktop (PyWebView) and server modes |
| W1-10 / P-01 | The personal-data scan is shown failing on a planted fictional sample (reverted); on publication, both scans run on a fresh clone of the new public repository and report zero |
| W4 | `pytest tests/test_phase_golden_equality_regression.py -v` locally after each engine PR; golden `measure` before any `regen`; frozen-plan dollar pin unchanged unless the change is intended and one delta is checked by hand; a restore drill that reopens the restored plan and matches its build |

System acceptance: a layperson can open any page and reach plain help for the page, each section and each
field in one action; all four UIs share one palette; the documentation set is the six living documents
plus generated files and records; and the normal test suite fails when a registry changes without its
mapped document (or a reason naming that item), whoever pushes.

---

## 11. Assumptions and open questions — decisions recorded 2026-11-28

The six open questions of the first draft were put to the owner one at a time, with options, pros and
cons and a recommendation, and are closed.

| ID | Question | Options offered (recommended first) | Owner decision | Effect on the plan |
|---|---|---|---|---|
| D1 | Are the names and dates of birth in the frozen fixture real, and what happens to them? (ARC-05) | Replace now; replace in Wave 4; already fictional; real but keep | **Replace now** (recommended). The details are real. | W4-03 moved to W1-09 (after W0-01). Extended after the audit to any real financial values in the fixture. Git history keeps the old values (see D7) |
| D2 | Which palette should the shared token file take? | Planner navy and gold; gateway cool grey; new neutral palette; keep apps distinct | **Have a Claude design pass recommend a palette** that is highly usable and looks like a modern app with a long shelf life (owner's own answer, not one of the offered options) | New W2-00 design pass with the brief in 8.4 and an owner approval gate before W2-04 |
| D3 | Does the plain-English reading level apply to all three apps, fields and notices? | Plain everywhere; plain for Planner and Insights only; plain pages, technical fields | **Plain everywhere** (recommended) | 8.2 reading-level rule; copy lint and readability ceiling cover all three apps; W2-07 |
| D4 | Where should the archive live? | In the repository, search-excluded; separate archive branch; zipped release asset; leave as is | **In the repository, search-excluded** (recommended) | W1-08 |
| D5 | When should the 2027 annual tax refresh happen? Today 2027 runs on 2026 values inflated by the plan's rate (`src/tax_law.py:96-104`) | December, before 2027-01-01; with Wave 4; January after year-end; keep estimates | **December, before 2027-01-01** (recommended) | Wave 0 (W0-01); FIN-01 confirmed |
| D6 | Which unbuilt plans stay live in `future/`? | Keep multiple plans per user, nav follow-ups and Roth gap, and the 4 missing strategies; archive the macOS port | **Keep the nav follow-ups and Roth gap design, and the 4 missing strategies.** Archive the macOS port **and the multiple-plans-per-user design** (the latter differs from the recommendation) | 8.1 lists the three live plans; the archive manifest moves the rest, with `BACKLOG.md` rows for the two unbuilt plans |

A seventh question was raised by the independent reviews and closed the same way:

| ID | Question | Options offered (recommended first) | Owner decision | Effect on the plan |
|---|---|---|---|---|
| D7 | Is the GitHub repository private, and will it stay private? (also the security review's open question 4) | Private and staying so; may go public | **May go public** | Real data must be absent from files and history before publication |
| D7a | How should git history be handled, given it holds real data? | Fresh repository at publish; rewrite history now; rewrite at publish time; scrub the tree only | **Fresh repository at publish** (recommended) | Scrub the tree now (W1-09, W1-10); when publishing, create a new public repository from one clean commit and keep this one private as the archive, never history-rewritten (P-01); supply-chain work W4-08 becomes a publication prerequisite |

Remaining assumptions:

- `page_help_review.md` (draft) is counted as shipped work; W1-01 confirms it before moving it.
- The 731-label field count comes from the frozen fixture; the catalog's full field set may be larger, and
  W1-07 measures the real starting ceiling.
- Agencies publish some 2027 figures late (for example CMS Part B and IRMAA); W0-01 lists any missing
  figure with a follow-up date rather than waiting.

---

## 12. Review limitations

- Inline review by one reviewer, followed by an independent audit and quality review of the finished
  report; no financial-planner sign-off.
- Four of 28 planner pages viewed live; Financial Insights, the Admin app and gateway pages reviewed by
  source only. No screen-reader or keyboard-only run. Inputs in custom panels not inspected.
- Performance measured once, on loopback, on the fixture plan; no gateway or Funnel timing.
- Security relied on the 2026-11-23 review; its owner checks were not re-run. Secrets handling and backup
  and restore integrity were not inspected.
- Financial correctness was not re-assessed beyond FIN-01; carried items are cited, not verified.
- Archive contents were counted, not read.
- CI was intentionally excluded from this review.

---

## 13. Finding disposition appendix

| Item | Disposition | Reason |
|---|---|---|
| 11-10 ARC-001 (1,700-line engine function) | Narrowed, carried as R1128-CODE-01 | 11-10 W4-05 lifted helpers; the function is 1,265 lines |
| 11-10 ARC-002 (layer inversion) | Resolved | The pricing code moved to `src/housing/pricing.py` (its docstring says so) and `workbook_routes.py` no longer imports `financial_trends_reporter` |
| 11-10 ARC-006 (version surfaces) | Partly resolved | `pyproject.toml` 12.0.0, sidebar "12"; other surfaces not checked |
| 11-10 DOC-003 (no way to open the Concepts Guide) | Partly resolved, carried in UX-03 | Link exists on Data & Backups only |
| 11-10 DOC-005 (stale agent table) | Recurred, carried as R1128-DOC-05 | Fix by deleting the table |
| 11-10 UX-006 (text size capped at 130%) | Resolved | Select now offers 150% and 200% |
| 11-10 FIN-011 (tables stop at 2026) | Carried as R1128-FIN-01 | Scheduled as W0-01 (decision D5) |
| `multi-user-insights-followups-plan.md` Status "draft, nothing started" | Stale status, carried in R1128-DOC-01 | Phases 7 to 9 merged (PRs #479, #481, #482) |
| Security review X-1 | Resolved | "Fixed and verified on the owner's host (2026-11-23)" (`SECURITY_REVIEW_2026-11-23.md:256`) |
| Security review CSP residual (`unsafe-inline`) | Carried as R1128-ARC-04 | Recorded as a residual at line 257 |
| Security review F-16 | Carried as R1128-ARC-06 | Partly done |
| Security review F-18 | Extended by R1128-ARC-05 | The frozen fixture is not in F-18's list |
| GitHub #464 (nightly failing) | Excluded | CI is out of scope |
| First draft's UX-01 ("225 of 888 fields have no help") | Refuted by the audit and replaced | Missed `FIELD_GUIDANCE_OVERRIDES`; notes are shown only as a source note |
| First draft's ARC-04 ("security review does not discuss `unsafe-inline`") | Refuted by the audit and corrected | The review records it as a residual |

---

## 14. Financial planner sign-off

Not performed. The owner chose an inline review without the expert panel. No finding in this report
changes engine output; FIN-01 and W0-01, W1-09, W2-02 (rule-stating help text) and W4-01 can affect
results or what users are told about them, and each requires the golden-master procedure or the owner,
CPA or attorney review named in `BACKLOG.md` before release.

---

## 15. Independent review record (2026-11-28)

After the first version of this report was finished, two independent reviewers who had no part in
writing it read it in full and checked it against the repository, read-only. Both signed off with
changes. The owner directed that all accepted changes be applied; this version applies them. Items the
author re-checked personally are marked ✔.

**Auditor verdict:** most measurements reproduced exactly (function counts, 399 `onclick`, 89 `?v=` tags,
203 routes, colour and token counts, `future/` statuses, year counts); the lead finding, two security
statements, the `future/` end state and the Wave 3 exit needed correction.

| ID | Auditor item | Disposition | Applied in |
|---|---|---|---|
| AU-D1 ✔ | UX-01 missed `FIELD_GUIDANCE_OVERRIDES` (477 entries); "225 fields have no help" is wrong | Accepted | UX-01 rewritten (436 of 731 curated, 295 generic); 8.2; W2-02 |
| AU-D2 ✔ | The security review does record `unsafe-inline` as a residual | Accepted | ARC-04 |
| AU-D3 | 694 inline `on*=` handlers, 19 in `index.html`, Admin app CSP and 8 handlers | Accepted | ARC-01, ARC-04, 8.5, W3-01, W3-02 |
| AU-D4 | `future/` has 7 approved docs; the move list cannot reach three plans | Accepted | DOC-01; 8.1 archive manifest |
| AU-D5 ✔ | X-1 is fixed and verified | Accepted | Sections 2, 4, 13 |
| AU-D6 | Three of four rows call sites are POST saves | Accepted | CODE-05; W3-04 |
| AU-D7 | 16 media queries over 12 widths, not 18 breakpoints | Accepted | UX-02 |
| AU-R1 | Re-rate DOC-02 High to Medium | Accepted | DOC-02 |
| AU-R2 | CODE-07 trigger is the census test; "read-only" contradicts it | Accepted | CODE-07; section 2 |
| AU-R3 | ARC-03 should cite the actual readers | Accepted | ARC-03; W4-02 |
| AU-R4 | `workbook_routes.py` (40 routes) missing | Accepted | ARC-02; 8.6; W3-03 |
| AU-R5 | 11-10 ARC-002 is resolved, not "not reproduced" | Accepted | Section 13 |
| AU-R6 | "The 2026-11-10 review's W4-05" collides with this report's IDs | Accepted | "11-10 W4-05" style throughout |
| AU-R7 | Field-help ratchet has two owners | Accepted | 8.3 item 1 (W1-07 owns, W2-02 lowers) |
| AU-R8 | "About 890 source-text tests" conflates two counts | Accepted | Section 1 |
| AU-O1 | Fixture also holds financial data; golden pins may disclose it | Accepted | ARC-05; D1 extended; W1-09 |
| AU-O2 | Supply chain (F-16) partly open | Accepted | ARC-06; W4-08 |
| AU-O3 | Backup and restore integrity not in the coverage matrix | Accepted | Section 3; W4-09 |
| AU-O4 | Secrets handling and repository visibility unanswered | Accepted | Sections 3, 12; decision D7; W1-10; P-01 |

**Quality expert verdict:** the diagnosis is sound and well evidenced, but as written the plan would not
achieve three goals: field help could not land where placed, the gates did not truly force anything, and
"archive all else" was not executable.

| ID | Quality item | Disposition | Applied in |
|---|---|---|---|
| QE-D1 ✔ | Field help in `help_registry.js` breaks the frontend size ceiling (17 lines of room) | Accepted; combined with AU-D1 into a data file outside JS | UX-01; 8.2; W2-02 |
| QE-D2 ✔ | Pre-push enforcement is assistant-only and bypassable | Accepted | DOC-06; 6; 8.3; system acceptance |
| QE-D3 | Calendar rules block urgent pushes and are gamed by bumping dates | Accepted in part: warn at push, fail in a weekly scheduled check; verified-date bump required on mapped registry deltas | 8.3 items 3 and 4 |
| QE-D4 | Path-based docs-impact map trains reflexive waivers | Accepted | 6; 8.3 item 2 |
| QE-D5 | Wave 1 is not docs-only (33 citing files, hard-coded README paths) | Accepted | Section 9 preamble; code-touching marks |
| QE-D6 | Wave 2 does not move JS colours and inline styles | Accepted (added to scope rather than dropping the claim) | 8.4; W2-04 |
| QE-R1 | Explicit move manifest; `API_CONTRACTS`, `REFERENCE_DB_SLICES`, `readme/` unassigned | Accepted | 8.1 manifest |
| QE-R2 | Functional Spec behaviour needs a home | Accepted | `DESIGN.md` in 8.1 |
| QE-R3 | Delete the large-file table instead of generating it | Accepted | DOC-05; W1-04 |
| QE-R4 | Move the census fix into Wave 1 first | Accepted | W1-00 |
| QE-R5 | Minimal dispatcher before new Help UI | Accepted | 8.5; W2-01a |
| QE-R6 | Style the shell after tokens land | Accepted | W2 order: W2-00, W2-04, then W2-01 and W2-05 |
| QE-R7 | W1-09 before W2 screenshots; Wave 1 may start before December | Accepted | 7; W1-09 |
| QE-R8 ✔ | Ratchet over the catalog's full field set | Accepted | 8.3 item 1 |
| QE-R9 ✔ | Field-help schema is `purpose/impact/consider` | Accepted | 8.2 |
| QE-G1 | Tokens cannot reach the Admin app and Insights | Accepted | 8.4; W2-04 |
| QE-G2 | No accuracy review of field-help text | Accepted | 8.2; W2-02; 14 |
| QE-G3 | "Layman" not measured; no help-control check on every input | Accepted | 8.3 item 6; 10 |
| QE-G4 | `?` shortcut needs a WCAG 2.1.4 guard | Accepted | 8.2; 10 |
| QE-G5 | UX areas not itemised | Accepted | UX-05, UX-08; W2-03, W2-06, W2-08 |
| QE-G6 | Repository visibility decides whether history matters | Accepted | Decision D7 (may go public; fresh repository at publish); P-01 |
| QE-G7 | `planned` docs never go stale | Accepted | 8.3 item 3 |
| QE-G8 | Wave 1 under-sized | Accepted in part: split into 1a (about 2 sessions) and 1b (about 1 session) | Section 9 |

No reviewer item was rejected.
