// ── Home screen panels (Welcome page) ────────────────────────────────────
// Plan KPI metrics summary and the plan closeout checklist, both rendered
// only on the Welcome/home screen. Extracted from dashboard.js verbatim
// (first modularization increment); shares the classic-script global scope
// with dashboard.js, so these remain plain global functions/vars just as
// they were inline.

// WI-009: '+/-tol' only for Roth policies measured within tolerance, else
// 'directional'. Mirrors MC_PARITY_DEMONSTRATED_POLICIES (planning_engines.py);
// see documentation/archive/reference/MC_PARITY_MEASUREMENT_WI009.md.
export const MC_TOLERANCE_DEMONSTRATED_POLICIES = ["none", "fill_to_bracket", "optimize_terminal_tax"];
export function mcSuccessDisclosure(summary, rothPolicy) {
  let label = "Probability plan is fully funded (funded as asked)";
  let title = "Percentage of simulated scenarios where spending is fully funded through the plan, exactly as asked; any account, including Roth as a last resort, may fund any spending.";
  const status = summary && summary.mc_approximation_status;
  if (status && status !== "EXACT") {
    const tol = Number(summary.mc_parity_tolerance_pp);
    const policy = String(rothPolicy || "optimize_terminal_tax").toLowerCase();
    const bounded = status === "TOLERANCE_BOUNDED" && Number.isFinite(tol) && MC_TOLERANCE_DEMONSTRATED_POLICIES.includes(policy);
    if (status === "BASE_PLAN_SHORTFALL") {
      // WI-036: measured optimistic by 6-65pp when the plan itself projects a shortfall.
      label += " (optimistic: your plan projects a shortfall)";
      title += " -- fast vectorized engine. Your deterministic plan already runs short in some years, and in that case this figure measured higher than the exact scalar engine's (by 6 to 65 percentage points in testing). Treat it as an upper bound and use the exact scalar engine mode to validate.";
      return { label, title };
    }
    if (status === "AT_RISK_UNVERIFIED") {
      // R1214 W1-08: the tolerance was only measured near 100% success.
      label += " (may be optimistic: success rate below about 95%)";
      title += " -- fast vectorized engine. Its agreement with the exact scalar engine was only measured for plans that succeed in nearly every scenario, so at this success rate the figure may read higher than the exact engine's. Use the exact scalar engine mode to validate.";
      return { label, title };
    }
    label += bounded ? ` (\u00b1${tol}pp)` : " (directional)";
    title += (bounded ? ` -- fast vectorized engine; measured within ${tol} percentage points of the exact scalar engine for the ${policy} Roth policy. ` : ` -- fast vectorized engine; accuracy not demonstrated for the ${policy} Roth policy, so treat as directional. `) + (summary.model_risk_label || "Switch to the exact scalar engine mode for advisor-ready validation.");
  }
  return { label, title };
}

/* ── 5.1 Plan KPI metrics panel (home screen) ── */
export function planKpiMetricsHtml() {
  if (!planLoaded || !kpiHasValues(lastBuildSummary)) return "";
  const k = currentKpi(lastBuildSummary);
  const heRate =
    lastBuildSummary && lastBuildSummary.success_rate_with_home_equity;
  const heEnabled =
    lastBuildSummary && lastBuildSummary.home_equity_contingency_enabled;
  let successVal = Number.isFinite(k.mc_success)
    ? fmtPct(k.mc_success * 100)
    : "—";
  if (heEnabled && Number.isFinite(Number(heRate))) {
    successVal = `${Number.isFinite(k.mc_success) ? fmtPct(k.mc_success * 100) : "—"} <span class="small" title="With home equity contingency">(+HE: ${fmtPct(Number(heRate) * 100)})</span>`;
  }
  // Item 3.5 (F6): a non-fixed-real spending policy (Guyton-Klinger /
  // floor-ceiling band) changes what "success" means -- the household's
  // own spending flexed to avoid running out, so this is "survived having
  // cut", not "funded as asked" at the plan's normal spending level.
  // Mandatory disclosure: the worst modelled cut alongside the percentage,
  // and the label/tooltip state the conditional meaning explicitly.
  const spendPolicyActive =
    lastBuildSummary && lastBuildSummary.spending_policy_active;
  const worstCutPct =
    lastBuildSummary && lastBuildSummary.worst_modeled_spending_cut_pct;
  const disclosure = mcSuccessDisclosure(lastBuildSummary, rothPolicyValue());
  let successLabel = disclosure.label;
  let successTitle = disclosure.title;
  if (spendPolicyActive) {
    successLabel = "Probability plan is fully funded (conditional on modelled cuts)";
    successTitle =
      "Percentage of simulated scenarios where the guardrail-managed portfolio never failed to " +
      "cover its own, dynamically self-cut withdrawal -- conditional on the modelled spending " +
      "cuts, not funded-as-asked spending at the plan's normal level.";
    if (Number.isFinite(Number(worstCutPct))) {
      successVal += ` <span class="small" title="Worst single-year spending cut modeled across simulated scenarios">(worst cut: ${fmtPct(Number(worstCutPct) * 100)})</span>`;
    }
  }
  const metrics = [
    {
      label: "Projected final portfolio",
      val: Number.isFinite(k.terminal_nw) ? fmtMoney(k.terminal_nw) : "—",
      html: false,
    },
    {
      label: "After-tax net worth",
      val: Number.isFinite(k.after_tax_terminal_nw)
        ? fmtMoney(k.after_tax_terminal_nw)
        : "—",
      html: false,
    },
    {
      label: successLabel,
      val: successVal,
      html:
        (heEnabled && Number.isFinite(Number(heRate))) ||
        (spendPolicyActive && Number.isFinite(Number(worstCutPct))),
      title: successTitle,
    },
    {
      label: "Lifetime taxes",
      val: Number.isFinite(k.lifetime_tax) ? fmtMoney(k.lifetime_tax) : "—",
      html: false,
    },
  ];
  const cards = metrics
    .map(
      (m) =>
        `<div class="plan-kpi-card"><div class="plan-kpi-value">${m.html ? m.val : esc(m.val)}</div><div class="plan-kpi-label"${m.title ? ` title="${esc(m.title)}"` : ""}>${esc(m.label)}</div></div>`,
    )
    .join("");
  return `<div class="plan-kpi-section"><div class="plan-kpi-head"><span>Last build results</span><button class="btn tiny" type="button" data-step-id="reports_and_review">Build &amp; Results &rarr;</button></div><div class="plan-kpi-grid">${cards}</div></div>`;
}

