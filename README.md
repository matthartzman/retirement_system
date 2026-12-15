# Retirement Planner

Last verified: 2026-12-15
Audience: the household using the planner and its companion apps. The person who runs and maintains the install
uses `documentation/OPERATIONS_RUNBOOK.md`; developers use `documentation/CONTRIBUTING.md`.

A privacy-first retirement planning system for one household. You enter your plan, the app saves it to a plan file
on a computer you control, and it builds an Excel and HTML report package you can review with an advisor. It runs
as a desktop app on your own computer. The owner can optionally turn on **remote access** so that family members can
sign in from their own devices, in one of two ways (see "Remote access: two setups"). There is no cloud service and no
vendor account: your data stays on hardware you own.

- **Where to start:** open the app and begin on **Plan Status** (the first item
  in the left-hand menu, which shows the Welcome message), then work down the
  menu. The **Open Demo Plan** button there shows a made-up household so you
  can look around safely.
- **If a word is unfamiliar:** the plain-English **Concepts Guide** opens from
  **Settings → Data & Backups** in the app (the **Help: Concepts Guide** card). It has a page for
  every screen and a glossary, built from the same text as the help panel.

## What it does

- **Projects your whole plan year by year:** income, spending, Social Security, pensions and annuities (including
  QLACs), taxes (federal and state), Medicare and IRMAA, required minimum distributions, rental property, equity
  compensation, housing moves, insurance and estate items.
- **Models how you actually draw money down:** a fixed withdrawal order (RMDs, HSA, pre-tax, taxable, then Roth
  last), tax-loss and gain harvesting, phase-varying Roth conversions, and adoptable spending policies such as
  Guyton-Klinger and floor-ceiling.
- **Recommends what to change:** optimizers for Roth conversions, housing, charitable giving through a donor-advised
  fund, QLAC purchase, asset allocation and withdrawal sequencing, each shown as a comparison, never applied behind
  your back.
- **Stress tests what could go wrong:** market, inflation, longevity and spending shocks against your plan.
- **Tracks reality against the plan:** import transactions and balances (including from Monarch Money), reconcile
  accounts, follow year-to-date investment growth, and walk the **Year-End Transition** checklist each January.
- **Forecasts your next planned draw:** the **Draw Forecast** shows which accounts the next withdrawal comes from and
  when. The workbook has the same schedule on its Draw Forecast sheet, and the Financial Insight app shows it on a
  **Next planned draw** card.
- **Builds an advisor-ready package:** an Excel workbook, an offline HTML dashboard and an in-app results browser.

Taxes, benefit rules and reference data change every year. The planner shows plain-language **limitation notices**
where it simplifies, and it is a planning aid, not tax, legal or investment advice. `documentation/FINANCIAL_METHODS.md`
lists every method and the expert decisions behind it.

## The three apps

The system is three programs. On the owner's computer each one listens only to that computer. What can be reached
from outside the home depends on whether the owner has turned on remote access, and which kind (next section).

| App | What it is for | How to open it |
|---|---|---|
| **Planner** | Your plan: accounts, income, spending, taxes, projections and the report package | The desktop shortcut |
| **Financial Insight app** | Charts of net worth, balances and spending over time, and today's balance sheet | Its desktop shortcut |
| **Admin app** | People, sign-in, two-factor, what each person may open, the activity log and install-wide settings | The "Retirement Planner Admin" desktop shortcut |

The planner's shortcut never starts the Admin app; open it on its own when you need it. Command-line ways to start
each app are in "For the person who runs the install" below.

## Remote access: two setups

Remote access is off unless the owner sets it up. There are two kinds, and what is reachable from outside the home
differs, so know which one you have.

**Setup 1: Financial Insight only.** The owner publishes the Financial Insight sign-in through Tailscale Funnel
(an HTTPS link, no ports opened on your router). From outside the home, people can reach that sign-in and nothing
else: not the planner and not the Admin app.

