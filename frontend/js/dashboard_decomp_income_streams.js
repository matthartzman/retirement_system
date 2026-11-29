// Extracted from dashboard.js by tools/js_codemod/extract_module.mjs.

export function findRows(sectionName, subsectionName, labels) {
  return labels
    .map((l) => findEditableRow(sectionName, subsectionName, l))
    .filter(Boolean);
}

export function ssPersonRows(person) {
  return findRows("Social Security", person, [
    "claim_date",
    "monthly_pia_at_fra_today_dollars",
    "fra_age",
  ]);
}

export function ssActiveCell(row) {
  if (!row) return '<span class="small">Missing</span>';
  return fieldControlOnly(row);
}

// month/YYYY <-> the native <input type="month"> value (YYYY-MM). This
// codebase's other date fields store M/D/YYYY text in the CSV; claim_date
// has no day component, so it gets its own tiny round-trip instead of
// reusing isDateField()/toIsoDateValue(), which assume a 3-part date.
export function claimDateToMonthInputValue(raw) {
  const s = String(raw || "").trim();
  if (!s) return "";
  let m = s.match(/^(\d{1,2})\/(\d{4})$/);
  if (m) return `${m[2]}-${m[1].padStart(2, "0")}`;
  m = s.match(/^(\d{4})-(\d{1,2})$/);
  if (m) return `${m[1]}-${m[2].padStart(2, "0")}`;
  return "";
}
export function monthInputValueToClaimDate(raw) {
  const m = String(raw || "").trim().match(/^(\d{4})-(\d{1,2})$/);
  return m ? `${Number(m[2])}/${m[1]}` : "";
}

// household DOB lookup, keyed the same way ssPersonRows/ssMonthlyAtClaimAgeCell
// key everything else ("Member 1" / "Member 2") -- the underlying CSV field
// is member_1_dob / member_2_dob under Household, not Social Security.
function ssPersonDobParts(person) {
  const label = person === "Member 1" ? "member_1_dob" : "member_2_dob";
  const row = findEditableRow("Household", "", label);
  const raw = String((row ? valOf(row) : "") || "").trim();
  const m = raw.match(/^(\d{1,2})\/(\d{1,2})\/(\d{2,4})$/);
  if (!m) return null;
  let y = Number(m[3]);
  if (y < 100) y += y > 40 ? 1900 : 2000;
  return { year: y, month: Number(m[1]) };
}

// Mirrors src/data_io.py's _ss_claim_from_date_or_age(): claim_date present
// -> age = claim year - birth year; blank -> the model default (age 70,
// claimed in the person's own birth month), matching the engine exactly so
// this displayed age is never out of sync with what actually gets modeled.
export function ssClaimAgeFromDate(person, claimDateRow) {
  const dob = ssPersonDobParts(person);
  const raw = String((claimDateRow ? valOf(claimDateRow) : "") || "").trim();
  const m = raw.match(/^(\d{1,2})\/(\d{4})$/);
  if (m && dob) return Number(m[2]) - dob.year;
  return 70;
}

// System review 2026-09-07 N2: whole-year claim age (above) is correct for
// the benefit-table lookup (SSA quotes are only ever given per whole age),
// but the SSA reduction/delayed-credit factor (ssClaimFactor below) needs
// month precision -- claim_year - dob_year alone can misattribute up to 11
// months of credit. Mirrors src/data_io.py's _ss_claim_from_date_or_age
// claim_age_precise computation exactly.
export function ssClaimAgePreciseFromDate(person, claimDateRow) {
  const dob = ssPersonDobParts(person);
  const raw = String((claimDateRow ? valOf(claimDateRow) : "") || "").trim();
  const m = raw.match(/^(\d{1,2})\/(\d{4})$/);
  if (m && dob) return Number(m[2]) - dob.year + (Number(m[1]) - dob.month) / 12.0;
  return 70;
}

