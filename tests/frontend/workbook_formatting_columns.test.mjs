// Settings -> Workbook Formatting: one row per Excel column. Replaces
// tests/test_workbook_formatting_column_label_truncation_regression.py, which grepped
// the JS and CSS. These run the real functions in the vm sandbox:
//   - a long column title keeps its full text in a hover tooltip,
//   - Tab / Shift+Tab on a width field jumps to the next / previous width field,
//     opening the collapsed Sheet and Table sections on the way,
//   - the page-wide Enter-to-advance handler leaves width fields alone.
// The CSS ellipsis rule itself is not asserted (it is a stylesheet detail).

import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();

describe("workbook formatting column row", () => {
  test("a long title is shown in full in the row's tooltip, escaped", () => {
    const longTitle = 'Projected after-tax "spendable" income & reserves';
    const html = sb._wfColumnHtml("Cashflow", { col: "D", title: longTitle, width: 14 });
    const escaped = "Projected after-tax &quot;spendable&quot; income &amp; reserves";
    assert.ok(html.includes(`<span class="wf-col-title" title="${escaped}">${escaped}</span>`), html);
  });

  test("a column with no title falls back to its letter", () => {
    const html = sb._wfColumnHtml("Cashflow", { col: "F", width: 9 });
    assert.ok(html.includes('<span class="wf-col-title" title="F">F</span>'), html);
  });

  test("the width input routes its keydown to the dedicated Tab handler", () => {
    const html = sb._wfColumnHtml("Cashflow", { col: "D", title: "Year", width: 8 });
    assert.match(html, /<input type="number"[^>]*data-on-keydown="wfWidthInputKeydown\(event\)"/);
  });
});

function widthInput(name, sheet, table) {
  const input = {
    name,
    focused: false,
    selected: false,
    focus() {
      this.focused = true;
      sb.document.activeElement = this;
    },
    select() {
      this.selected = true;
    },
    getAttribute: () => null,
    closest: (sel) => (sel === "details.wf-table" ? table : sel === "details.wf-sheet" ? sheet : null),
  };
  return input;
}

function keyEvent(target, key, shiftKey = false) {
  return {
    key,
    shiftKey,
    target,
    defaultPrevented: false,
    preventDefault() {
      this.defaultPrevented = true;
    },
  };
}

describe("wfWidthInputKeydown", () => {
  const sheetA = { open: true };
  const tableA = { open: true };
  const sheetB = { open: false };
  const tableB = { open: false };
  const a = widthInput("a", sheetA, tableA);
  const b = widthInput("b", sheetB, tableB);
  sb.document.querySelectorAll = (sel) =>
    sel === ".workbook-format-panel .wf-col-width input[type=number]" ? [a, b] : [];

  test("Tab moves to the next width field and opens its collapsed sections", () => {
    const ev = keyEvent(a, "Tab");
    sb.wfWidthInputKeydown(ev);
    assert.equal(ev.defaultPrevented, true);
    assert.equal(b.focused, true);
    assert.equal(b.selected, true);
    assert.equal(sheetB.open, true);
    assert.equal(tableB.open, true);
  });

  test("Shift+Tab moves back to the previous width field", () => {
    a.focused = false;
    const ev = keyEvent(b, "Tab", true);
    sb.wfWidthInputKeydown(ev);
    assert.equal(ev.defaultPrevented, true);
    assert.equal(a.focused, true);
  });

  test("at the last field Tab leaves the list normally", () => {
    const ev = keyEvent(b, "Tab");
    sb.wfWidthInputKeydown(ev);
    assert.equal(ev.defaultPrevented, false);
  });

  test("keys other than Tab are left alone", () => {
    const ev = keyEvent(a, "Enter");
    sb.wfWidthInputKeydown(ev);
    assert.equal(ev.defaultPrevented, false);
  });
});

describe("page-wide Enter-to-advance", () => {
  const field = (inWidthCell) => ({
    matches: (sel) => sel === "input,select",
    classList: { contains: () => false },
    closest: (sel) => (sel === ".wf-col-width" && inWidthCell ? {} : null),
  });
  const withEntries = (entries, fn) => {
    const saved = sb.window.RetirementNavigation;
    sb.window.RetirementNavigation = { focusableEntries: () => entries };
    try {
      fn();
    } finally {
      sb.window.RetirementNavigation = saved;
    }
  };

  test("advances from an ordinary plan field (control case)", () => {
    const el = field(false);
    const ev = keyEvent(el, "Enter");
    withEntries([el, field(false)], () => sb.moveToNextEntry(ev));
    assert.equal(ev.defaultPrevented, true);
  });

  test("defers to the width fields' own handler", () => {
    const el = field(true);
    const ev = keyEvent(el, "Enter");
    withEntries([el, field(false)], () => sb.moveToNextEntry(ev));
    assert.equal(ev.defaultPrevented, false);
  });
});
