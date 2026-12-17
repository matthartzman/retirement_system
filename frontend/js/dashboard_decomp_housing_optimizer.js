import { showFailure } from "./dashboard_decomp_save_errors.js";
// Housing move optimizer panel. Split out of
// dashboard_decomp_housing_scenarios.js on 2026-09-16: that file also owns the
// spending/housing screen and had reached 1,841 lines, and the optimizer block
// roughly doubles in size under the refinement design
// (documentation/archive/superpowers/specs/2026-09-16-housing-optimizer-refinement-design.md
// §9.1). 2026-09-17: relocated from Strategy -> Scenarios -> Scenario Change
// Sets to its own tab, Strategy -> Optimize -> Next Housing Move
// (dashboard_decomp_strategy_workspace.js's renderStrategyOptimize()), a
// better fit alongside the plan's other major planning-lever decisions.
// index.html loads this module BEFORE dashboard_decomp_strategy_workspace.js
// so the bare-global call in renderStrategyOptimize() resolves.
//
// Layout rule (design §9.2): every control is wrapped by housingOptField,
// which stacks the label ABOVE the control. A label placed to the left adds
// its width to every field and pushes a six-field row into horizontal
// scrolling, whereas a stacked cell is exactly as wide as its control. Helper
// text is never inline for the same reason -- it lives in the app's right-hand
// Context Help pane, reached via the "i" affordance and the field row's own
// showHousingOptFieldHelp() click (design §9.5).
//
// Sizing is CSS-class-driven (`year`, `zip`, `money`, `count` under a
// .housing-optimize-panel scope) rather than an inline width style attribute,
// so the widths stay in one place and can be tuned without touching this
// markup. Task 14 defines those classes.

const HOUSING_OPT_MIN_ANCHORS = 1;
const HOUSING_OPT_MAX_ANCHORS = 5;

// Persistence (§9.6). The <details> wrapper renderHousingOptimizePanelHtml()
// returns carries this id so saveHousingOptInputs() can scope its
// querySelectorAll to just the panel (never picking up unrelated page
// controls that happen to share an id-less coincidence) and so the details
// open/closed state has something stable to read and restore.
export const HOUSING_OPT_PANEL_ID = "housingOptPanel";
const HOUSING_OPT_RESULTS_ID = "housingOptimizeResults";
// Bumped from .v1 with the two-step flow (design 2026-09-19 §5.5/OQ-5).
// The key now also holds each move's selected ZIPs and the current step, and
// a selection saved under v1 was made against a form that had no selection
// table at all. Bumping rather than extending discards every pre-existing
// selection cleanly on first load, so api.py's stale-selection rejection is
// defence in depth rather than the first thing a returning user hits.
export const HOUSING_OPT_STORAGE_KEY = "retirement.housing_optimizer.v2";

// One-time dismissible notice (design 2026-09-19 §6.6): move costs are now
// priced as of the move's own year instead of today's, which changes every
// objective/ranking and shifts recommendations earlier -- households who saw
// results before the upgrade should be told once. Its own storage key, kept
// separate from HOUSING_OPT_STORAGE_KEY (the form-input cache), so
// dismissing the notice never touches saved inputs and vice versa.
const HOUSING_OPT_VALUATION_NOTICE_KEY = "retirement.housing_optimizer.valuation_notice_dismissed.v1";

function housingOptValuationNoticeDismissed() {
  try {
    return localStorage.getItem(HOUSING_OPT_VALUATION_NOTICE_KEY) === "1";
  } catch (e) {
    // Blocked/unavailable storage: show the notice every time rather than
    // throw -- the same fail-open choice loadHousingOptInputs() makes.
    return false;
  }
}

export function dismissHousingOptValuationNotice() {
  try {
    localStorage.setItem(HOUSING_OPT_VALUATION_NOTICE_KEY, "1");
  } catch (e) {
    // Blocked/unavailable storage: nothing to persist, but still hide it
    // for the rest of this session below.
  }
  const el = document.getElementById("housingOptValuationNotice");
  if (el) el.remove();
}

function housingOptValuationNoticeHtml() {
  if (housingOptValuationNoticeDismissed()) return "";
  return (
    '<div class="housing-opt-notice" id="housingOptValuationNotice">' +
    "<p class=\"small\" data-kind=\"warn\">Move costs are now in the dollars of the year you move, not today's dollars.</p>" +
    '<button class="btn tiny" type="button" data-on-click="dismissHousingOptValuationNotice()">Dismiss</button>' +
    "</div>"
  );
}

// Keys in the stored payload that are not themselves a DOM element's id --
// the per-move anchor *count* has no backing control (it is the module-level
// housingOptAnchorCounts map below) and the details open state belongs to
// the panel wrapper itself, not a form field. Prefixed with a double
// underscore so they can never collide with a real field id, which are all
// plain camelCase.
const HOUSING_OPT_PERSIST_META_KEYS = new Set([
  "__move1AnchorCount",
  "__move2AnchorCount",
  "__detailsOpen",
  // The step-1 selection and the wizard's position. Neither is a form
  // control: the selection lives in housingOptSelectedZips below (its
  // checkboxes are rendered from a screen response, not from the panel
  // markup) and the step index is the wizard's own state.
  "__selectedZips1",
  "__selectedZips2",
  "__stepIndex",
]);

// Enum/range constants mirroring src/housing/models.py and
// src/housing/zip_screen/schema.py exactly (Task 12) -- validateHousingOptForm
// checks these client-side so the Run button disables before a doomed request
// is ever sent, but src/housing/api.py's validate_request is the copy that is
// trusted. Both lists must be kept in sync by hand; there is no shared source
// a browser script can import from a Python module.
const HOUSING_OPT_OBJECTIVES = ["net_worth", "lifetime_cost", "mc_success_rate"];
const HOUSING_OPT_SEARCH_MODES = ["full", "narrowed"];
const HOUSING_OPT_MOVE2_STRATEGIES = ["anchored", "cross_product"];
const HOUSING_OPT_DISPOSITIONS = ["sell", "keep", "auto", "rent_out", "rent_then_sell"];
const HOUSING_OPT_ALLOWED_RADII_MILES = [5, 10, 25, 50];
const HOUSING_OPT_FAMILY_RADII_MILES = [10, 25, 50, 100];

// WP12.8: "Keep and rent out" is offered, and the Phase 1 "no rental income"
// disclosure retired, only while Rental Properties (rental_property_income) is
// on. Off, every text and control below is exactly what it was.
// A harness without the plan rows reads as off.
export function housingOptRentOutOn() {
  try {
    return typeof optionalFunctionEnabled === "function" && optionalFunctionEnabled("rental_property_income");
  } catch (e) {
    return false;
  }
}
// Design 2026-12-17 (the housing-engine chain): "Then refine the timing"
// hands the location search's pick to the "When to move" sweep, which is the
// Housing Comparison module. While that module is off the box is not drawn
// and the request never carries the flag, so nothing on this panel refers to
// a switched-off feature. A harness without the plan rows reads as off.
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

// The Phase 1 texts, shown while the feature is off.
const HOUSING_OPT_PHASE1_PANEL_IMPACT =
  "Phase 1 limitation: keeping the current home (Disposition = Keep) is scored as a pure cost center -- its carrying costs keep accruing and no rental income is modelled. A kept home can still win on net worth or lifetime cost by avoiding a sale's costs and capital-gains tax while it appreciates, but the comparison does not yet credit any rent it could earn. That comparison is Phase 2 (see the Disposition field's help for the same note in context).";
const HOUSING_OPT_PHASE1_NO_DUAL_CONNECTIONS =
  "When on, two combinations are rejected during candidate generation: keeping the current home while any move buys (no rental income exists to offset owning two homes in Phase 1), and buying a move before the current home's sale year. Concurrent second-move mode always keeps both homes, so this checkbox is disabled and ignored while concurrent is active.";
const HOUSING_OPT_PHASE1_DISPOSITION_MEANING =
  "What happens to the current home: Sell, Keep, or Auto (search both and let the objective decide).";
const HOUSING_OPT_PHASE1_DISPOSITION_CONNECTIONS =
  "Sell searches an earliest/latest sale-year window. Keep sets no sale at all -- the home's carrying costs keep accruing for the rest of the plan. Important: Keep does NOT mean the home is rented out. No rental income is modelled for a kept home in this phase; it is scored purely as an ongoing cost. (Turning a kept home into an income property is a separate, not-yet-built feature -- Phase 2.) 'Never own two homes at once' also treats Keep + any Buy move as disallowed by default, since there is no rental income in Phase 1 to justify owning two homes.";
const HOUSING_OPT_PHASE1_DISPOSITION_IMPACT =
  "Keep avoids selling costs and capital-gains tax and lets the home keep appreciating, which can make it win on net worth or lifetime cost despite earning no rental income -- but it also disables the sale-year fields and, with 'Never own two homes at once' on, rules out buying while keeping.";

// Per-move anchor counts, keyed by move index. Rendered markup and the
// add/remove controls both read this, so the two never disagree.
const housingOptAnchorCounts = { 1: HOUSING_OPT_MIN_ANCHORS, 2: HOUSING_OPT_MIN_ANCHORS };

// Step-1 selection bounds, mirroring src/housing/api.py's
// SELECTED_ZIPS_MIN/MAX (design §5.5). The count *is* the selection now --
// there is no separate size control that could disagree with it.
const HOUSING_OPT_SELECTED_ZIPS_MIN = 1;
const HOUSING_OPT_SELECTED_ZIPS_MAX = 10;

// Which ZIPs step 1 hands the optimizer, per move. Seeded by the screen
// (pre-checked exactly as the per-anchor quota promoted them, §5.3, so
// Continue with no interaction reproduces the old behaviour plus the quota)
// and edited by the selection table's checkboxes.
const housingOptSelectedZips = { 1: [], 2: [] };

// The last screen response per move, kept so the selection table can be
// re-rendered (a tick, a coverage warning) without another round trip.
const housingOptScreenPayloads = { 1: null, 2: null };

// Client-side screen memo (OQ-6): the filter fingerprint each stored payload
// was screened under. Re-pressing "Find candidate locations" without having
// changed anything is then a no-op rather than a second identical request.
// Keyed on the request body itself, so any field that reaches the screen --
// including the acquisition window, which now prices the affordability
// filter -- invalidates it automatically.
const housingOptScreenFingerprints = { 1: null, 2: null };

// Which of the two steps is showing. 1 = "Where and when could you go?",
// 2 = "What would it cost?".
let housingOptStepIndex = 1;

// Populated from src/housing/zip_screen/data/top_cities.csv, served alongside
// the screen endpoint. Falls back to the free-entry ZIP field when unavailable.
let HOUSING_OPT_TOP_CITIES = [];
let housingOptTopCitiesRequest = null; // in flight or done; cleared on failure so the next render retries

// Field help content registry (design §9.5), keyed by field id. Each value
// is DATA -- {title, meaning, connections, options, impact} -- not the
// rendered HTML. It is turned into HTML by calling the app's pageHelp()
// (dashboard.js:963) lazily, inside showHousingOptFieldHelp() below, at the
// moment a field is actually clicked.
//
// This has to be lazy rather than `pageHelp(...)` calls made right here at
// module-eval time: index.html loads dashboard_decomp_*.js modules (this one
// included -- see the file banner above) BEFORE dashboard.js, so pageHelp is
// not yet defined while this module's top level runs. Calling it here would
// throw a ReferenceError on every page load and take down the whole panel,
// not just housing help. Building a plain data object costs nothing at
// load time and defers the pageHelp() call to a point where dashboard.js has
// long since finished loading.
//
// Per-move fields (Move 1 and Move 2 share the same real-content controls --
// anchors, radius, min score, area type, max population, selected ZIPs, lot
// size) are generated once by housingOptMoveHelpEntries()
// below and registered under both `housingOptMove1<Field>` and
// `housingOptMove2<Field>` so the wording only has to be written once.
function housingOptMoveHelpEntries() {
  return {
    Anchors: {
      title: "Anchors",
      meaning:
        "The cities or ZIPs the search radiates from for this move. Between 1 and 5 are required.",
      connections:
        "Every anchor's radius search runs independently and the results are unioned and de-duplicated before the rest of the funnel (in_radius -> with_data -> ...) runs, so more anchors widen the candidate pool rather than narrowing it.",
      options:
        "Pick a handful of places the household would actually consider, spread out enough that their radii do not just overlap the same ZIPs. Toggle City/ZIP per anchor; City uses the built-in top-cities list, ZIP accepts any 5-digit code.",
      impact:
        "More anchors (up to 5) can only add candidates to the shortlist, never remove one; fewer anchors narrows the search area the optimizer can consider.",
    },
    Radius: {
      title: "Within (radius)",
      meaning: "How far from each anchor a candidate ZIP may be, in miles.",
      connections:
        "Applied per anchor at the in_radius funnel stage, the very first filter -- everything downstream (score, area type, population, price) only ever sees ZIPs that passed this test for at least one anchor.",
      options:
        "One of 5, 10, 25, or 50 miles. A tighter radius keeps the search close to the anchor; a wider one trades relevance for a larger candidate pool, which matters most when a small anchor area has few ZIPs with data.",
      impact:
        "Widening the radius can only add candidates (never removes ones already in range); narrowing it can empty the funnel if the anchor area is sparse.",
    },
    MinScore: {
      title: "Min score",
      meaning:
        "A floor on the ZIP's neighborhood stability score (0-100), which measures housing and economic stability -- not crime or safety.",
      connections:
        "Enforced at the above_score funnel stage, after in_radius and with_data. A ZIP below this floor is dropped regardless of how well it otherwise fits the dwelling spec.",
      options:
        "Raise it to bias the shortlist toward more established neighborhoods; lower it (default 60) to admit more ZIPs, especially in areas where high-quality data is thin.",
      impact:
        "Raising the floor shrinks the shortlist and can empty the funnel entirely in a sparsely-covered area; the shortlist preview's relaxation hint names this stage explicitly when it is the one that emptied the funnel.",
    },
    AreaType: {
      title: "Area type",
      meaning:
        "A single choice -- Any, Urban, Suburban, Exurban, or Rural -- compared against each ZIP's density-derived area type.",
      connections:
        "Enforced at the matching_area_type funnel stage. Any is the default and always passes every ZIP through this stage without hiding the stage from the funnel readout.",
      options:
        "Choose a specific type only when the household has a real preference for density; leave it at Any otherwise so the search is not narrowed on a dimension nobody cares about.",
      impact:
        "Choosing anything other than Any removes every ZIP whose density classification does not match, which can be severe in areas that skew heavily toward one type.",
    },
    MaxPopulation: {
      title: "Max population",
      meaning:
        "An optional ceiling on the ZIP's population (its place population, falling back to ZCTA population when that is absent). There is no minimum -- a small town is never excluded for being small.",
      connections:
        "Enforced at the under_population_cap funnel stage. Leaving it blank skips the stage entirely; it is the only funnel stage with no default value.",
      options:
        "Set it to keep the search away from large cities; leave it blank for no ceiling at all.",
      impact:
        "A ceiling can remove every candidate anchored on or near a dense city; the shortlist preview's relaxation hint calls this out by name (\"the population cap\") when it is the stage that emptied the funnel.",
    },
    SelectedZips: {
      title: "Candidate locations",
      meaning:
        "The ZIPs this move's search actually runs on: the ones ticked in the selection table after Find candidate locations. Between 1 and 10.",
      connections:
        "Replaces the old 'Shortlist size' pulldown, which asked how many ZIPs to promote without ever showing you which ones. The rows arrive pre-checked exactly as the screen promoted them -- one reserved slot per anchor, then the highest scorers -- so continuing without touching anything searches the same set the screen would have chosen. A 'covers 60521' badge marks a row that is its anchor's only representative.",
      options:
        "Tick more ZIPs to widen the search (each one is a full engine run per acquisition year and action, so the search grows with the count); untick ones the household would not actually move to. Unticking an anchor's last ZIP is allowed -- you will be told the selection no longer covers that anchor, but nothing is blocked.",
      impact:
        "This is the whole candidate set for the move. A ZIP not ticked here is never scored, and the results table can only ever recommend a location that was in this list.",
    },
    LotSize: {
      title: "Lot size",
      meaning:
        "A lot-size band (Under 1/4 acre through Over 3 acres) used only to adjust the estimated purchase price for this move's dwelling spec, the same way bedrooms, bathrooms, property type, and square footage do.",
      connections:
        "This value never screens ZIPs. The ZIP snapshot the search runs against has no per-ZIP lot-area column, so there is nothing for the funnel to filter on -- the shortlist reflects estimated price and the other funnel stages only, not lot size.",
      options:
        "Set it to match the kind of home the household actually wants; treat it purely as a price-estimate input, not as a way to narrow which ZIPs show up.",
      impact:
        "Changing the band shifts the estimated price up or down (and therefore whether a ZIP passes the price-range filter), but never adds or removes a ZIP on lot size itself -- do not read the shortlist as having been screened on lot size.",
    },
  };
}

