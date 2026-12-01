// Plain-language help panel for the household's other apps (system review 2026-11-28, W2-07, decision D3:
// written for a high-school reader with little financial experience). Financial Insights loads it from
// /shared/app_help.js. The panel is a Help button plus a side panel that shows help for the current view
// and a short glossary; it uses the shared tokens (frontend/shared/tokens.css).

export const INSIGHTS_HELP = {
  trends: {
    title: "Trends",
    summary: "How your money has changed over time, drawn from your linked accounts.",
    sections: [
      ["What the charts show", "Net worth is everything you own minus everything you owe. Liquid investments and cash is the money you could reach in a few days. Net flows show money moving into or out of your investments. Spending shows what you spent by type."],
      ["How to use it", "Pick a time range at the top. Switch between dollars and percent with the $ | % button. Hover over or tap a point to see its value."],
      ["Good to know", "The numbers come from your last account update. If an account was not linked for part of the range, its line starts later."],
    ],
  },
  live: {
    title: "Snapshot",
    summary: "Your balances right now, grouped by kind of account.",
    sections: [
      ["What it shows", "Each group adds up the latest balance of its accounts. The page checks for new balances every minute."],
      ["How to use it", "Open a group to see the accounts in it. Use Trends to see how the totals got here."],
    ],
  },
  projections: {
    title: "Projections",
    summary: "Where your plan expects your money to go in the years ahead.",
    sections: [
      ["What it shows", "The lines come from the latest plan build in the Retirement Planner. They are estimates, not promises."],
      ["How to use it", "Compare the projection with your real balances on Trends. A big gap is a sign to update the plan."],
      ["Good to know", "If the plan has not been built yet, there is nothing to show here. Build it in the Planner first."],
    ],
  },
};

export const INSIGHTS_GLOSSARY = {
  "Net worth": "Everything you own minus everything you owe.",
  "Liquid": "Money you can get to fast, such as cash and funds you can sell. Most retirement savings are not in this group.",
  "Net flow": "Money you put in minus money you took out. Gains and losses do not count.",
  "Projection": "An estimate of future values from your plan. Real results will differ.",
};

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
  const terms = Object.entries(glossary || {}).map(([t, d]) => `<dt>${esc(t)}</dt><dd>${esc(d)}</dd>`).join("");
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
    if (!panel.hidden && e.target.closest && e.target.closest("[data-view]")) setTimeout(render, 0);
  });
  return { toggle, render };
}

if (typeof document !== "undefined" && document.querySelector && document.querySelector(".title-row #moneyToggle")) {
  const current = () => document.querySelector('[data-view][aria-pressed="true"]')?.getAttribute("data-view") || "trends";
  mountHelpPanel(document, document.querySelector(".title-row"), INSIGHTS_HELP, INSIGHTS_GLOSSARY, current);
} else if (typeof document !== "undefined" && document.querySelector && document.body
           && GATEWAY_HELP[document.body.dataset.page] && document.querySelector("header.top")) {
  mountHelpPanel(document, document.querySelector("header.top"), GATEWAY_HELP, GATEWAY_GLOSSARY, () => document.body.dataset.page);
}
