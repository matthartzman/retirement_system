import { featureHiddenWhileOff } from "./dashboard_decomp_strategy_workspace.js";

// Item #330 (data-conditional auto-off): while a feature that switches itself off without data is
// off, no screen mentions it. Help prose (help_registry.js) that names such a feature lists the exact text here, by
// feature, and the panel drops it while the feature is off (featureHiddenWhileOff, the catalog's
// auto_off_without_data). Each text must occur in the registry as written, which
// tests/frontend/help_registry_auto_off.test.mjs checks, so an edit to the prose cannot strand it.
export const FEATURE_PROSE = {
  spending_tracker_ytd: [
    " Current-year transactions and spending analysis are on Actual Spending, under Track & Reconcile.",
    "Starting tracking is on Actual Spending, Accounts & Sources: it copies each account's current value into Prior Year End Balance, dated 12/31 of the prior year. ",
    ", and year-to-date (YTD) transactions",
    ", and the year-to-date (YTD) income comparison",
  ],
  education_funding_529: ["529 plans, "],
  equity_compensation: ["equity compensation, "],
};
// Glossary terms that name such a feature, dropped from "Words on this page" the same way.
export const FEATURE_TERMS = {
  "529 plan": "education_funding_529",
  "Equity compensation": "equity_compensation",
};
export function withoutHiddenFeatures(text) {
  let out = String(text || "");
  Object.keys(FEATURE_PROSE).forEach((key) => {
    if (featureHiddenWhileOff(key)) FEATURE_PROSE[key].forEach((t) => { out = out.split(t).join(""); });
  });
  return out;
}
export function hiddenTerm(term) {
  return !!FEATURE_TERMS[term] && featureHiddenWhileOff(FEATURE_TERMS[term]);
}
