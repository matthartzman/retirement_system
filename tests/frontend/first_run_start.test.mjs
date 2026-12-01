// W2-08 step 5 (system review 2026-11-28): a new plan opens on a three-step start (household, income, spending),
// shown once, then the normal Welcome page. Real renderWelcome() in the load_dashboard.mjs vm sandbox.
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const realStatus = sb.checklistItemStatus;
let store;
let status;

beforeEach(() => {
  store = new Map();
  sb.localStorage = { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)) };
  status = { household_people: { cls: "warn", label: "4 missing" }, income_work: { cls: "warn", label: "2 missing" }, spending_core: { cls: "todo", label: "Optional" } };
  sb.checklistItemStatus = (ids) => status[ids[0]] || realStatus(ids);
  sb.renderMain = () => {};
  vm.runInContext("planLoaded = true;", sb);
});

test("a plan missing household facts opens on the three-step start, in order", () => {
  const html = sb.renderWelcome();
  assert.match(html, /<h2>Three steps to a first plan<\/h2>/);
  const opens = [...html.matchAll(/data-step-id="([a-z_]+)">Open ([^<]+)</g)].map((m) => [m[1], m[2]]);
  assert.deepEqual(opens, [["household_people", "Household &amp; People"], ["income_work", "Work Income"], ["spending_core", "Spending Model"]]);
  assert.match(html, /4 missing/);
  assert.match(html, /data-on-click="finishFirstRun\(\)">Show the full Welcome page</);
});

test("it is shown once: after Show the full Welcome page, Welcome renders as usual", () => {
  sb.finishFirstRun();
  assert.equal(store.get("rp.firstRunDone.v1"), "1");
  const html = sb.renderWelcome();
  assert.doesNotMatch(html, /Three steps to a first plan/);
  assert.match(html, /Retirement planning workspace/);
});

test("a plan with its household filled in, or no plan open, gets the normal Welcome", () => {
  status.household_people = { cls: "done", label: "Ready" };
  assert.doesNotMatch(sb.renderWelcome(), /Three steps/);
  status.household_people = { cls: "warn", label: "4 missing" };
  vm.runInContext("planLoaded = false;", sb);
  assert.doesNotMatch(sb.renderWelcome(), /Three steps/);
});

test("finishing all three pages retires the start for good", () => {
  status = { household_people: { cls: "done", label: "Ready" }, income_work: { cls: "done", label: "Ready" }, spending_core: { cls: "done", label: "Ready" } };
  assert.doesNotMatch(sb.renderWelcome(), /Three steps/);
  assert.equal(store.get("rp.firstRunDone.v1"), "1");
});