// The remaining per-move dwelling-spec fields (§6.3): they only shape the
// estimated price a move's price-range filter is tested against, so their
// help is intentionally brief rather than a full four-section essay each --
// the real content for this group is "this feeds the price estimate, not
// the ZIP screen" (Lot size gets its own richer entry above, since it is the
// one of these most likely to be misread as a ZIP filter).
function housingOptMoveDwellingHelpEntries() {
  const pricesEstimate =
    "Feeds estimate_housing_cost as a multiplicative factor on the estimated purchase price for this move, exactly like bedrooms, bathrooms, property type, and square footage do.";
  const pricesEstimateConnections =
    "The estimated price this produces is what Price max is tested against at the affordable funnel stage -- this field does not filter ZIPs by itself.";
  return {
    Bedrooms: {
      title: "Bedrooms",
      meaning: "The bedroom count used for this move's dwelling spec.",
      connections: pricesEstimateConnections,
      options: "Match the household's real space needs; higher counts raise the estimated price.",
      impact: pricesEstimate,
    },
    Bathrooms: {
      title: "Bathrooms",
      meaning: "The bathroom count used for this move's dwelling spec.",
      connections: pricesEstimateConnections,
      options: "Match the household's real space needs; higher counts raise the estimated price.",
      impact: pricesEstimate,
    },
    PropertyType: {
      title: "Property type",
      meaning: "The property type (single family, townhome, condo, duplex, apartment) used for this move's dwelling spec. Apartment is rental-only.",
      connections: pricesEstimateConnections,
      options: "Pick the type the household would actually buy or rent; it shapes the price estimate, not which ZIPs are offered. Choosing Apartment forces this move's action to Rent or Auto -- Buy is blocked for apartments.",
      impact: pricesEstimate,
    },
    SqftBand: {
      title: "Square footage",
      meaning: "The square-footage band used for this move's dwelling spec.",
      connections: pricesEstimateConnections,
      options: "Pick the band that matches the size of home the household wants; a wider band is a reasonable choice when the exact size is undecided.",
      impact: pricesEstimate,
    },
    BuiltWithin: {
      title: "Built within",
      meaning: "An optional age ceiling, in years, on the dwelling used for the price estimate. Leave it blank for no ceiling.",
      connections: pricesEstimateConnections,
      options: "Set it only when new-construction-or-newer is a real requirement; otherwise leave it blank so older, otherwise-suitable homes are not excluded from the price estimate's basis.",
      impact: pricesEstimate,
    },
    PriceMax: {
      title: "Price max",
      meaning: "The top of the target purchase price for this move.",
      connections:
        "Unlike the other dwelling fields, this one DOES filter the funnel directly: it is the affordable stage, applied to each ZIP's estimated price.",
      options: "Leave it blank to skip the price filter entirely; set it to the most the household can actually afford.",
      impact: "Lowering it removes ZIPs whose estimated price is above it.",
    },
    Action: {
      title: "Action",
      meaning: "Whether this move buys, rents, or lets Auto search both and let the objective decide.",
      connections:
        "Buy makes the move's acquisition-year rules interact with dual-ownership and sale-timing validation (rules 4 and 5); Rent never does, since renting never creates an ownership conflict.",
      options: "Use Auto to compare buying and renting on the objective; force Buy or Rent only when the household has already decided.",
      impact: "Forcing Rent when 'Never own two homes at once' is on can resolve an otherwise-blocked combination, since renting is always permitted alongside owning the previous home.",
    },
  };
}

const HOUSING_OPT_FIELD_HELP = (() => {
  const help = {};
  const moveEntries = { ...housingOptMoveHelpEntries(), ...housingOptMoveDwellingHelpEntries() };
  for (const moveIndex of [1, 2]) {
    for (const field of Object.keys(moveEntries)) {
      help[`housingOptMove${moveIndex}${field}`] = moveEntries[field];
    }
  }

  help._panel = {
    title: "Where to live",
    meaning:
      "This is the \"Where to live\" engine. It answers: given the places you would consider, which location, year and action (buy or rent) for each move leaves the plan best off? It searches three independent decisions -- what happens to the current home, and where/what/when each of up to two moves is -- against the same deterministic engine and Monte Carlo runner as the rest of the plan, and ranks every resulting candidate by one objective. It does not answer whether moving at all beats staying put over a range of timings: that is the \"When to move\" engine, the workbook's Housing Comparison sheet, which holds the location fixed and varies the timing instead. The two are complementary, and neither substitutes for the other -- use this one once you know roughly when, and that one once you know roughly where.",
    connections:
      "Objective picks what is ranked: Ending net worth, Lifetime housing cost (minimized), or Monte Carlo success rate. Step 1 fixes the places and the timing; step 2 fixes everything the costing needs. Each searched move runs its own ZIP-radius screen -- a funnel of in_radius -> with_data -> above_score -> matching_area_type -> under_population_cap -> affordable -> distinct -> near_family -> per_anchor_quota -> promoted -- and you pick the candidates from what survives it.",
    options:
      "Start with Full grid search mode for a thorough run; switch to Narrowed only when the search space is too large to run in full. Step 1's 'Find candidate locations' shows exactly which ZIPs each move's screen returns, and what each is estimated to cost in the year you would move, before anything is run.",
    get impact() {
      return housingOptRentOutOn()
        ? "Keeping the current home comes in two forms. Keep scores it as a cost center: its carrying costs keep accruing and it earns nothing. Keep and rent out rents it from move 1's year at your monthly rent, with Schedule E, depreciation and the passive-loss limit, and each such row notes the year a sale would still keep the section 121 exclusion and the depreciation a sale would recapture."
        : HOUSING_OPT_PHASE1_PANEL_IMPACT;
    },
  };

  return help;
})();

// General (non-per-move) field help. Real-content fields get all four
// sections; year fields get a short "what this means" plus the §8
// validation rule that governs them (their real content is the rule, not a
// four-section essay about a single number).
Object.assign(HOUSING_OPT_FIELD_HELP, {
  housingOptObjective: {
    title: "Objective",
    meaning:
      "What the ranking maximizes -- or, for lifetime housing cost, minimizes -- across every candidate the search generates.",
    connections:
      "Applied only after every candidate has already been generated and simulated; it never changes which candidates exist, only their order in the results table.",
    options:
      "Ending net worth for the household's overall financial outcome, Lifetime housing cost to minimize what housing costs over the plan, or Monte Carlo success rate to optimize for plan resilience under simulated market returns.",
    impact:
      "Changing the objective can reorder the results table -- including which candidate is rank 1 and carries the 'Recommended' label -- without re-running the search.",
  },
  housingOptSearchMode: {
    title: "Search mode",
    meaning: "Controls how thoroughly the where/what/when grid is searched.",
    connections:
      "Full evaluates the entire grid of candidates exhaustively. Narrowed instead runs coordinate descent, one axis at a time, which is faster but is not guaranteed to find the same best candidate. Concurrent second-move mode (validation rule 8) is only available when this is Full.",
    options:
      "Use Full grid for a thorough search when the grid is small enough to run in reasonable time; switch to Narrowed only when Full is too slow for the number of anchors, moves, and windows involved.",
    impact:
      "Narrowed can miss the single best candidate that Full would have found, in exchange for materially faster runs; it also disables the 'Concurrent with move 1' option for move 2.",
  },
  housingOptMove2Strategy: {
    title: "Move-2 strategy",
    meaning:
      "How move 2's search space is built when a second move is enabled.",
    connections:
      "Anchored branches move 2's search from each of move 1's winning candidates. Cross-product instead searches every move-2 possibility against every move-1 possibility independently.",
    options:
      "Anchored on move-1 winners keeps the search tractable for most windows. Full cross-product is more thorough but can be rejected outright by the safety cap on large search windows.",
    impact:
      "Cross-product can surface a move-2 combination that Anchored would never reach (because it did not originate from a move-1 winner), at the cost of a much larger search that may hit the safety cap.",
  },
  housingOptNoDualOwnership: {
    title: "Never own two homes at once",
    meaning:
      "Constrains ownership only. Renting a residence while still owning the previous home is always permitted and is the intended way to bridge a timing gap -- this checkbox never blocks that.",
    get connections() {
      return housingOptRentOutOn()
        ? "When on, two combinations are rejected during candidate generation: keeping the current home without renting it (Keep) while any move buys, and buying a move before the current home's sale year. Keep and rent out is never rejected: the rented home's costs are rental expenses. Concurrent second-move mode always keeps both homes, so this checkbox is disabled and ignored while concurrent is active."
        : HOUSING_OPT_PHASE1_NO_DUAL_CONNECTIONS;
    },
    options:
      "Leave it on for a household that genuinely cannot carry two mortgages/insurance/tax bills at once. Turn it off to let the optimizer consider overlapping ownership windows and let the objective decide whether the overlap is worth it.",
    impact:
      "Turning it off can surface candidates with a dual-ownership window (flagged with a note on that result row) that would otherwise never be generated; turning it on can eliminate the Keep + Buy combination entirely, which validation blocks the Run button for if it is the only combination available.",
  },
  housingOptChainScheduleSearch: {
    title: "Then refine the timing",
    meaning:
      "After the location search ranks its candidates, hand the top one to the \"When to move\" sweep (the workbook's Housing Comparison), which holds that location fixed and tries nearby sale and move years, and buy versus rent where you left the action on Auto.",
    connections:
      "The sweep keeps this search's own rules: never own two homes at once, no gap year, family presence, move 2 after move 1, and the disposition you chose. It prices every year with the ZIP this search picked, not the state average Housing Comparison uses on its own. It is offered only while Housing Comparison is on in Plan Features.",
    options:
      "Leave it off for the plain location search. Turn it on for a second opinion on timing, ranked by lifetime value with a short Monte Carlo check.",
    impact:
      "Adds roughly the cost of one Housing Comparison sheet to the run. The refined timing is ranked by lifetime value (spending plus after-tax ending net worth, in today's dollars), the basis Housing Comparison uses. The results table and the Apply button are unchanged; the refined timing is shown under the table for you to compare, not applied.",
  },
  housingOptPresenceEnabled: {
    title: "Family presence -- enable",
    meaning:
      "Turns on a hard filter that drops any candidate whose residence, in any year of the presence window, is farther than the radius from the family ZIP.",
    connections:
      "When enabled, this becomes the near_family funnel stage, the last screen before scoring -- it runs after price and distinctness. A concurrent second residence satisfies presence for the years it is held, the same as it does today.",
    options:
      "Enable it when staying near a specific place (family, school, a job) during specific years is a real requirement, not merely a preference; leave it off otherwise so it does not needlessly shrink the candidate pool.",
    impact:
      "Enabling it can empty the funnel if the radius is too tight for the anchors chosen -- the near_family stage count in the funnel readout, and each shortlist row's distance-to-family annotation, are there to help diagnose that.",
  },
  housingOptPresenceZip: {
    title: "Family ZIP",
    meaning: "The 5-digit ZIP that proximity is measured from when family presence is enabled.",
    connections:
      "Distance from every candidate's residence to this ZIP is computed with the same haversine calculation used for anchor-radius screening, and is enforced by the near_family funnel stage.",
    options:
      "Use the ZIP of the place the household actually needs to stay near -- a relative's home, a school, or similar -- not necessarily an anchor ZIP for either move.",
    impact:
      "Changing it re-centers which candidates satisfy the presence requirement; combined with a tight radius this can flip a previously-passing candidate to rejected or vice versa.",
  },
  housingOptPresenceRadius: {
    title: "Family presence -- within",
    meaning: "How far from the family ZIP the household may live during the presence window.",
    connections:
      "Enforced by the near_family funnel stage together with the family ZIP and the from/through years -- all four values act as one combined filter.",
    options:
      "One of 10, 25, 50, or 100 miles. Use the smallest radius that still reflects the real requirement; an unnecessarily tight radius is a common way to accidentally empty the funnel.",
    impact:
      "A tighter radius removes more candidates (and can empty the funnel entirely); a wider one is more forgiving but weakens the guarantee that the household stays near the family ZIP.",
  },
  housingOptDisposition: {
    title: "Disposition (current home)",
    get meaning() {
      return housingOptRentOutOn()
        ? "What happens to the current home: Sell, Keep, Keep and rent out, or Auto (search them all and let the objective decide)."
        : HOUSING_OPT_PHASE1_DISPOSITION_MEANING;
    },
    get connections() {
      return housingOptRentOutOn()
        ? "Sell searches an earliest/latest sale-year window. Keep sets no sale: the home's carrying costs keep accruing and it earns no rent. Keep and rent out keeps it and rents it from move 1's year at the monthly rent you type (blank: your Rental Properties converted home's rent; with neither it is not searched); from then its carrying costs are rental expenses. Owning it while a move buys is allowed even with 'Never own two homes at once' on, because it is rented."
        : HOUSING_OPT_PHASE1_DISPOSITION_CONNECTIONS;
    },
    get impact() {
      return housingOptRentOutOn()
        ? "Keep and rent out adds rent and its tax: a loss is limited by the passive-activity rules, and a later sale loses the section 121 exclusion about three years after the move-out (the row says the year) and taxes the depreciation taken at up to 25%. Keep avoids selling costs and capital-gains tax and lets the home keep appreciating, but earns nothing."
        : HOUSING_OPT_PHASE1_DISPOSITION_IMPACT;
    },
    options:
      "Choose Sell or Keep only when the household has already decided; choose Auto to let the search compare both and report whichever wins on the objective.",
  },
  housingOptRentOutRent: {
    title: "Monthly rent if rented out",
    meaning: "The rent you expect to charge for the current home, per month, in today's dollars. Shown only while Rental Properties is on.",
    connections:
      "Keep and rent out rents the home from move 1's year at this rent, growing with inflation. Blank uses the rent of your Rental Properties converted home; with neither, Keep and rent out is not searched. No rent is ever suggested.",
    options: "Use a realistic market rent for the home as it is. Vacancy and expenses come from your converted home on Rental Properties, if you have one.",
    impact: "A higher rent makes Keep and rent out score better; the tax on it and any passive-loss limit are applied by the projection.",
  },
  housingOptDownPaymentPct: {
    title: "Down payment %",
    meaning: "The share of the purchase price paid up front, as a percentage. Applies to every move that ends up buying in this search.",
    connections:
      "Feeds the buy-move cost basis the same way api.py's own default (20%) does when this field is left at its default -- the principal financed is purchase price x (1 - down payment %).",
    options: "Raise it to shrink the financed principal and the monthly P&I payment shown in the results table; lower it to keep more cash available for other goals.",
    impact: "A higher down payment lowers the monthly P&I payment and total interest paid, at the cost of more cash committed up front -- it does not change the purchase price itself.",
  },
  housingOptMortgageRatePct: {
    title: "Mortgage rate %",
    meaning: "The fixed annual mortgage interest rate used for every move that ends up buying. Pre-filled with the app's own flat default rate.",
    connections:
      "Feeds the same monthly P&I calculation as Down payment %, using a fixed 30-year term (there is no loan-term input anywhere in this app). Clearing this field entirely reverts to a per-location rate lookup instead of one flat rate for every candidate -- but today every location resolves to the same flat default rate (6.85%), so clearing the field currently has no effect versus leaving it at its pre-filled value. The per-location lookup exists for when location-specific rates are added.",
    options: "Leave the pre-filled default if unsure; set a specific rate for a rate lock already in hand; clearing the field has no effect today (see Connections) but is available for when per-location rates are added.",
    impact: "A higher rate raises the monthly P&I payment shown in results without changing the purchase price. Clearing the field currently has no effect on ranking, since every location resolves to the same flat default rate today.",
  },
  housingOptMove2Enabled: {
    title: "Consider a second move",
    meaning:
      "Adds a second acquisition to the search, with its own anchors, where/what/when rows, and mode (sequential or concurrent).",
    connections:
      "When on, move 2 is combined with move 1 either by the Anchored or Cross-product strategy (see Move-2 strategy) and, unless Concurrent is checked, must be able to happen after move 1 (validation rule 3).",
    options:
      "Leave it off for a plan with a single relocation; turn it on to search a two-move sequence, such as an initial downsize followed by a later move, or a concurrent second residence.",
    impact:
      "Enabling it roughly squares the size of the search (every move-1 candidate combined with every move-2 candidate under the chosen strategy), which is the main driver of how long a run takes.",
  },
  housingOptMove2Concurrent: {
    title: "Concurrent with move 1",
    meaning:
      "Keeps the move-1 home and adds move 2 as a second residence, rather than move 2 replacing move 1's home.",
    connections:
      "Only available when Search mode is Full grid (validation rule 8); selecting Narrowed search mode disables and unchecks it. While concurrent, 'Never own two homes at once' is disabled and ignored, because both homes are always kept together.",
    options:
      "Check it to model owning two homes at once by design -- for example a second residence used for family presence -- rather than a sequential relocation.",
    impact:
      "Turning it on removes the requirement that move 2 happen after move 1 and forces dual ownership to be permitted for the years both homes are held; turning it off (or switching to Narrowed search mode, which forces it off) restores the sequential move-2 timing rule.",
  },
  housingOptMove2AnchorCount: {
    title: "Anchor count",
    meaning:
      "How many of move 1's winning candidates the Anchored move-2 strategy branches its search from.",
    connections:
      "Only meaningful when Move-2 strategy is Anchored -- Cross-product searches every move-2 possibility against every move-1 possibility and ignores this value.",
    options:
      "A higher count considers more of move 1's near-best outcomes as starting points for move 2, at the cost of a larger search; the default of 5 is a reasonable middle ground.",
    impact:
      "Raising it can surface a move-2 combination that branches from a move-1 candidate outside the top few, which a lower count would have excluded before move 2 was ever searched.",
  },
  // Year fields: a short "what this means" plus the §8 validation rule that
  // governs them, rather than a full four-section essay about a single
  // number -- the rule IS the content that matters for a year field.
  housingOptEarliestSale: {
    title: "Earliest sale year",
    meaning: "The first year the current home may be sold, when the disposition searches or forces a sale.",
    connections:
      "Validation rule 1 (design §8): must not be after the latest sale year. Ignored entirely -- and disabled in the form -- when Disposition is Keep, since there is no sale to schedule.",
    options: "Pick a year within the plan's timeline that reflects the earliest the household would realistically list the home.",
    impact: "Raising it narrows the sale-year window the optimizer may choose from; setting it past the latest sale year blocks the Run button until fixed.",
  },
  housingOptLatestSale: {
    title: "Latest sale year",
    meaning: "The last year the current home may be sold, when the disposition searches or forces a sale.",
    connections:
      "Validation rule 1 (design §8): must not be before the earliest sale year. Also interacts with rule 5: with 'Never own two homes at once' on and move 1 buying, move 1's latest acquisition year must be at least this value.",
    options: "Pick a year within the plan's timeline that reflects the latest the household would still consider selling.",
    impact: "Lowering it narrows the sale-year window; setting it before the earliest sale year, or before move 1's forced-buy year under no-dual-ownership, blocks the Run button until fixed.",
  },
  housingOptMove1Earliest: {
    title: "Move 1 -- earliest year",
    meaning: "The first year move 1 may be acquired -- the closing year for a purchase, the lease start year for a rental.",
    connections: "Validation rule 2 (design §8): must not be after move 1's latest year.",
    options: "Pick a year within the plan's timeline that reflects the earliest this move could realistically happen.",
    impact: "Raising it narrows the acquisition-year window the optimizer may choose move 1 within; setting it past the latest year blocks the Run button until fixed.",
  },
  housingOptMove1Latest: {
    title: "Move 1 -- latest year",
    meaning: "The last year move 1 may be acquired.",
    connections:
      "Validation rule 2 (design §8): must not be before move 1's earliest year. Also interacts with rule 3 (move 2 must be able to happen after move 1, when sequential) and rule 5 (no-dual-ownership forced-buy timing).",
    options: "Pick a year within the plan's timeline that reflects the latest this move could realistically happen.",
    impact: "Lowering it narrows the window and can conflict with move 2's timing or the no-dual-ownership rule, both of which block the Run button until resolved.",
  },
  housingOptMove2Earliest: {
    title: "Move 2 -- earliest year",
    meaning: "The first year move 2 may be acquired, when a second move is enabled.",
    connections: "Validation rule applied alongside move 1's: move 2's earliest year must not be after move 2's latest year.",
    options: "Pick a year within the plan's timeline that reflects the earliest move 2 could realistically happen.",
    impact: "Raising it narrows move 2's acquisition-year window; combined with a low latest year it can also violate rule 3 (move 2 must be able to happen after move 1) unless Concurrent is checked.",
  },
  housingOptMove2Latest: {
    title: "Move 2 -- latest year",
    meaning: "The last year move 2 may be acquired, when a second move is enabled.",
    connections:
      "Validation rule 3 (design §8): in sequential mode, must be after move 1's earliest year -- 'Move 2 must be able to happen after move 1.' Not enforced when Concurrent is checked.",
    options: "Pick a year within the plan's timeline that reflects the latest move 2 could realistically happen.",
    impact: "Lowering it too close to (or before) move 1's earliest year blocks the Run button with the rule-3 message, unless Concurrent mode is on.",
  },
  housingOptPresenceFrom: {
    title: "Family presence -- from year",
    meaning: "The first year of the family-presence window, when family presence is enabled.",
    connections: "Validation rule 7 (design §8): must not be after the through year, alongside the 5-digit-ZIP requirement.",
    options: "Pick the year the presence requirement should start applying.",
    impact: "Raising it narrows the window of years the near_family filter is enforced over; setting it past the through year blocks the Run button until fixed.",
  },
  housingOptPresenceThrough: {
    title: "Family presence -- through year",
    meaning: "The last year of the family-presence window, when family presence is enabled.",
    connections: "Validation rule 7 (design §8): must not be before the from year.",
    options: "Pick the year the presence requirement should stop applying.",
    impact: "Lowering it narrows the window of years the near_family filter is enforced over; setting it before the from year blocks the Run button until fixed.",
  },
});

