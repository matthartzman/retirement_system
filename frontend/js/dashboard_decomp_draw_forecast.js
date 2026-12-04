// "Draw Forecast" page (design 8.2): the engine's annual draws laid over a rolling window of months, accounts and lots to sell.
// Data comes from GET /api/draw-forecast (read-only). The window and cover-month controls save through the plan-rows write
// path, never the GET route. Helpers esc, api, fmtMoney, csvEscape and downloadBlob are bare globals.
import { showFailure } from "./dashboard_decomp_save_errors.js";
// readiness key -> [page that fixes it, button label]
const DF_FIX = {
  build: ["reports_and_review", "Open Build & Results"], lot_events: ["reports_and_review", "Open Build & Results"],
  birth_dates: ["household_people", "Open People"], holdings_lots: ["holdings", "Open Holdings"],
  targets: ["strategy_optimize", "Open Optimize"], cash: ["cash_accounts", "Open Cash Accounts"],
  account_import: ["optional_functions", "Open Plan Features"], qcd_giving: ["optional_functions", "Open Plan Features"],
};
const DF_LIMITS = {
  L1: "One price path per account: all holdings of an account are assumed to appreciate alike, so later-year lot fractions and gains are estimates.",
  L2: "No drift in later years: asset classes are assumed to grow together after the first year.",
  L3: "Annual engine: months are a schedule laid over annual results. Monthly returns, sequence risk inside a year and tax timing within a year are not modeled.",
  L4: "Baseline only: this is not a Monte Carlo band. A bad market year changes the right draws.",
  L5: "Not advice: it shows what the plan's own rules imply. Trades are your decision, and wash-sale and tax questions belong with a tax advisor.",
};
const DF_SETTINGS = { window: ["draw_forecast_window_months", "window_months", "Months to schedule", 6, 36], cover: ["draw_forecast_cover_months", "cover_months", "Months of cash each draw covers", 1, 12] };
let dfData = null, dfError = "", dfLoading = false, dfAt = 0, dfQuery = {};
const dfMoney = (v) => (v === null || v === undefined ? "Not available" : fmtMoney(v));
const dfTable = (head, body) => `<div class="lot-table-wrap"><table class="lot-table"><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>`;
const dfRow = (cells) => `<tr>${cells.map((c) => `<td>${c}</td>`).join("")}</tr>`;

