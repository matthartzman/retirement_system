# Operations runbook

Last verified: 2026-12-17
Audience: the owner and operator of this install (the person who runs the apps, the server and the yearly
upkeep). Household users start with the root `README.md`; maintainers and assistants with the contributor guide.

This one runbook holds every owner and operator procedure. Its sections were merged without rewriting from the
runbooks that used to live apart (system review 2026-11-28, W1-02); each section names its source, now kept in
`documentation/archive/` for history. Commands are carried verbatim. When a command and the code disagree, the
code wins: fix this file in the same change.

Never put a password, key, token or full account number in a command line, a ticket, a chat or this file.

## Contents

1. Annual maintenance (calendar upkeep of tax tables and reference data)
2. Financial Insights remote access (Tailscale Funnel, people, phone test)
3. Multi-user server operations (install, daily operation, accounts, backups, upgrades, incidents)
4. Security owner checks (verification steps that need the server host)
5. Legacy database file (removing it; the converter was removed on 2026-11-30)
6. Golden-master recovery (when the frozen-fixture pins fail)
7. Monarch manual run (refresh transactions and balances by hand)
8. Entry points (every launcher and operator command, in one table)
9. Backup and restore drill (what is verified, how to restore from each backup, known gaps)
10. Release signing and verification (checksums, attestations, the optional code-signing certificate)

## 1. Annual maintenance

Source: `documentation/archive/reference/ANNUAL_MAINTENANCE_RUNBOOK.md` (archived; merged here 2026-11-28).

Checklist for keeping this retirement planning system accurate as calendar
years pass. Written for whoever is maintaining this system years from now,
who may not have this session's context.

### Why this exists

Retirement projections depend on IRS/CMS/SSA constants that change every
year, and on a household's own YTD tracking that needs a fresh starting
point every January. Nothing in the system enforces these updates
automatically — the app can only *detect and flag* staleness (see
"How the system tells you" below); a person still has to act on the flag.
This document is the actual step list for that person.

### New-year checklist (household-level, ~30 minutes, do in the first week of January)

The **Year-End Transition** page (Track & Reconcile) lists these steps in order, shows which are done, and links to each screen; the list below is the same checklist in prose.

1. Open the app. If reference constants are overdue for review, a banner on
   the Plan Status page lists them (see below) — resolve any household-level
   items now.
2. Go to **Actual Spending (This Year)** → **Accounts & Sources**. If any
   growth-tracked account shows a "Start `{year}` tracking" prompt, click it.
   This copies each account's current value into "Prior Year End Balance" and
   dates it 12/31 of the prior year, so YTD growth tracking and the
   current-year Net Worth/Cash Flow blend start clean for the new year. It also
   replaces each Investment account's "Prior Year End Cash" with the cash its
   holdings hold now (blank when it holds none): the Insights Snapshot uses that
   figure as year-to-date Cash Start, so check it against the 12/31 statement.
3. Update any personal numbers that changed at the new year: new salary, new
   401(k)/HSA contribution elections, new Social Security benefit letter
   figures, new pension COLA.
4. **Close last year's cash reconciliation.** Import the final broker files, then
   on the Sales Ledger page open **Cash in investment accounts** and, for the year
   that just ended, resolve any unmatched rows and click **Close `{year}`**. The close
   freezes the year's reported withdrawals and the plan's figure from a saved run
   that projected that year (build a report in December so one exists). It feeds no
   tax number; a late broker file later shows "Changed since close", and **Reopen**
   lets you close again. Nothing closes a year automatically.
5. **Illinois pass-through entity (PTE) election.** The election is annual and is
   made on the timely entity return (April 15). Decide it each January with the
   CPA: the plan assumes it is not elected for 2026 or 2027 (register rows A8 and
   L23), so a changed decision means changing the plan and re-recording the
   decision there.
6. **Business-income deduction (QBI) review.** If the household has self-employment
   income, confirm `qbi_sstb` (Cashflow > Self-Employment) is set correctly: TRUE
   when the business is a specified service trade or business. The register
   (row A1) records the CPA's answer that it is one, but the field defaults to
   FALSE and must be set in the plan itself (see `FINANCIAL_METHODS.md` part 5,
   notice N8). Also review
   `qbi_ubia` and the QBI thresholds after the new Revenue Procedure.

### Tax-year checklist (maintainer-level, ~30-60 minutes, do in mid-to-late January after the IRS Revenue Procedure for the new year is published)

**The one rule.** `reference_src/tax_law_v10.json` (built into the shipped `src/reference/reference.db`) is the only source of federal
statutory values the engine reads (`src/taxes.py` builds every federal table from
it; `src/tax_law.py` picks, for a given year, the row with the latest
`effective_year` that is on or before that year and not past its `expires_year`).
**Add new dated rows; never overwrite an existing row's value.** Every row carries
an `effective_year`, and that date is also the base year the engine indexes
forward from (`FEDERAL_BRACKETS_VALUE_YEAR`, `STANDARD_DEDUCTION_VALUE_YEAR`,
`IRMAA_TIERS_VALUE_YEAR` and the other `*_VALUE_YEAR` constants in `src/taxes.py`
are derived from those dates -- do not edit them by hand). Editing a value in
place mislabels its value year and silently mis-indexes every later year.

1. Read the relevant IRS Revenue Procedure, CMS Medicare fact sheet and SSA
   announcement for the new tax year, and note the document and date you used
   for each value. After editing `reference_src/`, rebuild the shipped database with
   `python tools/build_reference_db.py` (bump `REFERENCE_RELEASE` in that tool) and run the
   golden tests; the engine reads only `reference.db`. Additive tax-constant rows may re-record the `tax_law` goldens (owner decision, WP12a): the diff must be additions-only, recorded with a reason via `tools/golden_compare.py record --reason ...` and the reference-db flow, with a `GOLDEN_MASTER_CHANGELOG.md` entry, reviewed in the PR. `python tools/build_reference_db.py --check`
   exits 1 when the committed database does not match a fresh build (it compares `ref_meta`, which carries the content hash, and the schema).
2. In `reference_src/tax_law_v10.json`, append a row (or, for brackets, a full
   table) with the new `effective_year`, a `source` naming the document, and
   `status` set to reflect whether the value is verified or an assumption, for
   **every value family the file holds**, for every filing status the family
   already has. The file itself is the list of families (open
   `reference_src/tax_law_v10.json` and add a row for each `family` it holds,
   including any added since this runbook was written), and section L of
   `FINANCIAL_METHODS.md` part 1 (the register) records, per law, what
   the system assumes, how it is sourced and whether it is indexed or fixed
   by statute. Keep one source: do not copy the family list back into this file.
   Families that are statutory and not indexed (the NIIT threshold, the
   student-loan statutory cap, the early-distribution rate, the rental rules in
   `FINANCIAL_METHODS.md` part 2) still need their value re-confirmed each year.
   Leave the previous rows in place: the lookup uses them for earlier years.
3. Update `reference_src/tax_update_dashboard.csv`: for each family you just
   refreshed, set `year` to the new value year and `last_reviewed` to today.
   The staleness banner compares `year` with the reference year, so do this
   **only after every row of that family is added** -- a bumped date over stale
   values is worse than a visible banner.
4. `tax_constants.csv` has been removed; the dated dataset
   (`reference_src/tax_law_v10.json`) is the single source.
5. **Rental constants.** The rental constants (`residential_rental_recovery_years`, `passive_rental_*`, the 25% recapture cap), the Table A-6 depreciation percentages and the passive-loss thresholds were verified by the household's tax preparer on 2026-10-13 against tax year 2025 rules only. Re-check the 2026 values and Table A-6 with the preparer at this update, then update `documentation/FINANCIAL_METHODS.md` (rules in that file).
6. **Contribution limits are not reference data.** 401(k), HSA (self-only and
   family) and similar limits are per-household Plan Data fields -- for example
   `annual_401k_limit_base_year` (Cashflow > Retirement Contributions) and
   `self_only_annual_limit_base_year` / `family_annual_limit_base_year` (HSA
   Policy > Contributions), each with an `index_*_limit` toggle. Update them in
   the plan (see the Contributions rows of `reference_src/schema.csv`), not in
   the tax-law dataset.
7. If your own household's per-plan Social Security wage base or Medicare
   premium fields (the plan rows in the "Payroll Tax" / "Wellness >
   Medicare" sections, edited in the app) are meant to track the new official figures rather
   than a custom override, update them there too -- these are separate,
   per-household fields and are **not** auto-populated from the JSON dataset
   (see "Known gaps" below).
8. Confirm `reference_src/state_tax.csv` (rebuild `reference.db` after editing) for your household's state (and any
   comparison state under consideration) -- state legislative sessions run on
   their own schedule, not a fixed month, so re-check this row whenever state
   tax law changes, not just annually.
9. Update `documentation/FINANCIAL_METHODS.md`: section L (laws, guidance and rates) gets
   the new values, last-reviewed dates and next expected update; scan sections A to D and R for rows still marked TBA.
10. Measure before you regenerate anything: run
   `python tools/regen_golden_master.py measure`, confirm the movement in
   terminal net worth and lifetime tax is in the direction and size the new
   values imply, then follow section 6 (golden-master recovery) to re-pin and
   log it in `GOLDEN_MASTER_CHANGELOG.md`.

### SSA/CMS-announcement checklist (~15 minutes, do in late September/October when the *next* year's figures are announced ahead of time)

1. Note the newly-announced Social Security wage base and Medicare Part
   B/D premiums for next year.