**Setup 2: the multi-user server.** A small Windows service, the **gateway**, answers at one HTTPS link
(`https://<pc>.<tailnet>.ts.net/`, also through Tailscale Funnel) and everyone, the owner on a phone included, signs in
there with their own user name, password and, when required, authenticator code. What each person reaches depends on
their role:

- **Members get their own planner** over the internet, in their own workspace. If the owner copies the household plan
  into a member's workspace, that member's planner holds a real copy of it. Treat a member as someone you trust with
  the plan.
- **Viewers** (guests) see only the Financial Insight charts, view-only. Each person also gets a money view: **%** only
  (the default, so no dollar figure is sent to their device), **$** only, or **Both**.
- **Administrators** can also open the gateway's Admin console from outside the home (`/gateway/admin` on the same
  link; `launchers/OPEN_REMOTE_ADMIN.bat` opens it).
- **Isolation:** each person's work runs under its own Windows account with its own permissions, and the gateway strips
  identity and credential headers before anything reaches a worker.

Remote users can open the sign-in page from `launchers/OPEN_REMOTE_USER.bat`. The trust boundaries, controls and open
findings are in `documentation/SECURITY_MODEL.md` (section 6b covers copying a plan to a member).

## Signing in, two-factor and grants

- **On this computer** the Planner and the Financial Insight app open without a password. The Financial Insight
  app's shortcut opens it with a one-time link, so other programs on the computer cannot use it by accident.
- **The Admin app** has no password either. On the owner's computer it only answers on that computer, through its own
  shortcut. (With the multi-user server, administrators can also reach the gateway's Admin console from outside the
  home; see the previous section.)
- **From outside the home** people sign in with their own user name and password, then a second factor if one is
  required. Which apps they reach is described under "Remote access: two setups".
- **Two-factor sign-in:** when the Admin app requires it for a person, they set it up at their next sign-in with an
  authenticator app and are given recovery codes. Keep the recovery codes somewhere safe.
- **Fingerprint sign-in on a phone (passkey):** a person can set up fingerprint (or screen-lock) sign-in from their
  phone under **Fingerprint sign-in** after signing in, and add the page to the phone's home screen. Sessions still end
  after 10 idle minutes or 12 hours. The steps, and the limits (a passkey is only as strong as the phone's screen lock
  and the account that syncs it), are in `documentation/OPERATIONS_RUNBOOK.md`.
- **If a phone is lost:** an administrator removes that phone's fingerprint sign-in **and resets the person's password**
  (in the Admin app, People, the person), then resets two-factor if it was set up. Removing the passkey alone does not
  stop a saved password from signing in from that phone.
- **Grants:** each person gets access app by app. A Financial Insights grant lets them sign in to the Financial
  Insight app; the Admin app also sets whether they see dollars, percentages or both. Taking a grant away, disabling
  a person or resetting their password ends their sessions on their next click.
- **Accounts live only in the Admin app.** The Admin app will not let you disable or remove the last administrator.
  The first administrator is created by the person who runs the install.

## Running the app

Double-click the desktop shortcut (or `launchers/START_APP.bat`) to open the
planner. Everything you enter is saved automatically to the plan file on
this computer, and your plan data is never uploaded. The one exception is
market prices: in the default **LIVE** pricing mode the app looks up current
quotes from outside price services (for example Yahoo, Stooq, Nasdaq, and
Financial Modeling Prep or Alpha Vantage if you add a key), which means the
ticker symbols of your holdings, and your IP address, are sent to those
services. Choose **CACHE** or **OFFLINE** pricing mode to stop this (**Settings → Data & Backups → Open
System Configuration Console**, then the **pricing_mode** setting): OFFLINE makes no outside calls
at all and uses saved prices (or your cost basis when none exist). Use the
in-app **Build & Results** page to generate the Excel and HTML report package once your
Plan Data is complete.

## Where your data lives, and backups

- **Your plan** is one file, `plan.rpx`, in the app's folder. **Save As** writes a copy wherever you choose, and
  **Load Saved Plan** opens one. Before it replaces or clears your plan, the app keeps a dated copy beside it.
