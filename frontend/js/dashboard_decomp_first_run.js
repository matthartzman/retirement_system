// First run (system review 2026-11-28, W2-08 step 5): a new plan opens on a three-step start (household, income,
// spending) instead of the Welcome page. It is shown once: choosing "Show the full Welcome page", or completing
// all three pages, records that in this browser, and Welcome renders as usual from then on. A plan whose household
// facts are already filled in never sees it.
const FIRST_RUN_KEY = "rp.firstRunDone.v1";
export const FIRST_RUN_STEPS = [
  { step: "household_people", page: "Household & People", title: "Who is in your household", desc: "Names, birth dates, filing status and the state you live in." },
  { step: "income_work", page: "Work Income", title: "Your income", desc: "Pay from work now; Social Security and pensions come on the next page." },
  { step: "spending_core", page: "Spending Model", title: "Your spending", desc: "What you spend in a year, by category." },
];
const stepStatus = (id) => (typeof checklistItemStatus === "function" ? checklistItemStatus([id]) : { cls: "todo", label: "" });

export function firstRunDone(storage = globalThis.localStorage) {
  try { return !!storage && storage.getItem(FIRST_RUN_KEY) === "1"; } catch (_e) { return true; }
}
// Show the start only for a loaded plan that is still missing household facts, until it is finished or dismissed.
export function firstRunShouldShow(storage = globalThis.localStorage) {
  if (!planLoaded || firstRunDone(storage)) return false;
  if (FIRST_RUN_STEPS.every((s) => stepStatus(s.step).cls === "done")) {
    finishFirstRun(storage, false);
    return false;
  }
  return / missing$/.test(stepStatus("household_people").label);
}
export function finishFirstRun(storage = globalThis.localStorage, rerender = true) {
  try { storage.setItem(FIRST_RUN_KEY, "1"); } catch (_e) { /* storage off: nothing to remember */ }
  if (rerender && typeof renderMain === "function") renderMain();
}
export function firstRunHtml() {
  const items = FIRST_RUN_STEPS.map((s, i) => {
    const st = stepStatus(s.step);
    return `<li class="first-run-step ${esc(st.cls)}"><span class="first-run-num" aria-hidden="true">${i + 1}</span><div><b>${esc(s.title)}</b><p>${esc(s.desc)}</p></div>` +
      `<span class="check-status">${esc(st.label)}</span><button class="btn${i === 0 ? " primary" : ""}" type="button" data-step-id="${s.step}">Open ${esc(s.page)}</button></li>`;
  }).join("");
  return `<div class="pane-head"><div class="eyebrow">Get started</div><h2>Three steps to a first plan</h2>` +
    `<p>Fill in these three pages, then build to see your results. Everything else can wait.</p></div><ol class="first-run-steps">${items}</ol>` +
    `<div class="pane-actions"><button class="btn" type="button" data-on-click="finishFirstRun()">Show the full Welcome page</button></div>`;
}
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { finishFirstRun });
