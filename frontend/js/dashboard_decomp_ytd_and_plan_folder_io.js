import { showFailure } from "./dashboard_decomp_save_errors.js";
// Extracted from dashboard.js by tools/js_codemod/extract_module.mjs.

// Period: "ytd" (current year) or a 4-digit past year; legacy "last_year" becomes last year's number (#346).
export function normalizeYtdActualsPeriod(v) {
  const p = String(v || "").trim().toLowerCase(), now = new Date().getFullYear();
  return p === "last_year" ? String(now - 1) : /^\d{4}$/.test(p) && Number(p) < now ? p : "ytd";
}

// Year the spending views report on; reads only saved state so the Budget page can share it.
export function selectedSpendingYear() {
  // The server's calendar year wins once loaded, so a skewed browser clock cannot disagree with it.
  return Number(ytdActualsPeriod) || Number(ytdData?.summary?.calendar_year) || new Date().getFullYear();
}

export function readYtdActualsPeriod() {
  try { return normalizeYtdActualsPeriod(localStorage.getItem(YTD_ACTUALS_PERIOD_LS_KEY)); } catch (_e) { return "ytd"; }
}

export function setYtdActualsPeriod(period) {
  const next = normalizeYtdActualsPeriod(period);
  if (next === ytdActualsPeriod || next === String(selectedSpendingYear())) return;
  ytdActualsPeriod = next;
  try { localStorage.setItem(YTD_ACTUALS_PERIOD_LS_KEY, ytdActualsPeriod); } catch (_e) {}
  loadYtdStatus().then(() => (window.spendingData && typeof loadSpendingDashboard === 'function' ? loadSpendingDashboard(true) : renderMain()));
}

// Year pull-down replacing the Year-to-date / Last year toggle: every year in the data.
export function ytdActualsPeriodToggleHtml(idSuffix) {
  const id = "ytdActualsPeriod_" + String(idSuffix || "default");
  const now = Number(ytdData?.summary?.calendar_year) || new Date().getFullYear(), selected = selectedSpendingYear();
  const years = new Set([...(ytdData?.summary?.available_years || []).map(Number), ...(ytdData?.transactions || []).map((r) => ytdTxYear(r.Date)), now, selected].filter(Boolean));
  const options = [...years].sort((a, b) => b - a)
    .map((y) => `<option value="${y}"${y === selected ? " selected" : ""}>${y} (${y === now ? "year-to-date" : "full year"})</option>`).join("");
  return `<div class="ytd-actuals-period-toggle"><label for="${id}">Year </label><select id="${id}" aria-label="Spending year" data-on-change="setYtdActualsPeriod(this.value)">${options}</select></div>`;
}

export function cacheChart(html, title) {
  var id = "cc" + ++chartCacheSeq;
  chartCache[id] = { html: html, title: title || "" };
  return id;
}

export function openCachedChart(id) {
  var c = chartCache[id];
  if (!c) return;
  var modal = document.getElementById("chartModal");
  if (!modal) return;
  var titleEl = document.getElementById("chartModalTitle");
  var bodyEl = document.getElementById("chartModalBody");
  if (titleEl) titleEl.textContent = c.title;
  if (bodyEl) bodyEl.innerHTML = c.html;
  // WI-502 / UX-004: move focus to Close, trap Tab, Escape closes, focus
  // returns to the chart button that opened it.
  openStaticDialog(modal, {
    initialFocus: ".chart-modal-close",
    onEscape: closeChartModal,
  });
  document.body.classList.add("chart-modal-open");
}

export function csvEscape(v) {
  v = String(v ?? "");
  return /[",\n\r]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
}

export function parseCsvTable(text) {
  const lines = String(text || "").split(/\r?\n/);
  const rows = [];
  let cur = "",
    q = false,
    row = [];
  function pushCell() {
    row.push(cur);
    cur = "";
  }
  function pushRow() {
    rows.push(row);
    row = [];
  }
  for (let li = 0; li < lines.length; li++) {
    const line = lines[li];
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (ch === '"') {
        if (q && line[i + 1] === '"') {
          cur += '"';
          i++;
        } else q = !q;
      } else if (ch === "," && !q) {
        pushCell();
      } else cur += ch;
    }
    if (q) {
      cur += "\n";
    } else {
      pushCell();
      pushRow();
      cur = "";
    }
  }
  if (cur || row.length) {
    pushCell();
    pushRow();
  }
  while (
    rows.length &&
    rows[rows.length - 1].every((c) => !String(c || "").trim())
  )
    rows.pop();
  return rows;
}


export function serializeLiabilities() {
  const h = ensureLiabilityRows();
  const lines = [h.header.map(csvEscape).join(",")];
  h.data.forEach((r) =>
    lines.push(h.header.map((col) => csvEscape(r[col] ?? "")).join(",")),
  );
  liabilitiesText = lines.join("\n") + "\n";
  return liabilitiesText;
}

export async function saveLiabilities() {
  if (!liabilitiesChanged) return { updated: 0 };
  const content = serializeLiabilities();
  const res = await fetch(apiUrl("/api/liabilities"), {
    method: "POST",
    headers: { "Content-Type": "text/plain", "X-CSRF-Token": window.csrfToken || "" },
    body: content,
  });
  if (!res.ok) throw new Error(await res.text());
  liabilitiesText = content;
  liabilitiesChanged = false;
  return { updated: 1 };
}

export function ytdMoney(v) {
  if (v === null || v === undefined || v === "") return "Not available";
  const n = Number(String(v).replace(/[$,]/g, ""));
  if (!Number.isFinite(n)) return "Not available";
  return n.toLocaleString(undefined, {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  });
}

export function ytdPct(v) {
  const n = Number(v);
  if (!Number.isFinite(n)) return "0.00%";
  return (n * 100).toFixed(2) + "%";
}

export function updateYtdTxnAmount(i, input) {
  const raw = ytdRawMoney(input?.value);
  if (input)
    input.classList.toggle("ytd-negative-amount", ytdAmountIsNegative(raw));
  updateYtdTxn(i, "Amount", raw);
}

export function focusYtdTxnAmount(input) {
  if (input) input.value = ytdRawMoney(input.value);
}

export function blurYtdTxnAmount(i, input) {
  const raw = ytdRawMoney(input?.value);
  if (input) {
    input.value = ytdTxnMoneyDisplay(raw);
    input.classList.toggle("ytd-negative-amount", ytdAmountIsNegative(raw));
  }
  updateYtdTxn(i, "Amount", raw);
}

export function addYtdTxn() {
  if (!ytdData)
    ytdData = {
      transactions: [],
      account_setup: [],
      summary: { enabled: false },
    };
  ytdData.transactions = ytdData.transactions || [];
  ytdData.transactions.unshift({
    Date: new Date().toISOString().slice(0, 10),
    Merchant: ytdFirstExistingValue("Merchant"),
    Category: ytdFirstExistingValue("Category"),
    Account: ytdFirstExistingValue("Account"),
    "Original Statement": "Manual",
    Notes: "",
    Amount: "0",
    Tags: "",
    Owner: "",
  });
  markYtdTransactionsDirty();
  renderMain();
}

export async function deleteYtdTxn(i) {
  if (
    !(await showInAppConfirm("This cannot be undone.", {
      title: "Delete Transaction",
      confirmLabel: "Delete",
      variant: "danger",
    }))
  )
    return;
  ytdData.transactions.splice(i, 1);
  markYtdTransactionsDirty();
  renderMain();
}