/* ── 5.8 Closeout checklist ── */
const CLOSEOUT_ITEMS = [
  {
    key: "sections_complete",
    label: "All required sections complete",
    auto: () => !!(planLoaded && !overallStats().missing.length),
  },
  {
    key: "results_reviewed",
    label: "Results reviewed (visited Results tab)",
    auto: null,
  },
  { key: "workbook_downloaded", label: "Workbook downloaded", auto: null },
  {
    key: "assumptions_confirmed",
    label: "Key assumptions confirmed (horizon, return rate, spending)",
    auto: null,
  },
];
export function getCloseoutState() {
  try {
    return JSON.parse(localStorage.getItem("rpCloseoutChecks") || "{}");
  } catch (_e) {
    return {};
  }
}
export function closeoutChecklistHtml() {
  if (!planLoaded) return "";
  const state = getCloseoutState();
  const finalized = !!state.plan_finalized;
  let allDone = true;
  const itemsHtml = CLOSEOUT_ITEMS.map((item) => {
    const autoDone = !!(item.auto && item.auto());
    const done = autoDone || !!state[item.key];
    if (!done) allDone = false;
    const autoNote = autoDone ? ' <span class="small">(auto)</span>' : "";
    const onChange = autoDone
      ? ""
      : ` data-on-change="toggleCloseoutItem('${esc(item.key)}',this.checked)"`;
    return `<label class="closeout-item${done ? " done" : ""}"><input type="checkbox"${done ? " checked" : ""}${autoDone ? " disabled" : ""}${onChange}> ${esc(item.label)}${autoNote}</label>`;
  }).join("");
  const finalBadge = finalized
    ? `<div class="plan-final-badge">Plan marked as final &#10003; &nbsp;<button class="btn tiny" type="button" data-on-click="clearPlanFinal()">Clear</button></div>`
    : "";
  const finalBtn =
    allDone && !finalized
      ? `<div style="margin-top:10px"><button class="btn primary" type="button" data-on-click="markPlanFinal()">Mark plan as final</button></div>`
      : "";
  return `<div class="closeout-checklist" data-help-section="start.closeout"><div class="closeout-head"><h3>Plan closeout checklist ${window.RPHelp?.sectionButtonHtml("start.closeout") || ""}</h3><p class="small" data-kind="state">Check each item when done. Advisory only — does not lock editing.</p></div>${finalBadge}<div class="closeout-items">${itemsHtml}</div>${finalBtn}</div>`;
}
export function toggleCloseoutItem(key, checked) {
  try {
    const s = getCloseoutState();
    s[key] = checked;
    localStorage.setItem("rpCloseoutChecks", JSON.stringify(s));
  } catch (_e) {}
  renderMain();
}
export function markPlanFinal() {
  try {
    const s = getCloseoutState();
    s.plan_finalized = true;
    localStorage.setItem("rpCloseoutChecks", JSON.stringify(s));
  } catch (_e) {}
  renderMain();
}
export async function clearPlanFinal() {
  if (
    !(await showInAppConfirm("The plan can be re-finalized at any time.", {
      title: "Clear Final Marker",
      confirmLabel: "Clear",
      variant: "warn",
    }))
  )
    return;
  try {
    const s = getCloseoutState();
    delete s.plan_finalized;
    localStorage.setItem("rpCloseoutChecks", JSON.stringify(s));
  } catch (_e) {}
  renderMain();
}

// Wave 6.4 ("leaves inward" ES-module migration): converted to a real ES
// module. No cross-file mutable state (verified: nothing outside this file
// reads or writes this file's module-level consts/let), so only the
// functions below need the window bridge, for dashboard.js's calls and this
// file's own inline onclick/oninput HTML attributes.
Object.assign(window, {
  planKpiMetricsHtml,
  closeoutChecklistHtml,
  });
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { clearPlanFinal, markPlanFinal, toggleCloseoutItem });