2. You can enter these in the app (the household's Payroll Tax and Wellness > Medicare fields) as soon as they're
   announced (they take effect January 1, so there's no rush, but doing it
   now avoids a January scramble).

### As-needed, not calendar-bound

- **Capital market assumptions** (`reference_src/capital_market_assumptions.csv`,
  `reference_src/asset_correlations.csv`; rebuild `reference.db` after editing): review whenever your long-term
  market outlook actually changes, at minimum annually. Update the
  `capital_market_assumptions` row in `tax_update_dashboard.csv`'s
  `last_reviewed` date after any refresh so the staleness banner reflects it.
- **State tax law**: varies by state legislative session (see above).
- **User-facing documentation, after any module/file consolidation.** When source files
  are merged or renamed (e.g. `tax_data.py` folded into `taxes.py`), prose that names
  the old file — in the Executive Summary's Release Notes, the Glossary, QC notes, or
  this documentation tree — goes stale silently; nothing flags it. A 2026-07 review
  found three such stale references that had survived past consolidations (a stale
  `CLAUDE.md` line count, an Executive Summary pointer to the already-merged
  `tax_data.py`, and a QC-sheet RMD-cohort caveat overtaken by a later engine change).
  After any consolidation, grep the merged/renamed identifier across `src/reporting/`
  and `documentation/` and correct or remove what you find, in the same change that
  did the consolidation — not as a follow-up.

### How the system tells you something is due

- **Plan Status page banner**: surfaces any row from
  `reference_src/tax_update_dashboard.csv` whose computed status is stale or
  blocking (via `src/governance.py:tax_law_dashboard()`), fetched from
  `GET /api/admin/tax-law-dashboard`. Rows marked `CURRENT_UNTIL_LAW_CHANGE`
  (e.g., the RMD divisor table) are excluded even if their `year` is old,
  since those are stable-until-changed, not annually-refreshed.
- **YTD rollover nudge**: on the **Accounts & Sources** panel, shown per
  account whenever its "Prior Year End Date" doesn't match December 31 of
  last year.
- Both mechanisms are advisory, not build-blocking, by design — the app will
  still build reports with stale reference data; it just tells you so you
  can judge whether that's acceptable for the review at hand.

### Known gaps (things a person still has to catch)

- **Per-household Social Security wage base is not auto-populated from
  the tax-law dataset.** The household plan row
  `ss_wage_base_base_year` (Payroll Tax > Social Security) is the one actually used by payroll tax
  calculations (`src/data_io.py`) — it does not read from
  the dataset's `ss_wage_base` row at all. These two
  numbers can drift (they already have, in this plan, as of this writing —
  confirm both against a current SSA source before relying on either). A
  single hardcoded fallback constant (`DEFAULT_SS_WAGE_BASE` in
  `src/data_io.py`) is used only when the household field is blank.
- **Medicare Part B/D/G premiums** (plan rows, "Wellness >
  Medicare") are entered per-household with no reference-table backing at
  all — there's nothing to "de-duplicate," but also nothing that will ever
  flag them as stale. Update them every September/October per the checklist
  above; nothing in the app will remind you.
- **State tax data** has no per-row last-reviewed date, only the single
  dashboard entry covering all states at once — if you maintain plans in
  multiple states, that one flag doesn't tell you which state's data is
  actually stale.

## 2. Financial Insights remote access

Source: `documentation/archive/reference/TRENDS_REMOTE_ACCESS_RUNBOOK.md` (archived; merged here 2026-11-28).

How the Financial Insight app is reached from outside the home network, and how to run it.
Design: `documentation/archive/superpowers/plans/2026-10-27-trends-remote-access-design.md`.

### How it works

- The server listens on two loopback ports. **5057** is the owner's PC: no password, but every request needs the per-boot local token (see "Opening the owner app" below), and it no longer has People or Activity screens: people are managed in the Admin app (`python -m admin_app`, port 5056). **5058** is for Tailscale Funnel only: every request needs a personal sign-in.
- **Opening the owner app (5057) and the Admin app (5056).** Each generates a random token every time it starts and keeps it in `local_state\insights_local_token` / `local_state\admin_local_token` (readable only by your Windows account). The desktop shortcuts and `START_*` launchers read that file and open your browser on a one-time link (`/_local/open?n=...`, good for 60 seconds, once); the app swaps it for an HttpOnly cookie and redirects to the clean URL. A bare `http://127.0.0.1:5057/` typed or bookmarked shows "Open this app from its launcher" until you open it that way. Print the one-time link instead with `python financial_trends_reporter\main.py --print-open-url` (or `python -m admin_app --print-open-url`); scripts send the token in an `X-Local-Token` header. Restarting the app makes a new token, so reopen it from the shortcut. The token is never put in a URL, log or command line. This stops other accounts on the PC (such as `rpw_` worker accounts); it does not stop malware running as you.
- Everyone, including you on your phone, uses the same `https://<pc>.<tailnet>.ts.net/` link and signs in with their own username and password.
- Remote sessions end after 10 minutes without anyone touching the page. Exit becomes "Sign out" and only ends that person's session.
- The server runs in the background whenever you are logged on to Windows. Exit never stops it.

### One-time setup (you do these; nothing here is done for you)

#### 1. Tailscale admin console (https://login.tailscale.com/admin)

1. **DNS** page: turn on **MagicDNS** and **HTTPS Certificates** (accept the notice that machine names appear in public certificate logs).
2. **Access controls** page: make sure the policy file has a `nodeAttrs` entry giving this PC the `funnel` attribute, for example `{"target": ["autogroup:member"], "attr": ["funnel"]}`. Tailscale can add it for you the first time you run the funnel command below.

#### 2. On the PC

1. Register the always-on server (PowerShell, from the repo folder):
   `powershell -ExecutionPolicy Bypass -File launchers\register_trends_server_task.ps1 -Action Register`
   Then, as a separate command: `Start-ScheduledTask -TaskName FinancialTrendsReporter_Server`.
2. Point Funnel at the **remote** port only: `tailscale funnel --bg 5058`
3. Check: `tailscale funnel status` shows `https://<pc>.<tailnet>.ts.net` proxying to `http://127.0.0.1:5058`. Nothing may point at 5057. If it does, run `tailscale funnel reset` and redo step 2. The server also refuses to start if it sees 5057 exposed.
4. Your link is the `https://<pc>.<tailnet>.ts.net/` address from step 3.

#### 3. Add people

Start the Admin app on the PC (`python -m admin_app`, then http://127.0.0.1:5056), open **People**, **Add person…**, give each person a username and a temporary password (10+ characters), and grant them Financial Insights access. They are made to choose their own at first sign-in. Send the link and the temporary password by whatever channel you trust (not both in one message, ideally).

#### 4. Choose what each person sees: $ / % / Both

Each person has a **money view** setting in the Admin app People page (the Add person dialog and the person's row):

- **%** (the default for new people): amounts appear only as percentages. Account balances and spending are shown as a percent of net worth, the Net Worth and Liquid charts as percent change since the start of the scope, spending as a share of total spending, and flows as a share of the liquid balance. Their data is scaled on the server before it leaves the PC, so no dollar figure is sent to their device. Each card names its base once in its heading (for example *% of net worth*, *% of total*, *share of gross assets*) and the cells show bare percentages.
- **$**: dollars only, as on the PC.
- **Both**: dollars, with a **$ | %** toggle in the page header to switch.

A %-only person does **not** see merchant detail, individual transactions or the reconciliation section of Snapshot (Holdings), and the transaction list route answers 403 for them. They also get no share counts, purchase prices or index levels: a share count times a public price, or a public level against its scaled value, would give back the hidden scale and every dollar figure. Notes that quote amounts (for example the investment-transfer review) are left out or reworded.

Changing a person's setting applies on their next tap; they do not need to sign in again.

**Guests are view-only.** The remote listener refuses a guest every write: `/api/account`, `/api/account-prefs`, `/api/passthrough-decision`, `/api/run-now` and `/api/run-cancel` are owner-only (the PC listener on 5057), and the only POST routes a guest may use are sign-in, sign-out, change-password, the two-factor and passkey routes, `/api/ping`, `/api/view` and `/api/exit` (`OWNER_ONLY_POST` and `GUEST_WRITABLE_POST` in `access_routes.py`; `tests/test_trends_guest_view_only_contract.py` fails on a POST route in neither). A remote session also ends 12 hours after sign-in whatever it reports, and a remote 500 shows a guest only a generic message and an error id (the detail is in the server log).

Adding any new `/api/` route fails `tests/test_trends_percent_view_leak_guard_regression.py` until the route is classified (scaled, passed through, withheld or owner-only), so a new route cannot leak dollars to a %-only person by accident.

### Phone icon and fingerprint sign-in

A person can sign in with their phone's fingerprint (a passkey) instead of the password and two-factor code. The
fingerprint stays on the phone; the server holds only a public key. Design:
`documentation/archive/superpowers/specs/2026-12-11-insights-passkey-signin-design.md`.

**Once, on the PC** (into the Python the scheduled task runs, `pythonw` on PATH), then restart with
`launchers\RESTART_INSIGHTS.bat`:

```powershell
python -m pip install -r requirements.txt -r requirements-gateway.txt
```

Without that library the app runs as before and offers password sign-in only.

**On the phone** (Android, Chrome):

1. Open the link and sign in with password and code.
2. Tap **Fingerprint sign-in**, enter the current password, name the phone, tap **Set up fingerprint sign-in** and touch the sensor.
3. Chrome menu, **Add to Home screen**, **Install**.

From then on the icon opens the sign-in page, which asks for the fingerprint by itself. Sessions still end after
10 idle minutes or 12 hours.

**Limits.** Android lets the screen-lock PIN or pattern stand in for the fingerprint, and passkeys sync through the
Google account, so one entry can cover more than one device. The sign-in is as strong as the screen lock and that account.

**Cutting a phone off** (Admin app, People, the person, "Password, sessions and removal"): **Remove** one passkey or
**Remove all passkeys**; both end the person's sessions. Resetting the password or two-factor also removes all passkeys.
Disable, expiry and removing the Financial Insights grant keep them but refuse them. A person can remove their own under
**Fingerprint sign-in**. **Lost phone: remove its passkey and reset the password**, because removing a passkey does not
stop a password sign-in from that phone. Renaming the PC or tailnet means setting passkeys up again.

### Day to day

- **Stop the server:** `launchers\stop_trends_server.ps1`. **Restart:** `launchers\RESTART_INSIGHTS.bat` (or the "Financial Insight - Restart Server" shortcut).
- **Reset a forgotten password / remove someone:** Admin app People page: Reset password, Disable or Delete. Their open sessions end on their next tap.
- **Read the log:** Admin app Activity page (filter by exact name).
- After an unattended reboot the link is down until you log on to the PC.
- Double-clicking `START_TRENDS_APP.bat` while the server is already running just opens the browser.

### Still to confirm on the real setup

Funnel's real `Host` header and whether it forwards the visitor's address (`X-Forwarded-For`; the Activity log's "From" column stays blank if not). If sign-in works and the From column fills in, nothing is needed; otherwise note it here.

### Phone test checklist (off Wi-Fi, mobile data)

1. Open the link: you see the sign-in page, not the app.
2. Wrong password: a generic "Incorrect username or password."
3. Sign in with a temporary password: you are asked to choose a new one; afterwards the app loads.
4. Snapshot and a chart view (Trends) load.
5. Leave the page untouched for 10 minutes: the next tap returns to sign-in.
6. Sign out: back at sign-in; the **back** button does not show data.
7. Sign in as a second person on another device: signing out of one does not affect the other.
8. On the PC, delete the second person: their device lands on sign-in on its next tap.
9. On the phone, open `<link>/api/history` while signed out: it must say sign-in required, not show data. Open `<link>/api/people`: it must say not found.
10. On the PC, the Admin app Activity page shows the sign-ins, views and actions above.
11. Reboot the PC, log on, and confirm the link works again without starting anything by hand.
12. Set up fingerprint sign-in and install the icon (see "Phone icon and fingerprint sign-in"). Open it from the home screen: the fingerprint prompt appears and signs you in.
13. Leave it 10 minutes: one touch of the sensor signs in again.
14. On the PC, remove that passkey in the Admin app: the phone's fingerprint sign-in is refused.

## 3. Multi-user server operations

Source: `documentation/archive/multi-user/multi-user-server-operations-runbook.md` (archived; merged here 2026-11-28).
Source status (2026-11-16): the commands marked "not run on the server yet" have been tested only against fixtures and fakes.

For the Windows administrator of the always-on server. Design reasons are in `documentation/archive/multi-user/multi-user-server-operations-design.md`,
the gateway in `documentation/archive/multi-user/multi-user-server-gateway-design.md`, workers and ACLs in `documentation/archive/multi-user/multi-user-server-supervisor-design.md`.
Open measurements are in `documentation/archive/multi-user/multi-user-server-operations-measurements.md`.

All commands run in an **elevated PowerShell** on the server, from the install folder, with the **runtime Python**
(`$PY` below). Never paste a password, key or token into a command line, a ticket or a chat.

### 0. Layout used in this section (change the drive or names as you like)

| What | Path | Who may read it |
|---|---|---|
| Code (read-only for everyone but admins) | `C:\Projects\Retirement Planning\Server\app` | admins write; workers read and execute |
| Runtime Python (a venv inside the code folder) | `C:\Projects\Retirement Planning\Server\app\runtime` | same |
| Gateway state: `gateway.db`, logs | `C:\Projects\Retirement Planning\Server\state` | gateway (SYSTEM) and admins only |
| User workspaces | `C:\Projects\Retirement Planning\Server\data\users\<id>` | that user's worker account, SYSTEM, admins |
| Encrypted backups | `C:\ProgramData\RetirementPlannerGateway\backups` | SYSTEM and admins only |
| Backup key | `C:\ProgramData\RetirementPlannerGateway\keys\backup.key` | SYSTEM and admins only |

Rules the tools enforce: the backup folder is never inside OneDrive or another synced folder, a user profile, the
data folder or the install folder; the key is never inside the backup folder; `C:\Projects\Retirement Planning\Retirement Planner`
(the owner's working copy, real data) is never changed by any command here.

### 1. Install order

1. **Runtime and code.** Install Python 3.12 or later *for all users* (so its files are readable by worker accounts,
   not under anyone's profile); this server's runtime uses Python 3.13 from `C:\Program Files\Python313`. Copy the
   release into `C:\Projects\Retirement Planning\Server\app` (a copy without `.git`: the ACL tool refuses to change permissions inside a
   git working copy), then build the runtime from that install's **full path**. Do not use `py -3.x`: the launcher can
   pick a Python installed for your account only (under `C:\Users\...\AppData`). Worker accounts cannot run that one,
   and every worker would then fail to start.
   ```powershell
   & "C:\Program Files\Python313\python.exe" -m venv C:\Projects\Retirement Planning\Server\app\runtime
   Get-Content C:\Projects\Retirement Planning\Server\app\runtime\pyvenv.cfg   # "home" must not be under C:\Users
   $PY = "C:\Projects\Retirement Planning\Server\app\runtime\Scripts\python.exe"
   & $PY -m pip install -r C:\Projects\Retirement Planning\Server\app\requirements.txt -r C:\Projects\Retirement Planning\Server\app\requirements-gateway.txt
   Set-Location C:\Projects\Retirement Planning\Server\app
   ```
2. **Folders.**
   ```powershell
   New-Item -ItemType Directory -Force C:\Projects\Retirement Planning\Server\state, C:\Projects\Retirement Planning\Server\data | Out-Null
   ```
3. **Permissions (`acl setup`, then `acl check --forbid`).** The service runs as LocalSystem, so the gateway SID is
   SYSTEM (`S-1-5-18`); say so explicitly (the default would be your own account).
   ```powershell
   & $PY -m src.gateway.acl setup --data-root C:\Projects\Retirement Planning\Server\data --gateway-db C:\Projects\Retirement Planning\Server\state\gateway.db `
       --install-dir C:\Projects\Retirement Planning\Server\app --backup-dir C:\ProgramData\RetirementPlannerGateway\backups --gateway-sid S-1-5-18
   & $PY -m src.gateway.acl check --data-root C:\Projects\Retirement Planning\Server\data --gateway-db C:\Projects\Retirement Planning\Server\state\gateway.db `
       --install-dir C:\Projects\Retirement Planning\Server\app --backup-dir C:\ProgramData\RetirementPlannerGateway\backups --gateway-sid S-1-5-18 `
       --forbid "C:\Projects\Retirement Planning\Retirement Planner"
   ```
   `acl setup` refuses, before it changes anything, when a user's folder already has files unless every worker is stopped (SEC-03: the reset follows whatever a running worker could plant meanwhile). On a first install there is nothing to reset; on a re-run, stop the service first (`python -m src.gateway.service stop`) and add `--workers-stopped`; `tools/upgrade_installed_server.ps1` does both.
   `--forbid` only *checks*; if it fails for the owner's working copy, fix that by hand (this runbook never changes it).
   Re-run `acl check` after the first user signs in, after a restore, and after any upgrade. `acl setup` leaves each
   folder with exactly its own grants: it also removes an explicit entry for any other account, so re-running it
   repairs a finding. Do not open `state` or `data` in File Explorer. Clicking **Continue** on "You don't currently
   have permission" adds your own account to that folder, and `acl check` then fails until the next `acl setup`.
   Look at those folders only from an elevated PowerShell.
4. **Backup key** (once; never overwritten; creates and locks the `keys` folder when it does not exist):
   ```powershell
   & $PY -m src.gateway.ops backup-key create --key-file C:\ProgramData\RetirementPlannerGateway\keys\backup.key `
       --backup-dir C:\ProgramData\RetirementPlannerGateway\backups --data-root C:\Projects\Retirement Planning\Server\data
   ```
   **Copy the key file offline now** (a USB stick in a safe and a password-manager attachment). It exists nowhere else.
   Without it every backup is unreadable; with it the backup folder alone is useless to a thief. Test the copy by
   running the section 5 restore drill with the copied file.

   **Seal the key at rest, check its permissions, rotate it (SEC-08).** After the offline copy is safe, seal the key
   with Windows DPAPI (machine scope: the service, which runs as SYSTEM, and any administrator on this machine can open
   it; the file is useless if copied elsewhere). Then check who can read it:
   ```powershell
   & $PY -m src.gateway.ops key seal  --config C:\Projects\Retirement Planning\Server\state\gateway.json
   & $PY -m src.gateway.ops key check --config C:\Projects\Retirement Planning\Server\state\gateway.json
   ```
   `key check` prints the number of keys, whether the file is sealed, and any account other than SYSTEM, Administrators,
   the gateway account and the file's owner that can read it (exit status 1). The service runs the same check at start
   and **refuses to start** when another account can read the key, unless `--allow-weak-key-acl` is given (it is then
   logged loudly). Rotation:
   ```powershell
   & $PY -m src.gateway.ops key rotate --config C:\Projects\Retirement Planning\Server\state\gateway.json
   & $PY -m src.gateway.service restart
   & $PY -m src.gateway.ops key export --config C:\Projects\Retirement Planning\Server\state\gateway.json --out E:\offline\backup-key-ring.json
   ```
   A rotation adds a new current key and **keeps every earlier key** in the same file, so archives written before it
   still verify and restore (each archive names its key by id). New backups use the new key only after the service
   restarts. The old offline copy does not contain the new key: export a new one and replace it (the export refuses to
   overwrite and to write inside the data, backup or install folders). A sealed file is bound to this machine, so the
   offline copy is what restores backups on a rebuilt machine; put it back with a plain copy to the key path and run
   `key seal` again. Off Windows (development) the key stays a plain file.
5. **Service config** `C:\Projects\Retirement Planning\Server\state\gateway.json` (forward slashes are fine). The destination and key
   settings live **only here**; there is no web setting for them, so only a Windows administrator can change them:
   ```json
   {"log_file": "C:/Projects/Retirement Planning/Server/state/logs/gateway.log",
    "argv": ["--db", "C:/Projects/Retirement Planning/Server/state/gateway.db",
             "--funnel-port", "5065",
             "--public-origin", "https://examplepc.<tailnet>.ts.net:8443",
             "--data-root", "C:/Projects/Retirement Planning/Server/data",
             "--launcher", "per-account",
             "--install-dir", "C:/Projects/Retirement Planning/Server/app",
             "--python", "C:/Projects/Retirement Planning/Server/app/runtime/Scripts/python.exe",
             "--backup-dir", "C:/ProgramData/RetirementPlannerGateway/backups",
             "--backup-key-file", "C:/ProgramData/RetirementPlannerGateway/keys/backup.key",
             "--backup-hours", "24", "--backup-keep", "14"]}
   ```
   Lock the file to admins: `icacls C:\Projects\Retirement Planning\Server\state /inheritance:r /grant:r "SYSTEM:(OI)(CI)F" "Administrators:(OI)(CI)F"`.
   The gateway refuses to start (exit 2, in the log) when the destination is a synced, profile, data or install folder,
   when `--backup-dir` has no `--backup-key-file`, or when the key is missing, unreadable or inside the backup folder.
   It also refuses `--funnel-port` with `--data-root` unless `--launcher per-account` is given (W2-15): without it every
   member's worker would run under the gateway's own account. `--allow-same-account-on-funnel` overrides this for
   testing only; the gateway then logs an error and the health report warns.
6. **First admin** (a hidden password prompt; refused once any admin exists):
   ```powershell
   & $PY -m src.gateway.cli create-admin --db C:\Projects\Retirement Planning\Server\state\gateway.db --username owner
   ```
7. **Service** (the `$PY` that runs `install` is the Python the service uses):
   ```powershell
   & $PY -m src.gateway.service install --config C:\Projects\Retirement Planning\Server\state\gateway.json
   & $PY -m src.gateway.service start
   & $PY -m src.gateway.service status
   ```
   The service starts automatically at boot and is restarted by Windows three times, 10 seconds apart, when the
   process dies (failure counter resets after 24 h). The gateway log rotates at 5 MB, five files kept.
8. **Funnel** (only with the owner's approval: it publishes the gateway to the internet). The reporter keeps 443; the
   planner uses 8443. Dry run first, then apply, which checks before and after:
   ```powershell
   & $PY -m src.gateway.ops funnel check --config C:\Projects\Retirement Planning\Server\state\gateway.json
   & $PY -m src.gateway.ops funnel apply --config C:\Projects\Retirement Planning\Server\state\gateway.json --external-port 8443          # prints the command
   & $PY -m src.gateway.ops funnel apply --config C:\Projects\Retirement Planning\Server\state\gateway.json --external-port 8443 --yes
   ```
   It runs `tailscale funnel --bg --https=8443 http://127.0.0.1:5065`. It refuses 443, ports 5057/5058, and any
   configuration where Funnel or Serve already points at a worker port, the reporter's local port 5057, the gateway's
   local listener, or anything but 5058 on 443. It never runs `tailscale funnel reset` (that would also remove the
   reporter). To withdraw: `... funnel off --external-port 8443 --yes`. Run `funnel check` after every change to
   Tailscale and from time to time: it exits 1 on a problem and also when Tailscale cannot be read (unverified).
9. **No-sleep policy** (only with the owner's approval; the first command only reads):
   ```powershell
   & $PY -m src.gateway.ops power show
   & $PY -m src.gateway.ops power apply --state-file C:\Projects\Retirement Planning\Server\state\power_before.json          # dry run
   & $PY -m src.gateway.ops power apply --state-file C:\Projects\Retirement Planning\Server\state\power_before.json --yes
   & $PY -m src.gateway.ops power revert --state-file C:\Projects\Retirement Planning\Server\state\power_before.json --yes
   ```
   Sets the active plan's AC standby and hibernate timeouts to never (the screen may still turn off) and remembers
   the originals for `revert`. Measured on the owner's PC on 2026-11-16: already "never" on AC, so nothing to apply there.
10. **Verify**: sign in at `https://<node>.ts.net:8443` from another network, enroll two-factor, open
    `https://<node>.ts.net:8443/api/auth/admin/health` while signed in as the admin.

### 2. Daily operation

* **Health**: `GET /api/auth/admin/health` while signed in as an admin (a browser tab is enough). It is admin-only, not
  loopback-only, because behind Funnel every internet request arrives from 127.0.0.1 and every worker (a different,
  untrusted user) can also reach loopback. It shows gateway status and uptime, schema version, running workers, build
  queue (running, waiting), free space on the data and backup volumes, and the last backup result, with a `warnings` list
  (low disk under 10 percent or 5 GB, backup errors, no complete backup within two intervals, backups not configured,
  many failed sign-ins). Its `sign_in` block shows failed sign-ins in the last 10 minutes; above 50 it warns and the
  Audit log gets one `login failure surge` event per window. That is detection only: sign-in is throttled per address
  and per username, never for everyone (security review P7-O4).
  From the server without signing in: `ops health --config ...` prints disk and newest-backup age only.
* **Logs**: `C:\Projects\Retirement Planning\Server\state\logs\gateway.log` (rotating); each user's `local_state\logs\app.log`
  (1 MB x 3) and `worker_console.log` (one run, plus `.1`). The gateway trims an idle user's console log above 5 MB and
  removes old rotated copies hourly. Logs mask account numbers; do not paste them into chat without reading them.
* **Audit**: the Admin console's **Audit log** page (admins), or `GET /api/auth/admin/audit`.
* **Service**: `& $PY -m src.gateway.service status|stop|start`.
* **Scheduled Financial Insight update (optional)**: with `--insights --insights-schedule 17:30` (server local time; off by
  default, there is no per-user switch) the gateway asks each active, non-disabled user's own worker to run the same
  read-only update as the **Update** button, one user at a time, every weekday after the cutoff. Pick a cutoff after 21:00
  UTC (5 pm New York), because "due" is the page's own rule: the newest log entry is older than the last weekday 21:00 UTC.
  A pass runs hourly until six hours after the cutoff; a failed or build-busy user is retried on the next pass, then left
  until tomorrow. Workers it had to start are released when the user has no signed-in session. **Missed days are not
  backfilled** (a gateway that was down, or a failed day, leaves that day without an entry). The health report's
  `insights_schedule` line shows the last run time, users updated and users failed (a failure adds a warning), and the
  Audit log has one `insights_scheduled_update` event per pass with user ids and counts only. Design: `src/gateway/insights_schedule.py`.

### 3. User account lifecycle

All steps except break-glass are in the **Admin console** at `https://<node>.ts.net:8443/gateway/admin` (an admin with
two-factor; the old `/gateway/users` address redirects there). The console lists people from `gateway.db`, adds and edits
them in a dialog, and shows the audit log under **Audit log**. Settings, process start/stop and shutdown are not in it
and never will be: they stay with the gateway CLI and configuration. Every action is in the audit log with the admin's
name. Before upgrading the server code, copy `C:\Projects\Retirement Planning\Server\state\gateway.db` aside (the console adds no
schema change in this phase, but the copy is the rollback for later ones). The console page needs the
`admin_app\frontend\users.js` and `admin.css` files from the same code drop as `src\gateway`; if either is missing the page
loads blank and the gateway log says `admin console file missing`.

| Task | How | What happens |
|---|---|---|
| **Create** | Admin console, Add person: username, display name, role, a one-time temporary password (say it to them out of band) | Account in `gateway.db`; Windows account `rpw_<id>` and the locked-down folder are made automatically. The console then shows a **one-time enrollment code** (SEC-04): copy it and give it to the person by a *different* route than the temporary password (in person or by phone). At first sign-in the user must choose a new password **and enroll two-factor** (they type the code, then scan the QR code or key); nothing else is reachable until then. The code is shown once, stored only as a hash, works once and expires after 20 minutes; if it lapses, open the person and choose **New enrollment code**. |
| **Disable** | Admin console, Edit, Password, sessions and removal, Disable | Sessions end at once, the worker stops, the Windows account is disabled, data is kept. Enable reverses it. |
| **Delete** | Admin console, Edit, Password, sessions and removal; type the person's username to enable Delete (cannot be undone: it says their plans and data are deleted) | Worker stopped, a last encrypted snapshot `<stamp>.user<id>.rpbak` taken, the Windows account, its rights, profile and the `data\users\<id>` folder removed. Verify: `net user rpw_<id>` says no such user, the folder is gone, `ops backup list` shows the snapshot. **The user's data still sits in that snapshot and in every retained full backup** (14 days with the defaults). To purge sooner, delete the snapshot and the older `*.rpbak` files you accept losing. |
| **User password** | The user: `/gateway/account`. If forgotten: admin, reset password (a new temporary one; they must change it) | Sessions end. |
| **Lost phone** | Admin, reset two-factor | The console shows a new one-time enrollment code; they re-enrol at next sign-in with it. |
| **Locked out** | Admin console, Edit, Unlock (shown while they are locked) | Lockout is 5 failures for 15 minutes otherwise. |
| **Second admin** | Admin console, Edit, Role: Administrator, Save | Any admin can promote or demote; the last active admin cannot be demoted, disabled or deleted. Keep **two** admins so a lost phone is a reset, not an incident. |
| **Break-glass** (every admin locked out) | On the server: `& $PY -m src.gateway.cli break-glass --db C:\Projects\Retirement Planning\Server\state\gateway.db --username owner` | Hidden prompt for a new password; two-factor cleared (re-enrol at next sign-in, using the one-time enrollment code the command prints; `create-admin` prints one too, and it is valid 20 minutes, so run the command when you are ready to sign in), account unlocked and enabled, sessions ended, audited as `cli:<windows user>`. Only a Windows administrator on the server can do it. |
| **Worker account passwords** | Automatic: rotated every `--account-rotate-days` (default 90) with `NetUserChangePassword`; never shown or logged | Nothing to do. There is no manual command. |
| **Shared price-provider key** | Set the machine environment variable, then restart the service | Passed to workers with `--pass-env`; never put on a command line. |
| **Backup key** | See section 4 | |
| **Two-factor deadline** (every account, from the Phase 9 release) | Nothing to do if they enroll in time | An account must enroll two-factor within 24 hours (SEC-04; it was 72) of creation or of an admin reset (password or two-factor). After that the password is refused with the usual error and the Audit log says `reason enrol_overdue`; reset the password to give a fresh 24 hours. A wrong or expired enrollment code counts as a failed sign-in attempt, and completing enrollment is audited as `enrollment completed`. Accounts that had not enrolled when the release was installed got 72 hours from the upgrade. |
| **Shared views on or off** | Add `--shared-views` to the service's command line (it needs `--insights` and `--data-root`; the service refuses to start otherwise) and restart. **Do not turn it on until the Phase 9 release checklist in `documentation/archive/multi-user/multi-user-shared-view-security-review.md` is complete.** Settings: `--share-default-days` (90), `--share-max-days` (365), `--share-max-mb` (8), `--viewer-idle-minutes` (10), `--viewer-max-hours` (2), `--max-shares-per-owner` (10), `--max-viewers-per-sponsor` (5) | Off: every owner and viewer page answers 404 and nothing is published; rows and records are kept, and turning it on again restores them. On: members see **Share…** in Financial Insight; records live in `<data root>\shares\`, which `acl setup` locks to the gateway and `acl check` walks. |
| **Add viewer** (only with `--shared-views`, which stays off until the Phase 9 release checklist is complete) | Admin console, Add viewer: display name, username, temporary password, the sponsoring member, access end (default 90 days) | A low-privilege account that can only read the shared views its sponsor grants it. No Windows account, folder or worker is created, and a viewer can never be made an admin. Resetting a viewer's password or two-factor suspends their shares until the owner enables each one again. Deleting a member deletes the viewers they sponsor. |

### 4. Backups

**What**: every `--backup-hours` (24) the gateway writes one encrypted file `<UTC stamp>.rpbak` holding every user's
`local_state\app.db` and every plan file their plan list names (`plan.rpx`, `plans\*.rpx`, `saved_plans\*.rpx`; the demo plan is left out), each plan's Financial Insight history log, pass-through decisions and live-snapshot settings (`output\plans\<plan id>\insights\`; archive format 3; the FI balances database is rebuilt, not backed up; a file over 64 MB is skipped and listed in the backup errors) plus `gateway.db`, taken with the SQLite backup API (consistent while workers
write), verified by reading it back before it is accepted. `--backup-keep` (14) full sets are kept. AES-256-GCM,
per-archive key from the key file; nothing is written unencrypted. A user deletion also writes a `.user<id>.rpbak`.

```powershell
& $PY -m src.gateway.ops backup run --config C:\Projects\Retirement Planning\Server\state\gateway.json     # a set right now (also fine while the service runs)
& $PY -m src.gateway.ops backup list --config C:\Projects\Retirement Planning\Server\state\gateway.json
& $PY -m src.gateway.ops backup verify --config C:\Projects\Retirement Planning\Server\state\gateway.json --archive <file>
```

**Restore one user** (stop the service first: a running worker blocks the restore, by design; no other user is touched):
```powershell
& $PY -m src.gateway.service stop
& $PY -m src.gateway.ops restore --config C:\Projects\Retirement Planning\Server\state\gateway.json --archive <file> --user <id>
& $PY -m src.gateway.acl check ...      # as in step 3 of the install
& $PY -m src.gateway.service start
```
The user's previous files are kept as `*.before-restore-<stamp>`; delete them when satisfied. A format 2 archive is one point in time for all of the user's plans, so plans made after the backup are moved aside too (they stay as `*.rpx.before-restore-<stamp>` and still count toward the user's disk quota until deleted); older format 1 archives restore `plan.rpx` and `app.db` only. A format 3 archive also restores the Financial Insight files and moves aside live ones it does not hold; a format 2 archive leaves the live Financial Insight files as they are. Connector credentials are never in an archive (R1214 W2-18): the restored `app.db` keeps the user's live API keys and Monarch connection, so restoring onto a rebuilt machine, or for a user who had none, means the user connects Monarch and re-enters API keys again. A wrong key or a
damaged or truncated archive is refused with exit 1 and **nothing is changed**.

**Restore `gateway.db`**: `restore --archive <file> --gateway-db-out C:\Projects\Retirement Planning\Server\state\gateway.restored.db`
(never writes over the live file), then with the service stopped rename the old file aside and the new one into place.

**Shared views and backups (Phase 9):** share rows (who shares what with whom, expiry, state) travel inside `gateway.db`.
The published records under `<data root>\shares\` are **not** backed up: they are rebuilt by republishing. A restored
`gateway.db` therefore has every shared view **Suspended: restored**, with nothing to serve, and a share revoked since
the backup stays revoked. Each owner opens Shared views and chooses Enable, which republishes from their current data.
Restoring one user (`--user`) does not touch shares.

**Restoring on a rebuilt machine (or another account):** `gateway.db` holds DPAPI blobs, which open only for the account
and machine that sealed them: the worker account passwords (the gateway recreates them) and, since P7-O1, every user's
TOTP secret. After the swap the service starts and logs `the TOTP secret of user id(s) ... cannot be opened here`; those
users cannot pass the second factor until an admin resets their two-factor on the Users page and they enroll again. Their
passwords and plans are unaffected. Restoring on the same machine and account needs nothing. Archives written before the
upgrade still contain clear-text TOTP secrets until they age out of `--backup-keep`.

**Drill** (do it once now, then quarterly): restore a throwaway user from last night's archive with the *offline copy*
of the key, and confirm the plan opens. For a user with several plans also check that the plan list shows every plan without "file missing", that each plan switches, and that one build finishes. For a user with Financial Insight history, open `/insights/` after the restore and check that the history chart reaches the archive's date and that a pass-through decision made before the backup is still applied. Take a manual `backup run` right after upgrading to the multi-plan release: the first format 2 set is the first one that protects plans stored in `saved_plans\`.

**Shared-view restore drill** (with the Phase 9 release, once before turning `--shared-views` on): restore
`gateway.db` from last night's archive into a scratch file with `--gateway-db-out`, open it with
`sqlite3 <file> "SELECT state, state_reason, count(*) FROM shares GROUP BY 1, 2"`, and check that no row is `active`
(every former active share reads `suspended | restored`). Delete the scratch file afterwards.

**Off-server copy**: the `.rpbak` files are safe to copy anywhere (encrypted; the key is separate), including to an
external disk or a cloud folder *you copy to by hand*. The gateway itself refuses to write into a synced folder, so a
sync client never sees partial files. A disk failure takes the data, the backups and the key folder with it unless you
copy the encrypted folder and the key off the machine.

**Key rotation**: `backup-key create` with a new file name, point `--backup-key-file` at it, restart the service. Keep
the old key for as long as old archives are retained (the archive header says which key it needs; the error names a wrong key).

### 5. Upgrades and rollback

Startup migration swallows failures by design, so upgrade with the offline command instead of letting each user
migrate lazily on their next sign-in.

`tools/upgrade_installed_server.ps1` runs steps 1 to 5 below, in that order, from your checkout (it self-elevates and
installs `origin/main`). It stops at the first failed step, including a failed fetch, `acl setup` or `acl check`. A stop
before the export starts the service again; a later stop leaves the service stopped, and you fix the cause or roll back
(below). It does not tell users or open the health page for you.

**One step: `tools/update_server.ps1`** (desktop shortcut **Update Retirement Server**, made by `python tools/INSTALL_DESKTOP_ICON.py`). The upgrade script installs `origin/main` but runs from your checkout, so an out-of-date checkout runs an out-of-date script. This wrapper first fast-forwards the checkout (it refuses, and changes nothing, if the checkout is not on `main`, has uncommitted changes to tracked files, or cannot fast-forward), then runs the upgrade script in the same window, then checks the result: service `RUNNING`, database schema equal to the code's, `ops key check`, `ops health`, and the gateway answering HTTP 401 on `/api/auth/session`. It ends with `ALL CHECKS PASSED` or `SOMETHING NEEDS ATTENTION`. The upgrade script still asks for Enter before closing; press it and the checks follow.

1. Tell users; stop the service: `& $PY -m src.gateway.service stop`.
2. Full backup with the *old* code: `ops backup run ...` and keep its file name.
3. Copy the new release over `C:\Projects\Retirement Planning\Server\app` (elevated: `powershell -ExecutionPolicy Bypass -File "<checkout>\tools\export_main_to_install.ps1"`, which
   exports `main` with `git archive` and copies without deleting; `-DryRun` first), update the runtime (`pip install -r requirements.txt -r requirements-gateway.txt`), run
   `acl setup`/`check` as in step 3.
4. Migrate everyone with the *new* code (it snapshots each user first, migrates in a fresh process per user, never
   stops at the first failure, and migrates `gateway.db` when it opens it):
   ```powershell
   & $PY -m src.gateway.ops migrate-all --config C:\Projects\Retirement Planning\Server\state\gateway.json --report C:\Projects\Retirement Planning\Server\state\migrate_report.json
   ```
   The report lists each user as `OK`, `FAILED` (with the reason) or `SKIPPED` (a worker was running, or no folder), the
   snapshot used, and ends `RESULT: ...`. Exit 0 means every user migrated; 1 means look at the report. A user whose
   snapshot could not be taken is **not** migrated.
5. Start the service and open the health page.

The Phase 9 release moves `gateway.db` to schema version 4 the first time it opens it (every account becomes a member;
an older gateway refuses version 4, so the rollback is the copy of `gateway.db` taken before the upgrade). It also
starts the 72-hour two-factor deadline for every account that has not enrolled (section 3).

**Rollback** (any time after step 2): stop the service; for each affected user
`ops restore --archive <their ...user<id>.rpbak from the report> --user <id>`; for `gateway.db`
`restore --archive <the step-2 full backup> --gateway-db-out <new file>` and swap it in (the new code may have migrated
`gateway.db` beyond what the old code reads); put the previous release back into `app`; `acl check`; start the service.
The rollback is tested with fixture users in `tests/test_gateway_ops_functional.py`.

#### 5.1 Verifying an installed build (isolation gate, per-account)

After installing or upgrading, and before opening the server to users, run from an **elevated** PowerShell (owner's
say-so; it creates and removes throwaway `rpwtest_` accounts and a `C:\rpwtest_*` folder, never `data` or `state`):

```
powershell -ExecutionPolicy Bypass -File C:\Projects\Retirement Planning\Server\app\tools\run_isolation_on_installed_build.ps1
```

Add `-Filter attacks` (any pytest `-k` expression) to run part of it, `-KeepVenv` to keep the throwaway test venv.
It runs the three isolation modules and the worker-account suite as SYSTEM from the installed folder with real
per-account workers. Read `C:\Windows\Temp\rpw_isolation_installed.txt`; the printout must end with empty accounts,
folders and profiles lists and "clean". Afterwards `net user` should show no `rpwtest_` account.

#### 5.2 Phase 9 (shared views): the owner's elevated run, before and at the upgrade

These steps are the release checklist's owner items in `documentation/archive/multi-user/multi-user-shared-view-security-review.md` (section 9).
`--shared-views` stays off throughout.

**Do not install the Phase 9 build onto `C:\Projects\Retirement Planning\Server\app` before it is merged and you are upgrading.** The next
service start on that code moves the live `gateway.db` to schema 4. It also starts the 72-hour two-factor deadline for
every account that has not enrolled (section 3). Part A therefore runs against a separate test copy and touches
neither `data`, `state` nor the running service.

**Part A: before the merge, against a separate test copy** (elevated PowerShell; `$repo` is your checkout):

1. Fetch the branch:
   ```powershell
   $repo = "C:\Projects\Retirement Planning\Retirement Planner"
   git -C $repo fetch origin claude/shared-view-build
   ```
2. Export it into its own folder. `-Force` only gets past the "service is running" guard, and the target is not the live
   install. The script must end with `tools\run_isolation_on_installed_build.ps1: True` and
   `tests\isolation_per_account.py: True`.
   ```powershell
   New-Item -ItemType Directory C:\rp-phase9-test\app -Force | Out-Null
   powershell -ExecutionPolicy Bypass -File "$repo\tools\export_main_to_install.ps1" -Ref origin/claude/shared-view-build -InstallDir C:\rp-phase9-test\app -Force
   ```
3. Give the copy its own runtime, built on **the same Python as the live runtime**. Per-account workers run as other
   Windows accounts, so the base Python must be installed for all users (for example under `C:\Program Files`).
   A Python installed for one account only (under that account's `AppData`, which `py` may pick) cannot be run by the
   worker accounts. Every worker then fails to start, and the isolation run reports "Your planner could not be
   started". Read the base from the live runtime instead of guessing:
   ```powershell
   $base = (Select-String C:\Projects\Retirement Planning\Server\app\runtime\pyvenv.cfg -Pattern '^executable = (.+)$').Matches[0].Groups[1].Value.Trim()
   & $base -m venv C:\rp-phase9-test\app\runtime
   $PY = "C:\rp-phase9-test\app\runtime\Scripts\python.exe"
   & $PY -m pip install -r C:\rp-phase9-test\app\requirements.txt -r C:\rp-phase9-test\app\requirements-gateway.txt
   ```
   Then lock the copy the way `acl setup` locks the real install (read and run for every account, write for SYSTEM and
   Administrators only). A folder under `C:\` otherwise inherits write access for every signed-in account. Worker
   accounts could then write into the copy, which they cannot do on the real install. This uses the gateway's own
   `acl.lock_install_readonly`; it changes only `C:\rp-phase9-test\app`.
   ```powershell
   cd C:\rp-phase9-test\app
   & $PY -c "from pathlib import Path; from src.gateway import acl; acl.lock_install_readonly(Path(r'C:\rp-phase9-test\app'), gateway_sid='S-1-5-18')"
   ```
4. Run the per-account isolation run against the copy. It covers four isolation modules (the shared-view module
   included) and the worker-account suite, takes several minutes, and runs as SYSTEM. It creates and removes
   throwaway `rpwtest_` accounts and `C:\rpwtest_*` folders.
   ```powershell
   powershell -ExecutionPolicy Bypass -File C:\rp-phase9-test\app\tools\run_isolation_on_installed_build.ps1 -InstallDir C:\rp-phase9-test\app
   ```
5. Read `C:\Windows\Temp\rpw_isolation_installed.txt`. Pass looks like this:
   - `test_multi_user_isolation_shared_view_integration.py` reports 7 passed, and every other module passes;
   - the tail ends with empty account, folder and profile lists and "clean";
   - `net user` shows no `rpwtest_` account.

   Worker and gateway logs from a failed run are in `C:\Users\Public\rpw_isolation`. If every module fails with "Your
   planner could not be started" and no `worker_console.log` exists there, the workers never started. Check step 3's
   base Python first (`Get-Content C:\rp-phase9-test\app\runtime\pyvenv.cfg`). If the "installed folder must be
   clean" check lists `__pycache__` folders, check step 3's lock. The build child that a worker starts
   (`src/server_services/build_job_service.py`) does not pass `-B`, so it writes bytecode wherever the worker account
   may write. A profile listed under "profiles" that Windows "held loaded until a reboot" clears after a reboot.
   Remove any `rpwtest_` profile left behind before running again:
   `Get-CimInstance Win32_UserProfile | Where-Object { $_.LocalPath -like '*\rpwtest_*' } | Remove-CimInstance`.
6. Rehearse the migration on a copy of the live `gateway.db`. The copy is taken with SQLite's backup API, which only
   reads the live file, so it is safe while the service runs.
   ```powershell
   cd C:\rp-phase9-test\app
   & $PY -c "import sqlite3; s=sqlite3.connect(r'file:C:\Projects\Retirement Planning\Server\state\gateway.db?mode=ro', uri=True); d=sqlite3.connect(r'C:\rp-phase9-test\gateway-rehearsal.db'); s.backup(d); d.close(); s.close()"
   & $PY -c "import time; from src.gateway.store import GatewayStore; s=GatewayStore(r'C:\rp-phase9-test\gateway-rehearsal.db'); u=s.list_users(time.time()); print('schema', s.schema_version()); print('kinds', sorted({x['kind'] for x in u})); print('accounts', len(u)); print('not yet enrolled (get the 72-hour clock):', [x['username'] for x in u if x['totp'] != 'enrolled'])"
   ```
   Expect `schema 4`, `kinds ['member']` and today's account count. The last line names who will have 72 hours to
   enroll after the upgrade: warn them, or have them enroll first. This rehearsal cannot prove sign-in, because the
   two-factor secrets open only for the service's account (SYSTEM). Sign-in is checked in step 10.
7. Clean up: `Remove-Item C:\rp-phase9-test -Recurse -Force`.

**Part B: at the upgrade, after the merge, flag still off:**

8. Upgrade as in section 5, steps 1 to 5. Before step 1, copy `C:\Projects\Retirement Planning\Server\state\gateway.db` aside: an older
   gateway refuses schema 4, so that copy is the rollback.
9. In step 3, `acl setup` now creates and locks `C:\Projects\Retirement Planning\Server\data\shares`. `acl check` (section 1, step 3)
   must say `OK`; any finding that names `data/shares` is a failure.
10. Sign in through the Funnel address to confirm sign-in works after the migration.
11. Run step 4 again against the real install, without `-InstallDir`.
12. Restore drill (section 4, "Shared-view restore drill"): restore last night's `gateway.db` into a scratch file with
    `--gateway-db-out`, then:
    ```powershell
    & $PY -c "import sqlite3; print(sqlite3.connect(r'<scratch file>').execute('SELECT state, state_reason, count(*) FROM shares GROUP BY 1, 2').fetchall())"
    ```
    With the flag off nobody can create a share, so expect `[]` (the table exists and is empty). The full check that
    every share reads Suspended: restored needs shares to exist. Like the measurements on your real plan, it waits for
    a controlled trial with the flag on.

#### 5.3 Multiple plans per user: the three owner checks

Three checks for multiple plans per user need administrator rights, so CI cannot run them. They come from section 10
of `documentation/archive/multi-user/multi-user-multiple-plans-design.md`. You (the owner) run them on the server
machine with the scripts in `tools/multi_plan_checks/`. Each script prints one PASS or FAIL line per item and ends with
`OVERALL: PASS` or `OVERALL: FAIL`.

| Script | What it proves |
|---|---|
| `check1_per_account_isolation.ps1` | With real per-account workers behind the gateway, user A cannot list, switch to, rename, duplicate, delete, download or overwrite user B's plans, and crafted ids or names never touch B's files. |
| `check2_junctions_worker_account.ps1` | A worker account can plant a directory junction to another user's folder without privilege, but cannot read or list anything through it. The gateway's backup skips a plan registered through such a link. Deleting the user removes the link, never the files behind it. The disk-quota count neither counts another user's files nor loops. |
| `check3_job_object_disk.ps1` | A worker's Job Object caps memory, not disk: a worker writes 3x its memory cap to disk, so the per-user quota is the only disk guard. Closing the job in the middle of a plan write kills the worker at once and leaves the plan file with only committed data. The quota reaches a per-account worker, sees all its files, and refuses create, duplicate and upload when full. |
| `run_all.ps1` | Runs the three checks in order, sharing one test venv. |
| `prepare_test_copy.ps1` | Builds (or with `-Remove` deletes) the separate installed copy the checks run against. |

**What they change, and what they clean up.**

- They create throwaway Windows accounts named `rpwtest_<n>`, their profiles and folders `C:\rpwtest_<hex>`, all
  removed at the end. The scripts check this and report it as a PASS or FAIL line. They also clear leftovers from an
  earlier run that was killed before they start.
- They use a private work folder `C:\Windows\Temp\rpw_mpc_<id>` (SYSTEM and Administrators only) for the test venv, the
  pytest log and the task file. They also create a one-off scheduled task `rpw_mpc_check<n>` that runs pytest as SYSTEM,
  the way the gateway service runs. Both are deleted at the end.
- They keep one thing: the report, saved in `C:\Users\Public\rpw_multiplan_checks\`. After a failure, the logs are
  saved there too.
- Check 3 writes about 400 MB of throwaway data under `C:\rpwtest_*` and deletes it again. It refuses to start with less
  than 2 GB free on C:.
- They never touch the live server: no service stop, and no change to `Server\app`, `Server\data` or `Server\state`.

**Steps.**

All commands run in one **elevated Windows PowerShell** window (right-click, Run as administrator). `$repo` is your
checkout, `$src` the temporary worktree.

1. **Make the test copy.** The checks run against an installed copy of the code, not the checkout, because the worker
   accounts cannot read your profile or your checkout. `git fetch` alone does not put a branch's files on disk, so take
   the scripts from a temporary worktree (your checkout and its current branch stay as they are). Before this branch
   merges use its name; after it merges use `origin/main`.

   ```powershell
   $repo = "C:\Projects\Retirement Planning\Retirement Planner"
   $ref  = "origin/claude/project-thread-0j1a5k"
   $src  = "C:\rp-multiplan-src"
   git -C $repo fetch origin
   git -C $repo worktree add --detach $src $ref
   powershell -ExecutionPolicy Bypass -File "$src\tools\multi_plan_checks\prepare_test_copy.ps1" -Ref $ref
   ```

   This builds `C:\rp-multiplan-test\app` with its own runtime, on the same base Python as the live runtime, and locks
   it like the real install. Step 3 of section 5.2 Part A explains why the base Python must be installed for all users.

2. **Run the checks.** Run all three (about 20 to 40 minutes):

   ```powershell
   powershell -ExecutionPolicy Bypass -File "$src\tools\multi_plan_checks\run_all.ps1"
   ```

   Or run one at a time, for example:

   ```powershell
   powershell -ExecutionPolicy Bypass -File "$src\tools\multi_plan_checks\check2_junctions_worker_account.ps1"
   ```

   Each script takes `-InstallDir` if the copy lives somewhere other than `C:\rp-multiplan-test\app`.

3. **Read the result.** A pass ends with `OVERALL: PASS`. The `Measured on this machine` lines record what Windows
   actually did, such as the job's peak memory, how long the worker took to die, and what the backup skipped. Send the
   report files from `C:\Users\Public\rpw_multiplan_checks\` back to the project thread, whatever the result.

4. **Remove the test copy and the worktree:**

   ```powershell
   powershell -ExecutionPolicy Bypass -File "$src\tools\multi_plan_checks\prepare_test_copy.ps1" -Remove
   git -C $repo worktree remove $src
   ```

   Afterwards, `net user` should list no `rpwtest_` account.

**If something fails.**

- **"Missing from ...":** the copy was exported from a branch without these checks. Repeat step 1 with the right `-Ref`.
- **Every gateway test fails with "Your planner could not be started":** the workers never started. Check the copy's
  base Python, as in section 5.2, Part A step 3.
- **A profile remains under "Throwaway leftovers":** Windows holds it loaded until a reboot. Reboot, then run any check
  again; it removes the leftovers before it starts.
- **An item fails:** the report names the test and the assertion. The saved logs folder holds the full pytest log and
  the worker and gateway logs.

The tests behind the checks are `tests/test_multi_plan_isolation_integration.py` (run in per-account mode),
`tests/test_multi_plan_junction_elevated_integration.py`, `tests/test_multi_plan_job_disk_elevated_integration.py`
and `tests/test_multi_plan_quota_per_account_integration.py`. CI skips them all, because they need
`RETIREMENT_ELEVATED_TESTS=1` in an elevated shell.

### 6. Incident quick reference

| Symptom | First look |
|---|---|
| Nobody can sign in from outside | `ops funnel check`; `tailscale status`; `service status`; health page from the server's own browser |
| Many users get "The server is busy" or 503 | too many connections or password checks at once: `--max-connections`, `--hash-concurrency` in `gateway.json`; look for a flood in `gateway.log` first |
| Log says a TOTP secret "cannot be opened here" | `gateway.db` came from another machine or account: reset that user's two-factor (section 4, rebuilt machine) |
| Gateway will not start | the end of `gateway.log` (a refused backup destination or key prints the reason); exit code 2 means configuration |
| `acl check` fails | the listed folder; never widen a permission to make it pass |
| Health warns "no complete backup" | `ops backup run`; check disk space; check the key file is readable by SYSTEM |
| Disk low | the backup folder first (`--backup-keep`), then user `output` folders; never delete inside `data\users` by hand |
| Health warns "many failed sign-ins", or the Audit log shows `login failure surge` | someone is guessing passwords; no one is refused for it (one event per 10-minute window). Look at the `login failed` events for the addresses and usernames: each address and each username is slowed on its own after 10 failures, and 5 wrong passwords lock that account for 15 minutes. Disable an abusive account; block an address at the Funnel or firewall if it persists |
| A user's workbook build is stuck | health page queue; the build limit is `--max-build-minutes` (30) |

## 4. Security owner checks

Source: `documentation/archive/reports/SECURITY_REVIEW_2026-11-23.md, sections 9 to 11` (archived; merged here 2026-11-28).
The finding ids (X-1 and so on) refer to that review; its living parts move to the security model.

### 9. Owner verification steps (items that could not be confirmed here)

Run in an elevated PowerShell on the server host unless stated. `$Root` is the gateway data root and `$Install` the install folder. Report the output of each step; "unsafe" results should be re-rated up one level.

**9.1 X-1: can a worker account reach the Admin app and the 5057 listener?**
1. List listeners: `Get-NetTCPConnection -State Listen | ? LocalPort -in 5050,5056,5057,5058,5065 | select LocalAddress,LocalPort,OwningProcess`. Note which of these exist on the server host at all. If 5056 and 5057 are not listening, X-1 does not apply; stop here.
2. Open a shell as a worker account: `runas /user:<worker account> powershell` (accounts use the configured prefix, `rpw_` by default).
3. In that shell: `Test-NetConnection 127.0.0.1 -Port 5056` and `Test-NetConnection 127.0.0.1 -Port 5057`.
4. If a port connects: `Invoke-WebRequest http://127.0.0.1:5057/api/whoami -UseBasicParsing | select StatusCode` and `Invoke-WebRequest http://127.0.0.1:5056/ -UseBasicParsing | select StatusCode`.
- Safe: connection refused or timeout, or a 403/401.
- Unsafe: `TcpTestSucceeded: True` and HTTP 200. Then stop the Admin app and 5057 on this host or add a credential.
- After the X-1 fix: the same two requests from the worker shell must give 401 (PowerShell reports an error whose `.Exception.Response.StatusCode` is `Unauthorized`), and `Get-Content <repo>\local_state\insights_local_token` and `...\admin_local_token` from the worker shell must say access denied.

**9.2 SEC-02/03: junction and reparse-point races in backup, log and ACL jobs**
1. Use a throw-away test user, never a real one. `mkdir $env:TEMP\rp_t\victim`.
2. With the worker stopped, replace the user's data folder with a junction: `Remove-Item $Root\users\<testuser> -Recurse -Force; cmd /c mklink /J $Root\users\<testuser> $env:TEMP\rp_t\victim`.
3. Run a gateway backup (`python -m src.gateway.ops backup ...`) and the log-trim job, then `Get-ChildItem $env:TEMP\rp_t\victim -Recurse`.
- Safe: the job refuses with a reparse-point error and nothing is written under `victim`.
- Unsafe: files appear under `victim`.
4. Race test: in one window loop `while($true){ Remove-Item $Root\users\<testuser> -Force -Recurse -EA SilentlyContinue; cmd /c mklink /J $Root\users\<testuser> $env:TEMP\rp_t\victim >$null; Remove-Item $Root\users\<testuser> -Force; mkdir $Root\users\<testuser> >$null }`; in another, repeat the backup 100 times. Unsafe: any file lands in `victim`.
5. Afterwards `icacls $Root\users\<testuser>` should list only the user, SYSTEM and Administrators.

**9.3 SEC-12 / F-06 / F-14: Tailscale Funnel and X-Forwarded-For**
1. `tailscale funnel status`: it must point only at the gateway port (5065), never 5050, 5056, 5057 or 5058.
2. From an external host: `curl -k -i -H "X-Forwarded-For: 1.2.3.4" https://<node>.ts.net:8443/api/auth/session`, then again with `-H "Tailscale-User-Login: a@b"`.
3. Login-throttle test (use a test username): `1..20 | % { curl -k -s -o NUL -w "%{http_code}\n" -H "X-Forwarded-For: 10.0.0.$_" -H "Content-Type: application/json" -d '{"username":"testuser","password":"x"}' https://<node>.ts.net:8443/api/auth/login }`.
- Safe: 429 appears regardless of the spoofed header, and the audit `client_ip` shows the real address.
- Unsafe: no 429 and the audit log shows the spoofed address. Also confirm whether Funnel appends the real client address as the last `X-Forwarded-For` entry.

**9.4 X-2, SEC-08, SEC-09: service, config, key and secret storage**
1. `sc.exe qc <ServiceName>` (quoted path, run-as account); `wmic service get name,pathname` for unquoted paths containing spaces.
2. `icacls <path to gateway.json>`, `icacls <log folder>`, `icacls $Install /T | findstr /i "Users Everyone Authenticated"`, `icacls $Root`, `icacls <backup key folder>`.
- Safe: write/modify only for SYSTEM, Administrators and the service account.
- Unsafe: `BUILTIN\Users`, `Everyone` or `Authenticated Users` with `(W)`, `(M)` or `(F)` anywhere under `$Install`, on the config, log folder or key folder.
3. As a non-admin: `echo x > "$Install\test.txt"` should fail with Access denied.
4. TOTP secret sealing: query `gateway.db` with `sqlite3` and inspect the TOTP secret column. Safe: DPAPI blob (base64 starting `AQAAANCMnd8`). Unsafe: base32 text, or a log line saying DPAPI is unavailable and secrets are stored in clear text.
5. Scope check: as a different Windows user, try to unseal a copied blob with `[Security.Cryptography.ProtectedData]::Unprotect(...)`. Safe: fails. Unsafe: decrypts (machine scope).
6. Confirm the backup key file is not in a synced or world-readable folder: `icacls <key file>`.

**9.5 X-3: SYSTEM test script path**
1. `icacls C:\Windows\Temp\rpw_system_run.cmd` (if it exists) and `Get-Acl C:\Windows\Temp | fl`.
2. Do not run `tools/run_elevated_tests_as_system.ps1` on a host with untrusted local accounts until it is fixed. Unsafe: a non-admin can create or modify the file.

**9.6 Data at rest (F-11, F-12)**
1. `manage-bde -status` for the drive holding `$Root`, `financial_trends_reporter\data` and `Monarch Extractor`. Safe: protection on. Unsafe: off.
2. `icacls "Monarch Extractor\monarch-browser"`, `icacls "Monarch Extractor\output"` and `icacls financial_trends_reporter\data`: only the operator account and SYSTEM.
3. `Get-ChildItem "Monarch Extractor\output" -Filter monarch-debug-*` and delete leftover failure dumps after reviewing them.
4. Confirm none of these folders is under OneDrive: `(Get-Item <path>).FullName -match 'OneDrive'` must be false.

### 10. Owner verification results (2026-11-23, run interactively on the server host)

Environment observed: a Windows host running the gateway as the `RetirementGateway` service (`LocalSystem`, installed copy `C:\Projects\Retirement Planning\Server\app`), three worker accounts `rpw_1` to `rpw_3`, the standalone Financial Insights (5057/5058) and the Admin app (5056) running as the owner account from the working copy, Tailscale Funnel serving 443 to 5058 and 8443 to 5065.

| Section | Result | Final rating |
|---|---|---|
| 9.1 X-1 | **Confirmed.** With no sign-in, 5057 returned HTTP 200 for `/api/history` (1.27 MB) and `/api/balances` (464 KB); 5056 returned 200 for users, settings, processes, sessions, audit and system status. 5058 returned 401. Both loopback apps run as the owner account, so a local worker would act with the owner's rights. Write routes were deliberately not exercised. | **High, confirmed.** Credential fix implemented (section 6a); verify after deployment with the worker-shell checks in 9.1 |
| 9.2 SEC-02/03 | Guard verified on real Windows junctions: junction detected, ordinary path not flagged, outside-root flagged, removal deletes only the link, target intact. The check-then-open window remains a code finding. | **Low-Medium** (code fix pending) |
| 9.3 SEC-12 / F-06 | A phone on mobile data (no Tailscale) failed three logins; the gateway audit recorded the phone's real public address with `listener=funnel`, not loopback and not a supplied value. Funnel supplies the client address, so the gateway's right-most rule is correct. The guest listener on 443 still uses the first header entry (not tested; code fix). | SEC-12 **closed**; F-06 **Low** |
| 9.4 X-2, SEC-08, SEC-09 | Service path quoted; config and state folders `SYSTEM`/Administrators only; no worker-writable entry anywhere under the install tree; each `data\users\<id>` folder grants only its own `rpw_<id>` account; `shares` gateway-only; `backup.key` readable only by the owner, Administrators and `SYSTEM`; TOTP secrets 2 of 2 sealed with DPAPI and not unsealable by an Administrator account. Service privileges are unrestricted. `C:\ProgramData\RetirementPlannerGateway` lets `Users` create files beside the protected `backups` and `keys` folders. | X-2 **Info**; SEC-08 **Low**; SEC-09 **Info**; ProgramData parent **Low** |
| 9.5 X-3 | `C:\Windows\Temp\rpw_system_run.cmd` absent; the only SYSTEM tasks are vendor updaters in `Program Files`. | **Low** (script defect, not live) |
| 9.6 F-11, F-13, X-13 | BitLocker on and fully encrypted; working copy and sensitive folders restricted to owner, Administrators and `SYSTEM`; no worker-writable file under the folders scheduled tasks run. Four Monarch failure dumps and two OneDrive zips holding real plan files (in a business OneDrive tenant) were found, and **the owner has since deleted them**. | F-11 **Low**; F-13 **Low**; X-13 **closed for these files** (the backup tool still copies unencrypted project data) |

**X-1 verified after deployment (owner, 2026-11-23):** after pulling `main` and restarting both apps, unauthenticated `GET /api/history` on 5057 and `GET /api/users` on 5056 both returned HTTP 401 (previously 200 with 1.27 MB of history and the full user list), and the `insights_local_token` and `admin_local_token` files grant only the owner account. A first check of the Admin app still returned 200 because the process started before the fix was still running; restarting it picked up the new code, so **restart both apps after every deployment**. Not exercised: access from an actual worker account (its password is random and sealed), which is equivalent to the unauthenticated probes above because the gate keys on the token, not the account.

Items still open for the owner: deploy the wave 1 and wave 2 gateway fixes to the installed service (the installed app folder; back up `gateway.db` first because wave 1 migrates the schema from 4 to 5), lock down the `ProgramData\RetirementPlannerGateway` parent folder, and consider restricting the service's privileges.

### 11. Owner verification for wave 2 (items that need the Windows server)

Run on the server host after deploying this branch; report each result.

**11.1 Security headers (SEC-07).** From any machine: `curl -k -I https://<node>.ts.net:8443/` and `curl -k -I https://<node>.ts.net/signin`. Safe: each response carries `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and `Referrer-Policy: no-referrer`; the 443 (Financial Insights) responses also carry `Cache-Control: no-store`. Then sign in to the planner and Financial Insights in a browser and confirm they work with the browser console open; report any "Refused to ..." CSP message verbatim (the Financial Insights inline script is admitted by hash, so editing `index.html` without restarting the app is the usual cause).

**11.2 Funnel guard (X-4, X-5).** `python -m src.gateway.ops funnel check --funnel-port 5065 ...` (the same arguments as in the runbook) must print "Funnel configuration OK" with the live layout. To prove it fails closed, stop the Tailscale service (`Stop-Service Tailscale`), run the check again (expect "UNVERIFIED", exit 1), then start the service.

**11.3 Guest listener client address (F-06).** From an external host: `curl -k -H "X-Forwarded-For: 1.2.3.4" -H "Content-Type: application/json" -d '{"username":"x","password":"y"}' https://<node>.ts.net/api/signin`, then open the Admin app's Activity page: the source for that "sign-in failed" event must be your real address, not 1.2.3.4.

**11.4 ACL check (X-2).** `python -m src.gateway.acl check --data-root $Root --gateway-db $Root\gateway.db --install-dir $Install --config-file <path to gateway.json> --log-dir <log folder>`. Safe: prints OK. Any "can write" line names a path a worker account could use to run code as SYSTEM.

**11.5 Plan file hardening (S-03).** Open a normal plan, Save As to a `.rpx`, and Load Saved Plan: all must still work. Optional proof of the guard: copy a plan, `sqlite3 copy.rpx "CREATE TRIGGER t AFTER INSERT ON plan_rows BEGIN SELECT 1; END;"`, then Load Saved Plan with it: expect an error naming the trigger.

## 5. Legacy database file and the removed converter

The one-time converter that turned an old (pre-v10) install's files into the plan file (`src/legacy_conversion/`,
`tools/rehearse_conversion.py` and the first-launch notice) was removed on 2026-11-30: the owner confirmed no pre-v10
plan is left. Its safeguard and rehearsal procedures are in the archived
`documentation/archive/reference/LEGACY_CONVERSION.md`. Should an old install ever turn up, run the conversion
with a release from before the removal (any commit up to `b5f3418b`), then open the converted `plan.rpx` in this
version.

### Removing the legacy database file (manual owner step)

The app no longer reads `local_state\retirement_system_v10.db` (R1128-ARC-03). The first start
after the upgrade moves its KPI snapshots, result snapshots, build events, price history,
pricing freezes and local settings into `local_state\app.db`, once. It does these steps in order:

1. Copies the file to `retirement_system_v10.db.before_legacy_migration_<date>_<time>` next to it.
2. Copies the rows from that copy into `app.db`.
3. Checks that every row arrived.
4. Records the move in `app.db` (setting `legacy_store_migration`).

It never changes or deletes the legacy file. The flat datasets (`client_files`) are not copied:
the plan file has held them since the conversion, and the backup keeps the old text.

Remove the file by hand when you are ready. Do it from the folder that holds `local_state`, with the app closed.

1. **Check that the move ran.** This should print one row with `"done":true`, the backup file
   name and the row counts. If it prints `None`, start and close the app once, then check again.
   If it still prints `None`, look in `local_state\logs\app.log` for `legacy store migration`
   and stop here.

   ```powershell
   python -c "import sqlite3; c = sqlite3.connect('file:local_state/app.db?mode=ro', uri=True); print(c.execute('SELECT value FROM settings WHERE key = ?', ('legacy_store_migration',)).fetchone())"
   ```

2. **Check that the backup exists.** This should print `True`.

   ```powershell
   Test-Path local_state\retirement_system_v10.db.before_legacy_migration_*
   ```

3. **Move the legacy file out of the way, do not delete it yet.** Move
   `retirement_system_v10.db` and any `-wal` and `-shm` files beside it into a folder such as
   `local_state\retired_legacy_db\`. Leave the `before_legacy_migration` backup where it is.
4. **Check the app without it.** Start the app, then check four things:
   - the plan opens;
   - Build History and the KPI history show their earlier entries;
   - a build runs;
   - **Back up now** on the Local backups card (Settings, then System Configuration) makes a backup.
5. **Delete after a month.** If nothing has gone wrong after about 30 days, delete the
   `retired_legacy_db` folder. Keep the `before_legacy_migration` backup with your other
   backups.

   Nothing in this version reads the old `client_files`; an older release's converter can (see
   the start of this section).

**Rollback:** put the moved files back into `local_state`. The app does not read them either
way.

## 6. Golden-master recovery

Source: `documentation/archive/reference/GOLDEN_MASTER_RECOVERY_RUNBOOK.md` (archived; merged here 2026-11-28).

Ticket 286. What to do when `tests/test_frozen_sample_plan_golden_master_regression.py::FrozenSamplePlanGoldenMasterTests::test_frozen_plan_dollar_figures_are_exact`
fails — i.e. `PINNED_TERMINAL_NW` / `PINNED_LIFETIME_TAX` no longer match what
the frozen fixture computes.

This process exists because a prior investigation
(`documentation/archive/superpowers/plans/2026-08-10-golden-master-and-at-rest-plan-data-migration.md`,
"Phase 1") reached a **confidently wrong** conclusion using tools that looked
rigorous — `git bisect`, `git log -S` — and it took a second investigation two
days later to find the real answer. Follow this section in order; it is built
specifically to route around both traps that cost time there.

### 0. Environment invariants (check these before anything else)

- **Interpreter**: use `py -3.14`, the version CI runs (plain `python` is 3.12
  on this machine; it does have pytest, but it is not the CI interpreter, so
  use 3.14 to match CI's figures).
- **Price-provider env var is REQUIRED**:
  `RETIREMENT_SYSTEM_DISABLE_LIVE_PRICE_PROVIDERS=1`. Without it, live price
  providers make dollar figures drift between runs on the same commit, and
  you will chase a phantom that has nothing to do with the code. Every
  subcommand of `tools/regen_golden_master.py` sets this internally, but any
  manual `pytest`/`python -m` invocation you run by hand must set it too.
- **The test suite mutates `input/`.** Run `git status --porcelain` before
  attributing any delta to the engine — if `input/*.csv` shows as modified
  after a test run, that run rewrote live plan data, not the frozen fixture,
  and the resulting numbers are not evidence of anything about the pin.
- **Run `git status --porcelain` on the whole repo before you start**, and
  keep it clean throughout. `verify-endpoint` (below) refuses to run against
  a dirty tree for exactly this reason: it measures a specific commit in a
  detached worktree, and a dirty main tree makes it ambiguous whether a
  result reflects that commit or your uncommitted changes.

### 1. Measure first — before you form a theory

```
py -3.14 tools/regen_golden_master.py measure
```

Read-only, always safe. Prints the currently-computed values, the pinned
values, and the delta. If the delta is zero, there is nothing to recover —
whatever failed you locally was environment (missing env var, dirty
`input/`), not the pin.

### 2. Decision tree — three leaves, not two

Do not jump straight to "which commit changed the engine." There are three
possible explanations, and picking the wrong one first is what produced the
2026-08-10 postmortem's wrong answer.

```
                    measure shows a nonzero delta
                                |
        was the frozen fixture itself deliberately changed?
           (tests/fixtures/csv_exchange/sample_plan_frozen/*.csv, or
            FROZEN_TODAY, or the frozen holdings prices)
                     /                              \
                   yes                                no
                    |                                  |
        LEAF A: intentional evolution      does the pin reproduce at the
        -> regen with --reason              commit that ORIGINALLY set it?
                                              (verify-endpoint <origin sha>,
                                               found via `origin <value>`)
                                                  /                \
                                                yes                  no
                                                 |                    |
                                    LEAF B: unintended         LEAF C: the pin
                                    regression somewhere        never matched --
                                    between the origin           it was stale from
                                    commit and now.               the moment it
                                    -> STOP. Do NOT regen.         was written.
                                    Bisect to find the culprit    -> correct the
                                    (Section 4), open a fix.       constant, say so
                                    Regenerating here would        in the regen
                                    bake the bug into the          --reason text,
                                    baseline.                      and note in the
                                                                    changelog entry
                                                                    that this is a
                                                                    correction, not
                                                                    an engine change.
```

**Leaf A — intentional evolution.** You changed `tests/fixtures/csv_exchange/sample_plan_frozen/`
on purpose (new scenario, corrected input), or a deliberate engine/tax-law
constant changed and you can name it. Go straight to Section 3.

**Leaf B — unintended regression.** The fixture did not change, the pin held
at some commit in the past, and it does not hold now. Something broke.
**Do not regenerate.** Regenerating here launders the bug into the new
baseline and the regression ships silently. Bisect (Section 4) to find the
culprit, then fix the culprit — the pin only moves once the fix is confirmed
correct on its own terms.

**Leaf C — the pin never matched.** This is the branch the original
2026-08-10 postmortem's decision tree was missing entirely, and it is checked
**before** any bisecting: run the regen block at the commit that introduced
the pin (`origin <value>` finds it; `verify-endpoint <that sha>` measures
it). If it already disagreed with its own recorded value at the moment it was
written, no amount of bisecting the commits since will explain anything —
you would be bisecting a range that was never good at either end, exactly
what happened in Section 4's own history (see the "premise was wrong" note in
`documentation/archive/superpowers/plans/2026-08-10-golden-master-and-at-rest-plan-data-migration.md`).
Fix: correct the constant, and write in the changelog entry that this is a
correction of a stale pin, not a description of any engine change.

### 3. Leaf A / Leaf C — regenerate with provenance

```
# write a real justification first, e.g. to a scratch file:
#   - what changed (fixture edit, or the specific commit/constant)
#   - why the new number is right
#   - old value -> new value
py -3.14 tools/regen_golden_master.py regen --reason path/to/reason.txt
```

This is the **only** supported way to move the pin. It:

1. Refuses without `--reason`, and refuses if the reason file is empty, too
   short, or a recognizable placeholder ("TODO", "n/a", etc.) — see
   `tools/regen_golden_master.py`'s `_validate_reason`.
2. Recomputes the values by invoking the test file's own `__main__` regen
   block (never a separate reimplementation of the measurement).
3. Rewrites `PINNED_TERMINAL_NW` / `PINNED_LIFETIME_TAX` **and** the
   machine-checked provenance line directly above them (dated today, bound to
   the new values) in one edit.
4. Prepends a dated entry to `documentation/reference/GOLDEN_MASTER_CHANGELOG.md`.

**This is enforced, not just polite.** `tests/test_golden_master_pin_provenance.py`
fails the suite if the pin constants and the provenance line's recorded values
ever disagree, or if the provenance date doesn't match the changelog's newest
entry — so hand-editing the two constants directly (bypassing this tool)
turns the suite red rather than silently succeeding. See that file's
docstring for the three specific checks and the defect-planting evidence in
`.superpowers/sdd/task-4-report.md`.

### 4. Leaf B — bisecting for a real regression

**Measure the "good" endpoint before you bisect against it.** `git bisect`
never re-tests the endpoint you hand it as good — if that commit was already
bad, the entire search range is bad and bisect will hand back a plausible-looking
but meaningless answer. This is exactly what happened in the 2026-08-10
postmortem: the "good" endpoint (`531c883`) was itself already producing the
wrong number, so the bisect result (`355564d`) was noise.

```
# 1. Find a candidate good endpoint (an older commit you believe still held
#    the pin) and verify it BEFORE trusting it as bisect's "good":
py -3.14 tools/regen_golden_master.py verify-endpoint <candidate-good-sha>
# Only proceed if this prints "PIN HELD". If it says "PIN DID NOT HOLD",
# that commit is not a valid bisect endpoint -- go further back and
# verify again. Do not guess; verify.

# 2. Bisect for real, using the verified-good sha:
git bisect start main <verified-good-sha>
git bisect run bash -c '
  RETIREMENT_SYSTEM_DISABLE_LIVE_PRICE_PROVIDERS=1 py -3.14 -m pytest \
    "tests/test_frozen_sample_plan_golden_master_regression.py::FrozenSamplePlanGoldenMasterTests::test_frozen_plan_dollar_figures_are_exact" \
    -q >/dev/null 2>&1
'
git bisect reset
git status --porcelain   # must be clean; the run may have mutated input/
```

3. Read the culprit commit and decide whether the change is a real
   regression (stop, fix it, do not regen here) or was in fact intentional
   after all (re-read Section 2 — you may be looking at Leaf A, not Leaf B).

### 5. Trap #2 — finding the pin's true origin commit

`git log -S<value>` can name the **wrong** origin commit if a file rename
happened somewhere in the value's history: a rename makes the value look
"newly added" in the rename commit even though it existed before, and plain
`-S` (without `--follow`) stops looking past the rename. This happened in the
2026-08-10 investigation: a rename in `56c457a` made `git log -S` miss the
value's real origin.

```
py -3.14 tools/regen_golden_master.py origin 5824239.30
```

This always runs `git log --follow -S<value>` against the pin file, so
renames in the file's history do not truncate the result.

### 6. After any leaf: confirm the gate is green and provenance is consistent

```
RETIREMENT_SYSTEM_DISABLE_LIVE_PRICE_PROVIDERS=1 py -3.14 -m pytest \
  tests/test_frozen_sample_plan_golden_master_regression.py \
  tests/test_golden_master_pin_provenance.py -q -p no:randomly
```

Both files must pass. If the provenance test fails, you (or a colleague)
edited a pin constant by hand — go back to Section 3 and use the tool.

### See also

- `tools/regen_golden_master.py` — the tool this runbook drives.
- `tests/test_golden_master_pin_provenance.py` — the test-enforced gate.
- `documentation/reference/GOLDEN_MASTER_CHANGELOG.md` — the record of every pin move
  and why.
- `documentation/CONTRIBUTING.md`, "Golden master maintenance" — links back here.
- `documentation/archive/superpowers/plans/2026-08-10-golden-master-and-at-rest-plan-data-migration.md`,
  "Phase 1" — the postmortem this runbook is built to prevent repeating.

## 7. Monarch manual run

New in this runbook (no earlier document held it). The nightly scheduled tasks import at 03:00 and extract at
03:30, so each night's import consumes the previous night's extract. A manual run closes that gap. It takes about a
minute and runs headless on the saved Monarch browser session.

1. Extract, from the repository root:

   ```powershell
   powershell -File "Monarch Extractor\run_monarch.ps1"
   ```

   This exports "This year" transactions and the account balances, and writes the balances into the trends store.
   It needs a valid saved session in `Monarch Extractor/monarch-browser`. If the session has expired, run
   `python "Monarch Extractor/monarch_extract.py" --login` and sign in yourself at the keyboard.

2. Import into the active plan:

   ```powershell
   python tools/monarch_autoimport.py --base-dir . --force
   ```

   This moves pending events into the active plan's `ytd_transactions`, imports balances and applies the
   reconciliation. `--force` runs even when the in-app auto-update switch is off.

The import goes into the **active** plan, which may be a saved plan outside the repository; the registry in
`local_state/app.db` says which (`src/active_plan.py`, `plan_path_for_workspace`). A `plan.rpx` in the repository
root can be a stale copy, so never verify an import against it. While a demo plan or a saved case is active, both the
nightly job and "Import now" skip with `skip_reason: "not_user_plan"` (exit code 1, events stay pending): switch back
to your own plan and run the import again.

To check an import, read the plan file read-only and compare each Monarch id's category in the day's raw export
(`Monarch Extractor/raw/monarch-*.csv`) with `ytd_transactions`. Retirement, brokerage and HSA accounts are skipped
by design, so their rows are expected to be missing. The scheduled tasks are registered by
`tools/launchers/register_monarch_autoimport_task.ps1`. Recent fixes are in the
`documentation/reference/release_notes/2026-1*-monarch-*.md` notes.

## 8. Entry points

Every way to start a program or run an operator command. `tests/test_documentation_freshness_regression.py`
fails when a launcher or a subcommand exists that this runbook or the root `README.md` does not name, so add a row
here when you add one. On the server `$PY` is the runtime's Python (section 3).

| Entry point | What it does |
|---|---|
| `launchers/START_APP.bat` or `python main.py` | Opens the planner (README "Running the app") |
| `launchers/CREATE_ALL_SHORTCUTS.bat` | The master script: recreates every desktop shortcut (planner, Reset Local Mode, Financial Insight, Admin, Update Retirement Server, Financial Insight Restart and Stop Server, Remote User, Remote Admin) by running `tools/INSTALL_DESKTOP_ICON.py`. Safe to run again |
| `launchers/BUILD.bat` | Rebuilds the standalone exe and backs the project up (equivalent to `python build.py`) |
| `launchers/START_ADMIN_APP.bat` or `python -m admin_app` | Opens the Admin app |
| `launchers/START_TRENDS_APP.bat` (or `START_TRENDS_APP.ps1`) or `python financial_trends_reporter/main.py` | Opens the Financial Insight app |
| `launchers/RESTART_INSIGHTS.bat` | Restarts the always-on Financial Insight server (same as the "Financial Insight - Restart Server" shortcut) |
| `launchers/open_remote.ps1 -Role user\|admin` (`OPEN_REMOTE_USER.bat`, `OPEN_REMOTE_ADMIN.bat`) | Opens the remote server's sign-in page (`/login`) or Admin console (`/gateway/admin`). The https address comes from `-Origin`, `RETIREMENT_REMOTE_ORIGIN`, `local_state\remote_origin.txt`, or the server's `gateway.json`, else it asks once and saves it. `-Reset` (the **Retirement Planner - Change Server Address** shortcut) asks again and replaces a wrong saved address |
| `launchers/reporter_startup_task.ps1` | Registers (`-Install`), removes (`-Remove`) or runs (`-Run`) the "RetirementReporterStartup" scheduled task that starts the Financial Insight server and re-applies Funnel |
| `launchers/register_trends_report_task.ps1` and `launchers/register_trends_server_task.ps1` | Register or remove the Financial Insight log-append task and the always-on server task (`-Action Register` or `Unregister`) |
| `launchers/stop_trends_server.ps1` | Stops the Financial Insight server (run at the PC) |
| `launchers/start_trends_server.ps1` | Starts the always-on Financial Insight server hidden, or restarts it with `-Restart` (section 2) |
| `tools/launchers/repoint_scheduled_tasks.ps1 -Old <old folder> -New <new folder> [-Apply]` | After the workspace folder is renamed, re-points Windows scheduled tasks and Claude scheduled jobs from the old path to the new one (dry run without `-Apply`). `python tools/bump_version.py <N> --rename-folder --apply` runs it for you; a task registered from an admin prompt or with a stored password is listed with the registration script to re-run in an elevated PowerShell |
| `& $PY -m src.gateway.ops health --config gateway.json` | Prints the gateway's disk and health report |
| `& $PY -m src.gateway.service debug --config gateway.json` | Runs the gateway in the console until Ctrl+C, for troubleshooting instead of the service (the service itself uses `run`, which only the Windows service manager calls) |

The other operator commands (`src.gateway.ops` backup-key, key, backup, restore, migrate-all, funnel and power;
`src.gateway.service` install, remove, start, stop and status; `src.gateway.cli` create-admin and break-glass;
`python -m admin_app create-admin`) are shown where they are used in sections 2 and 3.

## 9. Backup and restore drill

Source: system review 2026-11-28, W4-09 (written 2026-11-30).

There are three backups. The restore drill for all three is an automated test,
`tests/test_backup_restore_drill_integration.py`, so it runs on every PR and nightly. It works only on copies built
from the fictional frozen fixture (`tests/fixtures/csv_exchange/sample_plan_frozen/`) in temporary folders. It never
reads a real plan file, `local_state\`, the OneDrive folder or a real key or passphrase.

| Backup | Tool | What it holds | Where it goes |
|---|---|---|---|
| Desktop plan auto-backup | the planner (`/api/plan/backups/run`, `src/local_backup_scheduler.py`) | A copy of the active plan file, taken with the SQLite backup API; its SHA-256 is recorded in `local_state\app.db` | `saved_plans\auto_backups\` by default (same disk), newest 7 kept |
| Project backup | `python tools/backup_to_onedrive.py` (also run by every `python build.py`) | Code and tooling only by default. With `--include-data`, also plan files, `local_state\`, `input\` and Financial Insight logs, as one encrypted `.zip.enc` (scrypt and AES-256-GCM, passphrase) | `RP_BACKUP_DIR`, then `<OneDrive>\Retirement Planning\Backups`, then `%USERPROFILE%\RetirementPlannerBackups`; newest 10 of each kind kept |
| Gateway data backup | the gateway (`src.gateway.ops backup run`) | Every user's `app.db`, plan files and insight files, plus `gateway.db`, as an encrypted `.rpbak` (key file) | The gateway backup folder (section 3.4) |

### What the drill verifies (2026-11-30, all passing)

- **The overrides are real.** The drill first runs the project backup with `--source` and `--dest` while
  `PROJECT_ROOT`, `RP_BACKUP_DIR` and `OneDrive` point at sentinel folders. Nothing is read from or written to those
  folders.
- **Desktop auto-backup:** the backup copy matches the SHA-256 recorded for it. Copied to a fresh folder, it opens
  as a plan and holds the same rows in every table (count and content hash). A damaged copy no longer matches the
  recorded hash.
- **Project backup with data:** the archive has no readable plaintext. `--verify` passes. `--decrypt`, then
  unzipping into a fresh folder, gives a plan that opens with the same row counts and content hash. The golden-master
  measurement run on the restored plan gives exactly the pinned figures (terminal net worth 4,189,206.24, lifetime
  tax 830,452.61), and `python tools/regen_golden_master.py measure` on the fixture reports MATCH.
- **Gateway backup:** `verify_archive` passes, and `restore_user` into a fresh data root gives a plan with the same
  row counts and content hash.
- **Failure paths.** Each of these is refused, with no output file and no change to the live plan:
  - a corrupt archive (one byte flipped);
  - a truncated archive (an interrupted copy);
  - a wrong passphrase or a wrong key.

  A backup interrupted while it is written (an error, or Ctrl+C) leaves neither an archive nor a `.tmp` or
  `.partial` file.

### Fixed during the review

- `tools/backup_to_onedrive.py` had no way to point it at another folder from the command line. `--source` and
  `--dest` now do that.
- A data backup copied a live plan file byte for byte. A plan file runs in WAL mode, so the copy could miss the
  newest changes or be torn. Each SQLite file is now archived as a backup-API snapshot.
- A plain (unencrypted, code-only) backup included `plan.rpx-wal`, `plan.rpx-shm` and `app.db-wal`. These hold
  recent plan pages, so plan data could leave the machine unencrypted. They are now excluded.
- Code-only and data backups were pruned together. Ten builds deleted the only encrypted data backup. Each kind
  now keeps its own newest 10.
- A project backup was never read back. Each archive is now verified (decrypted, every member CRC-checked) before
  it is accepted, and `--verify <file>` checks any old one.
- Ctrl+C during a backup left a `.tmp` file. It is now removed.
- A file that could not be read (locked) was skipped silently, and the run still said "complete". It now ends
  with a WARNING and a count.

### Restore procedure

Always restore into a new folder first and check the result before anything replaces the live plan. Close the
planner (and the Financial Insight app) before you swap a plan file.

**Project backup (`retirement_v10_<stamp>.zip.enc`):**

1. Pick the newest archive in the backup folder (or the one from before the problem).
2. Check it: `python tools/backup_to_onedrive.py --verify <archive>` and type the passphrase. "Verify FAILED"
   means a wrong passphrase or a damaged file; try the next older archive.
3. Decrypt it to a local folder that is **not** synced: `python tools/backup_to_onedrive.py --decrypt <archive>
   C:\Restore\backup.zip`.
4. Unzip `C:\Restore\backup.zip` into a fresh folder, for example `C:\Restore\unpacked\`.
5. Rename the live plan file aside (for example `plan.rpx` to `plan.rpx.before-restore`), with its `-wal` and `-shm`
   files if present. Copy the restored `plan.rpx` into its place. Copy `local_state\` only if that is what you lost.
6. Start the planner, open the plan, and check that the household, accounts and a projection look as expected.
7. Delete `C:\Restore\`: it holds your data unencrypted.

**Desktop auto-backup (`saved_plans\auto_backups\*.rpx`):**

1. `python tools/plan_backups.py verify` checks every recorded backup: its SHA-256 against the one recorded when
   it was made, SQLite `integrity_check`, and that it is a plan file. `list` shows them, newest last.
2. `python tools/plan_backups.py restore <backup file> C:\Restore\plan` copies a verified backup into a new
   folder as `plan.rpx` and checks the copy. It refuses a damaged backup or a folder that is not empty, and it
   never touches the live plan.
3. Close the planner. Rename the live plan file aside, as in step 5 above, and copy the restored `plan.rpx` into
   its place under the live name.
4. Start the planner and check the plan, as in step 6 above.

To keep a copy of one auto-backup off this disk, `python tools/plan_backups.py encrypt <backup file> --dest
<folder>` writes an encrypted, verified `<name>.zip.enc` (the project-backup format, so
`backup_to_onedrive.py --verify` and `--decrypt` open it). The weekly task below already includes the whole
`saved_plans\` folder.

**Gateway backup:** follow section 3.4 ("Restore one user").

### Weekly encrypted data backup (owner step)

Registered once by the owner; nothing in the repository registers it. Run in your own, non-elevated PowerShell
from the repository folder:

```
powershell -ExecutionPolicy Bypass -File tools\register_weekly_backup_task.ps1 -Also <path of the active plan>
```

- It asks for the backup passphrase twice (12 characters or more). The passphrase is stored only as a DPAPI blob
  for your Windows account at `%LOCALAPPDATA%\RetirementPlanner\weekly_backup_passphrase.dpapi`, outside the
  repository. Write the passphrase down and keep it offline with the gateway's key copy: without it the archives
  cannot be opened.
- `-Also` adds a plan file kept outside the repository folder, such as the active plan in your user profile (the
  plan switcher shows its path). Separate several with commas. The repository's `local_state\`, `input\`,
  `saved_plans\` and plan files are always included.
- Options: `-DayOfWeek` (default Sunday), `-At` (default 03:00), `-Destination` (default `RP_BACKUP_DIR`, then
  `OneDrive\Retirement Planning\Backups`), `-RunNow` (one run straight away), `-Unregister` (removes the task and
  the stored passphrase).
- Each run (`tools\run_weekly_backup.ps1`) writes one `.zip.enc` with `--include-data --fail-on-unreadable`,
  passes the passphrase on standard input, reads the new archive back with `--verify`, and appends one line to
  `%LOCALAPPDATA%\RetirementPlanner\weekly_backup.log`. The task's Last Run Result is 0 when the backup was
  written and verified, 3 when some files could not be read (the archive is kept), 4 when verification failed,
  1 or 5 for other failures.
- The task runs only while you are signed in (DPAPI needs your logon). A missed run starts at the next sign-in.

Check after registering: run it with `-RunNow`, then confirm the log says `OK` and that
`python tools/backup_to_onedrive.py --verify <newest .zip.enc>` passes with your passphrase.

### Gaps left open (follow-ups)

- Desktop auto-backups themselves still sit on the same disk as the plan, unencrypted. The weekly task carries
  an encrypted copy of them off the machine, and `plan_backups.py encrypt` does it for one file on demand.
- If the project-backup passphrase is lost, the archives cannot be opened, and there is no recovery. Keep it
  with the gateway's offline key copy.
- A hand-run `backup_to_onedrive.py` still exits 0 when a file could not be read (with a WARNING), so a build's
  backup never fails the build. `--fail-on-unreadable` (the weekly task uses it) makes it exit 3.
- The drill restores on the same machine. A restore of `gateway.db` on a rebuilt machine (DPAPI) is still only the
  manual procedure in section 3.4.

## 10. Release signing and verification

Source: system review 2026-11-28, W4-08 (written 2026-11-30).

**What every build carries.** `python build.py` writes `dist\retirement_planner\SHA256SUMS.txt`: the SHA-256 of
every file in the bundle. CI checks it after the smoke test. The release workflow also writes `SHA256SUMS.txt` for
the release zip. The bundle is not UPX-packed, so the bytes that are hashed and signed are the bytes that run.

**How a release is made.** `.github/workflows/release.yml` runs when you push a tag `v<version>`, or by hand from
the Actions tab. It does the following, in order:

1. builds from the hash-locked `requirements-build.lock`;
2. smoke-tests the executable;
3. checks the manifest;
4. zips the bundle;
5. signs it with a GitHub artifact attestation;
6. creates a **draft** GitHub release.

Nothing is published until you open the draft, read it and choose Publish. The attestation is Sigstore
keyless signing through the workflow's own identity. There is no private key, certificate or secret in the
repository, and none is needed.

**Owner steps.**

- **Attestations need a public repository.** On a private repository they need GitHub Enterprise Cloud, so the
  workflow skips that step there and logs a notice. Once the code is published as a public repository (P-01),
  attestations run with no further setup.
- **Optional Authenticode signing.** This removes the Windows SmartScreen "unknown publisher" warning, and it
  needs a code-signing certificate that you buy (from any public CA, or Azure Trusted Signing). The workflow's
  signing step runs only when both of these repository secrets exist, and is skipped otherwise:
  - `AUTHENTICODE_PFX_BASE64`: the `.pfx` file, base64-encoded;
  - `AUTHENTICODE_PFX_PASSWORD`: its password.

  Add them under Settings → Secrets and variables → Actions. Never commit the certificate or its password.

**Verifying a download.**

```powershell
Get-FileHash -Algorithm SHA256 retirement_planner-<version>-win64.zip   # compare with SHA256SUMS.txt from the same release
gh attestation verify retirement_planner-<version>-win64.zip --repo <owner>/<repository>   # public repository only
```

After unzipping, `python tools/release_manifest.py verify retirement_planner\SHA256SUMS.txt` (from a checkout)
checks every file in the bundle. Git Bash's `sha256sum -c SHA256SUMS.txt` reads the same format.
