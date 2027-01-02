const { test, expect } = require('@playwright/test');
const AxeBuilder = require('@axe-core/playwright').default;

// D-38: phone bar sheets, folded references, row blocks for wide tables, print.
test.use({ serviceWorkers: 'block' });
const ready = page => page.waitForFunction(() => window.DN && window.DN._readingReady);
const phone = { width: 390, height: 844 };
const ARTICLE = '/blog/dims-pediatric-myopia-control';

for (const [path, heading, close] of [[ARTICLE, '目錄', '關閉'], ['/en' + ARTICLE, 'Contents', 'Close']]) {
  test(`phone contents sheet jumps to a section: ${path}`, async ({ page }) => {
    await page.setViewportSize(phone);
    await page.goto(path);
    await ready(page);
    const button = page.locator('#hs-mn-toc');
    await expect(button).toHaveText(heading);
    await button.click();
    const sheet = page.getByRole('dialog', { name: heading });
    await expect(sheet).toBeVisible();
    await expect(sheet.getByRole('button', { name: close })).toBeVisible();
    expect(await sheet.innerText()).not.toContain('&amp;');
    await expect(sheet.locator('li')).toHaveCount(await page.locator('#proseZh h2[id]').count());
    expect((await new AxeBuilder({ page }).include('#hs-read-sheet').analyze()).violations).toEqual([]);
    const link = sheet.locator('li a').nth(6);
    const id = (await link.getAttribute('href')).slice(1);
    await link.click();
    await expect(sheet).toBeHidden();
    await expect.poll(() => page.evaluate(id => Math.round(document.getElementById(id).getBoundingClientRect().top), id)).toBeLessThan(140);
    expect(await page.evaluate(id => document.getElementById(id).getBoundingClientRect().top, id)).toBeGreaterThanOrEqual(0);
    // The bar stays while reading on. Escape closes the sheet and returns to the button.
    for (const step of [300, 300]) { await page.evaluate(y => scrollBy(0, y), step); await page.waitForTimeout(100); }
    await expect(page.locator('body')).not.toHaveClass(/hs-nav-hidden/);
    await expect(button).toBeInViewport();
    await button.click();
    await expect(sheet.locator('[aria-current]')).toHaveCount(1);
    await page.keyboard.press('Escape');
    await expect(button).toBeFocused();
  });
}

test('phone text-size sheet replaces the floating control and is remembered', async ({ page }) => {
  await page.setViewportSize(phone);
  await page.goto(ARTICLE);
  await ready(page);
  await expect(page.locator('#hs-font-sizer')).toBeHidden();
  await page.locator('#hs-mn-size').click();
  const sheet = page.getByRole('dialog', { name: '字級' });
  await sheet.getByRole('button', { name: '特大' }).click();
  await expect(sheet.locator('[aria-pressed="true"]')).toHaveText('特大');
  await expect(page.locator('#proseZh p').first()).toHaveCSS('font-size', '22px');
  await page.reload();
  await expect(page.locator('#proseZh p').first()).toHaveCSS('font-size', '22px');
  await page.setViewportSize({ width: 1200, height: 800 });
  await page.evaluate(() => scrollTo(0, 650));
  await expect(page.locator('#hs-font-sizer')).toBeVisible();
});

test('only articles and exam chapters download the reading tools', async ({ page }) => {
  const asked = [];
  page.on('request', request => { if (request.url().includes('blog-reading')) asked.push(request.url()); });
  for (const path of ['/', '/blog/', ARTICLE + '?admin=1']) {
    await page.goto(path);
    await page.waitForLoadState('load');
    await page.waitForTimeout(600);
  }
  expect(asked).toEqual([]);
  await page.goto(ARTICLE);
  await ready(page);
  expect(asked).toHaveLength(1);
});

test('exam chapters get contents and questions, never the answers', async ({ page }) => {
  await page.setViewportSize(phone);
  await page.goto('/exam/bcsc8-6.html');
  await ready(page);
  const nav = page.locator('#hs-mobile-nav');
  await expect(nav.locator('#hs-mn-questions')).toHaveAttribute('href', '#qs-h');
  await expect(nav.locator('a').first()).toHaveAttribute('href', '/exam');
  await page.locator('#hs-mn-toc').click();
  await expect(page.locator('#hs-read-sheet li')).toHaveCount(await page.locator('nav.ex-toc').first().locator('a[href^="#"]').count());
});

test('references and the advanced part are folded, counted and opened by links', async ({ page }) => {
  await page.goto(ARTICLE);
  await ready(page);
  const references = page.locator('.hs-fold', { has: page.locator('#references') });
  await expect(references).not.toHaveAttribute('open');
  await expect(references.locator('.hs-fold-note')).toHaveText(`${await references.locator('ol>li').count()} 篇`);
  await expect(references.locator('summary').getByRole('heading', { level: 2 })).toHaveText('參考文獻');
  await page.evaluate(() => { location.hash = 'references'; });
  await expect(references).toHaveAttribute('open', '');
  await page.goto('about:blank');
  await page.goto(ARTICLE + '#advanced');
  await ready(page);
  await expect(page.locator('.hs-fold', { has: page.locator('#advanced') })).toHaveAttribute('open', '');
});