// Ticket 317: the badge under the claim-date input is a plain-language "how
// old will this person actually be" readout, not the SSA whole-year
// claim_age (claim_year - dob_year) that ssClaimAgeFromDate returns for the
// benefit-table lookup elsewhere. Whole-year claim_age is right for that
// lookup (SSA quotes are only ever given per whole age reached), but reading
// it as a birthday-aware age is wrong whenever the claim month falls before
// the person's birth month -- e.g. a January claim for a May-birthday person
// shows "Age 66" a full 4 months before they've actually turned 66. Floor
// ssClaimAgePreciseFromDate (which already accounts for birth month) instead
// of reusing the whole-year value, so the badge matches a normal person's
// idea of "how old they'll be" on the claim date.
export function ssTrueAgeFromDate(person, claimDateRow) {
  return Math.floor(ssClaimAgePreciseFromDate(person, claimDateRow));
}

export function ssClaimDateCell(person, claimDateRow) {
  if (!claimDateRow) return '<span class="small">Missing</span>';
  const monthValue = claimDateToMonthInputValue(valOf(claimDateRow));
  const idx = claimDateRow.row_index;
  const input = `<input type="month" data-row="${idx}" value="${esc(monthValue)}" data-on-input="editClaimMonth(${idx},this)" data-on-focus="showFieldHelp(${idx})">`;
  const raw = String(valOf(claimDateRow) || "").trim();
  // The blank-defaults-to-70 explanation lives once in the section-note
  // above the table, not repeated per row.
  if (!raw) return input;
  const ageBadge = `<span class="computed-value small" data-kind="state">Age ${ssTrueAgeFromDate(person, claimDateRow)} at claim</span>`;
  return `${input}<div class="unit">${ageBadge}</div>`;
}

export function ssClaimFactor(claimAge, fra) {
  const months = Math.round((Number(claimAge || fra) - fra) * 12);
  if (months >= 0) return 1.0 + months * (0.08 / 12.0);
  const early = Math.abs(months);
  const first36 = Math.min(36, early) * (5.0 / 900.0);
  const extra = Math.max(0, early - 36) * (5.0 / 1200.0);
  return Math.max(0.0, 1.0 - first36 - extra);
}

export function ssMonthlyAtClaimAgeCell(person, claimDateRow) {
  if (!claimDateRow) return '<span class="small">Missing</span>';
  const age = Math.max(
    62,
    Math.min(70, Math.round(ssClaimAgeFromDate(person, claimDateRow) || 70)),
  );
  const benefitRow = findEditableRow(
    "Social Security",
    person,
    `ss_benefit_age_${age}`,
  );
  const amount = benefitRow ? fieldNumericValue(benefitRow) : 0;
  if (benefitRow && amount)
    return `<span class="computed-value">${esc(fmtMoney(amount))}</span>`;
  // No SSA-quoted figure for this exact age — derive it from FRA/PIA using
  // the SSA reduction/delayed-credit factor instead of just asking the user
  // to fill in the table, so a claim-age change always shows a value.
  const fraRow = findEditableRow("Social Security", person, "fra_age");
  const fra = (fraRow ? fieldNumericValue(fraRow) : 0) || 67;
  const piaRow = findEditableRow(
    "Social Security",
    person,
    "monthly_pia_at_fra_today_dollars",
  );
  const age67Row = findEditableRow("Social Security", person, "ss_benefit_age_67");
  const pia =
    (piaRow ? fieldNumericValue(piaRow) : 0) ||
    (age67Row ? fieldNumericValue(age67Row) : 0);
  if (!pia)
    return "";
  const agePrecise = ssClaimAgePreciseFromDate(person, claimDateRow);
  const derived = pia * ssClaimFactor(agePrecise, fra);
  return `<span class="computed-value">~${esc(fmtMoney(derived))}</span>`;
}

// ---------------------------------------------------------------------------
// #329 P6 / §4.3 (W10c): Social Security is the design's SCALAR ADOPTION case
// -- the whole recommendation is one claim age per person, so the patch is one
// existing row each and there is no live/frozen distinction to offer. That is
// why this optimizer declares a single "Apply to plan" action rather than
// §4.3's two named policy-adoption actions, which belong to the optimizers
// whose plan can keep re-optimizing after the fact.
// ---------------------------------------------------------------------------
export const SS_TIMING_RESULT_KEY = "social_security_timing_result";
export const SS_OPTIMIZER_ID = "social_security_timing";

export function socialSecurityTimingResult() {
  return optimizerResultFromLastBuild(SS_TIMING_RESULT_KEY);
}

export function ssClaimRow(person) {
  return findEditableRow("Social Security", person, "claim_date");
}

