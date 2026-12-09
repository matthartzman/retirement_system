// Opening nav groups makes the left nav scroll. The scrollbar must not take
// width from the headings: "Household & Cash Flow" wrapped when it did.
import { test, expect } from './fixtures.js';
import { openCurrentPlan, waitForPlanSettled } from './helpers.js';

// Headless Chromium hides scrollbars by default, which hides this bug.
test.use({ launchOptions: { ignoreDefaultArgs: ['--hide-scrollbars'] } });

test('left nav headings keep their width and stay on one line when groups open', async ({ page }) => {
  await openCurrentPlan(page);
  await waitForPlanSettled(page);

  const measure = (open) => page.evaluate(async (openAll) => {
    const groups = [...document.querySelectorAll('#steps details.nav-group')];
    groups.forEach((g) => { g.open = openAll; });
    await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
    const side = document.querySelector('#sideNav');
    const names = [...document.querySelectorAll('#steps .nav-group-name')];
    return {
      scrolls: side.scrollHeight > side.clientHeight,
      width: side.clientWidth,
      wrapped: names.filter((n) => n.getBoundingClientRect().height > 1.5 * parseFloat(getComputedStyle(n).fontSize))
        .map((n) => n.textContent),
    };
  }, open);

  const closed = await measure(false);
  const opened = await measure(true);

  expect(opened.scrolls).toBe(true);
  expect(opened.width).toBe(closed.width);
  expect(opened.wrapped).toEqual([]);
});
