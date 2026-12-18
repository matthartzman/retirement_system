# Design

Last verified: 2026-12-04. Merged without rewriting from the design spec and the functional spec (both first generated 2026-08-29, updated through 2026-11-12) and the API contracts.
Audience: maintainers and AI assistants. Household users start with the root `README.md`; contributors with
`documentation/CONTRIBUTING.md`; the owner and operator with `documentation/OPERATIONS_RUNBOOK.md`.

How the system is built (Part A), what it does for the household (Part B) and the high-value API contracts
(Part C). Section numbers inside each part are the source documents' own, so "Part A section 4.6" is the plan
row model. The sources are kept in `documentation/archive/reference/` for history (system review 2026-11-28,
W1-05). When this document and the code disagree, the code wins: fix this file in the same change.

## Contents

- Part A. System design (architecture, data, build pipeline, engine, frontend, reporting, security posture)
- Part B. Functional behaviour (what the household can do, outputs, business rules, what the system does not do)
- Part C. API Contracts (contract rules and the high-value routes; the full route list is `src/server/route_manifest.py`)

## Part A. System design

Source: `documentation/archive/reference/CURRENT_SYSTEM_DESIGN_SPEC.md` (archived; merged here 2026-11-28).

Generated: 2026-08-29, updated 2026-11-12 (PDF claims removed; no PDF output exists), 2026-09-30 (§7.3 nav model, housing optimizer,
Spending Adjustments; WI-703), and 2026-10-12 for WP11 (file-free storage: plan
data in the plan file, per-install state in `app.db`, CSV only through
`csv_exchange`). This describes the system as implemented in the
current codebase, verified against source (not against prior design docs).
Where an earlier design intent has been superseded, this document describes
only what the code does now. See `documentation/DESIGN.md` for the
companion functional/behavioral spec.

### 1. Purpose

A local-only desktop retirement planning system. It combines structured
household plan data, investment holdings, spending actuals, market pricing,
a deterministic + Monte Carlo projection engine, and advisor-grade reporting
into one guided workflow, running entirely on one machine for one household
at a time.

### 2. System context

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

### 3. Runtime architecture

#### 3.1 Entry points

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

#### 3.2 Request lifecycle

- **Server mode:** browser → TCP socket → `_Handler._handle()` parses the
  raw HTTP request → `app.handle_http(...)` → `Flask.dispatch_request`
  (`before_request` hooks including the security gate, route match,
  `after_request` including local CORS) → a route function in one of the
  domain route modules (`src/server/*_routes.py`, §3.3) → typically delegates to a `src/server_services/*.py`
  module → reads/writes the active plan file (`plan.rpx`) and/or `app.db` → `jsonify(...)`.
- **Desktop mode:** identical, minus the socket — see §3.1.

#### 3.3 Route registration and module structure

Routes are registered as decorator side effects at import time. `src/server/__init__.py` imports one route
module per domain (system review 2026-11-28, R1128-ARC-02); its import list is the inventory, and the import
order is the dispatch order (the first registered rule matching a path wins).
Each module imports the names it uses explicitly from `app_core` and from `route_helpers.py` (helpers shared
by several domains: the JSON-body reader, server-path guards, the YTD and sales service accessors). Every
route file stays under 800 lines (`tests/test_route_registry_contract.py`).

Each handler is registered with `route()` from `src/server/route_registry.py`, not `app.route`: the call
states the route's remote-mode decision (`remote=REMOTE_OK` or `remote=REFUSED_...` with its reason) and its
write class (`writes=READ`, `PLAN_WRITE` or `UNGATED`), both required, and the module's `ROUTE_DOMAIN` names
its group. The registry is the one source for the remote allow-list (`remote_allowlist.py`), the operator's
CSV-write switch (`csv_write_gate.py` refuses the write methods of `PLAN_WRITE` routes) and the generated
`route_manifest.py` (`python tools/generate_route_manifest.py`, `--check` in the contract test) and
`documentation/reference/API_ROUTES.md` (`python tools/generate_api_routes.py`).

**Read-only mode (the CSV-write switch).** The Admin app setting "Runtime & files" → `allow_csv_write` (default
`YES`), or the environment variable `RETIREMENT_SYSTEM_ALLOW_CSV_WRITE` (which wins), turns plan changes off. It is
read on every request. While it is off, every `PLAN_WRITE` route answers 403 "CSV writes are disabled", including
Plan Data form saves, snapshot restore, plan upload and Monarch imports, and the scheduled Monarch job writes and
acknowledges nothing. Viewing, builds, price refreshes, exports and leaving the demo plan still work. The planner's notice panel shows a "Read-only mode" notice while the switch is off. A write route
is `PLAN_WRITE` unless it is listed, with its reason, in `tests/test_csv_write_gate_contract.py`. A remote worker
reads its own workspace's settings, not the Admin app's: to put every remote member in read-only mode, start the
gateway with `--workers-read-only`. It sets the environment variable for every worker, wins over `--worker-env`, and a
member cannot undo it.

`src/server_services/*.py` hold the business logic behind most routes,
deliberately HTTP-framework-agnostic: they take plain dicts/paths/callables
and return `(payload, status)` tuples. The route layer owns permission
checks, request parsing, and JSON serialization; services own everything
else. The service modules are the files in `src/server_services/` (the architecture diagram,
`documentation/reference/SYSTEM_ARCHITECTURE_DIAGRAM.md`, shows which routes import which).

#### 3.4 Route groups

The route inventory is not repeated here, because a hand-kept table drifts.
`src/server/route_manifest.py` (`ROUTE_MODULES`, generated) lists every route by the domain of the module
that declares it, and `documentation/reference/API_ROUTES.md` adds each route's write class and remote
decision; Part C documents the curated subset of stable contracts. Each group is served by its route module
(section 3.3) and delegates to the matching `src/server_services/*_service.py` module
(for example the build routes to `build_service.py`, `build_job_service.py` and
`report_service.py`; the plan-file lifecycle routes to `plan_file_service.py`;
the rental routes to `rental_service.py`).

#### 3.5 Workspace and paths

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

#### 3.6 Multi-user server (remote mode)

A second way to run the app, for about 10 mutually untrusting users on one always-on Windows server, reached
through Tailscale Funnel. Desktop and local server modes are unchanged. Design: `documentation/archive/multi-user/multi-user-server-plan.md`
and the phase documents listed at the end of this section. The code is on `main`. The security review's verdict is
CONDITIONAL GO (2026-11-17): its six conditions are met on the owner's machine, and its open medium and low findings
are tracked in `documentation/SECURITY_MODEL.md`, which is authoritative for the current state.

Shape: browser -> Funnel -> **gateway** (login, TOTP, CSRF, reverse proxy) -> one **worker** per user, each the
ordinary app server in remote mode, bound to 127.0.0.1 and run under that user's own Windows account.

- **Remote mode** (Phase 1). `python -m src.remote_worker --workspace <data/users/ID> --provision demo|blank|none`
  runs the normal `src.server.create_app()` with `RETIREMENT_SYSTEM_REMOTE_MODE=1`. The supervisor must set
  `RETIREMENT_SYSTEM_SERVER_API_TOKEN` in the environment (never argv); every request needs it as `X-API-Token` or
  Bearer. The worker binds 127.0.0.1 on an ephemeral port, prints `RETIREMENT_WORKER_READY {json}` and writes the same
  JSON to `--port-file`, and exits if `--parent-pid` ends. `src/server/remote_allowlist.py` is a method+route
  allow-list read from the decisions each route declares (`route_registry.py`, §3.3): refused routes answer 403 ("not available on the server"), unknown routes 404. Paths stored in settings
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

Phase documents (`documentation/archive/multi-user/`): `multi-user-server-plan.md`, `-phase0-results.md`,
`-shared-state-inventory.md`, `-gateway-design.md`, `-supervisor-design.md`, `-monarch-secrets-design.md`,
`-frontend-design.md`, `-operations-design.md`, `-operations-runbook.md`, `-operations-measurements.md`,
`-security-review.md` (each with the `multi-user-server` prefix).

#### 3.7 Three local apps and the shared identity store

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
- **Launching.** `launchers/START_ADMIN_APP.bat` and the "Retirement Planner Admin" desktop shortcut
  (`tools/INSTALL_DESKTOP_ICON.py`, run by `launchers/CREATE_ALL_SHORTCUTS.bat`). The planner's launcher never starts the
  Admin app, so it is running only when the user started it.

### 4. Data architecture

#### 4.1 Canonical source hierarchy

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
2. **`local_state/retirement_system_v10.db`** — the legacy local database. The
   app neither reads nor writes it (R1128-ARC-03). At startup,
   `src/legacy_store_migration.py` moves its rows into `app.db` once: KPI and
   result snapshots, build events, price history, pricing freezes and
   `local_settings`. It backs the file up first, checks that every row arrived, and
   records the move in the `app.db` setting `legacy_store_migration`. Its
   `client_files` table (the old flat-dataset text) is no longer read: the
   one-time converter (WP10) was removed on 2026-11-30. The owner removes the
   file by hand (`OPERATIONS_RUNBOOK.md` section 5).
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

#### 4.2 Concurrency

`src/plan_file_io.py`: `plan_file_lock()` (a per-path reentrant
`threading.RLock`, needed because the server is a `ThreadingHTTPServer`)
wraps `atomic_write()` (unique temp file + `os.replace`).

#### 4.3 Plan snapshot lifecycle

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

