// Plain-language help panel for the household's other apps (system review 2026-11-28, W2-07, decision D3:
// written for a high-school reader with little financial experience). Financial Insights loads it from
// /shared/app_help.js. The panel is a Help button plus a side panel that shows help for the current view
// and a short glossary; it uses the shared tokens (frontend/shared/tokens.css).

export const INSIGHTS_HELP = {
  trends: {
    title: "Trends",
    summary: "How your money has changed over time.",
    sections: [
      ["What the charts show", "Net Worth adds your investments, annuities, home and cash, then takes away what you owe. Liquid Investments and Cash is money you could reach in a few days. Investment Net Flows shows money moved between your investment accounts and checking. Spending shows what you spent, by type."],
      ["Controls", "Time scope sets the dates for all four charts. Pick Custom to type your own dates. The $ and % button shows amounts as dollars or as a share of your net worth. Accounts on a chart lets you choose which accounts it counts. Show full-year budget adds the budget for the whole year to Spending. Exit closes the page."],
      ["Spending detail", "Hover over a row name to see its categories. Click it to keep them open. Then hover over a category to see its merchants."],
      ["Flows and matching", "A withdrawal and a same-size deposit in two investment accounts within 30 days are matched. Neither counts as a flow. Close matches are flagged for you to approve or deny."],
      ["Good to know", "The page updates its data when it opens and shows an Updating Data box. If the update fails, use Try again. If an account was not linked for part of the range, its line starts later. All Time starts on February 1, 2025."],
    ],
    terms: ["Net worth", "Liquid", "Net flow", "Time scope"],
  },
  live: {
    title: "Snapshot: Holdings",
    summary: "What you hold right now at live prices, and what it is worth after tax.",
    sections: [
      ["What it shows", "After-tax net worth is at the top. Beside it are the S&P 500, Dow and Nasdaq. When your plan has one, a Next planned draw card shows the next sales to make. The Liquid investments table values your holdings at live prices, which can be about 15 minutes late. Below it are Non-liquid assets, Checking, Debt and the Estimated tax."],
      ["Table controls", "Group by sets the levels: Sub-class, Asset class, Symbol, Account and Lot. Add, remove or move a level with the buttons on its chip. Lot is always the last level. Sort by picks the column and the direction. Open a row to see what is inside it."],
      ["Columns", "Start is the value at the start of the Time scope. Bought/sold since is new money put in or taken out. Current is the value now. Share is a row's part of the total. Day is today's change. Market gain is the change from prices and dividends, not counting new money. Return is that gain as a percent. Annualized turns it into a yearly rate."],
      ["Prices", "Prices refresh every minute while this page is in front and the market is open. Refresh now gets them at once."],
      ["Good to know", "The Estimated tax uses the Retirement Planner's method on today's balances. Holdings are checked against your imported balances. A gap of more than 1% is flagged. The Next planned draw is an estimate, not advice."],
    ],
    terms: ["After-tax net worth", "Liquid", "Non-liquid", "Cost basis", "Market gain", "Return", "Annualized", "Time scope"],
  },
  realized: {
    title: "Snapshot: Realized",
    summary: "Gains and losses on the investments you have already sold.",
    sections: [
      ["What it shows", "A summary of Proceeds, Basis and Gain sits above a table of sales. Each sale shows its Return, whether it was short or long term, its Source, its Flags and whether it matches your 1099-B. Only confirmed sales count. Proceeds are after fees."],
      ["Table controls", "Group by sets the levels: Symbol, Account and Term. Sort by picks the column and the direction. Choose a tax year to see one year. Taxable accounts only hides sales in tax-deferred and Roth accounts. Wash-flagged only shows sales that may be wash sales."],
      ["Sales not confirmed yet", "A sale waiting for lots is not in the totals. Confirm its lots on the Sales ledger page in the Retirement Planner. Include unconfirmed adds an estimate for those sales. The estimate is never used for tax, the projection or the daily log."],
      ["Good to know", "Short term means held one year or less. Long term means held longer. A sale with no holding period yet is listed apart."],
    ],
    terms: ["Proceeds", "Cost basis", "Gain", "Short term and long term", "Wash sale", "1099-B"],
  },
  projections: {
    title: "Projections",
    summary: "Where your plan expects your money to go in the coming years, as two tables.",
    sections: [
      ["What it shows", "The tables come from the latest plan build in the Retirement Planner. Net Worth lists what you own and owe each year. Cash Flow lists money in and out each year, with a total row for the years shown. Each row is a year, with ages beside it."],
      ["Controls", "Net Worth and Cash Flow switch the table. Years sets how many years to show, from 1 to 30. A column group opens and closes when you click its name. Expand all and Collapse all open or close every group. The $ and % button shows amounts as dollars or as a share of today's net worth."],
      ["Good to know", "A note above the table says when the plan was built. It warns you when the plan has changed since, or the build is old. The figures are estimates, not promises. If the plan has not been built, build it in the Planner first, then refresh."],
    ],
    terms: ["Projection", "Net worth", "Cash flow"],
  },
};