// Layout primitives

// `key` is both the control's id and its help-registry key, so the DOM, the
// help registry and the persistence snapshot (Task 15) all agree on one name.
function housingOptField(key, labelText, controlHtml, hint) {
  return `<div class="housing-opt-field" data-on-click="showHousingOptFieldHelp('${key}')"><label for="${key}">${esc(labelText)}<button type="button" class="field-info-i" title="${esc(hint || labelText)}" aria-label="More info: ${esc(hint || labelText)}">i</button></label>${controlHtml}</div>`;
}

function housingOptRow(title, fieldsHtml) {
  return `<div class="housing-opt-row"><div class="housing-opt-row-label">${esc(title)}</div><div class="housing-opt-row-fields">${fieldsHtml}</div></div>`;
}

function housingOptSelect(id, options, extraAttrs) {
  const opts = options
    .map(
      (o) =>
        `<option value="${esc(o.value)}"${o.selected ? " selected" : ""}>${esc(o.label)}</option>`,
    )
    .join("");
  return `<select id="${id}"${extraAttrs ? " " + extraAttrs : ""}>${opts}</select>`;
}

// Shared option sets (§6.2, §6.3, §7.1)
//
// The concrete value/label pairs live in HOUSING_DWELLING_OPTIONS
// (dashboard_shared_helpers.js), read here as a bare global via that file's
// window bridge, so this panel and the spending screen's next-housing-step
// fields (dashboard_decomp_housing_scenarios.js) render from one source
// (Task 16, design doc §10/§14). Only this panel's own defaults and its
// "any" search wildcard -- meaningless on the spending screen, which records
// one concrete dwelling -- are added locally.

function _withSelected(opts, selectedValue) {
  return opts.map((o) =>
    o.value === selectedValue ? { ...o, selected: true } : { ...o },
  );
}

const HOUSING_OPT_AREA_TYPES = [
  { value: "any", label: "Any", selected: true },
  ...HOUSING_DWELLING_OPTIONS.areaTypes,
];

const HOUSING_OPT_BEDROOMS = _withSelected(
  HOUSING_DWELLING_OPTIONS.bedrooms,
  "3",
);

const HOUSING_OPT_BATHROOMS = _withSelected(
  HOUSING_DWELLING_OPTIONS.bathrooms,
  "2",
);

const HOUSING_OPT_PROPERTY_TYPES = _withSelected(
  HOUSING_DWELLING_OPTIONS.propertyTypes,
  "single_family",
);

const HOUSING_OPT_SQFT_BANDS = _withSelected(
  HOUSING_DWELLING_OPTIONS.sqftBands,
  "1800_2500",
);

const HOUSING_OPT_LOT_SIZE_BANDS = _withSelected(
  HOUSING_DWELLING_OPTIONS.lotSizeBands,
  "quarter_half",
);

const HOUSING_OPT_MOVE_ACTIONS = [
  { value: "auto", label: "Auto (search buy & rent)", selected: true },
  { value: "buy", label: "Buy only" },
  { value: "rent", label: "Rent only" },
];

const HOUSING_OPT_MOVE_RADII = [
  { value: "5", label: "Within 5 miles" },
  { value: "10", label: "Within 10 miles" },
  { value: "25", label: "Within 25 miles", selected: true },
  { value: "50", label: "Within 50 miles" },
];

const HOUSING_OPT_PRESENCE_RADII = [
  { value: "10", label: "Within 10 miles" },
  { value: "25", label: "Within 25 miles", selected: true },
  { value: "50", label: "Within 50 miles" },
  { value: "100", label: "Within 100 miles" },
];

const HOUSING_OPT_OBJECTIVE_LABELS = {
  net_worth: "Ending net worth",
  lifetime_cost: "Lifetime housing cost",
  mc_success_rate: "Monte Carlo success rate",
};

// Anchors (§9.3)

function housingOptAnchorCityOptionsHtml() {
  return (
    `<option value="">Select a city</option>` +
    HOUSING_OPT_TOP_CITIES.map(
      (c) =>
        `<option value="${esc(c.anchor_zip)}">${esc(c.city)}, ${esc(c.state_abbrev)}</option>`,
    ).join("")
  );
}

// One compact anchor entry: a City/ZIP mode toggle plus either the top_cities
// select or a 5-character ZIP input. The mode select carries the field key so
// housingOptField's `for` attribute points at a real control.
export function housingOptAnchorEntryHtml(moveIndex, i) {
  const key = `housingOptMove${moveIndex}Anchor${i}`;
  const cityId = `housingOptMove${moveIndex}AnchorCity${i}`;
  const zipId = `housingOptMove${moveIndex}AnchorZip${i}`;
  const mode = housingOptSelect(
    key,
    [
      { value: "city", label: "City", selected: true },
      { value: "zip", label: "ZIP" },
    ],
    `data-on-change="toggleHousingOptAnchorMode(${moveIndex}, ${i}); debouncedRefreshHousingOptValidation()"`,
  );
  const city = `<select id="${cityId}" class="housing-opt-anchor-city" data-on-change="debouncedRefreshHousingOptValidation()">${housingOptAnchorCityOptionsHtml()}</select>`;
  const zip = `<input type="text" id="${zipId}" class="zip housing-opt-anchor-zip" maxlength="5" inputmode="numeric" placeholder="60521" hidden data-on-input="debouncedRefreshHousingOptValidation()">`;
  const remove =
    i >= HOUSING_OPT_MIN_ANCHORS
      ? `<button class="btn small housing-opt-anchor-remove" type="button" data-on-click="removeHousingOptAnchor(${moveIndex}, ${i})" aria-label="Remove anchor ${i + 1}">&times;</button>`
      : "";
  const control = `<div class="housing-opt-anchor-controls">${mode}${city}${zip}${remove}</div>`;
  return housingOptField(
    key,
    `Anchor ${i + 1}`,
    control,
    "A city or ZIP the search radiates from. Each searched move takes 1-5 anchors.",
  );
}

export function renderHousingOptAnchorsHtml(moveIndex) {
  const n = housingOptAnchorCounts[moveIndex] || HOUSING_OPT_MIN_ANCHORS;
  const entries = Array.from({ length: n }, (_, i) =>
    housingOptAnchorEntryHtml(moveIndex, i),
  ).join("");
  return `<div class="housing-opt-anchors" id="housingOptMove${moveIndex}Anchors">${entries}</div><div class="housing-opt-anchor-actions"><button class="btn small" type="button" id="housingOptMove${moveIndex}AddAnchor" data-on-click="addHousingOptAnchor(${moveIndex})">+ Add anchor</button></div>`;
}

export function toggleHousingOptAnchorMode(moveIndex, i) {
  const mode = String(
    document.getElementById(`housingOptMove${moveIndex}Anchor${i}`)?.value || "city",
  );
  const city = document.getElementById(`housingOptMove${moveIndex}AnchorCity${i}`);
  const zip = document.getElementById(`housingOptMove${moveIndex}AnchorZip${i}`);
  if (city) city.hidden = mode !== "city";
  if (zip) zip.hidden = mode !== "zip";
}

export function addHousingOptAnchor(moveIndex) {
  const n = housingOptAnchorCounts[moveIndex] || HOUSING_OPT_MIN_ANCHORS;
  if (n >= HOUSING_OPT_MAX_ANCHORS) return;
  housingOptAnchorCounts[moveIndex] = n + 1;
  redrawHousingOptAnchors(moveIndex, n);
  // +/- Add anchor is a click, not an input/change event, so it does not
  // reach the panel's delegated oninput/onchange listener (§9.6) on its own.
  debouncedSaveHousingOptInputs();
}

export function removeHousingOptAnchor(moveIndex, i) {
  const n = housingOptAnchorCounts[moveIndex] || HOUSING_OPT_MIN_ANCHORS;
  if (n <= HOUSING_OPT_MIN_ANCHORS || i < HOUSING_OPT_MIN_ANCHORS) return;
  housingOptAnchorCounts[moveIndex] = n - 1;
  redrawHousingOptAnchors(moveIndex, n);
  debouncedSaveHousingOptInputs();
}

// Snapshots each existing anchor's mode/city/zip before a redraw rebuilds the
// container's innerHTML from scratch -- innerHTML replacement discards the
// live <select>/<input> elements (and whatever the user had chosen or typed
// into them), so add/remove would otherwise reset every prior anchor back to
// its just-rendered default instead of only appending or dropping the one
// anchor that actually changed.
function housingOptAnchorSnapshot(moveIndex, n) {
  const snap = [];
  for (let i = 0; i < n; i++) {
    snap.push({
      mode: document.getElementById(`housingOptMove${moveIndex}Anchor${i}`)?.value,
      city: document.getElementById(`housingOptMove${moveIndex}AnchorCity${i}`)?.value,
      zip: document.getElementById(`housingOptMove${moveIndex}AnchorZip${i}`)?.value,
    });
  }
  return snap;
}

function housingOptAnchorRestore(moveIndex, snap) {
  snap.forEach((s, i) => {
    if (!s) return;
    const modeEl = document.getElementById(`housingOptMove${moveIndex}Anchor${i}`);
    if (modeEl && s.mode != null) modeEl.value = s.mode;
    const cityEl = document.getElementById(`housingOptMove${moveIndex}AnchorCity${i}`);
    if (cityEl && s.city != null) cityEl.value = s.city;
    const zipEl = document.getElementById(`housingOptMove${moveIndex}AnchorZip${i}`);
    if (zipEl && s.zip != null) zipEl.value = s.zip;
    toggleHousingOptAnchorMode(moveIndex, i);
  });
}

function redrawHousingOptAnchors(moveIndex, prevN) {
  const container = document.getElementById(`housingOptMove${moveIndex}Anchors`);
  if (!container) return;
  const n = housingOptAnchorCounts[moveIndex] || HOUSING_OPT_MIN_ANCHORS;
  const snap = housingOptAnchorSnapshot(moveIndex, Math.min(n, prevN ?? n));
  container.innerHTML = Array.from({ length: n }, (_, i) =>
    housingOptAnchorEntryHtml(moveIndex, i),
  ).join("");
  housingOptAnchorRestore(moveIndex, snap);
}

export function loadHousingOptTopCities() {
  housingOptTopCitiesRequest ||= fetchHousingOptTopCities();
  return housingOptTopCitiesRequest;
}

async function fetchHousingOptTopCities() {
  try {
    const payload = await api("/api/housing/top-cities", { method: "GET" });
    if (!(payload && payload.success && Array.isArray(payload.cities))) housingOptTopCitiesRequest = null;
    else {
      HOUSING_OPT_TOP_CITIES = payload.cities;
      const selects = document.querySelectorAll?.(".housing-opt-anchor-city") || [];
      const stored = loadHousingOptInputs();
      selects.forEach((select) => {
        // A restored city could not be selected before its option existed, so fall back to the saved value.
        const current = select.value || stored[select.id] || "";
        select.innerHTML = housingOptAnchorCityOptionsHtml();
        select.value = current;
      });
    }
  } catch (e) {
    // Non-fatal: the free-entry ZIP mode remains usable either way.
    housingOptTopCitiesRequest = null;
  }
}

// Persistence (§9.6)
//
// Follows the scenarioWriteSets pattern (dashboard_decomp_housing_scenarios.js
// SCENARIO_SET_STORAGE_KEY): one JSON object under one key, every access
// wrapped in try/catch, silently ignored when storage is blocked, cleared or
// unparseable -- the form simply starts at its defaults rather than surfacing
// an error the user can do nothing about.
//
// Stored: every panel input's value, the anchor lists (as a count -- see
// HOUSING_OPT_PERSIST_META_KEYS), the move-2 enabled flag and the <details>
// open state. Deliberately NOT stored: anything derived from a run --
// results, candidates, shortlists. saveHousingOptInputs() only reads actual
// form controls (input/select/textarea) and explicitly skips the results
// container and everything inside it, so a restored form always starts with
// an empty result area and a stale recommendation can never be mistaken for
// a fresh one. Unknown keys in a stored payload are simply never matched by
// housingOptHydratePanelHtml() below, and missing keys leave the
// already-rendered default in place, so the shape can grow without a
// migration.

export function loadHousingOptInputs() {
  try {
    return JSON.parse(localStorage.getItem(HOUSING_OPT_STORAGE_KEY) || "{}") || {};
  } catch (e) {
    // Blocked, cleared, or corrupt storage is not an error worth surfacing:
    // the form simply starts at its defaults.
    return {};
  }
}

export function saveHousingOptInputs() {
  try {
    const root = document.getElementById(HOUSING_OPT_PANEL_ID);
    if (!root || typeof root.querySelectorAll !== "function") return;
    const resultsRoot = document.getElementById(HOUSING_OPT_RESULTS_ID);
    const data = {};
    root.querySelectorAll("[id]").forEach((el) => {
      if (!el || !el.id) return;
      if (el.id === HOUSING_OPT_RESULTS_ID) return;
      if (
        resultsRoot &&
        typeof resultsRoot.contains === "function" &&
        resultsRoot.contains(el)
      ) {
        // Never persist anything living inside the results container -- it
        // is entirely derived from a run.
        return;
      }
      const tag = String(el.tagName || "").toUpperCase();
      if (tag === "INPUT") {
        data[el.id] =
          String(el.type || "").toLowerCase() === "checkbox" ? !!el.checked : el.value;
      } else if (tag === "SELECT" || tag === "TEXTAREA") {
        data[el.id] = el.value;
      }
    });
    data.__move1AnchorCount = housingOptAnchorCounts[1] || HOUSING_OPT_MIN_ANCHORS;
    data.__move2AnchorCount = housingOptAnchorCounts[2] || HOUSING_OPT_MIN_ANCHORS;
    data.__detailsOpen = !!root.open;
    // The selection and the step. Saved by value rather than read back off
    // the checkboxes, because the selection table is rendered from a screen
    // response and is simply absent until one has been run -- reading the
    // DOM would persist "nothing selected" every time the panel is opened.
    data.__selectedZips1 = [...(housingOptSelectedZips[1] || [])];
    data.__selectedZips2 = [...(housingOptSelectedZips[2] || [])];
    data.__stepIndex = housingOptStepIndex;
    localStorage.setItem(HOUSING_OPT_STORAGE_KEY, JSON.stringify(data));
  } catch (e) {
    // Blocked or unavailable storage is not worth surfacing -- the form
    // simply will not be remembered for next time.
  }
}

let housingOptSaveTimer = null;

