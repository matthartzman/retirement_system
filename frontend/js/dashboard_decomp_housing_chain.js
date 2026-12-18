// The housing-engine chain (design: documentation/archive/superpowers/specs/
// 2026-12-17-housing-engine-chain-design.md): the Next Housing Move panel's
// "Then refine the timing" box and the "Refined timing" block under its
// results. Its own module so the housing optimizer file stays under its cap.

// The sweep is the Housing Comparison module: while it is off the box is not
// drawn and the request never carries the flag. No plan rows reads as off.
export function housingOptChainAvailable() {
  try {
    return (
      typeof optionalFunctionEnabled === "function" &&
      optionalFunctionEnabled("housing_trajectory_comparison")
    );
  } catch (e) {
    return false;
  }
}

// Design section 3.3. Absent unless the run asked for it.
export function renderHousingOptScheduleSearchHtml(block) {
  if (!block) return "";
  if (!block.ran)
    return `<div class="housing-opt-chain"><h4>Refined timing</h4><p class="small" data-kind="state">${esc(block.reason || "The timing sweep did not run.")}</p></div>`;
  const where = (block.locations || [])
    .map((l) => `Move ${l.move}: ${[l.zip_code, l.city, l.state].filter(Boolean).join(" · ")}`)
    .join("; ");
  const fmtMoney = (v) => {
    const n = Math.round(Number(v) || 0);
    return `${n < 0 ? "-" : "+"}$${Math.abs(n).toLocaleString()}`;
  };
  const fmtPct = (v) => (v == null ? "—" : `${Math.round(Number(v) * 100)}%`);
  const headline = block.timing_changed
    ? `The timing sweep prefers <strong>${esc(block.recommended.label)}</strong> over the location search's <strong>${esc(block.from.label)}</strong> (lifetime value ${esc(fmtMoney(block.lcv_change))}).`
    : `The timing sweep agrees with the location search: <strong>${esc(block.from.label)}</strong>.`;
  const rows = (block.candidates || [])
    .map(
      (c, i) =>
        `<tr${c.is_location_pick ? ' class="housing-opt-chain-pick"' : ""}><td>${i + 1}</td><td>${esc(c.label)}${c.is_location_pick ? " (location search's pick)" : ""}</td>` +
        `<td>${esc(fmtPct(c.mc_success_rate))}</td><td>${c.feasibility_gate_met ? "Yes" : "No"}</td><td>${esc(String(c.rank_score))}</td></tr>`,
    )
    .join("");
  return (
    '<div class="housing-opt-chain">' +
    "<h4>Refined timing</h4>" +
    `<p class="small" data-kind="state">${headline}</p>` +
    (where ? `<p class="small" data-kind="state">Location held fixed: ${esc(where)}.</p>` : "") +
    (block.all_infeasible
      ? '<p class="small warning" data-kind="warn">No timing cleared the essential-spending gate; ranked by lifetime value alone.</p>'
      : "") +
    (rows
      ? '<table class="lot-table scenario-diff-table housing-opt-chain-table"><thead><tr>' +
        "<th>Rank</th><th>Timing</th><th>Monte Carlo success</th><th>Essential spending funded</th><th>Score (0-100)</th>" +
        `</tr></thead><tbody>${rows}</tbody></table>`
      : "") +
    "<p class=\"small\" data-kind=\"state\">Ranked by lifetime value, as in Housing Comparison. Apply still uses the location search's pick.</p>" +
    "</div>"
  );
}