- `plan.rpx.version_<timestamp>` (beside the plan file) and `app.db.version_<timestamp>` (in `local_state/`) — on Save & Exit, last 10 kept.
- `retirement_system_v10.db.before_legacy_migration_<timestamp>` — once, before the startup migration of the legacy database; never pruned.
- `plan.rpx.before_load_<timestamp>` — before a `mode: restore` load.
- `plan.rpx.before_snapshot_restore_<timestamp>` — before a build-snapshot restore.
- `plan.rpx.before_blank_<timestamp>` (and the legacy database's `before_blank` copy) — before Start New Plan clears the household facts.

Build-time reproducibility snapshots are separate: `src/build_snapshot.py`
builds the `build_snapshot_v1` document (fingerprints and hashes of build
artifacts), stored in the build's `build_results` row (`snapshot_json`). It
also copies the plan file beside the outputs as `plan_database_snapshot.rpx`.
The compare and restore endpoints in §3.4 use both.

#### 4.4 Schema and migration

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

#### 4.5 Plan row schema

Most plan facts use a six-column logical row: `section`, `subsection`,
`label`, `value`, `units`, `notes` — used by the `csv_exchange` text form, the schema
registry, UI rendering, and reporting inputs.

#### 4.6 Plan row model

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
primary file. The one-time converter (removed 2026-11-30) ran this import for an
old workspace and applied the `plan_data_migration` renames; a plan it converted
carries the marker `plan_meta['legacy_conversion.c3']`.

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
`test_plan_rows_feature_storage_unit.py`,
`test_stores_plan_store_unit.py`. `tests/plan_fixture.make_plan` builds a plan
file for a test workspace.

### 5. Build pipeline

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

### 6. Projection/engine architecture

#### 6.1 Pipeline facade vs. the real engine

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

#### 6.2 The real deterministic engine

**Which account of a tax type is drawn.** The cascade fixes the dollars each tax
type raises; `engine_kernels.draw_across_accounts(bal, ids, amount, rank)` splits
them between that type's accounts. With no `rank` it is the historical pro-rata
split. A user `account_draw_priority` (Plan Data `[Withdrawal Policy][Account Order]`)
becomes a `rank` through `owner_draw_policy.priority_rank`: the lowest number drains
first, equal numbers share pro rata, accounts with no number are drawn last, and a
short tier spills into the next, so the total never changes. It applies to the
pre-tax, taxable, Roth and HSA draws and orders automatic Roth conversion sources
among pre-tax accounts; RMD amounts stay per member and proportional. It does not
choose where deposits land (`core.accounts` keeps registry order).

With the optional `owner_draw_selection` module on and mode `rules` (Plan Data
`[Withdrawal Policy][Owner Selection][mode|pre_tax_policy|taxable_policy]`),
`owner_draw_policy.draw_rank` turns a named policy into the same `rank` once per year and
tax type (`year_rank`, cached in `row['_owner_draw_rank']`, so every tax top-up pass of
the year uses it). Pre-tax: `member_1_first`, `member_2_first`, `rmd_pressure` (members
under 59 1/2 without an exception last, then the earlier RMD start year). Taxable:
`member_1_first`, `member_2_first`, `low_gain_first` (lowest realized gain per dollar of a
non-mutating lot preview, basis-free dollars counting as no gain; needs lots). Default
and off state are `pro_rata`; a user account priority beats a policy for its tax type.
Unknown values, a single-member household, and a missing lot basis fall back to
`pro_rata` with a build notice. Mode `optimize` runs
`planning_engines.optimize_owner_draw_policy` after the Roth optimizer in `report_compute`
(selector `owner_draw_optimizer.select_owner_policies`; result in `c['owner_draw_optimization']`). Design:
`documentation/future/superpowers/plans/2026-12-03-owner-draw-selection-design.md`.

`src/projection_stages/deterministic_engine.py::run_deterministic_
projection_stage(c)` (imported as `project()` via `planning_engines.py`) is
the actual year-by-year loop from `plan_start` to `plan_end`. As of ticket
3.10 (engine decomposition, PRs #102–#106), the loop body itself is no
longer one large inline function: `deterministic_engine.py` (~1,600 lines;
the year loop itself is about 40 lines of `_step_*` calls, §6.7) drives the
per-year sequence by calling out to real, independently-defined
stage functions in ~17 sibling modules under `src/projection_stages/`,
sharing per-year state via `year_state.py` (`MutableYearState` carried
across years, `YearFlow` and `TaxStack` for one year; see §6.7). Roughly:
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

#### 6.3 Monte Carlo engines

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

#### 6.4 Optimization and scoring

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
  `sheets_summary_builder.py::build_sheet_executive_summary` for the Executive Summary's
  Forward-Looking Metrics rows.

#### 6.5 Stress scenarios

`src/reporting/sheets_stress.py` re-runs the deterministic engine with
config overrides (`run_scenario`): allocation mode, retire-later,
spend-more, sell-home, high-inflation, low-return, PDIA dividend/split
variants, "No Social Security Benefit Cut" (zeroing the base-case haircut),
"Divorce/QDRO Asset Split" (one-time proportional, tax-free reduction of
every investment account balance at a configured year, applied directly
against balances before growth that year — IRC §1041, no ongoing
alimony/support modeling), and a stackable Combined Stress Test.

#### 6.6 Architectural patterns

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
  The same rule covers Draw Forecast: the engine can record the tax lots it
  sells as `EvLotSale` events (withdrawals, loss harvesting and gain
  harvesting; only when `c['_record_lot_sales']` is set, and never as row
  keys), so the forecast does not choose taxable lots of its own.
  `report_compute` sets the flag for the baseline run alone while Draw
  Forecast is on and saves the records with the result snapshot's event log;
  Monte Carlo and scenario runs do not record.
- **Account-registry indirection.** `src/core.py`'s consolidated
  `account_registry`/`account_access` addresses accounts by owner/
  tax-treatment/type traits rather than hardcoded account names, with an
  optional per-account draw-priority override that stable-sorts the cascade
  without disturbing unprioritized accounts.

#### 6.7 Per-year state in the year loop

The year loop in `run_deterministic_projection_stage` runs about twenty
stages a year that share roughly 150 values. Those values live on four
objects, split by how long each lasts (`src/projection_stages/year_state.py`,
and `_RunContext` in `deterministic_engine.py`):

| Object | Lifetime | Holds |
| --- | --- | --- |
| `_RunContext` (`run`) | the whole run, frozen | `c`, the output `rows` and event sink, module switches (equity comp, disability, rental book), the first and second death years, and the path helpers bound to `c` (tax brackets, inflation and Social Security paths, spending factors) |
| `MutableYearState` (`st`) | carried across years | account balances and basis-free balances, home, autos, startup and note values, per-note balances, filing status and first death, CST balances, the capital-loss, DAF-deduction and ISO-credit carryforwards, the HSA expense bank, lifetime gift exemption used, the spending-guardrail state, recent gift totals, and the post-first-death home bases |
| `YearFlow` (`yf`) | one year, fresh each year | ages, the row being built, alive flags, home equity, note receipts, income, spending and health premiums, RMDs, the portfolio income split, DAF and QCD, the rental passive-loss preview, the Roth conversion, and the withdrawal cascade's draws |
| `TaxStack` (`tx`) | one year, fresh each year | AGI, taxable income, federal and state tax, NIIT, IRMAA MAGI, deductions, the total-tax figures, the stacked sale gains and their fixed tax addends, and the cash gap |

**The rule.** A value that must survive a year boundary goes on
`MutableYearState`; nothing on `YearFlow` or `TaxStack` reaches the next year.
`TaxStack` is separate from `YearFlow` because its figures are not settled
when their stage ends: stage 9 sets them, and the withdrawal cascade, the
gain-stack and true-up passes, the DAF make-up and the post-pass keep
re-solving them. `YearFlow` values are fixed once their stage has run (a few
are revised by the next stage, for example `portfolio_ordinary` by the rental
passive-loss settlement). Both per-year classes use slots and start every
field at `None`, so a stage that reads a value before the stage that sets it
fails loudly instead of reading zero.

**The loop.** Each stage is a `_step_*(run, st, yf, tx)` function in
`deterministic_engine.py`; the loop opens the year (`yf`, `tx` and the row)
and calls the steps in order. A step's body reads and writes the state
objects directly, and binds the most common names (`c`, `row`, `year`, `bal`)
as locals at its top. The stage modules (`income.py`, `spending_and_rmd.py`,
the `withdrawal_cascade_*.py` modules and the rest) are unchanged: they still
take keyword arguments and return result objects, and the steps unpack those
results onto `yf`, `tx` and `st`. Their signatures stay explicit, so each one
can be tested on its own without building the state objects.

**What is not moved.** The order of operations, every expression and its
arithmetic order are the ones the loop had before the state objects existed
(the golden masters pin this to the last bit). Stage-local temporaries stay
locals in their step. The four `_year_*` helpers W4-01 split out keep their
keyword-argument signatures; their steps pass the state fields to them.

### 7. Frontend architecture

#### 7.1 Shell

`frontend/index.html` — a single-page shell: header with global actions
(Save Changes, Download Workbook, Exit), a left guided-steps navigator
(`#sideNav`), a center pane (`#mainPane`, replaced wholesale on every
render), and a right contextual-help pane. `frontend/admin.html` is a
structurally parallel, separately-rooted shell for the admin console, driven
by `frontend/js/admin.js` rather than the dashboard scripts.

Since the 2026-11-28 system review (Wave 2):

- **Visual system.** `frontend/shared/tokens.css` holds every color (light and dark), the type scale,
  spacing and radius for all four apps. The Planner links it; the Admin app (`/tokens.css`), Financial
  Insights (`/tokens.css`) and the gateway (`/gateway/static/tokens.css`) serve the same file. Dark mode
  follows the operating system; `data-theme` on `<html>` overrides it. App stylesheets use the variables;
  `tests/test_design_tokens_ceiling_regression.py` counts hex literals and inline `style=` attributes
  outside the token file, and those counts only fall. The design (palette, type, navigation and screen
  layouts) is the W2-00 Design System artifact recorded in the system review, section 8.4.
- **Header.** A Help button at every width opens or closes the help pane; at 600 px and below the
  secondary controls fold into a Menu (`frontend/js/app_shell.js`). The `?` key opens help outside text
  fields and can be switched off from the help pane.
- **Notices (Wave 6).** Every transient notice sits behind one chip in the header row
  (`frontend/js/notice_tray.js`, `css/header_notices.css`): messages and toasts (`#actionMessage`), the
  save-error summary and the plan state ("Unsaved edits", "Reports may be
  stale", "Reports current"). The chip shows the most important one with "+n more"; its panel is an overlay
  under the header, so no notice moves the page. Errors open the panel once; "Snooze notices for 1 hour"
  quiets the rest. Page-specific guidance inside a step (for example the yearly tax-value check) stays
  on its page.
- **Form fit (Wave 6).** `css/form_fit.css`: a field's help "i" is a fixed slot beside its label's first
  line, never a line of its own; above 1180 px the fields packed two or three per row put the label over a
  box sized to its content (`.w-year`, `.w-pct`, `.w-num`, `.w-money`, `.w-date`), so labels get the
  cell's width. `tests/e2e/label-fit.spec.js` checks both on every nav step at 1440, 1181 and 375 px
  against a falling ceiling (`tests/e2e/baselines/label-fit-ceiling.json`).
- **Help pane.** At 1181 px and wider it opens on every page until the user closes it (remembered in
  `retirementHelpOpen`). Field help comes from `reference_src/field_help.json`, served with the rows
  (`GET /api/config/rows` -> `field_help`).
- **Actions.** There are no inline `on*=` handlers in the planner, its HTML pages or the Admin app
  (system review 2026-11-28, W3-01), so both content security policies allow no `'unsafe-inline'` script.
  Markup writes `data-on-<event>="saveAll(true); renderMain()"`: a list of calls of registered actions whose
  arguments are literals or reads of `this` and `event` (`this.value`, `this.dataset.key`, `event.key`), plus
  `event.stopPropagation()` and `return false`. `frontend/js/action_dispatch.js` parses the list (no eval) and
  runs it with `this` set to the element, from one delegated listener per event type: click, change, input,
  key, submit and drag events bubble from the target up as inline handlers did; focus, blur and toggle run only
  on their own element. Each file registers what its markup calls, without an import, in the one global
  registry: `Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { saveAll })`; a function
  the page reaches only through `window` is registered as an event-time lookup. Small bits of logic that used
  to sit in handlers are named actions (`moneyInputFocus`, `editChecked`, `setYtdTxSearch`).
  `node tools/js_codemod/inline_handlers.mjs --check` (run by `tests/test_inline_handler_dispatch_regression.py`)
  fails on an inline handler, a list outside the grammar or an unregistered name. The W2 form
  (`data-action` / `data-args` / `data-on` with `registerAction`) still works.

#### 7.2 Monolith-being-decomposed pattern

This is not a bundler-based SPA. Dozens of `dashboard_decomp_*.js` files plus
`dashboard.js` itself (several thousand lines) are loaded as a mix of classic
`<script>` and ES `type="module"` tags. `dashboard.js` remains the core: it
owns the `STEPS` catalog (the guided steps with id/group/title/help; `documentation/reference/FEATURE_CATALOG.md`
lists them), the
large `renderMain()` string-template switch, and dozens of module-level `let`
globals (`rows`, `activeStep`, `planLoaded`, `holdingsChanged`, etc.). Each
`dashboard_decomp_*` file is a mechanically extracted slice of that
monolith — each carries a header comment naming exactly which `dashboard.js`
globals it still reaches back into via `window.*` bridging, and most also
`Object.assign(window, {...})` their own exports for callers in other files that still use bare globals (a
falling ceiling, `WINDOW_GLOBALS_CEILING` in `tests/test_inline_handler_dispatch_regression.py`). Markup no longer
needs them: it reaches actions through the action registry (7.1).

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

**Bundling decision: not now.** `frontend/index.html` loads several dozen module scripts (the count and order
are frozen in `tests/frontend/wi015_script_order_wrapper_guard.test.mjs`) with window-global coupling. Script and style URLs carry no hand-bumped `?v=`: the planner server sends
`/frontend/` files with `Cache-Control: no-store`, and the PyInstaller spec bundles copies of the pages whose
local references end in `?v=<content hash>` (`tools/stamp_asset_urls.py`, W3-04) for the desktop exe, which
loads `index.html` from disk. Rows `ETag`: not added; nothing shows remote use is slow (W3-04). A bundler (for example
esbuild) would add a Node build step to the PyInstaller release, and the node
tests and several Python harnesses evaluate `dashboard.js` and the
`dashboard_decomp_*` files as concatenated classic scripts. Load time and request
count were not measured, so there is no evidence the local requests matter for a
local-only app. Revisit if measured startup latency or cache-busting errors become a problem (the CSP no longer needs
`'unsafe-inline'` for scripts, so it is no reason to bundle). Owner decision.

#### 7.3 Navigation model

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

##### 7.3.1 Housing optimizer and Next Housing Move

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

##### 7.3.2 Spending Adjustments and Large Discretionary

`src/spending_adjustments.py` implements category step-downs/step-ups
(`adj_N_category/start_year/end_year/change_pct` plan rows under Cashflow /
Spending Adjustments, served by
`/api/spending-adjustments`); factors compound multiplicatively in start-year
order and `ALL:<tracking type>` rows compound with a category's own rows.
Only Core Expenses, Housing, Wellness and Travel are adjustable. Large
Discretionary is a one-time-only model: `migrateLargeDiscLines`
(`dashboard_decomp_large_discretionary.js`) converts legacy repeating rows
into one dated row per year and never annualizes.

### 8. Reporting/output architecture

#### 8.1 Orchestration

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
Executive Summary sheet (`sheets_summary_builder.py::build_sheet_executive_summary`) renders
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

#### 8.2 Three artifacts, one source of truth

See `documentation/DESIGN.md` §5 for the audience-facing summary.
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

#### 8.3 Module catalog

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

### 9. Security and permissions posture

Multi-user server mode (section 3.6) is the exception: there the gateway enforces authentication (password, mandatory TOTP, CSRF, sessions) and the worker allow-list and path confinement apply; the paragraphs below describe the local desktop and server modes. See `documentation/archive/multi-user/multi-user-server-security-review.md`.

The current package is explicitly single-user and local-only, with
SaaS/multi-tenant scaffolding retained as unreachable code rather than
removed. This is a stated design choice ("the local machine boundary is the
primary trust boundary"), not an oversight — but every layer below resolves
to "always allow," and a spec reader should treat the permission machinery
as **present but inert**, not as enforced access control. The exception is the CSV-write switch (section 3.3), which is real and enforced for every `PLAN_WRITE` route:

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
- CORS: the planner sets no CORS headers. The blanket allow-any-origin header it once set was removed on 2026-09-07
  (system review SEC-1): the frontend is served same-origin, so nothing legitimate needs it. The CSP and frame headers are set on every response
  (`src/http_runtime/security_headers.py`); scripts are same-origin only.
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

### 10. Known architectural notes for future readers

- `projection_pipeline.py`'s 14-stage decomposition is a facade over one
  large function, not yet real (§6.1) — do not assume individual stages can
  be tested, replaced, or reasoned about independently of the whole.
- Vectorized Monte Carlo output is explicitly labeled approximate relative
  to exact-scalar (§6.3); treat differences between the two as expected
  until a tolerance-bounded parity check exists.
- `route_manifest.py` is generated from the route registry and groups routes by the domain module that
  declares them (§3.3); the modules still share helpers through explicit imports from `app_core` and
  `route_helpers`, so a domain module is not an independently testable unit.
- Multi-tenant identifiers (`workspace_id`, `client_id`) persist throughout
  the codebase but are hardcoded to `"local"` everywhere they resolve
  (§3.5) — there is no multi-tenant capability to build on top of without
  first removing this constraint deliberately.
- `src/build_entry.py::run_build()` is a working, unused alternate build
  entry point for a non-desktop host (§5) — it is not currently reachable
  from either shipped launch mode.

## Part B. Functional behaviour

Source: `documentation/archive/reference/FUNCTIONAL_SPEC.md` (archived; merged here 2026-11-28).

Generated: 2026-08-29, updated 2026-11-12 (PDF claims removed; no PDF output exists), 2026-09-07 (Wave 5 item W4-8, finding DOC-201:
backfilled QLAC, the Monarch Money auto-import module, the Financial Insight
companion app, phase-varying Roth conversions, and the adoptable
Guyton-Klinger/floor-ceiling spending policy -- all shipped after the
original generation date and previously undocumented here); updated 2026-09-30
(WI-703, finding DOC-003: backfilled the housing optimizer and Next Housing
Move, Plan Features, Spending Adjustments and the one-time Large Discretionary
model). Describes the
system as the code currently behaves. This is not a changelog — it does not
describe how the system got here, only what it does today.

### 1. What the system is

A local desktop application that turns one household's financial facts
(income, spending, assets, liabilities, holdings, insurance, estate plan) into
a year-by-year retirement projection, a set of optimization recommendations
(what to change), a set of stress tests (what could go wrong), and an
advisor-grade report package (Excel workbook, offline HTML dashboard, and
an in-app results browser). It runs for one household at a time, on the
household's or advisor's own machine, with no server-side multi-tenant
component.

### 2. Personas

- **Household user** — enters household/income/spending/asset facts, sets
  planning levers (Roth policy, withdrawal order, allocation targets, SS
  claiming age), imports actual spending, builds and reviews reports.
- **Advisor / power user** — validates assumptions, tunes advanced strategy
  and optimizer controls, reviews the full workbook and diagnostics sheets,
  uses the admin console to manage system-wide assumptions (tax law, capital
  market assumptions, pricing) across engagements.
- **Developer/maintainer** — extends projection logic, reporting sheets, and
  test coverage (out of scope for this document; see `documentation/CONTRIBUTING.md`).

### 3. Core domain concepts

These are the terms the rest of this document and the product itself use.
Full definitions also live in `src/glossary.py`, which is the canonical
source shown in-app.

- **Plan** — the complete set of household facts plus the levers the
  household controls. One plan is active at a time; it can be saved,
  reloaded from a plan file (`.rpx`), and exported and imported as a CSV plan set.
- **Withdrawal cascade** — the fixed order the engine draws on accounts to
  cover any year's cash shortfall: RMDs (forced) → HSA (contingent-liability
  draw, then the scheduled window) → pre-tax/IRA (bracket-aware) → taxable/
  trust (with in-year tax-loss harvesting and gain harvesting) → an uncapped
  pre-tax pass once nothing else is left → Roth, last resort. This *is* the
  household's real spending policy; every other "compare withdrawal orders"
  tool is analysis layered on top of it, not a different way the plan
  actually spends.
- **Spending tiers** — every budget line is classified Essential / Important
  / Discretionary / Contingent-Liability, distinguishing spending that would
  genuinely hurt to cut from spending that is flexible. Distinct from, and
  not the same axis as, the account withdrawal cascade above.
- **Planning Levers** — the dials the household actually controls: Roth
  conversion policy, withdrawal sequencing, asset-allocation targets and
  mode, Social Security claiming age, state residency choice, giving
  strategy, forced conversions. Levers are inputs, not results — they are
  captured and edited on the dashboard's Planning Levers input page. The
  workbook's Sheet 27, also titled "Planning Levers," is a different thing
  despite the shared name: an interactive what-if screening worksheet with
  its own hardcoded, client-independent test levers (spending cuts, working
  longer, etc.) and formulas estimating directional TNW/Monte Carlo impact.
  It does not restate these dials or read any of their source files.
- **LCV (Lifetime Consumption-and-transfer Value)** — the headline scoring
  metric for Roth-conversion recommendations: present value of everything the
  household gets to spend over its lifetime plus the after-tax value
  transferred to heirs at death. Answers "how much did this household
  actually get, in total," not just terminal net worth.
- **Feasibility gate** — a Roth-conversion strategy is only eligible to be
  *recommended* if Monte Carlo shows at least a 95% probability that
  essential spending stays fully funded under it. A strategy can score well
  on LCV and still be excluded from the recommendation if it fails this gate;
  it stays visible for comparison, just not selected.
- **ELTR (effective lifetime tax rate)** — total taxes paid, discounted to
  plan start, divided by total gross cash that passed through the
  household's hands, discounted to plan start. One number answering "what
  share of every dollar did taxes take," reported as a distribution across
  Monte Carlo paths, and as a single whole-lifetime figure for the built
  baseline plan (Executive Summary; Planning Workbench Impact matrix).
- **FCV / EFTR (forward-looking LCV/ELTR)** — the same two figures restricted
  to what's left from today forward: years already elapsed are excluded, and
  present value is taken from today instead of plan start. Answers "from
  here on" for a plan that's partway through its horizon, rather than "over
  the whole plan." Shown on the Executive Summary and in its own
  supplemental Planning Workbench panel, deliberately separate from the
  Impact matrix's whole-lifetime LCV/ELTR — a saved comparison case is
  captured once and never re-run, so a "from today" number attached to it
  would go stale the moment it's reviewed later.
- **Monte Carlo stress test** — runs the plan hundreds to thousands of times
  under randomly sampled market returns, inflation, and (optionally)
  mortality, reporting probability of success, probability essential spending
  stays funded, percentile net-worth/spending bands, tax NPV, and ELTR. Two
  engines exist (see §7): an exact per-path re-run of the real projection
  engine, and a faster vectorized approximation used for large sample counts.
- **Spending policy (Guyton-Klinger / floor-ceiling band)** — the household
  can select an adoptable discretionary-spending policy (fixed real spend by
  default, a classic Guyton-Klinger adaptive raise/cut guardrail, or a
  floor-ceiling band), which genuinely governs the plan's actual
  discretionary spend in both the deterministic projection and Monte Carlo
  — this is no longer a shadow comparison. When a guardrail policy is
  active, Monte Carlo's headline "Probability plan is fully funded" is relabeled
  conditional on the plan's own modeled spending cuts, and the worst
  single-year modeled cut is disclosed alongside it; essential spending's
  own funded-probability is unaffected, since guardrails only govern
  discretionary draw. An independent age-phased real-spending curve is
  available under any policy.
- **Holding-period / real-loss-aware allocation** — buckets today's liquid
  balance by how soon the plan's own withdrawal schedule will spend it (0–2,
  3–5, 6–10, 11–15, 16+ years out), then penalizes holding equities with
  near-term money and holding cash with long-horizon money, based on
  per-asset-class real-loss-probability curves.
- **Tax-loss harvesting (TLH) / 0%-bracket gain harvesting** — TLH sells
  underwater lots to bank a deductible loss (offsets gains, then up to
  $3,000 of ordinary income, carries the rest forward); gain harvesting is
  the mirror move — sell appreciated long-term lots up to the room left in
  the 0% capital-gains bracket, tax-free, to step up basis.
- **Social Security funding-cut assumption** — the baseline projection itself
  assumes Social Security benefits are cut (22% by default) starting in a
  configurable year (2032 default), modeling trust-fund exhaustion as the
  realistic base case rather than an optimistic assumption. A stress
  scenario shows the *optimistic* alternative (no cut).
- **Divorce / QDRO scenario** — an optional, one-time, tax-free split of
  investment account balances at a configured year and percentage, modeling
  the asset-division impact of a divorce (not ongoing alimony/support).
- **Optional modules** — most non-core capabilities (equity compensation,
  DAF/charitable giving, LTC stress, survivor stress, divorce stress, 529
  education funding, business succession, special-needs planning, RMD audit,
  etc.) are switched on a per-plan basis. A disabled module runs no logic at
  all and produces no workbook sheet — it is not merely hidden.

### 4. What the household can do — functional areas

#### 4.1 Household, income, and timing
Enter member identity, dates of birth, retirement ages, filing status,
survivor assumptions, and Social Security policy; enter earned income,
self-employment income, pensions/annuities, and Social Security benefits per
person (with a claiming-age calculator using the SSA early/delayed-credit
reduction formula). A QLAC (Qualified Longevity Annuity Contract) can be
funded from a member's pre-tax balance up to the statutory dollar cap (or
remaining pre-tax balance if lower); the system recommends the largest
fundable premium and excludes the funded amount from that member's RMD base
until the contract itself starts paying deferred income.

#### 4.2 Spending
Maintain a category taxonomy (tracking type → group → category, with alias
rules for auto-classifying imported bank transactions) covering core
recurring spend, housing (rent vs. own, mortgage, sale assumptions),
wellness/healthcare premiums (pre-65, Medicare Part B/D/Medigap) and an
out-of-pocket medical cap, travel, and large one-time discretionary items.
Household can enter budget lines with start/end years or one-time years and
CPI or manually-overridden growth.

**Large Discretionary** items (major trips, weddings, big gifts and similar)
are one-time only: each is entered as a single dated row for one year and is
never spread over several years. Older plans that stored a repeating
start-to-end-year row are converted on load into one one-time row per year,
with a notice; an item that would repeat for more than ten years is flagged
as better placed in a Core category.

**Spending Adjustments** let the household step a category's spending down or
up from a given year (for example "Travel −20% from 2035"). Each adjustment
names a category (or "All" for a whole tracking type: Core Expenses, Housing,
Wellness or Travel), a start year, an optional end year (blank means the end
of the plan) and a percent change. Inflation keeps applying on the adjusted
amount, and several adjustments on the same category compound in start-year
order (−20% then −10% is 0.72 of the original). Large Discretionary, Taxes and
Business spending cannot be adjusted this way.

#### 4.3 Assets, holdings, and liabilities
Enter tax-lot-level investment holdings (account, symbol, purchase date,
shares, cost basis, lot type), cash reserves/liquidity buffers, home and
other real assets, HSA and DAF balances, other assets, and auto/HELOC/
student-loan liabilities (amortized into projected cash flow). Refresh
market prices from configured providers with cached snapshots and provider
fallback; view portfolio drift against target allocation.

#### 4.4 Protection and estate
Enter life, disability, long-term-care, umbrella, auto, and home insurance
policies; annuity death benefits; estate structure (trusts, gifting, step-up,
special-needs sub-trusts) with federal/state exemption references; business
entity data (valuation, buy-sell funding, key-person coverage) when the
household owns a business.

#### 4.5 Strategy (the levers)
- **Roth conversion policy** — choose a conversion strategy (bracket-fill
  target, fixed amount, IRMAA-guardrail-aware, a phase-varying schedule that
  targets a different bracket ceiling in successive phases of retirement, or
  let the optimizer recommend one from ~30 candidates scored by LCV and
  gated by the 95% feasibility threshold).
- **Spending policy** — adopt fixed real spending (default), a
  Guyton-Klinger adaptive guardrail, or a floor-ceiling band as the plan's
  actual discretionary-spend policy (§3); optionally layer an age-phased
  real-spending curve on top of any of the three.
- **Withdrawal sequencing** — the account draw order is fixed by the
  cascade (§3), but the household can compare named alternative orders
  (current plan, taxable-first, proportional, Roth-first) as a simplified
  side-by-side, and set per-account draw-priority overrides.
- **Asset allocation & location** — choose among five allocation modes
  (household-set target, optimizer risk-budgeted, max-Sharpe, pure tangency,
  holding-period real-loss-aware), with per-asset-class include/exclude/
  "consider alternate first" preferences (e.g., let guaranteed income stand
  in for bonds).
- **State residency** — compare projected tax impact of relocating.
- **Next Housing Move (housing optimizer)** — found under Strategy →
  Optimize. The household describes what might happen to the current home
  (sell it in some year, or keep it) and up to five later moves, each with
  its own year and a buy-or-rent choice. Selling and moving are separate
  decisions, so renting for a couple of years while the old home is on the
  market can be modelled. The tool works in two steps: it first screens
  candidate ZIP codes and towns against the household's constraints (for
  example being near family and never owning two homes at once), then runs
  the projection engine on the surviving location and timing combinations
  and ranks them by their effect on the plan. Housing costs there are
  estimated from state and area type (city size and population), not from
  the ZIP code itself. A kept home earns no rental income in the model,
  unless Rental Properties is on: then a third choice, keep and rent out,
  rents it from the move year at a rent the household gives, with its
  Schedule E tax, and notes the section 121 window and depreciation
  recapture; Convert my home links to the Rental Properties page. This
  section is gated by the Next Housing Move feature switch on Plan
  Features: while it is off, the saved sale, next-step and residency values
  are kept and listed on the page but the projection ignores them.