- **Settings and accounts** for the three apps are in the `local_state/` folder (`local_state/identity.db` holds the
  people, password hashes and two-factor settings). Treat this folder as private.
- **Automatic backups** of your plan go to `saved_plans/auto_backups/`. **Settings → Data & Backups** holds the
  automatic backup controls and **Export CSV backup**.
- Nothing in these folders leaves the computer unless you copy it (remote viewers see only what the Financial Insight
  app serves them, scaled to the money view they were given). The owner's encrypted full backup is described in
  the operations runbook.

## Importing and exporting CSV files

The app does not read CSV files while it runs; your plan lives in the plan file. CSV files are for bringing data in
and taking it out.

- **A whole plan:** **Settings → Data & Backups**, the **CSV backup** card: **Import from folder** shows a preview
  first and changes nothing until you confirm; **Export CSV backup** and **Export to folder** write your plan out in
  the same format. Editing a CSV file afterwards does not change your plan.
- **Transactions:** on the **Actual Spending** page (the **Income & Expense Transactions** table) use **Import
  transactions** and choose **Replace all** or **Add without replacing**. Columns:
  `Date, Merchant, Category, Account, Original Statement, Notes, Amount, Tags, Owner`. Only `Date` and `Amount` are
  required; column order and capitalization do not matter and extra columns are skipped. Every row with a valid date
  is imported, whatever the year (the Year pull-down chooses which year is shown). An optional `Monarch Id` column
  stops the same transaction being imported twice.
- **Account setup:** the app builds the account list from your imported transaction accounts; set each account's
  role and mapped investment account under **Accounts & Sources** on the same page. The export columns are
  `Account, Role, Mapped Investment Account, Prior Year End Date, Prior Year End Balance, Current Value, Current Balance, Notes`.
- **How investment growth is figured:** `current balance - prior-year-end balance - net external investment cashflow`.
  Dividends and interest count as investment growth; deposits and withdrawals count as external cashflow.

## Optional features

**Third-party import auto-update**: if another process places exported
transactions and daily account balances in a folder, this app can import new
and changed ones once a day. Turn it on from **Settings → Data & Backups**,
on the card headed **Third-party import auto-update**: check
**Enable daily auto-update**, confirm the source folder and run time, and it saves on its own,
with no separate save button. Use **Import now** on the same card any time you
want to pull in the latest files without waiting for the daily run. The
**Account Reconciliation** page (under **Track & Reconcile**) then shows the app's
account numbers beside the imported balances.

**Rental Properties**: turn on under **Settings → Plan Features** if you own
rental real estate; the **Rental Properties** page then appears in the left menu
under **Accounts & Property**.

**Financial Insight app**: a small companion dashboard that charts your
net worth and spending over time, alongside the main planner. Open it from its desktop shortcut; it opens its own
browser tab showing a running history built from the same plan data. Its
view switch has three views: **Trends** (the charts), **Snapshot** and **Projections**.
Snapshot has two tabs. **Holdings** shows today's balance sheet: your holdings at
market prices (delayed about 15 minutes, refreshed every minute while the
market is open), today's and this year's change by asset class, and net worth
after debt and estimated taxes. **Realized** lists the gains and losses on your
confirmed sales. **Projections** shows the latest plan build's Net Worth and Cash
Flow tables. A **Help** button explains each view. To have
it log a fresh snapshot automatically every weekday at 5pm instead of only
when you open it, ask the person who runs the install to register the scheduled task.

## About this package

The application package keeps top-level files sparse: documentation is under `documentation/`, program code under
`src/`, and screens under `frontend/`. Folders such as `build/`, `dist/` and `__pycache__/` are generated and can be
recreated. A clean package built by `tools/build_release_package.py` leaves out the local folders that hold your data
or settings (`.claude/`, `data/`, `input/`, `local_state/`, `output/` and `saved_plans/`): you load or create your
plan when the app runs, and reports are rebuilt on this computer.

## Privacy and what leaves the computer

- Your plan file, accounts, backups and reports stay on the computer that runs the planner. Nothing is uploaded to a
  vendor.
