// Every rendered input has a help control (system review 2026-11-28, Wave 2 exit criterion,
// R1128-UX-01). Visits every nav step on the fictional e2e plan and checks each visible input,
// select and textarea in the centre pane, custom panels included.
//
// An input has help when one of these holds:
// - it sits in a plan field (`.field[id^="field-"]`): focus shows that field's help, and the
//   row has its "i" button;
// - it sits in a help section (`[data-help-section]`) that shows its "?" button
//   (`[data-help-section-btn]`), or in a container that carries its own help opener
//   (`[aria-controls="helpPanel"]`) for the controls inside it (`[data-help-scope]`).
import { test, expect } from './fixtures.js';
import { ensureWorkbookBuilt, openCurrentPlan } from './helpers.js';

test('every rendered input on every step has a help control', async ({ page }) => {
  // Built-only panels (Results Explorer tools, strategy levers) render inputs only after a build, so
  // build first: the check must not depend on whether another spec built on this worker.
  test.setTimeout(420_000);
  await openCurrentPlan(page);
  await ensureWorkbookBuilt(page);
  const stepIds = await page.locator('[data-step-id]').evaluateAll((els) =>
    [...new Set(els.map((el) => el.getAttribute('data-step-id')))],
  );
  expect(stepIds.length).toBeGreaterThan(10);

  const missing = [];
  let checked = 0;
  for (const stepId of stepIds) {
    await page.evaluate((id) => window.setStep(id), stepId);
    await expect(page.locator('#mainPane')).not.toBeEmpty();
    // Open every collapsed section so controls inside closed <details> are checked too.
    await page.evaluate(() => document.querySelectorAll('#mainPane details:not([open])').forEach((d) => { d.open = true; }));
    const result = await page.evaluate(() => {
      const visible = (el) => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
      const hasHelp = (el) => {
        if (el.closest('.field[id^="field-"]')) return true;
        const sec = el.closest('[data-help-section]');
        if (sec && sec.querySelector('[data-help-section-btn]')) return true;
        const scope = el.closest('[data-help-scope]');
        return !!(scope && scope.querySelector('[aria-controls="helpPanel"]'));
      };
      const out = { checked: 0, missing: [] };
      for (const el of document.querySelectorAll('#mainPane input, #mainPane select, #mainPane textarea')) {
        if (el.type === 'hidden' || !visible(el)) continue;
        out.checked += 1;
        if (!hasHelp(el)) {
          const name = el.getAttribute('aria-label') || el.id || el.name || el.getAttribute('placeholder') || el.outerHTML.slice(0, 80);
          out.missing.push(name);
        }
      }
      return out;
    });
    checked += result.checked;
    for (const name of result.missing) missing.push(`${stepId}: ${name}`);
  }
  expect(checked).toBeGreaterThan(50);
  expect(missing, `inputs without a help control:\n${missing.join('\n')}`).toEqual([]);
});