- **Special strategies** — HELOC as a spending backstop, charitable giving
  (bunching, QCD, DAF sizing recommendations), 529 education funding, equity
  compensation (RSU/RSA/NSO/ISO/ESPP) timing.
- **Scenario change sets** — save named bundles of lever positions and
  compare them side by side against the baseline plan (a presentation mode
  over the same optimization machinery, not a separate engine).

#### 4.6 Stress testing
- **Monte Carlo / Probability Analysis** — choose a fast (vectorized) or
  high-fidelity (exact scalar) engine mode and settings; view success
  probability, essential-spending-funded probability, percentile bands, tax
  NPV/ELTR distributions, and the Guyton-Klinger shadow comparison.
- **Survivor / early death** — solvency after one spouse's early death.
- **Long-term care** — impact of an LTC event on the plan.
- **Divorce / QDRO** — impact of an imposed asset split at a chosen year.
- **Combined stress test** — stacks multiple stress conditions in one run.
- Each stress area (survivor, LTC, divorce) is gated by its own optional
  module toggle and shows an explanatory placeholder when off.
- **Suggested fixes for a failing stress** (`src/stress_remediation.py`) —
  when an LTC scenario or the divorce split fails, the LTC and Divorce/QDRO
  sheets list, per scenario, the smallest change on each lever that makes it
  pass again: cut base spending (half-percent steps, up to 40%), keep working
  up to 5 more years, or claim Social Security later (up to 70). Every value
  shown was re-run and passed; when no single lever is enough, the sheet says
  whether all of them together would be. Suggestions only: the trials run on
  copies, and nothing is applied to the plan. Levers and stress cases are
  plain data, so another stress sheet can call the same search. Monte Carlo
  keeps its own rescue analysis, the required spending cut on failing paths.