// A claim AGE expressed as the claim_date text the engine reads back as that
// same whole-year age. Mirrors src/data_io.py's _ss_claim_from_date_or_age
// fallback exactly, which resolves a bare age to (dob_yr + age, dob_month) --
// claiming in the person's own birth month is the one month for which
// claim_year - birth_year is unambiguously the age they have reached.
export function ssClaimDateForAge(person, age) {
  const dob = ssPersonDobParts(person);
  // Number(null) is 0 and Number("") is 0, both finite -- so the absence of a
  // recommendation has to be rejected before the numeric check, or a missing
  // age would silently become a claim date in the person's birth year.
  if (age == null || String(age).trim() === "") return "";
  const n = Number(age);
  if (!dob || !Number.isFinite(n)) return "";
  return `${dob.month}/${dob.year + n}`;
}

// The live claim AGE of a claim_date row, dirty-aware. This is what §4.6's
// applied-state comparison runs on for this optimizer, rather than the stored
// text, for two reasons that both make the raw comparison wrong here:
//
//   - a BLANK claim_date is not "unset": the engine reads it as age 70, so a
//     plan with a blank row already does what a 70 recommendation asks;
//   - the sweep varies whole ages only, so a user who set 4/2035 instead of
//     the 5/2035 this patch would write has kept the optimizer's answer and
//     refined the month, which is not a divergence from the recommendation.
//
// ssClaimAgeFromDate() already encodes both rules (it returns 70 for blank and
// claim_year - birth_year otherwise), so this reuses it rather than restating
// them.
export function ssLiveClaimAge(person, idx) {
  const row = (rows || []).find((r) => r.row_index === idx);
  return row ? ssClaimAgeFromDate(person, row) : undefined;
}

export function socialSecurityOptimizerPatch(result) {
  const r = result || socialSecurityTimingResult();
  if (!r) return [];
  const out = [];
  [
    { key: "Member 1", n: 1, age: r.recommended_member_1_claim_age },
    { key: "Member 2", n: 2, age: r.recommended_member_2_claim_age },
  ].forEach(function (p) {
    if (p.age == null) return;
    const row = ssClaimRow(p.key);
    // No row (a single-person household has no Member 2) and no date of birth
    // (the age cannot be expressed as a date without one) both mean there is
    // nothing to write. Emitting an item that editValue() would reject is
    // worse than emitting none: it would make the strip claim a change it
    // cannot make, and would drag the computed state to "diverged" forever.
    if (!row) return;
    const afterRaw = ssClaimDateForAge(p.key, p.age);
    if (!afterRaw) return;
    const beforeRaw = String(valOf(row) || "");
    const beforeAge = ssClaimAgeFromDate(p.key, row);
    const who = personDisplayName(p.n);
    out.push({
      source: "optimizer",
      sourceStep: "income_retirement",
      sourceTitle: stepTitleById("income_retirement"),
      section: "Social Security",
      subsection: p.key,
      field: "claim_date",
      label: `${who} claim date`,
      before: beforeRaw
        ? `${beforeRaw} (age ${beforeAge})`
        : `Blank — age ${beforeAge} by default`,
      beforeRaw: beforeRaw,
      after: `${afterRaw} (age ${p.age})`,
      afterRaw: afterRaw,
      // Compare on the age, not the date text -- see ssLiveClaimAge above.
      compareAfter: Number(p.age),
      row_index: row.row_index,
      rationale: `The claim-age sweep ranked age ${p.age} highest for ${who}.`,
    });
  });
  return out;
}

