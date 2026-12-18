import { showFailure, emptyStateHtml } from "./dashboard_decomp_save_errors.js";
import { featureHiddenWhileOff } from "./dashboard_decomp_strategy_workspace.js";
/* Assets & Protection: liabilities, note receivables, 529 education accounts,
   and the "other assets" item table -- extracted from dashboard.js by
   tools/js_codemod/extract_module.mjs.

   First domain cluster of the Wave 6.4 domain-module split (see
   documentation/archive/superpowers/specs/2026-08-10-dashboard-js-split-codemod-design.md),
   following the shared-core extraction that produced
   dashboard_decomp_row_model.js. Selected as a connected component of
   dashboard.js's internal call graph (tools/js_codemod/find_clusters.mjs),
   stable across fan-in cutoffs 3 through 8.

   Loaded BEFORE dashboard.js, in the same position as
   dashboard_decomp_row_model.js -- not after it with the other leaves.
   dashboard.js ends its module body with a queueMicrotask() that schedules the
   real boot work, and a microtask checkpoint runs after that script's
   evaluation, so it can fire before a LATER module script has evaluated. This
   module's own top level is nothing but declarations and one Object.assign, so
   it has no evaluation-time dependency on dashboard.js and is safe to run
   first.

   The four constant tables (LIABILITY_LABELS, LIABILITY_TYPES,
   LIABILITY_TYPE_FIELDS, OTHER_ASSET_TYPES) moved with the code: they are read
   by this cluster and by nothing else anywhere in the repo, so leaving them in
   dashboard.js would have stranded them behind four generated window accessors
   that exist to serve exactly one other file.

   What this module still reaches back into dashboard.js for, all through the
   generated window bridge and all verified present before this pass landed:
   the function renderMain (a reassigned monkey-patch chain, exposed via a get
   accessor, so a bare call here gets the live decorated implementation), the
   read-only state rows/searchText/planSource/dirty, and the writable state
   activeStep/lastBuildOk (both `let`, both with set accessors). */

export const OTHER_ASSET_TYPES = [
  "Auto",
  "Boat",
  "Start-up Equity",
  "Art",
  "Collectible",
  "Other",
];

export function otherAssetRows() {
  return rows
    .filter(isEditable)
    .filter(
      (r) =>
        r.section === "Other Assets" &&
        norm(r.subsection).startsWith("other_asset"),
    );
}

export function otherAssetSubsections() {
  return [
    ...new Set(
      otherAssetRows()
        .map((r) => String(r.subsection || ""))
        .filter(Boolean),
    ),
  ].sort((a, b) => {
    const na = Number((a.match(/(\d+)/) || [])[1] || 0),
      nb = Number((b.match(/(\d+)/) || [])[1] || 0);
    return na - nb || a.localeCompare(b);
  });
}

export function otherAssetRow(sub, label) {
  return otherAssetRows().find(
    (r) => r.subsection === sub && norm(r.label) === norm(label),
  );
}