export const INSIGHTS_GLOSSARY = {
  "Net worth": "Everything you own minus everything you owe.",
  "After-tax net worth": "Net worth after taking out the tax you would owe if you sold or cashed out today. It is an estimate.",
  "Liquid": "Money you can get to fast, such as cash and funds you can sell. Most retirement savings are not in this group.",
  "Non-liquid": "Things that are hard to turn into cash quickly, such as a home, annuities and a pension.",
  "Net flow": "Money you put in minus money you took out. Gains and losses do not count.",
  "Time scope": "The dates a view covers, such as 1 Month or Year to date. It sets the start for changes and returns.",
  "Cost basis": "What you paid for an investment. The gain is what it sold for, or is worth now, minus this.",
  "Market gain": "The change in value from prices and dividends. Money you added or took out is left out.",
  "Return": "The gain as a percent. New money is weighted by how long it was invested.",
  "Annualized": "A return turned into a yearly rate, so short and long periods can be compared.",
  "Proceeds": "The money from a sale, after fees.",
  "Gain": "What a sale brought in minus its cost basis. A negative gain is a loss.",
  "Short term and long term": "A sale of something held one year or less is short term. Held longer is long term. They are taxed differently.",
  "Wash sale": "Selling at a loss and buying the same thing again within 30 days. The tax rules may not let you count that loss.",
  "1099-B": "The tax form your broker sends that lists your sales.",
  "Cash flow": "Money coming in and going out of your household in a year.",
  "Projection": "An estimate of future values from your plan. Real results will differ.",
};

// Which help entry shows: the view that is pressed, and for Snapshot the tab that is pressed.
export function insightsHelpKey(doc) {
  const view = doc.querySelector('[data-view][aria-pressed="true"]')?.getAttribute("data-view") || "trends";
  if (view !== "live") return view;
  const tab = doc.querySelector('[data-live-tab][aria-pressed="true"]')?.getAttribute("data-live-tab");
  return tab === "realized" ? "realized" : "live";
}

// The remote sign-in site (the gateway, src/gateway/pages): one entry per page, keyed by <body data-page>.
export const GATEWAY_HELP = {
  login: {
    title: "Sign in",
    summary: "Sign in to reach your plan from another computer or phone.",
    sections: [
      ["What you need", "Your username and password, and the six-digit code your phone app shows."],
      ["If it does not work", "Check that the time on your phone is right, as codes depend on it. After a few wrong tries you must wait a short while. Ask the person who runs your plan to reset your password if you forgot it."],
    ],
  },
  enrol: {
    title: "Set up two-factor sign-in",
    summary: "Link an authenticator app so each sign-in also needs a code from your phone.",
    sections: [
      ["Steps", "Enter the setup code you were given. Scan the square picture with your authenticator app. Type the six-digit code it shows to finish."],
      ["Why", "A stolen password alone is then not enough to open your plan."],
    ],
  },
  account: {
    title: "My account",
    summary: "Change your password and see which apps you can open.",
    sections: [
      ["Password", "Use 12 characters or more. A short sentence you can remember works well. You may be asked to change it the first time you sign in."],
      ["Signing out", "Sign out when you use a shared computer."],
    ],
  },
  sharing: {
    title: "Shared views",
    summary: "Let someone see a read-only picture of your plan without signing in to it.",
    sections: [
      ["How to share", "Pick the person, the page to show and how long the link lasts, then publish. The preview shows exactly what they will see."],
      ["Good to know", "A viewer can never change your plan. Showing amounts as a percent of net worth hides your real dollar figures. You can stop a share at any time."],
    ],
  },
  viewer: {
    title: "Shared view",
    summary: "A read-only picture of a plan that someone shared with you.",
    sections: [
      ["What you see", "The owner picked what to show and for how long. You cannot change anything here."],
      ["If it is gone", "The share may have ended or been stopped. Ask the owner to share it again."],
    ],
  },
  admin: {
    title: "Remote users",
    summary: "Add the people who may sign in from outside this computer, and control what each one can open.",
    sections: [
      ["Adding a person", "Create the account, then give the person the setup code so they can link their phone."],
      ["Keeping it safe", "Turn off an account the moment it is no longer needed. Local sign-ins on this computer are managed in the Admin app instead."],
    ],
  },
};

export const GATEWAY_GLOSSARY = {
  "Two-factor sign-in": "Signing in with your password plus a code from your phone.",
  "Authenticator app": "A phone app that shows a new six-digit code every 30 seconds.",
  "Shared view": "A read-only page of your plan that you let someone else see.",
};

const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

