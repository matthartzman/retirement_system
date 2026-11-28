# Retirement Planning System — Current System Design Spec

Generated: 2026-08-29, updated 2026-11-12 (PDF claims removed; no PDF output exists), 2026-09-30 (§7.3 nav model, housing optimizer,
Spending Adjustments; WI-703), and 2026-10-12 for WP11 (file-free storage: plan
data in the plan file, per-install state in `app.db`, CSV only through
`csv_exchange`). This describes the system as implemented in the
current codebase, verified against source (not against prior design docs).
Where an earlier design intent has been superseded, this document describes
only what the code does now. See `documentation/reference/FUNCTIONAL_SPEC.md` for the
companion functional/behavioral spec.

## 1. Purpose

A local-only desktop retirement planning system. It combines structured
household plan data, investment holdings, spending actuals, market pricing,
a deterministic + Monte Carlo projection engine, and advisor-grade reporting
into one guided workflow, running entirely on one machine for one household
at a time.

## 2. System context

```mermaid
flowchart LR
    User["Desktop user"] --> UI["Frontend SPA (frontend/)"]
    UI --> Runtime["Local route registry\n(src/server + src/http_runtime)"]
    Runtime --> PlanDB["SQLite plan file: workspace plan.rpx\n(plan rows, flat datasets, build results)"]
    Runtime --> AppDB["SQLite app.db: local_state/app.db\n(settings, plan registry, audit, price cache)"]
    Runtime --> Files["CSV import/export only (csv_exchange)"]
    Runtime --> Pricing["Market pricing providers + cache"]
    Runtime --> BuildProc["Build subprocess\n(tools/build_workbook.py)"]
    BuildProc --> Engine["Projection engine\n(src/projection_pipeline.py → src/projection_stages)"]
    Engine --> Reporting["Reporting layer (src/reporting/)"]
    Reporting --> Outputs["output/plans/PLAN_ID/: xlsx, html dashboard\n(build results are rows of the plan file)"]
    Outputs --> UI
```

## 3. Runtime architecture

### 3.1 Entry points

- `main.py` — sets `RETIREMENT_SYSTEM_*` local-mode environment defaults
  (`APP_MODE=LOCAL`, `WORKSPACE_ID=local`, `DASHBOARD_PORT=5050`,
  `REQUIRE_API_TOKEN=NO`), runs a one-time at-rest Plan Data migration, then
  dispatches to desktop or server mode. In the frozen exe, any argument
  ending in `.py` is handled by a script-runner branch (`runpy.run_path`) —
  this is how the build subprocess launches from a packaged app.
- `src/desktop_app.py` — desktop mode: opens a PyWebView native window on
  `frontend/index.html`.
- `src/desktop_api.py` (`DesktopApi`) — the JS↔Python bridge for desktop
  mode. `frontend/js/pywebview_bridge.js` intercepts every `fetch()` call and
  routes it through `window.pywebview.api.request(method, url, body)` →
  `DesktopApi.request()` → `app.test_client()` (the in-process
  `wsgi_facade.TestClient`). **No HTTP socket is ever opened in desktop
  mode** — it drives the identical route registry in-process. Binary
  downloads are special-cased: written to a temp file, then opened via
  `os.startfile`/`open`/`xdg-open`.
- `src/http_runtime/server.py` — server mode: a stdlib `ThreadingHTTPServer`
  on `127.0.0.1:5050`, opening a browser tab.
- `src/http_runtime/wsgi_facade.py` — a dependency-free, hand-built
  Flask-compatible facade: `Flask`, `Response`, `request`/`g` (via
  `contextvars`), route compilation (`<name>`, `<int:name>`, `<path:name>`),
  before/after-request hooks, `jsonify`, `send_file`, and an in-process
  `TestClient`. There is no Flask/Werkzeug/Jinja dependency anywhere in the
  packaged app.

Both launch modes route through the same `src.server.create_app()` object
and the same route/service code — the only difference is whether requests
arrive over a real socket or an in-process test client.

### 3.2 Request lifecycle

- **Server mode:** browser → TCP socket → `_Handler._handle()` parses the
  raw HTTP request → `app.handle_http(...)` → `Flask.dispatch_request`
  (`before_request` hooks including the security gate, route match,
  `after_request` including local CORS) → a route function in
  `plan_routes.py` / `workbook_routes.py` / `admin_routes.py` /
  `base_routes.py` → typically delegates to a `src/server_services/*.py`
  module → reads/writes the active plan file (`plan.rpx`) and/or `app.db` → `jsonify(...)`.
- **Desktop mode:** identical, minus the socket — see §3.1.

### 3.3 Route registration and module structure

Routes are registered as decorator side effects at import time. `src/server/
__init__.py` imports `base_routes`, `workbook_routes`, `plan_routes`,
`import_export_routes`, `admin_routes` — in that order, purely for their `@app.route(...)`
registration side effects. Each of those files does `from .app_core import *`
(plus `from .security_audit import *`, re-exported through `app_core`) to
share the `app` object, helper functions, and constants — a single shared
namespace, not separately-scoped modules.

`src/server/route_manifest.py` is **not a route module** — every actual
`@app.route` call lives in the five route files above (`plan_routes.py` holds
the large majority). `route_manifest.py` is a hand-maintained ownership
manifest used for documentation/introspection tooling only.

`src/server_services/*.py` hold the business logic behind most routes,
deliberately HTTP-framework-agnostic: they take plain dicts/paths/callables
and return `(payload, status)` tuples. The route layer owns permission
checks, request parsing, and JSON serialization; services own everything
else. Current service modules: `base_service`, `admin_service`,
`build_service`, `build_job_service`, `blank_plan_service`, `config_service`,
`conversion_service`, `demo_plan_service`, `holdings_service`,
`plan_file_service`, `plan_forms_service`, `plan_tier_service`,
`portfolio_service`, `pricing_service`, `rental_service`, `report_service`, `secret_service`,
`spending_service`, `strategy_asset_service`, `ytd_service`.

### 3.4 Route groups

The route inventory is not repeated here, because a hand-kept table drifts.
`src/server/route_manifest.py` (`ROUTE_MODULES`) lists every route by group
(build/results, app shell, runtime, plan data, rental, plan config, pricing,
spending, YTD, strategy/assets, portfolio, secrets, admin and so on), and
`documentation/reference/API_CONTRACTS.md` documents the curated subset of
stable contracts. Each group is served by one of the route files in section
3.3 and delegates to the matching `src/server_services/*_service.py` module
(for example the build routes to `build_service.py`, `build_job_service.py` and
`report_service.py`; the plan-file lifecycle routes to `plan_file_service.py`;
the rental routes to `rental_service.py`).

### 3.5 Workspace and paths

`src/platform_runtime.py` distinguishes `package_root()` (code, read-only
assets) from `workspace_root()` (writable `output/`, `local_state/`,
`saved_plans/`, and `input/`, which the app creates but does not keep plan
data in; redirectable via
`RETIREMENT_SYSTEM_WORKSPACE_ROOT` for tests). `src/workspace_context.py`
layers desktop-only path helpers over it. `active_workspace_id()` /
`active_client_id()` are hardcoded to the literal string `"local"` —
multi-tenant plumbing (`workspace_id`, `client_id` parameters) is present
throughout the codebase but always resolves to this one value; there is no
multi-tenant capability in the current package.

