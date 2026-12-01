import { showFailure, emptyStateHtml } from "./dashboard_decomp_save_errors.js";
/* Estate planning and insurance-in-force UI, extracted verbatim from
   dashboard.js as part of the dashboard decomposition.

   Plain classic script sharing dashboard.js's global scope, loaded BEFORE
   dashboard.js in index.html so these globals are defined before dashboard.js's
   end-of-file boot runs. No logic changed; function names, globals, and
   behavior are byte-for-byte identical to the original inline block.

   Owns: the Estate Information page (federal/state exemptions, trusts, gifting,
   step-up, special-needs, other), the insurance-policy group renderer, and the
   life / non-life insurance policy pages plus their add/delete handlers. */
export async function loadEstateStateOptions() {
  try {
    const out = await api("/api/estate-state-options");
    estateStateOptions = out.states || [];
  } catch (e) {
    estateStateOptions = [];
  }
}
export function stateLikeEstateSubsection(sub) {
  const n = norm(sub);
  return (
    ![
      "federal",
      "gifting",
      "trust_structure",
      "step_up",
      "qtip_trust",
      "credit_shelter_trust",
      "sn_beneficiary",
      "sn_trust",
      "sn_able",
      "sn_govbenefits",
    ].includes(n) && !n.startsWith("trust_account")
  );
}
export function estateRowsBySub(sub) {
  return rowsForStep("estate").filter(
    (r) => String(r.subsection || "") === String(sub || ""),
  );
}
// desc: kept for callers; the explanation lives in the help panel (HELP_SECTIONS estate.*).
export function renderEstateSection(title, desc, rs, open = false) {
  if (!rs.length) return "";
  return `<details ${open ? "open" : ""}><summary>${esc(title)}</summary><div class="field-list">${rs.map(fieldHtml).join("")}</div></details>`;
}
export function renderEstateStatesTable() {
  const all = estateStateOptions.length ? estateStateOptions : [];
  const existingSubs = [
    ...new Set(
      rowsForStep("estate")
        .filter((r) => r.section !== "Account Titling")
        .map((r) => String(r.subsection || ""))
        .filter(stateLikeEstateSubsection),
    ),
  ];
  let html = `<details open data-help-section="estate.state_estate_tax"><summary>Exemption: State estate-tax references</summary><div class="field-list"><div class="lot-table-wrap"><table class="lot-table"><thead><tr><th>State</th><th>Estate tax</th><th>Reference exemption</th><th>In plan</th><th>Action</th></tr></thead><tbody>`;
  const names = new Set([...all.map((s) => s.state), ...existingSubs]);
  [...names]
    .sort((a, b) => a.localeCompare(b))
    .forEach((name) => {
      const opt = all.find((s) => s.state === name) || {};
      const has = existingSubs.includes(name);
      html += `<tr><td><b>${esc(name)}</b></td><td>${esc(String(opt.estate || ""))}</td><td>${esc(opt.estate_exempt ? currencyDisplay(opt.estate_exempt) : "n/a")}</td><td>${has ? "Included in Plan Data" : "Reference only"}</td><td>${has ? '<span class="small">editable below</span>' : `<button class="btn" type="button" data-requires-app="1" data-on-click="addEstateState('${esc(name)}')">Add state</button>`}</td></tr>`;
    });
  html += `</tbody></table></div></div></details>`;
  return html;
}
// UX-010: trust type is an enumerated value, chosen rather than typed (the add prompt and the table pulldown).
const TRUST_TYPES = ["Revocable", "Irrevocable", "Credit Shelter", "QTIP", "Special Needs", "Other"];
export async function addEstateState(state) {
  try {
    state =
      state ||
      (await showInAppPrompt("State:", "", {
        title: "Add Estate State",
        choices: [{ value: "", label: "Choose a state" }].concat(_stateNameChoiceOptions()),
      }));
    if (!state) return;
    if (!(await saveBeforeStructuralChange())) return;
    const out = await api("/api/estate-state/add", {
      method: "POST",
      body: JSON.stringify({ state }),
    });
    await loadAll({ source: planSource, preferLocal: false, silent: true });
    activeStep = "estate";
    showMessage(out.message || "State added.");
  } catch (e) {
    showFailure("Could not add the state.", "Reload the page and try again.", e);
  }
}
export async function addTrustAccount() {
  try {
    const name = await showInAppPrompt("Trust account name:", "", {
      title: "Add Trust Account",
    });
    if (!name) return;
    const type = await showInAppPrompt("Trust type:", "Revocable", {
      title: "Trust Type",
      choices: TRUST_TYPES,
    });
    if (type === null) return;
    if (!(await saveBeforeStructuralChange())) return;
    const out = await api("/api/trust-account/add", {
      method: "POST",
      body: JSON.stringify({ account_name: name, trust_type: type }),
    });
    await loadAll({ source: planSource, preferLocal: false, silent: true });
    activeStep = "estate";
    showMessage(out.message || "Trust account added.");
  } catch (e) {
    showFailure("Could not add the trust account.", "Reload the page and try again.", e);
  }
}
export function renderTrustAccountsTable() {
  const estate = rowsForStep("estate");
  const trustRows = estate.filter((r) =>
    norm(r.subsection).startsWith("trust_account"),
  );
  const bySub = {};
  trustRows.forEach((r) => {
    (bySub[r.subsection] || (bySub[r.subsection] = [])).push(r);
  });
  let html = `<details open data-help-section="estate.trusts"><summary>Trusts</summary><div class="field-list"><div class="table-actions"><button class="btn" type="button" data-requires-app="1" data-on-click="addTrustAccount()">Add trust account</button></div>`;
  const subs = Object.keys(bySub).sort();
  if (!subs.length) {
    html += emptyStateHtml("No trust accounts yet. Add one for each account a trust owns.", { label: "Add the first trust account", attrs: 'data-requires-app="1" data-on-click="addTrustAccount()"' });
  }
  subs.forEach((sub) => {
    const rs = bySub[sub];
    const name = rs.find((r) => norm(r.label) === "account_name");
    const typ = rs.find((r) => norm(r.label) === "trust_type");
    html += `<details><summary>${esc(translatePersonPlaceholders(name ? valOf(name) : sub))} · ${typ ? `<select data-on-click="event.stopPropagation()" data-on-change="editValue(${typ.row_index},this.value,this)">${TRUST_TYPES.map((x) => `<option value="${esc(x)}" ${norm(valOf(typ)) === norm(x) ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>` : esc(translatePersonPlaceholders(sub))}</summary><div class="field-list">${rs.map(fieldHtml).join("")}</div></details>`;
  });
  html += `</div></details>`;
  return html;
}
export function renderAccountTitlingTable() {
  const estate = rowsForStep("estate");
  const titlingRows = estate.filter((r) => r.section === "Account Titling");
  const bySub = {};
  titlingRows.forEach((r) => {
    (bySub[r.subsection] || (bySub[r.subsection] = [])).push(r);
  });
  let html = `<details data-help-section="estate.beneficiary_titling"><summary>Beneficiary &amp; Titling ${window.RPHelp?.sectionButtonHtml("estate.beneficiary_titling") || ""}</summary><div class="field-list">`;
  const subs = Object.keys(bySub).sort();
  if (!subs.length) {
    html += emptyStateHtml("No accounts yet. Add your accounts on Investment Holdings first; they appear here to assign.", { label: "Open Investment Holdings", attrs: 'data-step-id="holdings"' });
  }
  if (subs.length) {
    // Every account carries the same four fields, so this reads as one row per
    // account (the People table pattern) instead of one stacked panel each --
    // ~40 stacked fields collapse to a 10-row grid.
    const COLS = [
      ["primary_beneficiary", "Primary beneficiary"],
      ["contingent_beneficiary", "Contingent beneficiary"],
      ["titling", "Titling"],
      ["trust_see_through", "See-through trust"],
    ];
    html += `<div class="matrix-wrap" role="region" aria-label="Beneficiary and titling by account" tabindex="0"><table class="matrix-table"><thead><tr><th>Account</th>${COLS.map(([, h]) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>`;
    subs.forEach((sub) => {
      const rs = bySub[sub];
      const cells = COLS.map(([lbl]) =>
        accountTitlingCell(rs.find((r) => norm(r.label) === lbl)),
      ).join("");
      // The raw account key used to be echoed in parentheses next to the
      // display name; storage identifiers are not user-facing copy.
      html += `<tr><td>${esc(humanizeGroupKey(sub))}</td>${cells}</tr>`;
    });
    html += `</tbody></table></div>`;
  }
  html += `</div></details>`;
  return html;
}
// One editable cell of the Beneficiary & Titling grid. Mirrors fieldHtml's
// control choice (toggle / choice list / text) without its label-and-card
// chrome, which the table header already provides.
export function accountTitlingCell(r) {
  if (!r) return '<td><span class="small">—</span></td>';
  const units = String(r.units || "");
  const type = String(r.schema?.type || "").toLowerCase();
  const v = valOf(r);
  if (type === "bool" || type === "boolean" || /^(yes\/no|true\/false)$/i.test(units)) {
    const yes = /^(YES|TRUE)$/i.test(String(v).trim());
    return `<td><label class="toggle-switch"><input type="checkbox" ${yes ? "checked" : ""} data-on-change="editChecked(${r.row_index},this,'TRUE','FALSE')"><span class="toggle-track" aria-hidden="true"></span><span class="toggle-text toggle-text-yes">YES</span><span class="toggle-text toggle-text-no">NO</span></label></td>`;
  }
  const opts = choiceOptions(r);
  if (opts.length) {
    const cur = String(v || "").trim();
    return `<td><select data-on-change="editValue(${r.row_index},this.value,this)"><option value="">(household default)</option>${opts
      .map((o) => {
        const ov = choiceValue(o);
        const ol = String(choiceLabel(o)).replace(/_/g, " ");
        return `<option value="${esc(ov)}" ${norm(ov) === norm(cur) ? "selected" : ""}>${esc(formatAcronyms(ol))}</option>`;
      })
      .join("")}</select></td>`;
  }
  return `<td><input type="text" value="${esc(displayValueForInput(r, v))}" data-on-input="editValue(${r.row_index},this.value,this)" data-on-focus="beginEdit(${r.row_index},this)" data-on-blur="finishEdit(${r.row_index},this)"></td>`;
}
export function renderToggleRows(title, description, rs, open = false) {
  if (!rs.length) return "";
  const enabled = rs.find((r) => norm(r.label) === "enabled");
  let shown = rs;
  if (enabled && !boolishValue(enabled)) shown = [enabled];
  else if (enabled) shown = [enabled, ...rs.filter((r) => r !== enabled)];
  return renderEstateSection(
    title,
    description,
    sortRowsByDependency(shown),
    open,
  );
}
// #318: within the Charitable Giving page, the DAF and QCD field groups
// each only show their own enable checkbox until it's turned on -- the
// enable row itself always stays visible/editable so the user can turn the
// group on. Same pattern as renderToggleRows above (its own "enabled" row),
// just filtering two independent groups out of one step's rows instead of
// gating a single renderToggleRows call, so it lives alongside it here
// rather than in dashboard.js (frontend_size_ratchet keeps that file
// shrinking, not growing -- see test_frontend_size_ratchet.py).
export function entityCharitableGatedRows(rs) {
  // The enable switches live on Plan Features only; this page shows each
  // group's fields only while its flag is on (a note covers the off case).
  const dafRows = rs.filter((r) => r.section === "DAF");
  const dafShown = sectionFlagEnabled("DAF", "Settings", "enabled")
    ? dafRows
    : [];
  const qcdRows = rs.filter(
    (r) =>
      r.section === "Cashflow" && norm(r.subsection) === "charitable_giving",
  );
  const qcdShown = sectionFlagEnabled(
    "Cashflow",
    "Charitable Giving",
    "qcd_enabled",
  )
    ? qcdRows
    : [];
  const other = rs.filter((r) => !dafRows.includes(r) && !qcdRows.includes(r));
  return [...dafShown, ...qcdShown, ...other];
}
const QCD_COLUMNS = [
  ["annual_amount", "Annual Amount"],
  ["start_year", "Start Year"],
  ["end_year", "End Year"],
];
function isQcdRow(r) {
  return (
    r.section === "Cashflow" && norm(r.subsection) === "charitable_giving"
  );
}
// One row per person (nickname, not "H"/"W"): Name, Annual Amount, Start
// Year, End Year. Reads/writes the same h_/w_qcd_* plan rows as before.
export function renderQcdTable(rs) {
  const cell = (prefix, key, who, title) => {
    const r = rs.find((x) => norm(x.label) === `${prefix}_qcd_${key}`);
    return r
      ? `<td><input class="year-cell" type="text" value="${esc(displayValueForInput(r, valOf(r)))}" aria-label="${esc(who)} ${esc(title)}" data-on-input="editValue(${r.row_index},this.value,this)" data-on-focus="beginEdit(${r.row_index},this)" data-on-blur="finishEdit(${r.row_index},this)"></td>`
      : '<td><span class="small">—</span></td>';
  };
  const people = [["h", 1]];
  const m2 = householdPersonRow(2, "name");
  if ((m2 && String(valOf(m2) || "").trim()) || rs.some((r) => norm(r.label).startsWith("w_qcd_")))
    people.push(["w", 2]);
  let html = `<h3 class="group-title">Qualified Charitable Distribution (QCD)</h3><div class="matrix-wrap" role="region" aria-label="Qualified charitable distributions by person" tabindex="0"><table class="matrix-table"><thead><tr><th>Name</th>${QCD_COLUMNS.map(([, t]) => `<th>${esc(t)}</th>`).join("")}</tr></thead><tbody>`;
  people.forEach(([prefix, n]) => {
    const who = personDisplayName(n);
    html += `<tr><td>${esc(who)}</td>${QCD_COLUMNS.map(([k, t]) => cell(prefix, k, who, t)).join("")}</tr>`;
  });
  return (
    html +
    `</tbody></table></div>`
  );
}
export function renderEntityCharitable() {
  return `<div data-help-section="entity_charitable.charitable">${entityCharitableBody()}</div>`;
}
function entityCharitableBody() {
  let html = "";
  if (searchText.trim()) return html + renderFields("entity_charitable");
  const rs = rowsForStep("entity_charitable", { includeInactive: true });
  // #330 §5.2/§5.3 (W12): DAF and QCD are each gated by their OWN plan flag,
  // independent of charitable_giving's own module toggle (§5.3/W6's own
  // comment on the catalog entry: "DAF rows simply stop disappearing when
  // this module is off"). But this page used to gate its ENTRY on
  // charitable_giving alone and `return` a static "hidden" message in its
  // place -- which took DAF/QCD's rows down with it even though their own
  // flags may be on and holding data. entityCharitableGatedRows() below
  // already handles DAF/QCD's own per-flag visibility correctly; the fix is
  // to stop bypassing it when charitable_giving itself is off, not to keep
  // gating entry to the whole page on a module that no longer owns DAF/QCD's
  // visibility.
  if (!sectionFlagEnabled("DAF", "Settings", "enabled"))
    html += featureGatedNote("daf_giving", {
      title: "DAF Giving",
      rows: rs.filter((r) => r.section === "DAF"),
    });
  if (!sectionFlagEnabled("Cashflow", "Charitable Giving", "qcd_enabled"))
    html += featureGatedNote("qcd_giving", {
      title: "QCD Giving",
      rows: rs.filter(
        (r) =>
          r.section === "Cashflow" && norm(r.subsection) === "charitable_giving",
      ),
    });
  const missing = rs.filter(isMissing);
  if (missing.length)
    html += `<div class="missing-list"><h3>${missing.length} required field${missing.length === 1 ? "" : "s"} missing in this view</h3><ul>${missing
      .slice(0, 8)
      .map((r) => `<li>${esc(humanLabel(r.label, r))}</li>`)
      .join("")}</ul></div>`;
  const shown = entityCharitableGatedRows(rs);
  const qcdOn = sectionFlagEnabled("Cashflow", "Charitable Giving", "qcd_enabled");
  const daf = shown.filter((r) => r.section === "DAF");
  const other = shown.filter((r) => r.section !== "DAF" && !isQcdRow(r));
  return (
    html +
    (daf.length
      ? `<div class="field-list"><h3 class="group-title">Donor Advised Fund (DAF)</h3>${sortRowsByDependency(daf).map(fieldHtml).join("")}</div>`
      : "") +
    (qcdOn ? renderQcdTable(shown.filter(isQcdRow)) : "") +
    (other.length ? renderFieldGroups(other) : "")
  );
}
// Keeps HELOC's own enable toggle visible on the Optimize screen (like
// QCD/DAF above) -- renderFields("heloc_strategy") hard-hides the toggle
// itself when off, fine for the dedicated Setup page but not here.
export function helocGatedRows(rs) {
  const enabled = rs.find((r) => norm(r.label) === "heloc_enabled");
  return !enabled || boolishValue(enabled) ? rs : [enabled];
}
export function renderHelocOptimizePanel() {
  const rs = rowsForStep("heloc_strategy");
  const missing = rs.filter(isMissing);
  const html = missing.length
    ? `<div class="missing-list"><h3>${missing.length} required field${missing.length === 1 ? "" : "s"} missing in this view</h3><ul>${missing
        .slice(0, 8)
        .map((r) => `<li>${esc(humanLabel(r.label, r))}</li>`)
        .join("")}</ul></div>`
    : "";
  return html + renderFieldGroups(helocGatedRows(rs));
}
export function renderEstateInformation() {
  if (searchText.trim()) return renderFields("estate");
  const estate = rowsForStep("estate");
  const federal = estate.filter((r) => r.subsection === "Federal");
  const stateSubs = [
    ...new Set(
      estate
        .filter((r) => r.section !== "Account Titling")
        .map((r) => String(r.subsection || ""))
        .filter(stateLikeEstateSubsection),
    ),
  ];
  let html = renderEstateSection(
    "Exemption: Federal",
    "Federal estate exemption and portability inputs.",
    sortRowsByDependency(federal),
    true,
  );
  html += renderEstateStatesTable();
  stateSubs.forEach((sub) => {
    html += renderEstateSection(
      "Exemption: " + sub,
      `${sub} estate-tax rows included in the plan.`,
      sortRowsByDependency(estateRowsBySub(sub)),
      false,
    );
  });
  html += renderTrustAccountsTable();
  html += renderToggleRows(
    "QTIP Trust",
    "Start with Enabled. Trust mechanics appear only when this trust is enabled.",
    estate.filter((r) => r.subsection === "QTIP Trust"),
    false,
  );
  html += renderToggleRows(
    "Credit Shelter Trust",
    "Start with Enabled. Credit shelter mechanics appear only when this trust is enabled.",
    estate.filter((r) => r.subsection === "Credit Shelter Trust"),
    true,
  );
  html += renderEstateSection(
    "Gifting",
    "Annual gift exclusion, planned gifting, and related transfer assumptions.",
    sortRowsByDependency(estate.filter((r) => r.subsection === "Gifting")),
    false,
  );
  html += renderEstateSection(
    "Basis step-up",
    "Taxable-account basis step-up and property-regime assumptions.",
    sortRowsByDependency(estate.filter((r) => r.subsection === "Step-Up")),
    false,
  );
  html += renderAccountTitlingTable();
  html += renderEstateSection(
    "Beneficiary support and special-needs planning",
    "Enable Special Needs Planning in Optional workbook modules to edit ABLE/trust/government-benefit rows.",
    sortRowsByDependency(
      optionalFunctionEnabled("special_needs_planning")
        ? estate.filter((r) => norm(r.subsection).startsWith("sn_"))
        : [],
    ),
    false,
  );
  const other = estate.filter(
    (r) =>
      r.section !== "Insurance In Force" &&
      r.section !== "Account Titling" &&
      !federal.includes(r) &&
      !stateLikeEstateSubsection(r.subsection) &&
      !["QTIP Trust", "Credit Shelter Trust", "Gifting", "Step-Up"].includes(
        r.subsection,
      ) &&
      !norm(r.subsection).startsWith("sn_") &&
      !norm(r.subsection).startsWith("trust_account"),
  );
  html += renderEstateSection(
    "Other estate information",
    "Additional estate-planning rows.",
    sortRowsByDependency(other),
    false,
  );
  return html;
}

const INSURANCE_POLICY_TYPES = [
  "Life",
  "Disability",
  "Long-Term Care",
  "Umbrella",
  "Auto",
  "Home",
  "Property and Casualty",
  "Other",
];
let newInsurancePolicyType = "Life";
export function setNewInsurancePolicyType(v) {
  newInsurancePolicyType = v || "Life";
}
export function inferPolicyType(sub, rs) {
  const tr = rs.find((r) => ["policy_type", "type"].includes(norm(r.label)));
  const v = tr ? String(valOf(tr) || "").trim() : "";
  const text = (v || sub || "").toLowerCase();
  if (text.includes("disability") || text.startsWith("di") || text === "group")
    return "Disability";
  if (text.includes("umbrella")) return "Umbrella";
  if (text.includes("auto")) return "Auto";
  if (text.includes("home") || text.includes("ho")) return "Home";
  if (text.includes("property") || text.startsWith("pc"))
    return "Property and Casualty";
  if (text.includes("ltc") || text.includes("long")) return "Long-Term Care";
  if (text.includes("life") || text.includes("term") || text.includes("whole"))
    return "Life";
  return v || "Other";
}
export function policyTypeRow(rs) {
  return rs.find((r) => ["policy_type", "type"].includes(norm(r.label)));
}
export function policyTypeSelect(r, current, choices) {
  if (!r) return `<span class="small">${esc(current)}</span>`;
  const opts = choices || INSURANCE_POLICY_TYPES;
  return `<select aria-label="Policy type" data-on-click="event.stopPropagation()" data-on-change="editValue(${r.row_index},this.value,this)">${opts.map((t) => `<option value="${esc(t)}" ${norm(current) === norm(t) ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
}
export function renderInsurancePolicyGroup(opts) {
  const { stepId, rs, title, addLabel } = opts;
  const types = INSURANCE_POLICY_TYPES;
  const counts = rs.filter((r) => norm(r.label) === "policy_count");
  const policyRows = rs.filter(
    (r) =>
      norm(r.label) !== "policy_count" &&
      !/scenario|targets/i.test(String(r.subsection || "")),
  );
  const other = rs.filter(
    (r) =>
      norm(r.label) !== "policy_count" &&
      /scenario|targets/i.test(String(r.subsection || "")),
  );
  const bySub = {};
  policyRows.forEach((r) => {
    (bySub[r.subsection] || (bySub[r.subsection] = [])).push(r);
  });
  let html = `<div class="holdings" data-help-section="annuity_death_benefits.policies"><h3 class="group-title">${esc(title)} ${window.RPHelp?.sectionButtonHtml("annuity_death_benefits.policies") || ""}</h3><div class="table-actions"><select data-on-change="setNewInsurancePolicyType(this.value)">${types.map((t) => `<option value="${esc(t)}" ${t === newInsurancePolicyType ? "selected" : ""}>${esc(t)}</option>`).join("")}</select><button class="btn" type="button" data-requires-app="1" data-on-click="addInsurancePolicy()">${esc(addLabel)}</button></div>`;
  let counters = {};
  Object.keys(bySub)
    .sort()
    .forEach((sub) => {
      const prs = bySub[sub];
      const typ = inferPolicyType(sub, prs);
      const k = norm(typ);
      counters[k] = (counters[k] || 0) + 1;
      const typeRow = policyTypeRow(prs);
      // #224: Auto/Home policy premiums now override the separately-tracked
      // spending budget once a policy exists -- flag that here so the number
      // isn't silently authoritative without explanation.
      const budgetNote =
        norm(typ) === "auto"
          ? `<div class="section-note" data-kind="warn">Annual Premium overrides the "Auto Insurance" budget on <a href="#" data-on-click="navigateTo('spending_core');return false">Spending Categories</a>.</div>`
          : norm(typ) === "home"
            ? `<div class="section-note" data-kind="warn">Annual Premium overrides the homeowners-insurance baseline entered on <a href="#" data-page="spending_mortgage_events" data-on-click="navigateTo(this.dataset.page);return false">Housing</a>.</div>`
            : "";
      const body = prs
        .filter((r) => r !== typeRow)
        .map(fieldHtml)
        .join("");
      html += `<details><summary><span>${esc(typ)} ${counters[k]} · ${esc(sub)}</span> ${policyTypeSelect(typeRow, typ, types)} ${deleteIconBtn(`deleteInsurancePolicy(event,'${escJs(sub)}')`)}</summary><div class="field-list">${budgetNote}${body}</div></details>`;
    });
  html += "</div>";
  if (counts.length)
    html += renderEstateSection(
      "Policy counts / coverage inventory",
      "Summary counts by policy family.",
      counts,
      false,
    );
  if (other.length)
    html += renderEstateSection(
      "Policy scenarios and targets",
      "Scenario controls and target coverage assumptions.",
      other,
      false,
    );
  return html;
}
export function renderInsurancePolicies() {
  const title =
    "Insurance Policies (Life, Disability, Long-Term Care, Umbrella, Auto, Home, Property & Casualty, Other)";
  const rs = rowsForStep("annuity_death_benefits", { includeInactive: true }).filter(
    (r) => r.section === "Insurance In Force",
  );
  // #330 §5.2 (W12): existing_life_insurance's csv_sections gate is the
  // spec's own named example of the no-hidden-data invariant -- "the
  // catalog's own comment records that this includes rows whose policy_type
  // is Disability, LTC or Umbrella, which that module has nothing to do
  // with... a household can enter disability policies and have them vanish
  // behind a switch named for life insurance." This used to `return` a
  // static "hidden" message in place of ALL of it, Disability/LTC/Umbrella
  // included. Collapsed-with-a-note instead, every policy type included,
  // whether or not the household has entered any.
  const note = !optionalFunctionEnabled("existing_life_insurance")
    ? featureGatedNote("existing_life_insurance", { title, rows: rs })
    : "";
  if (!rs.length && note)
    return `<div class="holdings"><h3 class="group-title">${esc(title)}</h3><div class="field-list">${note}</div></div>`;
  return (
    note +
    renderInsurancePolicyGroup({
      stepId: "annuity_death_benefits",
      rs,
      title,
      addLabel: "Add insurance policy",
    })
  );
}
export async function addInsurancePolicy() {
  try {
    if (!(await saveBeforeStructuralChange())) return;
    const isLife = norm(newInsurancePolicyType) === "life";
    const out = await api("/api/insurance-policy/add", {
      method: "POST",
      body: JSON.stringify({ policy_type: newInsurancePolicyType }),
    });
    // #215: give every new Life policy a $0 illustration schedule right away
    // so it's obvious where illustration values go, instead of a page that
    // silently has nowhere to enter them until rows exist.
    if (isLife && out && out.section) {
      const years = illustrationPlanYears();
      if (years.length) {
        await api("/api/life-illustration/seed", {
          method: "POST",
          body: JSON.stringify({ policy_key: out.section, years }),
        });
      }
    }
    await loadAll({ source: planSource, preferLocal: false, silent: true });
    activeStep = isLife ? "annuity_death_benefits" : "estate";
    showMessage(out.message || "Policy added.");
  } catch (e) {
    showFailure("Could not add the policy.", "Check the fields, then try again.", e);
  }
}
export async function deleteInsurancePolicy(evt, subsection) {
  if (evt && evt.stopPropagation) evt.stopPropagation();
  if (!subsection) return;
  if (
    !(await showInAppConfirm(
      "All fields for this policy will be permanently deleted.",
      { title: "Delete Policy", confirmLabel: "Delete", variant: "danger" },
    ))
  )
    return;
  try {
    if (!(await saveBeforeStructuralChange())) return;
    const wasLife = /^life(_|$)/i.test(String(subsection || "").trim());
    const out = await api("/api/insurance-policy/delete", {
      method: "POST",
      body: JSON.stringify({ subsection }),
    });
    dirty.clear();
    lastBuildOk = false;
    await loadAll({ source: planSource, preferLocal: false, silent: true });
    activeStep = wasLife ? "annuity_death_benefits" : "estate";
    renderMain();
    showMessage(out.message || "Policy deleted. Save Changes when ready.");
  } catch (e) {
    showFailure("Could not delete the policy.", "Reload the page and try again.", e);
  }
}

// Wave 6.4 ("leaves inward" ES-module migration): converted to a real ES
// module. No cross-file mutable state (verified: nothing outside this file
// reads or writes this file's module-level consts/let), so only the
// functions below need the window bridge, for dashboard.js's calls and this
// file's own inline onclick/oninput HTML attributes.
Object.assign(window, {
  loadEstateStateOptions,
  stateLikeEstateSubsection,
  addEstateState,
  addTrustAccount,
  renderToggleRows,
  entityCharitableGatedRows,
  renderEntityCharitable,
  renderHelocOptimizePanel,
  renderEstateInformation,
  setNewInsurancePolicyType,
  inferPolicyType,
  renderInsurancePolicies,
  addInsurancePolicy,
  deleteInsurancePolicy,
});
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { addEstateState, addInsurancePolicy, addTrustAccount, deleteInsurancePolicy,
  setNewInsurancePolicyType, navigateTo: (...a) => window.navigateTo(...a) });