export async function saveYtdTransactions() {
  try {
    await api("/api/ytd/transactions/bulk", {
      method: "PUT",
      body: JSON.stringify({ transactions: ytdData.transactions || [] }),
    });
    await loadYtdStatus();
    setYtdDirtyButtonStates();
    spendingData = null;
    renderMain();
    showMessage("YTD transactions saved.");
  } catch (e) {
    showFailure("Could not save the transactions.", "Your edits are still on the page; try saving again.", e);
  }
}

export async function downloadYtdTemplate() {
  try {
    const text = await fetchText("/api/ytd/transactions/template");
    await saveGeneratedTextFile("ytd_transactions_template.csv", text, "Transaction template");
  } catch (e) {
    showFailure("Could not download the template.", "Try again in a moment.", e);
  }
}

export function importPreviewList(items, limit = 6) {
  items = Array.isArray(items) ? items : [];
  const shown = items.slice(0, limit).join(", ");
  return shown + (items.length > limit ? ` +${items.length - limit} more` : "");
}

export function ytdImportPreviewMessage(out) {
  const d = out.date_range || {},
    dup = out.duplicate_candidates || {},
    acct = out.account_summary || {};
  const lines = [
    "Review transaction import preview before anything is written:",
    "",
    `Mode: ${out.mode || "replace"}`,
    `Rows in file: ${out.received || 0}`,
    `Current-year rows kept: ${out.valid_current_year_rows || 0}`,
    `Rows that would be added: ${out.rows_added || 0}`,
    `Rows that would be replaced: ${out.rows_replaced || 0}`,
    `Rows skipped: ${out.rows_skipped || 0}`,
    `Total rows after import: ${out.total_after || 0}`,
    `Date range: ${d.earliest || "—"} through ${d.latest || "—"}`,
    `Duplicate candidates: ${dup.total || 0}`,
  ];
  if (out.skipped_not_current_year)
    lines.push(
      `Non-current-year rows skipped: ${out.skipped_not_current_year}`,
    );
  if (out.unmapped_category_count)
    lines.push(
      `Unmapped categories: ${importPreviewList(out.unmapped_categories || [])}`,
    );
  if ((acct.new_accounts || []).length)
    lines.push(`New accounts/sources: ${importPreviewList(acct.new_accounts)}`);
  (out.warnings || []).forEach((w) => lines.push("Warning: " + w));
  lines.push("", "Save Changes after importing to persist the transactions.");
  return lines.join("\n");
}

export async function handleYtdTransactionUpload(input) {
  try {
    const file = input && input.files && input.files[0];
    if (!file) return;
    const mode =
      (document.getElementById("ytdUploadMode") || {}).value || "replace";
    const text = await file.text();
    const preview = await api("/api/ytd/transactions/preview", {
      method: "POST",
      body: JSON.stringify({ mode, csv_text: text }),
    });
    if (
      !(await showInAppConfirm(ytdImportPreviewMessage(preview), {
        title: "Confirm Transaction Import",
        confirmLabel: "Import",
        variant: "warn",
      }))
    )
      return;
    const out = await api("/api/ytd/transactions/upload", {
      method: "POST",
      body: JSON.stringify({ mode, csv_text: text }),
    });
    await loadYtdStatus();
    markBuildStale();
    renderMain();
    showMessage(
      `YTD transactions loaded: ${out.added || 0} added, ${out.skipped || 0} skipped (${out.skipped_not_current_year || 0} non-current-year), ${out.total || 0} current-year total.`,
    );
  } catch (e) {
    showFailure("Could not import the transactions file.", "Check that it is a CSV with Date, Merchant, Category, Account and Amount columns, then try again.", e);
  } finally {
    if (input) input.value = "";
  }
}

export async function deleteAllYtdTransactions() {
  const txCount =
    ytdData && ytdData.transactions ? ytdData.transactions.length : 0;
  const countLabel = txCount > 0 ? String(txCount) + " " : "all ";
  if (
    !(await showInAppConfirm(
      countLabel +
        "YTD transactions will be permanently deleted. Account setup rows will remain.",
      {
        title: "Delete All Transactions",
        confirmLabel: "Delete All",
        variant: "danger",
      },
    ))
  )
    return;
  try {
    await api("/api/ytd/transactions", {
      method: "DELETE",
      body: JSON.stringify({}),
    });
    await loadYtdStatus();
    markBuildStale();
    renderMain();
    showMessage("All YTD transactions deleted.");
  } catch (e) {
    showFailure("Could not delete the transactions.", "Reload the page and try again.", e);
  }
}

export function ytdFilterOptions(field) {
  const vals = [
    ...new Set(
      (ytdData?.transactions || [])
        .map((r) => String(r[field] || "").trim())
        .filter(Boolean),
    ),
  ].sort((a, b) => a.localeCompare(b));
  return vals
    .map((v) => `<option value="${esc(v)}">${esc(v)}</option>`)
    .join("");
}

export function ytdFirstExistingValue(field) {
  const vals = ytdExistingValues(field);
  return vals.length ? vals[0] : "";
}

// ytdSelectFieldHtml / ytdExistingDatalistsHtml / commitYtdExistingValue live in
// dashboard_decomp_row_model.js, next to ytdExistingValues. The per-row <select>
// that used to live here (ytdSelectOptions + a <select>-emitting
// ytdSelectFieldHtml) was replaced by one shared <datalist> per field: the old
// shape inlined every distinct value into every row.

export function resetYtdTxnPage() {
  ytdTxPage = 0;
}

export function setYtdTxnPage(page, total) {
  ytdTxPage = Math.max(0, Number(page) || 0);
  renderMain();
}

export function ytdDateAwarePageBoundaries(rows, maxPerPage) {
  // Navigation is by date: never split a single day's transactions across two
  // pages. Pages accumulate rows until they reach maxPerPage, then close at
  // the next day boundary rather than mid-day (a single day busier than
  // maxPerPage becomes its own oversized page, which is expected/rare).
  const n = rows.length;
  if (!n) return [{ start: 0, end: 0 }];
  const pages = [];
  let start = 0;
  for (let i = 1; i <= n; i++) {
    const atEnd = i === n;
    const dayChanged = !atEnd && rows[i].r.Date !== rows[i - 1].r.Date;
    if (atEnd) {
      pages.push({ start, end: i });
      break;
    }
    if (dayChanged && i - start >= maxPerPage) {
      pages.push({ start, end: i });
      start = i;
    }
  }
  return pages;
}

export function ytdTxPageBoundaries(rows) {
  return ytdTxSort.field === "Date"
    ? ytdDateAwarePageBoundaries(rows, YTD_TX_PAGE_SIZE)
    : null;
}

export function ytdShortDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  if (!m) return String(iso || "");
  return `${Number(m[2])}/${Number(m[3])}`;
}

// Debits/Credits/Total over ALL filtered rows ({r,i} items), in cents so mixed
// +/- amounts never accumulate float drift. Expenses are negative in the data.
export function ytdTxnTotals(rows) {
  let debitC = 0,
    creditC = 0;
  (rows || []).forEach((x) => {
    const n = Number(ytdRawMoney((x.r || x).Amount));
    if (!Number.isFinite(n)) return;
    const c = Math.round(n * 100);
    if (c < 0) debitC += -c;
    else creditC += c;
  });
  return {
    debits: debitC / 100,
    credits: creditC / 100,
    total: (creditC - debitC) / 100,
  };
}

