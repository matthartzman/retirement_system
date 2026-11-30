> Archived 2026-11-30 (system review 2026-11-28 follow-up 14). This was `input/demo/README.md`, the last README
> outside the repository root after W1-03. Its "edits made during a demo" section describes the old
> `local_state/demo_plan/` slot; the demo is now its own plan file, `demo.rpx`, seeded from
> `src/reference/demo_seed.rpx` (see `README.md` and `tests/test_demo_plan_open_restore.py`). The fictional
> household and the "every figure is invented" rule below still describe the files in `input/demo/`.

# Demo Plan Data (#240): source files and format notes

Fictional household — **Alex & Morgan Rivera**, Illinois — sized to exercise the
core engine end-to-end and safe to show to prospects, colleagues, or on a
screen share.

**Every figure in these files is invented.** No date of birth, income, Social
Security estimate, annuity contract, holding lot, account balance, note
receivable, property value, budget amount or budget-line name, target
allocation, bank/card account name, vendor name, or spending category in this
folder is copied from the advisor's own plan. Illinois is retained as the
residence state on purpose: the engine models a state estate tax for Illinois
and New York, and Illinois is what makes the Estate Plan / Credit Shelter
Trust / State Residency sheets meaningful in a demo. Statutory constants that are the same for everyone
(Medicare Part B/D/G premiums, HSA and 401(k) limits, SS wage base, federal and
Illinois estate exemptions, gift exclusion) are also shared, as they should be.

## The fictional household

| | Alex | Morgan |
|---|---|---|
| Born | 1966 | 1967 |
| Retires | Jul 2029 | Jan 2030 |
| Plan horizon to age | 90 | 93 |
| Social Security claim age | 67 | 70 |
| PIA at FRA | $3,600/mo | $2,900/mo |

Roughly $5.1M invested across IRA / 401(k) / Roth / trust / HSA, a $950K home
with a $412.5K mortgage, a $320K private note receivable, four deferred
annuities, and $132K of core spending. The plan is comfortably funded across
2026-2060, so every sheet renders sensible numbers.

## To use it

In the app: the **Welcome** page's **Open Demo Plan** button (it is not on the Data & Maintenance page). That backs up
your real plan (DB + `client_data.csv` + the budget recovery seed)
automatically, applies these files, and **Open Current Plan** restores it. The
backup file's existence is the source of truth for whether a demo is active, so
a crash or restart cannot clobber it.

To bring the files in by hand instead, use **Settings → Data & Maintenance → CSV backup → Import from folder** and pick this folder. The app previews first and changes nothing until you confirm; back up your own plan first. Copying files over `input/*.csv` does nothing: the app does not read them.

### Edits made during a demo are kept

The files in this folder are the **seed**, not the working copy. Whatever you
edit while the demo is open is captured into a persistent slot
(`local_state/demo_plan/`) the moment you click **Open Current Plan**, and
**Open Demo Plan** loads from that slot the next time, file by file, falling
back to the seed here for anything the slot doesn't have yet. `input/demo/`
itself is never written to by the app.

Click **Reset Demo to Defaults** (next to Open Demo Plan, only reachable from
your real plan — never while the demo is open) to delete the slot and go back
to exactly what ships in this folder.

On desktop, **Save Plan As** also works on a demo (it snapshots whatever is
currently loaded) if you want a separate named `.rpx` copy rather than the one
auto-kept slot.

## What is here, and why

- **Every file the demo swaps has a counterpart in this folder.** That is
  `plan_data_registry.FLAT_PLAN_DATA_CSV_FILES` + `YTD_PLAN_DATA_FILES` +
  `demo_plan_service.TEXT_BACKUP_FILES`. A file missing from here is *not*
  replaced, so your real one stays live for the whole demo —
  `test_demo_covers_every_file_open_demo_plan_applies` fails the build if the
  set ever drifts.
- `client_spending_budget.recovery_seed.csv` is here because
  `spending_tracker.load_unified_budget()` silently merges the seed into the
  budget whenever the category rows total zero. With the real seed still on
  disk that merge would pull your own annualized actuals into the demo's
  budget, so demo mode swaps it too and restores it from its own text backup.
- `ytd_blend_enabled` is **FALSE** here on purpose. The YTD files *are* swapped
  (#248), but the blend stays off so the demo's current-year projection is
  driven by the demo's own figures rather than a partial year of transactions.
- The sectioned household files (`client_data.csv` and its parts) are read once through
  the `csv_exchange` importer into a demo plan file when the demo opens; nothing writes them.
  There are no JSON/YAML companions.

`tests/test_demo_plan_data_is_fictional.py` fails the build if any of this data
ever starts matching the live plan again.