// The strip, plus the honest empty states. Kept separate from the patch
// builder so the builder stays a pure function of the result and the rows.
export function renderSsOptimizerApplyStrip() {
  const apply = window.OptimizerApply;
  if (!apply) return "";
  const result = socialSecurityTimingResult();
  if (!result) {
    if (!optimizerResultFetchDone(SS_TIMING_RESULT_KEY)) {
      setTimeout(
        () => fetchOptimizerResult(SS_TIMING_RESULT_KEY).catch(function () {}),
        0,
      );
      return "";
    }
    // A build that ran with the Social Security optimizer module off records
    // no result, which is a legitimate answer rather than an error, so this
    // says nothing rather than showing a strip with nothing behind it.
    return "";
  }
  apply.registerOptimizer({
    id: SS_OPTIMIZER_ID,
    title: "Social Security claim-age sweep",
    buildPatch: () => socialSecurityOptimizerPatch(),
    liveValueOf: (idx) => {
      const item = socialSecurityOptimizerPatch().find(
        (x) => x.row_index === idx,
      );
      return item ? ssLiveClaimAge(item.subsection, idx) : undefined;
    },
    actions: [{ intent: "apply", label: "Apply to plan", primary: true }],
  });
  const patch = socialSecurityOptimizerPatch(result);
  if (!patch.length) return "";
  let html = apply.renderApplyStrip(SS_OPTIMIZER_ID);
  if (!html) return "";
  const scored = Number(result.pairs_scored) || 0;
  let note = `The last build scored ${scored} claim-age pair${scored === 1 ? "" : "s"} and ranked this one highest.`;
  if (result.recommendation_matches_plan)
    note += " It is the pair this plan already uses.";
  if (result.all_pairs_infeasible)
    note +=
      " Every pair it scored failed the essential-funding feasibility check, so this is the least-bad option rather than a funded one.";
  html = html.replace(
    '<div class="optimizer-apply-state">',
    `<p class="small">${esc(note)}</p><div class="optimizer-apply-state">`,
  );
  return html;
}

export function renderSsCompactTable() {
  const people = [
    { key: "Member 1", n: 1 },
    { key: "Member 2", n: 2 },
  ];
  let html = `<div class="holdings retirement-income-section" data-help-section="income_retirement.social_security"><h3 class="group-title">Social Security ${(window.RPHelp?.sectionButtonHtml("income_retirement.social_security") || "")}</h3><div class="lot-table-wrap"><table class="lot-table compact-table ss-compact-table"><thead><tr><th>Person</th><th>FRA Age</th><th>Monthly at FRA</th><th>Claim Date</th><th>Monthly at Claim Age</th></tr></thead><tbody>`;
  people.forEach((p) => {
    const r = ssPersonRows(p.key);
    const by = {};
    r.forEach((x) => (by[norm(x.label)] = x));
    html += `<tr><td><b>${esc(personDisplayName(p.n))}</b></td><td>${ssActiveCell(by.fra_age)}</td><td>${ssActiveCell(by.monthly_pia_at_fra_today_dollars)}</td><td>${ssClaimDateCell(p.key, by.claim_date)}</td><td>${ssMonthlyAtClaimAgeCell(p.key, by.claim_date)}</td></tr>`;
  });
  return (
    html +
    "</tbody></table></div>" +
    renderSsOptimizerApplyStrip() +
    "</div>"
  );
}

export function fieldControlOnly(r) {
  const html = fieldHtml(r);
  const m = html.match(
    /<div>(<input[\s\S]*?<\/input>|<select[\s\S]*?<\/select>|<input[\s\S]*?>)(?:<div class="unit">[\s\S]*?<\/div>)?<\/div><\/div>$/,
  );
  if (m) return m[1];
  const wrap = document.createElement("div");
  wrap.innerHTML = html;
  const ctrl = wrap.querySelector("input,select,textarea");
  return ctrl ? ctrl.outerHTML : html;
}

// Ticket 370: the Member QLAC sections appear only once QLAC is switched on in Plan Features (Member 1's
// qlac_enabled row) or a member already has it enabled.
function qlacSectionsVisible() {
  return ["Member 1 QLAC", "Member 2 QLAC"].some((sub) => sectionFlagEnabled("Income Streams", sub, "qlac_enabled"));
}

export function incomeStreamSubsections() {
  const showQlac = qlacSectionsVisible();
  return [
    ...new Set(
      rows
        .filter(isEditable)
        .filter(
          (r) =>
            (showQlac || !/ QLAC$/i.test(String(r.subsection || ""))) &&
            r.section === "Income Streams" &&
            ![
              "joint_and_survivor_percentage",
              "recovery_age",
            ].includes(norm(r.subsection)),
        )
        .map((r) => String(r.subsection || ""))
        .filter(Boolean),
    ),
  ];
}

// Gross vs net (DESIGN.md Part B §6): initial_guaranteed_income_payment is the
// gross monthly payment the engine taxes; net_monthly_payment is the optional
// deposit after withholding (blank = no withholding). Withholding = gross - net.
const GROSS_NET_LABELS = ["initial_guaranteed_income_payment", "net_monthly_payment"];