export function ytdTxnTotalsMoney(n) {
  const v = Math.round((Number(n) || 0) * 100) / 100;
  const s = Math.abs(v).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return v < 0 ? "-" + s : s;
}

export function ytdTxnTotalsHtml(t) {
  t = t || { debits: 0, credits: 0, total: 0 };
  return `<span class="ytd-tx-totals">Debits = ${ytdTxnTotalsMoney(t.debits)}&nbsp;&nbsp; Credits = ${ytdTxnTotalsMoney(t.credits)}&nbsp;&nbsp; Total = ${ytdTxnTotalsMoney(t.total)}</span>`;
}

// `bottom` renders the second copy under the table: buttons only (no
// duplicate "Showing x of y" text), and nothing at all when single-page.
export function ytdTxnPager(total, start, end, pages, firstDate, lastDate, totals, bottom) {
  pages = Math.max(1, pages || 1);
  const totalsHtml = bottom ? "" : " " + ytdTxnTotalsHtml(totals);
  if (total <= YTD_TX_PAGE_SIZE && pages <= 1)
    return bottom
      ? ""
      : `<p class="small" data-kind="state">Showing ${total} of ${total} matching transactions.${totalsHtml}</p>`;
  const canShowRange = ytdTxSort.field === "Date" && firstDate && lastDate;
  const rangeLabel = canShowRange
    ? `Showing ${ytdShortDate(firstDate)}–${ytdShortDate(lastDate)}`
    : `Showing ${start + 1}–${end} of ${total} matching transactions`;
  const label = bottom
    ? `Page ${ytdTxPage + 1} of ${pages}`
    : `${rangeLabel}${canShowRange ? "" : "."}${totalsHtml} · Page ${ytdTxPage + 1} of ${pages}${ytdTxSort.field === "Date" ? " · pages break on day boundaries" : ""}`;
  return `<div class="ytd-tx-pager"><span>${label}</span><div class="ytd-tx-pager-buttons"><button class="btn" type="button" ${ytdTxPage <= 0 ? "disabled" : ""} data-on-click="setYtdTxnPage(0,${total})">First</button><button class="btn" type="button" ${ytdTxPage <= 0 ? "disabled" : ""} data-on-click="setYtdTxnPage(${ytdTxPage - 1},${total})">Previous</button><button class="btn" type="button" ${ytdTxPage >= pages - 1 ? "disabled" : ""} data-on-click="setYtdTxnPage(${ytdTxPage + 1},${total})">Next</button><button class="btn" type="button" ${ytdTxPage >= pages - 1 ? "disabled" : ""} data-on-click="setYtdTxnPage(${pages - 1},${total})">Last</button></div></div>`;
}

export function ytdTxYear(dateStr) {
  const s = String(dateStr || "");
  const iso = /^(\d{4})-\d{2}-\d{2}/.exec(s);
  if (iso) return Number(iso[1]);
  const m = /\d{4}/.exec(s);
  return m ? Number(m[0]) : null;
}

export function ytdPeriodTargetYear() {
  return Number(ytdData?.summary?.current_year) || new Date().getFullYear();
}

export function ytdTxnsForPeriod() {
  const targetYear = ytdPeriodTargetYear();
  return (ytdData?.transactions || [])
    .map((r, i) => ({ r, i }))
    .filter((x) => ytdTxYear(x.r.Date) === targetYear);
}

export function ytdFilteredTxns() {
  let rows = ytdTxnsForPeriod();
  const q = String(ytdTxSearch || "")
    .toLowerCase()
    .trim();
  if (q) {
    rows = rows.filter((x) =>
      Object.values(x.r).join(" ").toLowerCase().includes(q),
    );
  }
  if (ytdCategoryFilter)
    rows = rows.filter((x) => String(x.r.Category || "") === ytdCategoryFilter);
  if (ytdAccountFilter)
    rows = rows.filter((x) => String(x.r.Account || "") === ytdAccountFilter);
  const f = ytdTxSort.field,
    dir = ytdTxSort.dir === "asc" ? 1 : -1;
  rows.sort((a, b) => {
    let av = a.r[f] || "",
      bv = b.r[f] || "";
    if (f === "Amount") {
      av = Number(ytdRawMoney(av)) || 0;
      bv = Number(ytdRawMoney(bv)) || 0;
      return (av - bv) * dir;
    }
    return String(av).localeCompare(String(bv)) * dir;
  });
  return rows;
}

export function setYtdSort(field) {
  if (ytdTxSort.field === field)
    ytdTxSort.dir = ytdTxSort.dir === "asc" ? "desc" : "asc";
  else ytdTxSort = { field, dir: "asc" };
  resetYtdTxnPage();
  renderMain();
}

export function ytdHeader(label, field) {
  const mark =
    ytdTxSort.field === field ? (ytdTxSort.dir === "asc" ? " ▲" : " ▼") : "";
  return `<th><button class="table-sort" type="button" data-on-click="setYtdSort('${escJs(field)}')">${esc(label)}${mark}</button></th>`;
}

export function ytdSparkline(series, actualKey, forecastKey, opts = null) {
  series = series || [];
  const vals = [];
  series.forEach((p) => {
    if (actualKey && Number.isFinite(Number(p[actualKey])))
      vals.push(Number(p[actualKey]));
    if (forecastKey && Number.isFinite(Number(p[forecastKey])))
      vals.push(Number(p[forecastKey]));
  });
  let min =
    opts && opts.scale === "range" ? Math.min(...vals) : Math.min(0, ...vals);
  let max = Math.max(...vals);
  if (!Number.isFinite(min)) min = 0;
  if (!Number.isFinite(max)) max = 1;
  if (max === min) max = min + 1;
  // Layout: y-axis labels at left (x=0-44), plot area x=50-330, x-axis labels below y=125
  const X0 = 50,
    X1 = 330,
    Y_TOP = 22,
    Y_BOT = 118;
  function px(i) {
    return X0 + i * ((X1 - X0) / Math.max(1, series.length - 1));
  }
  function py(v) {
    return (
      Y_BOT -
      (((Number.isFinite(v) ? v : min) - min) / (max - min)) * (Y_BOT - Y_TOP)
    );
  }
  function points(key) {
    if (!key) return "";
    return series
      .map((p, i) => {
        const v = Number(p[key]);
        return `${px(i).toFixed(1)},${Math.max(Y_TOP, Math.min(Y_BOT, py(v))).toFixed(1)}`;
      })
      .join(" ");
  }
  function fmtY(v) {
    const abs = Math.abs(v);
    if (abs >= 1000000) return "$" + (v / 1000000).toFixed(1) + "M";
    if (abs >= 1000) return "$" + Math.round(v / 1000) + "K";
    return "$" + Math.round(v);
  }
  const midVal = (min + max) / 2;
  const yLabels = `<text class="spark-axis" x="44" y="${(Y_BOT + 4).toFixed(0)}" text-anchor="end">${esc(fmtY(min))}</text><text class="spark-axis" x="44" y="${(py(midVal) + 4).toFixed(0)}" text-anchor="end">${esc(fmtY(midVal))}</text><text class="spark-axis" x="44" y="${(Y_TOP + 4).toFixed(0)}" text-anchor="end">${esc(fmtY(max))}</text>`;
  const xLabels = series
    .map(
      (p, i) =>
        `<text class="spark-axis" x="${px(i).toFixed(0)}" y="136" text-anchor="middle">${esc(p.label || "")}</text>`,
    )
    .join("");
  const forecastLine = forecastKey
    ? `<polyline class="forecast" points="${points(forecastKey)}"/>`
    : "";
  const legend = ((opts && opts.legend) || []).map(([cls, label], n) => `<polyline class="${cls}" points="${X0 + n * 110},6 ${X0 + n * 110 + 16},6"/><text x="${X0 + n * 110 + 20}" y="9">${esc(label)}</text>`).join("");
  var svgStr = `<svg class="ytd-chart" viewBox="0 0 340 145" role="img" aria-label="YTD chart"><line x1="${X0}" y1="${Y_BOT}" x2="${X1}" y2="${Y_BOT}"/><line x1="${X0}" y1="${Y_TOP}" x2="${X0}" y2="${Y_BOT}"/>${legend}${yLabels}${forecastLine}<polyline class="actual" points="${points(actualKey)}"/>${xLabels}</svg>`;
  var sparkId = cacheChart(svgStr, "Chart");
  return (
    '<div class="ytd-chart-wrap chart-expandable" data-on-click="openCachedChart(\'' +
    sparkId +
    '\')" title="Click to expand"><div class="chart-expand-hint">&#x2922; Expand</div>' +
    svgStr +
    "</div>"
  );
}

