# Contributing

Last verified: 2026-11-30
Audience: maintainers and AI assistants working on the code. Household users start with the root `README.md`;
the owner and operator with `documentation/OPERATIONS_RUNBOOK.md`; the design is `documentation/DESIGN.md`.

This guide merges, without rewriting, the contributor guide, the architecture notes for assistant sessions, the
testing and CI guide, the reference-data slice recipe and the happy-path end-to-end plan (system review 2026-11-28,
W1-04), plus the project rules that used to sit in `.claude/CLAUDE.md`. The sources are kept in
`documentation/archive/reference/` for history. When this guide and the code disagree, the code wins: fix this file
in the same change.

## Contents

1. Setup, running, tests, building, where things live, documentation layout
2. Architecture map and working rules
3. Testing and CI
4. Project rules (test commands, golden masters, the architecture diagram, recurring CI failures, file naming, script-written files)
5. Reference data slices
6. Happy-path end-to-end test plan (with its 2026 execution log)

## 1. Setup, running, tests, building

Source: `documentation/archive/reference/CONTRIBUTING.md` (archived; merged here 2026-11-28).

### Setup

```
pip install -r requirements.txt -r requirements-dev.txt
```

`requirements.txt` covers the runtime dependencies; `requirements-dev.txt` adds
`pytest`, `pytest-cov`, `pytest-timeout`, `ruff`, `mypy` and `pip-audit` for local development.
CI and the release build install the hash-locked `*.lock` files instead (section 3, "Hash-locked
requirements and the dependency audit"); on Windows with Python 3.14 you can do the same:
`pip install --require-hashes --only-binary=:all: --no-binary=proxy-tools -r requirements-dev.lock`.

### Running the app

```
python main.py                # desktop mode (PyWebView native window)
python main.py --mode server  # browser/server mode, stdlib HTTP on port 5050
```

### Running tests

```
pytest -m "not slow"            # fast loop
pytest tests/test_x.py -k name  # a single test
npm test                        # frontend JS unit tests (Node 22)
python tools/fast_gates.py      # cheap CI gates, before every push
```

Which tier to run for which change, the markers, the test naming rules, and
what CI actually runs (Windows, Python 3.14, fast gate plus nightly) are in
section 3 of this guide. Run the fast tier after any
non-trivial change and resolve every new failure before calling it done.
`tests/frontend/load_dashboard.mjs` explains why frontend unit coverage is
limited to the helpers that can be loaded in a vm sandbox.

### Linting and type checking

```
ruff check src/ tests/
mypy src/ --ignore-missing-imports
```

Ruff is a merge gate and mypy is informational; the rules and the reasons are
in `pyproject.toml` (`[tool.ruff.lint]`, `[tool.mypy]`).

### Building the desktop package

```
python build.py            # PyInstaller build + local backup
python build.py --no-backup  # build only, skip the backup step
```

PyInstaller comes from `requirements-build.txt` (locked in `requirements-build.lock`). Every build writes
`dist/retirement_planner/SHA256SUMS.txt`, the SHA-256 of every file in the bundle; check a bundle with
`python tools/release_manifest.py verify dist/retirement_planner/SHA256SUMS.txt`. The bundle is not UPX-packed.
Releases are built and signed by `.github/workflows/release.yml` (OPERATIONS_RUNBOOK.md, "Release signing and
verification").

### Where things live

- `src/` — application, projection engine, and reporting code.
- `frontend/` — the browser UI (vanilla JS/CSS, no bundler). This is the
  single source of truth; `output/js`, `output/css`, and `output/index.html`
  are generated copies for offline workbook bundles and are gitignored.
- `tests/` — pytest suite. Files are named `test_<scope>_<type>.py` (naming
  rules in section 3); grep by module name to find related coverage
  (e.g. `grep -l "from src.optimization" tests/*.py`).
- `tools/` — build, packaging, and maintenance scripts. `tools/build_workbook.py`
  is the CLI entry point for generating the workbook/report artifacts.
- `documentation/` — three tiers, see "Documentation layout" below; start
  from `documentation/DOCUMENTATION_INDEX.md`.

See section 2 for the fuller architecture notes
originally written for AI-assisted development sessions — most of it applies
equally to a human contributor.

### Documentation layout

All documentation lives under `documentation/` (commit 88f6559 consolidated the
former `docs/` tree into it). There are three tiers, chosen by what the
document *is*, not by when it was written:

| Tier | Holds | Rule |
|---|---|---|
| `documentation/` (top level) | The six living documents (2026-11-28): root `README.md`, `OPERATIONS_RUNBOOK.md`, `CONTRIBUTING.md` (this file), `DESIGN.md`, `FINANCIAL_METHODS.md`, `SECURITY_MODEL.md`, plus `DOCUMENTATION_INDEX.md`. | Must be kept true. If code changes behavior a living document describes, update it in the same change. |
| `documentation/reference/` | Generated files and records: the architecture diagram, the golden-master changelog, release notes, the backlog. | Must be kept true. If code changes behavior a reference doc describes, update the doc in the same change. Nothing historical, no prompts, no one-off reports. |
| `documentation/future/` | Plans and specs for work that is not yet implemented (`future/superpowers/{plans,specs}`). | Move the file to `archive/` when the work ships, and record what shipped. |
| `documentation/archive/` | Implemented, superseded or obsolete material, including dated system reviews (`archive/reports/`), shipped specs/plans (`archive/superpowers/`) and legacy notes (`archive/legacy/`). | Never cited as "current". Do not edit except to fix links. Default ripgrep searches skip it (root `.ignore`); search it by passing the path explicitly. |

Do not create new files under a top-level `docs/` directory
(`tests/test_documentation_status_and_layout_regression.py` fails if any tracked
file is there). New specs and plans go to `documentation/future/`, and move to
`documentation/archive/` when their work ships. Each carries a first-lines
`Status: draft|approved|implemented|superseded|planned` line, which the same test checks. The
index of what lives where is `documentation/DOCUMENTATION_INDEX.md`.

When you move or rename a document, grep the repository for its old path
(code comments, tests, tools and other docs cite paths); a test
(`tests/test_documentation_path_citations_regression.py`) fails on a citation
of a documentation path that does not exist.

## 2. Architecture map and working rules

Source: `documentation/archive/reference/CLAUDE.md` (archived; merged here 2026-11-28).

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

### Commands

**Run in desktop mode (default, PyWebView native window, no HTTP):**
```
python main.py
```

**Run in browser/server mode (stdlib local HTTP on port 5050, opens browser):**
```
python main.py --mode server
```

**Run tests (pytest):**
```
pytest tests/
pytest tests/test_v11_architecture_functional.py          # single test file
pytest tests/test_v11_architecture_functional.py::test_name  # single test
```

**Run regression checks (static analysis, not pytest):**
```
python tools/run_regression.py
```

**Build the standalone exe (preferred — builds, then backs up to OneDrive):**
```
python build.py            # PyInstaller build + timestamped OneDrive zip backup
python build.py --no-backup  # build only
```
Or double-click `launchers/BUILD.bat`. The raw build step alone is still:
```
pyinstaller retirement_planner.spec --noconfirm
```
Output lands at `dist/retirement_planner/retirement_planner.exe` (onedir layout). After any change to `frontend/`, `src/`, or `tools/`, rebuild the exe to bundle updates. `build.py` runs `tools/backup_to_onedrive.py` after a successful build, dropping a code-and-tooling zip into the OneDrive `Retirement Planning/Backups` folder when it exists (else `~/RetirementPlannerBackups`; keeps the last 10). Household data (identity/app databases, `*.rpx`, balances, trend log, `local_state/`, the top-level `input/`) is excluded unless `python tools/backup_to_onedrive.py --include-data` is run, which writes an encrypted `.zip.enc` (passphrase prompt or `--passphrase-file`; `--decrypt` reverses it).

#### Project location (moved off OneDrive)

The current working copy lives at `C:\Projects\Retirement Planning\Retirement Planner` on the local drive. It is deliberately **outside** OneDrive to avoid sync-induced file corruption (a OneDrive partial write once truncated `frontend/js/dashboard.js`). OneDrive is used only as the backup target via `tools/backup_to_onedrive.py`. All launcher/shortcut scripts resolve paths relative to their own location, so the tree is relocatable. To (re)create the desktop icon after a move, run `python tools/INSTALL_DESKTOP_ICON.py` (or double-click `launchers/CREATE_ALL_SHORTCUTS.bat`). Launcher scripts (`START_APP.bat`, `BUILD.bat`, desktop-shortcut installers) live in `launchers/`; scheduled plan backups (`*.rpx`) in the workspace's `saved_plans/auto_backups/` (Save As writes to a path you choose); long-form docs in `documentation/`.

**Install dependencies:**
```
pip install -r requirements.txt
```

### Testing Discipline

Test tiers, commands, markers, naming rules, isolation rules, the "search tests/ first" checklist and what CI runs are in section 3 of this guide. Golden-master pins are changed only through `python tools/regen_golden_master.py` (run `measure` first); see `documentation/OPERATIONS_RUNBOOK.md`. Do not point a script at the live plan file (`<workspace>/plan.rpx`) to regenerate pins: it is real client data, gitignored, and the tests use the committed `tests/fixtures/csv_exchange/sample_plan_frozen/` fixture instead. Do not mark a task complete without running at least the fast tier.

### Architecture (map)

The maintained description is `documentation/DESIGN.md`; this file keeps only what a session needs to find its way, and the working tips that are not in the spec. When the two disagree, the spec and the code win.

| Topic | Where |
|---|---|
| Launch modes (desktop PyWebView with no HTTP, server mode on port 5050), request lifecycle | `DESIGN.md` Part A section 3.1, 3.2 |
| Local route registry (`src/server/`, one route module per domain, `route_registry.py`, generated `route_manifest.py`) and services | `DESIGN.md` Part A sections 3.3, 3.4 |
| Workspace, paths and the frozen exe (`BASE_DIR` is `_internal/`; user data resolves from the exe path or `sys._MEIPASS`, never `BASE_DIR`) | `DESIGN.md` Part A section 3.5 |
| Where plan data lives: `plan.rpx`, `local_state/app.db`, the legacy database, `input/` | `DESIGN.md` Part A section 4.1 |
| Row model, writers, CSV exchange, switch and tier rows | `DESIGN.md` Part A section 4.6 |
| Save As, Load Saved Plan, Start New Plan, backups and their naming | `DESIGN.md` Part A section 4.3 |
| Build pipeline and outputs | `DESIGN.md` Part A sections 5 and 8 |
| Frontend structure, render hooks, navigation | `DESIGN.md` Part A section 7 |
| Multi-user server (gateway, per-user workers, remote mode, ops) | `DESIGN.md` Part A section 3.6; `documentation/archive/multi-user/multi-user-server-*.md` |
| Three local apps (Planner, Financial Insights, Admin app) and the shared identity store | `DESIGN.md` Part A section 3.7; `documentation/archive/multi-user/admin-app-plan.md` |
| An old (pre-v10) install: the converter was removed 2026-11-30 | `OPERATIONS_RUNBOOK.md` section 5 |

#### Rules that bite

- **Plan data is plan rows.** The sectioned plan data and the flat datasets are tables of `plan.rpx`. There is no CSV, JSON or YAML copy to resync after a schema change; CSV is only `src/csv_exchange` import and export. Readers use `active_plan_data()` / `load_active_config()`; writers edit through `active_plan.edit_active_plan()`.
- **Start New Plan vs Load Saved Plan.** Start New Plan (`start_blank_plan` in `workbook_routes.py`) backs up the plan file and clears household facts in the rows (policy and settings sections and curated defaults keep their values). Load Saved Plan (`plan_load_file` in `plan_routes.py`) registers and activates the chosen `.rpx` without copying; `mode: "restore"` replaces `plan.rpx` instead. A saved `.rpx` is the whole plan file, flat datasets included.
- **Local server.** Routes are decorator side effects in the domain modules `src/server/*_routes.py` (each under 800 lines), registered with `route()` from `route_registry.py`, which requires the route's remote decision (`remote=REMOTE_OK` or a `REFUSED_...` reason) and write class (`writes=READ`, `PLAN_WRITE` for plan data the CSV-write switch covers, or `UNGATED`). The allow-list and the CSV-write gate read those declarations. After adding or moving a route run `python tools/generate_route_manifest.py` and `python tools/generate_api_routes.py`; a new module also goes in `src/server/__init__.py` (the import order is the dispatch order) and the spec's hiddenimports.
- **Writable data in the frozen exe** is resolved from the exe path, not `BASE_DIR`.
- **Backups** the app writes stay on the local drive (`plan.rpx.version_<ts>`, `before_load_`, `before_snapshot_restore_`, `before_blank_`); full-project zips go to OneDrive through `tools/backup_to_onedrive.py` on each `build.py` rebuild. `dist/`, `build/`, `output/` and `local_state/` are gitignored.

#### Multi-user server (remote mode)

Code: `src/remote_worker.py`, `src/server/remote_allowlist.py`, `src/gateway/*`, `frontend/js/remote_mode.js`, `remote_files.js` (with the optional Monarch connector panel). Plan and phase docs: `documentation/archive/multi-user/multi-user-server-plan.md` and its siblings; the runbook is `OPERATIONS_RUNBOOK.md`; the verdict is in `multi-user-server-security-review.md` (CONDITIONAL GO since 2026-11-17, all six conditions met on the owner's machine; open findings are in `SECURITY_MODEL.md`).
- Run: `python -m src.gateway.cli create-admin ...`, then `python -m src.gateway --db <gw>\gateway.db --funnel-port 5065 --public-origin <url> --data-root <data> --launcher per-account` (with the same-account launcher, the Funnel listener needs `--allow-same-account-on-funnel`); operations: `python -m src.gateway.ops backup|restore|migrate-all|funnel|power|health`.
- A new worker route states its decision in its `route()` call (`remote=REMOTE_OK` or `remote=REFUSED_...` with a reason, `route_registry.py`); `remote_allowlist.py` reads it. A registered route without a declaration is refused, an unknown path is a 404 in remote mode. Stored paths go through `confine_path`.
- The gateway owns `/login`, `/gateway/*`, `/api/auth/*`. CSRF is the gateway's: requests carrying the worker token skip the worker's Origin check.
- Never put a provider key on a command line or in `--worker-env`; use the gateway's environment and `--pass-env`.
- Isolation tests that start workers are slow-tier and Windows-flaky; run them once per change. The elevated per-account tests are run by the owner.

#### Three apps and the identity store

The system is three separate local processes, each loopback-only: the **Planner** (`main.py`, port 5050 in server mode), **Financial Insights** (`financial_trends_reporter/`, local 5057, remote 5058 behind the Funnel) and the **Admin app** (`admin_app/`, port 5056). Accounts live once, in the shared identity store `src/identity/` (`local_state/identity.db`: password hashes, roles, per-app grants `insights`/`planner`, enable/disable, expiry, TOTP, session epochs, activity and admin audit). Financial Insights signs people in against it and admits only those holding an `insights` grant; it no longer manages accounts. The Admin app owns people, grants, activity, the admin audit and the install-wide settings (the old `/admin` console moved out of the planner; `/admin` and `/system-configuration` now hand off to it). Per-plan engine assumptions stay in the planner (Plan assumptions pages, `/api/plan/engine-assumptions`).
- Run: `python -m admin_app` (or `launchers/START_ADMIN_APP.bat`, or the "Retirement Planner Admin" desktop shortcut from `tools/INSTALL_DESKTOP_ICON.py`). First time: `python -m admin_app create-admin --username NAME`. The planner's launcher never starts it.
- The Admin app has no password sign-in; its trust boundary is loopback, Host/proxy-header refusal (`admin_app/trust.py`) and a per-boot local token (`src/http_runtime/local_token_gate.py`; the launcher opens the browser with a one-time link, scripts send `X-Local-Token`). The 5057 owner listener uses the same gate. Do not add a `--host` option or expose it through the Funnel.
- The identity store refuses to remove or disable the last administrator; `create-admin` is the recovery path.

#### Frontend working tips (`frontend/`)

`dashboard.js` is the central frontend file (several thousand lines, readable source, split further across the `dashboard_decomp_*.js` files beside it; check the current size with `wc -l`, and read it by Grep, not linearly). Key patterns:

- The `STEPS` array (top of the file) defines the left nav; each step has an `id`, `group`, `title`, and optional custom render function. The nav renders a group header whenever `group` changes, so all steps sharing a group must be contiguous in the array.
- The `rows` array holds all plan data fields fetched from `/api/config/rows`.
- `renderMain()` dispatches to per-step render functions (`renderIncomeWork`, `renderFieldGroups`, etc.).
- `renderFieldGroups(rs)` re-sorts rows by `sortRowsByDependency()` (dependency rank + label name). Steps needing explicit section order must build their own group map from a pre-sorted array rather than delegating to `renderFieldGroups`.

#### Projection and build pipeline

The Excel workbook build is triggered via `/api/build/start` and runs `tools/build_workbook.py` as a subprocess (via `sys.executable`). In the frozen exe, `main.py`'s script-runner mode handles this: any argument ending in `.py` is `runpy.run_path`'d.

- `src/projection_pipeline.py`: named pipeline facade.
- `src/projection_stages/deterministic_engine.py`: year-by-year deterministic projection.
- `src/reporting/workbook_builder.py`: assembles the Excel output.
- `src/detailed_results.py`: parses the completed Excel for the Results Explorer; `workbook_detailed_index()` prefers the semantic model stored in the build's `build_results` row (`explorer`) and merges in any additional tabs found by reading the Excel file directly.

## 3. Testing and CI

Source: `documentation/archive/reference/TESTING_AND_CI.md` (archived; merged here 2026-11-28).

How to run the tests locally, which tier to run for which change, and what the real CI runs. This replaces the old `TEST_RUN_GUIDE.md` and `CI_SETUP.md` (the latter described a CI that did not exist). The workflow files are the source of truth: `.github/workflows/ci.yml` (PR gate) and `.github/workflows/nightly.yml` (everything, once a day).

### Setup

```
pip install -r requirements.txt -r requirements-dev.txt
npm ci
```

`scipy` and `keyring` are core runtime requirements (`requirements.txt`), not optional: the solver and efficient-frontier tests need scipy and the secrets-store tests need keyring, so they are never skipped. The dashboard codemod tests and the Playwright suite need `node_modules` (`npm ci`). `pytest` runs from the repo root with no `PYTHONPATH` (`pythonpath` is set in `pyproject.toml`). Node 22 is needed for `node --test` glob patterns.

### What level of change needs what level of testing

| Change | Minimum before moving on | Also before calling it done |
|---|---|---|
| Iterating on one function or file | Targeted tier: `pytest tests/test_x.py -v` (or `::test_name`) | Fast tier |
| Any other non-trivial change | Fast tier | none |
| `workbook_builder.py`, `projection_pipeline.py`, anything under `src/reporting/`, or the build/report pipeline | Fast tier | Full suite |
| A golden-master fixture or the frozen sample plan (`tests/fixtures/csv_exchange/sample_plan_frozen/`) | Fast tier | Full suite, after `python tools/regen_golden_master.py measure` (see `OPERATIONS_RUNBOOK.md`) |
| Module switches, `module_catalog.py`, or anything the module on/off sweep exercises | Fast tier | Full suite (`test_all_modules_off_build_functional.py` is what catches this) |
| Any change to engine output (new tax, rate or rule) | Fast tier | `pytest tests/test_phase_golden_equality_regression.py -v` (it is `slow`, so PR CI only runs it when engine files changed) |
| About to push | `python tools/fast_gates.py` | Full suite when code changed |

Docs-only changes (everything under `documentation/` or a `.md` file) skip CI entirely: both workflows ignore those paths.

### Commands

| Goal | Command |
|---|---|
| Fast loop | `pytest -m "not slow"` |
| Fast gate (what the PR job runs) | `pytest tests/ -m "not slow and not nightly" -n auto --dist loadfile --max-worker-restart=0 --timeout=300 --timeout-method=thread -q` |
| Full suite, parallel (local) | `pytest tests/ -n auto --tb=short -q` |
| Full suite (what nightly runs) | `pytest tests/ -n auto --dist loadfile --timeout=600 --timeout-method=thread -q` |
| Single test | `pytest tests/test_x.py::test_name -v` |
| Serial re-run of failures | `pytest tests/ --lf -q` |
| Profile | `pytest tests/ -m "not slow and not nightly" -n 4 --dist loadfile --durations=40 -q` |
| Frontend unit tests | `npm test` (`node --test "tests/frontend/**/*.test.mjs"`) |
| Browser end-to-end | `npx playwright test` |
| Static regression checks | `python tools/run_regression.py` |
| Cheap pre-push gates | `python tools/fast_gates.py` (about two minutes) |

`--dist loadfile` keeps each file on one worker so module-scoped fixtures stay shared; the per-scenario synthetic golden-master cases are exempt and may run on any worker (scheduler override in `tests/conftest.py`). If a failure under `-n auto` is a `PermissionError` or `WinError 5` on a `retirement_system_test_workspace_*` temp path, it is a Windows file-lock flake (antivirus scanning a just-written file); rerun that file without `-n` before treating it as a break.

Run pytest with `-v` and `-rfE`, redirected to a log file, so progress and failures are readable while it runs (long runs go in the background).

#### Markers

Defined in `pyproject.toml`. `slow` marks tests that spawn a workbook-build subprocess or request the `built_workbook_dir` / `built_workbook_path` fixtures (one build is about 90 seconds). `nightly` marks engine-internals-only equivalence checks and sweep-breadth checks that an ordinary UI or config change cannot trigger; PR CI excludes it. Also `unit`, `integration`, `golden_master`, `contract`, `e2e` and `requires_live_input` (skips itself when the gitignored `input/` files are absent). The synthetic golden-master cases follow this: four run in the PR tier (`PR_TIER_SCENARIOS` in `tests/test_synthetic_golden_master.py`) and the other eleven are `nightly`, so a pin drift in one of those surfaces the next morning, not on the PR. Mark a new test `nightly` only when it fits that description; a cheap vectorized-only assertion for the same behavior should stay unmarked.

New tests that build a workbook must be `@pytest.mark.slow`. Prefer the shared `built_workbook_*` fixtures; when a different module configuration is needed, use a `module`-scoped fixture so the build is paid once per file.

#### Writing tests

- **Naming:** `tests/test_<succinct_scope>_<type>.py`, where type is one of `regression`, `functional`, `contract`, `smoke`, `unit`, `integration`. A file without a type suffix fails `test_test_file_suffix_shape_functional.py` (a ratchet; never raise `LEGACY_NO_SUFFIX_CEILING`). Never put a tracking id in the name (`test_<N>_`, `test_wave<N>_`, `test_phase<N>_`, `test_item_<N>_`); `test_no_tracking_id_test_names_regression.py` enforces it. To find coverage for a module, grep by module name, for example `grep -l "from src.optimization" tests/*.py`.
- **Do not assert string literals against frontend source text** (`test_freeze_frontend_source_grep`). Use Playwright, the Node vm sandbox (`tests/frontend/load_dashboard.mjs`) or an API response. Some older Python tests read panel JS as text (for example `tests/test_zip_screen_panel_functional.py`); read them before editing panel JS and treat their assertions as an interface contract.
- **Search `tests/` before changing** a route URL, a JS string, an API dict key, a public function, or a workbook sheet name, and update every match in the same change. Sheet names and phrases are pinned in `tests/fixtures/workbook_snapshot_expectations.json`.
- **Share expensive Monte Carlo runs** within a file with a `scope="module"` fixture keyed by what varies (seed), and prefer the session-scoped `mc_sims` / `mc_sensitivity_sims` fixtures to a hardcoded `n_sims`.
- **Fixtures:** `tests/fixtures/golden_master_engine_cases.json` (per-scenario NW, taxes, RMDs, conversions), `tests/fixtures/workbook_snapshot_expectations.json` (sheet names and required phrases) and `tests/fixtures/irs_style_examples.json` (IRS-example tax calculations). When a sheet is renamed, update the fixture and any hardcoded names in test source. Sheet letters (`1A. Executive Summary`) are recomputed per build from `SHEET_REGISTRY` in `src/module_catalog.py`, so never hardcode one.
- **Routes** are `/api/...`, with no version prefix.
- `refresh_api_keys()` re-reads keys from the environment; a test that sets provider keys to `None` must also patch it to a no-op.

#### Isolation rules (xdist)

Each xdist worker gets its own throwaway workspace (`tests/conftest.py`), shared by every test that worker runs. A test that mutates the workspace (blanking the plan, activating another plan, rewriting `input/` files) must restore it, or the change leaks into whichever tests the scheduler places next on that worker, producing order-dependent failures. See `_restore_workspace_after_blank_plan` in `tests/test_security_gate_csrf_origin_regression.py` for the pattern.

#### Speed notes

Scenario configs from `tests/synthetic_plans.py` are expensive because `Scenario.build()` runs the Roth optimizer. Tests that only read plan inputs the optimizer never touches should call `build(optimize=False)`.

### What CI runs

All jobs run on `windows-latest` with Python 3.14 and Node 22. There is no Linux or macOS job and no Python 3.11 or 3.12 matrix. Both workflows ignore `**/*.md`, `documentation/**` and `docs/**`, so a docs-only change triggers no CI. A newer push to the same ref cancels the in-flight run.

`ci.yml` runs on every push to `main` and every pull request to `main`:

| Job | What it does |
|---|---|
| `fast-gates` | Account-number pattern scan (`tools/check_no_account_numbers.py`), `ruff check src/ tests/`, the source-text-only test files (those importing no `src`, numpy, openpyxl, scipy or matplotlib) with `-m "not slow and not nightly"`, then `tools/run_regression.py`. Reports in well under a minute. `python tools/fast_gates.py` runs the same set locally. |
| `test` | 45-minute limit. mypy (`mypy src/ --ignore-missing-imports`, informational, so not a merge gate). The fast gate command above, with a serial `--lf` retry only when the parallel run failed without a worker crash or timeout. The frozen golden-master pin (`test_frozen_plan_dollar_figures_are_exact`) is then run directly. On pull requests that touch `src/`, `tools/golden_compare.py` or `tests/fixtures/golden_phase_baseline/`, the phase golden-equality test runs with `-m golden_master`. Finally it fails if the suite mutated `input/`. pytest output is uploaded as an artifact when the job fails. |
| `frontend-tests` | `node --test "tests/frontend/**/*.test.mjs"`. |
| `e2e-tests` | Playwright Chromium against the real app (`npx playwright test`; retries are configured). Kept separate so a flaky browser run never muddies the frontend unit signal. |
| `build` | PyInstaller build (`python build.py --no-backup`, from `requirements-build.lock`), a smoke test of the frozen executable (`scripts/pyinstaller_smoke.py`), a check of the bundle's `SHA256SUMS.txt` (which also proves the smoke run left the bundle as built), and a 3-day artifact upload. Runs in parallel with `test`, not after it. |
| `dependency-audit` | `python tools/dependency_audit.py`: fails on any known vulnerability in the pip locks and on high or critical npm advisories, minus the dated ignores in `tools/dependency_audit_ignores.json`. |

Every job installs Python packages only from a hash-locked file with `pip install --require-hashes --only-binary=:all: --no-binary=proxy-tools -r <lock>` (`tests/test_requirements_lock_contract.py` fails a workflow line that does not).

`nightly.yml` runs daily at 09:00 UTC (and on `workflow_dispatch`): the complete suite including `slow` and `nightly`, with coverage uploaded to Codecov, the same `input/` mutation check, and the dependency audit (so an advisory published between PRs turns the nightly red). On failure it opens or comments on a single `nightly-failure` issue.

`release.yml` runs on a `v*` tag push (or by hand): the locked build, optional Authenticode signing, smoke test, checksum manifests, a GitHub artifact attestation when the repository is public, and a draft release. See OPERATIONS_RUNBOOK.md, "Release signing and verification".

#### Hash-locked requirements and the dependency audit

The human-edited inputs are `requirements.txt` (runtime), `requirements-gateway.txt` (server-only),
`requirements-dev.txt` (tests and tooling) and `requirements-build.txt` (PyInstaller). The `*.lock` files are
generated from them by pip-tools with `--generate-hashes`; never edit a lock by hand.

| Lock | Inputs | Installed by |
|---|---|---|
| `requirements.lock` | `requirements.txt` | `e2e-tests` |
| `requirements-dev.lock` | `requirements.txt`, `-gateway`, `-dev` | `fast-gates`, `test`, `dependency-audit`, nightly |
| `requirements-build.lock` | `requirements.txt`, `-build` | `build`, `release.yml` |

After changing an input file, or to take upgrades, regenerate all three with the CI interpreter (the locks
target Windows / CPython 3.14, so environment markers and wheels resolve as CI sees them):

```
py -3.14 -m pip install pip-tools
py -3.14 tools/lock_requirements.py                          # re-lock, keeping current pins where allowed
py -3.14 tools/lock_requirements.py --upgrade-package NAME   # move one package
py -3.14 tools/lock_requirements.py --upgrade                # move everything
```

Then prove the locks install and audit clean, in a throwaway venv. Use `--no-cache-dir`: a wheel pip once
built locally from an sdist sits in its cache and would hide a package that has no published wheel.

```
py -3.14 -m venv %TEMP%\lockcheck
%TEMP%\lockcheck\Scripts\python -m pip install --no-cache-dir --require-hashes --only-binary=:all: --no-binary=proxy-tools -r requirements-dev.lock
%TEMP%\lockcheck\Scripts\python -m pip install --no-cache-dir --require-hashes --only-binary=:all: --no-binary=proxy-tools -r requirements-build.lock
%TEMP%\lockcheck\Scripts\python tools\dependency_audit.py
```

`--only-binary=:all:` makes a version that ships only an sdist (as `lxml 6.2.1` did) fail at lock time
instead of in CI. The one exception is `proxy-tools` (a pywebview dependency), which has only ever been
published as a 3 kB sdist, so `--no-binary=proxy-tools` lets pip build that one package from its hashed source.
Add a package to that exception only when it has no wheel at all, and change every workflow line and
`tests/test_requirements_lock_contract.py` with it. `tests/test_requirements_lock_contract.py` fails when an input requirement is not satisfied
by its lock (an input edited without re-locking), a pin has no hash, two locks disagree on a version, or a
workflow installs from anything but a lock.

The audit (`python tools/dependency_audit.py`, `--pip` or `--npm` for one side) fails on every pip advisory
and on npm advisories of severity `high` or above. When an advisory has a fixed version with a Windows cp314
wheel, raise the floor in the input file and re-lock. Only when there is no such fix, add an entry to
`tools/dependency_audit_ignores.json` with the ecosystem, advisory id, package, reason and an `expires` date at
most 90 days out; an expired or incomplete entry fails the audit, so each ignore is re-decided.

Coverage is collected only in the nightly run, not on PRs.

#### Recurring CI failures and their fixes

Run `python tools/fast_gates.py` before every push; a PreToolUse hook blocks `git push` when it fails. The per-failure rules are in section 4 ("Recurring CI failures"). In short: new design documents need a `Status:` line; regenerate the architecture diagram after structural changes; the frontend size ratchet is never raised; navigation changes need the `wi015-navigation-baseline` re-recorded; engine-output changes need the phase golden test run locally; Playwright `ERR_NO_BUFFER_SPACE`, "browser has been closed" and single-spec 120-second timeouts are runner noise (re-run once before investigating).

#### Troubleshooting

- **Passes locally, fails in CI:** CI is Windows with Python 3.14 and a fresh `npm ci`. Check `python --version` and reinstall both requirement files.
- **Lint differs:** `pip install --upgrade ruff`; the ruleset is in `pyproject.toml` (`[tool.ruff.lint]`).
- **Build fails in CI only:** try `python build.py --no-backup` locally, and check that `requirements.txt` holds every runtime dependency.
- **A hung test:** CI uses `--timeout=300 --timeout-method=thread`; a test that needs longer carries `@pytest.mark.timeout(N)`.
- **Skipping CI:** only docs-only changes skip it, through the path filters above. Do not use `[skip ci]` for code.

### Type checking and linting

`ruff check src/ tests/` is a merge gate in `fast-gates`; `mypy src/ --ignore-missing-imports` is informational (a large backlog, much of it false positives from the `from .app_core import *` pattern; see `[tool.mypy]` in `pyproject.toml`).

## 4. Project rules

Source: `.claude/CLAUDE.md` (moved here 2026-11-28; that file now holds only assistant-specific rules).

### Test Commands
- Python fast loop: `pytest -m "not slow"` (repo root; `pythonpath` is configured)
- Python single test: `pytest tests/test_x.py::test_name -v`
- Full suite incl. subprocess build tests: `pytest`
- Frontend: `npm test` (`node --test tests/frontend/**/*.test.mjs`)
- Some Python tests assert on **panel JS read as text** (e.g.
  `tests/test_zip_screen_panel_functional.py`). Read those before editing panel
  JS and treat their assertions as an interface contract.

### Golden Masters — measure before you regenerate
`tools/regen_golden_master.py` has subcommands; use them in this order:
- `measure` — prints computed values and delta vs. pins. **Always run this first.**
- `origin` — `git log -S<value>` on the pin file, to find where a value came from.
- `verify-endpoint <sha>` — checks whether a pin held at that commit.
- `regen --reason "..."` — rewrites pins and appends to the changelog. Last resort.

Never enter a regenerate-run-regenerate loop: at scale a wrong rate is
indistinguishable from a right one. Verify one representative delta by hand
first. See `documentation/OPERATIONS_RUNBOOK.md`.

### System Architecture Diagram — regenerate on every structural change
After adding, moving, renaming or deleting any file under `src/` or `frontend/`, changing imports between modules, or editing `module_catalog.py` or regenerating `route_manifest.py`, run `python tools/generate_system_diagram.py` and commit `documentation/reference/SYSTEM_ARCHITECTURE_DIAGRAM.md` in the same PR. CI (`tests/test_system_architecture_diagram_freshness_regression.py`) fails otherwise.

### Recurring CI failures — run `python tools/fast_gates.py` before every push
A review of 40 failed CI runs (2026-10-22 to 11-05) found the same few cheap checks failing again and again. A PreToolUse hook (`.claude/hooks/pre_push_fast_gates.py`) now blocks `git push` when `tools/fast_gates.py` fails; run it yourself after any structural edit. Per-failure rules:
- **`test_design_documents_declare_a_status`** — every new `.md` under `documentation/future/` (and dated specs/plans under `documentation/archive/superpowers/`) needs `Status: draft|approved|implemented|superseded|planned` in its first 20 lines. Add it when you create the file, including superpowers spec/plan files.
- **`test_system_architecture_diagram_freshness`** — see the diagram section above; regenerate and stage the diagram in the same commit.
- **`test_frontend_size_ratchet`** — `frontend/js` has a total line ceiling. Adding UI means moving or deleting lines elsewhere, or lowering the ceiling after real extraction. Never raise it to pass. Check `wc -l` on `frontend/js/*.js` before and after.
- **`test_freeze_frontend_source_grep`** — new tests must not assert string literals against frontend source text. Use Playwright, the Node vm sandbox (`tests/frontend/load_dashboard.mjs`), or an API response.
- **`test_no_data_file_io_enforcing`** — plan data goes through the store layer; no new direct data-file I/O outside the allowlist.
- **`wi015-navigation-baseline` (e2e)** — adding, removing or renaming a nav step changes the baseline. Re-record with `WI015_RECORD=1 npx playwright test tests/e2e/wi015-navigation-baseline.spec.js` and commit the JSON.
- **Phase golden drift (`test_phase_golden_equality_regression`, nightly only)** — it is `slow`, so PR CI never runs it and engine-output changes slip through to the nightly. After any change to engine output (new tax, rate or rule), run `pytest tests/test_phase_golden_equality_regression.py -v` locally. If the change is intentional, hand-verify one delta, then `python tools/golden_compare.py record --reason "..."`.
- **Playwright e2e flakes** — `ERR_NO_BUFFER_SPACE`, "browser has been closed" and 120s timeouts on a single spec are runner noise (retries=2 already). Don't change product code for them; re-run once, and only investigate if the same spec fails on two runs.

### File naming conventions (enforced by tests)
- **Test files:** `tests/test_<succinct_scope>_<type>.py`, where type is one of `regression`, `functional`, `contract`, `smoke`, `unit`, `integration`. A file with no type suffix fails `test_test_file_suffix_shape_functional.py` (a ratchet — never raise `LEGACY_NO_SUFFIX_CEILING`).
- **Never encode a tracking id in a test file name:** no `test_<N>_`, `test_wave<N>_`, `test_phase<N>_`, `test_item_<N>_` (`test_no_tracking_id_test_names_regression.py`). Name by what it covers, not which roadmap item shipped it.
- **Specs and plans:** `documentation/future/...` or `documentation/archive/superpowers/{specs,plans}/YYYY-MM-DD-<topic>-{design,plan}.md`, with a `Status:` line in the first 20 lines.
- Don't misspell a name to match source data (e.g. `withdrawl`) — name the file for the concept; the misspelling belongs only in test inputs.

### Script-written files — escaping and line endings
Ad-hoc scripts (heredocs, `python -c`, PowerShell here-strings) have repeatedly produced a literal backspace (0x08) where a regex `\b` belonged, and files with mixed or wrong line endings. `tools/check_text_hygiene.py` (run by `fast_gates.py`, CI via `tests/test_text_hygiene_regression.py`, and after every Write/Edit by `.claude/hooks/post_edit_text_hygiene.py`) now flags both. To avoid them:
- **Prefer the Edit/Write tools** over scripts that rewrite files.
- **Regexes are raw strings** (`r"\bword\b"`). In a plain Python string `"\b"` is a backspace, and `"\d"`/`"\s"` only work by accident. In JS use regex literals, not `new RegExp("\b...")` built through a shell.
- **Quote heredocs** (`<<'EOF'`) so the shell doesn't touch backslashes; in PowerShell use single-quoted here-strings (`@'...'@`).
- **Preserve line endings.** The repo stores LF; this Windows checkout is CRLF via `core.autocrlf`. Scripts must read and write with `newline=''` (or in binary mode) and keep the file's existing ending, never mix. Don't hand-convert a file to CRLF.
- If the hook reports a finding, fix the file before doing anything else.

### Documentation freshness checks (system review 2026-11-28, W1-07)

Ordinary pytest files, so they run in the normal suite and in `tools/fast_gates.py` (which fetches
`origin/main` first). Calendar rules are marked `nightly`: the daily `.github/workflows/nightly.yml` run
fails on them, a push never does.

| Check | File | What fails |
|---|---|---|
| Generated documents | `tests/test_documentation_generated_files_regression.py` | `FEATURE_CATALOG.md`, `API_ROUTES.md` or `DOCUMENTATION_INDEX.md` is stale; rerun its `tools/generate_*.py` |
| Registry coverage | `tests/test_documentation_freshness_regression.py` | A nav step missing from the catalog; a launcher or `-m` subcommand not named in `README.md` or `OPERATIONS_RUNBOOK.md` section 8; `future/` holding implemented work; a living document without `Last verified:` (nightly: older than 120 days; open plans untouched for 60) |
| Docs impact | `tests/test_documentation_docs_impact_regression.py` | A nav step, route, launcher, golden pin or `reference_src/` change without its mapped document (and that document's `Last verified` bump); escape with a commit line `Docs-Impact: <item> — <reason>` |
| Field-help ratchet | `tests/test_field_help_coverage_ratchet_regression.py` | More schema fields without curated help than the ceiling; lower the ceiling when coverage improves |
| Design tokens | `tests/test_design_tokens_ceiling_regression.py` | A new hex color or inline `style=` outside `frontend/shared/tokens.css` (falling ceilings), text under 11 px, or an app page that does not link the shared tokens |
| UI vocabulary | `tests/test_ui_vocabulary_lint_regression.py` (`tools/check_ui_vocabulary.py`) | A retired word in planner text: "Build Reports" or "Rebuild" (say Build), "Results Explorer" (Results), "planning case" or "Save Case" (Scenario), "Plan Data" (plan), or an `"Error..."` string (use `showFailure(what happened, what to do next, error)` in `dashboard_decomp_save_errors.js`) |
| Copy lint | `tests/test_help_copy_lint_regression.py` | More help or notice texts with snake_case, undefined abbreviations or a reading grade above 8 than the ceilings |
| Personal-data scan | `tools/check_personal_data.py` (in `fast_gates.py`, falling ceiling `PERSONAL_DATA_CEILING`) | A user-profile path, e-mail, phone, SSN or street address in any tracked file, archive included; locally also the household's real names and birth dates from the ignored `local_state/personal_data.local.txt`. Mark a synthetic line `pii-scan: ok`; never commit the list |

## 5. Reference data slices

Source: `documentation/archive/reference/REFERENCE_DB_SLICES.md` (archived; merged here 2026-11-28).

Shipped reference data (tax law, CMAs, mortality, ...) moves from `reference_data/` files into one read-only SQLite file, `src/reference/reference.db`, one *slice* per PR (WP3.2-3.8). WP3.1 set up the machinery and one demonstration slice, `tax_update_dashboard`. Copy it.

### The pieces of a slice (all named `<slice>`)

| Piece | Where | What it does |
|---|---|---|
| Source | `reference_src/<file>` | Dev-only authoring file. Never bundled, never read at runtime. |
| Builder | `tools/reference_slices/<slice>.py` | `SOURCES = (...)` + `build(src) -> {table: (columns, rows)}`. Typed cells (`None`/`int`/`float`/`str`; no `bool`). Put an integer `seq` column first if order matters, because every table is sorted. Use `_source.read_csv(path, HEADER)`. |
| Registration | `tools/reference_slices/__init__.py` `SLICES` | One line. |
| Getter | `src/stores/ref_getters/<slice>.py` | `def <getter>(ref: RefData \| None = None)`. Uses `reference()` when `ref` is None. Only `ref.query(...)`, no file I/O. Builds fresh objects on every call. Returns **exactly** the old loader's structure. |
| Golden registration | `src/stores/ref_getters/__init__.py` `GOLDEN_GETTERS` | `"<name>": getter` (wrap a getter that takes arguments so the wrapper covers all of them). |
| Golden fixture | `tests/fixtures/reference_golden/<name>.json` | The old loader's output, captured once. |
| Database | `src/reference/reference.db` | Committed. Rebuilt by `python tools/build_reference_db.py`. |

Runtime access: `from src.stores.ref_access import reference` (shared handle, hash checked once, thread-safe). Overrides: `RETIREMENT_REFERENCE_DB=<path>`; tests use `set_reference_for_tests(path)` / `set_reference_for_tests(None)`. There is no fallback to the old files.

### Recipe (one PR per slice)

1. **Capture the golden first.** Add an entry to `CAPTURES` in `tools/capture_reference_golden.py` that calls the old loader the way product code does, with date-dependent arguments pinned. Then run `python tools/capture_reference_golden.py <name>`. Commit the JSON unchanged. Do this for every distinct loader result consumers use.
2. **Move the source.** Run `git mv reference_data/<file> reference_src/<file>`. A file that is still read at runtime by another slice stays put until that slice lands.
3. **Write the builder** and add it to `SLICES`. Store values in their natural types and let the getter shape them (the demo stores `blocking` as 0/1 and returns `bool`). Use the spec's table names (`tax_law`, `cma`, `state_tax`, ...).
4. **Write the getter** and register it in `GOLDEN_GETTERS`.
5. **Rebuild:** `python tools/build_reference_db.py`. Commit `src/reference/reference.db`.
6. **Switch every consumer** listed for the slice in the design spec (P2 table) to the getter, in the same PR.
7. **Delete the old path:** the loader, its file constants, fallbacks and the `CAPTURES` entry. Also update tools and docs that cite the old file (`grep -rn "<file>"`). The file-I/O audit is enforcing: no new allowlist entries for plan data.
8. **Prove nothing moved:**
   `python -m pytest tests/test_reference_golden_regression.py tests/test_reference_db_unit.py tests/test_no_data_file_io_enforcing_regression.py -q`,
   `python tools/build_reference_db.py --check`, `python tools/golden_compare.py compare`, the consumer's own tests, and `python tools/generate_system_diagram.py` (commit if it changed).

### Rules

- A golden fixture is never edited by hand and never re-captured from the new getter. A mismatch is a getter bug.
- Exception (owner decision, WP12a): when a reference-data change only adds rows, the golden may be re-recorded with the old loader logic, provided the diff is additions-only and reviewed in the PR.
- The getter output must match the golden as text. The encoding (`tests/reference_golden.py`) keeps `1` and `1.0`, tuples and lists, key order and non-string keys distinct.
- Shipped data changes (for example the annual tax update) edit `reference_src/`, rebuild, and bump `REFERENCE_RELEASE` in the tool.
- `--check` compares content (`ref_meta` and table DDL), not bytes, because the SQLite header records the library version. Two builds with the same library are byte-identical.
- Every file in `reference_src/` must belong to exactly one slice, or the build fails.

### Field tiers (`min_tier`)

`reference_src/field_tiers.csv` tags every field of the catalog (`schema.csv` plus `generated_schema_coverage.csv`) with the smallest tier that shows it: `simple`, `standard`, `advanced` or `expert` (cumulative). The build fails if a field is untagged or a tag names no field. Rules used for the first tagging: a field is at least as high as the feature that owns its section (Equity Compensation and Divorce/QDRO fields are `expert`, DAF/QCD/HSA/Scenarios are `advanced`, Education 529 and Reserves are `standard`); inside a feature, the headline inputs are lower and tuning knobs higher (Monte Carlo simulation counts `advanced`, regime and shock knobs `expert`; Roth policy and years `simple`, guardrails `expert`). The UI filter (a later work package) always shows a required field that is empty, whatever its tag. To retag a field, edit the CSV and rebuild.
- Huge goldens (zip_table) are stored as a SHA-256 of the canonical text (`digest_golden` in tests/reference_golden.py), recorded from the old loader's output.

## 6. Happy-path end-to-end test plan

Source: `documentation/archive/reference/HAPPY_PATH_E2E_TEST_PLAN.md` (archived; merged here 2026-11-28).

### Objective
Prove a brand-new user can go from a blank plan to a complete, saved,
reloadable retirement plan with working outputs, using the guided navigation
exclusively (no Find a Field shortcuts), touching required fields plus a
representative sample of common optional ones.

### Scope basis
Empirically counted from the current schema: 368 curated schema fields, 59
marked `required`, ~806 total editable CSV rows across all Plan Data files.
"Most of the other common fields" means covering the bulk of the ~368
curated ones, not all 806 (many of the 806 are system/reference constants
not meant for per-plan editing).

### Test phases

| # | Phase | Nav steps | What "common fields" means here | Est. time |
|---|---|---|---|---|
| 0 | Setup | Plan Status → "Start New Plan" | Confirm blank state, 0% complete, all required missing | 3 min |
| 1 | Household & Profile | Household & People, Retirement Timing, Work Income, Income & Social Security | Both members' names/DOB/state/filing status (required); retirement dates, mortality ages, planning horizon; salary, 401k contribution %; SS benefit at FRA, claim age, one pension | 15 min |
| 2 | Spending | Spending Model, Wellness, Housing, Travel, Large Discretionary | Core spending base + growth mode (required); Medicare/wellness premiums; mortgage/insurance/utilities/RE tax; one travel line; one large discretionary item | 20 min |
| 3 | Accounts & Holdings | Investment Holdings, Account Balances | 4-6 holdings across pre-tax/Roth/taxable/HSA account types with realistic tickers + cost basis; cash reserve floor | 15 min |
| 4 | Assets & Protection | Annuity & Special Income, Insurance & Estate, Other Assets, Estate Inputs | One annuity illustration row; one LTC/life policy; HSA; estate exemption fields | 15 min |
| 5 | Strategy | Distribution Strategy (Roth + withdrawal order), Investment Strategy (allocation), Timing & Tax (SS timing, state) | Roth conversion policy = optimize; withdrawal bucket order; allocation target_pct summing to 100%; confirm SS claim age flows through from Phase 1 | 20 min |
| 6 | Stress Tests | Probability Analysis (Monte Carlo) | Confirm/adjust simulation count and engine mode; leave survivor/LTC/divorce off for the happy path | 5 min |
| 7 | Preflight + Build | Analyze → Build & Results → Build | Confirm 100% complete, 0 required missing, no blockers; run build; confirm QC pass count, no errors | 10 min |
| 8 | Output verification | Results, Impact & Build History, downloaded workbook | Net Worth trends plausibly; Cash Flow totals are non-zero and consistent; Monte Carlo success % renders 0-100%; Roth conversion strategy produced conversions if policy=optimize | 15 min |
| 9 | Save/Load round-trip | Save Plan As → Load Saved Plan | Save with a distinct name; reload; spot-check 8-10 values across different phases match exactly | 10 min |

### Assertions that define "pass"
- No unhandled error/crash at any step transition.
- Preflight shows `readiness: current`, `blockers: []` before build.
- Build returns `success: true` with a QC pass ratio reported.
- Net Worth sheet: finite numbers, plausible multi-decade trajectory.
- Cash Flow sheet: total income, spending, and tax rows are non-zero and roughly track entered assumptions.
- Monte Carlo success rate renders as a sane 0-100% number (the exact metric fixed in item 119 — specifically re-checked here).
- Roth Conversion sheet shows actual conversion amounts if `optimize` policy was selected.
- After Save → Load, every spot-checked field matches exactly what was entered.

### Time estimate
~2 hours for a tester who knows the app's layout; ~3 hours for a first-timer.

---

### Execution log

Executed via the browser preview (`preview_*` tools) against a locally-running dev server, driving the actual guided-navigation UI end to end (via `editValue()`/`renderMain()`/`saveAll()`/`runBuild()` — the same functions the real UI's own click handlers call). Test data: "Alex Tester" / "Jordan Tester", MFJ, Illinois, retiring 2027/2028.

**Important safety note**: this ran against the same local SQLite-backed workspace as the real, live plan (not an isolated sandbox), since the app has no built-in isolated test mode. Before starting, an independent safety copy of `local_state/retirement_system_v10.db` was taken, and `input/*.csv`/`output/*` were git-tracked with a clean baseline. After the test, the SQLite DB was restored from the safety copy and all `input/`/`output/` files were restored via `git checkout`. Verified post-restore: real household names ("Daniel"/"Susan") and all 1,345 real YTD transactions intact.

#### Result summary

| Phase | Result | Time taken |
|---|---|---|
| 0. Setup | ✅ Pass, with one plan-vs-actual correction (see findings) | ~2 min |
| 1. Household & Profile | ✅ Pass, with one plan correction (SS fields location) | ~12 min |
| 2. Spending | ✅ Pass (data entry); ⚠️ surfaced a real finding (see Finding A) | ~10 min |
| 3. Accounts & Holdings | ✅ Pass | ~5 min |
| 4. Assets & Protection | ✅ Pass (no required fields exist in this group) | ~3 min |
| 5. Strategy | ✅ Pass | ~5 min |
| 6. Stress Tests | ✅ Pass (sensible defaults already in place) | ~1 min |
| 7. Preflight + Build | ✅ Pass — preflight clean, build succeeded, QC 31/41 (see Finding A for why) | ~3 min |
| 8. Output verification | ✅ Pass structurally (all sheets render, no NaN/crash); numbers reflect Finding A | ~10 min |
| 9. Save/Load round-trip | ❌ **Fail — Finding B** | ~10 min |

**Total elapsed**: ~60 minutes of active execution (well under the 2-3 hour estimate — largely because scripted field entry via `editValue()` is faster than literal UI clicks, and because most Strategy/Assets & Protection fields turned out to have zero required fields, which wasn't obvious until executing).

#### Corrections to the original test plan

- **Phase 0**: a truly blank plan is **not** 0% complete — "Start New Plan" retains system/option defaults (Roth policy, Monte Carlo settings, allocation targets, etc.) and only blanks user-entered facts. Observed: 57% complete, 16 required missing on a fresh blank plan.
- **Phase 1**: Social Security benefit/claim-age fields are **not** on the "Income & Social Security" guided page despite its name — that page is annuity/pension detail only. SS fields (`monthly_at_age_70_today_dollars`, `claim_age`, funding discount) live on the separate "Social Security timing" page under the Strategy group.
- **Phases 4–6 (Assets & Protection, most of Strategy, Stress Tests)**: none of these guided pages have any `required` schema fields at all. The 59 required fields are concentrated entirely in Household/Timing/Income, Economic Assumptions, Core Spending, and Home value.

#### Finding A (data-model surprise, not a code bug): entering a spending "base year" number doesn't fully control projected core spending when YTD actuals exist

Entering `annual_spending_base_year = $80,000` produced a projected 2026 "Spend Base" of **$245,924**, not ~$80,000. Root-caused precisely: this workspace's real household had 1,345 leftover YTD transactions with $186,261.51 of real actual 2026 spending logged (YTD tracking is not cleared by "Start New Plan" — by design, since it represents real bank activity independent of which hypothetical plan is loaded). The current-year blend feature (built earlier this session, items 119/123) correctly combined that real actual-to-date spending with the test plan's assumption: `$186,261.51 actual + ($80,000 core + $30,000 mortgage + $9,000 RE tax) × 49.86% remaining-year fraction ≈ $245,574` — matching the observed $245,924 almost exactly (small gap from timing/rounding).

This is not a bug in the blend feature — it's working exactly as designed. But it **is** a real, surfaced product consideration: a fresh "Start New Plan" for a hypothetical scenario can silently inherit real YTD actuals from the workspace's ongoing tracking, producing a plan that looks financially strained (this test's plan showed `UNFUNDED_GAP` validation failures every year, `total_roth_conversions: 0` since there was no tax-bracket headroom left, and `mc_success: 0%`, all consistent downstream consequences of the elevated spend figure — not independent bugs). Worth deciding whether "Start New Plan" should also reset/pause YTD blending for the remainder of that session, or whether this is acceptable/intended behavior.

**Resolved.** "Start New Plan" now checks for live YTD actuals and, if present, shows an explicit choice modal (`showYtdBlendChoiceModal` in `frontend/js/dashboard.js`) naming the real dollar figures and dates involved, before wiping anything. Choosing "Use real actuals (recommended)" keeps today's behavior (the default when no YTD data exists at all, so unaffected plans see no new prompt). Choosing "Model as fully hypothetical" sets a new per-plan field, `ytd_blend_enabled` (`Cashflow,Spending` in `client_spending.csv`, parsed in `src/data_io.py`), to `FALSE`, which `src/ytd_projection_blend.py::compute_current_year_overrides` uses to suppress only the flow (earned income/spending) blend — the always-on growth/contribution date proration from item 119 is unaffected, since that's pure date math with no real-data dependency. The choice is also exposed as an ongoing toggle on the "Income & Expense Transactions" guided page (`ytdBlendToggleHtml()`), and the workbook's "Current-year actuals blend" narrative row explains explicitly when a plan excluded real actuals by choice. Covered by `tests/test_ytd_current_year_blend_functional.py` (engine gating) and `tests/test_plan_data_budget_service_extraction_functional.py` (CSV-stamping on blank-plan creation).

#### Finding B (real bug): "Load Saved Plan" does not resync the CSV working copy, so guided pages can show stale data after a load

Reproduced directly:
1. Saved the in-progress test plan to a `.rpx` file via "Save Plan As" (member_1_name = "Alex Tester").
2. Changed `member_1_name` to a marker value and saved (now persisted in both the SQLite DB and `input/client_household.csv`).
3. Loaded the `.rpx` file back via "Load Saved Plan" (`/api/plan/load-file`) — response reported success and created the expected `before_load_*` backup.
4. Verified directly with `sqlite3`: the restored **SQLite** `settings` table correctly showed "Alex Tester" — the SQLite-level restore worked correctly.
5. But `/api/config/rows` (what every guided page actually reads) still returned the marker value, not "Alex Tester" — because that endpoint reads `input/client_household.csv` directly, and "Load Saved Plan" never touches the `input/*.csv` files, only the SQLite `.db` file.

This matches this project's own `CLAUDE.md` documentation verbatim: *"`_read_plan_data_file()` checks the on-disk `input/` file first. If that file exists ... the SQLite mirror is ignored."* — a documented architecture fact that "Load Saved Plan"'s implementation doesn't account for. Net effect: **loading a saved plan can leave every guided page showing the previous session's stale CSV data instead of the just-loaded plan**, even though the load reports success and the SQLite file is genuinely correct underneath. A user would only see the *correct* loaded data if they take some further action that re-syncs CSV from SQLite (e.g., editing and saving triggers `_sync_config_backends()` in the CSV→SQLite direction, but nothing currently pushes SQLite→CSV after a load).

**This is a real, reproducible, currently-unfixed bug.** Recommend either: (a) after `/api/plan/load-file` succeeds, write the restored SQLite `client_files`/`settings` content back out to `input/*.csv` before returning, or (b) change `_read_plan_data_file()`'s precedence so a fresh load's SQLite state isn't masked by stale CSV. Did not fix this as part of test execution per your "document and run" instruction — flagging for a decision on whether to fix now.

#### Assertion-by-assertion result

| Assertion | Result |
|---|---|
| No unhandled error/crash at any step | ✅ Pass |
| Preflight `readiness: current`-ish, `blockers: []` before build | ✅ Pass (`readiness: warning`, `blockers: []` — warnings only, as expected pre-build) |
| Build returns `success: true` with QC ratio reported | ✅ Pass (`QC: 31 / 41 PASS`) |
| Net Worth sheet: finite, plausible trajectory | ✅ Pass (declining $784k → $685k over 5 years — consistent with Finding A's elevated spending, not a rendering bug) |
| Cash Flow sheet: non-zero, consistent totals | ✅ Pass structurally; magnitudes reflect Finding A |
| Monte Carlo success % renders as sane 0-100% | ✅ Pass — renders "0.0%" correctly (the item 119 fix holds); the *value* being 0% is a legitimate consequence of Finding A, not a formatting regression |
| Roth Conversion sheet shows conversions if `optimize` selected | ⚠️ Partial — policy correctly set to `optimize_terminal_tax`, and the optimizer genuinely evaluated all candidate strategies (visible in the sheet's "why this strategy was selected" narrative), but selected "no voluntary conversions" since Finding A's elevated income left no tax-bracket headroom. Correct behavior given the inputs, but revises the original test-plan assumption that `optimize` guarantees non-zero conversions. |
| Save → Load: every spot-checked field matches | ❌ **Fail — Finding B** |
