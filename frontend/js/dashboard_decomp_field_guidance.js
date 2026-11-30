// ── Field guidance and help panel (fieldGuidance, showFieldHelp) ──
// Extracted verbatim from dashboard_decomp_row_model.js (W4-06, ARC-005). Bridge below.
export function fieldGuidance(row) {
  const curated = window.RPHelp?.fieldEntry(row.label) || (window.FIELD_HELP || {})[norm(row.label)];
  if (curated) return curated;
  // Every catalog field has a curated entry in reference_src/field_help.json (system review
  // 2026-11-28, W2-02). Anything else shows its own schema description, never generic text.
  return {
    purpose: formatAcronyms(row.schema?.description || row.notes || `${humanLabel(row.label, row)}: no help text yet.`),
    impact: "",
    consider: "",
  };
}

export function ensureHelpPanelVisible() {
  document.body.classList.add("help-open");
}

export function showFieldHelp(idx) {
  const row = rows.find((r) => r.row_index === idx);
  if (!row) return;
  // Contextual help Phase 1: with help_registry.js loaded, field help follows focus without
  // opening the panel; explicit openers ("i", aria-controls="helpPanel") open it there.
  if (window.RPHelp) window.RPHelp.pinned("field", idx);
  else ensureHelpPanelVisible();
  const label = humanLabel(row.label, row);
  const note = translatePersonPlaceholders(
    formatAcronyms(row.schema?.description || row.notes || ""),
  );
  const g = { ...fieldGuidance(row), ...(window.RPHelp?.fieldEntry(row.label) || {}) };
  const meaning = formatAcronyms(
    g.purpose || note || `${label} is an input used by the planner.`,
  );
  const options = fieldAllowedValues(row);
  const connections = formatAcronyms(fieldConnection(row));
  const impact = formatAcronyms(fieldLikelyImpact(row, g));
  const acronyms = acronymDefinitionsHtml([
    label,
    note,
    meaning,
    connections,
    impact,
    row.units,
  ]);
  const sourceNote =
    note &&
    ![meaning, impact, connections].some((x) => String(x || "").includes(note))
      ? `<h3>Source note</h3><p>${esc(note)}</p>`
      : "";
  const required = isMissing(row)
    ? `<div class="help-callout">This required field still needs a value before the plan is complete.</div>`
    : "";
  document.getElementById("helpPanel").innerHTML =
    `<div class="help-title">${esc(label)}</div><div class="help-body"><h3>What this value means</h3><p>${esc(meaning)}</p><h3>Value options and how to choose</h3>${options}<h3>How it relates to this page</h3><p>${connections}</p><h3>Likely impact of changing it</h3><p>${esc(impact)}</p>${sourceNote}${acronyms}${required}</div>`;
}
Object.assign(window, {
  ensureHelpPanelVisible, fieldGuidance, showFieldHelp,
});
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { showFieldHelp });