export function ytdMetricCard(
  title,
  actual,
  forecast,
  series,
  actualKey,
  forecastKey,
  extra = "",
  forecastLabel = "Projected full year",
  sparkOptions = null,
  breakdown = "",
) {
  const isLastYear = !!ytdData?.summary?.is_last_year;
  const actualLabel = isLastYear ? `Actual (${ytdPeriodTargetYear()})` : "Actual YTD";
  return `<div class="ytd-metric"><h3>${esc(title)}</h3><div class="ytd-metric-values"><span><b>${ytdMoney(actual)}</b><small>${esc(actualLabel)}</small></span><span><b>${ytdMoney(forecast)}</b><small>${esc(forecastLabel)}</small></span></div>${ytdSparkline(series, actualKey, forecastKey, { ...(sparkOptions || {}), legend: [["actual", actualLabel], ...(forecastKey ? [["forecast", forecastLabel]] : [])] })}${breakdown ? `<div class="ytd-breakdown">${breakdown}</div>` : ""}${extra ? `<p class="small">${esc(extra)}</p>` : ""}</div>`;
}

export function renderYtdUploadPanel(enabled) {
  return `<div class="ytd-upload-panel"><input type="file" id="ytdUploadInput" accept=".csv,text/csv" style="display:none" data-on-change="handleYtdTransactionUpload(this)"><div data-help-section="actual_spending.import_transactions"><h3>Import transactions ${window.RPHelp?.sectionButtonHtml("actual_spending.import_transactions") || ""}</h3></div><div class="table-actions"><select id="ytdUploadMode"><option value="replace">Replace all</option><option value="incremental">Add without replacing</option></select><button class="btn primary" type="button" data-requires-app="1" data-on-click="clickElement('ytdUploadInput')">Preview &amp; import CSV</button><button class="btn" type="button" data-requires-app="1" data-on-click="downloadYtdTemplate()">Download Template</button>${enabled ? `<button class="btn" type="button" data-requires-app="1" data-on-click="deduplicateYtdTransactions()">Remove Duplicates</button>` : ""} ${enabled ? `<button class="btn danger" type="button" data-requires-app="1" data-on-click="deleteAllYtdTransactions()">Delete All</button>` : ""}</div></div>`;
}

export function renderYtdSummary() {
  const s = ytdData?.summary || { enabled: false };
  if (!s.enabled)
    return `<div class="section-note ytd-disabled" data-kind="state"><b>YTD tracking is not enabled yet.</b> Upload transactions to enable it.</div>`;
  const inv = s.investment_balance || {};
  const growthExtra = inv.actual_growth_available
    ? `Actual growth = mapped account current value − 12/31 prior-year balance. Investment rows use current holdings prices; non-investment rows use Current Value/Current Balance. Net investment cashflow is shown for diagnostics only.`
    : "Actual growth needs account setup rows with prior-year balances and either mapped holdings or current values.";
  const comp = s.cashflow_components || {};
  const spc = s.forecast?.spending_plan_components || {};
  const ldMakeup = (s.forecast?.large_discretionary_breakdown || []).map((i) => `${i.category} ${ytdMoney(i.amount)}`).join("; ");
  const spendingExtra = s.forecast?.spending_annual_plan
    ? `Expected YTD = annual plan ${ytdMoney(s.forecast.spending_annual_plan)} × year complete (${esc(s.ytd_days || 0)}/${esc(s.year_days || 365)}). Core: ${ytdMoney(spc.core_spending)}. Mortgage and RE Tax: ${ytdMoney(spc.mortgage_and_re_tax ?? spc.mortgage)} (mortgage ${ytdMoney(spc.mortgage_payment)}, RE tax ${ytdMoney(spc.real_estate_taxes)}, annual adjustment ${ytdPct(spc.real_estate_tax_annual_adjustment_pct)}). Large discretionary: ${ytdMoney(spc.large_discretionary)}${ldMakeup ? ` (${ldMakeup})` : ""}. Taxes paid to date (${ytdMoney(s.actual?.taxes)}) are included in actual spending and added to Expected YTD at their actual pace, since the plan inputs do not budget them.`
    : s.forecast?.spending_plan_benchmark
      ? `Current annual core-spending benchmark: ${ytdMoney(s.forecast.spending_plan_benchmark)}.`
      : "";
  const growthSeries = s.growth_series || [];
  const windowLabel = s.is_last_year
    ? `${ytdPeriodTargetYear()} full-year reporting window`
    : "YTD reporting window";
  const windowLine = `${esc(windowLabel)}: ${esc(s.ytd_start || "—")} – ${esc(s.through_date || "—")} · ${esc(s.transaction_count || 0)} transactions`;
  const spendingBreakdown = `<span>Includes income taxes <b>${ytdMoney(s.actual?.taxes)}</b></span><span>and real estate tax <b>${ytdMoney(s.actual?.real_estate_taxes)}</b></span>`;
  const incomeBreakdown = `<span>Earned <b>${ytdMoney(s.actual?.earned_income)}</b></span><span>Investment <b>${ytdMoney(s.actual?.investment_income)}</b></span><span>Note <b>${ytdMoney(comp.note_receivable_income)}</b></span><span>Other <b>${ytdMoney(comp.other_income)}</b></span>`;
  const growthBreakdown = `<span>Net investment cashflow <b>${ytdMoney(inv.net_ytd_investment_cashflow)}</b></span><span>diagnostic only</span>`;
  return `<p class="ytd-window-line">${windowLine}</p>${ytdBrokerWritebackLine(s.broker_writeback, s.current_year)}<div class="ytd-metric-grid">${ytdMetricCard("YTD spending", s.actual?.spending, s.forecast?.spending, s.series, "actual_spending", "forecast_spending", spendingExtra, "Expected YTD", null, spendingBreakdown)}${ytdMetricCard("YTD income", s.actual?.income, s.forecast?.income, s.series, "actual_income", "forecast_income", `Income categories only: ${(s.allowed_income_categories || []).join(", ") || "No income categories configured"}. Earned forecast remaining: ${ytdMoney(s.forecast?.earned_income_remaining)}. Note receivable included to date only: ${ytdMoney(comp.note_receivable_income)}. Investment/other income straight-lined: ${ytdMoney(s.forecast?.investment_income_annualized)} / ${ytdMoney(s.forecast?.other_income_annualized)}.`, "Projected full year", null, incomeBreakdown)}${ytdMetricCard("YTD growth", s.actual?.growth, inv.current_balance, growthSeries, "balance", null, growthExtra, "Current value", { scale: "range" }, growthBreakdown)}</div>`;
}