test('without JavaScript references stay open', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, javaScriptEnabled: false });
  try {
    const page = await context.newPage();
    await page.goto(ARTICLE);
    await expect(page.locator('.hs-fold')).toHaveCount(0);
    await expect(page.locator('ol.references').first()).toBeVisible();
  } finally { await context.close(); }
});

test('sentence tables become labelled rows on phones and tables again when wide', async ({ page }) => {
  await page.setViewportSize(phone);
  await page.goto(ARTICLE);
  await ready(page);
  const table = page.locator('.hs-stack').first();
  await expect(table).toHaveRole('table');
  await expect(table.getByRole('columnheader').first()).toBeAttached();
  const cell = table.locator('tbody tr').first().locator('[data-label]').first();
  const name = await table.locator('thead th').nth(1).textContent();
  await expect(cell).toHaveAttribute('data-label', name.trim());
  expect(await cell.evaluate(el => getComputedStyle(el, '::before').content)).toContain(name.trim());
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const wrapper = table.locator('xpath=..');
  await expect(wrapper).not.toHaveAttribute('tabindex');
  await page.setViewportSize({ width: 1000, height: 800 });
  await expect(table).toHaveCSS('display', 'table');
  await expect(wrapper).toHaveAttribute('tabindex', '0');
  expect(await cell.evaluate(el => getComputedStyle(el, '::before').content)).toBe('none');
});

for (const path of ['/', ARTICLE, '/blog/floaters-retinal-detachment', '/en' + ARTICLE]) {
  test(`closed answers and references are printed: ${path}`, async ({ page }) => {
    await page.goto(path);
    await page.waitForFunction(() => window.DN);
    if (path !== '/') await ready(page);
    await page.emulateMedia({ media: 'print' });
    const closed = await page.evaluate(() => [...document.querySelectorAll('main details:not([open])')]
      .filter(el => el.getClientRects().length && !el.matches('.hs-full-summary'))
      .map(el => [...el.children].filter(child => child.tagName !== 'SUMMARY' && child.textContent.trim())
        .reduce((sum, child) => sum + child.getBoundingClientRect().height, 0)));
    expect(closed.length).toBeGreaterThan(0);
    expect(Math.min(...closed)).toBeGreaterThan(10);
    // The enlarge control and its scrolling hint mean nothing on paper.
    expect(await page.locator('.hs-diagram-mode').evaluateAll(all => all.filter(el => el.getClientRects().length).length)).toBe(0);
    expect(await page.locator('#hs-support, #hs-support-section').evaluateAll(all => all.filter(el => el.getClientRects().length).length)).toBe(0);
  });
}

for (const path of ['/', ARTICLE, '/blog/floaters-retinal-detachment']) {
  test(`browsers without ::details-content open and close the answers around a print: ${path}`, async ({ page }) => {
    await page.addInitScript(() => {
      const real = CSS.supports.bind(CSS);
      CSS.supports = (...args) => !String(args[0]).includes('details-content') && real(...args);
    });
    await page.goto(path);
    await page.waitForFunction(() => window.DN && document.getElementById('hs-mobile-nav'));
    if (path !== '/') await ready(page);
    await page.waitForTimeout(500);
    const count = () => page.evaluate(() => [...document.querySelectorAll('main details:not(.hs-diagram-mode)')].filter(el => !el.open).length);
    const before = await count();
    expect(before).toBeGreaterThan(0);
    await page.evaluate(() => window.dispatchEvent(new Event('beforeprint')));
    expect(await count()).toBe(0);
    await page.evaluate(() => window.dispatchEvent(new Event('afterprint')));
    expect(await count()).toBe(before);
  });
}

test('folded exam answers stay out of the print', async ({ page }) => {
  await page.goto('/exam/bcsc8-6.html');
  await page.emulateMedia({ media: 'print' });
  const shown = await page.evaluate(() => [...document.querySelectorAll('.ex-main details:not([open]) > *:not(summary)')]
    .filter(el => el.getBoundingClientRect().height > 0).length);
  expect(shown).toBe(0);
});

test('body text uses the regular letters of the device, not the semibold Inter', async ({ page }) => {
  for (const path of ['/', '/blog/', ARTICLE, '/en/about']) {
    await page.goto(path);
    const families = await page.evaluate(() => [...document.querySelectorAll('body, main p')]
      .filter(el => el.getClientRects().length).map(el => getComputedStyle(el).fontFamily)
      .filter(family => /^"?Inter/.test(family)));
    expect(families, path).toEqual([]);
  }
});
