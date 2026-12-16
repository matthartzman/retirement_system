// "Needs your action" flags: the left-nav "! N" tag and the Plan Status list (dashboard_decomp_attention.js),
// both fed by GET /api/attention.
import { test, describe, before, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

let m;
const DATA = {
  success: true,
  failed: [],
  steps: {
    monarch_reconciliation: { count: 2, reason: "2 balance differences need a decision." },
    sales_ledger: { count: 1, reason: "1 sale is waiting for lots." },
  },
  items: [
    { kind: "reconcile", step: "monarch_reconciliation", count: 2, reason: "2 balance differences need a decision.", go: { step: "monarch_reconciliation" } },
    { kind: "sales", step: "sales_ledger", count: 1, reason: "1 sale is waiting for lots.", go: { step: "sales_ledger", tab: "fix", sec: "queue" } },
    { kind: "tax", step: "start", count: 1, reason: "1 tax or benefit value needs a yearly check.", go: { step: "start" }, keys: ["k"], details: ["State tax: check it."] },
  ],
};

before(async () => {
  globalThis.esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  globalThis.window = globalThis;
  m = await import("../../frontend/js/dashboard_decomp_attention.js");
});

describe("nav tag", () => {
  test("a step with something to do gets ! and the count, with the reason on hover and for screen readers", () => {
    const html = m.atBadgeHtml(DATA, ["monarch_reconciliation"]);
    assert.match(html, /class="nav-badge nav-badge--warn/);
    assert.match(html, /title="Needs your action: 2 balance differences need a decision\."/);
    assert.match(html, /<span aria-hidden="true">! 2<\/span><span class="sr-only">Needs your action: 2 balance/);
  });

  test("a group adds up its steps; nothing to do means no tag", () => {
    assert.match(m.atBadgeHtml(DATA, ["actual_spending", "monarch_reconciliation", "sales_ledger"], "at-group"), /at-group[\s\S]*! 3/);
    assert.equal(m.atBadgeHtml(DATA, ["actual_spending"]), "");
    assert.equal(m.atBadgeHtml(null, ["monarch_reconciliation"]), "");
  });
});

describe("Plan Status list", () => {
  test("lists each item with a way to act on it", () => {
    const html = m.atListHtml(DATA);
    assert.match(html, /Needs your action \(4\)/);
    assert.match(html, /2 balance differences[\s\S]*data-on-click="attentionGo\(0\)"/);
    assert.match(html, /State tax: check it\./);
    assert.match(html, /data-on-click="attentionDismiss\(2\)">Mark as checked/);
    assert.doesNotMatch(html, /attentionDismiss\(0\)/);
    assert.doesNotMatch(html, /attentionGo\(2\)/, "tax values are checked on this page");
    assert.match(html, /openSystemConfigurationConsole\(\)/);
  });

  test("says when nothing is waiting, and names a check that could not run", () => {
    assert.match(m.atListHtml({ steps: {}, items: [], failed: [] }), /Nothing needs your action/);
    assert.match(m.atListHtml({ steps: {}, items: [], failed: ["imports"] }), /Could not check: imports/);
    assert.equal(m.atListHtml(null), "");
  });
});

describe("loading", () => {
  let calls, painted, stored;
  beforeEach(() => {
    calls = [];
    painted = 0;
    stored = { rcDismissed: JSON.stringify(["a@1", "b@2"]) };
    globalThis.localStorage = { getItem: (k) => stored[k] ?? null, setItem: (k, v) => { stored[k] = v; }, removeItem: (k) => { delete stored[k]; } };
    globalThis.planLoaded = true;
    globalThis.document = { querySelectorAll: () => [], getElementById: () => null };
    globalThis.activeStep = "holdings";
    globalThis.renderSteps = () => { painted += 1; };
    globalThis.api = async (url, opts) => {
      calls.push([url, opts && JSON.parse(opts.body)]);
      return opts ? { success: true, carried: ["a@1"] } : DATA;
    };
  });

  test("ignores kept by the browser move to the plan before the first check, and only the carried ones are dropped", async () => {
    await m.loadAttention();
    await m.loadAttention();
    assert.deepEqual(calls[0], ["/api/attention/dismiss", { kind: "reconcile", legacy: ["a@1", "b@2"] }]);
    assert.equal(calls.filter(([url]) => url === "/api/attention/dismiss").length, 1);
    assert.equal(stored.rcDismissed, JSON.stringify(["b@2"]));
    assert.equal(painted, 1, "the nav repaints only when the answer changes");
    assert.match(m.attentionBadgeHtml(["sales_ledger"]), /! 1/);
  });

  test("Dismiss sends the item's keys and checks again", async () => {
    await m.loadAttention();
    calls = [];
    await m.attentionDismiss(2);
    assert.deepEqual(calls.map(([url]) => url), ["/api/attention/dismiss", "/api/attention"]);
    assert.deepEqual(calls[0][1], { kind: "tax", keys: ["k"] });
  });

  test("a failed dismissal says so, leaves the list alone and does not re-check", async () => {
    const shown = [];
    globalThis.showMessage = (...args) => shown.push(args);
    await m.loadAttention();
    calls = [];
    globalThis.api = async (url) => { calls.push([url]); throw new Error("403"); };
    await m.attentionDismiss(2);
    assert.deepEqual(calls, [["/api/attention/dismiss"]]);
    assert.equal(shown.length, 1);
    assert.match(shown[0][0], /Could not save that: 403/);
    assert.equal(shown[0][1], "error");
  });

  test("after a dismissal focus lands on the next item's button, else the last one, else the list", async () => {
    const focused = [];
    const li = (name) => ({ querySelector: () => ({ focus: () => focused.push(name) }) });
    let lis = [li("a"), li("b"), li("c")];
    const list = { focus: () => focused.push("list") };
    globalThis.document = { querySelectorAll: () => lis, getElementById: () => list };
    await m.loadAttention();
    await m.attentionDismiss(2); // the third item went: the last one now is "b"
    await m.attentionDismiss(0);
    lis = [];
    await m.attentionDismiss(0);
    assert.deepEqual(focused, ["c", "a", "list"]);
  });

  test("Go there opens the sales queue itself, and any other item its page", async () => {
    const went = [];
    globalThis.__rpActionRegistry.slOpen = (tab, sec) => went.push(["slOpen", tab, sec]);
    globalThis.setStep = (step) => went.push(["setStep", step]);
    await m.loadAttention();
    m.attentionGo(1);
    m.attentionGo(0);
    assert.deepEqual(went, [["slOpen", "fix", "queue"], ["setStep", "monarch_reconciliation"]]);
  });

  test("Go there on a refused broker file opens the holdings Import tab", async () => {
    const went = [];
    globalThis.__rpActionRegistry.openHoldingsImport = () => went.push("import");
    globalThis.__rpActionRegistry.slOpen = () => went.push("slOpen");
    const item = { kind: "import", step: "holdings", count: 1, reason: "The last broker file import was rejected: x.", go: { step: "holdings", tab: "import" }, keys: ["broker@t"] };
    globalThis.api = async () => ({ ...DATA, steps: { holdings: { count: 1, reason: item.reason } }, items: [item] });
    await m.loadAttention();
    m.attentionGo(0);
    assert.deepEqual(went, ["import"]);
  });

  test("no plan open: no tag and no list", async () => {
    await m.loadAttention();
    globalThis.planLoaded = false;
    assert.equal(m.attentionBadgeHtml(["sales_ledger"]), "");
    assert.equal(m.attentionListHtml(), "");
  });
});

describe("in the left nav", () => {
  function nav(activeStep) {
    const d = loadDashboardSandbox();
    const box = { innerHTML: "", classList: { toggle() {}, add() {}, remove() {} } };
    const stub = d.document.getElementById;
    d.document.getElementById = (id) => (id === "steps" ? box : stub(id));
    d.window.attention = { badge: (ids, cls) => (ids.includes("monarch_reconciliation") ? `<b data-at="${cls || "step"}">! 2</b>` : ""), list: () => "" };
    d.window.planLoaded = true;
    d.window.activeStep = activeStep;
    d.renderSteps();
    return box.innerHTML;
  }

  test("the step carries the tag, and its group carries the group version", () => {
    const html = nav("monarch_reconciliation");
    assert.match(html, /data-step-id="monarch_reconciliation"[^>]*>.*?<b data-at="step">/);
    assert.match(html, /nav-group-name">Track &amp; Reconcile<b data-at="at-group">/);
  });
});