// Broker-file income written into these actuals (src/ytd_broker_writeback.py): said here, and removable from here.
export function ytdBrokerWritebackLine(w, year) {
  if (!w || (w.enabled !== false && !w.rows && !w.pending_rows)) return "";
  const btn = (label, arg) => `<button class="btn small" type="button" data-requires-app="1" data-on-click="setYtdBrokerWriteback(${arg})">${label}</button>`;
  const msg = w.enabled === false ? "Dividends and interest from imported broker files are not added to these actuals." : w.up_to_date ? `${w.rows} dividend and interest rows from imported broker files (tagged "broker file") are in these actuals: ${ytdMoney((w.income_by_year || {})[String(year)] || 0)} in ${year}.` : "The dividend and interest rows from imported broker files are out of date.";
  return `<p class="small ytd-broker-writeback" data-kind="state">${esc(msg + (w.unmapped?.length ? ` Not included: ${w.unmapped.join(", ")} (no Investment account in Account setup is mapped to it).` : ""))} ${w.enabled === false ? btn("Add them", "true") : (w.up_to_date ? "" : btn("Update", "null")) + btn("Remove them", "false")}</p>`;
}
export async function setYtdBrokerWriteback(on) {
  try { await api("/api/ytd/broker-writeback", { method: "POST", body: JSON.stringify(on === null ? {} : { enabled: on }) }); await loadYtdStatus(); markBuildStale(); renderMain(); } catch (e) { showFailure("Could not change the broker-file income rows.", "Reload the page and try again.", e); }
}

export function renderYtdTransactions() {
  if (ytdDuplicateGroups) return renderYtdDuplicateReview();
  const enabled = !!ytdData?.summary?.enabled;
  if (!enabled)
    return `<div class="ytd-disabled-table"><h3>Transactions</h3><p class="small" data-kind="state">Upload a transaction CSV to enable the compact table.</p></div>`;
  const tx = ytdFilteredTxns();
  const total = tx.length;
  const periodHasAnyTx = ytdTxnsForPeriod().length > 0;
  const emptyMessage = periodHasAnyTx
    ? "No transactions match the current filters."
    : ytdData?.summary?.is_last_year
      ? `No transactions from ${ytdPeriodTargetYear()} — please import.`
      : `No transactions from ${ytdPeriodTargetYear()} yet — please import.`;
  const boundaries = ytdTxPageBoundaries(tx);
  const pages = boundaries
    ? boundaries.length
    : Math.max(1, Math.ceil(total / YTD_TX_PAGE_SIZE));
  if (ytdTxPage >= pages) ytdTxPage = pages - 1;
  if (ytdTxPage < 0) ytdTxPage = 0;
  let start, end, pageRows;
  if (boundaries) {
    const b = boundaries[ytdTxPage] || { start: 0, end: total };
    start = b.start;
    end = b.end;
    pageRows = tx.slice(start, end);
  } else {
    start = ytdTxPage * YTD_TX_PAGE_SIZE;
    pageRows = tx.slice(start, start + YTD_TX_PAGE_SIZE);
    end = start + pageRows.length;
  }
  const firstDate = pageRows.length ? pageRows[0].r.Date : "";
  const lastDate = pageRows.length ? pageRows[pageRows.length - 1].r.Date : "";
  const totals = ytdTxnTotals(tx);
  const pagerHtml = ytdTxnPager(total, start, end, pages, firstDate, lastDate, totals);
  const pagerBottomHtml = ytdTxnPager(total, start, end, pages, firstDate, lastDate, totals, true);
  return `<div class="holdings ytd-section" data-help-section="actual_spending.transactions">${ytdExistingDatalistsHtml()}<h3 class="group-title">Transactions ${window.RPHelp?.sectionButtonHtml("actual_spending.transactions") || ""}</h3><div class="table-actions"><input class="search" data-focus-key="ytd:tx-search" style="max-width:260px" placeholder="Search transactions..." value="${esc(ytdTxSearch)}" data-on-input="setYtdTxSearch(this.value)"><select data-focus-key="ytd:category-filter" data-on-change="setYtdCategoryFilter(this.value)"><option value="">All categories</option>${ytdFilterOptions("Category").replace(`value=\"${esc(ytdCategoryFilter)}\"`, `value=\"${esc(ytdCategoryFilter)}\" selected`)}</select><select data-on-change="setYtdAccountFilter(this.value)"><option value="">All accounts</option>${ytdFilterOptions("Account").replace(`value=\"${esc(ytdAccountFilter)}\"`, `value=\"${esc(ytdAccountFilter)}\" selected`)}</select><button class="btn" type="button" data-on-click="addYtdTxn()">Add transaction</button><button class="btn primary" id="ytdSaveTransactionsBtn" type="button" ${ytdTransactionsChanged ? "" : "disabled"} data-on-click="saveYtdTransactions()">Save transaction edits</button><button class="btn col-group-toggle" type="button" data-on-click="toggleYtdTxCols()">${ytdTxColsCollapsed ? "Show all columns" : "Hide extra columns"}</button></div>${pagerHtml}<div class="lot-table-wrap ytd-table-wrap ytd-tx-table-wrap pinned-col${ytdTxColsCollapsed ? " cols-collapsed" : ""}"><table class="lot-table ytd-tx-table"><thead><tr>${ytdHeader("Date", "Date")}${ytdHeader("Merchant", "Merchant")}${ytdHeader("Category", "Category")}${ytdHeader("Account", "Account")}${ytdHeader("Amount", "Amount")}<th data-col-group="extra">Statement</th><th data-col-group="extra">Notes</th><th data-col-group="extra">Tags</th><th data-col-group="extra">Owner</th><th></th></tr></thead><tbody>${pageRows.map(({ r, i }) => `<tr><td class="ytd-date-cell"><input class="ytd-date-input" value="${esc(r.Date || "")}" data-on-input="updateYtdTxn(${i},'Date',this.value)"></td><td>${ytdSelectFieldHtml(i, "Merchant", r.Merchant)}</td><td>${ytdSelectFieldHtml(i, "Category", r.Category)}</td><td>${ytdSelectFieldHtml(i, "Account", r.Account)}</td><td class="ytd-amount-cell"><input class="ytd-amount-input${ytdAmountIsNegative(r.Amount) ? " ytd-negative-amount" : ""}" value="${esc(ytdTxnMoneyDisplay(r.Amount))}" data-on-focus="focusYtdTxnAmount(this)" data-on-input="updateYtdTxnAmount(${i},this)" data-on-blur="blurYtdTxnAmount(${i},this)"></td><td data-col-group="extra"><input value="${esc(r["Original Statement"] || "")}" data-on-input="updateYtdTxn(${i},'Original Statement',this.value)"></td><td data-col-group="extra"><input value="${esc(r.Notes || "")}" data-on-input="updateYtdTxn(${i},'Notes',this.value)"></td><td data-col-group="extra"><input value="${esc(r.Tags || "")}" data-on-input="updateYtdTxn(${i},'Tags',this.value)"></td><td data-col-group="extra"><input value="${esc(r.Owner || "")}" data-on-input="updateYtdTxn(${i},'Owner',this.value)"></td><td>${deleteIconBtn(`deleteYtdTxn(${i})`)}</td></tr>`).join("") || `<tr><td colspan="10"><span class="small">${esc(emptyMessage)}</span></td></tr>`}</tbody></table></div>${pagerBottomHtml}</div>`;
}