**Path resolution in the frozen exe:** `BASE_DIR` in `app_core.py` resolves
to `_internal/` (the PyInstaller bundle root), not the exe's parent
directory. Writable user data must be resolved relative to `sys._MEIPASS` or
the exe path, not `BASE_DIR`, in frozen mode. A frozen build ships the seed demo
plan (`src/reference/demo_seed.rpx`) and the read-only reference database
(`src/reference/reference.db`), not the `input/demo` CSV folder.

### 3.6 Multi-user server (remote mode, branch stack not yet merged)

A second way to run the app, for about 10 mutually untrusting users on one always-on Windows server, reached
through Tailscale Funnel. Desktop and local server modes are unchanged. Design: `documentation/archive/multi-user/multi-user-server-plan.md`
and the phase documents listed at the end of this section. Nothing here has run with real users: the security
review's verdict is NO-GO until its six conditions are met.

Shape: browser -> Funnel -> **gateway** (login, TOTP, CSRF, reverse proxy) -> one **worker** per user, each the
ordinary app server in remote mode, bound to 127.0.0.1 and run under that user's own Windows account.

- **Remote mode** (Phase 1). `python -m src.remote_worker --workspace <data/users/ID> --provision demo|blank|none`
  runs the normal `src.server.create_app()` with `RETIREMENT_SYSTEM_REMOTE_MODE=1`. The supervisor must set
  `RETIREMENT_SYSTEM_SERVER_API_TOKEN` in the environment (never argv); every request needs it as `X-API-Token` or
  Bearer. The worker binds 127.0.0.1 on an ephemeral port, prints `RETIREMENT_WORKER_READY {json}` and writes the same
  JSON to `--port-file`, and exits if `--parent-pid` ends. `src/server/remote_allowlist.py` is a method+route
  allow-list: refused routes answer 403 ("not available on the server"), unknown routes 404. Paths stored in settings
  go through `confine_path` so they stay inside the workspace; JSON responses have server paths rewritten
  (`~workspace` and so on). Plan transfer is `GET /api/plan/download` and `POST /api/plan/upload` (base64 JSON, `open`
  or `restore`, 64 MiB body cap). Builds use `/api/build/start` plus polling; the SSE route and synchronous
  `POST /api/build` are refused. `/api/secrets` is refused.
- **Gateway** (Phase 2, `src/gateway/`). `python -m src.gateway` (`__main__`, `server.py`, `cli.py`) serves two
  loopback-only listeners (a Funnel port and a local one). `app.py` is the gate: session cookie (`__Host-`,
  Secure, HttpOnly, SameSite=Strict), mandatory password plus TOTP (`totp.py`, QR via `segno`), CSRF and Origin
  checks, idle (15 min) and absolute (12 h) expiry, throttling; users, roles (more than one admin allowed) and
  sessions live in `gateway.db` (`store.py`). `GET /api/auth/session` returns the CSRF token the frontend sends.
  Gateway-owned paths are `/login`, `/gateway/*`, `/api/auth/*`; the worker refuses them. Break-glass:
  `python -m src.gateway.cli break-glass`.
- **Proxy and supervisor** (Phase 3). `proxy.py` implements the `Upstream` seam (`upstream.py` holds the header
  contract: strip client credentials and proxy headers, inject the worker token, rewrite Host and Origin). It checks
  the worker's port still belongs to the worker process and intercepts `POST /api/build/start`.
  `supervisor.py` starts a worker per user on demand, assigns it to a Windows Job Object (`winapi.py`), enforces a
  memory limit, and reaps idle workers (default 30 min, never mid-build). `accounts.py` creates one Windows account
  per user, with password rotation, deny-logon rights and removal on user delete; `launchers.py` has
  `same-account` (development and tests) and `per-account` (needs the gateway as LocalSystem or elevated);
  `acl.py` (`acl setup|check`) sets folder permissions; `fsguard.py` keeps the gateway's privileged jobs from
  following junctions a worker could plant; `service.py` installs the gateway as a Windows service.
  `build_queue.py` runs at most N builds at once across all users, one per user, queued ids `queued-<hex>`.
- **Monarch and secrets** (Phase 4). `src/monarch_upload.py`: `POST /api/monarch/upload` (transactions or balances
  CSV, base64 JSON, `dry_run`, 16 MiB / 250,000 row limits, masked account names, stale or shrunk balances rejected).
  `src/monarch_connector.py`: optional OAuth connector to Monarch's own MCP (`api.monarch.com/mcp`), enabled by
  gateway flag `--monarch-connector`, works only with the per-account launcher because tokens go in that account's
  Credential Manager; routes `/api/monarch/connector` and its `start`, `complete`, `sync`, `disconnect`. The user pastes
  back the loopback callback address (Monarch accepts only a loopback redirect). `src/monarch_mapping_seed.py` seeds
  each new user's account map from the admin CSV given by `--monarch-mapping-csv`. Same-account workers store no
  secrets (by design). The shared price-provider key stays in the gateway's environment and reaches workers via
  `--pass-env`; `--worker-env` refuses the provider-key names.
- **Frontend** (Phase 5). `frontend/js/remote_mode.js` wraps `window.fetch` once, pings `/api/ping`, and sets
  `window.RetirementRemote.enabled` and `html.remote-mode` only when the worker says `remote_mode`; it is the single
  place that turns a 401 into a redirect to `/login`, and it limits background session keep-alive (a notice at 12
  minutes without a request). `frontend/js/remote_files.js` handles Save As (download) and Load/Restore (upload).
  In remote mode CSS hides what the worker refuses (local backups, Monarch auto-update, shut down, path controls);
  Exit becomes Sign out; the Monarch CSV upload card does a dry run before import; queued builds show "waiting".
- **Operations** (Phase 6). `python -m src.gateway.ops` (`ops.py`) has `backup-key create`, `backup run|list|verify`,
  `restore --archive A --user ID`, `migrate-all`, `funnel check|apply`, `power show|apply|revert`, `health`.
  Backups (`backups.py`, `backup_crypto.py`, `backup_store.py`, `backup_dest.py`) are one AES-256-GCM `.rpbak` per
  set, verified before it replaces its `.partial`; the key is a separate file (`backup.key`) the owner must copy
  offline; the destination is a service-config setting kept out of the data root, install folder, profiles and
  synced folders. Backups are enabled only when a key file is given. `migrate_user.py` and `migrate_all.py` migrate
  workspaces on upgrade; `health.py` is an admin-only health page; `logs.py` handles log housekeeping;
  `src/funnel_guard.py` checks that Funnel and Serve point only at the gateway's port. Operator steps are in the runbook.
- **Run commands** (details in the runbook): `python -m src.gateway.cli create-admin --db <gw>\gateway.db --username NAME`;
  `python -m src.gateway --db <gw>\gateway.db --funnel-port 5065 --public-origin https://NODE.ts.net:8443 --data-root <data> --launcher per-account`;
  `python -m src.gateway.service install --config <gateway.json>` (elevated); `python -m src.gateway.acl setup|check ...`;
  `tailscale funnel --https=8443 http://127.0.0.1:5065` (443 belongs to the trends reporter).

