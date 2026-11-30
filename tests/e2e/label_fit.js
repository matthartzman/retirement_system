// Label fit (owner requests 2026-11-30): a field's help "i" never sits on a line of its own, and labels should not
// wrap. Shared by the Planner, Admin app and gateway specs. Measures the rendered page (no source text):
// - detached: a visible help "i" whose box does not share a line with any line of its label's text;
// - wrapped: a visible field label whose text takes more than one line (checkbox and radio sentences excluded).
export async function measureLabels(page, root = 'body') {
  return page.evaluate((rootSel) => {
    const rootEl = document.querySelector(rootSel) || document.body;
    const visible = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden'; };
    // One entry per rendered line of the label's own text (text inside buttons such as the "i", and inside form controls, is skipped).
    const textLines = (label) => {
      const out = [];
      const walker = document.createTreeWalker(label, NodeFilter.SHOW_TEXT, {
        acceptNode: (n) => (n.parentElement.closest('button, output, select, textarea') || !n.textContent.trim() ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
      });
      for (let n = walker.nextNode(); n; n = walker.nextNode()) {
        const range = document.createRange();
        range.selectNodeContents(n);
        for (const q of range.getClientRects()) {
          if (q.width < 1) continue;
          if (!out.some((l) => Math.abs(l.top - q.top) < 4)) out.push({ top: q.top, bottom: q.bottom });
        }
      }
      return out;
    };
    const name = (label) => label.textContent.replace(/\s+/g, ' ').trim().slice(0, 60);
    const wrapped = [];
    const detached = [];
    let labels = 0;
    for (const label of rootEl.querySelectorAll('label')) {
      if (!visible(label) || !name(label) || label.querySelector('input[type=checkbox],input[type=radio]')) continue;
      labels += 1;
      if (textLines(label).length > 1) wrapped.push(name(label));
    }
    for (const btn of rootEl.querySelectorAll('button.field-info-i')) {
      if (!visible(btn)) continue;
      const label = btn.closest('label') || (btn.parentElement && btn.parentElement.querySelector('label'));
      if (!label) continue;
      const b = btn.getBoundingClientRect();
      const mid = (b.top + b.bottom) / 2;
      if (!textLines(label).some((l) => mid >= l.top - 2 && mid <= l.bottom + 2)) detached.push(name(label));
    }
    return { labels, wrapped, detached };
  }, root);
}