export function ytdBlendEnabledRow() {
  return rows.find(
    (r) =>
      r.section === "Cashflow" &&
      norm(r.subsection) === "spending" &&
      norm(r.label) === "ytd_blend_enabled",
  );
}

export function ytdBlendToggleHtml() {
  if (!ytdData?.summary?.enabled) return "";
  const row = ytdBlendEnabledRow();
  if (!row) return "";
  const val = String(valOf(row) || "TRUE").toUpperCase();
  const on = val === "TRUE" || val === "YES";
  const dirtyHere = dirty.has(row.row_index);
  return `<div class="section-note${on ? "" : " warn"}"><b>Blend real YTD actuals into this plan's current-year projection:</b> ${on ? "On (recommended) — the current-year Net Worth/Cash Flow projection blends real spending/income tracked below into the remainder of this year." : "Off — this plan is modeled as fully hypothetical for the current year; real activity tracked below is not blended in."} <select data-on-change="editValue(${row.row_index},this.value,this);renderMain()"><option value="TRUE" ${on ? "selected" : ""}>On (recommended)</option><option value="FALSE" ${on ? "" : "selected"}>Off (fully hypothetical)</option></select>${dirtyHere ? ' <span class="badge dirty">Edited — Save Changes to apply</span>' : ""}</div>`;
}

export function renderYtdTracking() {
  const enabled = !!ytdData?.summary?.enabled;
  return `<div class="holdings ytd-tracking"><h3 class="group-title">YTD spending and growth progress</h3>${enabled ? ytdActualsPeriodToggleHtml("tracking") : ""}${ytdBlendToggleHtml()}${renderYtdUploadPanel(enabled)}${renderYtdSummary()}</div>${renderYtdTransactions()}${renderYtdAccounts()}`;
}

export function renderYtdTransactionsStep() {
  const enabled = !!ytdData?.summary?.enabled;
  return `<div class="holdings ytd-tracking" data-help-section="actual_spending.income_expense"><h3 class="group-title">Income &amp; Expense Transactions ${window.RPHelp?.sectionButtonHtml("actual_spending.income_expense") || ""}</h3><div class="section-note" data-kind="state"><b>Step 1 of 2 — Import transactions here.</b> Then assign categories in <a href="#" data-on-click="navigateTo('spending_core');return false">Spending Categories</a> (step 2).</div>${enabled ? ytdActualsPeriodToggleHtml("transactions_step") : ""}${ytdBlendToggleHtml()}${renderYtdUploadPanel(enabled)}${renderYtdTransactions()}${renderYtdAccounts()}</div>`;
}

export function deduplicateYtdTransactions() {
  if (!ytdData || !ytdData.transactions) {
    showMessage("No transactions loaded.");
    return;
  }
  const txns = ytdData.transactions;
  const keyFn = (r) =>
    [r.Date, r.Merchant, String(r.Amount || ""), r.Account, r.Category].join(
      "\x1f",
    );
  const groupMap = new Map();
  txns.forEach((r, i) => {
    const k = keyFn(r);
    if (!groupMap.has(k)) groupMap.set(k, []);
    groupMap.get(k).push(i);
  });
  const groups = [...groupMap.values()].filter((g) => g.length > 1);
  if (!groups.length) {
    showMessage("No duplicate transactions found.");
    return;
  }
  ytdDuplicateGroups = groups;
  ytdDuplicateSelected = new Set();
  groups.forEach((g) => g.slice(1).forEach((i) => ytdDuplicateSelected.add(i)));
  renderMain();
}

export function ytdUpdateDedupDeleteBtn() {
  const btn = document.querySelector(".ytd-dedup-delete-btn");
  if (btn)
    btn.textContent = ytdDuplicateSelected.size
      ? "Delete " + ytdDuplicateSelected.size + " selected"
      : "Delete Selected";
}

export function ytdToggleDuplicateSelect(i) {
  if (ytdDuplicateSelected.has(i)) ytdDuplicateSelected.delete(i);
  else ytdDuplicateSelected.add(i);
  const sel = ytdDuplicateSelected.has(i);
  const row = document.querySelector('tr[data-ytd-dup-row="' + i + '"]');
  if (row) {
    row.classList.toggle("ytd-dedup-sel-row", sel);
    const cb = row.querySelector("input[type=checkbox]");
    if (cb) cb.checked = sel;
    const gi = row.dataset.ytdDupGidx;
    const group = ytdDuplicateGroups && ytdDuplicateGroups[gi];
    if (group) {
      const allSel = group.every((idx) => ytdDuplicateSelected.has(idx));
      const ghdr = document.querySelector('tr[data-ytd-dup-ghdr="' + gi + '"]');
      if (ghdr) {
        const gcb = ghdr.querySelector("input[type=checkbox]");
        if (gcb) gcb.checked = allSel;
      }
    }
  }
  ytdUpdateDedupDeleteBtn();
}

export function ytdToggleDuplicateGroup(gi, checked) {
  const group = ytdDuplicateGroups && ytdDuplicateGroups[gi];
  if (!group) return;
  group.forEach((i) => {
    if (checked) ytdDuplicateSelected.add(i);
    else ytdDuplicateSelected.delete(i);
    const row = document.querySelector('tr[data-ytd-dup-row="' + i + '"]');
    if (row) {
      row.classList.toggle("ytd-dedup-sel-row", checked);
      const cb = row.querySelector("input[type=checkbox]");
      if (cb) cb.checked = checked;
    }
  });
  ytdUpdateDedupDeleteBtn();
}

export function ytdSelectAllDuplicates() {
  if (ytdDuplicateGroups)
    ytdDuplicateGroups.forEach((g) =>
      g.slice(1).forEach((i) => ytdDuplicateSelected.add(i)),
    );
  renderMain();
}

export function ytdDeleteSelectedDuplicates() {
  if (!ytdDuplicateSelected.size) {
    showMessage("No rows selected for deletion.");
    return;
  }
  const sorted = [...ytdDuplicateSelected].sort((a, b) => b - a);
  sorted.forEach((i) => ytdData.transactions.splice(i, 1));
  markYtdTransactionsDirty();
  ytdDuplicateGroups = null;
  ytdDuplicateSelected = new Set();
  renderMain();
  showMessage(
    sorted.length +
      " duplicate transaction" +
      (sorted.length === 1 ? "" : "s") +
      " removed. Save to persist.",
  );
}

export function ytdCancelDedup() {
  ytdDuplicateGroups = null;
  ytdDuplicateSelected = new Set();
  renderMain();
}