#### 4.7 Reports and review
Build a full report package on demand; watch build progress; review a
"Build Impact" diff of what admin/system assumptions changed since the last
build; browse every workbook sheet in-app (Results Explorer) without opening
Excel; download the Excel workbook; review a plan-data summary;
review Spending Analysis (actual vs. budget, annualized run rate, portfolio
growth vs. prior year, reconciliation back into the 30-year model). Monarch
Reconciliation compares each account number in the app with Monarch's daily
balance as of a chosen date. It opens on **Needs a decision**: each difference
is resolved with Update app (after a preview), Ignore this time, Always update, or
App is source. **All mappings** lists every match with its policy (ask, auto,
app, ignore); a mapping CSV can be imported to seed matches. Targets: Accounts &
Sources rows, home and mortgage plan inputs (autos are Other Asset Items), Other Asset Items (value and
as-of date together), notes and liabilities. Auto policy copies Monarch's number at
the 04:00 import unless the change is a plan-start input or over both 10% and
$5,000. Closed accounts with no balance are quiet; a closed account that still
holds money is flagged. Every change is logged (by you or automatic) with Undo and
Undo all automatic updates. Investment accounts and annuities/pensions are report
only. "Ignore this time" and other set-aside choices are kept in the plan file
(`plan_meta` key `attention.dismissed`), tied to the exact imported number.

**Needs your action** (`src/attention.py`, `GET /api/attention`): one check, with a
provider per area (account balances, sales waiting for lots, failed or stalled
Monarch imports, tax and benefit values due for a yearly check). A failing provider is named
and the others still answer. The left nav shows an amber "! N" tag on the step, or on
its group when collapsed, and Plan Status lists every item with a way to act on it.
The page checks again after every write.

**Left-nav status words** (R1214-UX-06; `stepBadgeHtml` in `dashboard_decomp_step_stats.js`): one
vocabulary, each word also spoken in full for screen readers. A step shows at most one state word, the
first that applies: a red count of **required fields missing**, **Edited** (unsaved changes on that page),
**Out of date** (the reports need a new build) or **OK** (all required fields complete). **Over budget**
(`! >3%`, Actual Spending only) is shown beside it, so an edit no longer hides it. The amber `! N`
**Needs your action** tag (imports, balances, sales, tax values, plan assumptions) is separate from
"missing"; the words "need attention" are not used for either. A row with two or more tags puts them under
the step name. In Maintain mode the progress line says "N required missing". The Plan Status page is
titled "Plan Status" like its nav label, and its Needs your action list comes right after the plan buttons.

#### 4.8 Year-to-date actuals
Upload or manually enter actual account transactions and balances for the
current year (with add/replace/deduplicate import modes); the system blends
these actuals into the current projection year and reconciles modeled vs.
actual balances. As an alternative to manual entry, Monarch Money account
auto-import (below) can supply these transactions automatically.

#### 4.9 Monarch Money auto-import
An optional module that automatically syncs transactions and balances from
a household's Monarch Money account into year-to-date actuals (§4.8),
avoiding manual entry. Configured with a source directory (confined to the
app's own workspace root) that a scheduled or on-demand job reads from;
"Import now" runs the sync immediately. Newly-imported rows are matched
against, not duplicated on top of, any rows the household already entered
manually. The Monarch Extractor also exports daily account balances; they are
imported into the plan file by the same job and feed Monarch Reconciliation.
The job writes only while one of the household's own plans is the open plan:
with the demo plan or a saved case open it skips the run, says why on the
status panel, and leaves the extractor's pending rows waiting for the next run
on the household's own plan.

#### 4.10 Financial Insight app (companion app)
A companion browser app, run alongside the main planner, that charts a
household's historical net worth and spending trends over time from saved
snapshots — a longitudinal view the main single-plan-projection app does
not otherwise provide. Runs as its own local process on its own port; not
part of the main app's route registry. Its Net Worth and Holdings charts use
Monarch's daily account balances (account type, match to the plan and Ignore are
set on the app's Monarch Reconciliation page and read at import; per-chart
inclusion is set in each chart's Accounts popover). One Time scope pulldown (1 Week,
1 Month, 3 Months, 6 Months, YTD, 1 Year, All Time, Custom) drives all four charts: net worth,
Liquid Investments and Cash, Investment Net Flows (from a daily flows ledger) and Spending
(computed per window, with last-year, prorated-budget and full-year-budget markers). The page
updates its data on open (with an Updating Data overlay) instead of a Run now button;
All Time starts 2025-02-01.

A **Snapshot | Trends | Projections** switch beside the Time scope pulldown
swaps the charts for a live balance sheet (Snapshot) or the latest workbook build's
Net Worth and Cash Flow tables (Projections); the page remembers the choice. Snapshot has two tabs,
**Holdings** (below) and **Realized** (the gains and losses on confirmed ledger sales, grouped by
Symbol, Account and Term, with a tax-year pick, "Taxable accounts only" and "Wash-flagged only" filters,
and an "Include unconfirmed (estimate)" option; unconfirmed sales are never in the totals, the tax or the
projection). Projections has a Net Worth | Cash Flow table switch, a Years box (1 to 30), column groups that
open and close (Expand all and Collapse all), and a line saying when the plan was built. Snapshot Holdings:
- values the plan's holdings lots at live market prices, which are delayed about 15 minutes;
- shows today's change and the change since the prior year-end close, by asset class and
  equity sub-class, with each row expandable to its tickers;
- includes a strip for the S&P 500, Dow and Nasdaq.

Returns are net of new money (Modified Dietz over the lots):
- lots held at 12/31 start at that day's close;
- lots bought since count as new money from their purchase date;
- reinvested dividends count as gain;
- gains on positions sold during the year are not included;
- Cash Start: for year to date it is the Planner's Prior Year End Cash (Accounts & Sources, set by Start
  tracking on the Year-End Transition page). For any other Time scope it is an estimate marked "est.":
  the mapped Monarch accounts' balance on the start day less the value of the account's other holdings then
  (sold lots included), floored at $0. Anything missing from the holdings or sales ledger lands in that cash.
  An account with no mapping or no balance that early keeps Start $0.

The holdings value is checked against the latest Monarch investment balances and flagged
when more than 1% apart. Non-liquid assets, checking and debt come from the latest Monarch
balances by account type.

An estimated tax line uses the Retirement Planner's own after-tax method (`src/after_tax.py`) on today's
balances, so the page and the Planner's reports estimate tax the same way:
- pre-tax holdings, the IRA-funded joint annuities and the pension in full, at the Planner's heirs'
  10-year bracket rate;
- after-tax single-life annuities only above their premium;
- taxable and trust account unrealized gains from the lots' cost basis: federal LTCG, NIIT and state,
  with no step-up (nobody has died yet);
- the HSA balance, when it is not left to a spouse.

Each non-liquid account's Tax Treatment and After-Tax Premium come from the Planner's Accounts & Sources
page (matched by name or by the saved account match). The tax table also shows what flat 25% / 15% rates
would give. If the plan cannot be read, flat rates are used. Rates in
`financial_trends_reporter/data/live_snapshot_settings.json` (`pre_tax_rate`, `ltcg_rate`, `annuity_basis`,
`non_liquid_tax`) still override. The Planner's report figures are for the end of the plan, so they differ.
The result rolls up to after-tax net worth.

Prices refresh every 60 seconds only while the view is shown, the tab is in front and the
market is in pre-market, regular or after-hours trading; a Refresh now button fetches at once.

Snapshot (Holdings) also shows a **Next planned draw** card (`financial_trends_reporter/next_draw.py`),
fed by the Planner's Draw Forecast (section 4.20):
- It shows the next two scheduled draws (they can fall in the same month): month, account, amount and
  what to sell (the two largest pieces, then "and N more"), with an estimated share count from the
  snapshot's live quotes. When the window has months the plan has no draw left for, it names the first
  one with its shortfall, and the total when there are more.
- It is data on the `/api/live-snapshot` payload (`next_draw`), not a new route. The app calls the
  Planner's forecast service in process; there is no HTTP call to the Planner.
- It is hidden when Draw Forecast is off, the forecast is not ready, there is neither a draw nor a
  shortfall, this app is
  looking at a different plan than the Planner's active one, loading it fails (logged), or the money
  view is not dollars.