// Wired to a single delegated oninput/onchange/ontoggle on the panel's
// <details> wrapper (they all bubble to it except ontoggle, which fires on
// the element itself) rather than to each of the ~30 individual fields, so
// adding a field never means remembering to also wire its persistence.
export function debouncedSaveHousingOptInputs() {
  if (housingOptSaveTimer) clearTimeout(housingOptSaveTimer);
  housingOptSaveTimer = setTimeout(saveHousingOptInputs, 400);
}

// ---- string-level hydration -------------------------------------------
//
// renderHousingOptimizePanelHtml() only ever returns an HTML *string* for a
// caller to assign into innerHTML -- by the time it runs there is no
// element tree yet for a restored value to be applied to via
// document.getElementById(...).value = ... . These helpers instead patch
// the generated markup itself before it is returned, which also means
// restoration works identically however the caller chooses to mount it.

// Finds the [start, end) range of the single element carrying id="id" --
// its whole `<select ...>...</select>` block if it is a select (so option
// `selected` flags can be rewritten), otherwise just its opening tag.
function housingOptFindTagRange(html, id) {
  const idAttr = `id="${id}"`;
  const idx = html.indexOf(idAttr);
  if (idx === -1) return null;
  const tagStart = html.lastIndexOf("<", idx);
  if (tagStart === -1) return null;
  const tagNameMatch = /^<(\w+)/.exec(html.slice(tagStart));
  const tagName = tagNameMatch ? tagNameMatch[1].toLowerCase() : "";
  const openTagEnd = html.indexOf(">", idx) + 1;
  if (openTagEnd <= 0) return null;
  if (tagName === "select") {
    const closeIdx = html.indexOf("</select>", openTagEnd);
    if (closeIdx !== -1) return [tagStart, closeIdx + "</select>".length];
  }
  return [tagStart, openTagEnd];
}

function housingOptHydrateOne(html, id, transform) {
  const range = housingOptFindTagRange(html, id);
  if (!range) return html; // unknown/removed id -- leave the default alone
  const [start, end] = range;
  return html.slice(0, start) + transform(html.slice(start, end)) + html.slice(end);
}

function housingOptSetAttr(block, attr, value) {
  const openEnd = block.indexOf(">");
  const openTag = openEnd === -1 ? block : block.slice(0, openEnd + 1);
  const rest = openEnd === -1 ? "" : block.slice(openEnd + 1);
  const re = new RegExp(` ${attr}="[^"]*"`);
  const newOpenTag = re.test(openTag)
    ? openTag.replace(re, ` ${attr}="${value}"`)
    : openTag.replace(/^<(\w+)/, `<$1 ${attr}="${value}"`);
  return newOpenTag + rest;
}

function housingOptSetBooleanAttr(block, attr, on) {
  const openEnd = block.indexOf(">");
  const openTag = openEnd === -1 ? block : block.slice(0, openEnd + 1);
  const rest = openEnd === -1 ? "" : block.slice(openEnd + 1);
  const has = new RegExp(`[ "]${attr}(=|>| |$)`).test(openTag);
  let newOpenTag = openTag;
  if (on && !has) newOpenTag = openTag.replace(/^<(\w+)/, `<$1 ${attr}`);
  if (!on && has) newOpenTag = openTag.replace(new RegExp(` ${attr}(="[^"]*")?`), "");
  return newOpenTag + rest;
}

function housingOptHydrateSelectBlock(block, rawValue) {
  let out = block.replace(/ selected(?=[ >])/g, "");
  const marker = `value="${rawValue}"`;
  const idx = out.indexOf(marker);
  if (idx === -1) return out; // stored value no longer a valid option: keep default
  const tagEnd = out.indexOf(">", idx);
  if (tagEnd === -1) return out;
  return out.slice(0, tagEnd) + " selected" + out.slice(tagEnd);
}

// Applies every key of a loadHousingOptInputs() payload onto freshly
// generated panel markup. Keys that do not correspond to any id in the
// markup (removed fields, or garbage from a corrupt/foreign payload) are
// simply no-ops -- see housingOptHydrateOne -- which is what lets the
// stored shape grow or shrink without a migration.
function housingOptHydratePanelHtml(html, stored) {
  let out = html;
  for (const [id, raw] of Object.entries(stored || {})) {
    if (HOUSING_OPT_PERSIST_META_KEYS.has(id)) continue;
    out = housingOptHydrateOne(out, id, (block) => {
      if (typeof raw === "boolean") return housingOptSetBooleanAttr(block, "checked", raw);
      if (/^<select/i.test(block)) return housingOptHydrateSelectBlock(block, raw);
      return housingOptSetAttr(block, "value", esc(String(raw)));
    });
    // An anchor's City/ZIP mode select has no `checked`/`selected` bearing on
    // which of its two sibling controls is visible -- that is a separate
    // `hidden` attribute toggleHousingOptAnchorMode() otherwise only sets at
    // click time. Restore it here too, or a restored "zip" mode would show
    // the city dropdown and hide the very zip field that holds the value.
    const anchorMode = /^housingOptMove(\d)Anchor(\d+)$/.exec(id);
    if (anchorMode && typeof raw !== "boolean") {
      const mode = String(raw);
      const cityId = `housingOptMove${anchorMode[1]}AnchorCity${anchorMode[2]}`;
      const zipId = `housingOptMove${anchorMode[1]}AnchorZip${anchorMode[2]}`;
      out = housingOptHydrateOne(out, cityId, (block) =>
        housingOptSetBooleanAttr(block, "hidden", mode !== "city"),
      );
      out = housingOptHydrateOne(out, zipId, (block) =>
        housingOptSetBooleanAttr(block, "hidden", mode !== "zip"),
      );
    }
    // Same problem as the anchor mode above: restoring `checked` here does
    // not fire onchange, so the fields block would stay hidden.
    if (id === "housingOptMove2Enabled" && typeof raw === "boolean") {
      out = housingOptHydrateOne(out, "housingOptMove2Fields", (block) =>
        housingOptSetBooleanAttr(block, "hidden", !raw),
      );
      // Same problem again for the step-2 half of move 2 (§5.3): the mode
      // row is governed by this checkbox but rendered in the other step.
      out = housingOptHydrateOne(out, "housingOptMove2ModeFields", (block) =>
        housingOptSetBooleanAttr(block, "hidden", !raw),
      );
    }
  }
  if (stored && "__detailsOpen" in stored) {
    out = housingOptHydrateOne(out, HOUSING_OPT_PANEL_ID, (block) =>
      housingOptSetBooleanAttr(block, "open", !!stored.__detailsOpen),
    );
  }
  return out;
}

// Help (§9.5) -- Task 14 supplies the content.

export function showHousingOptFieldHelp(key) {
  const entry = HOUSING_OPT_FIELD_HELP[key] || HOUSING_OPT_FIELD_HELP._panel;
  if (!entry) return;
  ensureHelpPanelVisible();
  const panel = document.getElementById("helpPanel");
  // pageHelp() is defined in dashboard.js, which loads AFTER this module (see
  // the file banner above) -- it is only called here, lazily, at click time,
  // never at module-eval time, so its absence during page load never breaks
  // this module's own evaluation.
  if (panel) {
    panel.innerHTML = pageHelp(
      entry.title,
      entry.meaning,
      entry.connections,
      entry.options,
      entry.impact,
    );
  }
}

// Toggles

export function toggleHousingOptMove2Fields() {
  const el = document.getElementById("housingOptMove2Fields");
  const enabled = !!document.getElementById("housingOptMove2Enabled")?.checked;
  if (el) el.hidden = !enabled;
  // The "Move 2 -- mode" row lives on step 2 (§5.3) but is governed by the
  // same checkbox, which is on step 1.
  const modeEl = document.getElementById("housingOptMove2ModeFields");
  if (modeEl) modeEl.hidden = !enabled;
  if (!enabled) {
    // A disabled move 2 has no selection to carry into the request, and
    // leaving one behind would re-enable into a stale set screened under
    // filters the user may since have changed.
    housingOptSelectedZips[2] = [];
    housingOptScreenPayloads[2] = null;
    housingOptScreenFingerprints[2] = null;
    // Move 2 is being disabled -- concurrent mode (and anything it implies)
    // is moot, so reset it rather than silently posting a stale
    // concurrent=true with no move-2 window.
    const concurrentCb = document.getElementById("housingOptMove2Concurrent");
    if (concurrentCb) concurrentCb.checked = false;
    const narrowedNote = document.getElementById("housingOptMove2ConcurrentNarrowedNote");
    if (narrowedNote) narrowedNote.hidden = true;
    toggleHousingOptNoDualOwnershipAvailability();
  }
}

export function toggleHousingOptMove2ConcurrentAvailability() {
  const searchMode = String(
    document.getElementById("housingOptSearchMode")?.value || "full",
  );
  const concurrentCb = document.getElementById("housingOptMove2Concurrent");
  const note = document.getElementById("housingOptMove2ConcurrentNarrowedNote");
  const narrowed = searchMode === "narrowed";
  if (concurrentCb) {
    if (narrowed) concurrentCb.checked = false;
    concurrentCb.disabled = narrowed;
  }
  if (note) note.hidden = !narrowed;
  toggleHousingOptNoDualOwnershipAvailability();
}

// no_dual_ownership does not apply to concurrent mode: concurrent candidates
// always keep both homes, so the checkbox's value is ignored by the backend.
// Disable it and explain why whenever concurrent mode is active, without
// touching its checked state.
export function toggleHousingOptNoDualOwnershipAvailability() {
  const concurrent = !!document.getElementById("housingOptMove2Concurrent")?.checked;
  const noDualCb = document.getElementById("housingOptNoDualOwnership");
  const note = document.getElementById("housingOptNoDualOwnershipConcurrentNote");
  if (noDualCb) noDualCb.disabled = concurrent;
  if (note) note.hidden = !concurrent;
}

// Keeping the current home means there is no sale to schedule, so the sale
// window is disabled and dimmed rather than silently ignored (§9.2).
export function toggleHousingOptDispositionFields() {
  const keep = ["keep", "rent_out"].includes(
    String(document.getElementById("housingOptDisposition")?.value || "auto"));
  ["housingOptEarliestSale", "housingOptLatestSale"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.disabled = keep;
  });
  const note = document.getElementById("housingOptKeepNote");
  if (note) note.hidden = !keep;
}

// Panel markup (§9.2)

function housingOptMoveWhereRowHtml(n) {
  const p = `housingOptMove${n}`;
  return housingOptRow(
    `Move ${n} — where`,
    housingOptField(
      `${p}Anchors`,
      "Anchors (1-5)",
      renderHousingOptAnchorsHtml(n),
      "The search screens ZIPs around each anchor and unions the results before dedup.",
    ) +
      housingOptField(
        `${p}AreaType`,
        "Area type",
        housingOptSelect(`${p}AreaType`, HOUSING_OPT_AREA_TYPES, 'data-on-change="debouncedRefreshHousingOptValidation()"'),
        "Compared against the ZIP's density-derived area type. Any skips the filter.",
      ) +
      housingOptField(
        `${p}Radius`,
        "Within",
        housingOptSelect(`${p}Radius`, HOUSING_OPT_MOVE_RADII, 'data-on-change="debouncedRefreshHousingOptValidation()"'),
        "How far from each anchor a candidate ZIP may be.",
      ) +
      housingOptField(
        `${p}MinScore`,
        "Min score",
        `<input type="number" id="${p}MinScore" class="count" value="60" min="0" max="100">`,
        "Neighborhood stability score floor. Measures housing and economic stability, not crime or safety.",
      ) +
      housingOptField(
        `${p}MaxPopulation`,
        "Max population",
        `<input type="number" id="${p}MaxPopulation" class="money" min="0" placeholder="No cap">`,
        "Optional ceiling on the ZIP's population. There is no minimum -- a small town is never excluded for being small.",
      ),
  );
}

function housingOptMoveWhatRowHtml(n) {
  const p = `housingOptMove${n}`;
  return housingOptRow(
    `Move ${n} — what`,
    housingOptField(
      `${p}Bedrooms`,
      "Bedrooms",
      housingOptSelect(`${p}Bedrooms`, HOUSING_OPT_BEDROOMS),
      "Shapes the estimated price the target price range is tested against.",
    ) +
      housingOptField(
        `${p}Bathrooms`,
        "Bathrooms",
        housingOptSelect(`${p}Bathrooms`, HOUSING_OPT_BATHROOMS),
        "Shapes the estimated price the target price range is tested against.",
      ) +
      housingOptField(
        `${p}PropertyType`,
        "Property type",
        housingOptSelect(`${p}PropertyType`, HOUSING_OPT_PROPERTY_TYPES),
        "Shapes the estimated price the target price range is tested against.",
      ) +
      housingOptField(
        `${p}SqftBand`,
        "Square footage",
        housingOptSelect(`${p}SqftBand`, HOUSING_OPT_SQFT_BANDS),
        "Shapes the estimated price the target price range is tested against.",
      ) +
      housingOptField(
        `${p}LotSize`,
        "Lot size",
        housingOptSelect(`${p}LotSize`, HOUSING_OPT_LOT_SIZE_BANDS),
        "Adjusts the estimated price only. ZIPs are not screened on lot size -- the snapshot has no lot-area column.",
      ) +
      housingOptField(
        `${p}BuiltWithin`,
        "Built within",
        `<input type="number" id="${p}BuiltWithin" class="count" min="0" placeholder="N yrs">`,
        "Optional age ceiling, in years, on the dwelling used for the price estimate.",
      ) +
      housingOptField(
        `${p}PriceMax`,
        "Price max",
        `<input type="number" id="${p}PriceMax" class="money" min="0" placeholder="e.g. 700000" data-on-input="debouncedRefreshHousingOptValidation()">`,
        "The only dwelling input that filters the funnel: ZIPs whose estimated price falls outside the range are dropped.",
      ) +
      "",
  );
}

// The per-move selection table (§5.3), rendered into by
// previewHousingZipShortlist. Kept out of the "what" row above so the three
// rows read as one block of questions and the answer to them sits below,
// rather than the table appearing mid-question inside a field row.
// Two ordering notes for the three row builders above and below.
//
// RENDER order is where -> when -> what (§5.3): timing moves up next to
// location, because the window's midpoint prices the affordability filter,
// so step 1 cannot screen honestly without it. Both moves are rendered by
// writing the three calls out per move rather than through a wrapper, so
// each move's call sites stay individually greppable.
//
// DEFINITION order stays Where, What, When.
// tests/test_zip_screen_property_controls_functional.py reads this file as
// text and delimits the "what" row by the definition of the "when" one that
// follows it, so the definition order is an interface contract even though
// the render order is not. (This comment deliberately spells no builder's
// name next to the word `function`, so it cannot become that delimiter.)
function housingOptMoveSelectionHtml(n) {
  const p = `housingOptMove${n}`;
  return (
    `<div class="housing-opt-selection" data-on-click="showHousingOptFieldHelp('${p}SelectedZips')">` +
    `<div class="housing-opt-row-label">Move ${n} — candidate locations` +
    `<button type="button" class="field-info-i" aria-label="More info: candidate locations">i</button></div>` +
    `<div class="housing-opt-shortlist" id="${p}Shortlist"><p class="small" data-kind="state">Press <em>Find candidate locations</em> to screen ZIPs around this move's anchors.</p></div>` +
    "</div>"
  );
}

function housingOptMoveWhenRowHtml(n) {
  const p = `housingOptMove${n}`;
  return housingOptRow(
    `Move ${n} — when`,
    housingOptField(
      `${p}Earliest`,
      "Earliest year",
      `<input type="number" id="${p}Earliest" class="year" data-on-input="debouncedRefreshHousingOptValidation()">`,
      "The first year this move may be acquired -- the closing year for a purchase, the lease start year for a rental.",
    ) +
      housingOptField(
        `${p}Latest`,
        "Latest year",
        `<input type="number" id="${p}Latest" class="year" data-on-input="debouncedRefreshHousingOptValidation()">`,
        "The last year this move may be acquired. Must not be earlier than the earliest year.",
      ) +
      housingOptField(
        `${p}Action`,
        "Action",
        housingOptSelect(`${p}Action`, HOUSING_OPT_MOVE_ACTIONS, 'data-on-change="debouncedRefreshHousingOptValidation()"'),
        "Auto searches both buying and renting and lets the objective decide.",
      ),
  );
}

