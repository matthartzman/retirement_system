// YTD account money inputs (was tests/test_ytd_account_currency_display_functional.py, a source-text test;
// W4-04): the Accounts & Sources table shows balances as dollars, edits them as raw numbers and stores the raw
// value. Real renderYtdAccounts() and the money helpers in the vm sandbox.
import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const run = (code) => vm.runInContext(code, sb);

test("balances show as dollars with a $0 placeholder and dollar-aware handlers", () => {
  run(`ytdData = { summary: { enabled: true }, account_setup: [{ Account: "Checking", Role: "Cash / spending", "Prior Year End Balance": "12345.5", "Current Value": "2000" }] };`);
  const html = sb.renderYtdAccounts();
  const money = [...html.matchAll(/<input[^>]*class="[^"]*ytd-money-input[^"]*"[^>]*>/g)].map((m) => m[0]);
  assert.ok(money.length >= 2, "both balances are money inputs");
  const prior = money.find((m) => m.includes("'Prior Year End Balance'"));
  const current = money.find((m) => m.includes("'Current Value'"));
  assert.match(prior, new RegExp(`value="${sb.ytdAccountMoneyDisplay("12345.5").replace(/[$.]/g, "\\$&")}"`));
  assert.match(sb.ytdAccountMoneyDisplay("12345.5"), /^\$12,345/);
  assert.match(current, /placeholder="\$0"/);
  assert.match(current, /data-on-blur="blurYtdAccountMoney\(0,'Current Value',this\)"/);
  assert.match(prior, /updateYtdAccountMoney\(0,'Prior Year End Balance',this\)/);
});

test("editing stores the raw number, not the formatted dollars", () => {
  const seen = [];
  run("updateYtdAccount = (...a) => __seen.push(a);");
  sb.__seen = seen;
  sb.updateYtdAccountMoney(0, "Current Value", { value: "$2,500.75" });
  assert.equal(JSON.stringify(seen[0]), JSON.stringify([0, "Current Value", "2500.75"]));
});