export function renderYtdDuplicateReview() {
  const groups = ytdDuplicateGroups || [];
  const txns = (ytdData && ytdData.transactions) || [];
  let html = '<div class="holdings ytd-section">';
  html +=
    '<h3 class="group-title">Review Duplicates — ' +
    groups.length +
    " group" +
    (groups.length === 1 ? "" : "s") +
    "</h3>";
  html +=
    '<p class="small" data-kind="warn">Dup rows are pre-checked for deletion; uncheck any to keep.</p>';
  html += '<div class="table-actions">';
  html +=
    '<button class="btn danger ytd-dedup-delete-btn" type="button" data-on-click="ytdDeleteSelectedDuplicates()">' +
    (ytdDuplicateSelected.size
      ? "Delete " + ytdDuplicateSelected.size + " selected"
      : "Delete Selected") +
    "</button>";
  html +=
    ' <button class="btn" type="button" data-on-click="ytdSelectAllDuplicates()">Re-select defaults</button>';
  html +=
    ' <button class="btn" type="button" data-on-click="ytdCancelDedup()">Cancel</button>';
  html += "</div>";
  html +=
    '<div class="lot-table-wrap ytd-dedup-wrap"><table class="lot-table ytd-dedup-table"><thead><tr><th></th><th>Date</th><th>Merchant</th><th>Category</th><th>Account</th><th>Amount</th><th>Statement</th></tr></thead><tbody>';
  groups.forEach((group, gi) => {
    const allSel = group.every((i) => ytdDuplicateSelected.has(i));
    html +=
      '<tr class="ytd-dedup-group-hdr" data-ytd-dup-ghdr="' +
      gi +
      '"><td colspan="7"><label style="cursor:pointer;display:flex;align-items:center;gap:6px"><input type="checkbox" ' +
      (allSel ? "checked" : "") +
      ' data-on-change="ytdToggleDuplicateGroup(' +
      gi +
      ',this.checked)"> <b>Group ' +
      (gi + 1) +
      "</b> — " +
      group.length +
      " rows</label></td></tr>";
    group.forEach((i, rowIdx) => {
      const r = txns[i] || {};
      const sel = ytdDuplicateSelected.has(i);
      html +=
        '<tr class="' +
        (sel ? "ytd-dedup-sel-row " : "") +
        (rowIdx === 0 ? "ytd-dedup-orig" : "") +
        '" data-ytd-dup-row="' +
        i +
        '" data-ytd-dup-gidx="' +
        gi +
        '"><td><label style="cursor:pointer;display:flex;align-items:center;gap:4px"><input type="checkbox" ' +
        (sel ? "checked" : "") +
        ' data-on-change="ytdToggleDuplicateSelect(' +
        i +
        ')">' +
        (rowIdx === 0
          ? '<span class="badge ok">Keep</span>'
          : '<span class="badge bad">Dup</span>') +
        "</label></td><td>" +
        esc(r.Date || "") +
        "</td><td>" +
        esc(r.Merchant || "") +
        "</td><td>" +
        esc(r.Category || "") +
        "</td><td>" +
        esc(r.Account || "") +
        '</td><td class="ytd-amount-cell">' +
        esc(ytdTxnMoneyDisplay(r.Amount)) +
        "</td><td>" +
        esc(r["Original Statement"] || "") +
        "</td></tr>";
    });
    html += '<tr class="ytd-dedup-spacer"><td colspan="7"></td></tr>';
  });
  html += "</tbody></table></div></div>";
  return html;
}

export async function fetchText(path) {
  if (window.RetirementApiClient) {
    window.RetirementApiClient.setBase(apiBase || "");
    return await window.RetirementApiClient.text(path);
  }
  const res = await fetch(apiUrl(path), { cache: "no-store" });
  if (!res.ok) throw new Error(await res.text());
  return await res.text();
}

// -- HSA schedule per-year override table --------------------------------
// client_hsa_schedule.csv (year, optimizer_amount, override_amount, locked,
// note) round-trips through /api/hsa-schedule (loadHsaScheduleFromCsv on
// load, saveHsaSchedule as part of saveAll), mirroring
// ensureLiabilityRows/serializeLiabilities/saveLiabilities above exactly.
//
// The `optimizer_amount` column has no automatic writer yet: the schedule
// search itself (rerun_optimizer / build_schedule in src/hsa_schedule.py) is
// fully built but not wired into the projection pipeline -- it needs full
// per-year projection rows for tax context, which only exist after a
// projection runs, and that projection is what would consume the schedule's
// own output. That two-pass sequencing is real, separate engine work, not
// done here. What *does* work end-to-end: enter an amount in "Override" for
// a year, save (or just Build Reports), and `resolve_year_amount`'s
// precedence ladder (override > locked > optimizer > mode) makes that year's
// HSA draw exactly what you typed -- "Locked" has nothing to pin until a
// year has an `optimizer_amount`, so it is a no-op until the search exists.

let hsaScheduleRows = null;
let hsaScheduleChanged = false;
// 'feasible' | 'feasible_with_surplus' | 'infeasible' | null. null means "not
// computed yet": nothing here calls schedule_feasibility() over a wire, so
// the badge stays in a neutral "not yet computed" state until a later task
// wires a real round trip and stores the verdict here.
let hsaScheduleFeasibilityVerdict = null;

export function ensureHsaScheduleRows() {
  if (!hsaScheduleRows) hsaScheduleRows = [];
  return hsaScheduleRows;
}

const HSA_SCHEDULE_HEADER = [
  "year",
  "optimizer_amount",
  "override_amount",
  "locked",
  "note",
];

// Hydrates hsaScheduleRows from client_hsa_schedule.csv text fetched on plan
// load -- previously nothing did this, so the table always started empty
// and any prior save was invisible on reload even after saveHsaSchedule()
// existed to write one.
export function loadHsaScheduleFromCsv(text) {
  const table = parseCsvTable(text);
  const dataRows = table.length && /year/i.test(String(table[0][0] || ""))
    ? table.slice(1)
    : table;
  hsaScheduleRows = dataRows
    .filter((r) => String(r[0] ?? "").trim() !== "")
    .map((r) => ({
      year: Number(r[0]) || 0,
      optimizer_amount: r[1] === undefined || r[1] === "" ? null : Number(r[1]),
      override_amount: r[2] === undefined || r[2] === "" ? null : Number(r[2]),
      locked: /^(true|1|yes)$/i.test(String(r[3] ?? "")),
      note: String(r[4] ?? ""),
    }));
  hsaScheduleChanged = false;
}

export function serializeHsaSchedule() {
  const rows = ensureHsaScheduleRows();
  const lines = [HSA_SCHEDULE_HEADER.map(csvEscape).join(",")];
  rows.forEach((r) =>
    lines.push(
      [
        r.year,
        r.optimizer_amount ?? "",
        r.override_amount ?? "",
        r.locked ? "TRUE" : "FALSE",
        r.note ?? "",
      ]
        .map(csvEscape)
        .join(","),
    ),
  );
  return lines.join("\n") + "\n";
}

export async function saveHsaSchedule() {
  if (!hsaScheduleChanged) return { updated: 0 };
  const content = serializeHsaSchedule();
  const res = await fetch(apiUrl("/api/hsa-schedule"), {
    method: "POST",
    headers: { "Content-Type": "text/plain", "X-CSRF-Token": window.csrfToken || "" },
    body: content,
  });
  if (!res.ok) throw new Error(await res.text());
  hsaScheduleChanged = false;
  return { updated: 1 };
}