export function renderHousingOptimizePanelHtml() {
  // Loaded first so the per-move anchor *count* (which has no backing DOM
  // element -- see HOUSING_OPT_PERSIST_META_KEYS above) can be applied to
  // housingOptAnchorCounts before the anchor rows below are built from it.
  // Everything else in the stored payload is applied afterwards, as a
  // string-level hydration pass over the fully-built markup (see
  // housingOptHydratePanelHtml).
  const housingOptStored = loadHousingOptInputs();
  loadHousingOptTopCities(); // fills the City anchor selects once the list arrives (once per page load)
  const clampAnchorCount = (n) => {
    const v = Math.round(Number(n));
    if (!Number.isFinite(v)) return null;
    return Math.min(HOUSING_OPT_MAX_ANCHORS, Math.max(HOUSING_OPT_MIN_ANCHORS, v));
  };
  const storedMove1Anchors = clampAnchorCount(housingOptStored.__move1AnchorCount);
  if (storedMove1Anchors) housingOptAnchorCounts[1] = storedMove1Anchors;
  const storedMove2Anchors = clampAnchorCount(housingOptStored.__move2AnchorCount);
  if (storedMove2Anchors) housingOptAnchorCounts[2] = storedMove2Anchors;

  // The saved selection, restored before the markup is built so the step-1
  // gate and the step-2 chips are right on first paint. The screen payload
  // itself is NOT persisted (§9.6: nothing derived from a run is), so the
  // selection table renders empty until the user presses Find again -- the
  // ZIPs are remembered, the table they were picked from is not. Anything
  // that no longer screens is caught by api.py's stale-selection rejection.
  for (const n of [1, 2]) {
    const saved = housingOptStored[`__selectedZips${n}`];
    housingOptSelectedZips[n] = Array.isArray(saved)
      ? saved.map(String).slice(0, HOUSING_OPT_SELECTED_ZIPS_MAX)
      : [];
    housingOptScreenPayloads[n] = null;
    housingOptScreenFingerprints[n] = null;
  }
  // Always reopen on step 1. The stored index is kept for a caller that
  // wants it, but landing a returning user on step 2 would show them a
  // "Selected locations" summary for a selection they cannot see the table
  // for until they screen again.
  housingOptStepIndex = 1;

  const objectiveRow = housingOptRow(
    "Objective & constraints",
    housingOptField(
      "housingOptObjective",
      "Objective",
      housingOptSelect("housingOptObjective", [
        { value: "net_worth", label: "Ending net worth", selected: true },
        { value: "lifetime_cost", label: "Lifetime housing cost" },
        { value: "mc_success_rate", label: "Monte Carlo success rate" },
      ]),
      "What the ranking maximizes (or minimizes, for lifetime cost).",
    ) +
      housingOptField(
        "housingOptSearchMode",
        "Search mode",
        housingOptSelect(
          "housingOptSearchMode",
          [
            { value: "full", label: "Full grid (thorough, slower)", selected: true },
            {
              value: "narrowed",
              label: "Narrowed (faster, may miss the best candidate)",
            },
          ],
          'data-on-change="toggleHousingOptMove2ConcurrentAvailability(); debouncedRefreshHousingOptValidation()"',
        ),
        "Full evaluates the whole grid; narrowed runs coordinate descent per axis.",
      ) +
      housingOptField(
        "housingOptMove2Strategy",
        "Move-2 strategy",
        housingOptSelect("housingOptMove2Strategy", [
          { value: "anchored", label: "Anchored on move-1 winners", selected: true },
          { value: "cross_product", label: "Full cross-product" },
        ]),
        "Cross-product is thorough but can be rejected for large windows by the safety cap.",
      ) +
      housingOptField(
        "housingOptNoDualOwnership",
        "Never own two homes at once",
        `<input type="checkbox" id="housingOptNoDualOwnership" checked data-on-change="debouncedRefreshHousingOptValidation()"><span class="housing-opt-note small" id="housingOptNoDualOwnershipConcurrentNote" data-kind="state" hidden>Not applicable in concurrent mode -- both homes are always kept.</span>`,
        "Constrains ownership only. Renting a residence while still owning the previous home is always permitted.",
      ) +
      (housingOptChainAvailable()
        ? housingOptField(
          "housingOptChainScheduleSearch",
          "Then refine the timing",
          `<input type="checkbox" id="housingOptChainScheduleSearch">`,
          "Hands the top location to the When to move sweep (Housing Comparison) and shows its timing under the results.",
        )
        : ""),
  );

  const presenceRow = housingOptRow(
    "Family presence",
    housingOptField(
      "housingOptPresenceEnabled",
      "Enable",
      `<input type="checkbox" id="housingOptPresenceEnabled" data-on-change="debouncedRefreshHousingOptValidation()">`,
      "When on, a candidate is dropped if the household lives farther than the radius from the family ZIP in any year of the window.",
    ) +
      housingOptField(
        "housingOptPresenceZip",
        "Family ZIP",
        `<input type="text" id="housingOptPresenceZip" class="zip" maxlength="5" inputmode="numeric" placeholder="60521" data-on-input="debouncedRefreshHousingOptValidation()">`,
        "The 5-digit ZIP proximity is measured from.",
      ) +
      housingOptField(
        "housingOptPresenceRadius",
        "Within",
        housingOptSelect("housingOptPresenceRadius", HOUSING_OPT_PRESENCE_RADII, 'data-on-change="debouncedRefreshHousingOptValidation()"'),
        "How far from the family ZIP the household may live during the presence window.",
      ) +
      housingOptField(
        "housingOptPresenceFrom",
        "From year",
        `<input type="number" id="housingOptPresenceFrom" class="year" data-on-input="debouncedRefreshHousingOptValidation()">`,
        "First year of the presence window. Must not be later than the through year.",
      ) +
      housingOptField(
        "housingOptPresenceThrough",
        "Through year",
        `<input type="number" id="housingOptPresenceThrough" class="year" data-on-input="debouncedRefreshHousingOptValidation()">`,
        "Last year of the presence window.",
      ),
  );

  const rentOut = housingOptRentOutOn();
  const currentHomeRow = housingOptRow(
    "Current home",
    housingOptField(
      "housingOptDisposition",
      "Disposition",
      housingOptSelect(
        "housingOptDisposition",
        [
          { value: "auto", label: rentOut ? "Auto (search all)" : "Auto (search both)", selected: true },
          { value: "sell", label: "Sell" },
          { value: "keep", label: "Keep" },
        ].concat(rentOut ? [{ value: "rent_out", label: "Keep and rent out" }, { value: "rent_then_sell", label: "Rent out, then sell" }] : []),
        'data-on-change="toggleHousingOptDispositionFields(); debouncedRefreshHousingOptValidation()"',
      ),
      rentOut
        ? "Auto searches selling, keeping and (when a rent is known) renting out, and lets the objective decide."
        : "Auto searches selling and keeping and lets the objective decide.",
    ) +
      (rentOut
        ? housingOptField(
          "housingOptRentOutRent",
          "Monthly rent if rented out",
          `<input type="number" id="housingOptRentOutRent" class="money" min="0" placeholder="from Rental Properties" data-on-input="debouncedRefreshHousingOptValidation()">`,
          "Today's dollars. Blank uses your Rental Properties converted home's rent.",
        )
        : "") +
      housingOptField(
        "housingOptEarliestSale",
        "Earliest sale year",
        `<input type="number" id="housingOptEarliestSale" class="year" data-on-input="debouncedRefreshHousingOptValidation()">`,
        "First year the current home may be sold. Ignored when the disposition is Keep.",
      ) +
      housingOptField(
        "housingOptLatestSale",
        "Latest sale year",
        `<input type="number" id="housingOptLatestSale" class="year" data-on-input="debouncedRefreshHousingOptValidation()">`,
        "Last year the current home may be sold. Must not be earlier than the earliest sale year.",
      ) +
      `<div class="housing-opt-note small" id="housingOptKeepNote" hidden>${rentOut
        ? "Keep: its costs keep accruing and it earns no rent. Keep and rent out: rented from move 1's year; its costs become rental expenses."
        : "Keeping the current home means its costs keep accruing. Rental income from a kept home is not modelled -- see the help panel."}</div>`,
  );

  const purchaseAssumptionsRow = housingOptRow(
    "Purchase assumptions",
    housingOptField(
      "housingOptDownPaymentPct",
      "Down payment %",
      `<input type="number" id="housingOptDownPaymentPct" class="count" value="20" min="0" max="100" data-on-input="debouncedRefreshHousingOptValidation()">`,
      "Share of the purchase price paid up front. Applies to every move that ends up buying.",
    ) +
      housingOptField(
        "housingOptMortgageRatePct",
        "Mortgage rate %",
        `<input type="number" id="housingOptMortgageRatePct" class="count" value="6.85" min="0" max="100" step="0.01" data-on-input="debouncedRefreshHousingOptValidation()">`,
        "Fixed annual rate for every buy move. Clear this field to use each candidate's own location-based rate instead.",
      ),
  );

  // Step 1 (§5.3): the second move's own where/when/what block. "Move 2 --
  // mode" is NOT here -- concurrency and the anchored strategy's branching
  // factor are costing questions, not location ones, so they sit on step 2
  // with the rest of the search controls.
  const move2Row = housingOptRow(
    "Consider a second move",
    housingOptField(
      "housingOptMove2Enabled",
      "Consider a second move",
      `<input type="checkbox" id="housingOptMove2Enabled" data-on-change="toggleHousingOptMove2Fields(); debouncedRefreshHousingOptValidation()">`,
      "Adds a second acquisition with its own anchors, window and dwelling spec.",
    ) +
      `<div class="housing-opt-move2" id="housingOptMove2Fields" hidden>${housingOptMoveWhereRowHtml(2)}${housingOptMoveWhenRowHtml(2)}${housingOptMoveWhatRowHtml(2)}${housingOptMoveSelectionHtml(2)}</div>`,
  );

  const move2ModeRow = housingOptRow(
    "Move 2 — mode",
    housingOptField(
      "housingOptMove2Concurrent",
      "Concurrent with move 1",
      `<input type="checkbox" id="housingOptMove2Concurrent" data-on-change="toggleHousingOptMove2ConcurrentAvailability(); debouncedRefreshHousingOptValidation()"><span class="housing-opt-note small" id="housingOptMove2ConcurrentNarrowedNote" data-kind="warn" hidden>Concurrent mode is only available with Full grid search mode.</span>`,
      "Keeps the move-1 home and adds this as a second residence rather than replacing it.",
    ) +
      housingOptField(
        "housingOptMove2AnchorCount",
        "Anchor count",
        `<input type="number" id="housingOptMove2AnchorCount" class="count" value="5" min="1" max="10" data-on-input="debouncedRefreshHousingOptValidation()">`,
        "How many move-1 winners the anchored move-2 strategy branches from.",
      ),
  );

  // #329 P7, folded in here because the panel is opened once: name the two
  // housing engines and say what each one does and does not answer, so
  // "Where to live" and "When to move" stop reading as two spellings of the
  // same tool.

  const html = `<details class="housing-optimize-panel" data-help-section="spending_core.where_to_live" id="${HOUSING_OPT_PANEL_ID}" data-on-input="debouncedSaveHousingOptInputs()" data-on-change="debouncedSaveHousingOptInputs()" data-on-toggle="debouncedSaveHousingOptInputs()"><summary>Where to live — optimize next housing move<span class="housing-opt-step-indicator" id="housingOptStepIndicator">Step 1 of 2 — Where and when</span></summary><div class="housing-opt-body">
    <div class="housing-opt-head"><button class="btn small" type="button" id="housingOptPanelHelp" data-on-click="showHousingOptFieldHelp('_panel')">Help</button></div>
    ${housingOptValuationNoticeHtml()}
    <div class="housing-opt-step" id="housingOptStep1">
      <div class="housing-opt-step-title">Step 1 of 2 — Where and when could you go?</div>
      ${housingOptMoveWhereRowHtml(1)}${housingOptMoveWhenRowHtml(1)}${housingOptMoveWhatRowHtml(1)}${housingOptMoveSelectionHtml(1)}
      ${move2Row}
      <div class="housing-opt-step-actions">
        <button class="btn small" type="button" id="housingOptFind" data-on-click="findHousingOptCandidates()">Find candidate locations</button>
        <div class="housing-opt-validation" id="housingOptStep1Validation" hidden></div>
        <button class="btn primary" type="button" id="housingOptContinue" data-on-click="goToHousingOptStep(2)" disabled>Continue</button>
      </div>
    </div>
    <div class="housing-opt-step" id="housingOptStep2" hidden>
      <div class="housing-opt-step-title">Step 2 of 2 — What would it cost?</div>
      ${housingOptRow("Selected locations", '<div class="housing-opt-selected-summary" id="housingOptSelectedSummary"></div>')}
      ${objectiveRow}
      ${purchaseAssumptionsRow}
      ${presenceRow}
      ${currentHomeRow}
      <div id="housingOptMove2ModeFields" hidden>${move2ModeRow}</div>
      <div class="housing-opt-run"><button class="btn small" type="button" id="housingOptBack" data-on-click="goToHousingOptStep(1)">Back</button><div class="housing-opt-validation" id="housingOptValidation" hidden></div><button class="btn primary" type="button" id="housingOptRun" data-on-click="startHousingOptimization()">Run optimization</button></div>
    </div>
    <div id="${HOUSING_OPT_RESULTS_ID}"></div>
  </div></details>`;
  // Continue starts disabled in the markup above (nothing is selected on a
  // first visit). A restored selection has to re-enable it here rather than
  // waiting for an input event, or a returning user is stuck on step 1.
  // Computed from the stored payload, not the DOM: at this point the markup
  // is still a string and there is no element to read housingOptMove2Enabled
  // from.
  const move2Stored = housingOptStored.housingOptMove2Enabled === true;
  const restoredComplete = (move2Stored ? [1, 2] : [1]).every(
    (n) => (housingOptSelectedZips[n] || []).length >= HOUSING_OPT_SELECTED_ZIPS_MIN,
  );
  const gated = restoredComplete
    ? housingOptHydrateOne(html, "housingOptContinue", (block) =>
        housingOptSetBooleanAttr(block, "disabled", false),
      )
    : html;

  // Restore (§9.6) happens last, against the fully-built markup string above,
  // not against live DOM: this function only ever returns HTML for a caller
  // to assign into innerHTML, so there is no element tree to query yet. Only
  // inputs are restored -- the results div above is always emitted empty, so
  // a stale recommendation from a previous session can never be mistaken for
  // a fresh one.
  return housingOptHydratePanelHtml(gated, housingOptStored);
}

// Shortlist preview (§7.3)

// Reads one move's search spec off the DOM. Task 12 builds the full optimize
// request on top of this; the preview endpoint takes the same `search` object
// for either move, so it does not need to know which one it serves.
export function housingOptMoveSearchBody(moveIndex) {
  const p = `housingOptMove${moveIndex}`;
  const val = (id) => String(document.getElementById(id)?.value || "").trim();
  const num = (id) => {
    const raw = val(id);
    return raw === "" ? null : Number(raw);
  };
  const anchors = [];
  const n = housingOptAnchorCounts[moveIndex] || HOUSING_OPT_MIN_ANCHORS;
  for (let i = 0; i < n; i++) {
    const kind = String(document.getElementById(`${p}Anchor${i}`)?.value || "city");
    const zip = kind === "zip" ? val(`${p}AnchorZip${i}`) : val(`${p}AnchorCity${i}`);
    if (zip) anchors.push({ kind, anchor_zip: zip });
  }
  const dwelling = {
    bedrooms: num(`${p}Bedrooms`) ?? 3,
    bathrooms: num(`${p}Bathrooms`) ?? 2,
    property_type: val(`${p}PropertyType`) || "single_family",
    sqft_band: val(`${p}SqftBand`) || "1800_2500",
    lot_size_band: val(`${p}LotSize`) || "quarter_half",
    built_within_years: num(`${p}BuiltWithin`),
  };
  const priceMax = num(`${p}PriceMax`);
  if (priceMax !== null) {
    dwelling.target_purchase_price_range = [0, priceMax];
  }
  return {
    anchors,
    radius_miles: num(`${p}Radius`) ?? 25,
    min_quality_score: num(`${p}MinScore`) ?? 60,
    area_type: val(`${p}AreaType`) || "any",
    max_population: num(`${p}MaxPopulation`),
    // shortlist_size left the wire with the step-1 selection table (§5.4).
    // The count is the selection now, so a separate size could only
    // disagree with it.
    selected_zips: [...(housingOptSelectedZips[moveIndex] || [])],
    dwelling,
  };
}

// One move's acquisition window, as the screen endpoint wants it. The
// affordability filter prices against this window's midpoint (§5.5), which
// is why the timing row sits on step 1: screening against a window the user
// has not seen would invalidate their selection the moment they set the
// real years.
export function housingOptMoveAcquisitionWindow(moveIndex) {
  const p = `housingOptMove${moveIndex}`;
  const earliest = Number(document.getElementById(`${p}Earliest`)?.value || 0);
  const latest = Number(document.getElementById(`${p}Latest`)?.value || 0);
  if (!earliest || !latest) return null;
  return [earliest, latest];
}

// The reference year the budget filter priced against: the window midpoint.
// Mirrors src/housing/api.py's _budget_basis, floor division included.

// Which moves step 1 screens and step 2 costs.
function housingOptEnabledMoves() {
  return housingOptDomChecked("housingOptMove2Enabled") ? [1, 2] : [1];
}

// Screens one move and renders its selection table. Still named for the
// preview it grew out of -- the endpoint and the funnel it returns are
// unchanged; what changed is that its rows are now checkboxes the user
// picks from rather than a read-only shortlist.
export async function previewHousingZipShortlist(moveIndex, opts = {}) {
  const n = moveIndex || 1;
  const search = housingOptMoveSearchBody(n);
  if (search.anchors.length < HOUSING_OPT_MIN_ANCHORS) {
    showMessage(`Choose between 1 and 5 anchors for move ${n}.`, "error");
    return false;
  }
  const window = housingOptMoveAcquisitionWindow(n);
  // selected_zips is the answer this call produces, not an input to it --
  // sending the previous run's selection would make the memo fingerprint
  // change on every tick and re-screen for no reason.
  const { selected_zips: _ignored, ...screenSearch } = search;
  const body = window
    ? { search: screenSearch, acquisition_window: window }
    : { search: screenSearch };
  const fingerprint = JSON.stringify(body);
  // OQ-6's client-side memo: an unchanged filter set is a no-op rather than
  // an identical second request. Skipped when the caller forces a refresh.
  if (
    !opts.force &&
    housingOptScreenFingerprints[n] === fingerprint &&
    housingOptScreenPayloads[n]
  ) {
    return true;
  }
  const target = document.getElementById(`housingOptMove${n}Shortlist`);
  showHousingOptOverlay(
    "Screening ZIPs",
    "Searching housing data around the chosen anchors for candidate ZIPs.",
    "housingOptScreen",
  );
  try {
    const payload = await api("/api/housing/zip-screen", {
      method: "POST",
      body: JSON.stringify(body),
    });
    if (!payload || !payload.success) {
      if (target)
        target.innerHTML = `<p class="small warning">${esc((payload && payload.error) || "Screen failed.")}</p>`;
      return false;
    }
    housingOptScreenPayloads[n] = payload;
    housingOptScreenFingerprints[n] = fingerprint;
    // Pre-checked exactly as the per-anchor quota promoted them (§5.3), so
    // Continue with no interaction reproduces the old behaviour plus the
    // quota. A fresh screen replaces the previous selection outright: the
    // old ZIPs were chosen under different filters, and carrying them
    // forward is precisely the stale selection api.py would reject.
    housingOptSelectedZips[n] = (payload.zip_screen?.shortlist || []).map((z) => z.zip);
    renderHousingOptSelection(n);
    return true;
  } catch (e) {
    showFailure("Could not preview the shortlist.", "Check the anchors and budget, then try again.", e);
    if (target) target.innerHTML = "";
    return false;
  } finally {
    hideHousingOptOverlay();
  }
}

