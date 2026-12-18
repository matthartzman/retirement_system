// Item #330 (data-conditional auto-off): while a feature that switches itself off without data
// is off, no screen but Plan Features mentions it -- not the left nav, not a page, not a section,
// not a "turn it on" note, not the help pane, not the notice tray. Turning one on brings its screens
// back and shows the warning that it switches itself off again at the next build without data.
//
// The check walks every page the nav shows with the four auto-off features off, and reads the
// whole window's text on each (nav, page, help pane, header notices), so a mention anywhere fails.
import { test, expect } from './fixtures.js';
import { openCurrentPlan, waitForPlanSettled } from './helpers.js';

const AUTO_OFF = ['spending_tracker_ytd', 'education_funding_529', 'equity_compensation', 'rental_property_income'];

// What a screen would say about each feature: its catalog name, its page title and its sections.
const MENTIONS = [
  /Spending Tracker/i,
  /Actual Spending/i,
  /Education Funding/i,
  /529 Plans?/i,
  /Equity Compensation/i,
  /Rental Propert/i,
  /\b529\b/,
  /YTD Actual/,
  /Annualized (actuals|current spend)/i,
];

// The one screen allowed to name them: the switch page itself.
const SWITCH_PAGES = new Set(['optional_functions']);

async function setFeatures(page, on) {
  for (const key of AUTO_OFF) {
    await page.evaluate(([k, v]) => window.setPlanFeatureSwitch(k, v), [key, typeof on === 'object' ? on[key] : on]);
    await waitForPlanSettled(page);
  }
}

// A worker's server (and plan) is shared by the specs it runs, so each test puts the switches back.
async function storedSwitches(page) {
  return page.evaluate(
    (keys) => Object.fromEntries(keys.map((k) => [k, !!window.optionalFunctionEnabled(k)])),
    AUTO_OFF,
  );
}

async function windowText(page) {
  // Close the nav Features popover (another switch surface) if anything opened it.
  return page.evaluate(() => {
    document.querySelectorAll('.nf-popover, [data-nf-popover]').forEach((el) => el.remove());
    return document.body.innerText;
  });
}

test('an auto-off feature that is off is mentioned on no screen but Plan Features', async ({ page }) => {
  test.setTimeout(240_000);
  await openCurrentPlan(page);
  const saved = await storedSwitches(page);
  try {
    await setFeatures(page, false);

    const stepIds = await page
      .locator('[data-step-id]')
      .evaluateAll((els) => [...new Set(els.map((el) => el.getAttribute('data-step-id')))]);
    expect(stepIds.length).toBeGreaterThan(10);
    expect(stepIds, 'the off features own no nav step').not.toContain('rental_properties');
    expect(stepIds).not.toContain('actual_spending');

    const found = [];
    for (const stepId of stepIds) {
      if (SWITCH_PAGES.has(stepId)) continue;
      await page.evaluate((id) => window.setStep(id), stepId);
      await waitForPlanSettled(page);
      const text = await windowText(page);
      for (const re of MENTIONS) {
        const m = text.match(re);
        if (m) {
          const at = text.indexOf(m[0]);
          found.push(
            `${stepId}: "${m[0]}" in "...${text.slice(Math.max(0, at - 60), at + 60).replace(/\s+/g, ' ')}..."`,
          );
        }
      }
    }
    // The navigation search finds none of them.
    const search = page.getByRole('textbox', { name: 'Search navigation' });
    for (const term of ['Rental', 'Equity', 'Actual Spending', '529', 'Spending Tracker']) {
      await search.fill(term);
      const navText = await page.locator('#steps').innerText();
      for (const re of MENTIONS) if (re.test(navText)) found.push(`nav search "${term}": ${re}`);
    }
    await search.fill('');
    // The notice tray, opened.
    await page.evaluate(() => window.RPNotices?.open?.() ?? window.openNoticePanel?.());
    const tray = await windowText(page);
    for (const re of MENTIONS) if (re.test(tray)) found.push(`notice tray: ${re}`);

    expect(found, found.join('\n')).toEqual([]);
  } finally {
    await setFeatures(page, saved);
  }
});

test('turning an auto-off feature on brings its screens back with the warning', async ({ page }) => {
  await openCurrentPlan(page);
  const saved = await storedSwitches(page);
  try {
    await setFeatures(page, false);
    await page.evaluate(() => window.setPlanFeatureSwitch('equity_compensation', true));
    await waitForPlanSettled(page);
    await expect(page.locator('#actionMessage')).toContainText('turns itself off at the next build if no data');
    const stepIds = await page
      .locator('[data-step-id]')
      .evaluateAll((els) => els.map((el) => el.getAttribute('data-step-id')));
    expect(stepIds).toContain('family_business');
    await page.evaluate(() => window.setStep('family_business'));
    await waitForPlanSettled(page);
    await expect(page.locator('#mainPane')).toContainText('Equity Compensation');
    await expect(page.locator('#mainPane')).not.toContainText('529 Plans');
  } finally {
    await setFeatures(page, saved);
  }
});
