// The single-symbol live pricing tester, in the planner (dashboard_decomp_holdings.js) and the Admin app
// (admin.js): the request it sends, the provider trace it renders and the messages it shows. Replaces the
// source greps in tests/test_pricing_symbol_tester_functional.py.
import { test, before } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const TRACE = {
  symbol: "VTI", summary: "Live quote found", selected_provider: "yahoo", selected_price: 123.45, success: true,
  steps: [{ provider: "yahoo", endpoint: "chart", outcome: "success", parsed_price: 123.45,
    attempts: [{ transport: "mock", ok: true, status_code: 200, elapsed_ms: 3,
      command: { method: "GET", url: "https://example.invalid/q?s=VTI" }, response_preview: "mock body" }] }],
};

function elements() {
  const make = (value = "") => ({ value, textContent: "", innerHTML: "" });
  return { input: make(" vti "), status: make(), result: make() };
}

function fakeApi(calls, { fail = false } = {}) {
  return async (url, opts = {}) => {
    calls.push({ url, body: opts.body ? JSON.parse(opts.body) : undefined });
    if (fail) throw new Error("connection refused");
    if (url.endsWith("/start")) return { job_id: "j1" };
    return { status: "completed", live_pricing_working: true, result: TRACE };
  };
}

// ---------------------------------------------------------------- planner (Holdings page)
let holdings;
const page = { els: elements(), messages: [], calls: [] };
before(async () => {
  globalThis.window = globalThis;
  globalThis.esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
  globalThis.setTimeout = (fn) => { fn(); return 0; };
  globalThis.showMessage = (text, kind) => page.messages.push([text, kind]);
  globalThis.msg = () => { throw new Error("the planner tester must not call the Admin app's msg()"); };
  globalThis.document = {
    getElementById: (id) => ({ userPricingTestSymbol: page.els.input, userPricingTestStatus: page.els.status,
      userPricingTestResult: page.els.result })[id] || null,
  };
  holdings = await import("../../frontend/js/dashboard_decomp_holdings.js");
});

function resetPage(apiOpts) {
  Object.assign(page, { els: elements(), messages: [], calls: [] });
  globalThis.api = fakeApi(page.calls, apiOpts);
}

test("the planner panel has the symbol box and a button that runs the tester", () => {
  const html = holdings.renderUserPricingSymbolTester();
  assert.match(html, /Single-symbol live pricing tester/);
  assert.match(html, /id="userPricingTestSymbol"/);
  assert.match(html, /data-on-click="runUserLivePriceSymbolTest\(\)"/);
});

test("the planner tester starts a job for the upper-cased symbol and renders the provider trace", async () => {
  resetPage();
  await holdings.runUserLivePriceSymbolTest();
  assert.deepEqual(page.calls[0], { url: "/api/prices/test-symbol/start", body: { symbol: "VTI" } });
  assert.equal(page.calls[1].url, "/api/prices/test-symbol/status/j1");
  for (const text of ["Command sent", "Response preview", "yahoo", "mock body"]) assert.match(page.els.result.innerHTML, new RegExp(text));
  assert.equal(page.els.status.textContent, "Live quote found");
  assert.deepEqual(page.messages, [["Live pricing tester found a quote", "success"]]);
});

test("the planner tester asks for a symbol and calls nothing when the box is empty", async () => {
  resetPage();
  page.els.input.value = "  ";
  await holdings.runUserLivePriceSymbolTest();
  assert.deepEqual(page.calls, []);
  assert.deepEqual(page.messages, [["Enter one ticker symbol first", "error"]]);
});

test("an unreachable API shows the planner's own error note and message, not the Admin app's msg()", async () => {
  resetPage({ fail: true });
  await holdings.runUserLivePriceSymbolTest();
  assert.match(page.els.result.innerHTML, /Pricing tester could not reach the local API/);
  assert.equal(page.els.status.textContent, "Error");
  assert.deepEqual(page.messages, [["Pricing tester error: connection refused", "error"]]);
});

// ---------------------------------------------------------------- Admin app (Pricing controls)
async function loadAdmin(apiOpts) {
  const noop = () => {};
  const el = () => ({ style: {}, dataset: {}, innerHTML: "", classList: { add: noop, remove: noop, toggle: noop, contains: () => false }, setAttribute: noop, hasAttribute: () => false, addEventListener: noop, querySelectorAll: () => [], querySelector: () => null });
  const els = elements();
  const byId = { pricingTestSymbol: els.input, pricingTestStatus: els.status, pricingTestResult: els.result, adminSteps: el() };
  const sandbox = {
    document: { getElementById: (id) => byId[id] || null, querySelector: () => null, querySelectorAll: () => [], addEventListener: noop, createElement: el, body: el() },
    localStorage: { getItem: () => null, setItem: noop }, fetch: () => Promise.reject(new Error("no")),
    setTimeout: (fn) => { fn(); return 0; }, setInterval: noop, console,
  };
  sandbox.addEventListener = noop;
  sandbox.location = { hash: "" };
  sandbox.history = { replaceState: noop };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  const src = [path.join(ROOT, "frontend", "js", "settings_renderer.js"), path.join(ROOT, "admin_app", "frontend", "admin.js")]
    .map((f) => fs.readFileSync(f, "utf8")).join("\n");
  vm.runInContext(src, sandbox);
  const calls = [];
  const messages = [];
  const answer = fakeApi(calls, apiOpts);  // admin.js's api() is a const over fetch(): answer at the fetch level
  sandbox.fetch = async (url, opts) => {
    const out = await answer(url, opts);
    return { ok: true, text: async () => JSON.stringify(out) };
  };
  await new Promise((r) => setImmediate(r));  // let the boot-time status check settle first
  sandbox.msg = (text, isError) => messages.push([text, !!isError]);
  return { sandbox, els, calls, messages };
}

test("the Admin tester starts its own job, renders the trace and reports through msg()", async () => {
  const a = await loadAdmin();
  await a.sandbox.runLivePriceSymbolTest();
  assert.deepEqual(a.calls[0], { url: "/api/settings/pricing-test/start", body: { symbol: "VTI" } });
  for (const text of ["Command sent", "Response preview", "yahoo"]) assert.match(a.els.result.innerHTML, new RegExp(text));
  assert.deepEqual(a.messages, [["Live pricing tester found a quote", false]]);
});

test("the Admin tester shows the unreachable-API note when the job cannot start", async () => {
  const a = await loadAdmin({ fail: true });
  await a.sandbox.runLivePriceSymbolTest();
  assert.match(a.els.result.innerHTML, /Pricing tester could not reach the local API/);
  assert.deepEqual(a.messages, [["Pricing tester error: connection refused", true]]);
});