- A build from an earlier month adds "Plan built <date>; numbers may be stale."
- The link to the Planner's Draw Forecast page (`/#draw_forecast`) appears only on the multi-user
  server. The Planner shows that page as soon as a plan is open (at once with "Auto-load plan on next
  start", otherwise after Open Current Plan). The desktop app says in words where the full schedule is.
- It carries the line "A planning estimate from your saved plan, not advice. Check the lots and
  prices before you sell."

A **Help** button in the page header opens a plain-language panel for the view in front, and for
Snapshot for the tab in front (`frontend/shared/app_help.js`: `INSIGHTS_HELP`, one entry per view or tab, each
with the words it uses from `INSIGHTS_GLOSSARY`). The help must name every control, column and term the
view shows and use the labels on the buttons (`tests/frontend/app_help_copy.test.mjs` checks both). Add a
tab or control, and its help, in the same change.

#### 4.11 Settings
Economic and tax assumptions (capital market assumptions, correlations, tax
constants, state tax tables), optional-module toggles, a field-finder search
across every plan input, per-sheet/column workbook formatting overrides, and
data/maintenance tools (pricing snapshot management, local backups, CSV
export and import of the plan set, a low-level config console).

#### 4.11a Plan Features
Settings → Plan Features is the single place where the household turns
optional planning features on or off. Features are grouped by the part of life
they cover (taxes, housing, protection, risk and so on) and can be filtered
by the kind of question they answer. Turning a feature off excludes it from
the build and hides its navigation step, but never deletes what was entered;
a feature that is off while still holding data says so on its row. Features
that only add workbook output can be toggled without changing the navigation.
The Next Housing Move switch also lives here (Housing & Property group).

Data-conditional auto-off (item #330). Four features switch themselves off
when a build starts while the plan holds no data for them: Spending Tracker /
YTD (no transaction this year), Education Funding 529 and Equity Compensation
(no entered row in their input sections) and Rental Properties (no property).
The catalog marks them `auto_off_without_data`; `src/feature_auto_off.py`
writes their stored switch off once, before the build reads the plan, and the
build response lists them (`auto_off`). It is a write, not a read-time rule:
`feature_enabled`'s precedence ladder is unchanged, an environment override
still wins, and a switch turned on is never undone before the next build.
While such a feature is off, no screen but Plan Features (and the nav Features
popover, its other switch) mentions it: its nav step, page sections, "turn it
on" notes, help text (`frontend/js/help_feature_prose.js`), the Spending
Model's actual-spending figures and the Plan Status pointers are all hidden.
Entered data is kept. Turning one on shows the warning that it switches itself
off again at the next build if no data has been entered.
`tests/e2e/auto-off-features-hidden.spec.js` walks every page the nav shows
with the four off and fails on any mention. Existing Life Insurance is not
auto-off: its section also holds every other policy type.

#### 4.12 Admin console (advisor/system scope)
A separate console for system-wide (not per-plan) settings: app/runtime
configuration, pricing/market-data provider settings and security-master
data, allocation policy and asset-class universe, optimizer/rebalancing
defaults, ETF universe and replacement rules, tax constants and tax-law
update tracking, workbook build diagnostics, and reference-file editing. Any
per-client plan data shown here is read-only.

#### 4.13 Planning Workbench
A cross-cutting workspace that unifies strategy, stress, and scenario tools
into one flow: pick a baseline, build a change set, choose a run type, see
the impact, decide. The Impact matrix (Unified Comparison Matrix) compares
the built baseline against every saved case by success probability, LCV,
ELTR, and total Roth conversions — the same whole-lifetime figures the Roth
optimizer and Monte Carlo engine report, so a saved case is directly
comparable to those. A separate "Forward-Looking (From Today)" panel below
the matrix shows FCV/EFTR for the latest build only, deliberately kept off
the matrix itself since those numbers move every day and a saved case's
snapshot does not. Also includes a "Strategy Levers" table ranking each
lever by its estimated effect on terminal net worth and success rate, each
with a jump-to-source link back to the real input page. This workspace
holds its own state locally and never mutates the saved plan on its own.

#### 4.14 Investment Sales Ledger
A running record of realized investment sales, one row per lot sold: sale date, account,
symbol, shares, proceeds, fees, cost basis and purchase date. The page works out each gain and
whether it is short or long term (long term only after the first anniversary of the purchase),
and has three tabs: To fix (sales waiting for lots, wash-sale reviews, the transaction log),
Sales (the sales themselves) and Tax year (the year's net gain or loss, the capital-loss
carryforward and possible wash sales). Sales come from a broker import, a CSV, or are entered by
hand; a voided sale drops out of the totals and can be restored. Only taxable accounts carry a
gain; pre-tax, Roth and HSA accounts show none. The ledger feeds the realized-gain tax line;
it does not change the household's projection on its own. Broker files are imported from the
Holdings page (Import tab).

#### 4.15 1099-B import
On the Sales Ledger, the household chooses the Planner account and the broker (E*Trade 1099-B,
E*Trade Gains & Losses CSV or Vanguard), supplies the statement as text or a PDF, and gets a
difference report before anything is written: lines that match the ledger, change it, are not
yet entered, or have no 1099-B line, with the totals and the wash-sale loss disallowed in box 1g.
The household must tick that the report was reviewed before Apply is allowed, and the Planner
account is always the household's own choice, never read from the statement. The parsing and
the comparison run on the server; the page only displays and posts the choice.

#### 4.16 Wash sales
Sales Ledger, To fix, Wash sales: each loss sale with a purchase of the same security inside the
30-day window gets a card showing the loss, each replacement purchase and how much of the loss
is disallowed and how much stays deductible. The household records one of three reviews (wash
sale, broker already reported it, not a wash sale with a stated reason), each reversible. A
warning lists loss sales still inside their window. The rules are applied on the server
(`src/wash_sales.py`); whether a given case is a wash sale is a tax-advisor question.

#### 4.17 Year-End Transition
An ordered new-year checklist: clear overdue reference-constant items, start the new year's
account tracking, update the personal numbers that changed, and close last year's cash
reconciliation. Each step shows Done, Open or Not applicable from the plan's data and links to
the page that does it. Starting tracking copies each account's current value into the prior
year-end balance dated 12/31, and each Investment account's Prior Year End Cash is replaced with the
holdings' cash then (cleared when there is none), so last year's figure never feeds the new year's Snapshot; closing the cash year freezes that year's reported withdrawals and
shows "Changed since close" if a late broker file arrives, with Reopen. Nothing closes a year
automatically, and the page does not change the projection.

#### 4.18 Account Tax Basis
The inputs the optional Cash Pair Status Tax needs: Roth own contributions and the first
contribution year, the HSA expense bank, and the on/off switch (off by default). Pre-tax accounts
need nothing and taxable accounts are taxed through the Sales Ledger. When the switch is on it
affects only the first plan year: cash reported withdrawn from the account becomes a forced draw
taxed as ordinary income. The 10% early-withdrawal penalty on Roth earnings and the pre-65 HSA
penalty are not modeled.

#### 4.19 Checking & Savings
Each checking or savings account with a balance and a last-updated date; the household can add,
delete or link an account to the account import. An imported balance is not edited here but
through Account Reconciliation. Balances count as cash in the plan and feed net worth, the
spending reserve and the next build's starting values.

#### 4.20 Portfolio Draw Forecast
An optional feature (Plan Features, **Draw Forecast**, on by default; catalog key `draw_forecast`) that
places the projection's annual draws from each account into months and names what to sell. The engine
decides the amounts; the forecast only schedules them. For every year and account the scheduled draws
add up to the engine's figure within one cent, and no projected number, tax or golden pin changes. It
reads the newest saved build and never runs the engine. The rules are in
`documentation/FINANCIAL_METHODS.md` section 7. Code: `src/draw_forecast.py`, `src/draw_timing.py`,
`src/draw_asset_selection.py` and `src/draw_plan_facts.py` (pure), `src/draw_forecast_payload.py` (loads the inputs;
`src/server_services/draw_forecast_service.py` re-exports it), `src/reporting/sheets_draw_forecast.py` (the sheet),
`GET /api/draw-forecast` (Part C).

**Window.** A rolling monthly window from the current month: 24 months by default, 6 to 36. The by-year
view runs to the plan's end; years after the window are marked as estimates. Two plan settings,
`draw_forecast_window_months` and `draw_forecast_cover_months` (1 to 12, default 3), live under
Withdrawal Policy / Draw Forecast. A saved value out of range falls back to the default.

**This year.** With the third-party auto-import on and a cash ledger present, withdrawals so far this
year come off each account's planned amount, and the rest is spread from the current month to December.
Without that figure the whole year's planned amount is spread over the remaining months, and a notice
says so.

**When a draw happens.** Cash is simulated month by month from today's checking and savings balance. The
floor is the Reserve Requirements reserve for the current year (years of spending times base spending),
and the same floor is used for the whole window. A draw is scheduled when cash is below the floor, or
when this month's and next month's need would take it below. Its size covers the cover months and is
rounded up to $500; with a cover of 1 a draw lands in the month that needs it, not a month ahead. Estimated
tax payments (April, June, September and January) and one-time purchases that name a month make those months
need more. Salary stopping at retirement, and Social Security, pensions and annuities starting, move need
between the months of that year. Each year starts from the cash the scheduled draws really left, so a
shortfall is not assumed to have been covered. A draw the year has no
budget left for is shown in its month as "Not covered", with a notice, and totalled by year.

**What to sell.** In taxable and trust accounts: the lots the engine recorded selling, in the engine's
order. In pre-tax, Roth and HSA accounts, and in taxable accounts with no recorded lots: cash first,
then the asset classes most over target, largest holding first; with no target allocation, in proportion
to holdings. The first year names symbols; later years name asset classes only.

**This page** (Draw Forecast, Analyze group), top to bottom: a readiness strip naming each missing input
and switched-off feature, with a button to the page that fixes it; the "Months to schedule" and "Months of
cash each draw covers" boxes and Export CSV; the forecast's notices; the monthly table (month, cash need,
account, draw, what to sell, why, flags), where Roth conversions and harvests are rows marked "Not a draw";
the by-year table (each account, tax-advantaged sales by asset class, realized gain, not covered, other
planned moves, scheduled or estimate); this year so far (planned, withdrawn, remaining by account); and the
limits. With the switch off the page says how to turn it on; before a build it shows only the strip, the
controls and the limits. Older plans get the two setting rows when they are opened, so a change is saved.

**Workbook sheet** (Draw Forecast, the last of the Reports group; build-time name `41. Draw Forecast`). Present only
while the switch is on. The build hands the same payload `GET /api/draw-forecast` returns, for the run it has just
saved, to the sheet, which computes no figure of its own: the note on Reserve Requirements, the readiness items and
notices, the monthly window, by year, this year so far and the limits. It uses the saved window and cover-month
settings. If the run could not be saved or the forecast fails, the sheet says to build again, the build log carries
a warning and the rest of the workbook is built.

**One-time purchase month.** A one-time Large Discretionary row, and a one-time budget detail line, has an
optional Month. It changes no projected number; it only tells the forecast when the cash is needed. Left at
"Any", the purchase is part of the year's even spread. It is stored as an extra column of the spending budget
(`one_time_month`), so no plan-file migration is involved.

**Dependencies** (declared in the module catalog and enforced through `feature_enabled()`):

| Feature or input | Kind | When it is off or missing |
|---|---|---|
| Reserve Requirements | Hard | Cannot happen while Draw Forecast is on: the resolver keeps it on and reports it as required by Draw Forecast |
| Third-party auto-import (`account_import`) | Soft | Year-to-date withdrawals are unknown; this year shows planned draws only |
| Charitable Giving, QCD (`qcd_giving`) | Soft | The QCD-before-RMD rule is skipped |
| A saved build | Blocking | "Build the plan to see the draw forecast." |
| Member birth dates | Blocking | No forecast |
| Recorded lot sales | Degrades | "Build again to see which lots to sell."; taxable draws use the asset-class rule |
| Lot coverage of at least 10% | Degrades | Taxable draws are shown by asset class |
| Target allocation | Degrades | Sales are split in proportion to holdings |
| Checking & Savings balance | Degrades | The schedule starts from zero cash, so every month with a need draws |

Asset Allocation is a core module and the harvesting switches only control workbook sheets, so none of
them is a dependency. Turning Draw Forecast off releases Reserve Requirements to its own switch, makes
the route answer that the feature is off, and removes the Insights card (section 4.10).

**Limitations.** L1 lot values follow each account's price return (`src/lot_growth.py`, FINANCIAL_METHODS
section 9), so all holdings of an account appreciate alike and later-year lot amounts and gains are estimates. L2 asset classes are assumed to grow together after the first year. L3 the engine
is annual: months are a schedule laid over annual results. L4 the baseline projection only, not a Monte
Carlo band. L5 not advice.

**Known gaps in the code as of 2026-12-03:**
- HSA draws are not matched to dated medical expenses: the plan holds one cumulative expense-bank total.
- A reserve held in a bucket other than cash is still compared with checking cash, so a plan like the sample
  can show a large "Not covered" amount early on.
- Within a year, each trigger assumes the earlier ones of that year were met, so after a "Not covered" month
  cash can show below zero until the next year's first draw.
- In a mid-year retirement the engine counts that year's salary in full; the forecast only starts that
  year's need in the retirement month.

### 5. Outputs and their audiences

Every build produces three artifacts from one projection run, so they cannot
disagree with each other:

| Artifact | Audience | What it contains |
|---|---|---|
| **Excel workbook** (`retirement_plan.xlsx`) | Advisor/QC review; detailed client inspection | ~35+ tabs across four numbered areas — Overview/Projection, Optimization/Strategy, Risk & Stress Tests, Reference/Diagnostics. The canonical, most detailed artifact; every other output is derived from it. There is no PDF output; the Plan Data Summary page has a browser Print / Save PDF button, which is the browser's own print dialog. |
| **Offline HTML dashboard** (`retirement_dashboard.html`) | Lightweight client-facing snapshot, no Excel required | Self-contained single file: KPI masthead, inline charts (net worth, income, spending/tax), holdings-by-account grid. |
| **Results Explorer (JSON model)** | The app's own in-browser report viewer | A renderer-neutral semantic model of the workbook's sections/tables/charts, letting the UI show report content without downloading Excel. |

A build also records a manifest (the report package, kept with the build results) recording each
artifact's presence, size, hash, and version — a QC/integrity record, not a
user-facing document — plus the build's KPI summary (stored with the build
results in the plan file, which the UI reads for quick status).

### 6. Business rules worth calling out

- **Roth-last is enforced, not just preferred.** Even in the comparative
  withdrawal-order tool, drawing from Roth while non-Roth assets remain is
  penalized ten times as heavily as other objective terms.