Known gaps, not verified or not built: the elevated per-account isolation tests have not been run, so the Windows
account boundary is unproven; credential survival across password rotation is unverified (use
`--account-rotate-days 0` until it is); the frozen exe has no explicit `remote_worker` dispatch, so workers run from
source with `--install-dir`; Funnel did not survive a reboot in the owner's measurement and the operations
measurements recommend a startup task that runs `ops funnel apply --yes`, which the code does not provide; TOTP
secrets are plain text in `gateway.db`; review items P7-O1 to P7-O13 are open.

Phase documents (`documentation/future/`): `multi-user-server-plan.md`, `-phase0-results.md`,
`-shared-state-inventory.md`, `-gateway-design.md`, `-supervisor-design.md`, `-monarch-secrets-design.md`,
`-frontend-design.md`, `-operations-design.md`, `-operations-runbook.md`, `-operations-measurements.md`,
`-security-review.md` (each with the `multi-user-server` prefix).

### 3.7 Three local apps and the shared identity store

The system is three separate loopback processes that share one account store. Design and phase history:
`documentation/archive/multi-user/admin-app-plan.md`.

| App | Entry | Port | Owns |
|---|---|---|---|
| Retirement Planner | `main.py` | 5050 (server mode; desktop mode opens no socket) | plan rows, builds, per-plan engine assumptions |
| Financial Insights (FI) | `financial_trends_reporter/main.py` | 5057 local (owner, per-boot local token, no password), 5058 remote (Tailscale Funnel, sign-in) | balance trends, projections, its sessions |
| Admin app | `python -m admin_app` | 5056, loopback only | people, app grants, activity, admin audit, install-wide settings, system tools |

- **Identity store** (`src/identity/`, `local_state/identity.db`, `open_identity_store`). One account list for the whole
  system: scrypt password hashes, `must_change`, lockout and sign-in throttle, roles, enable/disable, access expiry,
  per-app grants (`APPS = ("insights", "planner")`; `planner` is reserved for the multi-user server), TOTP with recovery
  codes (`src/identity/totp.py`, secrets sealed with a key held in the OS credential store via `secrets_store`, never in `identity.db`), session epochs, a cross-app activity log and
  an admin audit. The store refuses to remove or disable the last administrator. The first start of FI or the Admin app
  migrates a legacy `data/access.db` into it. `python -m admin_app create-admin --username NAME` makes the first
  administrator.
- **Financial Insights** signs people in against the store and admits only those holding an `insights` grant. It no
  longer manages accounts; its owner-only People and Activity routes were removed in favour of the Admin app. A password
  reset, disable or grant removal in the Admin app takes effect in FI because sessions carry the user's epoch and are
  checked against the store, so the apps need not share a process.
- **Admin app** (`admin_app/`) reuses `src.http_runtime`. It has no password sign-in: the trust boundary is loopback plus a per-boot local token (`src/http_runtime/local_token_gate.py`,
  X-1) (`admin_app/trust.py` refuses a non-loopback Host and any proxy header, and checks that the Funnel does not target
  its port). Routes: `/api/users*`, `/api/activity`, `/api/audit` (`routes_users.py`); `/api/settings*`,
  `/api/tax-law-dashboard`, `/api/system/*` (`routes_system.py`). Every write is recorded in `admin_audit` as counts and
  labels, never values.
- **System configuration moved.** Install-wide runtime settings (rows of `app.db` settings) are edited in the Admin
  app; the planner re-reads them on each call, so a change applies without a restart (host/port changes still need
  one). The planner's `/admin` and `/system-configuration` routes now hand off to the Admin app. Per-plan engine
  sections (annuity calibration, asset class assumptions, correlations, plan settings, rebalancing) stay with the plan
  and are edited on the planner's Plan assumptions pages (`/api/plan/engine-assumptions`). The settings renderer is one
  shared file, `frontend/js/settings_renderer.js`.
- **Launching.** `admin_app/launchers/START_ADMIN_APP.bat` and the "Retirement Planner Admin" desktop shortcut
  (`tools/INSTALL_DESKTOP_ICON.py`, `launchers/CREATE_DESKTOP_SHORTCUT.vbs`). The planner's launcher never starts the
  Admin app, so it is running only when the user started it.

## 4. Data architecture

### 4.1 Canonical source hierarchy

0. **`<workspace>/plan.rpx`** (the plan file, `PlanStore`; one file per plan) —
   the only store of plan data. It holds the sectioned plan data (`plan_rows`:
   household, income, spending, assets, policy, switches and tier); the flat
   datasets as tables (`holdings_lots`, `liabilities`, `hsa_schedule`,
   `target_allocation`, the `spending_*` tables and the `ytd_*` tables); the
   typed tables of later features (`rental_*`, the broker, realized-sales,
   wash-sale and tax-statement tables, `transactions` and its lot and account
   tables, and the Monarch balance and reconciliation tables); `build_results`
   (the KPI summary, Results Explorer model, report package, build snapshot and
   pricing diagnostics of the last 5 builds); and `plan_revisions`,
   `revision_rows`, `revision_datasets` and `plan_meta`. A saved `.rpx` is the
   whole file, so it carries all of these, flat datasets included (the demo seed
   `src/reference/demo_seed.rpx` has 41 tables at schema version 24;
   `PLAN_SCHEMA_VERSION` in `src/stores/plan_store.py` is the migration count). The active plan is found
   by `src/active_plan.py` (`RETIREMENT_SYSTEM_PLAN_DB` or the plan registry).
   Readers use `active_plan_data()` / `load_active_config()`; every writer
   edits through `active_plan.edit_active_plan()` in one transaction. No CSV,
   JSON or YAML file mirrors it. The row model is in section 4.6.
1. **`<workspace>/local_state/app.db`** (`AppStore`, `src/app_state.py`;
   `RETIREMENT_SYSTEM_APP_DB` overrides the path) — per-install state that
   survives plan switches: `settings` (runtime settings, preferences, backup
   and Monarch policies, workbook format overrides, and the names of stored
   secrets), `plan_registry` and `active_plan` (the plan files known to the
   install and the one that is active), `audit_events`, `admin_change_log`,
   `run_history`, `last_build`, `backup_manifest` and `price_cache`. Secret
   values are not stored here (§9).
2. **`local_state/retirement_system_v10.db`** — the legacy local database. It
   holds no plan data. Its live writers are `src/local_store.py` (KPI
   snapshots written by each build, result snapshots, `local_settings`) and
   `src/portfolio_analytics.py` (`price_snapshots` and
   `pricing_snapshot_freezes`). Its `client_files` table (the old flat-dataset
   text) is read only by the one-time converter (`src/legacy_conversion`, WP10).
3. **`input/`** — not a data store. The sectioned CSV set (`client_data.csv`
   and its part files), the flat-dataset CSV files and `system_config.csv` are
   no longer read or written at runtime. CSV enters and leaves only through
   `src/csv_exchange` (plan-set and per-dataset import and export). `input/demo`
   is the source of the shipped seed plan (`tools/build_demo_seed.py`); the
   converter reads old `input/` files once.

**Flat datasets** (holdings, liabilities, HSA schedule, target allocation,
spending, YTD) are tables of the plan file, not section/subsection/label rows.
The feature routes read and write them through `src/plan_datasets.py`
(`active_dataset_text()` / `write_active_dataset()`), which render and parse the
CSV text the routes speak. `_read_plan_data_file()` and `_write_plan_data_file()`
in `app_core.py` are thin helpers over the same tables. No CSV file and no
`client_files` row is written. The `/api/plan-data/*` routes are removed (WP9 follow-up).

