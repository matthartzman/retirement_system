// "Needs your action" flags: GET /api/attention feeds the nav "! N" tags and the Plan Status list; re-run after writes.
let atData = null;
let atSeq = 0, atTimer = 0, atCarried = false;
export function atBadgeHtml(data, ids, cls) {
  const steps = ids.map((id) => data?.steps?.[id]).filter(Boolean);
  if (!steps.length) return "";
  const n = steps.reduce((sum, s) => sum + s.count, 0);
  const why = esc("Needs your action: " + steps.map((s) => s.reason).join(" "));
  return `<span class="nav-badge nav-badge--warn${cls ? " " + cls : ""}" title="${why}"><span aria-hidden="true">! ${n}</span><span class="sr-only">${why}</span></span>`;
}

function atItemHtml(item, i) {
  const details = item.details ? `<ul>${item.details.map((d) => `<li>${esc(d)}</li>`).join("")}</ul>` : "";
  const go = item.go.step !== "start" ? `<button class="btn tiny" type="button" data-on-click="attentionGo(${i})">Go there</button>`
    : `<button class="btn tiny" type="button" data-on-click="openSystemConfigurationConsole()">Open tax-law dashboard</button>`;
  const done = item.keys ? ` <button class="btn tiny" type="button" data-on-click="attentionDismiss(${i})">${item.kind === "tax" ? "Mark as checked" : "Dismiss"}</button>` : "";
  return `<li><b>${esc(item.reason)}</b> ${go}${done}${details}</li>`;
}

export function atListHtml(data) {
  if (!data) return "";
  const failed = data.failed.length ? `<div class="section-note" data-kind="warn">Could not check: ${esc(data.failed.join(", "))}.</div>` : "";
  if (!data.items.length) return `<div class="section-note" data-kind="state" id="attentionList" tabindex="-1">Nothing needs your action.</div>${failed}`;
  const n = data.items.reduce((sum, item) => sum + item.count, 0);
  return `<div class="section-note warning" data-kind="warn" id="attentionList"><b>Needs your action (${n})</b><ul class="inapp-modal-list">${data.items.map(atItemHtml).join("")}</ul></div>${failed}`;
}

export function attentionBadgeHtml(ids, cls) {
  if (!window.planLoaded) return "";
  if (!atData && !atSeq) refreshAttention();
  return atBadgeHtml(atData, ids, cls);
}

export const attentionListHtml = () => (window.planLoaded ? atListHtml(atData) : "");

export function refreshAttention() { // debounced: one check for a burst of writes
  clearTimeout(atTimer);
  atTimer = setTimeout(loadAttention, 400);
}

// "Ignore this time" used to live in this browser only: move those choices into the plan, once.
async function atCarryOver() {
  if (atCarried) return;
  atCarried = true;
  try {
    const old = JSON.parse(localStorage.getItem("rcDismissed") || "[]");
    if (!old.length) return;
    const out = await api("/api/attention/dismiss", { method: "POST", body: JSON.stringify({ kind: "reconcile", legacy: old }) });
    localStorage.setItem("rcDismissed", JSON.stringify(old.filter((k) => !out.carried.includes(k))));
  } catch (e) { /* kept in the browser for the next start */ }
}
export async function loadAttention() {
  if (!window.planLoaded) return;
  const seq = ++atSeq;
  await atCarryOver();
  const next = await api("/api/attention").catch(() => null); // a failed check keeps the last answer
  if (!next) return;
  if (seq !== atSeq || JSON.stringify(next) === JSON.stringify(atData)) return;
  atData = next;
  if (typeof renderSteps === "function") renderSteps();
  if (window.activeStep === "start" && typeof renderMain === "function") renderMain();
}

export function attentionGo(i) {
  const { step, tab, sec } = atData.items[i].go;
  const reg = globalThis.__rpActionRegistry;
  if (step === "holdings" && tab === "import" && reg.openHoldingsImport) reg.openHoldingsImport(); // a refused broker file
  else if (step === "sales_ledger" && tab && reg.slOpen) reg.slOpen(tab, sec); // the ledger's own tab and section
  else window.setStep(step);
}

export async function attentionDismiss(i) {
  const { kind, keys } = atData.items[i];
  try {
    await api("/api/attention/dismiss", { method: "POST", body: JSON.stringify({ kind, keys }) });
  } catch (e) {
    return showMessage("Could not save that: " + (e.message || e) + ". The item is still on the list. Try again.", "error");
  }
  await loadAttention();
  // The page was re-drawn, so the clicked button is gone: land on the next item's button (or the last, or the list).
  const lis = [...document.querySelectorAll("#attentionList li")];
  (lis[Math.min(i, lis.length - 1)]?.querySelector("button") || document.getElementById("attentionList"))?.focus();
}

window.attention = { badge: attentionBadgeHtml, list: attentionListHtml, refresh: refreshAttention };
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { attentionGo, attentionDismiss });
