// The planner's navigation search narrows the left nav to matching pages and clearing it brings them back.
// Was a source grep in tests/test_ui_responsibility_split.py ("function setNavSearch" exists).
import { test, expect } from './fixtures.js';
import { openCurrentPlan } from './helpers.js';

test('navigation search narrows the nav and clearing it restores the pages', async ({ page }) => {
  await openCurrentPlan(page);
  const search = page.getByRole('textbox', { name: 'Search navigation' });
  await expect(search).toHaveAttribute('placeholder', 'Search navigation...');
  const nav = page.locator('#steps');
  await expect(nav).toContainText('Household');

  await search.fill('Roth conversion');
  await expect(nav).toContainText(/Taxes\s*1 page/);       // only the matching group, with its count
  await expect(nav).not.toContainText('Household');
  await expect(nav.locator('[data-step-id="household_people"]')).toHaveCount(0);

  await search.fill('');
  await expect(nav).toContainText('Household');
});

// Was a source grep in tests/test_ui_tax_ss_cleanup.py: the one search box switches to page search.
test('the search box switches between navigation and page search', async ({ page }) => {
  await openCurrentPlan(page);
  const search = page.locator('#combinedSearch');
  await page.locator('[data-search-scope="page"]').click();
  await expect(search).toHaveAttribute('placeholder', 'Search this page...');
  await page.locator('[data-search-scope="nav"]').click();
  await expect(search).toHaveAttribute('placeholder', 'Search navigation...');
});