- **The Social Security "cut" is the default assumption, not a stress
  scenario.** The optimistic "no cut" case is the override, appearing as an
  upside stress scenario.
- **A Roth strategy that jeopardizes essential spending cannot be
  recommended, no matter how much it saves in taxes** — the 95% feasibility
  gate is a hard exclusion from selection (§3), though such strategies
  remain visible in the comparison view, flagged as infeasible.
- **Disabling an optional module removes it from computation entirely**, not
  just from view — a plan with a module off produces byte-identical
  baseline results whether or not that module's inputs are populated.
- **TLH and gain harvesting use the same selection logic in the projection
  engine and in the reporting sheet that describes them**, so the "what
  would be harvested" report and what the plan actually harvests can never
  disagree.
- **Income cash flows are gross; net is reference only.** Every income
  amount the plan holds or projects (earned income, Social Security,
  pensions, annuities, QLACs) is **gross**, before any tax withholding. The
  engine taxes the gross amount itself and reports taxes as their own
  outflow lines, so withholding is never subtracted twice. Each pension or
  annuity stream has two monthly fields:
  - *Monthly Payment (Gross)* (`initial_guaranteed_income_payment`), which
    drives the projection.
  - *Monthly Payment (Net, After Withholding)* (`net_monthly_payment`),
    optional and never fed to the engine. Blank means nothing is withheld
    (net = gross).

  **Withholding = gross − net.** The Pensions and annuities panel shows
  *Gross · Withholding · Net* for each stream and warns when net is above
  gross. Outputs label income as gross: the Cash Flow sheet's income group
  header, the dashboard's cash-flow table and income chart, the HTML
  report's income chart, and the Stress sheet's pension line, which also
  gives the net when a withholding is entered. A **net** amount carries an
  explicit "(net)" label, as *Rental Cash (net)* already does. Example: the
  pension pays $400.00 gross and $280.00 net a month, a $120.00
  withholding. Bank deposits from Monarch or YTD transactions are net, so
  compare them to the net field, not the gross one.

### 7. What the system deliberately does not do

- It is not multi-user or multi-tenant; it manages exactly one active local
  plan at a time (see the companion design spec for how this is enforced at
  the runtime level).
- It does not send plan data off the local machine by default — market
  pricing lookups are the only outbound network calls, and everything else
  (storage, computation, report generation) happens locally.
- Free-form scenario authoring is deliberately kept narrow (compare a
  handful of saved lever bundles) rather than built out as a headline
  feature, because the structured optimizers and stress tests already answer
  "what should I change" and "what if the world turns bad" more directly.

## Part C. API Contracts

Source: `documentation/archive/reference/API_CONTRACTS.md` (archived; merged here 2026-11-28).

Generated: 2026-06-29; edited piecemeal since, last content edit 2026-10-16, checked for stale claims 2026-11-12. Not a full route inventory (see the scope note).

Scope note: this document covers the high-value contracts only. The authoritative list of every registered route is `src/server/route_manifest.py` (served at `/api/contracts`), which `tests/test_api_contracts_and_route_manifest_contract.py` keeps equal to the registered routes.

This document captures the stable local API contracts used by the v10 desktop UI. Routes remain under `/api/...`; schema names are carried in payloads instead of URL prefixes.

### Contract Rules

- All JSON endpoints return `success: true` on normal success unless documented otherwise.
- Write endpoints may return `403` when local runtime permissions disable the operation.
- Build/report contracts are versioned with explicit `schema` fields.
- The plan file (`plan.rpx`, `plan_rows`) is the runtime source of truth for the sectioned plan data; no CSV, JSON or YAML file mirrors it (WP4.5). CSV enters and leaves only through `csv_exchange`: `/api/import/*` and `/api/export/*` (WP9, below). The flat datasets (holdings, liabilities, spending, YTD) are plan-file tables (WP6); their feature endpoints (`/api/holdings`, `/api/spending/*`, `/api/ytd/*`) read and write those tables.
- Existing route names remain stable while newer contracts are added beside them.

### `/api/config/rows`

Purpose: canonical editable Plan Data rows for the guided UI.

Methods:
- `GET`: returns the active plan's rows (`plan_rows`, WP4.3).
- `POST`: writes row-value updates by `row_index` in one transaction.

GET response fields:
- `success`: boolean.
- `version`: app version string.
- `active_backend`: backend label, normally `SQLITE`.
- `rows`: row objects in plan display order with `row_index`, `section`, `subsection`, `label`, `value`, `units`, `notes`, `schema`, `choice_options` and `group`. `row_index` is the plan row's id: stable while the row exists, never reused.
- `revision`: the plan's content revision (`PlanStore.revision()`).

POST request:

```json
{
  "updates": [
    {"row_index": 12, "value": "2028"}
  ]
}
```

POST response:
- `success`: boolean.
- `updated`: count of written rows.
- `skipped`: skipped update records with reasons (an unknown or stale `row_index`).
- `revision`: the plan's revision after the save.

Validation:
- Invalid `updates` shape returns `400`.
- Plan Data validation failures return `422` with `errors`; no update is written.

