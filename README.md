# Retirement Planner

Last verified: 2026-11-28
Audience: the household using the planner and its companion apps. The person who runs and maintains the install
uses `documentation/OPERATIONS_RUNBOOK.md`; developers use `documentation/reference/CONTRIBUTING.md`.

A local-only retirement planning workspace. You enter your plan, the app saves
it to a plan file on this computer, and it builds an Excel and HTML report package
you can review with an advisor.

- **Where to start:** open the app and begin on **Plan Status** (the first item
  in the left-hand menu, which shows the Welcome message), then work down the
  menu. The **Open Demo Plan** button there shows a made-up household so you
  can look around safely.
- **If a word is unfamiliar:** the plain-English **Concepts Guide** opens from
  **Settings → Data & Backups** in the app (the **Help: Concepts Guide** card). It has a page for
  every screen and a glossary, built from the same text as the help panel.

## The three apps

The system is three separate programs. Each runs on this computer and listens only to this computer unless the
owner has set up remote access.

| App | What it is for | How to open it |
|---|---|---|
| **Planner** | Your plan: accounts, income, spending, taxes, projections and the report package | The desktop shortcut, or `launchers/START_APP.bat`. A developer can also run `python main.py` |
| **Financial Insight app** | Charts of net worth, balances and spending over time, and today's balance sheet | `python financial_trends_reporter/main.py` from this folder, or its desktop shortcut |
| **Admin app** | People, sign-in, two-factor, what each person may open, the activity log and install-wide settings | The "Retirement Planner Admin" desktop shortcut, or `admin_app/launchers/START_ADMIN_APP.bat` (`python -m admin_app`) |

The planner's shortcut never starts the Admin app; open it on its own when you need it.

## Signing in, two-factor and grants

- **On this computer** the Planner and the Financial Insight app open without a password. The Financial Insight
  app's shortcut opens it with a one-time link, so other programs on the computer cannot use it by accident.
- **The Admin app** has no password either. It only answers on this computer, through its own shortcut.
- **From outside the home** (a phone on mobile data, for example) only the Financial Insight app can be reached, and
  only when the owner has turned on remote access. There every person signs in with their own user name and password.
- **Two-factor sign-in:** when the Admin app requires it for a person, they set it up at their next sign-in with an
  authenticator app and are given recovery codes. Keep the recovery codes somewhere safe. If a phone is lost, an
  administrator resets two-factor in the Admin app.
- **Grants:** each person gets access app by app. A Financial Insights grant lets them sign in to the Financial
  Insight app; the Admin app also sets whether they see dollars, percentages or both. Taking a grant away, disabling
  a person or resetting their password ends their sessions on their next click.
- **Accounts live only in the Admin app.** The first administrator is created once with
  `python -m admin_app create-admin --username NAME`. The Admin app will not let you disable or remove the last
  administrator.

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
- Nothing in these folders leaves the computer unless you copy it. The owner's encrypted full backup is described in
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
net worth and spending over time, alongside the main planner. Run it with
`python financial_trends_reporter/main.py` from this folder; it opens its own
browser tab showing a running history built from the same plan data. Its
**Current Snapshot** switch shows today's balance sheet instead: your holdings at
market prices (delayed about 15 minutes, refreshed every minute while the
market is open), today's and this year's change by asset class, and net worth
after debt and estimated taxes. To have
it log a fresh snapshot automatically every weekday at 5pm instead of only
when you open it, run
`financial_trends_reporter/tools/launchers/register_trends_report_task.ps1`
once to register the scheduled task.

## About this package

The application package keeps top-level files sparse: documentation is under `documentation/`, program code under
`src/`, and screens under `frontend/`. Folders such as `build/`, `dist/` and `__pycache__/` are generated and can be
recreated. A clean package built by `tools/build_release_package.py` leaves out the local folders that hold your data
or settings (`.claude/`, `data/`, `input/`, `local_state/`, `output/` and `saved_plans/`): you load or create your
plan when the app runs, and reports are rebuilt on this computer.