// Step 1's "Find candidate locations": one screen call per enabled move
// (§5.3). Two calls rather than one batched request, because batching would
// cost an endpoint shape change on a path that is not slow (OQ-6).
export async function findHousingOptCandidates() {
  for (const n of housingOptEnabledMoves()) {
    // Not forced: OQ-6's client-side memo is exactly what makes re-pressing
    // this button a no-op when nothing has changed, and this is the button
    // it exists for. previewHousingZipShortlist's own fingerprint check
    // decides whether a request is actually needed.
    //
    // Sequential, not Promise.all: both share the one progress overlay, and
    // a second move's failure should not race the first move's rendering.
    // eslint-disable-next-line no-await-in-loop
    await previewHousingZipShortlist(n);
  }
  refreshHousingOptValidation();
}

// Re-renders one move's selection table from the payload already in hand --
// used after a tick, so a checkbox never costs a round trip.
export function renderHousingOptSelection(moveIndex) {
  const n = moveIndex || 1;
  const target = document.getElementById(`housingOptMove${n}Shortlist`);
  const payload = housingOptScreenPayloads[n];
  if (!target) return;
  target.innerHTML = payload ? renderHousingZipShortlistHtml(payload, { moveIndex: n }) : "";
}

// A checkbox in the selection table. Coverage is re-checked but never
// blocks (§5.2/OQ-7): dropping an anchor's last ZIP after seeing its price
// is a legitimate, informed decision, and forcing the user back to delete
// the anchor before they may proceed is friction on a defensible choice.
export function toggleHousingOptZipSelection(moveIndex, zip) {
  const n = moveIndex || 1;
  const code = String(zip);
  const current = housingOptSelectedZips[n] || [];
  housingOptSelectedZips[n] = current.includes(code)
    ? current.filter((z) => z !== code)
    : [...current, code];
  renderHousingOptSelection(n);
  refreshHousingOptValidation();
  debouncedSaveHousingOptInputs();
}

// Results (§9.4)

// Human labels for the emptying-funnel field a relaxation hint names, so the
// suggestion reads as "the population cap" rather than the raw field name --
// and never defaults to "lowering the minimum score", which is only correct
// when `stage` really is `above_score` (design §9.4, Task 10's relaxation
// carries a `stage` naming the binding constraint precisely so this doesn't
// have to guess).
const HOUSING_ZIP_RELAX_FIELD_LABELS = {
  min_quality_score: "the minimum score",
  area_type: "the area type filter",
  max_population: "the population cap",
  target_purchase_price_range: "the target price range",
};

// Per-anchor coverage, above the table (§5.3):
// `Aurora, CO — 3 ZIPs · Hinsdale, IL — 1 ZIP · Madison, WI — none found`.
// Counted over the SELECTION, not the screen, so unticking a row updates it.
function housingOptCoverageLine(zs, selected) {
  const anchors = zs.anchors && zs.anchors.length ? zs.anchors : [zs.anchor].filter(Boolean);
  if (!anchors.length) return "";
  const chosen = new Set(selected || []);
  const rows = zs.all_passing || zs.shortlist || [];
  const parts = anchors.map((a) => {
    const n = rows.filter((z) => z.nearest_anchor_zip === a.zip && chosen.has(z.zip)).length;
    const where = a.city ? `${a.city}, ${a.state}` : a.zip;
    return `${where} — ${n === 0 ? "none selected" : `${n} ZIP${n === 1 ? "" : "s"}`}`;
  });
  return `<div class="small">${esc(parts.join(" · "))}</div>`;
}

// An anchor the user asked for that no surviving ZIP is near, and -- a
// separate thing -- an anchor whose last covering ZIP the user has just
// unticked. Both are warnings; neither blocks Continue (§5.2/OQ-7). The
// quota guarantees the DEFAULT selection covers every anchor, which is what
// the defect broke; past that the choice is the user's to make and to see.
function housingOptCoverageWarningHtml(zs, selected) {
  const out = [];
  const label = (zip) => {
    const a = (zs.anchors || []).find((x) => x.zip === zip);
    return a && a.city ? `${zip} (${a.city}, ${a.state})` : String(zip);
  };
  for (const zip of zs.unrepresented_anchors || []) {
    out.push(
      `No ZIP near ${label(zip)} survived the screen. The shortlist covers your ` +
        "other anchors only. Widen the radius, lower the minimum score, or drop this anchor.",
    );
  }
  const chosen = new Set(selected || []);
  const rows = zs.all_passing || zs.shortlist || [];
  const unrepresented = new Set(zs.unrepresented_anchors || []);
  for (const a of zs.anchors || []) {
    if (unrepresented.has(a.zip)) continue;
    const covered = rows.some((z) => z.nearest_anchor_zip === a.zip && chosen.has(z.zip));
    if (!covered) out.push(`Your selection no longer covers ${label(a.zip)}.`);
  }
  return out.map((m) => `<p class="small warning">${esc(m)}</p>`).join("");
}

// "Estimated price — as of 2041, midpoint of 2036–2046" (§5.3). Load-bearing,
// not decorative: the affordability filter prices at the window's MIDPOINT,
// which can exclude a ZIP that would be affordable at the earliest year.
// Naming the year is what keeps that exclusion visible instead of leaving it
// as a silent discard.
function housingOptPriceHeader(rows, window) {
  const row = (rows || []).find((z) => z.est_price_reference_year);
  const year = row ? row.est_price_reference_year : 0;
  const start = row ? row.est_price_basis_year : 0;
  if (!year || !start || year <= start) return "Est. price";
  const span = window ? `, midpoint of ${window[0]}–${window[1]}` : "";
  return `Est. price — as of ${year}${span}`;
}

// Move-year dollars primary, today's as secondary text (§6.4 site 5), the
// same convention the results table already uses. est_price_move_year is
// derived server-side because no rate travels on the wire (§5.5).
function housingOptZipPriceCellHtml(todayValue, moveYearValue) {
  const today = Math.round(todayValue);
  const moveYear = Math.round(moveYearValue || todayValue);
  if (moveYear === today) return `$${today.toLocaleString()}`;
  return `$${moveYear.toLocaleString()} <span class="small">($${today.toLocaleString()} today)</span>`;
}

// The selection table (§5.3). Notes on the two renderers below, kept out of
// their bodies because tests/test_zip_screen_shortlist_render_functional.py
// reads this file as text and asserts each column token appears within a
// fixed character window of the renderer's definition -- prose inside those
// bodies pushes the later columns out of the window:
//
//   * Rows come from all_passing (every ZIP that cleared the funnel) when a
//     moveIndex is given, so the user may tick ZIPs the quota did not
//     promote. The optimize response sends only the shortlist, and renders
//     read-only with no checkbox column.
//   * "From family" only earns a column when there is family data to show.
//     The plain zip-screen preview never annotates family_distance_miles --
//     only a full optimizer run with family_presence set does -- so an
//     explicit opts.familyPresence lets a caller force the column while the
//     data itself is the default signal.
//   * The "covers {anchor}" badge marks a row the per-anchor quota's
//     reserved pass promoted, so the user can see the quota working rather
//     than having to infer it.
export function renderHousingZipShortlistHtml(payload, opts = {}) {
  const zs = payload && payload.zip_screen;
  if (!zs) return "";
  const note = `<div class="section-note">${esc(housingZipFunnelText(zs.funnel))}</div>`;
  const disclosure = `<div class="small">${esc(zs.disclosure)}</div>`;
  const n = opts.moveIndex || 0;
  const source = (n && zs.all_passing) || zs.shortlist || [];
  const warn = n ? housingOptCoverageWarningHtml(zs, housingOptSelectedZips[n]) : "";
  if (!source.length) {
    const relax = zs.relaxation
      ? `<p class="small">${esc(housingZipRelaxationText(zs.relaxation))}</p>`
      : "";
    return note + warn + relax + disclosure;
  }
  const familyPresence =
    opts.familyPresence != null
      ? !!opts.familyPresence
      : source.some((z) => z.family_distance_miles != null);
  const chosen = new Set(n ? housingOptSelectedZips[n] || [] : []);
  const rows = source
    .map((z) => housingZipRowHtml(z, familyPresence, n, chosen.has(z.zip)))
    .join("");
  const familyHeader = familyPresence ? "<th>From family</th>" : "";
  const pick = n ? "<th>Search</th>" : "";
  const price = esc(housingOptPriceHeader(source, opts.window));
  const table = `<table class="lot-table scenario-diff-table housing-optimize-table"><thead><tr>${pick}<th>ZIP</th><th>Anchor</th><th>Distance</th><th>Area type</th><th>Population</th><th>Stability score</th><th>${price}</th>${familyHeader}</tr></thead><tbody>${rows}</tbody></table>`;
  return note + warn + housingOptCoverageLine(zs, n ? housingOptSelectedZips[n] : null) + table + disclosure;
}

function housingZipRowHtml(z, familyPresence, moveIndex, checked) {
  // Hoisted: these three carry the column tokens the text-reading test
  // asserts, and building them first keeps them inside its window.
  const score = `${z.nss} <span class="small">${esc(z.band)}</span>`;
  const price = housingOptZipPriceCellHtml(z.est_price, z.est_price_move_year);
  const distance = `${z.distance_miles} mi`;
  const cross = z.cross_state
    ? ` <span class="small warning" data-kind="warn">${esc(z.cross_state)} — different state tax treatment</span>`
    : "";
  const upi = z.upi_adjusted ? ' <span class="small">(university-adjusted)</span>' : "";
  const collapsed = (z.collapsed || []).length
    ? `<div class="small">+${z.collapsed.length} similar nearby: ${z.collapsed.map(esc).join(", ")}</div>`
    : "";
  const coverage =
    z.coverage_pct < 100 ? ` <span class="small">(${z.coverage_pct}% data coverage)</span>` : "";
  const areaType = z.area_type
    ? esc(z.area_type.charAt(0).toUpperCase() + z.area_type.slice(1))
    : "—";
  const population = z.population != null ? Number(z.population).toLocaleString() : "—";
  const familyCell = familyPresence
    ? `<td>${z.family_distance_miles != null ? `${z.family_distance_miles} mi` : "—"}</td>`
    : "";
  const pickCell = moveIndex
    ? `<td><input type="checkbox" id="housingOptMove${moveIndex}Pick${esc(z.zip)}"${checked ? " checked" : ""} data-on-change="toggleHousingOptZipSelection(${moveIndex}, '${esc(z.zip)}')" aria-label="Search ${esc(z.zip)}"></td>`
    : "";
  const badge = z.quota_reserved
    ? ` <span class="small">covers ${esc(z.nearest_anchor_zip)}</span>`
    : "";
  return `<tr>${pickCell}<td>${esc(z.zip)} — ${esc(z.city)}, ${esc(z.state)}${cross}${collapsed}</td>
    <td>${esc(z.nearest_anchor_zip || "—")}${badge}</td>
    <td>${distance}</td>
    <td>${areaType}</td>
    <td>${population}</td>
    <td>${score}${upi}${coverage}</td>
    <td>${price}</td>${familyCell}</tr>`;
}


// Ten stages (design §9.4/§7.2, §5.2): in_radius -> with_data ->
// above_score -> matching_area_type -> under_population_cap -> affordable ->
// distinct -> near_family -> per_anchor_quota -> promoted. `distinct`
// replaced the old `after_dedup` name when the multi-anchor union and the
// near-family stage were added.
//
// per_anchor_quota is phrased as "N reserved for your anchors" rather than
// as a survivor count, because it is one: the stage reorders promotion
// rather than filtering, so what it reports is how many shortlist slots the
// reserved pass claimed. Rendering it as "-> N ->" in the chain would read
// as a drop to N candidates, which is not what happened. Omitted entirely
// on a single-anchor screen, whose funnel has no such stage.
function housingZipFunnelText(f) {
  if (!f) return "";
  const quota =
    f.per_anchor_quota != null
      ? ` (${f.per_anchor_quota} reserved to cover your anchors)`
      : "";
  return (
    `${f.in_radius} ZIPs in range → ${f.with_data} with data → ` +
    `${f.above_score} above the score floor → ${f.matching_area_type} matching area type → ` +
    `${f.under_population_cap} under the population cap → ${f.affordable} affordable → ` +
    `${f.distinct} distinct → ${f.near_family} near family → ${f.promoted} sent to the optimizer${quota}`
  );
}

// `r.stage` names the binding constraint precisely (Task 10); using it rather
// than always saying "lowering the minimum score" matters because the
// population cap or the area-type filter can just as easily be what emptied
// the funnel.
function housingZipRelaxationText(r) {
  if (!r) return "";
  const label = HOUSING_ZIP_RELAX_FIELD_LABELS[r.field] || r.field;
  const stageNote = r.stage ? `The "${r.stage.replace(/_/g, " ")}" stage emptied the funnel. ` : "";
  return `${stageNote}Relaxing ${label} to ${r.suggested} would return ${r.would_return}.`;
}

// Human labels for the `rejections` tally (design §9.4/Task 10's known gap).
const HOUSING_OPT_REJECTION_LABELS = {
  dual_ownership: "dual ownership",
  family_presence: "family presence",
  move_order: "move order",
  housing_gap: "leaving a housing gap year",
};

// A zero count is omitted rather than rendered: `rejections['move_order']` is
// only measured in `search_mode='full'` -- in narrowed mode the generators
// drop out-of-order move-2 points inside their own loops before the tally
// ever sees them, so it reads 0 there even though the rule was never
// actually checked. Displaying "0 rejected for move order" would assert
// something the optimizer did not measure (design §8, "Known gap (Task 9,
// 2026-09-16)").
function housingOptRejectionParts(rejections) {
  const parts = [];
  for (const key of Object.keys(rejections || {})) {
    const n = rejections[key];
    if (!n) continue;
    parts.push(`${n} rejected for ${HOUSING_OPT_REJECTION_LABELS[key] || key}`);
  }
  return parts;
}

// The zip screen's own relaxation hint (if any) names the binding constraint
// that emptied ITS funnel, which is a different diagnosis than the
// optimizer-level rejections tally: a move's shortlist can be non-empty while
// the optimizer still rejects every combination it produces (e.g. every
// candidate would require dual ownership).
function housingOptEmptyFunnelParts(zipScreens) {
  const parts = [];
  for (const key of ["move1", "move2"]) {
    const zs = zipScreens && zipScreens[key];
    if (zs && zs.relaxation) {
      const label = key === "move1" ? "Move 1" : "Move 2";
      parts.push(`${label}: ${housingZipRelaxationText(zs.relaxation)}`);
    }
  }
  return parts;
}

function renderHousingOptimizeEmptyHtml(payload) {
  const rejectionParts = housingOptRejectionParts(payload.rejections);
  const funnelParts = housingOptEmptyFunnelParts(payload.zip_screens);
  if (!rejectionParts.length && !funnelParts.length) {
    return '<p class="small" data-kind="state">No candidates satisfied the search windows and constraints.</p>';
  }
  const rejectionHtml = rejectionParts.length
    ? `<p class="small">${esc(rejectionParts.join("; ") + ".")}</p>`
    : "";
  const funnelHtml = funnelParts.length
    ? `<p class="small" data-kind="state">${funnelParts.map((p) => esc(p)).join("</p><p class=\"small\" data-kind=\"state\">")}</p>`
    : "";
  return `<div class="housing-opt-empty">${rejectionHtml}${funnelHtml}</div>`;
}

function housingOptCurrentHomeHtml(originalHome) {
  if (!originalHome) return "—"; if (originalHome.disposition === "keep") return "Keep";
  if (originalHome.disposition === "rent_out") return "Keep and rent out";
  if (originalHome.disposition === "rent_then_sell") return `Rent out, sell ${originalHome.sale_year}`;
  return originalHome.sale_year != null ? `Sell ${originalHome.sale_year}` : "Sell";
}

function housingOptActionLabel(action) {
  if (!action) return "";
  return action.charAt(0).toUpperCase() + action.slice(1);
}

// 3 stacked lines (year/action, location/distance, cost) instead of one long
// `·`-joined string, so a move cell doesn't force horizontal scrolling.
// Family distance is dropped: it duplicated the search criteria shown
// elsewhere and was the single biggest source of the cell's width.
// Every move-cost figure is now priced as of the move's own year (design
// 2026-09-19 §6.4/§6.6), not today's dollars -- the secondary "(today)"
// parenthetical is the today's-dollars equivalent, so a household can see
// both without a second lookup. Omitted when it would round to the same
// figure as the primary one (a current-year move: years_out = 0).
function housingOptTodayParenthetical(moveYearValue, todayValue) {
  if (todayValue == null) return "";
  const rounded = Math.round(todayValue);
  if (moveYearValue != null && Math.round(moveYearValue) === rounded) return "";
  return ` ($${rounded.toLocaleString()} today)`;
}

