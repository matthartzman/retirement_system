# Accessibility audit: Planner, six key pages (W2-06)

**Standard:** WCAG 2.1 AA (plus 2.5.8 target size from 2.2) | **Date:** 2026-11-29 | **Plan data:** the fictional
frozen fixture, served by `tools/e2e_server.py` | **Branch:** Wave 2 of the 2026-11-28 system review

Pages: Plan Status (Welcome), Household & People, Work Income, Spending Model, Build & Results, Data & Backups
(System Configuration). Widths 1440 and 375 px, light and dark theme. Method: a computed in-browser scan of
every visible text node (contrast against its real composited background), every form control and button
(accessible name, target size), images, landmarks and heading order; a keyboard-only Tab run; the accessibility
tree and the existing Playwright keyboard specs (`wi021-keyboard-and-navigation`, `contextual-help-panel`).
No real screen reader (NVDA or VoiceOver) was run: that is still owed.

## Summary

**Issues found:** 6 | **Critical:** 0 | **Major:** 2 (fixed) | **Minor:** 4 (3 fixed, 1 open)

## Findings

| # | Issue | WCAG | Severity | Status |
|---|---|---|---|---|
| 1 | 231 table `<select>` cells on Spending Model (and other table renderers) had no accessible name | 4.1.2, 3.3.2 | Major | Fixed: `labelTableControls` (`app_shell.js`) names every unnamed table control from its column header and row after each render; 235 of 235 named |
| 2 | Text under 4.5:1 in dark mode: plain-English box, suggested-next strip, field "i", skip link, header plan switcher, Plan Data preview note | 1.4.3 | Major | Fixed with tokens; 0 failures on all six pages, both widths, both themes |
| 3 | Section help "?" buttons were 22 x 22 px | 2.5.8 | Minor | Fixed: 24 x 24 |
| 4 | Data & Backups inputs and selects were 19 to 21 px tall | 2.5.8 | Minor | Fixed: every form control in the page is at least 24 px tall |
| 5 | Decorative "›" between spending steps read aloud and measured 2.24:1 | 1.1.1, 1.4.3 | Minor | Fixed: `aria-hidden`, muted token |
| 6 | Inline text links in tables (`link-button`) are 14 to 15 px tall | 2.5.8 | Minor | Open: allowed by the inline exception of 2.5.8; worth padding later |

## Color contrast (after the fixes)

| Check | Result |
|---|---|
| Text nodes scanned per page | about 170 to 400 |
| Failures, 1440 px, light | 0 on all six pages |
| Failures, 1440 px, dark | 0 on all six pages |
| Failures, 375 px, light and dark | 0 on all six pages |
| Token pairs (body, muted, accent, states) | 6.1:1 or better in both themes (`frontend/shared/tokens.css`) |
| Focus ring and switch tracks | 3:1 or better in both themes (`tests/frontend/focus_token_contrast.test.mjs`) |

## Keyboard

| Area | Result |
|---|---|
| Household & People, Tab from the page title | Page help, Compare & Decide, Open Build & Results, section help, then every person field in row order; each stop shows the focus ring |
| Header | Skip link first; Help button reachable at every width; Menu at 375 px opens and closes with Enter or Space |
| "?" shortcut | Opens help outside text fields only; can be switched off in the help pane (2.1.4) |
| Help sheet at narrow widths | Escape closes it and returns focus to the "?" (Playwright) |

## Screen reader (accessibility tree)

| Element | Announced as | Issue |
|---|---|---|
| Header Help | button "Help", expanded or collapsed | none |
| Phone Menu | button "Menu", controls the menu, expanded state | none |
| Person fields | text field "Full name for Daniel" and similar | none |
| Spending table selects | combo box "Category, row 1" | names are generic where the row has no text label |
| Landmarks | header, main, two asides (navigation, help), status regions | none |

## What remains

- A real screen-reader pass (NVDA on Windows) and a lay-reader task test (find help for a field, change it,
  recover from an error) are not done.
- Pages outside the six were not scanned; JS-rendered hex colors (219) still bypass the tokens and may fail in
  dark mode on pages not checked here.