export function markHsaScheduleDirty() {
  hsaScheduleChanged = true;
}

export function addHsaScheduleYear() {
  const rows = ensureHsaScheduleRows();
  const lastYear = rows.length
    ? Math.max(...rows.map((r) => Number(r.year) || 0))
    : new Date().getFullYear();
  rows.push({
    year: rows.length ? lastYear + 1 : lastYear,
    optimizer_amount: null,
    override_amount: null,
    locked: false,
    note: "",
  });
  markHsaScheduleDirty();
  renderMain();
}

export async function deleteHsaScheduleYear(i) {
  if (
    !(await showInAppConfirm("This cannot be undone.", {
      title: "Delete Schedule Year",
      confirmLabel: "Delete",
      variant: "danger",
    }))
  )
    return;
  ensureHsaScheduleRows().splice(i, 1);
  markHsaScheduleDirty();
  renderMain();
}

export function updateHsaScheduleOverride(i, val) {
  const rows = ensureHsaScheduleRows();
  if (!rows[i]) return;
  const raw = String(val ?? "").trim();
  const n = Number(raw.replace(/[$,]/g, ""));
  rows[i].override_amount = raw === "" || !Number.isFinite(n) ? null : n;
  markHsaScheduleDirty();
}

export function toggleHsaScheduleLock(i, checked) {
  const rows = ensureHsaScheduleRows();
  if (!rows[i]) return;
  rows[i].locked = !!checked;
  markHsaScheduleDirty();
}

export function updateHsaScheduleNote(i, val) {
  const rows = ensureHsaScheduleRows();
  if (!rows[i]) return;
  rows[i].note = String(val ?? "");
  markHsaScheduleDirty();
}

export function hsaScheduleAmountDisplay(v) {
  const n = Number(v);
  return Number.isFinite(n) ? ytdMoney(n) : "";
}

export function hsaScheduleFeasibilityLabel(v) {
  return (
    {
      feasible: "Feasible",
      feasible_with_surplus: "Feasible (surplus)",
      infeasible: "Infeasible",
    }[v] || "Not yet computed"
  );
}

export function renderHsaSchedule() {
  const rows = ensureHsaScheduleRows();
  const verdict = hsaScheduleFeasibilityVerdict;
  const badge =
    `<span class="hsa-schedule-feasibility${verdict ? " " + esc(String(verdict).replace(/_/g, "-")) : " unknown"}">` +
    `${esc(hsaScheduleFeasibilityLabel(verdict))}</span>`;
  let html =
    `<div class="hsa-schedule" data-help-section="strategy_optimize.hsa_schedule"><h3 class="group-title">HSA Withdrawal Schedule</h3>` +
    `<div class="table-actions">${badge}<button class="btn" type="button" data-on-click="addHsaScheduleYear()">Add Year</button></div>`;
  if (!rows.length) {
    html +=
      `<div class="section-note small" data-kind="state">No schedule years yet. Click "Add Year" to add one.</div></div>`;
    return html;
  }
  html +=
    `<div class="hsa-schedule-table-wrap"><table class="hsa-schedule-table"><thead><tr>` +
    `<th>Year</th><th>Optimizer</th><th>Override</th><th>Locked</th><th>Note</th><th>Actions</th>` +
    `</tr></thead><tbody>`;
  rows.forEach((r, i) => {
    const locked = !!r.locked;
    html +=
      `<tr>` +
      `<td data-label="Year">${esc(r.year ?? "")}</td>` +
      `<td data-label="Optimizer"><span class="hsa-optimizer-amount">${esc(hsaScheduleAmountDisplay(r.optimizer_amount))}</span></td>` +
      `<td data-label="Override"><input class="hsa-override-amount" type="text" value="${esc(r.override_amount ?? "")}" placeholder="—" data-on-input="updateHsaScheduleOverride(${i},this.value)"></td>` +
      `<td data-label="Locked"><input type="checkbox" class="hsa-schedule-locked" ${locked ? "checked" : ""} data-on-change="toggleHsaScheduleLock(${i},this.checked)"></td>` +
      `<td data-label="Note"><input type="text" class="hsa-schedule-note" value="${esc(r.note ?? "")}" data-on-input="updateHsaScheduleNote(${i},this.value)"></td>` +
      `<td data-label="Actions">${deleteIconBtn(`deleteHsaScheduleYear(${i})`)}</td>` +
      `</tr>`;
  });
  html += `</tbody></table></div></div>`;
  return html;
}

// Every export above is also on window for callers that still use bare globals (W3-02 removes entries as
// callers move to import). The markup reaches actions through the action registry at the end of the file.
Object.assign(window, {
  normalizeYtdActualsPeriod,
  selectedSpendingYear,
  readYtdActualsPeriod,
  setYtdActualsPeriod,
  ytdActualsPeriodToggleHtml,
  cacheChart,
  openCachedChart,
  csvEscape,
  serializeLiabilities,
  saveLiabilities,
  ytdMoney,
  focusYtdTxnAmount,
  blurYtdTxnAmount,
  addYtdTxn,
  saveYtdTransactions,
  importPreviewList,
  ytdImportPreviewMessage,
  handleYtdTransactionUpload,
  deleteAllYtdTransactions,
  ytdFilterOptions,
  ytdFirstExistingValue,
  resetYtdTxnPage,
  setYtdTxnPage,
  ytdTxnPager,
  ytdTxnTotals,
  ytdTxnTotalsHtml,
  renderYtdSummary,
  renderYtdTransactions,
  renderYtdTracking,
  renderYtdTransactionsStep,
  renderHsaSchedule,
  loadHsaScheduleFromCsv,
  saveHsaSchedule,
});
// These filters are dashboard.js state; bare assignments reach its window accessors (and the census sees them).
export function setYtdTxSearch(v) { ytdTxSearch = v; resetYtdTxnPage(); renderMain(); }
export function setYtdCategoryFilter(v) { ytdCategoryFilter = v; resetYtdTxnPage(); renderMain(); }
export function setYtdAccountFilter(v) { ytdAccountFilter = v; resetYtdTxnPage(); renderMain(); }
export function toggleYtdTxCols() { ytdTxColsCollapsed = !ytdTxColsCollapsed; renderMain(); }
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { addHsaScheduleYear, addYtdTxn, blurYtdTxnAmount, deduplicateYtdTransactions,
  deleteAllYtdTransactions, deleteHsaScheduleYear, deleteYtdTxn, downloadYtdTemplate, focusYtdTxnAmount, handleYtdTransactionUpload, openCachedChart,
  saveYtdTransactions, setYtdAccountFilter, setYtdBrokerWriteback, setYtdActualsPeriod, setYtdCategoryFilter, setYtdSort, setYtdTxnPage, setYtdTxSearch, toggleHsaScheduleLock,
  toggleYtdTxCols, updateHsaScheduleNote, updateHsaScheduleOverride, updateYtdTxnAmount, ytdCancelDedup, ytdDeleteSelectedDuplicates, ytdSelectAllDuplicates,
  ytdToggleDuplicateGroup, ytdToggleDuplicateSelect, navigateTo: (...a) => window.navigateTo(...a), renderMain: (...a) => window.renderMain(...a) });
