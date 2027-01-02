const { test, expect } = require('@playwright/test');
test.use({ serviceWorkers: 'block' });

// D-33: the colour scheme is applied by the synchronous head bootstrap
// (/assets/trusted-types.js) and the dark palette lives in app.css, so the
// first frame is already dark. Blocking the deferred page runtime proves the
// theme no longer waits for blog-shared.min.js.
async function withoutRuntime(page) {
  await page.route('**/blog/blog-shared.min.js**', route => route.abort());
  await page.route('**/blog/blog-shared.js**', route => route.abort());
}
const bodyBackground = page => page.evaluate(() => getComputedStyle(document.body).backgroundColor);

for (const route of ['/', '/blog/cataract-surgery-faq', '/en/blog/cataract-surgery-faq']) {
  test(`dark scheme is applied before the page runtime on ${route}`, async ({ page }) => {
    await withoutRuntime(page);
    await page.emulateMedia({ colorScheme: 'dark' });
    await page.goto(route);
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    const surface = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--surface').trim());
    expect(surface).toBe('#252220');
  });
}

test('the 404 page has dark panels before the page runtime', async ({ page }) => {
  await withoutRuntime(page);
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.goto('/404.html');
  for (const selector of ['.card', 'ul.popular a', '.btn-ghost']) {
    await expect(page.locator(selector).first()).toHaveCSS('background-color', 'rgb(37, 34, 32)');
  }
});

test('a saved choice wins over the system scheme', async ({ page }) => {
  await withoutRuntime(page);
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.addInitScript(() => { try { localStorage.setItem('hs_theme', 'light'); } catch (e) {} });
  await page.goto('/blog/cataract-surgery-faq');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  const light = await bodyBackground(page);
  expect(light).not.toBe('rgb(26, 24, 21)');
});

test('an unknown saved value falls back to the system scheme', async ({ page }) => {
  await withoutRuntime(page);
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.addInitScript(() => { try { localStorage.setItem('hs_theme', 'sepia'); } catch (e) {} });
  await page.goto('/');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
});

test('the toggle still flips and persists the theme', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light' });
  await page.goto('/blog/cataract-surgery-faq');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await page.locator('#hs-theme-toggle').click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  expect(await page.evaluate(() => localStorage.getItem('hs_theme'))).toBe('dark');
  await expect(page.locator('#hs-theme-style')).toHaveCount(0);
});