function moneyNumber(v) {
  const s = String(v ?? "").trim();
  if (!s) return null;
  const n = Number(s.replace(/[^0-9.-]/g, ""));
  return Number.isFinite(n) ? n : null;
}

function centsMoney(n) {
  return n.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function grossNetSummary(grossRaw, netRaw) {
  const gross = moneyNumber(grossRaw) ?? 0;
  const netEntered = moneyNumber(netRaw);
  const net = netEntered ?? gross;
  return { gross, net, withholding: gross - net, netEntered: netEntered !== null, netAboveGross: net > gross + 0.005 };
}

function grossNetSummaryInner(sub) {
  const [grossRow, netRow] = GROSS_NET_LABELS.map((l) => findEditableRow("Income Streams", sub, l));
  if (!grossRow) return "";
  const s = grossNetSummary(valOf(grossRow), netRow ? valOf(netRow) : "");
  const line = `Monthly: Gross ${centsMoney(s.gross)} · Withholding ${centsMoney(s.withholding)} · Net ${centsMoney(s.net)}${s.netEntered ? "" : " (no net entered, so net = gross)"}`;
  const warn = s.netAboveGross
    ? `<div class="badge warn" role="alert">Net is higher than gross. Net should be the deposit after tax withholding.</div>`
    : "";
  return `<span>${esc(line)}</span>${warn}`;
}

export function grossNetSummaryHtml(sub) {
  const inner = grossNetSummaryInner(sub);
  return inner ? `<div class="small gross-net-summary" style="padding:4px 12px 10px" data-gross-net="${esc(sub)}" aria-live="polite">${inner}</div>` : "";
}

// Refresh the summary as the gross or net field is typed in (editValue runs
// first on the same input event, so valOf already sees the new value).
document.addEventListener?.("input", (e) => {
  const idx = Number(e.target?.dataset?.row);
  const r = Number.isFinite(idx) && (rows || []).find((x) => x.row_index === idx);
  if (!r || r.section !== "Income Streams" || !GROSS_NET_LABELS.includes(norm(r.label))) return;
  const el = [...document.querySelectorAll("[data-gross-net]")].find((x) => x.dataset.grossNet === r.subsection);
  if (el) el.innerHTML = grossNetSummaryInner(r.subsection);
});

export function renderIncomeStreamsSection() {
  const globalRows = findRows(
    "Income Streams",
    "Joint-and-Survivor Percentage",
    ["js_pct"],
  )
    .concat(
      findRows("Income Streams", "Recovery Age", ["principal_recovery_age"]),
    )
    // #236: moved from Economic and Tax Assumptions -- these are annuity-wide
    // defaults, not per-stream Income Streams rows, so they're looked up by
    // their actual Economic Assumptions section/subsection.
    .concat(
      findRows("Economic Assumptions", "", [
        "annuity_default_dividend_rate",
        "annuity_default_additional_income_pct",
        "annuity_pv_discount_rate",
      ]),
    );
  let html = `<div class="holdings retirement-income-section" data-help-section="income_retirement.pensions_annuities"><h3 class="group-title">Pensions and annuities ${(window.RPHelp?.sectionButtonHtml("income_retirement.pensions_annuities") || "")}</h3>`;
  incomeStreamSubsections().forEach((sub) => {
    let rs = rows
      .filter(isEditable)
      .filter((r) => r.section === "Income Streams" && r.subsection === sub);
    const typeRow = rs.find((r) => norm(r.label) === "type");
    rs = rs.filter((r) => norm(r.label) !== "type");
    const ordered = [...(typeRow ? [typeRow] : []), ...rs];
    html += `<details><summary>${esc(translatePersonPlaceholders(sub))}</summary><div class="field-list">${ordered.map(fieldHtml).join("")}</div>${grossNetSummaryHtml(sub)}</details>`;
  });
  if (globalRows.length)
    html += `<details><summary>Plan-wide income stream settings</summary><div class="field-list">${globalRows.map(fieldHtml).join("")}</div></details>`;
  return html + "</div>";
}

export function renderSsPolicySection() {
  const compactLabels = new Set([
    "claim_date",
    "monthly_pia_at_fra_today_dollars",
    "fra_age",
  ]);
  // claim_age is legacy (superseded by claim_date, see schema.csv) -- never
  // shown as its own editable field, only ever read as a fallback when a
  // plan has no claim_date yet.
  const legacyHiddenLabels = new Set(["claim_age"]);
  // Per-age SSA benefit-table entries (62-70) still drive the Monthly at
  // Claim Age lookup in the compact table above and the engine's benefit
  // calculation, but are not shown as an editable table on this page.
  const hiddenLabels = new Set(
    Array.from({ length: 9 }, (_, i) => `ss_benefit_age_${62 + i}`),
  );
  const excludedSubs = new Set(["funding discount"]);
  const rs = rows
    .filter(isEditable)
    .filter(
      (r) =>
        r.section === "Social Security" &&
        !compactLabels.has(norm(r.label)) &&
        !hiddenLabels.has(norm(r.label)) &&
        !legacyHiddenLabels.has(norm(r.label)) &&
        !excludedSubs.has(String(r.subsection || "").toLowerCase()),
    );
  const fundingRows = [
    findEditableRow("Social Security", "Funding Discount", "ss_funding_discount_year"),
    findEditableRow("Social Security", "Funding Discount", "ss_funding_discount_pct"),
  ].filter(Boolean);
  if (!rs.length && !fundingRows.length) return "";
  const bySub = {};
  rs.forEach((r) => {
    const k = String(r.subsection || "");
    (bySub[k] = bySub[k] || []).push(r);
  });
  if (fundingRows.length) {
    const policyKey =
      Object.keys(bySub).find((k) => k.toLowerCase() === "policy") || "Policy";
    bySub[policyKey] = (bySub[policyKey] || []).concat(fundingRows);
  }
  let html = `<div class="holdings retirement-income-section" data-help-section="income_retirement.ss_policy"><h3 class="group-title">Social Security policy &amp; benefit details ${(window.RPHelp?.sectionButtonHtml("income_retirement.ss_policy") || "")}</h3>`;
  Object.keys(bySub).forEach((sub) => {
    if (sub && sub.toLowerCase() !== "policy")
      html += `<div class="subsection-label">${esc(friendlyGroup({ section: "Social Security", subsection: sub }) || sub)}</div>`;
    html += `<div class="field-list inline-row">${bySub[sub].map(fieldHtml).join("")}</div>`;
  });
  return html + "</div>";
}

// Item 2.20 (U4): Roth conversion, Social Security timing and work income
// live on three distant pages, and each navigation fully re-renders
// #mainPane, losing context. This compact read-only card surfaces the
// current Roth conversion policy inline on the two income pages (whose own
// help text already tells the user to "coordinate" with the Roth
// Conversion tab) with one click-through to edit it there.
const ROTH_POLICY_SUMMARY_LABELS = {
  none: "Off",
  off: "Off",
  disabled: "Off",
  no_voluntary_conversions: "Off",
  fixed_dollar: "Fixed dollar amount",
  fixed_amount: "Fixed dollar amount",
  fill_to_bracket: "Fill to bracket",
  fill_current_bracket: "Fill to bracket",
  fill_target_bracket: "Fill to bracket",
  fill_to_irmaa: "Fill to IRMAA tier",
  irmaa_guarded: "Fill to IRMAA tier (guarded)",
};

export function rothCoordinationSummaryHtml() {
  const policy = rothPolicyValue();
  const label = ROTH_POLICY_SUMMARY_LABELS[policy] || humanLabel(policy);
  let detail = "";
  if (policy === "fixed_dollar" || policy === "fixed_amount") {
    const r = rowByNormLabel("roth_fixed_annual_amount");
    if (r) detail = ` — ${fmtMoney(fieldNumericValue(r))}/yr`;
  } else if (
    ["fill_to_bracket", "fill_current_bracket", "fill_target_bracket"].includes(
      policy,
    )
  ) {
    const r = rowByNormLabel("roth_target_bracket_rate");
    if (r) detail = ` — target ${fmtPct(fieldNumericValue(r))} bracket`;
  } else if (["fill_to_irmaa", "irmaa_guarded"].includes(policy)) {
    const r = rowByNormLabel("roth_irmaa_target_tier");
    if (r) detail = ` — target tier ${esc(String(valOf(r)))}`;
  }
  return `<div class="section-note coordination-summary"><b>Roth conversion (Distribution Strategy):</b> ${esc(label)}${detail} <button class="btn tiny" type="button" data-step-id="distribution_strategy">Open Distribution Strategy &rarr;</button></div>`;
}

// Moved here from dashboard.js (frontend size ratchet, alongside item
// 2.20's coordination card below, which this function now also renders).
export function rowSortKeyForIncomeWork(r) {
  const sub = norm(r.subsection || "");
  const sec = norm(r.section || "");
  if (sub === "earned_income") return "00";
  if (sub === "self_employment") return "10";
  if (sub === "s_corp") return "15";
  if (sec === "payroll tax" && sub === "social security") return "20";
  if (sec === "payroll tax" && sub === "medicare") return "25";
  if (sec === "payroll tax") return "28";
  if (sub === "retirement_contributions") return "40";
  return "99";
}

export function renderIncomeWork() {
  if (searchText.trim()) return renderFields("income_work");
  const rs = rowsForStep("income_work")
    .slice()
    .sort((a, b) =>
      (rowSortKeyForIncomeWork(a) + humanLabel(a.label)).localeCompare(
        rowSortKeyForIncomeWork(b) + humanLabel(b.label),
      ),
    );
  if (!rs.length)
    return '<div class="field-list"><p>No fields in this step.</p></div>';
  const groups = [];
  const groupMap = {};
  rs.forEach((r) => {
    const g = friendlyGroup(r);
    if (!groupMap[g]) {
      groupMap[g] = { name: g, rows: [] };
      groups.push(groupMap[g]);
    }
    groupMap[g].rows.push(r);
  });
  const many = (rs.length > 14 || groups.length > 3) && groups.length > 1;
  // Item 2.20 (U4): read-only Roth conversion coordination card -- this
  // page's own help text already tells the user to "coordinate" with the
  // Roth Conversion tab; show its current policy inline instead of making
  // that a round trip.
  let html = rothCoordinationSummaryHtml();
  groups.forEach((g) => {
    const body = sortRowsByDependency(g.rows).map(fieldHtml).join("");
    if (many && g.rows.length > 1) {
      html += `<details><summary>${esc(g.name)}</summary><div class="field-list">${body}</div></details>`;
    } else {
      html += `<div class="field-list">${groups.length > 1 ? `<h3 class="group-title">${esc(g.name)}</h3>` : ""}${body}</div>`;
    }
  });
  return html;
}

export function renderRetirementIncome() {
  const ssInner = renderSsCompactTable() + renderSsPolicySection();
  const ssSummary =
    "Claim ages, FRA, per-age benefit tables, spousal/survivor policy, and funding discount";
  const ssSection =
    `<details class="allocation-policy-collapsed"><summary><b>Social Security</b><span class="small" style="margin-left:8px;font-weight:normal;color:var(--muted)">${esc(ssSummary)}</span></summary>` +
    ssInner +
    "</details>";
  return rothCoordinationSummaryHtml() + ssSection + renderIncomeStreamsSection();
}

// Every export above is also on window for callers that still use bare globals (W3-02 removes entries as
// callers move to import). The markup reaches actions through the action registry at the end of the file.
Object.assign(window, {
  findRows,
  ssPersonRows,
  ssActiveCell,
  ssClaimFactor,
  ssClaimAgeFromDate,
  ssClaimAgePreciseFromDate,
  ssTrueAgeFromDate,
  ssClaimDateCell,
  claimDateToMonthInputValue,
  monthInputValueToClaimDate,
  ssMonthlyAtClaimAgeCell,
  renderSsCompactTable,
  socialSecurityTimingResult,
  ssClaimRow,
  ssClaimDateForAge,
  ssLiveClaimAge,
  socialSecurityOptimizerPatch,
  renderSsOptimizerApplyStrip,
  fieldControlOnly,
  incomeStreamSubsections,
  grossNetSummary,
  grossNetSummaryHtml,
  renderIncomeStreamsSection,
  renderSsPolicySection,
  rothCoordinationSummaryHtml,
  renderRetirementIncome,
  rowSortKeyForIncomeWork,
  renderIncomeWork,
});
export function editClaimMonth(idx, el) { editValue(idx, monthInputValueToClaimDate(el.value), el); }
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { editClaimMonth });
