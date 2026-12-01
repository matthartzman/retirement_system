# UX inventory for W2-08 (first run, errors, empty states, validation, undo, vocabulary)

**Date:** 2026-11-29 | **Plan:** system review 2026-11-28, Wave 2 item W2-08 (finding R1128-UX-08) |
**Status of the item:** implemented 2026-11-30 (Wave 5 deferred list, item 7), all six steps below:
1. Vocabulary: the Build button is "Build"; Rebuild, Build Reports, Results Explorer, Plan Data and planning case
   are retired from planner text; Build, Plan, Results and Scenario are in the glossary; `tools/check_ui_vocabulary.py`
   refuses the retired words.
2. Errors: `showFailure(what, next, err)` / `failureText()` in `frontend/js/dashboard_decomp_save_errors.js`; the 56
   "Error..." strings go through it, and the lint refuses a new one.
3. Empty states: `emptyStateHtml(sentence, action)`; 21 empty tables carry one sentence and one action.
4. Inline validation: required fields check themselves on leaving (`validateFieldOnBlur`), in the Field error style.
5. First run: `frontend/js/dashboard_decomp_first_run.js`, a three-step start shown once for a plan missing household facts.
6. Undo: `frontend/js/dashboard_decomp_field_undo.js` and the header's "Undo last change".
Server-side messages in `src/` still say "Plan Data" in places (97 matches, not linted); a later change can carry the
vocabulary there.

The plan asks each W2-08 topic to start with a short inventory before anything is designed. Counts are from
the planner's `frontend/js` on the Wave 2 branch (source scan) and the live app on the fictional fixture.

| Topic | What exists today | Size | Gap for a lay reader |
|---|---|---|---|
| First-run path | Welcome page (now two primary actions plus "More plan actions", W2-03), a "Recommended workflow" card grid, `firstRunChecklistHtml` (checklist of missing facts), help pane open by default (W2-01) | 1 page, 1 checklist | No guided first visit: a new household lands on Welcome with five explanation cards and must pick a page. The checklist is below the fold |
| Error messages | `showMessage(..., "error")` calls; strings starting "Error" | 106 calls, 56 "Error..." strings | Many repeat the raw exception (`"Error loading local database: " + e.message`); few say what to do next |
| Empty states | "No ... yet / found / saved / available" strings | 13 | Most tables render an empty grid with no sentence; the 13 that exist rarely offer the action that fills them |
| Inline validation | `aria-invalid` set in JS; the field-level validation Playwright spec (`wi020`) | 6 uses | Validation runs on save for most pages; only a few fields mark themselves invalid as you leave them |
| Undo / revert | "undo" or "revert" in the code (mostly "revert to saved" buttons on tables and the session-changes log) | 130 mentions | No single "undo last change"; page reload buttons discard all unsaved edits on that page |
| Vocabulary | "Build Reports" 14, "Rebuild" 14, "Build & Results" 7, "Results Explorer" 5, "Scenario" 125, "Case" 336, "Plan Data" 28 | | Two words for one idea in each pair: Build Reports / Rebuild; Scenario / Case; Plan Data / plan |

## Proposed order (not started)

1. Vocabulary first, because it changes copy everywhere else: pick "Build" (verb) and "Results" (place),
   "Scenario" for what-if cases, "plan" for the saved data; add them to the glossary; a lint that refuses
   the retired words in user-facing text.
2. Error messages: one helper that takes what happened and what to do, and never shows a raw exception
   alone; rewrite the 56 "Error..." strings through it.
3. Empty states: one sentence and one action for every table that can be empty.
4. Inline validation on leaving a field for the required fields of the pre-build pages, using the Field
   component's error style from the Design System.
5. First run: a three-step start (who is in the household, income, spending) shown once, then the
   normal Welcome.
6. Undo: an "Undo last change" for field edits, built on the session-changes log that already exists.

Each step is moderate in size; steps 1 and 2 touch many files and should run as their own change with a
Playwright pass of the pages they touch.