function housingOptMoveCellHtml(move) {
  if (!move) return "—";
  const loc = move.location || {};
  const financing = move.financing || {};
  const distance = loc.distance_miles != null ? `${Number(loc.distance_miles).toFixed(1)} mi` : "—";
  let money;
  if (move.action === "rent") {
    money =
      financing.monthly_rent != null
        ? `$${Math.round(financing.monthly_rent).toLocaleString()}/mo rent` +
          housingOptTodayParenthetical(financing.monthly_rent, financing.monthly_rent_today)
        : "—";
  } else {
    const price =
      financing.purchase_price != null
        ? `$${Math.round(financing.purchase_price).toLocaleString()} purchase` +
          housingOptTodayParenthetical(financing.purchase_price, financing.purchase_price_today)
        : "—";
    const pi =
      financing.monthly_pi_payment != null
        ? `$${Math.round(financing.monthly_pi_payment).toLocaleString()}/mo P&I`
        : "—";
    money = `${price} · ${pi}`;
  }
  const line1 = esc(`${move.acquisition_year} · ${housingOptActionLabel(move.action)}`);
  const line2 = esc(`${loc.zip_code || ""} ${loc.city || ""}, ${loc.state || ""} · ${distance}`);
  const line3 = esc(money);
  return `<span class="housing-opt-move-cell">${line1}<br>${line2}<br>${line3}</span>`;
}

const HOUSING_OPT_OBJECTIVE_FORMATTERS = {
  net_worth: (v) => (v != null ? `$${Math.round(v).toLocaleString()}` : "—"),
  lifetime_cost: (v) => (v != null ? `$${Math.round(v).toLocaleString()}` : "—"),
  mc_success_rate: (v) => (v != null ? `${Math.round(v * 100)}%` : "—"),
};

// true when a HIGHER objective_value is better (false for lifetime_cost) --
// decides which side of zero counts as "good" for the coloring below.
const HOUSING_OPT_OBJECTIVE_HIGHER_IS_BETTER = {
  net_worth: true,
  lifetime_cost: false,
  mc_success_rate: true,
};

// Every row -- including rank 1 -- shows its impact relative to the
// do-nothing baseline (no sale, no move), colored with the app's
// positive/negative-money convention. Without a baseline (older cached
// payload, or a run that could not produce one) the raw objective value is
// shown instead, since there is nothing to take a delta against.
function housingOptResultObjectiveHtml(c, objective, baselineValue) {
  const fmt = HOUSING_OPT_OBJECTIVE_FORMATTERS[objective] || ((v) => (v != null ? String(v) : "—"));
  if (baselineValue == null || c.objective_value == null) {
    return esc(fmt(c.objective_value));
  }
  const higherIsBetter = HOUSING_OPT_OBJECTIVE_HIGHER_IS_BETTER[objective] !== false;
  const delta = c.objective_value - baselineValue;
  const good = higherIsBetter ? delta >= 0 : delta <= 0;
  const cls = good ? "positive-money" : "negative-money";
  let text;
  if (objective === "mc_success_rate") {
    const pts = Math.round(delta * 100);
    text = `${pts > 0 ? "+" : ""}${pts} pts`;
  } else {
    const rounded = Math.round(delta);
    text = `${rounded > 0 ? "+" : rounded < 0 ? "-" : ""}$${Math.abs(rounded).toLocaleString()}`;
  }
  return `<span class="${cls}">${esc(text)}</span>`;
}

// One row per candidate: a compact rank badge (a star, not "Recommended"
// text, so the column stays narrow), current-home disposition, both move
// cells, the objective's impact vs. staying put, and notes. MC success is
// dropped: with only 3-5 candidates simulated it reads as a near-binary
// 100%/0%, not a meaningful probability.
function housingOptResultRowHtml(c, objective, baselineValue) {
  const shade = c.rank % 2 ? "housing-opt-result-odd" : "housing-opt-result-even";
  const topClass = c.rank === 1 ? " housing-opt-result-top" : "";
  const rankCell = c.rank === 1
    ? `<span class="housing-opt-rank housing-opt-rank-top" title="Recommended">&#9733; 1</span>`
    : `<span class="housing-opt-rank">${esc(String(c.rank))}</span>`;
  const moves = c.moves || [];
  let notes = (c.notes || []).length ? esc(c.notes.join("; ")) : "—";
  // WP12.8: a rent-out row links to Rental Properties' Convert my home dialog, pre-filled.
  const orig = c.original_home || {};
  if (orig.disposition === "rent_out" || orig.disposition === "rent_then_sell") {
    notes += ` <button class="btn btn-sm" type="button" data-on-click="rpConvertFromHousing(${Number(orig.conversion_year) || 0}, ${Number(orig.monthly_rent) || 0})">Convert my home</button>`;
  }
  return `<tr class="housing-opt-result ${shade}${topClass}">
    <td>${rankCell}</td>
    <td>${esc(housingOptCurrentHomeHtml(c.original_home))}</td>
    <td>${housingOptMoveCellHtml(moves[0])}</td>
    <td>${housingOptMoveCellHtml(moves[1])}</td>
    <td>${housingOptResultObjectiveHtml(c, objective, baselineValue)}</td>
    <td>${notes}</td>
  </tr>`;
}

// #329 P6 / §4.3 (W10c): Housing is the design's STRUCTURAL ADOPTION case --
// the only optimizer whose patch is not a set of edits to rows that obviously
// exist. A winning candidate spans the sale year, then per move a step type,
// start year, state and price/rent, across two sections. §4.3's resolution:
// emit row_index items for the Housing rows that DO exist and advisory items
// for the rest, which route to their own page instead of pretending to write.
//
// Deliberately NOT in the patch: insurance_annual / utilities_annual /
// maintenance_annual. editValue()'s existing housing hook
// (reestimateHousingCostsOnValueChange) already re-scales those siblings when
// purchase_price or monthly_rent changes, which is exactly the desired
// behavior -- writing them here too would fight it and double-apply the same
// ratio. The one honest caveat, recorded in the strip's own copy: because
// that re-scaling is a ratio, undoing a price change restores the price
// exactly but returns the estimated costs to within rounding, not bit-for-bit.
export const HOUSING_OPTIMIZER_ID = "housing_trajectory_comparison";

// The last successful /api/housing/optimize payload. The results table is
// written straight into innerHTML, so nothing retained it before -- and the
// patch has to be rebuilt at click time from the result the user is looking
// at, not from the DOM it was rendered into.
let housingOptLastPayload = null;

export function housingOptimizerResult() {
  return housingOptLastPayload;
}

export function housingOptResultReset() {
  housingOptLastPayload = null;
}

// The candidate a bare "apply" means: the one the table stars as rank 1.
// Applying an arbitrary row would need a per-row affordance and a per-row
// applied state; this commit covers the recommendation, which is what the
// star already claims is the answer.
export function housingOptRecommendedCandidate(payload) {
  const p = payload || housingOptLastPayload;
  const candidates = (p && p.candidates) || [];
  if (!candidates.length) return null;
  return candidates.find((c) => c.rank === 1) || candidates[0];
}

function housingPatchItem(row, value, label, rationale) {
  if (!row) return null;
  // Through storageValueForInput, so afterRaw is byte-for-byte what
  // editValue() will store. Comparing a bare 400000 against a stored
  // "$400,000" would report "not applied" for a plan that is.
  const afterRaw = storageValueForInput(row, value);
  const beforeRaw = String(valOf(row) || "");
  return {
    source: "optimizer",
    sourceStep: "strategy_optimize",
    sourceTitle: stepTitleById("strategy_optimize"),
    section: String(row.section || ""),
    subsection: String(row.subsection || ""),
    field: String(row.label || ""),
    label: label,
    before: displayValueForInput(row, beforeRaw) || "(blank)",
    beforeRaw: beforeRaw,
    after: displayValueForInput(row, afterRaw) || String(afterRaw),
    afterRaw: afterRaw,
    row_index: row.row_index,
    rationale: rationale,
  };
}

function housingAdvisoryItem(label, value, rationale) {
  // No row_index: §4.2's advisory shape. It is shown and routed, never
  // written, and it takes no part in the applied-state comparison.
  return {
    source: "optimizer",
    sourceStep: "strategy_optimize",
    sourceTitle: stepTitleById("strategy_optimize"),
    section: "Housing",
    subsection: "",
    field: label,
    label: label,
    before: "",
    after: String(value),
    rationale: rationale,
  };
}

function housingRow(section, subsection, label) {
  return findEditableRow(section, subsection, label);
}

export function housingOptimizerPatch(payload, candidate) {
  const cand = candidate || housingOptRecommendedCandidate(payload);
  if (!cand) return [];
  const out = [];
  const push = (x) => {
    if (x) out.push(x);
  };

  // 1. The sale of the current home. "keep" is written as year 0, which is
  //    how this row already spells "no planned sale".
  const orig = cand.original_home || {};
  const saleRow = housingRow("Other Assets", "Home", "home_sale_year");
  if (saleRow) {
    const disp = String(orig.disposition || "").toLowerCase();
    const keeping = disp === "keep" || disp === "rent_out";
    const saleYear = keeping ? 0 : orig.sale_year;
    if (keeping || saleYear != null)
      push(
        housingPatchItem(
          saleRow,
          saleYear,
          "Current home sale year",
          keeping
            ? `This option keeps the current home${disp === "rent_out" ? " and rents it out (add the rental with Convert my home)" : ""}, which this row spells as year 0.`
            : `This option sells the current home in ${saleYear}.`,
        ),
      );
  }

  // 2. Each move, onto the Housing next_step_N rows.
  (cand.moves || []).forEach(function (move, i) {
    const sub = `next_step_${i + 1}`;
    const n = i + 1;
    const loc = move.location || {};
    const fin = move.financing || {};
    const isRent = String(move.action || "").toLowerCase() === "rent";
    push(
      housingPatchItem(
        housingRow("Housing", sub, "type"),
        isRent ? "rent" : "purchase",
        `Move ${n} type`,
        `This option ${isRent ? "rents" : "buys"} on move ${n}.`,
      ),
    );
    push(
      housingPatchItem(
        housingRow("Housing", sub, "start_year"),
        move.acquisition_year,
        `Move ${n} start year`,
        `This option starts move ${n} in ${move.acquisition_year}.`,
      ),
    );
    if (loc.state)
      push(
        housingPatchItem(
          housingRow("Housing", sub, "state"),
          loc.state,
          `Move ${n} state`,
          `The winning location for move ${n} is in ${loc.state}.`,
        ),
      );
    if (isRent) {
      if (fin.monthly_rent != null)
        push(
          housingPatchItem(
            housingRow("Housing", sub, "monthly_rent"),
            fin.monthly_rent,
            `Move ${n} monthly rent`,
            "Estimated utilities and insurance re-scale with this automatically.",
          ),
        );
    } else {
      if (fin.purchase_price != null)
        push(
          housingPatchItem(
            housingRow("Housing", sub, "purchase_price"),
            fin.purchase_price,
            `Move ${n} purchase price`,
            "Estimated utilities, maintenance and insurance re-scale with this automatically.",
          ),
        );
      // The down payment and mortgage rate are NOT patched, because the
      // result does not carry them: src/housing/results.py's _format_move
      // emits only purchase_price and monthly_pi_payment for a buy, and the
      // search's own down_payment_pct/mortgage_rate_pct are request inputs it
      // never echoes back. The plan's next_step_N down_payment and
      // mortgage_rate_pct rows are what the engine computes P&I from, so
      // applying a price without them means the plan's P&I can differ from
      // the one the optimizer scored. That is worth saying, and the advisory
      // item says it with the actual figure rather than leaving the user to
      // notice.
      if (fin.monthly_pi_payment != null)
        push(
          housingAdvisoryItem(
            `Move ${n} financing`,
            `$${Math.round(fin.monthly_pi_payment).toLocaleString()}/mo P&I assumed`,
            "The search scored this price under its own down payment and mortgage rate, which it does not report back. Check the Down Payment and Mortgage Rate in Optimize > Next Housing Move so the plan computes the same payment.",
          ),
        );
    }
    // The ZIP and city the search actually chose have no field on the
    // Next Housing Move inputs -- keyed by state, city_type and population_size.
    // They are the part of the answer this patch genuinely cannot write, so
    // they are carried as advisory rather than silently dropped: the state
    // row alone does not tell you WHICH town the optimizer picked.
    if (loc.zip_code || loc.city)
      push(
        housingAdvisoryItem(
          `Move ${n} location`,
          [loc.zip_code, loc.city, loc.state].filter(Boolean).join(" · "),
          "Housing inputs are keyed by state and area type, not ZIP — set the area type and population in Optimize > Next Housing Move to match this town.",
        ),
      );
  });
  return out;
}

export function renderHousingOptimizerApplyStrip(payload) {
  const apply = window.OptimizerApply;
  if (!apply) return "";
  const p = payload || housingOptLastPayload;
  if (!p) return "";
  // The strip must never offer to apply a result other than the one on
  // screen. Binding the retained payload to whatever is being rendered makes
  // that true by construction rather than by call-order luck: the patch is
  // rebuilt at click time from housingOptLastPayload, so if a re-render ever
  // drew a different payload than the one last run, the button would have
  // written the stale one.
  housingOptLastPayload = p;
  apply.registerOptimizer({
    id: HOUSING_OPTIMIZER_ID,
    title: "Housing trajectory search",
    buildPatch: () => housingOptimizerPatch(housingOptLastPayload),
    // The Housing patch writes currency and percent rows, whose stored text
    // ("$539,400") is not the form editValue() normalizes to ("539400") --
    // so both sides of the comparison go through that same normalizer.
    liveValueOf: apply.liveStorageValueForRowIndex,
    actions: [
      { intent: "apply", label: "Apply the recommended option", primary: true },
    ],
  });
  const patch = housingOptimizerPatch(p);
  if (!patch.length) return "";
  let html = apply.renderApplyStrip(HOUSING_OPTIMIZER_ID);
  if (!html) return "";
  return `<div data-help-section="spending_core.where_to_live_apply">${html}</div>`;
}

// The chained "When to move" result (design 2026-12-17 section 3.3). Absent
// unless the run asked for it, so a run without the chain renders as before.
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

export function renderHousingOptimizeResultsHtml(payload) {
  if (!payload) return "";
  const candidates = payload.candidates || [];
  if (!candidates.length) {
    return renderHousingOptimizeEmptyHtml(payload);
  }
  const baselineValue = payload.baseline_objective_value;
  const rows = candidates
    .map((c) => housingOptResultRowHtml(c, payload.objective, baselineValue))
    .join("");
  return (
    '<table class="lot-table scenario-diff-table housing-optimize-table"><thead><tr>' +
    "<th>Rank</th><th>Current home</th><th>Move 1</th><th>Move 2</th>" +
    "<th>Objective (impact vs. staying put)</th><th>Notes</th>" +
    `</tr></thead><tbody>${rows}</tbody></table>` +
    renderHousingOptScheduleSearchHtml(payload.schedule_search) +
    // §4.4: Housing's panel is not analysisFrame()-wrapped (deliberately -- it
    // is a self-contained search), so the same action strip is appended to its
    // own results table instead.
    renderHousingOptimizerApplyStrip(payload)
  );
}

// Request building (§7.1) and inline validation (§8)
//
// validateHousingOptForm() fires the same rules as src/housing/api.py's
// validate_request, in the same order, with character-identical messages
// (Task 12). The two copies are kept in sync by hand -- there is no shared
// source a browser script can import from a Python module -- but this is the
// fast/local check only; validate_request is the one that is trusted.

function housingOptDomVal(id) {
  return String(document.getElementById(id)?.value || "").trim();
}

function housingOptDomNum(id) {
  const raw = housingOptDomVal(id);
  return raw === "" ? 0 : Number(raw);
}

function housingOptDomChecked(id) {
  return !!document.getElementById(id)?.checked;
}

// Python's repr() of a str wraps it in single quotes -- validate_request's
// "Unknown X" messages are built with `{val!r}`, so this mirrors that exactly
// rather than JS's own (double-quoted) String() formatting.
function housingOptRepr(v) {
  return `'${v}'`;
}

// Builds the §7.1 v2 request body straight off the DOM. Never emits a
// `locations` key -- every candidate location comes from a per-move
// ZIP-radius screen (housingOptMoveSearchBody), not a hand-picked list.
export function buildHousingOptRequest() {
  const objective = housingOptDomVal("housingOptObjective") || "net_worth";
  const search_mode = housingOptDomVal("housingOptSearchMode") || "full";
  const move2_strategy = housingOptDomVal("housingOptMove2Strategy") || "anchored";
  const no_dual_ownership = housingOptDomChecked("housingOptNoDualOwnership");

  const disposition = (housingOptDomVal("housingOptDisposition") || "auto").toLowerCase();
  const original_home = { disposition };
  if (disposition !== "keep" && disposition !== "rent_out") {
    original_home.earliest_sale_year = housingOptDomNum("housingOptEarliestSale");
    original_home.latest_sale_year = housingOptDomNum("housingOptLatestSale");
  }
  // WP12.8: the typed rent (today's dollars) for Keep and rent out; only while the feature is on.
  const rent = housingOptRentOutOn() ? housingOptDomVal("housingOptRentOutRent") : "";
  if (rent !== "") original_home.monthly_rent = Number(rent);

  const move1 = {
    earliest_acquisition_year: housingOptDomNum("housingOptMove1Earliest"),
    latest_acquisition_year: housingOptDomNum("housingOptMove1Latest"),
    action: housingOptDomVal("housingOptMove1Action") || "auto",
    search: housingOptMoveSearchBody(1),
  };

  const downPaymentRaw = housingOptDomVal("housingOptDownPaymentPct");
  const down_payment_pct = (downPaymentRaw === "" ? 20 : Number(downPaymentRaw)) / 100;
  const mortgageRaw = housingOptDomVal("housingOptMortgageRatePct");
  const mortgage_rate_pct = mortgageRaw === "" ? null : Number(mortgageRaw) / 100;

  const body = {
    objective,
    search_mode,
    move2_strategy,
    no_dual_ownership,
    original_home,
    move1,
    down_payment_pct,
    mortgage_rate_pct,
  };

  // Only sent when on, so a request without the chain is byte-for-byte the
  // one this panel always sent.
  if (housingOptChainAvailable() && housingOptDomChecked("housingOptChainScheduleSearch"))
    body.chain_schedule_search = true;

  if (housingOptDomChecked("housingOptMove2Enabled")) {
    body.move2 = {
      earliest_acquisition_year: housingOptDomNum("housingOptMove2Earliest"),
      latest_acquisition_year: housingOptDomNum("housingOptMove2Latest"),
      action: housingOptDomVal("housingOptMove2Action") || "auto",
      concurrent: housingOptDomChecked("housingOptMove2Concurrent"),
      anchor_count: housingOptDomNum("housingOptMove2AnchorCount") || 5,
      search: housingOptMoveSearchBody(2),
    };
  }

  if (housingOptDomChecked("housingOptPresenceEnabled")) {
    body.family_presence = {
      zip: housingOptDomVal("housingOptPresenceZip"),
      radius_miles: housingOptDomNum("housingOptPresenceRadius"),
      from_year: housingOptDomNum("housingOptPresenceFrom"),
      through_year: housingOptDomNum("housingOptPresenceThrough"),
    };
  }

  return body;
}