GET also carries the Plan Features tier data (WP5.1):
- `plan_profile`: `{tier, tier_stored, customized, label, differing}` from `module_catalog.plan_profile` (no tier row reads as `expert` with `tier_stored: false`; `differing` lists the switch keys whose stored state differs from the tier's preset; `label` is e.g. `Advanced (customized)`).
- `tier_presets`: `{default, switchable, tiers: [{key, label, description, features}]}`, smallest tier first; `features` are the switch keys the tier turns on (cumulative).

### `/api/plan/tier`

Purpose: pick the plan's tier (WP5.1). Schema `plan_tier_v1`.

POST request: `{"tier": "standard", "preview": true}`. `tier` is one of `simple`, `standard`, `advanced`, `expert`; `preview` (default false) makes it a dry run that writes nothing (needs only `read_config`).

Response (both modes): `success`, `preview`, `tier`, `label`, `turn_on` (`[{key, name}]`), `turn_off` (`[{key, name, entered_rows, engine_participation}]`; `entered_rows` is null when the catalog declares no data section for the feature), `engine_ignored` (`[{key, name}]`, the engine-participating features turning off), `unchanged`. A preview adds `current` (the plan profile now); an apply adds `profile` (after) and `revision`. Applying writes `Plan Settings / Profile / plan_tier` and every switch that differs from the preset in one edit transaction; entered data is kept. Audit event `plan_tier_applied`.

Validation: an unknown tier or a non-boolean `preview` returns `400`; nothing is written.

### `/api/plan/feature`

Purpose: override one feature switch (`module_catalog.set_feature`), e.g. a page switch that has no row yet. Schema `plan_feature_v1`.

POST request: `{"key": "planning_workbench", "on": false}`. Response: `success`, `key`, `on`, `profile` (after), `revision`. An unknown key, a feature with no switch of its own, or a non-boolean `on` returns `400`. Audit event `plan_feature_set`.

### `/api/plan/interview`

Purpose: the plan interview (WP5.3). `GET` returns `{success, questions: [{id, text, kind, options?}]}` (`kind` is `choice` for the first question, `yes_no` for the rest). Schemas `plan_interview_questions_v1`, `plan_interview_v1`.

POST request: `{"answers": {"detail": "standard", "heloc": true}, "apply": false}`. `detail` (a tier key) is required; the yes/no answers are optional booleans. Response: `success`, `applied`, `tier`, `label`, `extra_on` (switch keys the answers turn on beyond the tier preset, so a non-empty list makes the plan customized), `reasons` (`[{key, name, question}]`), `change` (the same shape as `/api/plan/tier`), and when applied `profile` and `revision`. Applying writes the tier preset and the extras in one edit transaction; entered data is kept. A missing or unknown answer, or a non-boolean `apply`, returns `400`. Audit event `plan_interview_applied`.

`GET /api/config/rows` also carries `feature_suggestions`: `[{key, name, entered_rows, text}]`, the off features that hold entered data (`text` reads "Turn on HELOC? You have 3 rows entered for it."), and each row carries `min_tier` (WP5.2; empty for rows the field catalog does not list).

### `/api/rental/*`

Purpose: the Rental Properties page (WP12.6), reading and writing the typed rental tables through `store.rental`. Schemas `rental_properties_v1`, `rental_property_save_v1`.

- `GET /api/rental/properties?year=&magi=`: `success`, `enabled` (the feature switch), `count`, `max_properties`, `properties` (stored rows, the `parse_rental_properties` input shape with `improvements` and `overrides` lists), `table` (per property: `name`, `kind`, `value`, `annual_rent`, `operating_expenses`, `net_yield`, `sale_year`), `warnings` (`[{id, kind, level, title, text, property, action}]`: `double_count`, `passive_limit`, `section_121`), `summary` (`year`, `net_cash_flow`, `taxable_rental_income`, `suspended_loss`, `equity`; null when unavailable), `estimate` (`available`, `label`, `magi`, `years`, `notes`, `error`), `home` (the plan's home for Convert my home) and `field_tiers` (`min_tier` per field, `property`/`improvement`/`override`). The summary is an estimate from the stored properties with the projection's rental stage, not the last build; `magi` is the assumed other income for the passive-loss limit (default 0) and `year` defaults to the first projection year. It works while the feature is off (data kept, the page previews it).
- `GET /api/rental/property?name=`: `{success, property}`; `404` for an unknown name. `GET /api/rental/home`: `{success, home}`.
- `POST /api/rental/property`: `{property, original_name?}` adds the property or replaces the one named `original_name` (default: its own name) keeping its place. Unknown keys are dropped; the whole set is checked with `parse_rental_properties` (the build's check) and a bad property is refused with `400` and the parser's message. Audit event `rental_property_saved`.
- `POST /api/rental/property/duplicate` and `/delete`: `{name}`. A converted home cannot be duplicated (the plan has one home). Audit events `rental_property_duplicated`, `rental_property_deleted`.
- `POST /api/rental/improvements` `{name, improvements}` and `POST /api/rental/overrides` `{name, overrides}`: replace one property's capital improvements or per-year rent and expense overrides (same validation).

`GET /api/config/rows` also carries `rental_property_count` (WP12.6): the nav keeps the page, in its off state, while the feature is off but properties are stored.

### Removed in WP4.5 (the CSV bridge)

- `POST /api/config/sync` and the `sync` request flag / response key of the save endpoints: there is nothing to sync, the plan rows are the only store (the `config_sync_v1` contract is gone).
- `GET/POST /api/csv` (the sectioned plan anchor as CSV text) and the plan kind of `/api/admin/csv-file/<kind>/<file>` (the system kind stays). 
- `GET /api/config/backends` no longer reports `csv_path`, `json_path` or `yaml_path`; it reports `plan_path`.
- `/api/plan/save-as`, `/api/plan/load-file`, `/api/plan/exit-snapshot`, `/api/plan/snapshot/*`, the demo routes and Start New Plan work on the plan file (`plan.rpx`). A `.rpx` that is not a plan file (for example an older Save As of the legacy database) is refused by Load with a validation error and the active plan is untouched.

### Removed: `/api/plan-data/*` and `src/server/plan_data_files.py`

- `GET /api/plan-data/files`, `GET/POST /api/plan-data/<file>` are gone, with the file allowlists in `src/server/plan_data_files.py`. A dataset is addressed by `plan_datasets.DATASET_BY_FILE`; CSV import and export use the routes below.
- `POST /api/plan-data/blank` (Start New Plan) is now `POST /api/plan/blank` (body `{ytd_blend_enabled?}`; same behavior: backs up the plan file, blanks the household rows and the holdings, liabilities and HSA schedule tables).

### CSV import and export (WP9, `src/server/import_export_routes.py`)

- `POST /api/import/preview` (`read_config`): what an import would change; nothing is written.
- `POST /api/import/commit` (`write_config`, needs CSV writes enabled, else `403`): the same import in one transaction.
  - Body: `{"dataset": "<name>", "csv_text": "..."}` for one dataset; `{"files": {name: text}}` for a browser folder; `{"dataset": "plan-set", "zip_base64": "..."}` or a raw `application/zip` body for a plan-set zip.
  - `422` with `issues` when the import is rejected; `404` for an unknown dataset; `400` for a malformed body.
- `GET /api/export/<dataset>`: one dataset as CSV text (`404` for an unknown or import-only dataset).
- `GET /api/export/plan-set`: the whole plan set as a zip (`?format=files` returns `{files: {name: csv text}}` for a browser folder export).

### `/api/spending/model`

Purpose: canonical spending model read contract for category hierarchy, budgets, actuals, mapping state, and dashboard summaries.

Method:
- `GET`.

Query:
- `year`: optional integer year filter.

Response:
- Spending model object from `src.spending_tracker.spending_model`.
- Expected top-level fields include success/status fields, taxonomy/category structures, budget data, YTD actual summaries, mapping state, and recommendation/context fields as available.

Compatibility:
- Category, alias, mapping, and budget write routes remain separate. This endpoint is the read model used by the Spending pages.

### `/api/ytd/transactions`

Purpose: canonical transaction editing surface for current-year income/expense actuals.

Methods:
- `POST`: append one normalized transaction.
- `DELETE`: clear all transactions while preserving account setup.
- `PUT /api/ytd/transactions/<index>`: update one transaction.
- `DELETE /api/ytd/transactions/<index>`: delete one transaction.
- `PUT /api/ytd/transactions/bulk`: replace transaction list.
- `POST /api/ytd/transactions/upload`: import CSV text using `replace`, `add`, or dedupe-style modes.
- `GET /api/ytd/transactions/template`: returns CSV template text.

Transaction write response fields:
- `success`: boolean.
- `total`: transaction count when applicable.
- `index`: updated/deleted index when applicable.
- `summary`: recalculated YTD summary.

Side effects:
- Normalizes transaction rows.
- Ensures account setup rows for transaction accounts.
- Writes the plan file's `ytd_*` tables (no CSV file and no client-file mirror).
- A replace upload keeps the rows written from broker files (next section), and those rows do not move the
  incremental window.

### `/api/ytd/broker-writeback`

Purpose: the dividends, interest and capital-gain distributions of imported broker files, written into the YTD actuals
(`src/ytd_broker_writeback.py`). An Investment-role account's Monarch income rows are left out of `ytd_transactions`
because the broker files are their record, so without this the YTD investment income missed them.

What writes: only income rows of an applied broker import (`broker_activity`), only into the YTD account whose Role is
Investment and whose Mapped Investment Account is the import's plan account. Trades are not copied: buys and
reinvestments already reach YTD growth through the holdings lots, and a sale reaches the realized gains only when it is
confirmed in the sales queue. Each written row has `Monarch Id` `broker:<row key>` and the tag `broker file`.

When: after every broker import commit and revert, and after an account setup save (best-effort; a failure never fails
those writes, and the status reports the rows as out of date). The rows are derived, so a sync replaces them all.

Method:
- `POST {"enabled": false}` removes every written row and stops the writeback; `{"enabled": true}` turns it back on and
  writes them; `{}` brings them up to date.

Response: `success`, `result` (`enabled`, `rows`, `added`, `removed`, `income_by_year`, `unmapped`) and `summary`.
`GET /api/ytd/status` reports the same under `summary.broker_writeback` (with `up_to_date` and `pending_rows`), and the
YTD page shows it above the metric cards with Remove, Add and Update buttons.

### `/api/ytd/transactions/preview`

Purpose: side-effect-free transaction import preview.

Method:
- `POST`.

Schema:
- `import_preview_v1`.

Response:
- `success`: boolean.
- `schema`: `import_preview_v1`.
- `row_count`.
- `warnings`.
- `will_write`: false for preview responses; callers must confirm and then use the write route.
- Duplicate and unmapped-category diagnostics when available.

### `/api/holdings`

Purpose: CSV-text adapter over the active plan's holdings table (`holdings_lots`) for lot-level investment holdings.

Methods:
- `GET`: returns `text/csv`.
- `POST`: accepts raw CSV request body (`403` unless CSV writes are enabled).

GET behavior:
- Renders the active plan's holdings table as CSV text.
- Returns a header-only holdings CSV when the table is empty.

POST response:
- `success`: boolean.
- `path`: always empty (kept for compatibility; no file is written).

Side effects:
- Replaces the active plan's holdings table in one transaction (audit event `holdings_saved`).
- Writes no CSV file and no client-file row.

### `/api/holdings/preview`

Purpose: side-effect-free holdings CSV replacement preview.

Method:
- `POST`.

Schema:
- `import_preview_v1`.

Response:
- `success`: boolean.
- `schema`: `import_preview_v1`.
- `row_count`.
- `warnings`.
- `will_write`: false for preview responses; callers must confirm and then use the holdings write route.

### `/api/build/preflight`

Purpose: side-effect-free readiness/freshness contract before build.

Method:
- `GET`.

Response schema:
- `schema`: `build_preflight_v1`.
- `source`: `sqlite_snapshot`.
- `current`: whether essential outputs exist and are not older than saved plan data.
- `readiness`: `current`, `ready`, `warning`, or `blocked`.
- `blockers`, `warnings`, `recommendations`.
- `missing_required`, `missing_required_count`.
- `schema_errors`, `schema_error_count`.
- `row_count`.
- `db`: plan file metadata.
- `artifacts`: workbook/dashboard/results/summary/snapshot/pricing metadata.
- `summary`: the build's KPI summary (`build_results` row) when available.
- `snapshot`: parsed `build_snapshot_v1` when available.
- `snapshot_schema`.
- `output_fingerprints`.
- `pricing_status`: `ok`, `warning`, `fallback`, or `unknown`.
- `pricing_mode`: configured pricing mode from diagnostics when available.

### Pricing Snapshot Freeze Contracts

Purpose: freeze the latest saved market-price snapshots so advisor report builds remain reproducible after market prices change.

Routes:
- `POST /api/prices/freeze`
- `POST /api/prices/unfreeze`
- `POST /api/prices/refresh`
- `GET /api/prices/snapshots`

Freeze response schema:
- `schema`: `pricing_snapshot_freeze_v1`.
- `success`: boolean.
- `active`: boolean.
- `workspace_id`.
- `frozen_at`.
- `source`.
- `symbol_count`.
- `symbols`: per-symbol frozen price records.

Build behavior:
- Active freeze data is applied as `FROZEN` market-pricing mode.
- Frozen symbols are reported as `frozen_snapshot`.
- Frozen pricing does not call live providers during the build.

### `/api/build/start`

Purpose: asynchronous build orchestration with in-memory progress telemetry.

Method:
- `POST`.

Request:

```json
{
  "queue": false,
  "ui_saved_working_copy": true,
  "build_input_source": "sqlite_snapshot"
}
```

Initial response:
- `success`: boolean.
- `job_id`: in-memory job id.
- `status`: job status.
- `phase`, `detail`, `progress`.

Follow-up routes:
- `GET /api/build/progress/<job_id>` returns the current job snapshot.
- `GET /api/build/events/<job_id>` streams server-sent events.
- `GET /api/build/events/<job_id>/snapshot` returns accumulated events.

Compatibility:
- `POST /api/build` remains the synchronous fallback and rejects direct CSV plan payloads.

### `/api/detailed-results`

Purpose: canonical in-app detailed report reader.

Method:
- `GET`.

Query modes:
- `?index=1`: return workbook/results index.
- `?sheet=<name>`: return one sheet/page.
- No query: return complete detailed-results payload.

Response:
- `success`: boolean.
- `schema`: `results_model_v10` when served from the semantic Results Explorer sidecar; Excel fallback payloads include compatible sheet/category structures.
- `categories`: grouped page/sheet metadata.
- `sheets` or `sheet`: detailed data, charts, sections, rows, and cells depending on query mode.

Failure:
- Returns `404` when report artifacts are missing.
- Returns `500` with `success: false` and `error` when parsing fails.

### `/api/report-package`

Purpose: canonical advisor report package manifest.

Method:
- `GET`.

Schema:
- `report_package_v1`.

Response:
- `success`: boolean indicating whether required package artifacts exist.
- `schema`: `report_package_v1`.
- `build_id`: build identifier shared with the build's `build_results` row (summary and snapshot parts) when available.
- `contracts`: component schema names, including `results_model_v10` and `build_snapshot_v1`.
- `artifacts`: workbook, dashboard, Results Explorer model, summary, snapshot, and pricing artifact metadata with hashes when files exist.
- `components`: concise component summaries for the semantic results model and build snapshot.
- `summary`: copied KPI summary from the build's `build_results` row.

Failure:
- Returns `404` when `report_package.json` is missing or not a valid `report_package_v1` file.

Build behavior:
- Successful builds store the report package in the build's `build_results` row, after the Results Explorer model, KPI summary, and build snapshot are produced.
- The package treats Excel/HTML as renderers of the advisor report bundle, while `results_model_v10` remains the canonical semantic report model.

### `/api/plan/backups`

Purpose: opt-in local backup scheduler status.

Method:
- `GET`.

Schema:
- `local_backup_scheduler_v1`.

Response:
- `success`: boolean.
- `schema`: `local_backup_scheduler_v1`.
- `policy`: enabled/cadence/retention settings.
- `backup_count`, `latest_backup`, `due`, and `due_reason`.
- `backup_dir` and `source_db` (the active plan file, the file every backup copies).

Related routes:
- `POST /api/plan/backups/config`: update policy settings.
- `POST /api/plan/backups/run`: run a manual or opportunistic backup.

Guardrails:
- Backups are opt-in unless `force: true` is provided for manual backup.
- Retention pruning is capped by policy.
- Backup files are `.rpx` SQLite copies; their manifests are rows of `app.db` (`backup_manifest`), not files.

### `/api/plan/monarch-autoupdate`

Purpose: opt-in daily Monarch Extractor transaction auto-import status (ticket 305).

Method:
- `GET`.

Schema:
- `monarch_autoupdate_v1`.

Response:
- `success` (implied by HTTP 200), `schema`: `monarch_autoupdate_v1`.
- `policy`: `enabled`, `source_dir`, `field_map_path`.
- `status`: the most recent run's `monarch_autoupdate_status_v1` payload (`last_run_at`, `success`, `files_consumed`, `rows_added`, `rows_updated`, `rows_skipped`, `errors`), or `null` if it has never run.

Related routes:
- `POST /api/plan/monarch-autoupdate/config`: update the policy; also best-effort registers/unregisters the OS-level Windows Task Scheduler entry (`task_registration` in the response — `{attempted, success, error}`; a failure here does not undo the saved policy).
- `POST /api/plan/monarch-autoupdate/run`: run the import now (`force: true` by default, bypassing the enabled check). Response includes `mark_delivered_errors` (see below). With a demo plan or a saved case active it writes nothing and answers HTTP 400 `{success: false, skipped: true, skip_reason: "not_user_plan", error}` (see Guardrails).

Guardrails:
- Import is opt-in; the actual 4am trigger is an OS-level Task Scheduler entry, not an in-process timer (the app has no always-on background process).
- Upserts by a stored Monarch id (`upsert_transactions_by_monarch_id` in `src/ytd_tracking.py`): replaces a changed transaction, adds a new one, no-ops an unchanged one. A row with no Monarch id falls back to the pre-existing hash-based dedup.
- The headless job (`tools/monarch_autoimport.py` / `src/monarch_autoimport_job.py`) guards against OneDrive placeholder/truncated source files before reading, and writes the plan file's `ytd_*` tables directly, since it runs with no Flask request context.
- The job writes into the active plan only when that plan is registered as kind `user`, or is one the registry does not know (a bare workspace, a `RETIREMENT_SYSTEM_PLAN_DB` override). With a demo plan or a saved case active (`skip_reason: "not_user_plan"`) it writes no transactions and no balances, records the reason in the status `errors` and in the balances status, exits 1 from the CLI so Task Scheduler shows it, and acknowledges no run, so the extractor keeps the events pending for the next run on the user's own plan.
- Reads only `new_transactions.csv` and `changed_transactions.csv` from the Monarch Extractor's output folder (never `transactions.csv`, its full history, or `duplicates_removed.csv`) — confirmed 2026-09-02 against the real `Monarch Extractor/monarch_extract.py`. Those two files hold every still-pending event across every past extractor run, each tagged with a `run_id`; after a successful upsert, the job runs `python monarch_extract.py --mark-delivered <run_id>` (via the extractor's own `.venv`, since it imports Playwright unconditionally) for every distinct `run_id` it just imported, so that run's rows stop reappearing. This is best-effort: a failure is reported in `mark_delivered_errors` but does not fail the (already-committed) import — an unmarked run just means the same, already-upserted rows harmlessly reappear next cycle. The extractor keeps one outbox row per Monarch id and transaction state: a change that returns a transaction to a state it was in before makes that row pending again under the run that saw it (so the file carries the row with the new `run_id`, in the order the changes happened), while a transaction seen for the first time never replays a row that was already delivered.

### `/api/plan/exit-snapshot`

Purpose: local database restore point on app exit.

Method:
- `POST`.

Response:
- `success`: boolean.
- `app_snapshot`: created `app.db` copy name when `app.db` exists.
- `plan_snapshot`: created plan-file name when the plan file exists.
- `message`: informational message when no database exists.

Side effects:
- Runs SQLite WAL checkpoint when possible.
- Copies `local_state/app.db` to `app.db.version_<YYYYMMDD_HHMMSS>` and the plan file to `plan.rpx.version_<YYYYMMDD_HHMMSS>` (`plan_snapshot` in the response). The legacy database is not copied.
- Keeps the latest 10 of each.

### `/api/plan/snapshot/compare`

Purpose: compare the active plan file to the plan-file copy captured in a build snapshot (`plan_database_snapshot.rpx`).

- `GET`: compares against the latest build snapshot stored in the plan file.
- `POST`: accepts optional `build_id` to compare a specific build snapshot (default: the latest build in the plan file).

Response:
- `success`: boolean.
- `schema`: `plan_snapshot_compare_v1`.
- `snapshot_schema`: source build snapshot schema.
- `snapshot_build_id`: the `build_results` row (`build_id`) the snapshot came from.
- `snapshot_database`.
- `current_database`.
- `database_matches`: whether the current database hash equals the snapshot database hash.
- `hashes_available`: whether both hashes were available.
- `build_id`.

Failure:
- Returns `404` when the build snapshot is missing or invalid.

### `/api/plan/snapshot/restore`

Purpose: restore the active plan file from the plan-file copy captured in a build snapshot (validated as a plan file first).

Method:
- `POST`.

Request:
- `build_id`: optional; the build whose snapshot to restore (default: the latest build in the plan file).
- `backup_suffix`: optional deterministic suffix for the pre-restore backup name.

Response:
- `success`: boolean.
- `schema`: `plan_snapshot_restore_v1`.
- `restored_from`: the `build_id` of the snapshot the restore used.
- `restored_database`: snapshot-side SQLite database copy.
- `active_database`: replaced active plan file path.
- `backup_database`: pre-restore backup path (`plan.rpx.before_snapshot_restore_<ts>`) written before replacement.
- `sha256`: restored database hash.

Guardrails:
- Validates the snapshot database hash before replacement.
- Writes a backup of the current active database before copying the snapshot database into place.
- Returns `400` if the snapshot or its database copy is missing or invalid.

### Related Snapshot Contract

Successful builds also store the snapshot in the build's `build_results` row (`snapshot_json`); the plan-file copy is `plan_database_snapshot.rpx`, beside the outputs.

Schema:
- `build_snapshot_v1`.

Stable fields:
- `version`, `build_id`, `generated_at`, `source`.
- `input_fingerprint`.
- `system_config`.
- `pricing_diagnostics`.
- `artifacts`.
- `summary`.
- `environment`.

Snapshot compare and restore helpers use the build snapshot database copy.

Schemas:
- `plan_snapshot_compare_v1`.
- `plan_snapshot_restore_v1`.

Stable restore response fields:
- `success`: boolean.
- `schema`: `plan_snapshot_restore_v1`.
- `restored_database`: snapshot-side SQLite database copy.
- `active_database`: replaced active plan file path.
- `backup_database`: pre-restore backup path written before replacement.
- `restored_from`: build snapshot used for restore.
- `sha256`: restored database hash.

Guardrails:
- Restore validates the snapshot-side SQLite database hash before replacement.
- Restore writes a backup of the current database before copying the snapshot database into place.
- UI callers should reload Plan Data and rebuild outputs after a restore.

### `/api/plan/engine-assumptions`

Purpose: Advanced Maintenance System Configuration batch-edit support.

Methods:
- `GET`: returns the system configuration rows (runtime settings from `app.db`, then the engine knobs from the active plan) and their raw CSV text for the editor.
- `POST`: writes confirmed row updates or replacement CSV content (`csv_content`). Runtime rows are saved to `app.db` settings; engine rows are saved to the active plan.

Schemas:
- `system_config_rows_v1`.
- `system_config_rows_update_v1`.

Guardrails:
- The user UI previews broad edits before posting.
- Batch tools require an explicit field filter before previewing broad System Configuration changes.
- Writes take effect after confirmation (audit event `admin_system_config_saved`). No `system_config.csv` file exists; the rows are not written to any file.

### `planning_case_v1` Browser-Local Contract

`planning_case_v1` is stored in browser local storage under `retirement.planning_case_v1` and is intentionally not a server-side saved-plan mutation.

```json
{
  "schema": "planning_case_v1",
  "case_id": "case_example",
  "name": "Retire later bridge",
  "base_snapshot_id": "latest_saved_baseline",
  "source": "strategy|scenario|stress|manual",
  "overrides": [
    {
      "sourceStep": "scenarios",
      "sourceTitle": "Scenario Change Sets",
      "field": "retirement_year",
      "before": "2027",
      "after": "2029",
      "rationale": "Test bridge years before adopting the assumption."
    }
  ],
  "run_type": "quick_compare|full_build|stress_suite",
  "result_summary": {
    "success_probability": 0.86,
    "lcv": 3100000,
    "eltr": 0.18,
    "roth_conversion_total": 180000
  },
  "created_at": "2026-06-26T00:00:00Z"
}
```

Guardrail: a planning case may be adopted only by opening source pages, editing inputs, saving, and rebuilding. The contract itself never writes Plan Data.

### Report Artifact and Build History Service Contracts

The report-output routes remain URL-compatible, but route handlers now delegate path resolution and history persistence to `src/server_services/report_service.py`.

#### `/api/history`

Methods:
- `GET`: returns the local build-history array stored in `app.db` (`run_history`, one scope per output folder); returns an empty array if no history exists or the store cannot be read.
- `POST`: appends the request JSON body as one history entry, retention-trims to the latest 50 entries, and returns `{ success, count }`.

#### Reproducibility flag (item #330)

Each Build History entry's `provenance.module_set` records the switchable modules that were on
(`module_status[k].enabled`) when the entry was made (`buildHistoryProvenance`,
`frontend/js/dashboard_decomp_kpi_history.js`). On render, `moduleSetDrift` compares it with the
current `module_status`; when the sets differ the entry shows an **Unreproducible** badge and a note
naming the features turned on or off since, and the revert confirmation says that reverting restores
field values only, not features. Entries saved before the module set was recorded carry no flag (their
set is unknown, not different).

#### `/api/xlsx`

Method:
- `GET`.

Behavior:
- There is no `/api/pdf` route; the PDF report route was removed and only the workbook download exists.
- Resolves the requested artifact from the active workspace output directory.
- Falls back to the package `output/` directory for non-local workspace portability.
- Returns a file download when present or `404` with a build-first message when missing.

#### `/files/<path:filename>`

Method:
- `GET`.

Behavior:
- Serves only files below the active local output directory.
- Rejects path traversal with `403`.
- Returns `404` for missing files.

Ownership:
- HTTP permissions, response streaming, and audit events remain in `workbook_routes.py`.
- Artifact selection, history read/write, and path safety checks live in `report_service.py`.

### Strategy/Asset Service Contracts

The strategy/assets routes remain URL-compatible, but route handlers now delegate request-independent validation and Plan Data row manipulation to `src/server_services/strategy_asset_service.py`.

The service-owned routes are the `strategy_assets` domain in `documentation/reference/API_ROUTES.md`
(generated). One contract worth stating: `/api/capital-market/assumptions`, `/api/capital-market/correlations`
and `/api/capital-market/real-loss-curves` take plan override rows (body `{"rows": [...]}`, validated) and answer
`400` without rows or with invalid rows (`errors`) and `410` for a CSV body.

Ownership:
- HTTP permissions, request extraction, and JSON serialization remain in `strategy_asset_routes.py` (`/api/housing/seed` in `housing_routes.py`); CSV-write gating is each route's `writes=` declaration (§3.3).
- Row normalization, validation, seed row definitions, override-row validation and storage, and audit payload composition live in `strategy_asset_service.py`.

Representative typed contracts are also exposed by `/api/contracts` using the `large_discretionary_expenses_v1`, `forced_roth_conversions_v1`, `liquidity_buffers_v1`, `insurance_policy_add_v1`, and `insurance_policy_delete_v1` schemas.

### `/api/draw-forecast`

Purpose: the Portfolio Draw Forecast (Part B section 4.20). Route in `src/server/draw_forecast_routes.py`;
logic in `src/draw_forecast_payload.py` (re-exported by `src/server_services/draw_forecast_service.py`) and
`src/draw_forecast.py`.

Method:
- `GET`, read-only, allowed in remote mode; needs the `view_dashboard` permission.

Query (both optional; they override the saved settings for this request and are not saved):
- `window_months`: whole number, 6 to 36.
- `cover_months`: whole number, 1 to 12.
- A value that is not a whole number in range answers `400` `{success: false, error}`.

Switch off: `{success: true, enabled: false, module: "draw_forecast", enable_path, message}`.

No saved build: `{success: true, enabled: true, schema: "draw_forecast_v1", readiness, months: [], years: [],
notices: [], limitations: []}`, where `readiness.missing` names `build`.

Response (`schema: draw_forecast_v1`):
- `success`, `enabled`, `as_of`, `snapshot {created_at, first_year}`,
  `settings {window_months, cover_months, floor}`.
- `readiness {ready, missing: [{key, message}], degraded: [{key, message}]}`. Keys: `build`, `birth_dates`
  (blocking); `lot_events`, `holdings_lots`, `targets`, `cash`, `account_import`, `qcd_giving` (degrading).
  When `ready` is false, `months` and `years` are empty.
- `months[]`: `{month: "YYYY-MM", cash_start, need, draws[], cash_end}`. A draw has `account` (display name),
  `account_id`, `type` (`taxable`, `trust`, `pretax`, `roth`, `hsa`), `month`, `amount`, `rule`, `reason`,
  `trigger`, `trigger_reason`, `flags[]` and `assets[]`.
- `assets[]` from recorded lots: `{symbol, purchase_date, amount, est_gain, long_term, est_shares,
  fraction_of_lot, reason, flag?}` (`est_shares` is null after the first year). Otherwise
  `{asset_class, amount, symbol?}` (`symbol` in the first year only).
- `years[]`: `{year, by_account, by_account_id, by_asset_class, realized_gain, estimate, other[]}`.
  `by_asset_class` covers pre-tax, Roth and HSA accounts; `other` holds items that are not draws (a Roth
  conversion transfer).
- `current_year {planned, withdrawn_ytd, remaining}` by account name; the last two are null with no
  year-to-date figure.
- `notices[]` (text) and `limitations[]` (codes `L1` to `L5`) and `limitation_text` (code to wording, the one source for the page and the workbook sheet; L1 reads "gains are understated" when the plan row `lot_growth` is `flat`).

### `/api/reconcile`

Account reconciliation: the app's account numbers against Monarch's daily balances (imported into the plan file's `monarch_balances` table by the 04:00 job). Logic lives in `src/reconcile.py`; the routes are thin.

- `GET /api/reconcile?as_of=YYYY-MM-DD&tolerance=1`: comparison rows as of a Monarch date (default the latest). Response `{success, has_balances, as_of, latest, tolerance, dates, rows, unmatched, ignored, import, last_ok_import, app_targets}`. Each row has `id` (`setup:<account>`, `plan:home`, `plan:mortgage`), `label`, `group`, `app_value`, `monarch_value` (liabilities sign-flipped to the app's positive convention), `difference`, `status` (`match`, `differs`, `report_only`, `not_in_monarch`), `updatable`, `write` (what an update would change: `{kind, ref, field, old, new}`), `report_reason` and the matched `monarch_accounts`. `unmatched` lists Monarch accounts with no app match. `400` for a bad `as_of` or `tolerance`.
- `POST /api/reconcile/map`: body `{account_key, target}`; `target` is a row id, `ignore`, or empty to clear. Saves how a Monarch account matches an app number (several may map to one; their balances are summed). `400` for an unknown account or target.
- `POST /api/reconcile/preview`: body `{items: [{id}], as_of?}`. Returns `{changes, rejected}` (old to new for each row that would change) and writes nothing.
- `POST /api/reconcile/apply`: same body; each item may carry `expected_new` (the preview's number), and an item whose current number differs is rejected as stale. Returns `{applied: [{change_id, ...}], rejected}`; every change is logged. Investment accounts and income-stream annuities are report only and always rejected.
- `POST /api/reconcile/undo`: body `{change_id}`. Restores the old value only while the app still holds the number that change wrote; `400` otherwise or if already undone.
- `POST /api/reconcile/policy`: body `{account_key, policy}`; `policy` is `ask`, `auto` (copy Monarch's number at import, guarded), `app` (the app is the source, report only) or `ignore`. `400` for an unknown policy or an account with no saved match. Rows now also carry `policy` and `auto_hold` (why an `auto` change is waiting for you), and the response lists `closed_accounts` (closed and empty, nothing to decide) and `parked_accounts` (matched to something the page cannot update yet, policy app or ignore); a closed account that still holds money is in `unmatched` with status `closed_with_balance`.
- `POST /api/reconcile/undo-auto`: undoes every automatic change not yet undone; returns `{undone, skipped}` (a value edited since is skipped).
- `POST /api/reconcile/seed`: body `{csv_text}` (the Monarch-to-app mapping CSV). Saves matches and policies; returns `{seed: {saved, pending, ignored, not_in_monarch, skipped, kept}}`; a Monarch account that already has a saved match is left as it is (`kept`).
- `GET /api/reconcile/log`: `{log: [...]}`, newest first, each with `old_value`, `new_value`, `monarch_date` and `undone_at`.

Writes need the `write_config` permission; reads need `view_dashboard`.