export function otherAssetTypeCell(r) {
  if (!r) return '<span class="small">—</span>';
  const cur = String(valOf(r) || "").trim();
  return `<select data-row="${r.row_index}" data-on-change="editValue(${r.row_index},this.value,this)" data-on-focus="showFieldHelp(${r.row_index})">${OTHER_ASSET_TYPES.map((t) => `<option value="${esc(t)}" ${norm(t) === norm(cur) ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
}

export function otherAssetInputCell(sub, label, placeholder = "") {
  const r = otherAssetRow(sub, label);
  if (!r) return '<span class="small">—</span>';
  return `<input class="year-cell" type="${isDateField(r) ? "date" : "text"}" value="${esc(displayValueForInput(r, valOf(r)))}" placeholder="${esc(placeholder || r.schema?.default || "")}" data-on-input="editValue(${r.row_index},this.value,this)" data-on-focus="beginEdit(${r.row_index},this)" data-on-blur="finishEdit(${r.row_index},this)">`;
}

// How a sale is taxed (src/other_asset_tax.py); blank = the type's default, named in the first option.
export function otherAssetTreatmentCell(sub) {
  const r = otherAssetRow(sub, "tax_treatment"), t = norm(valOf(otherAssetRow(sub, "type")) || "");
  if (!r) return '<span class="small">—</span>';
  const def = /auto|boat|vehicle|car|truck|rv/.test(t) ? "Not taxed" : /(^|_)art($|_)|collectible/.test(t) ? "Taxed on gains (collectible)" : "Taxed on gains";
  return `<select aria-label="Tax treatment" data-on-change="editValue(${r.row_index},this.value,this)" data-on-focus="showFieldHelp(${r.row_index})">${["", "Not taxed", "Taxed on gains", "Taxed on gains (collectible)"].map((o) => `<option value="${esc(o)}" ${o === String(valOf(r) || "") ? "selected" : ""}>${esc(o || `Default: ${def}`)}</option>`).join("")}</select>`;
}

export function renderOtherAssetItemsTable() {
  const subs = otherAssetSubsections();
  let html = `<details data-help-section="assets_special.other_asset_items"><summary>Other Asset Items ${window.RPHelp?.sectionButtonHtml("assets_special.other_asset_items") || ""}</summary><div class="field-list">`;
  html += `<div class="table-actions"><select id="newOtherAssetType">${OTHER_ASSET_TYPES.map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join("")}</select><button class="btn" type="button" data-requires-app="1" data-on-click="addOtherAssetItem()">Add asset</button></div>`;
  if (!subs.length) {
    return (
      html +
      emptyStateHtml("No other assets yet. Pick a type above, then add each auto, boat, start-up stake, piece of art or other item outside your portfolio.", { label: "Add the first asset", attrs: 'data-requires-app="1" data-on-click="addOtherAssetItem()"' }) + "</div></details>"
    );
  }
  html += `<div class="matrix-wrap" role="region" aria-label="Other assets" tabindex="0"><table class="matrix-table"><thead><tr><th>Type</th><th>Name</th><th>Value</th><th>As-of date</th><th>Annual +/- %</th><th>Basis</th><th>Purchase date</th><th>Sell date</th><th>Tax treatment</th><th></th></tr></thead><tbody>`;
  subs.forEach((sub) => {
    html += `<tr><td>${otherAssetTypeCell(otherAssetRow(sub, "type"))}</td><td>${otherAssetInputCell(sub, "name")}</td><td>${otherAssetInputCell(sub, "value")}</td><td>${otherAssetInputCell(sub, "as_of_date")}</td><td>${otherAssetInputCell(sub, "annual_appreciation_pct")}</td><td>${otherAssetInputCell(sub, "basis")}</td><td>${otherAssetInputCell(sub, "purchase_date")}</td><td>${otherAssetInputCell(sub, "sell_date")}</td><td>${otherAssetTreatmentCell(sub)}</td><td>${deleteIconBtn(`deleteOtherAssetItem('${escJs(sub)}')`)}</td></tr>`;
  });
  html +=
    '</tbody></table></div></div></details>';
  return html;
}

export async function addOtherAssetItem() {
  try {
    if (!(await saveBeforeStructuralChange())) return;
    const typ =
      (document.getElementById("newOtherAssetType") || {}).value || "Auto";
    const out = await api("/api/other-asset/add", {
      method: "POST",
      body: JSON.stringify({ asset_type: typ }),
    });
    await loadAll({ source: planSource, preferLocal: false, silent: true });
    activeStep = "assets_special";
    showMessage(out.message || "Other asset added.");
  } catch (e) {
    showFailure("Could not add the asset.", "Check the fields, then try again.", e);
  }
}

export async function deleteOtherAssetItem(subsection) {
  if (!subsection) return;
  if (
    !(await showInAppConfirm("This cannot be undone.", {
      title: "Delete Asset",
      confirmLabel: "Delete",
      variant: "danger",
    }))
  )
    return;
  try {
    if (!(await saveBeforeStructuralChange())) return;
    const out = await api("/api/other-asset/delete", {
      method: "POST",
      body: JSON.stringify({ subsection }),
    });
    dirty.clear();
    lastBuildOk = false;
    await loadAll({ source: planSource, preferLocal: false, silent: true });
    activeStep = "assets_special";
    renderMain();
    showMessage(out.message || "Other asset deleted.");
  } catch (e) {
    showFailure("Could not delete the asset.", "Reload the page and try again.", e);
  }
}

export function noteReceivableSubsections() {
  return [
    ...new Set(
      noteReceivableRows()
        .map((r) => String(r.subsection || ""))
        .filter((sub) => /^Note\s+\d+$/i.test(sub) || sub === "Summary"),
    ),
  ].sort((a, b) => {
    const na = Number((a.match(/(\d+)/) || [])[1] || 0),
      nb = Number((b.match(/(\d+)/) || [])[1] || 0);
    return na - nb || a.localeCompare(b);
  });
}

export function noteReceivableRow(sub, label) {
  return noteReceivableRows().find(
    (r) => r.subsection === sub && norm(r.label) === norm(label),
  );
}

export function renderNoteInterestTable(sub) {
  const interestSub =
    sub === "Summary" ? "Interest by Year" : `${sub} Interest`;
  const rs = rows
    .filter(isEditable)
    .filter(
      (r) => r.section === "Note Receivable" && r.subsection === interestSub,
    );
  if (!rs.length) return "";
  const years = [
    ...new Set(rs.map((r) => String(r.label || "")).filter(Boolean)),
  ].sort(
    (a, b) =>
      (Number(a) || 0) - (Number(b) || 0) || String(a).localeCompare(String(b)),
  );
  let html = `<div data-help-section="assets_special.note_interest"><div class="help-section-head">${(window.RPHelp?.sectionButtonHtml("assets_special.note_interest") || "")}</div><div class="matrix-wrap" role="region" aria-label="Note receivable interest schedule" tabindex="0"><table class="matrix-table"><thead><tr><th>Schedule</th>${years.map((y) => `<th>${esc(y)}</th>`).join("")}</tr></thead><tbody><tr><td>Interest income</td>`;
  years.forEach((y) => {
    const r = rs.find((x) => String(x.label) === String(y));
    html += `<td>${r ? `<input class="year-cell" type="text" value="${esc(displayValueForInput(r, valOf(r)))}" aria-label="Note interest ${esc(y)}" data-on-input="editValue(${r.row_index},this.value,this)" data-on-focus="beginEdit(${r.row_index},this)" data-on-blur="finishEdit(${r.row_index},this)">` : '<span class="small">—</span>'}</td>`;
  });
  html += `</tr></tbody></table></div></div>`;
  return html;
}

export function renderNoteReceivableTable() {
  const subs = noteReceivableSubsections();
  let html = "";
  html += `<div class="table-actions" data-help-section="assets_special.notes_receivable"><button class="btn" type="button" data-requires-app="1" data-on-click="addNoteReceivable()">Add note</button>${(window.RPHelp?.sectionButtonHtml("assets_special.notes_receivable") || "")}</div>`;
  if (!subs.length)
    return (
      html +
      emptyStateHtml("No notes receivable yet. Add one for each loan someone owes you, such as a promissory note.", { label: "Add the first note", attrs: 'data-requires-app="1" data-on-click="addNoteReceivable()"' })
    );
  subs.forEach((sub) => {
    const nameRow = noteReceivableRow(sub, "name");
    const label = nameRow ? String(valOf(nameRow) || sub) : sub;
    const body =
      noteReceivableRows()
        .filter((r) => r.subsection === sub && norm(r.label) !== "name")
        .map(fieldHtml)
        .join("") + renderNoteInterestTable(sub);
    html += `<details><summary><span>${esc(label)}</span> ${deleteIconBtn(`deleteNoteReceivable('${escJs(sub)}')`)}</summary><div class="field-list">${nameRow ? fieldHtml(nameRow) : ""}${body}</div></details>`;
  });
  return html;
}

export async function addNoteReceivable() {
  try {
    if (!(await saveBeforeStructuralChange())) return;
    const out = await api("/api/note-receivable/add", {
      method: "POST",
      body: JSON.stringify({}),
    });
    await loadAll({ source: planSource, preferLocal: false, silent: true });
    activeStep = "assets_special";
    showMessage(out.message || "Note added.");
  } catch (e) {
    showFailure("Could not add the note.", "Check the fields, then try again.", e);
  }
}

export async function deleteNoteReceivable(subsection) {
  if (!subsection) return;
  if (
    !(await showInAppConfirm("This cannot be undone.", {
      title: "Delete Note",
      confirmLabel: "Delete",
      variant: "danger",
    }))
  )
    return;
  try {
    if (!(await saveBeforeStructuralChange())) return;
    const out = await api("/api/note-receivable/delete", {
      method: "POST",
      body: JSON.stringify({ subsection }),
    });
    dirty.clear();
    lastBuildOk = false;
    await loadAll({ source: planSource, preferLocal: false, silent: true });
    activeStep = "assets_special";
    renderMain();
    showMessage(out.message || "Note deleted.");
  } catch (e) {
    showFailure("Could not delete the note.", "Reload the page and try again.", e);
  }
}

// Extracted from renderWithdrawalStrategy() in dashboard.js (size ratchet).
// Start/end year are the smooth_window controls and are irrelevant in
// optimize mode -- it uses hsa_consume_by (a deadline) and
// hsa_min_ending_balance (a floor) instead.
export function hsaOptimizeVisibleRows(hsa) {
  return hsa.filter((r) =>
    ["hsa_consume_by", "hsa_min_ending_balance"].includes(norm(r.label)),
  );
}

export function renderHsaPolicyOnOtherAssets(rs) {
  const gr = (rs || []).filter((r) => r.section === "HSA Policy");
  if (!gr.length) return "";
  const modeRow = gr.find(
    (r) =>
      norm(r.subsection) === "withdrawals" &&
      norm(r.label) === "hsa_withdrawal_mode",
  );
  // #213: hsa_withdrawal_end_year sorted before hsa_withdrawal_start_year
  // under the generic dependency sort's alphabetical tie-break ("end" < "start"
  // lexicographically) -- force chronological order for this one pair.
  const withdrawalRows = sortRowsByDependency(
    gr.filter((r) => norm(r.subsection) === "withdrawals"),
  ).sort((a, b) => {
    const rank = (r) =>
      norm(r.label) === "hsa_withdrawal_start_year"
        ? 0
        : norm(r.label) === "hsa_withdrawal_end_year"
          ? 1
          : -1;
    return rank(a) - rank(b);
  });
  const contribRows = sortRowsByDependency(
    gr.filter((r) => norm(r.subsection) === "contributions"),
  );
  const rolloverRows = sortRowsByDependency(
    gr.filter((r) => norm(r.subsection) === "spousal_rollover"),
  );
  const otherRows = sortRowsByDependency(
    gr.filter(
      (r) =>
        !["withdrawals", "contributions", "spousal_rollover"].includes(
          norm(r.subsection),
        ),
    ),
  );
  // #213: one collapsible HSA section instead of up to 4 -- compact
  // sub-headings inside, not separate nested <details>.
  let body = `<div class="help-section-head" data-help-section="assets_special.hsa_withdrawals">${(window.RPHelp?.sectionButtonHtml("assets_special.hsa_withdrawals") || "")}</div>${withdrawalRows.map(fieldHtml).join("")}`;
  if (contribRows.length)
    body += `<h4 class="group-title" data-help-section="assets_special.hsa_contributions">Contributions ${(window.RPHelp?.sectionButtonHtml("assets_special.hsa_contributions") || "")}</h4>${contribRows.map(fieldHtml).join("")}`;
  if (rolloverRows.length)
    body += `<h4 class="group-title">Spousal Rollover</h4>${rolloverRows.map(fieldHtml).join("")}`;
  if (otherRows.length)
    body += `<h4 class="group-title">Other HSA controls</h4>${otherRows.map(fieldHtml).join("")}`;
  // Nested inside the same collapsible HSA section, not a sibling <details>
  // block -- the schedule is a consequence of hsa_withdrawal_mode above it,
  // not an independent settings group.
  body += renderHsaSchedule();
  return `<details><summary>HSA</summary><div class="field-list">${body}</div></details>`;
}

// #330 §5.2 (W12) / P8 · Q6 (W13): one module-gated row group on an
// otherwise-ungated page. `on` decides whether the gated note renders; the
// rows themselves render either way, which is the no-hidden-data invariant.
// `before`/`after` carry the group's own copy and controls.
export function moduleGatedAssetGroup(rsAll, g, key, on, before, after, skip) {
  if (!on && featureHiddenWhileOff(key)) return ""; // item #330: an off auto-off feature has no screen
  const grAll = rsAll.filter(
    (r) => friendlyGroup(r) === g && !(skip && skip(r)),
  );
  const note = on ? "" : featureGatedNote(key, { title: g, rows: grAll });
  if (!grAll.length && !note) return "";
  return `<details><summary>${esc(g)}</summary><div class="field-list">${note}${before || ""}${grAll.map(fieldHtml).join("")}${after || ""}</div></details>`;
}

// The two Family & Business groups (#330 §4.2's domain 8) that live in this
// page's rows. `only` renders one of them, for renderAssetsSpecial()'s own
// group loop; omitted, both, for the Family & Business nav step.
export function familyBusinessGroupsHtml(rsAll, only) {
  const parts = [];
  if (!only || only === "529 Plans") {
    // Defensive: rowModuleGate() returns null if the server payload's
    // section_gates ever omits this section (stale/incomplete payload --
    // every csv_sections-declared module's section is always present in
    // production, per config_service.py's _module_gates()). Missing gate is
    // treated the same as dashboard.js's own rowGateStatus() treats it: not
    // gated off, so the rows render normally rather than throwing.
    const eduGate = rowModuleGate("Education Funding");
    parts.push(
      moduleGatedAssetGroup(
        rsAll,
        "529 Plans",
        "education_funding_529",
        eduGate ? optionalFunctionEnabled(eduGate.key) : true,
        `<div class="help-section-head" data-help-section="assets_special.education_529">${(window.RPHelp?.sectionButtonHtml("assets_special.education_529") || "")}</div>`,
        `<div class="table-actions"><button class="btn" type="button" data-requires-app="1" data-on-click="addEducation529Section()">Add 529 section</button></div>`,
      ),
    );
  }
  if (!only || only === "Equity Compensation") {
    const equityGate = rowModuleGate("Equity Compensation");
    parts.push(
      moduleGatedAssetGroup(
        rsAll,
        "Equity Compensation",
        "equity_compensation",
        equityGate ? optionalFunctionEnabled(equityGate.key) : true,
      ),
    );
  }
  return parts.join("");
}

// #330 P8 / Q6 (W13): the Family & Business nav group's page. These rows keep
// their existing home on Other Assets & Debts -- nothing moved, and
// sourceStepForRow() still attributes them there, so Build Impact, the Field
// Finder and the closeout checklist are untouched. This is a second way IN,
// the same shape as W9's socialSecurityOptimizePanelHtml() (Social Security
// has no page of its own either; Optimize filters income_retirement's rows
// and links out for the rest). It exists because Plan Features groups
// Education Funding and Equity Compensation under "Family & Business" and
// the left nav had nowhere by that name to send the reader afterwards.
export function renderFamilyBusiness() {
  if (searchText.trim()) return renderFields("family_business");
  const html = familyBusinessGroupsHtml(
    rowsForStep("assets_special", { includeInactive: true }),
  );
  const note = `<div class="field-list"><div class="section-note" data-kind="state" data-help-section="assets_special.family_business">Also editable in place on <button class="btn linklike" type="button" data-step-id="assets_special">Other Assets & Debts</button>. ${(window.RPHelp?.sectionButtonHtml("assets_special.family_business") || "")}</div></div>`;
  return note + (html || '<div class="field-list"><p>No fields in this step.</p></div>');
}

// Account Tax Basis: where each account type stands for the (experimental, default OFF) cash pair-status tax, and the inputs
// the Roth and HSA rules need. Pre-tax needs nothing; taxable is taxed through the Sales Ledger.
export function renderAccountTaxBasis() {
  if (searchText.trim()) return renderFields("account_tax_basis");
  const note = `<div class="field-list"><div class="section-note" data-kind="state">Used only when Cash Pair Status Tax is on (off by default). Step Help lists what each account type needs.</div></div>`;
  return note + renderFields("account_tax_basis");
}

export function renderAssetsSpecial() {
  if (searchText.trim()) return renderFields("assets_special");
  const rs = rowsForStep("assets_special");
  // #330 §5.2 (W12): 529/Equity Compensation/Hybrid LTC rows are filtered out
  // of `rs` above by rowsForStep()'s own default active-only filter (their
  // module is off), which is why the groups below used to `return` early --
  // there was nothing in `rs` to render even if they hadn't. That early
  // return is exactly the no-hidden-data invariant violation §5.2 exists to
  // close, so these three groups fetch their own rows WITH inactive ones
  // included, rather than widening the invariant fix to every other kind of
  // inactivity (mode-dependent fields, etc.) this step's shared `rs` also
  // filters -- those are unrelated to a module being off and stay filtered.
  const rsAll = rowsForStep("assets_special", { includeInactive: true });
  const groups = [
    "Other Asset Items",
    "Note Receivable",
    "HSA",
    "529 Plans",
    "Equity Compensation",
    "LTC/Life Policy",
  ];
  // #338 W-E: home value, basis and the mortgage balance are always in
  // effect (design 2026-09-24 §6) -- never gated by Next Housing Move.
  let html = `<details><summary>Primary home</summary><div class="field-list">${primaryHomeFieldsHtml(rowsForStep("spending_mortgage_events"))}</div></details>`;
  groups.forEach((g, idx) => {
    const gr = rs.filter((r) => friendlyGroup(r) === g);
    if (g === "Other Asset Items") {
      html += renderOtherAssetItemsTable();
      return;
    }
    if (g === "Note Receivable") {
      html += `<details><summary>Note Receivable</summary><div class="field-list">${renderNoteReceivableTable()}</div></details>`;
      return;
    }
    if (g === "HSA") {
      html += renderHsaPolicyOnOtherAssets(rs);
      return;
    }
    // #330 §5.2 (W12): each of these three groups used to `return` with
    // nothing rendered at all when its module was off -- the no-hidden-data
    // invariant violation (a household's already-entered 529/equity-comp/
    // Hybrid-LTC rows would vanish behind the switch). `grAll` re-includes
    // the rows rowsForStep()'s default active filter drops for exactly that
    // reason, and featureGatedNote() replaces the blackout with a note (plus
    // an inline switch) that still leaves the rows themselves visible below.
    // #330 P8 / Q6 (W13): the 529 Plans and Equity Compensation halves of
    // that fix moved into moduleGatedAssetGroup() so the Family & Business
    // nav step renders the same two blocks from the same code.
    if (g === "529 Plans" || g === "Equity Compensation") {
      html += familyBusinessGroupsHtml(rsAll, g);
      return;
    }
    if (g === "LTC/Life Policy") {
      // The Hybrid LTC enable switch lives on Plan Features only.
      html += moduleGatedAssetGroup(
        rsAll,
        g,
        "hybrid_ltc_policy",
        ltcLifePolicyModuleEnabled(),
        "",
        "",
        (r) =>
          r.section === "Hybrid LTC" &&
          norm(r.subsection || "") === "settings" &&
          norm(r.label) === "enabled",
      );
      return;
    }
    if (gr.length)
      html += `<details><summary>${esc(g)}</summary><div class="field-list">${gr.map(fieldHtml).join("")}</div></details>`;
  });
  html += renderHELOCInputsOnOtherPage();
  html += renderLiabilitiesTable();
  return html || '<div class="field-list"><p>No fields in this step.</p></div>';
}

export async function addEducation529Section() {
  try {
    if (!(await saveBeforeStructuralChange())) return;
    const out = await api("/api/education-529/add", {
      method: "POST",
      body: JSON.stringify({}),
    });
    await loadAll({ source: planSource, preferLocal: false, silent: true });
    activeStep = "assets_special";
    showMessage(out.message || "529 section added.");
  } catch (e) {
    showFailure("Could not add the 529 account.", "Reload the page and try again.", e);
  }
}

export function renderHELOCInputsOnOtherPage() {
  const rs = rows.filter(
    (r) => isEditable(r) && r.section === "HELOC" && r.subsection === "Setup",
  );
  if (!rs.length) return "";
  const enabledRow = rs.find((x) => norm(x.label) === "heloc_enabled");
  if (!helocModuleEnabled())
    return enabledRow
      ? `<details data-help-section="heloc_strategy.inputs"><summary>HELOC modeling inputs</summary><div class="field-list"><div class="section-note" data-kind="state">HELOC strategy is turned off.</div>${fieldHtml(enabledRow)}</div></details>`
      : "";
  const ordered = [
    "heloc_enabled",
    "heloc_credit_limit",
    "heloc_draw_end_year",
    "heloc_initial_rate_pct",
    "heloc_rate_drift_bps_yr",
    "heloc_repayment_years",
  ];
  const list = [];
  ordered.forEach((l) => {
    const r = rs.find((x) => norm(x.label) === l);
    if (r) list.push(r);
  });
  rs.forEach((r) => {
    if (!list.includes(r)) list.push(r);
  });
  // #214: this used to fully duplicate the HELOC Strategy page's editable
  // fields here too (same rows, so edits never went out of sync, but two
  // full edit forms for one set of terms reads as redundant). Read-only
  // summary + a link to the one place to actually change it.
  const summaryRows = list
    .map(
      (r) =>
        `<div class="impact-row"><span>${esc(humanLabel(r.label, r))}</span><strong>${esc(displayValueForInput(r, valOf(r)) || "—")}</strong></div>`,
    )
    .join("");
  return `<details><summary>HELOC modeling inputs</summary><div class="field-list"><div class="help-section-head" data-help-section="assets_special.heloc_summary">${(window.RPHelp?.sectionButtonHtml("assets_special.heloc_summary") || "")}</div>${summaryRows}<div class="table-actions"><button class="btn" type="button" data-step-id="heloc_strategy">Open HELOC strategy page</button></div></div></details>`;
}

export const LIABILITY_TYPES = [
  { v: "auto", t: "Auto loan" },
  { v: "heloc", t: "HELOC" },
  { v: "student_loan", t: "Student loan" },
  { v: "credit_card", t: "Credit card" },
  { v: "other", t: "Other" },
];

export const LIABILITY_LABELS = {
  liability_id: "ID",
  type: "Type",
  label: "Name",
  balance: "Balance",
  interest_rate: "Interest rate %",
  monthly_payment: "Monthly payment",
  start_year: "Start year",
  payoff_year: "Payoff year",
  payoff_month: "Payoff month (1-12)",
  carry_zero: "Carry $0 after payoff",
  notes: "Notes",
};

export const LIABILITY_TYPE_FIELDS = {
  auto: ["balance", "interest_rate", "monthly_payment", "payoff_year", "payoff_month", "carry_zero"],
  heloc: [
    "balance",
    "interest_rate",
    "monthly_payment",
    "start_year",
    "payoff_year",
    "payoff_month",
    "carry_zero",
  ],
  student_loan: ["balance", "interest_rate", "monthly_payment", "payoff_year", "payoff_month", "carry_zero"],
  // Revolving debt: no payment = interest-only; with a payoff date it is paid off then and carries $0 after.
  credit_card: ["balance", "interest_rate", "monthly_payment", "payoff_year", "payoff_month", "carry_zero"],
  other: [
    "balance",
    "interest_rate",
    "monthly_payment",
    "start_year",
    "payoff_year",
    "payoff_month",
    "carry_zero",
  ],
};

export function liabilityFieldsForType(type) {
  return (
    LIABILITY_TYPE_FIELDS[String(type || "other").toLowerCase()] ||
    LIABILITY_TYPE_FIELDS.other
  );
}

export function updateLiability(i, col, val) {
  const d = ensureLiabilityRows().data;
  if (d[i]) {
    d[i][col] = val;
    markLiabilitiesDirty();
  }
}

export function setLiabilityType(i, val) {
  const d = ensureLiabilityRows().data;
  if (d[i]) {
    d[i].type = val;
    markLiabilitiesDirty();
    renderMain();
  }
}

export function addLiability() {
  const h = ensureLiabilityRows();
  const row = {};
  h.header.forEach((c) => (row[c] = ""));
  row.liability_id = "liab_" + Date.now().toString(36);
  row.type = "auto";
  row.label = "";
  h.data.push(row);
  markLiabilitiesDirty();
  renderMain();
  setTimeout(() => {
    const f = document.querySelector('.lot-table input[data-lcol="label"]');
    if (f) f.focus();
  }, 0);
}

export async function deleteLiability(i) {
  if (
    !(await showInAppConfirm("This cannot be undone.", {
      title: "Delete Liability",
      confirmLabel: "Delete",
      variant: "danger",
    }))
  )
    return;
  ensureLiabilityRows().data.splice(i, 1);
  markLiabilitiesDirty();
  renderMain();
}

export function renderLiabilitiesTable() {
  const h = ensureLiabilityRows();
  const cols = [
    "label",
    "balance",
    "interest_rate",
    "monthly_payment",
    "start_year",
    "payoff_year",
    "payoff_month",
    "carry_zero",
    "notes",
  ];
  let html = `<details><summary>Liabilities</summary><div class="field-list"><div class="table-actions" data-help-section="assets_special.liabilities"><button class="btn" type="button" data-requires-app="1" data-on-click="addLiability()">Add liability</button>${(window.RPHelp?.sectionButtonHtml("assets_special.liabilities") || "")}</div><div class="lot-table-wrap"><table class="lot-table"><thead><tr><th>Type</th>${cols.map((c) => `<th>${esc(LIABILITY_LABELS[c] || humanLabel(c))}</th>`).join("")}<th>Actions</th></tr></thead><tbody>`;
  if (!h.data.length) {
    html += `<tr><td colspan="${cols.length + 2}">${emptyStateHtml("No liabilities yet. Add each loan or debt the plan should pay down, such as a car loan.", { label: "Add the first liability", attrs: 'data-requires-app="1" data-on-click="addLiability()"' })}</td></tr>`;
  }
  h.data.forEach((r, i) => {
    const type = String(r.type || "other").toLowerCase();
    const allowed = liabilityFieldsForType(type);
    html += "<tr>";
    html += `<td data-label="Type"><select data-on-change="setLiabilityType(${i},this.value)">${LIABILITY_TYPES.map((o) => `<option value="${o.v}" ${type === o.v ? "selected" : ""}>${esc(o.t)}</option>`).join("")}</select></td>`;
    cols.forEach((c) => {
      const lbl = esc(LIABILITY_LABELS[c] || humanLabel(c));
      if (c === "label" || c === "notes") {
        html += `<td data-label="${lbl}"><input data-lcol="${esc(c)}" type="text" value="${esc(r[c] || "")}" data-on-input="updateLiability(${i},'${esc(c)}',this.value)"></td>`;
        return;
      }
      const shown = allowed.includes(c);
      if (!shown) {
        html += `<td data-label="${lbl}"><span class="small">—</span></td>`;
        return;
      }
      if (c === "carry_zero") {
        const on = !["no", "false", "0", "n"].includes(String(r[c] || "").trim().toLowerCase());
        html += `<td data-label="${lbl}"><input data-lcol="carry_zero" type="checkbox" ${on ? "checked" : ""} data-on-change="updateLiabilityChecked(${i},'carry_zero',this.checked)"></td>`;
        return;
      }
      const isMoney = c === "balance" || c === "monthly_payment";
      const isYear = c === "start_year" || c === "payoff_year" || c === "payoff_month";
      if (isMoney) {
        html += `<td data-label="${lbl}"><input class="tiny" data-lcol="${esc(c)}" type="text" value="${esc(currencyDisplay(r[c] || ""))}" data-on-input="updateLiabilityMoney(${i},'${esc(c)}',this.value)" data-on-focus="moneyInputFocus(this)" data-on-blur="moneyInputBlur(this)"></td>`;
      } else if (isYear) {
        html += `<td data-label="${lbl}"><input class="tiny" data-lcol="${esc(c)}" type="number" step="1" value="${esc(r[c] || "")}" data-on-input="updateLiability(${i},'${esc(c)}',this.value)"></td>`;
      } else {
        html += `<td data-label="${lbl}"><input class="tiny" data-lcol="${esc(c)}" type="number" step="0.01" value="${esc(r[c] || "")}" data-on-input="updateLiability(${i},'${esc(c)}',this.value)"></td>`;
      }
    });
    html += `<td data-label="Actions">${deleteIconBtn(`deleteLiability(${i})`)}</td></tr>`;
  });
  html += `</tbody></table></div></div></details>`;
  return html;
}

// Every export above is also on window for callers that still use bare globals (W3-02 removes entries as
// callers move to import). The markup reaches actions through the action registry at the end of the file.
Object.assign(window, {
  addOtherAssetItem,
  deleteOtherAssetItem,
  addNoteReceivable,
  deleteNoteReceivable,
  hsaOptimizeVisibleRows,
  renderHsaPolicyOnOtherAssets,
  moduleGatedAssetGroup,
  familyBusinessGroupsHtml,
  renderFamilyBusiness,
  renderAccountTaxBasis,
  renderAssetsSpecial,
  addEducation529Section,
  renderHELOCInputsOnOtherPage,
  liabilityFieldsForType,
  renderLiabilitiesTable,
});
export function updateLiabilityChecked(i, col, on) { updateLiability(i, col, on ? "yes" : "no"); }
export function updateLiabilityMoney(i, col, v) { updateLiability(i, col, currencyRaw(v)); }
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { addEducation529Section, addLiability, addNoteReceivable, addOtherAssetItem,
  deleteLiability, deleteNoteReceivable, deleteOtherAssetItem, setLiabilityType, updateLiability, updateLiabilityChecked, updateLiabilityMoney });
