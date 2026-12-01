import { emptyStateHtml } from "./dashboard_decomp_save_errors.js";
export async function loadTravelExtras() {
  try {
    const out = await api("/api/large-discretionary-expenses");
    travelExtras = out.events || [];
    travelTypes = out.types || DEFAULT_TRAVEL_TYPES;
    travelExtrasChanged = false;
  } catch (e) {
    travelExtras = [];
    travelTypes = DEFAULT_TRAVEL_TYPES;
  }
}
export async function saveTravelExtras(sync = false) {
  if (!travelExtrasChanged) return { updated: 0 };
  const out = await api("/api/large-discretionary-expenses", {
    method: "POST",
    body: JSON.stringify({ events: travelExtras, sync }),
  });
  travelExtrasChanged = false;
  return out;
}

export function markLiquidityDirty() {
  noteSpecialSessionChange("Liquidity buffer table");
  liquidityChanged = true;
  markBuildStale();
  scheduleStatusUpdate();
}
export function updateLiquidityBuffer(i, field, val) {
  liquidityBuffers[i][field] = val;
  markLiquidityDirty();
}
const LIQUIDITY_ACCOUNT_OPTIONS = [
  "Taxable/Trust",
  "Roth",
  "IRA",
  "HSA",
  "Cash",
];
export function liquidityAccountSelect(i, val) {
  return `<select data-on-change="updateLiquidityBuffer(${i},'reserve_account',this.value)">${LIQUIDITY_ACCOUNT_OPTIONS.map((x) => `<option value="${esc(x)}" ${String(val || "Taxable/Trust") === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>`;
}
export function addLiquidityBuffer() {
  const last = liquidityBuffers[liquidityBuffers.length - 1] || {};
  const start = last.end_year ? String(Number(last.end_year) + 1) : "";
  liquidityBuffers.push({
    start_year: start,
    end_year: "",
    years_of_expenses: "0",
    reserve_account: "Taxable/Trust",
  });
  markLiquidityDirty();
  renderMain();
  setTimeout(() => {
    const el = document.querySelector(
      `[data-liquidity-row="${liquidityBuffers.length - 1}"] input`,
    );
    if (el) el.focus();
  }, 0);
}
export async function deleteLiquidityBuffer(i) {
  if (
    !(await showInAppConfirm("This cannot be undone.", {
      title: "Delete Buffer Row",
      confirmLabel: "Delete",
      variant: "danger",
    }))
  )
    return;
  liquidityBuffers.splice(i, 1);
  markLiquidityDirty();
  renderMain();
}
// Standard checking / credit-card balances for the forecast years (src/working_balances.py).
export function renderStandardCashBalances() {
  const std = rowsForStep("assets_home_cash").filter((r) => /_(standard_balance|annual_change_pct)$/.test(r.label));
  return std.length ? `<details open><summary>Checking & credit-card balances in forecast years</summary><div class="field-list">${std.map(fieldHtml).join("")}</div></details>` : "";
}
export function renderLiquidityBuffers() {
  let html = `<div class="holdings" data-help-section="assets_home_cash.reserve_rules"><h3 class="group-title">Reserve requirements ${window.RPHelp?.sectionButtonHtml("assets_home_cash.reserve_rules") || ""}</h3><div class="table-actions"><button class="btn" type="button" data-on-click="addLiquidityBuffer()">Add reserve rule</button></div><div class="lot-table-wrap"><table class="lot-table liquidity-table"><thead><tr><th>Start year</th><th>End year</th><th>Years of expenses to retain</th><th>Reserve account</th><th></th></tr></thead><tbody>`;
  if (!liquidityBuffers.length) {
    html += `<tr><td colspan="5">${emptyStateHtml("No reserve rules yet, so the plan keeps no cash reserve. Add a rule to hold years of spending in cash.", { label: "Add the first reserve rule", attrs: 'data-on-click="addLiquidityBuffer()"' })}</td></tr>`;
  }
  liquidityBuffers.forEach((b, i) => {
    html += `<tr data-liquidity-row="${i}"><td><input type="number" value="${esc(b.start_year || "")}" data-on-input="updateLiquidityBuffer(${i},'start_year',this.value)"></td><td><input type="number" value="${esc(b.end_year || "")}" data-on-input="updateLiquidityBuffer(${i},'end_year',this.value)"></td><td><input type="text" value="${esc(b.years_of_expenses || "0")}" data-on-input="updateLiquidityBuffer(${i},'years_of_expenses',this.value)"></td><td>${liquidityAccountSelect(i, b.reserve_account)}</td><td>${deleteIconBtn(`deleteLiquidityBuffer(${i})`)}</td></tr>`;
  });
  html += `</tbody></table></div></div>`;
  return html;
}
export async function loadLiquidityBuffers() {
  try {
    const out = await api("/api/liquidity-buffers");
    liquidityBuffers = out.buffers || [];
    liquidityChanged = false;
  } catch (e) {
    liquidityBuffers = [];
  }
}
export async function saveLiquidityBuffers(sync = false) {
  if (!liquidityChanged) return { updated: 0 };
  const out = await api("/api/liquidity-buffers", {
    method: "POST",
    body: JSON.stringify({ buffers: liquidityBuffers, sync }),
  });
  liquidityChanged = false;
  return out;
}
export function forcedAccountOptions() {
  return [
    ...new Set([
      ...(forcedConversionAccounts || []),
      ...forcedConversions.map((x) => x.source_account).filter(Boolean),
    ]),
  ]
    .filter(Boolean)
    .sort((a, b) => a.localeCompare(b));
}
export function markForcedConversionsDirty() {
  noteSpecialSessionChange("Forced conversions table");
  forcedConversionsChanged = true;
  markBuildStale();
  scheduleStatusUpdate();
}
export function updateForcedConversion(i, field, val) {
  forcedConversions[i][field] = val;
  markForcedConversionsDirty();
}
export function addForcedConversion() {
  const opts = forcedAccountOptions();
  const newIndex = forcedConversions.length;
  forcedConversions.push({
    source_account: opts[0] || "",
    year: "",
    amount: "",
  });
  markForcedConversionsDirty();
  renderMain();
  setTimeout(() => {
    const f = document.querySelector(
      `[data-forced-row="${newIndex}"] input,[data-forced-row="${newIndex}"] select`,
    );
    if (f) {
      f.focus();
      if (f.select) f.select();
    }
  }, 0);
}
export async function deleteForcedConversion(i) {
  if (
    !(await showInAppConfirm("This cannot be undone.", {
      title: "Delete Conversion Row",
      confirmLabel: "Delete",
      variant: "danger",
    }))
  )
    return;
  forcedConversions.splice(i, 1);
  markForcedConversionsDirty();
  renderMain();
}
export function renderForcedConversionsTable() {
  const accounts = forcedAccountOptions();
  let html = `<details class="roth-section" data-help-section="roth_conversion.forced_conversions"><summary>Forced conversions ${window.RPHelp?.sectionButtonHtml("roth_conversion.forced_conversions") || ""}</summary><div class="field-list"><div class="section-note" data-kind="warn">Only for conversions already done or required in a scenario; the optimizer will not remove these rows.</div><div class="table-actions"><button class="btn" type="button" data-on-click="addForcedConversion()">Add Forced Conversion</button></div><div class="lot-table-wrap"><table class="lot-table"><thead><tr><th>Source Account</th><th>Year</th><th>Amount</th><th>Actions</th></tr></thead><tbody>`;
  if (!forcedConversions.length) {
    html += `<tr><td colspan="4">${emptyStateHtml("No forced conversions. Add one only to require a set Roth conversion in a given year.", { label: "Add a forced conversion", attrs: 'data-on-click="addForcedConversion()"' })}</td></tr>`;
  }
  forcedConversions.forEach((e, i) => {
    const cur = e.source_account || "";
    html += `<tr data-forced-row="${i}"><td><select data-on-change="updateForcedConversion(${i},'source_account',this.value)">${accounts.map((a) => `<option value="${esc(a)}" ${a === cur ? "selected" : ""}>${esc(accountDisplayLabel(a))}</option>`).join("")}${cur && !accounts.includes(cur) ? `<option value="${esc(cur)}" selected>${esc(accountDisplayLabel(cur))}</option>` : ""}</select></td><td><input class="tiny" type="text" value="${esc(e.year || "")}" placeholder="YYYY" data-on-input="updateForcedConversion(${i},'year',this.value)"></td><td><input type="text" value="${esc(currencyDisplay(e.amount || ""))}" placeholder="$0" data-on-focus="moneyInputFocus(this)" data-on-input="updateForcedConversionMoney(${i},this.value)" data-on-blur="moneyInputBlur(this)"></td><td>${deleteIconBtn(`deleteForcedConversion(${i})`)}</td></tr>`;
  });
  return html + `</tbody></table></div></div></details>`;
}
export async function loadForcedConversions() {
  try {
    const out = await api("/api/forced-roth-conversions");
    forcedConversions = out.conversions || [];
    forcedConversionAccounts = out.accounts || [];
    forcedConversionsChanged = false;
  } catch (e) {
    forcedConversions = [];
    forcedConversionAccounts = [];
  }
}
export async function saveForcedConversions(sync = false) {
  if (!forcedConversionsChanged) return { updated: 0 };
  const out = await api("/api/forced-roth-conversions", {
    method: "POST",
    body: JSON.stringify({ conversions: forcedConversions, sync }),
  });
  forcedConversionsChanged = false;
  return out;
}

// #299: house sale proceeds split across multiple accounts by percentage.
// Same client-state/add/delete/render shape as liquidityBuffers and
// forcedConversions above -- one in-memory array, saved as a whole list to
// a single endpoint (/api/home-sale-splits), rather than per-row CSV writes.
export async function loadHomeSaleSplits() {
  try {
    const out = await api("/api/home-sale-splits");
    homeSaleSplits = out.splits || [];
    homeSaleSplitAccounts = out.accounts || [];
    homeSaleSplitsChanged = false;
  } catch (e) {
    homeSaleSplits = [];
    homeSaleSplitAccounts = [];
  }
}
export async function saveHomeSaleSplits(sync = false) {
  if (!homeSaleSplitsChanged) return { updated: 0 };
  const out = await api("/api/home-sale-splits", {
    method: "POST",
    body: JSON.stringify({ splits: homeSaleSplits, sync }),
  });
  homeSaleSplitsChanged = false;
  return out;
}
export function markHomeSaleSplitsDirty() {
  noteSpecialSessionChange("Home sale split table");
  homeSaleSplitsChanged = true;
  markBuildStale();
  scheduleStatusUpdate();
}
export function updateHomeSaleSplit(i, field, val) {
  homeSaleSplits[i][field] = val;
  markHomeSaleSplitsDirty();
}
export function addHomeSaleSplit() {
  const used = new Set(homeSaleSplits.map((s) => s.account));
  const nextAcct =
    homeSaleSplitAccounts.find((a) => !used.has(a)) ||
    homeSaleSplitAccounts[0] ||
    "";
  const newIndex = homeSaleSplits.length;
  homeSaleSplits.push({ account: nextAcct, percentage: "" });
  markHomeSaleSplitsDirty();
  renderMain();
  setTimeout(() => {
    const f = document.querySelector(
      `[data-home-sale-split-row="${newIndex}"] input,[data-home-sale-split-row="${newIndex}"] select`,
    );
    if (f) {
      f.focus();
      if (f.select) f.select();
    }
  }, 0);
}
export async function deleteHomeSaleSplit(i) {
  if (
    !(await showInAppConfirm("This cannot be undone.", {
      title: "Delete Split Row",
      confirmLabel: "Delete",
      variant: "danger",
    }))
  )
    return;
  homeSaleSplits.splice(i, 1);
  markHomeSaleSplitsDirty();
  renderMain();
}
export function homeSaleSplitPctTotal() {
  return homeSaleSplits.reduce(
    (sum, s) => sum + (numberFromDisplay(s.percentage) || 0),
    0,
  );
}
export function renderHomeSaleSplits() {
  const total = homeSaleSplitPctTotal();
  const totalOk = homeSaleSplits.length === 0 || Math.abs(total - 100) < 0.01;
  let html = `<div class="holdings" data-help-section="spending_core.sale_proceeds_split"><h3 class="group-title">Split sale proceeds across accounts</h3><div class="section-note" data-kind="warn">Rows must sum to 100%.</div><div class="table-actions"><button class="btn" type="button" data-on-click="addHomeSaleSplit()">Add split row</button></div><div class="lot-table-wrap"><table class="lot-table"><thead><tr><th>Account</th><th>Percentage</th><th></th></tr></thead><tbody>`;
  if (!homeSaleSplits.length) {
    html += `<tr><td colspan="3">${emptyStateHtml("No split rows, so all sale proceeds go to one account. Add rows to split them.", { label: "Add the first split row", attrs: 'data-on-click="addHomeSaleSplit()"' })}</td></tr>`;
  }
  homeSaleSplits.forEach((s, i) => {
    const cur = s.account || "";
    const accts = homeSaleSplitAccounts;
    html += `<tr data-home-sale-split-row="${i}"><td><select data-on-change="updateHomeSaleSplit(${i},'account',this.value)">${accts.map((a) => `<option value="${esc(a)}" ${a === cur ? "selected" : ""}>${esc(accountDisplayLabel(a))}</option>`).join("")}${cur && !accts.includes(cur) ? `<option value="${esc(cur)}" selected>${esc(accountDisplayLabel(cur))}</option>` : ""}</select></td><td><input class="tiny" type="text" value="${esc(s.percentage || "")}" placeholder="0%" data-on-input="updateHomeSaleSplit(${i},'percentage',this.value)"></td><td>${deleteIconBtn(`deleteHomeSaleSplit(${i})`)}</td></tr>`;
  });
  html += `</tbody></table></div>`;
  if (homeSaleSplits.length) {
    html += `<div class="section-note${totalOk ? " ok" : " warning"}">Total: ${total.toFixed(1)}%${totalOk ? "" : " — must equal 100% before saving"}</div>`;
  }
  html += `</div>`;
  return html;
}

// #302: state residency over time -- state, start year, end year rows, the
// last row always open-ended (no end year). Same client-array/add-delete-
// row/single-endpoint shape as the tables above; state_for_year() in
// src/core.py is the resolver every state-tax call site in the projection
// engine reads instead of the static residence_state field, so this is
// where "all associated taxes change" actually happens.
export async function loadResidencySchedule() {
  try {
    const out = await api("/api/residency-schedule");
    residencySchedule = out.schedule || [];
    residencyScheduleChanged = false;
  } catch (e) {
    residencySchedule = [];
  }
}
export async function saveResidencySchedule(sync = false) {
  if (!residencyScheduleChanged) return { updated: 0 };
  const out = await api("/api/residency-schedule", {
    method: "POST",
    body: JSON.stringify({ schedule: residencySchedule, sync }),
  });
  residencyScheduleChanged = false;
  return out;
}
export function markResidencyScheduleDirty() {
  noteSpecialSessionChange("State residency schedule");
  residencyScheduleChanged = true;
  markBuildStale();
  scheduleStatusUpdate();
}
export function updateResidencyPeriod(i, field, val) {
  residencySchedule[i][field] = val;
  // The last row is always open-ended -- clear any end_year a stale DOM
  // value might have carried in from before this became the last row.
  if (i === residencySchedule.length - 1) residencySchedule[i].end_year = "";
  markResidencyScheduleDirty();
  renderMain();
}
export function addResidencyPeriod() {
  const last = residencySchedule[residencySchedule.length - 1];
  if (last) {
    // The row that was previously open-ended now needs a real end year --
    // default it to one year before the new row's start so the periods are
    // contiguous, but leave it for the user to confirm/adjust.
    const nextStart = last.start_year ? String(Number(last.start_year) + 1) : "";
    last.end_year = nextStart ? String(Number(nextStart) - 1) : "";
  }
  const newIndex = residencySchedule.length;
  residencySchedule.push({
    state: last ? last.state : "",
    start_year: last && last.end_year ? String(Number(last.end_year) + 1) : "",
    end_year: "",
  });
  markResidencyScheduleDirty();
  renderMain();
  setTimeout(() => {
    const f = document.querySelector(
      `[data-residency-row="${newIndex}"] input,[data-residency-row="${newIndex}"] select`,
    );
    if (f) {
      f.focus();
      if (f.select) f.select();
    }
  }, 0);
}
export async function deleteResidencyPeriod(i) {
  if (
    !(await showInAppConfirm("This cannot be undone.", {
      title: "Delete Residency Row",
      confirmLabel: "Delete",
      variant: "danger",
    }))
  )
    return;
  residencySchedule.splice(i, 1);
  // Whatever is now the last row must return to open-ended.
  if (residencySchedule.length)
    residencySchedule[residencySchedule.length - 1].end_year = "";
  markResidencyScheduleDirty();
  renderMain();
}
export function renderResidencySchedule() {
  let html = `<div class="holdings" data-help-section="spending_core.residency_periods"><div class="table-actions"><button class="btn" type="button" data-on-click="addResidencyPeriod()">Add residency period</button></div><div class="lot-table-wrap"><table class="lot-table"><thead><tr><th>State</th><th>Start year</th><th>End year</th><th></th></tr></thead><tbody>`;
  if (!residencySchedule.length) {
    html += `<tr><td colspan="4">${emptyStateHtml("No residency periods, so the plan uses your current state every year. Add a period for each planned move.", { label: "Add the first period", attrs: 'data-on-click="addResidencyPeriod()"' })}</td></tr>`;
  }
  residencySchedule.forEach((p, i) => {
    const isLast = i === residencySchedule.length - 1;
    html += `<tr data-residency-row="${i}"><td><input type="text" value="${esc(p.state || "")}" placeholder="Illinois" data-focus-key="residency:${i}:state" data-on-input="updateResidencyPeriod(${i},'state',this.value)"></td><td><input class="tiny" type="text" value="${esc(p.start_year || "")}" placeholder="YYYY" data-focus-key="residency:${i}:start_year" data-on-input="updateResidencyPeriod(${i},'start_year',this.value)"></td><td>${isLast ? `<span class="small" title="The last row is always open-ended">Open-ended</span>` : `<input class="tiny" type="text" value="${esc(p.end_year || "")}" placeholder="YYYY" data-focus-key="residency:${i}:end_year" data-on-input="updateResidencyPeriod(${i},'end_year',this.value)">`}</td><td>${deleteIconBtn(`deleteResidencyPeriod(${i})`)}</td></tr>`;
  });
  html += `</tbody></table></div></div>`;
  return html;
}

// Wave 6.4 ("leaves inward" ES-module migration): converted to a real ES
// module. No cross-file mutable state (verified: nothing outside this file
// reads or writes this file's module-level consts/let), so only the
// functions below need the window bridge, for dashboard.js's calls and this
// file's own inline onclick/oninput HTML attributes.
Object.assign(window, {
  renderStandardCashBalances,





  loadTravelExtras,
  saveTravelExtras,
  renderLiquidityBuffers,
  loadLiquidityBuffers,
  saveLiquidityBuffers,
  renderForcedConversionsTable,
  loadForcedConversions,
  saveForcedConversions,
  loadHomeSaleSplits,
  saveHomeSaleSplits,
  homeSaleSplitPctTotal,
  renderHomeSaleSplits,
  loadResidencySchedule,
  saveResidencySchedule,
  updateResidencyPeriod,
  addResidencyPeriod,
  deleteResidencyPeriod,
  renderResidencySchedule,
});
export function updateForcedConversionMoney(i, v) { updateForcedConversion(i, "amount", currencyRaw(v)); }
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { addForcedConversion, addHomeSaleSplit, addLiquidityBuffer, addResidencyPeriod,
  deleteForcedConversion, deleteHomeSaleSplit, deleteLiquidityBuffer, deleteResidencyPeriod, updateForcedConversion, updateForcedConversionMoney,
  updateHomeSaleSplit, updateLiquidityBuffer, updateResidencyPeriod });