function dfAsset(a) {
  const lot = a.purchase_date ? ` (lot of ${esc(a.purchase_date)})` : "";
  const size = a.est_shares ? `, about ${esc(String(a.est_shares))} shares` : a.fraction_of_lot ? `, about ${Math.round(a.fraction_of_lot * 100)}% of the lot` : "";
  const gain = a.purchase_date && a.est_gain != null ? `, ${a.est_gain < -0.5 ? "loss" : "gain"} ${fmtMoney(a.est_gain < -0.5 ? -a.est_gain : a.est_gain)} (${a.long_term ? "long-term" : "short-term"})` : "";
  return `<li>${esc(a.symbol || a.asset_class || "")}${lot}: ${fmtMoney(a.amount)}${size}${gain}</li>`;
}
function dfSell(d) {
  const list = d.assets || [];
  if (!list.length) return '<span class="muted">Not available</span>';
  const names = [...new Set(list.map((a) => a.symbol || a.asset_class))];
  return `<details><summary>${esc(names.slice(0, 3).join(", "))}${names.length > 3 ? ` and ${names.length - 3} more` : ""}</summary><ul>${list.map(dfAsset).join("")}</ul></details>`;
}
export function dfReadinessHtml(r) {
  const item = (x, kind) => {
    const fix = DF_FIX[x.key];
    return `<li data-kind="${kind}">${esc(x.message)}${fix ? ` <button class="btn" type="button" data-step-id="${fix[0]}">${esc(fix[1])}</button>` : ""}</li>`;
  };
  const items = (r.missing || []).map((x) => item(x, "error")).concat((r.degraded || []).map((x) => item(x, "state")));
  return items.length ? `<div class="section-note" data-kind="state"><b>Before you rely on this</b><ul>${items.join("")}</ul></div>` : "";
}
const dfFlags = (x) => (x.flags || []).map((f) => `<b>${esc(f)}</b>`).join("<br>");
const dfWhy = (x) => esc(x.reason || "") + (x.trigger_reason ? `<br><span class="muted">${esc(x.trigger_reason)}</span>` : "");
const dfWho = (o) => o.account || "All taxable accounts";
export function dfMonthsHtml(months) {
  const body = months.map((m) => {
    const lines = m.draws.map((d) => [esc(d.account), fmtMoney(d.amount), dfSell(d), dfWhy(d), dfFlags(d)])
      .concat((m.unfunded || []).map((u) => ["<b>Not covered</b>", fmtMoney(u.amount), "", dfWhy(u), dfFlags(u)]),
        (m.other || []).map((o) => [esc(dfWho(o)), fmtMoney(o.amount), '<span class="muted">Not a draw</span>', dfWhy(o), dfFlags(o)]));
    if (!lines.length) lines.push(['<span class="muted">No draw</span>', "", "", "", ""]);
    return lines.map((cells, i) => dfRow([i ? "" : esc(m.month), i ? "" : fmtMoney(m.need), ...cells])).join("");
  }).join("");
  return dfTable(["Month", "Cash need", "Account", "Draw", "What to sell", "Why", "Flags"], body);
}
export function dfYearsHtml(years) {
  const accts = [...new Set(years.flatMap((y) => Object.keys(y.by_account)))];
  const classes = (y) => Object.entries(y.by_asset_class || {}).map(([k, v]) => `${esc(k)} ${fmtMoney(v)}`).join(", ") || '<span class="muted">None</span>';
  const other = (y) => (y.other || []).map((o) => `${esc(o.reason)}: ${fmtMoney(o.amount)} (${esc(dfWho(o))})`).join("<br>") || '<span class="muted">None</span>';
  return dfTable(["Year", ...accts, "Tax-advantaged, by asset class", "Realized gain (taxable)", "Not covered", "Other planned moves", "Basis"], years.map((y) => dfRow([esc(String(y.year)),
    ...accts.map((a) => fmtMoney(y.by_account[a] || 0)), classes(y), fmtMoney(y.realized_gain), fmtMoney(y.unfunded || 0), other(y), y.estimate ? "Estimate" : "Scheduled"])).join(""));
}
export function dfThisYearHtml(c) {
  const rowsHtml = Object.keys(c.planned || {}).map((a) => dfRow([esc(a), fmtMoney(c.planned[a]),
    dfMoney(c.withdrawn_ytd && c.withdrawn_ytd[a]), dfMoney(c.remaining && c.remaining[a])])).join("");
  return dfTable(["Account", "Planned", "Withdrawn so far", "Remaining"], rowsHtml);
}
export function dfHtml(d) {
  if (!d) return `<p class="muted">${dfError ? esc(dfError) : "Loading…"}</p>`;
  if (d.enabled === false) return `<div class="section-note" data-kind="state"><p>Draw Forecast is off. ${esc(d.enable_path || "")}</p><button class="btn" type="button" data-step-id="optional_functions">Open Plan Features</button></div>`;
  const ready = d.readiness && d.readiness.ready;
  const controls = Object.entries(DF_SETTINGS).map(([k, s]) => `<label>${s[2]} <input type="number" min="${s[3]}" max="${s[4]}" value="${esc(String((d.settings || {})[s[1]] ?? ""))}" data-on-change="dfSet('${k}', this.value)"></label>`).join(" ");
  const sections = ready ? `<h3>Next ${esc(String(d.settings.window_months))} months</h3>${dfMonthsHtml(d.months)}<h3>By year</h3><p class="muted">Years past the monthly window are estimates.</p>${dfYearsHtml(d.years)}<h3>This year so far</h3>${dfThisYearHtml(d.current_year)}` : "";
  const limits = (d.limitations || []).map((k) => `<li>${esc(DF_LIMITS[k] || k)}</li>`).join("");
  return `<p>When to draw, from which account and what to sell, laid over the engine's annual plan.</p>${dfReadinessHtml(d.readiness || {})}` +
    `<div class="table-actions">${controls} <button class="btn" type="button" data-on-click="dfCsv()" ${ready ? "" : "disabled"}>Export CSV</button></div>` +
    `${Object.keys(dfQuery).length ? '<p class="small" data-kind="state">This plan has no saved Draw Forecast settings yet, so your choice applies for this session only.</p>' : ""}${(d.notices || []).length ? `<ul class="small">${d.notices.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}${sections}<h3>Limits of this forecast</h3><ul>${limits}</ul>`;
}
const dfPaint = () => { const el = document.getElementById("dfRoot"); if (el) el.innerHTML = dfHtml(dfData); };
export async function dfLoad() {
  if (dfLoading) return;
  dfLoading = true;
  try { dfData = await api("/api/draw-forecast?" + new URLSearchParams(dfQuery)); dfError = ""; dfAt = Date.now(); } catch (e) {
    dfError = "The draw forecast could not be loaded.";
    showFailure(dfError, "Check that a plan is loaded, then reopen this page.", e);
  }
  dfLoading = false;
  dfPaint();
}
export async function dfSet(kind, value) {
  const [label, key, text, lo, hi] = DF_SETTINGS[kind], n = Number(value);
  if (!Number.isInteger(n) || n < lo || n > hi) { showFailure(`${text} was not changed.`, `Enter a whole number from ${lo} to ${hi}.`, new Error("Out of range")); dfPaint(); return; }
  const row = rows.find((r) => r.label === label);
  if (!row) dfQuery[key] = n; // a plan without the saved setting: the choice applies for this session only
  else try {
    await api("/api/config/rows", { method: "POST", body: JSON.stringify({ updates: [{ row_index: row.row_index, value: String(n) }] }) });
    row.value = String(n); delete dfQuery[key];
  } catch (e) { showFailure(`${text} was not saved.`, "Try again. Your other plan data is unchanged.", e); }
  dfLoading = false;
  await dfLoad();
}
export function dfCsv() {
  const d = dfData, q = (cells) => cells.map(csvEscape).join(",");
  const out = [q(["Month", "Cash need", "Account", "Draw", "Reason", "What to sell", "Flags"])];
  d.months.forEach((m) => {
    const lines = m.draws.concat((m.unfunded || []).map((u) => ({ ...u, account: "Not covered", reason: u.trigger_reason })),
      (m.other || []).map((o) => ({ ...o, account: dfWho(o) })));
    (lines.length ? lines : [{ account: "", amount: "", reason: "No draw" }]).forEach((x) => out.push(q([m.month, m.need, x.account,
      x.amount, x.reason, (x.assets || []).map((a) => `${a.symbol || a.asset_class} ${a.amount}`).join("; "), (x.flags || []).join("; ")])));
  });
  out.push("", q(["Year", "Account", "Amount", "Basis"]));
  d.years.forEach((y) => Object.entries(y.by_account).forEach(([a, v]) => out.push(q([y.year, a, v, y.estimate ? "Estimate" : "Scheduled"]))));
  downloadBlob("draw_forecast.csv", out.join("\n") + "\n");
}
export function renderDrawForecast() {
  if (dfData === null || Date.now() - dfAt > 30000) setTimeout(dfLoad, 0);
  return `<div id="dfRoot" class="draw-forecast">${dfHtml(dfData)}</div>`;
}
// Financial Insight's "Next planned draw" card links here as /#draw_forecast (design 14). Wait for a plan to be open, then
// show the page; a load still finishing can move the page again, so the hash is dropped only once the page has stayed.
export function dfGoHash(stayed = false) {
  if (typeof location === "undefined" || location.hash !== "#draw_forecast") return;
  const here = !!window.planLoaded && window.activeStep === "draw_forecast";
  if (here && stayed) return history.replaceState(null, "", location.pathname + location.search);
  if (!here && window.planLoaded && typeof setStep === "function") setStep("draw_forecast");
  setTimeout(() => dfGoHash(here), 700);
}
if (typeof window !== "undefined" && window.addEventListener) window.addEventListener("load", () => dfGoHash());
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { dfSet, dfCsv });