- **Market prices** (the only routine outside traffic) send the ticker symbols of your holdings, and your IP address,
  to the price services listed under "Running the app". **OFFLINE** pricing mode stops all of it.
- **Monarch Money import**, if you turn it on: the scheduled extractor signs in to the Monarch website
  (`app.monarch.com` and `app.monarchmoney.com`) in an automated browser, so Monarch's own web page, and whatever it
  loads, is contacted. The optional Monarch connector instead calls `api.monarch.com`. Both are authenticated with
  your own Monarch sign-in.
- **Remote access**, if you turn it on, exposes what "Remote access: two setups" describes: only the Financial Insight
  sign-in in Setup 1, and members' planners and the administrators' Admin console as well in Setup 2.
- The controls, trust boundaries and known open findings are published in `documentation/SECURITY_MODEL.md`.

## For the person who runs the install

Everything in this section is for whoever sets up and maintains the computer, not for household members.

- **Starting an app from a command line:** the planner `python main.py` (or `launchers/START_APP.bat`); the Financial
  Insight app `python financial_trends_reporter/main.py`; the Admin app `python -m admin_app` (or
  `launchers/START_ADMIN_APP.bat`).
- **First administrator:** `python -m admin_app create-admin --username NAME`, once; the Admin app will not let you disable or remove the last administrator.
- **Weekday Financial Insight snapshot:** run `launchers/register_trends_report_task.ps1` once to register the
  scheduled task.
- **Multi-user server:** backups, health reports, scheduled snapshots and upgrades are run with
  `python -m src.gateway.ops` and `python -m src.gateway.service`; the Windows administrator follows
  `documentation/OPERATIONS_RUNBOOK.md` sections 2 and 3.
- **Requirements:** Windows 10 or 11 is the supported platform (the launchers, scheduled tasks, DPAPI protection and
  the multi-user server are Windows features). The desktop window uses PyWebView; a browser/server mode also exists
  (`python main.py --mode server`). Running from source needs Python 3.11 or later and
  `pip install -r requirements.txt`; the multi-user server adds `requirements-gateway.txt` and Python 3.12 or later
  installed for all users. `launchers/BUILD.bat` (or `python build.py`) produces a one-folder executable, so a
  household computer does not need Python at all.

## For developers

```
pip install -r requirements.txt -r requirements-dev.txt
python main.py                  # desktop mode
python main.py --mode server    # browser mode on port 5050
pytest -m "not slow"            # fast test loop
npm test                        # frontend unit tests
ruff check src/ tests/
```

The repository is laid out as follows.

| Folder | Holds |
|---|---|
| `src/` | The planning engine, tax and optimization code, plan storage, the local server, the identity store and the gateway (`src/gateway`) |
| `frontend/` | The planner's screens |
| `admin_app/` | The Admin app |
| `financial_trends_reporter/` | The Financial Insight app and its server |
| `Monarch Extractor/` | The scheduled job that refreshes Monarch Money transactions and balances |
| `reference_src/` | Tax law, state tax, capital-market and mortality reference data |
| `tests/` | The pytest suite, including documentation, security and financial regression checks |
| `launchers/`, `tools/`, `scripts/` | Shortcuts, scheduled-task registration, build and release tooling |
| `documentation/` | Everything below |

## Documentation map

| Read this | If you are |
|---|---|
| This README | A household member using the apps |
| `documentation/OPERATIONS_RUNBOOK.md` | The owner or operator: yearly upkeep, remote access, the server, backups and restore, releases |
| `documentation/FINANCIAL_METHODS.md` | The owner, CPA or estate attorney: how taxes, rental property, gains and Roth conversions are treated |
| `documentation/SECURITY_MODEL.md` | An owner or auditor: trust boundaries, controls and findings |
| `documentation/DESIGN.md` | A maintainer: architecture, behaviour and API contracts |
| `documentation/CONTRIBUTING.md` | A maintainer or AI assistant: setup, tests, building, where things live |
| `documentation/DOCUMENTATION_INDEX.md` | Anyone: a generated list of every document |