export function helpHtml(entry, glossary) {
  if (!entry) return "";
  const parts = entry.sections.map(([h, p]) => `<h3>${esc(h)}</h3><p>${esc(p)}</p>`).join("");
  // An entry can list the words it uses (``terms``); without a list the whole glossary shows.
  const words = Object.entries(glossary || {}).filter(([t]) => !Array.isArray(entry.terms) || entry.terms.includes(t));
  const terms = words.map(([t, d]) => `<dt>${esc(t)}</dt><dd>${esc(d)}</dd>`).join("");
  return `<h2 id="rpHelpTitle">${esc(entry.title)}</h2><p class="rp-help-plain"><b>In plain English:</b> ${esc(entry.summary)}</p>${parts}${terms ? `<h3>Words on this page</h3><dl>${terms}</dl>` : ""}`;
}

const CSS = `.rp-help-btn{font:600 14px/20px var(--font-sans);border:1px solid var(--line-strong);background:var(--surface);color:var(--ink);border-radius:var(--radius-md);padding:6px 12px;min-height:36px;cursor:pointer}
.rp-help-btn[aria-expanded=true]{background:var(--accent-soft);color:var(--accent)}
.rp-help{position:fixed;top:0;right:0;bottom:0;width:min(380px,100vw);background:var(--surface);color:var(--ink);border-left:1px solid var(--line);box-shadow:var(--shadow-1);padding:16px 20px;overflow:auto;z-index:50;font:16px/24px var(--font-sans)}
.rp-help[hidden]{display:none}.rp-help h2{font-size:18px;margin:0 32px 8px 0}.rp-help h3{font-size:16px;margin:16px 0 4px}.rp-help p{margin:0}
.rp-help .rp-help-plain{background:var(--ok-soft);border:1px solid var(--ok-line);border-radius:var(--radius-md);padding:8px 12px}
.rp-help dt{font-weight:600;margin-top:8px}.rp-help dd{margin:0;color:var(--muted)}
.rp-help-close{position:absolute;top:12px;right:12px;min-width:32px;min-height:32px;border:1px solid var(--line-strong);background:var(--surface);color:var(--ink);border-radius:var(--radius-sm);cursor:pointer}
.rp-help-btn:focus-visible,.rp-help-close:focus-visible{outline:2px solid var(--focus);outline-offset:2px}`;

// host: where the Help button goes; currentKey(): which entry to show.
export function mountHelpPanel(doc, host, entries, glossary, currentKey) {
  if (!doc || !host || doc.getElementById("rpHelpPanel")) return null;
  const Sheet = doc.defaultView && doc.defaultView.CSSStyleSheet;
  if (Sheet && "adoptedStyleSheets" in doc) {  // a constructed sheet is not inline style, so a strict CSP allows it (gateway)
    const sheet = new Sheet();
    sheet.replaceSync(CSS);
    doc.adoptedStyleSheets = [...doc.adoptedStyleSheets, sheet];
  } else {
    const style = doc.createElement("style");
    style.textContent = CSS;
    doc.head.appendChild(style);
  }
  const btn = doc.createElement("button");
  btn.type = "button";
  btn.className = "rp-help-btn";
  btn.textContent = "Help";
  btn.setAttribute("aria-controls", "rpHelpPanel");
  btn.setAttribute("aria-expanded", "false");
  host.appendChild(btn);
  const panel = doc.createElement("aside");
  panel.id = "rpHelpPanel";
  panel.className = "rp-help";
  panel.hidden = true;
  panel.setAttribute("aria-labelledby", "rpHelpTitle");
  doc.body.appendChild(panel);
  const render = () => {
    panel.innerHTML = `<button type="button" class="rp-help-close" aria-label="Close help">&#10005;</button>${helpHtml(entries[currentKey()] || Object.values(entries)[0], glossary)}`;
    panel.querySelector(".rp-help-close").addEventListener("click", () => toggle(false));
  };
  const toggle = (open) => {
    panel.hidden = !open;
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      render();
      panel.querySelector(".rp-help-close").focus();
    } else btn.focus();
  };
  btn.addEventListener("click", () => toggle(panel.hidden));
  doc.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !panel.hidden) toggle(false);
  });
  doc.addEventListener("click", (e) => {
    if (!panel.hidden && e.target.closest && e.target.closest("[data-view], [data-live-tab]")) setTimeout(render, 0);
  });
  return { toggle, render };
}

if (typeof document !== "undefined" && document.querySelector && document.querySelector(".title-row #moneyToggle")) {
  mountHelpPanel(document, document.getElementById("headHelp") || document.querySelector(".title-row"), INSIGHTS_HELP, INSIGHTS_GLOSSARY, () => insightsHelpKey(document));
} else if (typeof document !== "undefined" && document.querySelector && document.body
           && GATEWAY_HELP[document.body.dataset.page] && document.querySelector("header.top")) {
  mountHelpPanel(document, document.querySelector("header.top"), GATEWAY_HELP, GATEWAY_GLOSSARY, () => document.body.dataset.page);
}