// Mirrors src/housing/api.py's validate_request rule-for-rule and in the same
// order (the `locations` check is omitted: the panel has no control that
// could ever produce that key). Returns `{step, message}` for the first
// violated rule, or null when the form is valid.
//
// Validation splits across the two steps but the GATE does not (§5.3).
// `step` says only where the message belongs -- next to the field the user
// would change -- and the rules are still evaluated in one fixed order, so
// this copy and the server's never disagree about which rule fired first.
// The Run button on step 2 is disabled while ANY rule on EITHER step fails,
// so the split cannot be used to smuggle an invalid request through.
function housingOptFirstViolation() {
  const objective = housingOptDomVal("housingOptObjective") || "net_worth";
  if (!HOUSING_OPT_OBJECTIVES.includes(objective)) {
    return { step: 2, message: `Unknown objective: ${housingOptRepr(objective)}.` };
  }

  const search_mode = housingOptDomVal("housingOptSearchMode") || "full";
  if (!HOUSING_OPT_SEARCH_MODES.includes(search_mode)) {
    return { step: 2, message: `Unknown search_mode: ${housingOptRepr(search_mode)}.` };
  }

  const move2_strategy = housingOptDomVal("housingOptMove2Strategy") || "anchored";
  if (!HOUSING_OPT_MOVE2_STRATEGIES.includes(move2_strategy)) {
    return { step: 2, message: `Unknown move2_strategy: ${housingOptRepr(move2_strategy)}.` };
  }

  const disposition = (housingOptDomVal("housingOptDisposition") || "auto").toLowerCase();
  if (!HOUSING_OPT_DISPOSITIONS.includes(disposition) || (["rent_out", "rent_then_sell"].includes(disposition) && !housingOptRentOutOn())) {
    return { step: 2, message: `Unknown disposition: ${housingOptRepr(disposition)}.` };
  }
  const rentRaw = housingOptRentOutOn() ? housingOptDomVal("housingOptRentOutRent") : "";
  if (rentRaw !== "" && !(Number.isFinite(Number(rentRaw)) && Number(rentRaw) > 0)) {
    return { step: 2, message: "Monthly rent for keep-and-rent-out must be a number more than 0." };
  }

  const sells = disposition === "sell" || disposition === "auto";
  const earliestSale = housingOptDomNum("housingOptEarliestSale");
  const latestSale = housingOptDomNum("housingOptLatestSale");
  if (sells && earliestSale > latestSale) {
    return { step: 2, message: "Earliest sale year must not be after the latest sale year." };
  }

  const e1 = housingOptDomNum("housingOptMove1Earliest");
  const l1 = housingOptDomNum("housingOptMove1Latest");
  if (e1 > l1) {
    return { step: 1, message: "Earliest move-1 year must not be after the latest." };
  }

  const move1Action = housingOptDomVal("housingOptMove1Action") || "auto";
  const move2Enabled = housingOptDomChecked("housingOptMove2Enabled");
  if (move2Enabled) {
    const e2 = housingOptDomNum("housingOptMove2Earliest");
    const l2 = housingOptDomNum("housingOptMove2Latest");
    const concurrent = housingOptDomChecked("housingOptMove2Concurrent");
    if (e2 > l2) {
      return { step: 1, message: "Earliest move-2 year must not be after the latest." };
    }
    if (!concurrent && l2 <= e1) {
      return { step: 1, message: `Move 2 must be able to happen after move 1. Raise the move-2 latest year above ${e1}.` };
    }
    if (concurrent && search_mode !== "full") {
      return { step: 2, message: "Concurrent mode is only available with Full grid search mode." };
    }
  }

  const noDual = housingOptDomChecked("housingOptNoDualOwnership");
  const actions = [move1Action];
  if (move2Enabled) actions.push(housingOptDomVal("housingOptMove2Action") || "auto");
  if (noDual && disposition === "keep" && actions.length && actions.every((a) => a === "buy")) {
    return {
      step: 2,
      message:
        "Keeping the current home and buying another means owning two " +
        "homes. Choose Rent, sell the current home, or turn off " +
        "'Never own two homes at once'.",
    };
  }
  if (noDual && disposition === "sell" && move1Action === "buy" && l1 < earliestSale) {
    // Step 1: the remedy the message names ("raise the move-1 latest
    // year") is a step-1 field, even though the constraint comes from the
    // current home's sale window on step 2.
    return {
      step: 1,
      message:
        "With no dual ownership, move 1 cannot be bought before the home " +
        `is sold. Raise the move-1 latest year to at least ${earliestSale}.`,
    };
  }

  const areaTypeValues = HOUSING_OPT_AREA_TYPES.map((o) => o.value);
  const movesToCheck = move2Enabled ? [1, 2] : [1];
  for (const n of movesToCheck) {
    const search = housingOptMoveSearchBody(n);
    const label = `move ${n}`;
    if (!(search.anchors.length >= HOUSING_OPT_MIN_ANCHORS && search.anchors.length <= HOUSING_OPT_MAX_ANCHORS)) {
      return { step: 1, message: `Choose between 1 and 5 anchors for ${label}.` };
    }
    if (!HOUSING_OPT_ALLOWED_RADII_MILES.includes(search.radius_miles)) {
      return { step: 1, message: `Radius must be one of ${HOUSING_OPT_ALLOWED_RADII_MILES.join(", ")} miles.` };
    }
    if (!areaTypeValues.includes(search.area_type)) {
      return { step: 1, message: `Unknown area type ${housingOptRepr(search.area_type)}.` };
    }
    const moveAction = housingOptDomVal(`housingOptMove${n}Action`) || "auto";
    if (search.dwelling && search.dwelling.property_type === "apartment" && moveAction === "buy") {
      return { step: 1, message: `Apartment is rental-only for ${label}. Choose Rent or Auto, or a different property type to buy.` };
    }
    // The real gate on leaving step 1 (§5.2): a move with nothing selected
    // is a search with no candidate locations. Distinct from the anchor
    // COVERAGE warning, which never blocks.
    const picked = search.selected_zips || [];
    if (
      picked.length < HOUSING_OPT_SELECTED_ZIPS_MIN ||
      picked.length > HOUSING_OPT_SELECTED_ZIPS_MAX
    ) {
      return {
        step: 1,
        message:
          `Choose between ${HOUSING_OPT_SELECTED_ZIPS_MIN} and ` +
          `${HOUSING_OPT_SELECTED_ZIPS_MAX} candidate ZIPs for ${label}. ` +
          'Press "Find candidate locations" and tick the ones to search.',
      };
    }
  }

  if (housingOptDomChecked("housingOptPresenceEnabled")) {
    const zip = housingOptDomVal("housingOptPresenceZip");
    const fromYear = housingOptDomNum("housingOptPresenceFrom");
    const throughYear = housingOptDomNum("housingOptPresenceThrough");
    if (zip.length !== 5 || !/^\d{5}$/.test(zip) || fromYear > throughYear) {
      return {
        step: 2,
        message:
          "Family presence needs a 5-digit ZIP and a from-year no later " +
          "than the through-year.",
      };
    }
    const radius = housingOptDomNum("housingOptPresenceRadius");
    if (!HOUSING_OPT_FAMILY_RADII_MILES.includes(radius)) {
      return { step: 2, message: `Family radius must be one of ${HOUSING_OPT_FAMILY_RADII_MILES.join(", ")} miles.` };
    }
  }

  const downPaymentRaw = housingOptDomVal("housingOptDownPaymentPct");
  if (downPaymentRaw !== "" && !(Number(downPaymentRaw) >= 0 && Number(downPaymentRaw) <= 100)) {
    return { step: 2, message: "Down payment % must be between 0 and 100." };
  }
  const mortgageRaw = housingOptDomVal("housingOptMortgageRatePct");
  if (mortgageRaw !== "" && !(Number(mortgageRaw) >= 0 && Number(mortgageRaw) <= 100)) {
    return { step: 2, message: "Mortgage rate % must be between 0 and 100." };
  }

  return null;
}

// The first violated rule's message, or null. Unchanged in meaning and in
// order from before the step split -- callers that only want "is the form
// valid" keep using this.
export function validateHousingOptForm() {
  const violation = housingOptFirstViolation();
  return violation ? violation.message : null;
}

// Every enabled move has at least one selected ZIP. This is the gate on
// leaving step 1 (§5.3's "Step 1 cannot be left until..."), and it is
// deliberately NOT the anchor-coverage rule: coverage is a warning that
// never blocks (§5.2/OQ-7).
export function housingOptStep1SelectionComplete() {
  return housingOptEnabledMoves().every(
    (n) => (housingOptSelectedZips[n] || []).length >= HOUSING_OPT_SELECTED_ZIPS_MIN,
  );
}

let housingOptValidationTimer = null;

// Runs the rules immediately, disables the Run button while any rule on
// EITHER step fails, and writes the first violated message into the
// validation box belonging to that rule's own step (design §8: "renders
// messages next to the offending group[s] ... disables the Run button while
// any rule fails"; §5.3 splits where the message lands, not the gate).
export function refreshHousingOptValidation() {
  const violation = housingOptFirstViolation();
  const msg = violation ? violation.message : null;
  const runBtn = document.getElementById("housingOptRun");
  if (runBtn) runBtn.disabled = !!msg;
  for (const [id, step] of [
    ["housingOptStep1Validation", 1],
    ["housingOptValidation", 2],
  ]) {
    const box = document.getElementById(id);
    if (!box) continue;
    const mine = violation && violation.step === step;
    box.textContent = mine ? msg : "";
    box.hidden = !mine;
  }
  // Continue is blocked only by step 1's own rules -- a step-2 rule the
  // user cannot even see yet must not trap them on step 1.
  const continueBtn = document.getElementById("housingOptContinue");
  if (continueBtn) {
    continueBtn.disabled =
      !housingOptStep1SelectionComplete() || !!(violation && violation.step === 1);
  }
  return msg;
}

// Read-only chips summarising what step 1 settled, so step 2 never hides a
// decision that priced the shortlist (§5.3):
// `Move 1: 80024, 80122, 60521 · buy · 2036–2046`.
export function housingOptSelectedLocationsSummaryHtml() {
  const parts = housingOptEnabledMoves().map((n) => {
    const zips = housingOptSelectedZips[n] || [];
    const window = housingOptMoveAcquisitionWindow(n);
    const action = housingOptDomVal(`housingOptMove${n}Action`) || "auto";
    const bits = [zips.length ? zips.join(", ") : "no ZIPs selected", action];
    if (window) bits.push(`${window[0]}–${window[1]}`);
    return `<span class="housing-opt-chip">${esc(`Move ${n}: ${bits.join(" · ")}`)}</span>`;
  });
  return (
    parts.join("") +
    '<button class="btn tiny" type="button" data-on-click="goToHousingOptStep(1)">Edit</button>'
  );
}

// Moves between the two steps. Step 1's gate is enforced here as well as on
// the Continue button, so a stale enabled button cannot skip it.
export function goToHousingOptStep(step) {
  const target = step === 2 ? 2 : 1;
  if (target === 2 && !housingOptStep1SelectionComplete()) {
    refreshHousingOptValidation();
    return false;
  }
  housingOptStepIndex = target;
  const step1 = document.getElementById("housingOptStep1");
  const step2 = document.getElementById("housingOptStep2");
  if (step1) step1.hidden = target !== 1;
  if (step2) step2.hidden = target !== 2;
  const indicator = document.getElementById("housingOptStepIndicator");
  if (indicator) {
    indicator.textContent =
      target === 1 ? "Step 1 of 2 — Where and when" : "Step 2 of 2 — What it would cost";
  }
  const summary = document.getElementById("housingOptSelectedSummary");
  if (summary && target === 2) summary.innerHTML = housingOptSelectedLocationsSummaryHtml();
  refreshHousingOptValidation();
  debouncedSaveHousingOptInputs();
  return true;
}

// Debounced entry point wired to oninput/onchange on every year, ZIP and
// price field (design §8: "Validation runs on every input event"), so a fast
// typist does not re-run validation on every keystroke.
export function debouncedRefreshHousingOptValidation() {
  if (housingOptValidationTimer) clearTimeout(housingOptValidationTimer);
  housingOptValidationTimer = setTimeout(refreshHousingOptValidation, 200);
}

// Run
// ---------------------------------------------------------------------------

// Shared progress popup for the panel's async calls (preview shortlist, run
// optimization): both hit the backend with no incremental progress to
// report, so this reuses the generic buildOverlay in "waiting" (indeterminate
// spinner) mode rather than a bespoke one, matching showYtdLoadOverlay /
// showSpendingModelLoadOverlay elsewhere in the dashboard. no-cancel is set
// because neither call is cancellable.
function showHousingOptOverlay(title, detail, popupId) {
  setBuildOverlay(true, title, detail, "waiting", popupId);
  const overlay = document.getElementById("buildOverlay");
  if (overlay) overlay.classList.add("no-cancel");
}
function hideHousingOptOverlay() {
  const overlay = document.getElementById("buildOverlay");
  if (overlay) overlay.classList.remove("no-cancel");
  hideBuildOverlay();
}

export async function runHousingOptimization() {
  const msg = refreshHousingOptValidation();
  if (msg) {
    showMessage(msg, "error");
    return;
  }
  const body = buildHousingOptRequest();
  const target = document.getElementById("housingOptimizeResults");
  showHousingOptOverlay(
    "Running Housing Optimization",
    "Searching move combinations across the configured anchors and windows. This can take a few seconds on a full grid search.",
    "housingOptRun",
  );
  try {
    const payload = await api("/api/housing/optimize", {
      method: "POST",
      body: JSON.stringify(body),
    });
    if (!payload || !payload.success) {
      housingOptLastPayload = null;
      if (target)
        target.innerHTML = `<p class="small warning">${esc((payload && payload.error) || "Optimization failed.")}</p>`;
      return;
    }
    housingOptLastPayload = payload;
    if (target) target.innerHTML = renderHousingOptimizeResultsHtml(payload);
  } catch (e) {
    housingOptLastPayload = null;
    showFailure("The housing search did not finish.", "Check the inputs, then run it again.", e);
    if (target) target.innerHTML = "";
  } finally {
    hideHousingOptOverlay();
  }
}

// Thin alias for the panel's "Run optimization" button, kept distinct from
// runHousingOptimization so the button's onclick text does not shadow that
// function's definition for tooling that scans this file's source.
export function startHousingOptimization() {
  return runHousingOptimization();
}

// Every export above is also re-attached to window: inline onclick/onchange
// handlers in the markup this module renders resolve through window regardless
// of module scoping, and dashboard_decomp_housing_scenarios.js calls
// renderHousingOptimizePanelHtml() as a bare global.
Object.assign(window, {
  housingOptRentOutOn,
  HOUSING_OPT_PANEL_ID,
  HOUSING_OPT_STORAGE_KEY,
  housingOptimizerResult,
  housingOptResultReset,
  housingOptRecommendedCandidate,
  housingOptimizerPatch,
  housingOptAnchorEntryHtml,
  addHousingOptAnchor,
  removeHousingOptAnchor,
  loadHousingOptTopCities,
  loadHousingOptInputs,
  saveHousingOptInputs,
  showHousingOptFieldHelp,
  HOUSING_OPT_FIELD_HELP,
  toggleHousingOptMove2Fields,
  toggleHousingOptNoDualOwnershipAvailability,
  toggleHousingOptDispositionFields,
  renderHousingOptimizePanelHtml,
  housingOptMoveSearchBody,
  previewHousingZipShortlist,
  findHousingOptCandidates,
  toggleHousingOptZipSelection,
  housingOptStep1SelectionComplete,
  housingOptSelectedLocationsSummaryHtml,
  goToHousingOptStep,
  renderHousingZipShortlistHtml,
  renderHousingOptimizeResultsHtml,
  renderHousingOptScheduleSearchHtml,
  housingOptChainAvailable,
  buildHousingOptRequest,
  validateHousingOptForm,
  refreshHousingOptValidation,
  runHousingOptimization,
  });
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { addHousingOptAnchor, debouncedRefreshHousingOptValidation,
  debouncedSaveHousingOptInputs, dismissHousingOptValuationNotice, findHousingOptCandidates, goToHousingOptStep, removeHousingOptAnchor,
  showHousingOptFieldHelp, startHousingOptimization, toggleHousingOptAnchorMode, toggleHousingOptDispositionFields,
  toggleHousingOptMove2ConcurrentAvailability, toggleHousingOptMove2Fields, toggleHousingOptZipSelection });