### 4.2 Concurrency

`src/plan_file_io.py`: `plan_file_lock()` (a per-path reentrant
`threading.RLock`, needed because the server is a `ThreadingHTTPServer`)
wraps `atomic_write()` (unique temp file + `os.replace`).

### 4.3 Plan snapshot lifecycle

Save As, Load Saved Plan and Save & Exit (`plan_file_service.py`) operate on
the **whole plan file**, not row-level. Save As copies the active plan file to
a user-chosen path through the SQLite backup API (`plan_db_replace.copy_sqlite_file`,
WAL folded in), registers the copy and activates it (`activate: false` only
records it). Load Saved Plan (default `mode: open`) registers the chosen file
and activates it without copying. `mode: restore` replaces the active plan
file's contents through `plan_db_replace.replace_active_db` with
`validate_plan_file`: the selected file must open as a plan file, the active
file is backed up, the WAL is checkpointed (`PRAGMA wal_checkpoint(TRUNCATE)`,
preventing stale WAL data from silently rolling back a loaded plan), the
replace is atomic and the `-wal`/`-shm` sidecars are removed; then
`plan_data_migration.migrate_plan_file` re-applies the label renames to the
loaded rows. Plans are listed and switched through the plan registry in
`app.db` (`src/plan_registry.py`, `/api/plans*`). Demo: the demo plan is
`<workspace>/demo.rpx`, copied from the shipped seed (`demo_seed.rpx`); the
`input/demo` CSV is used only when that seed is absent (source runs).

Backups written by these paths (old copies are pruned to the last N):

- `plan.rpx.version_<timestamp>` (beside the plan file) and `retirement_system_v10.db.version_<timestamp>` (in `local_state/`) — on Save & Exit, last 10 kept.
- `plan.rpx.before_load_<timestamp>` — before a `mode: restore` load.
- `plan.rpx.before_snapshot_restore_<timestamp>` — before a build-snapshot restore.
- `plan.rpx.before_blank_<timestamp>` (and the legacy database's `before_blank` copy) — before Start New Plan clears the household facts.

Build-time reproducibility snapshots are separate: `src/build_snapshot.py`
builds the `build_snapshot_v1` document (fingerprints and hashes of build
artifacts), stored in the build's `build_results` row (`snapshot_json`). It
also copies the plan file beside the outputs as `plan_database_snapshot.rpx`.
The compare and restore endpoints in §3.4 use both.

### 4.4 Schema and migration

- `src/schema_registry.py` loads the field catalog from the shipped
  `reference.db` (built from `reference_src/schema.csv` plus a generated
  coverage backfill) into a `(section, subsection, label) → spec`
  map, used for validation, UI type inference, and `/api/config/rows`
  metadata.
- `src/plan_data_migration.py` — a versioned (`PLAN_DATA_SCHEMA_VERSION = 6`)
  idempotent at-rest **label-rename** migration (e.g. `husband_*` →
  `member_1_*`), applied to the plan file's rows (in place,
  one transaction with rollback on error), run once at startup by `main.py`.
- `src/plan_data_backfill.py` — a separate, declarative mechanism
  (`PLAN_DATA_BACKFILL_ENTRIES` in `app_core.py`) that inserts *new*
  canonical rows (e.g. Roth conversion params, HELOC, QCD, TLH) into
  the active plan's `plan_rows` at defined anchor points inside their section
  (WP4.4c; formerly into the CSV files) — additive schema
  evolution, distinct from the rename migration above.
- `src/plan_data_registry.py` — the single-source list of sectioned CSV file
  names (`CLIENT_DATA_PART_FILES`; the converter and test fixtures only since WP4.5) and the flat dataset lists, consumed by ~8 other modules to avoid
  copy-paste drift.

### 4.5 Plan row schema

Most plan facts use a six-column logical row: `section`, `subsection`,
`label`, `value`, `units`, `notes` — used by the `csv_exchange` text form, the schema
registry, UI rendering, and reporting inputs.

### 4.6 Plan row model

This is the current-state summary of the model behind `plan_rows`; the
work-package history that produced it (WP4.1 to WP4.5, the removed CSV bridge
and mirrors, the per-endpoint conversions) is archived in
`documentation/archive/reference/PLAN_ROWS_MODEL.md`.

