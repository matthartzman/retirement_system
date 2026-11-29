// Results Explorer run in vm sandboxes: the index and sheet loaders (dashboard.js and
// dashboard_decomp_detailed_results.js) and the table/chart helpers in reports_ui.js. Replaces the
// source-text checks in tests/test_detailed_results_ui_functional.py (R1128-CODE-03).
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const JS = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "frontend", "js");
const noop = () => {};

// The dashboard sandbox with the network and the re-render calls stubbed: `api` records each request
// and answers with `reply(url, opts)`.
function dashboard(reply) {
  const sb = loadDashboardSandbox();
  const requests = [];
  sb.api = async (url, opts) => {
    requests.push({ url, timeoutMs: opts && opts.timeoutMs });
    return reply(url, opts);
  };
  for (const name of ["renderMain", "renderSteps", "startDetailedResultsProgress", "stopDetailedResultsProgress",
    "renderDetailedResultsProgressTick", "chooseDefaultDetailedSheet"]) sb[name] = noop;
  const state = (expr) => vm.runInContext(expr, sb);
  return { sb, requests, state };
}

describe("loaders", () => {
  test("the index loads from /api/detailed-results?index=1 with a 30 s timeout", async () => {
    const { sb, requests, state } = dashboard(() => ({ success: true, sheets: [] }));
    await sb.loadDetailedResults(true);
    assert.deepEqual(requests, [{ url: "/api/detailed-results?index=1", timeoutMs: 30000 }]);
    assert.equal(state("detailedResultsLoading"), false);
    assert.equal(state("detailedResultsIndexInFlight"), null);
  });

  test("a sheet loads on demand, with a shorter timeout for the chart and allocation pages", async () => {
    const { sb, requests } = dashboard((url) => ({ success: true, sheet: { name: url, sections: [] } }));
    await sb.loadDetailedResultSheet("Chart Dashboard");
    await sb.loadDetailedResultSheet("Asset Allocation");
    await sb.loadDetailedResultSheet("Cash Flow");
    assert.deepEqual(requests, [
      { url: "/api/detailed-results?sheet=Chart%20Dashboard", timeoutMs: 20000 },
      { url: "/api/detailed-results?sheet=Asset%20Allocation", timeoutMs: 30000 },
      { url: "/api/detailed-results?sheet=Cash%20Flow", timeoutMs: 60000 },
    ]);
    await sb.loadDetailedResultSheet("Cash Flow"); // cached: no second request
    assert.equal(requests.length, 3);
  });

  test("a request in flight is shared, and a superseded response is dropped", async () => {
    const pending = [];
    const { sb, requests, state } = dashboard(() => new Promise((resolve) => pending.push(resolve)));
    const a1 = sb.loadDetailedResultSheet("A");
    const a2 = sb.loadDetailedResultSheet("A");
    assert.equal(requests.length, 1); // the second call joins the first request
    const b = sb.loadDetailedResultSheet("B", true);
    assert.equal(requests.length, 2);
    pending[0]({ success: true, sheet: { name: "A" } });
    pending[1]({ success: true, sheet: { name: "B" } });
    // Sheet B was asked for after A, so A's answer is stale: nothing is returned or cached for it.
    assert.ok(!(await a1));
    assert.ok(!(await a2));
    assert.equal(state("detailedResultSheets.A"), undefined);
    assert.equal((await b).name, "B");
    assert.equal(state("detailedResultSheetLoading"), false);
  });

  test("a timed-out chart page explains itself", async () => {
    const { sb, state } = dashboard(() => {
      throw new Error("Request timed out");
    });
    assert.equal(await sb.loadDetailedResultSheet("Chart Dashboard"), null);
    assert.match(state("detailedResultSheetError"), /^Chart Dashboard loading timed out/);
    await sb.loadDetailedResultSheet("Asset Allocation");
    assert.match(state("detailedResultSheetError"), /^Asset Allocation loading timed out/);
  });

  test("the progress text walks through the explorer's phases", () => {
    const { sb } = dashboard(() => ({}));
    assert.match(sb.detailProgressState("index", 2).detail, /Results Explorer topics/);
    assert.match(sb.detailProgressState("sheet", 4).detail, /Detecting sticky heading rows and human-readable column groups/);
    assert.ok(sb.detailProgressState("sheet", 0).pct < sb.detailProgressState("sheet", 8).pct);
  });
});

function reports() {
  const store = new Map();
  const box = {
    console,
    esc: (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;"),
    setTimeout: () => 0,
    localStorage: { setItem: (k, v) => store.set(k, v), getItem: (k) => store.get(k) ?? null },
  };
  box.window = box;
  vm.createContext(box);
  vm.runInContext(fs.readFileSync(path.join(JS, "reports_ui.js"), "utf8"), box, { filename: "reports_ui.js" });
  return { ui: box.window.RetirementReportsUI, store };
}

const cells = (...values) => ({ cells: values.map((v) => ({ v, display: String(v) })) });

describe("reports_ui helpers", () => {
  const { ui, store } = reports();

  test("money is shown rounded to thousands", () => {
    assert.equal(ui.detailCurrencyK(1234567), "$1,235K");
    assert.equal(ui.detailCurrencyK(-400), "-$400");
    assert.equal(ui.detailCurrencyK(NaN), "");
    assert.ok(ui.DETAIL_MONEY_TERMS.length > 0);
  });

  test("a row of years is picked as the sticky header and grouped as a year range", () => {
    const rows = [cells("Projection", "", "", ""), cells("Item", 2030, 2031, 2032), cells("Income", 1, 2, 3)];
    assert.equal(ui.detailHeaderRowIndex({}, rows), 1);
    assert.equal(ui.detailGroupLabel({}, ["Item", "2030", "2031", "2032"], [1, 2, 3]), "Years 2030–2032");
  });

  test("column labels are human headings, never 'Measure N'", () => {
    const rows = [cells("", "Balance")];
    assert.equal(ui.detailLabelForColumn({}, rows, [{}, {}], 1), "Balance");
    assert.doesNotMatch(ui.detailLabelForColumn({}, [], [{}, {}], 1), /Measure/);
  });

  test("the explorer nav open state is remembered", () => {
    let value;
    ui.setDetailedResultsNavOpen({ setDetailedResultsNavOpenValue: (v) => (value = v) }, true);
    assert.equal(value, true);
    assert.equal(store.get("retirementDetailedResultsNavOpen"), "1");
  });

  test("a chart dashboard page renders charts, a table page renders titled sections", () => {
    const ctx = (sheet) => ({
      getDetailedResultsData: () => ({ success: true, sheet_count: 1, sheets: [sheet] }),
      getActiveDetailedSheet: () => sheet.name,
      detailedSheetByName: () => sheet,
      cacheChart: () => "c1",
    });
    const charts = { name: "Chart Dashboard", kind: "chart_dashboard", charts: [{ type: "line", title: "Net worth", x: [2030, 2031], series: [{ label: "NW", values: [1, 2] }] }] };
    assert.match(ui.renderDetailedResults(ctx(charts)), /aria-label="Expand chart: Net worth"/);
    const table = { name: "3A. Cash Flow", row_count: 2, column_count: 4,
      sections: [{ title: "2. Income section 1 · rows 1–2", rows: [cells("Item", 2030, 2031, 2032), cells("Wages", 10, 20, 30)] }] };
    const html = ui.renderDetailedResults(ctx(table));
    assert.match(html, /<details class="detailed-result-section" ><summary><span>Income<\/span>/);
    assert.match(html, /<h3>Cash Flow<\/h3>/);
  });
});
