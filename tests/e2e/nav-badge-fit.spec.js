// Left-nav badge fit at 1440, 1181 and 375 px (R1214-UX-06, W3-03). The renamed status words ("Out of date") and the
// second over-budget badge must not squeeze a step name. Two cases are forced onto the real nav buttons:
//  - one tag: the longest state word on its own, or a "Needs your action" tag on its own. The row stays on one line
//    and the name keeps at least MIN_TITLE_PX;
//  - several tags: a state word plus the tag (Actual Spending also over budget). The tags drop under the name, so the
//    row grows by at most one line and the name is not squeezed at all.
// Every group gets a missing count plus the tag and must not wrap.
import { test, expect } from './fixtures.js';
import { openCurrentPlan, waitForPlanSettled } from './helpers.js';

const MIN_TITLE_PX = 56; // about six letters: the name is cut with an ellipsis, never reduced to a stub
const ONE_LINE_PX = 9; // a badge taller than the text adds a few px; a wrapped line adds 14 or more
const REPORT_STEPS = ['review', 'build_impact', 'detailed_results', 'reports_and_review'];

for (const [width, height] of [[1440, 900], [1181, 900], [375, 812]]) {
  test(`nav badges fit at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await openCurrentPlan(page);
    await waitForPlanSettled(page);
    if (width <= 1180) await page.locator('#navToggleBtn').click();
    await page.evaluate(() => document.querySelectorAll('#steps details.nav-group').forEach((g) => { g.open = true; }));

    const rows = '#steps .stepbtn, #steps .nav-group-summary';
    const measure = () => page.evaluate((sel) => [...document.querySelectorAll(sel)].map((el) => {
      const title = el.querySelector('.step-title');
      return { name: (el.querySelector('.step-title, .nav-group-name') || el).textContent.trim().slice(0, 30),
        height: Math.round(el.getBoundingClientRect().height), title: title ? Math.round(title.getBoundingClientRect().width) : null };
    }), rows);
    const force = (several) => page.evaluate(async ({ several, reportSteps }) => {
      // The badge helpers are module exports, not window globals (window-globals ceiling).
      const { stepBadgeHtml, missingBadgeHtml } = await import(new URL('js/dashboard_decomp_step_stats.js', document.baseURI).href);
      const tag = '<span class="nav-badge nav-badge--warn at-group"><span aria-hidden="true">! 12</span><span class="sr-only">x</span></span>';
      document.querySelectorAll('#steps .stepbtn').forEach((b) => {
        const id = b.dataset.stepId;
        b.querySelector('.step-tags')?.remove();
        const cell = document.createElement('span');
        cell.className = 'step-tags';
        b.appendChild(cell);
        const state = id === 'actual_spending' ? { edited: 1, overBudget: several } : reportSteps.includes(id) ? { stale: true } : { edited: 1 };
        cell.innerHTML = stepBadgeHtml(state) + (several ? tag : '');
      });
      document.querySelectorAll('#steps .nav-group-name').forEach((n) => {
        n.querySelectorAll('.badge, .nav-badge').forEach((x) => x.remove());
        n.insertAdjacentHTML('beforeend', missingBadgeHtml(12) + tag);
      });
    }, { several, reportSteps: REPORT_STEPS });
    const grew = (after, before, limit) => after.filter((a, i) => a.height > before[i].height + limit)
      .map((a) => `${a.name} (${before[after.indexOf(a)].height} -> ${a.height})`);
    const cramped = (after, min) => after.filter((a) => a.title !== null && a.title < min).map((a) => `${a.name}: ${a.title}px`);

    const before = await measure();
    await force(false);
    const one = await measure();
    const steps = (list) => list.map((a, i) => ({ ...a, i })).filter((a) => a.title !== null);
    expect(grew(one, before, ONE_LINE_PX), `rows that wrap with one tag at ${width}px`).toEqual([]);
    expect(cramped(one, MIN_TITLE_PX), `names under ${MIN_TITLE_PX}px with one tag at ${width}px`).toEqual([]);

    await force(true);
    const many = await measure();
    const stepRows = steps(many);
    const stepGrowth = stepRows.filter((a) => a.height > before[a.i].height + 28).map((a) => a.name);
    expect(stepGrowth, `step rows taller than one extra line at ${width}px`).toEqual([]);
    expect(cramped(many, 100), `names squeezed beside several tags at ${width}px`).toEqual([]);
    const groupRows = many.map((a, i) => ({ ...a, i })).filter((a) => a.title === null);
    expect(groupRows.filter((a) => a.height > before[a.i].height + ONE_LINE_PX).map((a) => a.name), `group rows that wrap at ${width}px`).toEqual([]);
  });
}