**Keys and order.** A field is addressed by `(section, subsection, label)`.
The key is unique in a plan, and `row_id` is stable for the life of the file and
never reused after a delete (it is the grid's `row_index`). Rows inside a
section are ordered by `(sort_order, row_id)`, and sections by creation (lowest
`row_id`). `PlanStore.sectioned_data()` is the engine view
`{section: {subsection: {label: value}}}`. Writes go through
`set_value(section, subsection, label, value)` (update the row or append one) or,
for the grid, `get_row` / `set_row` / `insert_row` / `delete_row` by `row_id`,
inside `transaction()`; `revision()` changes on every edit and marks the last
build stale.

**Writers.** Every row writer (the grid, `/api/plan/forms`, the strategy and
policy endpoints, the UI-row backfill, a blank plan) edits through
`active_plan.edit_active_plan()`: one transaction on the plan file under its
write lock. `/api/plan/forms` upserts by key (a posted key keeps its row and id;
`replace: true` removes the keys of a named section that the payload omits).
Block-shaped rows (`extra_N_*`, `buffer_N_*`, forced conversions, the residency
schedule, spending adjustments) are replaced by key, so an existing row keeps its
id and notes. After every row edit `roth_ui_build_guard.canonicalize_roth_rows`
makes the Roth and IRMAA control rows canonical.

**CSV is an exchange format only.** `src/csv_exchange` reads the plan CSV set
(`client_data.csv` plus part files) into an empty plan in one transaction. Columns
are found by header name (any order; `unit`/`type` and `note` accepted), cells are
stripped, year-stamped labels are stored under their canonical name, and a record
with a section but no label (or the reverse) is skipped and listed in the report.
A repeated key collapses to one row, which keeps the first occurrence's position
and takes the last occurrence's value, units and notes. A `#` comment directly
above a data row is appended to that row's notes; an opening comment block and
`====` lines are dropped and counted. Rows do not record the old part file they
came from; for export `csv_exchange.part_file_for_section()` gives a section's
primary file. Conversion step C3 (`src/legacy_conversion/steps/c3_plan_rows.py`)
does this import for an old workspace, then applies the `plan_data_migration`
renames, drops retired labels and writes the marker
`plan_meta['legacy_conversion.c3']` (see `OPERATIONS_RUNBOOK.md`).

**Settings, switches and tier are ordinary rows.**

| What | Row `(section / subsection / label)` | Values | No row means |
|---|---|---|---|
| Module toggle | `Optional Functions / "" / <feature key>` | `TRUE`/`FALSE` (`YES`, `1` read as on) | the module's `default_on` |
| Plan flag | its `gate_ref`, e.g. `HELOC / Setup / heloc_enabled` | `TRUE`/`FALSE` | off |
| Plan tier | `Plan Settings / Profile / plan_tier` | `simple`, `standard`, `advanced`, `expert` | `expert` |
| "(customized)" | not stored: derived when the stored switches differ from the tier preset | | |

`module_catalog.feature_row_key(key)` names a feature's row; `set_feature()` and
`feature_enabled()` read and write these rows when given an open `PlanStore`.
`module_catalog.tier_preset(tier)` is the cumulative set of switchable features
at or below a tier, and `apply_tier(store, tier)` writes the tier row plus every
switch that differs from the preset in one transaction, never touching entered
data. A plan with no tier row reads as Expert and nothing is written until a tier
is picked. Override rows over the read-only reference data live in the sections
`Custom Capital Market`, `Custom Correlations` and `Custom Real Loss Curves`
(`src/plan_overrides.py`).

**Which old CSV sections went where.** For orientation when reading old exports:
`client_household` held Household, Economic Assumptions, Payroll Tax, Wellness,
Social Security and State Comparison; `client_income` held Earned Income,
Retirement Contributions, S-Corp, Self-Employment and Income Streams;
`client_spending` held Spending, Mortgage, Post-House-Sale Rent, Large
Discretionary Expenses and Housing; `client_assets` held Other Assets, Liquidity
Buffer, HSA Policy, Education Funding, Note Receivable, DAF, Hybrid LTC and
Positions; `client_policy` held Account Policy, HELOC, Asset Allocation Policy,
Asset Class Assumptions, Model Constants, Withdrawal Policy, Forced Actions,
Scenarios and Reporting; `client_insurance_estate` held Annuity Death Benefits,
Estate Planning, Insurance In Force and Equity Compensation;
`client_business` held Business Succession; `client_optional_functions` held
Optional Functions. Sections split across files are merged in the plan rows.

Tests: `tests/test_plan_rows_fixture_equivalence_regression.py` (the key
invariant), `test_csv_exchange_plan_csv_unit.py`,
`test_plan_rows_feature_storage_unit.py`, `test_legacy_conversion_c3_unit.py`,
`test_stores_plan_store_unit.py`. `tests/plan_fixture.make_plan` builds a plan
file for a test workspace.

## 5. Build pipeline

A "build" (workbook/report generation) runs `tools/build_workbook.py` as a
**subprocess** of the server process (`sys.executable -u
tools/build_workbook.py`, or the frozen exe's script-runner branch). Two
trigger paths:

- **Sync** (`POST /api/build`): `subprocess.run(..., timeout=cfg.
  max_build_seconds)`; `build_service.interpret_build_result()` reads
  the build's summary row (`build_results`), checks it against a `RETIREMENT_SYSTEM_BUILD_ID`
  stamp to detect staleness, and regex-scans stdout for `"QC: n/n PASS"`.
- **Async** (`POST /api/build/start`): spawns a daemon `threading.Thread`
  (`build_job_service.run_build_progress_job`) that launches the same
  subprocess with line-buffered stdout, maps each line through
  `build_progress_from_line()` (regex heuristics, e.g. mapping "Monte Carlo
  exact scalar paths: n/total" to a 0–99% progress bar and a phase string),
  and stores state in an in-memory `BuildJobRegistry` (thread-safe dict
  keyed by `job_id`, pruned after 1 hour — **no persistent/multi-user build
  queue**, by design, for a single-user desktop app). Progress is polled via
  `GET /api/build/progress/<job_id>`, streamed via SSE at
  `/api/build/events/<job_id>`, or pushed directly into the desktop webview
  (`DesktopApi._push_build_progress` → JS `updateBuildProgress(...)`).

`run_build_progress_job` also diffs the local admin-config change log
between the previous and current build timestamps (the "Build Impact"
feature) and records the last build in `app.db` (`last_build`) on success.

Before a build, `_clear_current_build_outputs()` deletes stale `output/`
artifacts so old outputs can't be mistaken for the in-flight build.
`GET /api/build/preflight` (`build_service.build_preflight_payload`) reports
readiness (`current`/`ready`/`warning`/`blocked`) by comparing artifact
mtimes against the plan file's last change, checking for missing-required/
schema-invalid Plan Data rows, and summarizing pricing-diagnostics
fallback/failure counts.

`src/build_entry.py::run_build()` is an alternate in-process (non-subprocess)
entry point for a host that cannot spawn a second interpreter (a future/
parallel platform target): it calls `reporting.workbook_builder.main()`
directly, which reads the plan file (no folder sync and no file materialization). **Not wired into either
desktop or server HTTP routes as of this reading.**

```mermaid
flowchart TD
    Trigger["/api/build or /api/build/start"] --> Clear["Clear stale output/ artifacts"]
    Clear --> Sub["subprocess: tools/build_workbook.py"]
    Sub --> Load["Load active plan config"]
    Load --> Normalize["Normalize to engine contract"]
    Normalize --> YTD["Blend YTD actuals into current year"]
    YTD --> Project["Run projection pipeline"]
    Project --> MC["Monte Carlo (if enabled)"]
    MC --> Sheets["Build workbook sheets"]
    Sheets --> Structure["Merge/rename/reorder final sheet layout"]
    Structure --> Save["Save .xlsx"]
    Save --> HTML["Build offline HTML dashboard"]
    Save --> JSON["Store Results Explorer model in build_results"]
    Save --> Summary["Store summary, snapshot and report package in build_results"]
```

Output files land in `output/plans/<plan_id>/` (per plan; the shared `output/`
folder is read only as a fallback for pre-WP7 builds): `retirement_plan.xlsx`,
`retirement_dashboard.html` and
`plan_database_snapshot.rpx`. The build's JSON parts (KPI summary, Results
Explorer model, report package, build snapshot, pricing diagnostics) are
columns of the plan file's `build_results` row, not files. The last build,
run history and admin change log are rows of `app.db`.

## 6. Projection/engine architecture

### 6.1 Pipeline facade vs. the real engine

`src/projection_pipeline.py::run_projection_pipeline()` is a thin,
self-describing facade: it wraps one call to `planning_engines.project()` in
narrative "stage" events (`DEFAULT_STAGE_ORDER` — 14 named stages such as
`DeathTransition`, `Spending`, `WithdrawalCascade`, `TaxAssessment`,
`NetWorth`). **This decomposition is explicitly not real yet** —
`STAGE_IMPLEMENTATIONS` is empty and every stage reports `"inlined"` rather
than `"completed"`; all computation happens inside one function. This exists
for observability/testability, as a scaffold toward eventual real stage
extraction (`src/projection_stages/year_state.py` — separating mutable
per-run state from immutable config — is the first concrete step in that
direction).

### 6.2 The real deterministic engine

`src/projection_stages/deterministic_engine.py::run_deterministic_
projection_stage(c)` (imported as `project()` via `planning_engines.py`) is
the actual year-by-year loop from `plan_start` to `plan_end`. As of ticket
3.10 (engine decomposition, PRs #102–#106), the loop body itself is no
longer one large inline function: `deterministic_engine.py` (~1,300 lines)
drives the per-year sequence by calling out to real, independently-defined
stage functions in ~17 sibling modules under `src/projection_stages/`,
sharing per-year mutable state via `year_state.py`
(`MutableYearState`/`create_initial_year_state`). Roughly:
`deaths_and_spousal_rollover.py` (death/filing transitions),
`appreciation_divorce_qlac.py` (asset appreciation, one-time divorce/QDRO
split, QLAC premium logic), `income.py` (earned, equity comp, disability,
Social Security, annuity/pension), `amt_equity_comp_true_up.py` (AMT/equity
comp true-up), `spending_and_rmd.py` (spending and RMDs), `home_sale.py`
(home-sale logic), `roth_conversion_and_agi_tax.py` (Roth conversions and
AGI/tax assessment), a cluster of `withdrawal_cascade_*.py` modules (gap
assembly, HSA priority draws and reimbursement correction, taxable/trust
withdrawal, DAF carryforward makeup, final draws, IRA true-up, and
investment-tax/TLH/gain-harvest handling), `portfolio_growth_and_net_worth.py`
(end-of-year growth and net worth roll-up), plus `effective_marginal_rate.py`
and `cashflow_breakdown.py` for supporting per-year computations. The
per-year *order of operations* this decomposition implements is unchanged:
death/filing → appreciation → income → spending → RMDs → Roth conversions
(IRMAA/ACA-PTC guardrail-aware) → tax assessment (federal/state/NIIT/IRMAA/
AMT) → the withdrawal cascade (with in-loop TLH/gain harvesting) →
end-of-year growth → net worth roll-up (nominal and CPI-deflated) →
per-year event log entries (`EvIncome`/`EvWithdraw`/`EvTax`/`EvTransfer`/
`EvHomeSale`/`EvGrowth`/`EvDeath`/`EvRMD`/`EvWarning`) for traceability.
Output is a list of per-year row dicts — the shared contract consumed by
reporting, optimization, and Monte Carlo alike. This internal decomposition
is a distinct effort from, and should not be confused with, the
`projection_pipeline.py` narrative facade in §6.1, which remains unreal
(empty `STAGE_IMPLEMENTATIONS`) and was not touched by this refactor.

### 6.3 Monte Carlo engines

Two engines share one config contract (`src/planning_engines.py`):

- **`monte_carlo_exact_scalar()`** — re-runs the true scalar deterministic
  engine once per sampled path (`_run_one_mc_path`). Highest fidelity,
  slower; used for smaller sample counts and validation/parity.
- **`_mc_vectorized_projection()`** — a batched NumPy approximation that
  replays each path's account "buckets" (pretax/roth/taxable/hsa/cash)
  without re-running the full tax engine per path; used for large sample
  counts. `src/governance.py::model_risk_rating()` formally tracks which
  engine produced a given result and flags vectorized output as
  approximate — pending tolerance-bounded scalar parity, not a settled
  equivalence.

Both engines report a shared metric set: success rate, essential-fully-
funded probability, percentile net-worth/spend paths, tax NPV/ELTR
distributions, and the Guyton-Klinger guardrail shadow. `src/
vectorized_fast_core.py` centralizes covariance/moment math
(`portfolio_moments`) so the optimizer and both MC paths compute portfolio
statistics identically.

### 6.4 Optimization and scoring

- `optimize_roth_conversion_strategy()` scores ~30 candidate conversion
  policies via a multi-component LCV-based objective (lifetime-tax penalty,
  legacy/estate/survivor/ACA-PTC/liquidity components, weighted per a
  configurable `roth_objective_mode`), runs a 200-sim Monte Carlo per
  candidate to compute feasibility probability, hard-excludes any candidate
  below the 95% feasibility gate from selection, and falls back to ranking
  the full set (flagged `roth_all_candidates_infeasible`) if none clear it.
- `src/optimization.py` computes asset allocation across five selectable
  modes (user target / optimizer risk-budgeted / max-Sharpe / pure tangency
  / holding-period real-loss-aware) via mean-variance solves, incorporating
  human capital and guaranteed-income/home-equity "coverage" of
  fixed-income/REIT sleeves, and a per-asset-class include/exclude/defer
  policy (`compute_allocation_coverage`).
- `src/withdrawal_strategy_comparison.py` is a **separate, lower-fidelity**
  side-by-side of named withdrawal orders — not a re-run of the real
  cascade; it uses flat marginal/LTCG rates instead of the engine's true
  multi-round tax true-up.
- Tax NPV/ELTR: both MC engines discount each year's `total_tax` to plan
  start to get `tax_npv`, then divide by discounted gross external cash flow
  for `effective_lifetime_tax_rate`, reported as percentiles.
- `compute_baseline_lcv_and_eltr(c, rows)` and `compute_future_lcv_and_eftr(c,
  rows, as_of_year=None)` (`src/planning_engines.py`) are the single-run,
  non-candidate counterparts of `_roth_strategy_metrics`'s `lcv_score` and
  the MC engines' tax-NPV/ELTR: same discount rate (`_roth_discount_rate`)
  and PV mechanics, applied to the plan's own built projection rather than a
  Roth-conversion candidate. The baseline variant discounts to `plan_start`
  (whole-lifetime, comparable to the optimizer/MC figures); the future
  variant discounts to `as_of_year` (default: `platform_runtime.today().year`,
  so tests can pin it) and excludes rows before that year. Both are wired
  into the build's KPI summary (`build_results`, `lcv`/`eltr`/`fcv`/`eftr`) by
  `workbook_builder.py`, and the future variant is also called directly by
  `sheets_summary_builder.py::build_sheet1` for the Executive Summary's
  Forward-Looking Metrics rows.

### 6.5 Stress scenarios

`src/reporting/sheets_stress.py` re-runs the deterministic engine with
config overrides (`run_scenario`): allocation mode, retire-later,
spend-more, sell-home, high-inflation, low-return, PDIA dividend/split
variants, "No Social Security Benefit Cut" (zeroing the base-case haircut),
"Divorce/QDRO Asset Split" (one-time proportional, tax-free reduction of
every investment account balance at a configured year, applied directly
against balances before growth that year — IRC §1041, no ongoing
alimony/support modeling), and a stackable Combined Stress Test.

### 6.6 Architectural patterns

- **Config-gated feature toggles.** Advanced modules are gated behind
  `c['opt']` flags or explicit policy strings, deliberately independent of
  any `module_enabled()`/optional-function mechanism, so a default plan
  (all off) projects byte-identically and golden-master tests never move.
- **Money/domain boundary.** `src/money.py`/`src/domain_models.py`
  establish Decimal-at-the-boundary, float-for-execution: user input is
  parsed as Decimal cents, converted to float for the legacy numeric engine,
  with `PlanInput`/`Account`/`Member` as a typed local domain model layered
  over the sectioned plan-data shape (`sectioned_data()`).
- **Shared selection logic between engine and reporting.** TLH,
  gain-harvest, and holding-period modules are pure, side-effect-free
  "select" functions imported both by the projection engine (which mutates
  lots to actually harvest) and by reporting sheets (which call the same
  selector to build a "what would be harvested" ledger) — the sheet and the
  projection cannot disagree about what qualifies.
- **Account-registry indirection.** `src/core.py`'s consolidated
  `account_registry`/`account_access` addresses accounts by owner/
  tax-treatment/type traits rather than hardcoded account names, with an
  optional per-account draw-priority override that stable-sorts the cascade
  without disturbing unprioritized accounts.

## 7. Frontend architecture

### 7.1 Shell

`frontend/index.html` — a single-page shell: header with global actions
(Save Changes, Download Workbook, Exit), a left guided-steps navigator
(`#sideNav`), a center pane (`#mainPane`, replaced wholesale on every
render), and a right contextual-help pane. `frontend/admin.html` is a
structurally parallel, separately-rooted shell for the admin console, driven
by `frontend/js/admin.js` rather than the dashboard scripts.

### 7.2 Monolith-being-decomposed pattern

This is not a bundler-based SPA. Dozens of `dashboard_decomp_*.js` files plus
`dashboard.js` itself (several thousand lines) are loaded as a mix of classic
`<script>` and ES `type="module"` tags. `dashboard.js` remains the core: it
owns the `STEPS` catalog (32 guided steps with id/group/title/help), the
large `renderMain()` string-template switch, and dozens of module-level `let`
globals (`rows`, `activeStep`, `planLoaded`, `holdingsChanged`, etc.). Each
`dashboard_decomp_*` file is a mechanically extracted slice of that
monolith — each carries a header comment naming exactly which `dashboard.js`
globals it still reaches back into via `window.*` bridging, and most also
`Object.assign(window, {...})` their own exports so inline `onclick="..."`
HTML strings can call them.

A handful of files are genuine, independent modules rather than extracted
slices:

- `app_store.js` — a small pub/sub state container mirroring a few
  top-level flags; explicitly scaffolding for further decomposition, not
  yet the source of truth.
- `api_client.js` — a dependency-free `fetch` wrapper adding CSRF header
  injection and timeout/abort support.
- `navigation.js` — step transitions, the autosave-vs-explicit-save step
  classification, plan-independent steps, and step redirects.
- `reports_ui.js` — renders the Results Explorer (workbook sheet browser).
- `planning_workbench_ui.js` — a browser-local-only "Planning Case" store
  (localStorage), documented as never mutating the saved plan.
- `spending_dashboard.js` — the tabbed Spending workspace.
- `pywebview_bridge.js` — desktop-mode `fetch()` interception (see §3.1).

**Rendering pattern.** No virtual DOM or component framework: `renderMain()`
builds one HTML string per active step and does one `innerHTML` write per
navigation, with hand-rolled focus/selection/`<details>`-open-state
preservation across the replace. Server communication is plain `fetch`/
`api()` with CSRF tokens; there is no client-side router beyond `setStep(id)`.

**Render hooks.** `frontend/js/render_hooks.js` defines `window.RPHooks`
(`after(point, fn, order)` and `run(point, ...args)`), which replaced a chain of
monkey-patched `renderMain` / `showStepHelp` wrappers. The base `renderMain()`
and `showStepHelp(id)` in `dashboard.js` call `RPHooks.run(...)` after their own
work. Hooks run in ascending numeric `order`, so the sequence is explicit rather
than an accident of `<script>` order; a throwing hook is logged and does not stop
later hooks. Modules register with `window.RPHooks?.after(...)`, so search for
`RPHooks?.after` (not `RPHooks.after(`). The current registrations are:

| Point | Order | Module | Hook |
|---|---|---|---|
| `renderMain` | 10 | `dashboard_decomp_tax_assumptions.js` | `taxInsertCard` |
| `renderMain` | 20 | `dashboard_decomp_roth_guardrails.js` | `rgInsert` |
| `renderMain` | 30 | `dashboard_source_truth_banners.js` | `applyEnhancements` |
| `renderMain` | 40 | `dashboard_batch_assumption_edit.js` | `insertPanels` |
| `showStepHelp` | 30 | `dashboard_source_truth_banners.js` | glossary decoration |

`tests/frontend/wi015_script_order_wrapper_guard.test.mjs` fails if a module
wraps `renderMain` outside `dashboard.js`, if two hook orders collide, or if the
registry loads after a registrant. `renderMain` and `showStepHelp` stay `let`
with a get+set `window` accessor only as a node-test stubbing seam
(`tools/js_codemod/census.mjs`, `SETTABLE_TEST_SEAMS`); no production code
assigns them.

**Bundling decision: not now.** `frontend/index.html` loads 87 module scripts
with hand-bumped `?v=` queries and window-global coupling. A bundler (for example
esbuild) would add a Node build step to the PyInstaller release, and the node
tests and several Python harnesses evaluate `dashboard.js` and the
`dashboard_decomp_*` files as concatenated classic scripts. Load time and request
count were not measured, so there is no evidence the local requests matter for a
local-only app. Revisit if measured startup latency, CSP adoption (needs inline
`onclick` removal) or cache-busting errors become a problem. Owner decision.

### 7.3 Navigation model

Guided steps are grouped (in `STEPS`, `frontend/js/dashboard.js`): Plan
Status, Household & Cash Flow, Accounts & Property, Protection & Legacy,
Taxes, Analyze, Track & Reconcile
and Settings, plus the cross-cutting Planning Workbench (no
group). The former Housing & Property group was dissolved in #338: housing
costs are edited in Spending Model's Housing accordion, home value and
mortgage balance on Other Assets and Liabilities, and sale / next steps /
residency in Strategy → Optimize → Next Housing Move. Optional-module-gated
steps show an explanatory placeholder when their module is off rather than
being removed from navigation. Settings → Plan Features
(`optional_functions`) is the one place optional modules are switched.

Two nav aids sit on top of the groups (`frontend/js/dashboard_decomp_nav_features.js`, design `documentation/archive/superpowers/specs/2026-11-04-left-nav-redesign-design.md`). A **Set up | Maintain** switch changes emphasis only: Maintain lifts Track & Reconcile to the top, hides step numbers, opens Track & Reconcile by default, uses the Actual Spending to Reconciliation to Sales Ledger to Build & Results suggested-next chain and shows items needing attention instead of percent complete. The default is automatic (Set up while a required item is missing, otherwise Maintain) and a pick is remembered in browser storage. A per-heading **Features** icon opens a popover with Not enabled, Enabled and Always on sections. Each feature is listed under the group of the page where its inputs appear (`FEATURE_HOST`; a test fails when a catalog feature has no host), with its catalog domain as a topic tag. Its switch writes through the same setter as Plan Features (`setPlanFeatureSwitch`), and turning a feature off only hides it: saved entries are kept.

#### 7.3.1 Housing optimizer and Next Housing Move

`src/housing/` is the housing move optimizer package (the older
`src/housing_optimizer.py` remains as a re-export shim). A candidate is an
original-home disposition (sold in a searched year, or kept) plus a tuple of
up to five `Move`s, each with its own acquisition year and an explicit
buy/rent action; selling is decoupled from moving. `src/housing/zip_screen/`
is Stage 1 (ZIP screening) and produces ordinary `Location` objects, so the
search, scoring, constraint and plan-variant modules never see ZIP codes.
`plan_variant.py` is the only place that knows the plan-config wire format or
calls the engine. The UI is `dashboard_decomp_housing_optimizer.js`, rendered
as the Next Housing Move section of Optimize and gated by the
`housing_location_search` module (off: the section shows its saved values
without applying them). Routes: `/api/housing/optimize`,
`/api/housing/zip-screen`, `/api/housing/zip-lookup`,
`/api/housing/top-cities`, `/api/housing/state-estimate`,
`/api/housing/seed`.

#### 7.3.2 Spending Adjustments and Large Discretionary

`src/spending_adjustments.py` implements category step-downs/step-ups
(`adj_N_category/start_year/end_year/change_pct` plan rows under Cashflow /
Spending Adjustments, served by
`/api/spending-adjustments`); factors compound multiplicatively in start-year
order and `ALL:<tracking type>` rows compound with a category's own rows.
Only Core Expenses, Housing, Wellness and Travel are adjustable. Large
Discretionary is a one-time-only model: `migrateLargeDiscLines`
(`dashboard_decomp_large_discretionary.js`) converts legacy repeating rows
into one dated row per year and never annualizes.

## 8. Reporting/output architecture

### 8.1 Orchestration

Entry point: `src/reporting/workbook_builder.py::main()`. Flow: load active
plan config → checkpoint SQLite WAL → normalize into the engine contract
(`prepare_config_from_sectioned_data`) → optional HSA default-schedule
generation → blend YTD actuals into the current projection year → run the
full projection pipeline (Monte Carlo included when enabled) → build every
workbook sheet function-by-function into an `openpyxl.Workbook` →
`apply_final_workbook_structure()` (merge/rename/reorder legacy build-time
sheet names into final numbered tabs) → layout/format passes (column-width
overrides, numeric centering, template layout, row-height minimization) →
save `.xlsx` → post-save XML patch (chart title fonts) → generate the HTML dashboard from the
workbook → store the Results Explorer model, KPI summary, build snapshot and
report package in the build's `build_results` row.

The build's KPI summary (the `summary` part of `build_results`, formerly `plan_summary.json`) is the one place both the UI and the Excel
Executive Summary read headline figures from: `terminal_nw`/`lifetime_tax`
(nominal, whole-lifetime), `lcv`/`eltr` (whole-lifetime, plan-start PV,
comparable to the Roth optimizer's and Monte Carlo's own figures), and
`fcv`/`eftr` (forward-looking, PV to today, excluding elapsed years). The
Executive Summary sheet (`sheets_summary_builder.py::build_sheet1`) renders
the first two groups as "Headline Numbers" and the third as its own
"Forward-Looking Metrics (From Today)" sub-section, rather than mixing them,
since they answer different questions ("over the whole plan" vs. "from here
forward").

`src/report_compute.py` is the framework-free orchestration layer (parse →
normalize → optimize → project → validate → Monte Carlo) shared by both the
workbook builder and plain API/test paths, deliberately free of any
openpyxl dependency. `src/dashboard_ui/builder.py` copies
`frontend/` into `output/` so a built workbook bundle can open the offline
dashboard without a running server.

### 8.2 Three artifacts, one source of truth

See `documentation/reference/FUNCTIONAL_SPEC.md` §5 for the audience-facing summary.
Architecturally: the Excel workbook is canonical (there is no PDF output); the HTML
dashboard re-opens the saved `.xlsx` with `data_only=True` and reads a
hidden `_Chart Dashboard Data` helper sheet (falling back to deriving series
from projection rows if the Charts module is off); the Results Explorer JSON
model is built by re-parsing the saved workbook (`src/detailed_results.py`)
into a renderer-neutral semantic model (`ReportSpec`/`ReportPage`/
`ReportSection`/`ReportTable`/`ReportChart` dataclasses in
`src/report_spec.py`), capped for browser performance
(`DETAILED_RESULTS_SAFE_MAX_ROWS=260`, `CHART_MAX_POINTS=45`).

`src/report_package.py` ties the artifacts together: per-artifact existence/
size/sha256/mtime, contract/schema versions, required-vs-optional status,
and renderer roles — a QC/integrity layer, not a user-facing document.

### 8.3 Module catalog

`src/module_catalog.py` is the single source of truth classifying every
optional workbook output by the question it answers — **Projection**
("what happens as-is?"), **Optimization** ("what lever should I change?"),
**Stress test** ("does it survive events outside my control?"),
**Diagnostics** ("is the model trustworthy?"), **Reference** ("what
produced this?") — with each `OutputModule` entry declaring its
`requires_inputs` and `requires_outputs`. This is the same dependency graph
the sheet-builder call order in `workbook_builder.py::main()` follows
procedurally, and the mechanism behind `OPTIONAL_MODULE_SHEETS` gating in
`src/reporting/workbook_common.py`: a disabled module is neither built nor
sheeted — no logic executes for it at all.

## 9. Security and permissions posture

Multi-user server mode (section 3.6) is the exception: there the gateway enforces authentication (password, mandatory TOTP, CSRF, sessions) and the worker allow-list and path confinement apply; the paragraphs below describe the local desktop and server modes. See `documentation/archive/multi-user/multi-user-server-security-review.md`.

The current package is explicitly single-user and local-only, with
SaaS/multi-tenant scaffolding retained as unreachable code rather than
removed. This is a stated design choice ("the local machine boundary is the
primary trust boundary"), not an oversight — but every layer below resolves
to "always allow," and a spec reader should treat the permission machinery
as **present but inert**, not as enforced access control:

- `src/runtime_config.py`: `VALID_APP_MODES = {LOCAL}`; `load_runtime_
  config()` hardcodes `app_mode = LOCAL` unconditionally regardless of
  the stored settings.
- `src/permissions.py`: `UserContext` always has role `"advisor"`, and
  `LOCAL_PERMISSIONS` grants every permission unconditionally — `require()`
  can never deny in the current configuration.
- `src/server/security_audit.py::_authorized_and_identity()` always returns
  `(True, None)`; the `before_request` security gate therefore never
  rejects a request except for a dead-code HTTPS-redirect branch and the
  OPTIONS short-circuit. Bearer/API-token identity resolution still exists
  and populates `g.user_context` if a token is presented, but nothing
  requires one.
- CORS (`_local_cors`) sets `Access-Control-Allow-Origin: *`
  unconditionally, by design — trading away CSP/X-Frame-Options headers
  that would otherwise break `dashboard.js`'s inline `onclick="..."`
  handlers.
- **Secrets storage** (`src/secrets_store.py`) keeps API keys in the OS
  credential store through `keyring` (Windows Credential Manager is the primary
  target; macOS Keychain and Secret Service also work). Only the secret names
  are indexed, in `app.db` settings (`secrets.names`). There is no plain-text
  fallback: with no usable credential store, set operations raise
  `SecretStoreUnavailable`, and the pricing path treats the key as absent and
  surfaces a warning. `migrate_legacy_secrets_file` (used by the converter)
  moves a legacy `local_state/secrets.local.json` into the credential store and
  deletes it only after every key reads back.
- **Audit logging** (`_audit()`) writes redacted events to the `audit_events`
  table of `app.db` (the old `output/audit_log.jsonl` file is gone); `redact_text()` in
  `src/security.py` regex-scrubs obvious `api_key=`/`token=`/`password=`
  patterns before logging — best-effort pattern matching, not guaranteed
  redaction.

## 10. Known architectural notes for future readers

- `projection_pipeline.py`'s 14-stage decomposition is a facade over one
  large function, not yet real (§6.1) — do not assume individual stages can
  be tested, replaced, or reasoned about independently of the whole.
- Vectorized Monte Carlo output is explicitly labeled approximate relative
  to exact-scalar (§6.3); treat differences between the two as expected
  until a tolerance-bounded parity check exists.
- `route_manifest.py` describes route *ownership* for tooling, not actual
  route module boundaries (§3.3) — the five route files remain a single
  shared namespace.
- Multi-tenant identifiers (`workspace_id`, `client_id`) persist throughout
  the codebase but are hardcoded to `"local"` everywhere they resolve
  (§3.5) — there is no multi-tenant capability to build on top of without
  first removing this constraint deliberately.
- `src/build_entry.py::run_build()` is a working, unused alternate build
  entry point for a non-desktop host (§5) — it is not currently reachable
  from either shipped launch mode.
