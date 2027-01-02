const { test, expect } = require('@playwright/test');

const pilots = ['lacrimal-gland-tumor', 'dry-eye-myths',
  'floaters-retinal-detachment', 'pediatric-myopia-control', 'glaucoma-comprehensive-guide'];
test.use({ serviceWorkers: 'block' });

for (const language of ['zh', 'en']) {
  test(`default reader size is available without JavaScript in ${language}`, async ({ browser }, info) => {
    const context = await browser.newContext({ javaScriptEnabled: false,
      viewport: { width: 390, height: 844 }, serviceWorkers: 'block' });
    try {
      const page = await context.newPage();
      for (const slug of pilots) {
        await page.goto(info.project.use.baseURL + (language === 'en' ? '/en' : '') + '/blog/' + slug);
        await expect(page.locator('html')).toHaveAttribute('lang', language === 'en' ? 'en' : 'zh-Hant-TW');
        // Full English mirrors retain proseZh; translation stubs use proseEn.
        const prose = page.locator('.prose:visible');
        await expect(prose).toHaveCount(1);
        await expect(prose).toBeVisible();
        await expect(prose).toHaveCSS('font-size', '17px');
        await expect(prose.locator('p').first()).toHaveCSS('font-size', '17px');
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      }
    } finally { await context.close(); }
  });
}

for (const width of [390, 1440]) {
  for (const size of ['S', 'M', 'L', 'XL']) {
    test(`saved ${size} and keyboard size changes at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await page.addInitScript(size => localStorage.setItem('hs-font-size', size), size);
      await page.goto('/blog/glaucoma-comprehensive-guide');
      const expected = { S: '15px', M: '17px', L: '19px', XL: '22px' };
      const paragraph = page.locator('#proseZh p').first();
      const chosen = page.locator('#hs-font-size-' + size);
      await expect(chosen).toHaveAttribute('aria-pressed', 'true');
      await expect(paragraph).toHaveCSS('font-size', expected[size]);
      if (width <= 720) {
        // Phones set the size from the bottom bar (D-38) instead of the floating control.
        await page.waitForFunction(() => window.DN && window.DN._readingReady);
        await expect(page.locator('#hs-font-sizer')).toBeHidden();
        await page.locator('#hs-mn-size').click();
        for (const next of ['XL', 'L', 'S', 'M']) {
          const button = page.locator(`#hs-read-sheet [data-size="${next}"]`);
          await button.focus();
          await button.press('Enter');
          await expect(button).toHaveAttribute('aria-pressed', 'true');
          await expect(paragraph).toHaveCSS('font-size', expected[next]);
          expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
        }
        return;
      }
      await page.evaluate(() => scrollTo(0, 650));
      for (const next of ['XL', 'L', 'S', 'M']) {
        const button = page.locator('#hs-font-size-' + next);
        // Visibility alone does not mean the scroll-triggered region is interactive.
        await expect(page.locator('#hs-font-sizer')).toHaveAttribute('aria-hidden', 'false');
        await expect(page.locator('#hs-font-sizer')).toHaveJSProperty('inert', false);
        await button.focus();
        await expect(button).toBeFocused();
        await button.press('Enter');
        await expect(button).toHaveAttribute('aria-pressed', 'true');
        await expect(paragraph).toHaveCSS('font-size', expected[next]);
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      }
    });
  }
}

test('captions and references grow with the two large sizes', async ({ page }) => {
  await page.goto('/blog/glaucoma-comprehensive-guide');
  for (const [size, px] of [['M', '14px'], ['L', '16px'], ['XL', '18px']]) {
    await page.evaluate(s => localStorage.setItem('hs-font-size', s), size);
    await page.reload();
    await expect(page.locator('#hs-font-size-' + size)).toHaveAttribute('aria-pressed', 'true');
    await expect(page.locator('article figure figcaption').first()).toHaveCSS('font-size', px);
    if (size !== 'M') await expect(page.locator('.prose ol.references li').first()).toHaveCSS('font-size', px);
  }
});

for (const [name, width, height, touch] of [['phone', 390, 844, true], ['touch tablet', 820, 1180, true], ['desktop', 1280, 900, false]]) {
  test(`the back-to-top button leaves every size button free on a ${name}`, async ({ browser }, info) => {
    const context = await browser.newContext({ viewport: { width, height }, hasTouch: touch, isMobile: touch, serviceWorkers: 'block' });
    try {
      const page = await context.newPage();
      await page.goto(info.project.use.baseURL + '/blog/glaucoma-comprehensive-guide');
      await page.evaluate(() => scrollTo(0, 3000));
      await expect(page.locator('#hs-totop')).toBeVisible();
      if (width <= 720) {
        // The size buttons moved into the bottom bar (D-38): the button stays above the bar.
        await page.waitForFunction(() => window.DN && window.DN._readingReady);
        await expect(page.locator('#hs-font-sizer')).toBeHidden();
        await page.evaluate(() => scrollBy(0, -200));
        await expect(page.locator('body')).not.toHaveClass(/hs-nav-hidden/);
        await expect.poll(async () => {
          const top = await page.locator('#hs-totop').boundingBox();
          const nav = await page.locator('#hs-mobile-nav').boundingBox();
          return nav.y - (top.y + top.height);
        }).toBeGreaterThanOrEqual(8);
        return;
      }
      await expect(page.locator('#hs-font-sizer')).toHaveJSProperty('inert', false);
      await expect.poll(async () => {
        const top = await page.locator('#hs-totop').boundingBox();
        const sizer = await page.locator('#hs-font-sizer').boundingBox();
        return sizer.y - (top.y + top.height);
      }).toBeGreaterThanOrEqual(8);
    } finally { await context.close(); }
  });
}

test('static screen default does not change print typography', async ({ browser }, info) => {
  const context = await browser.newContext({ javaScriptEnabled: false, serviceWorkers: 'block' });
  try {
    const page = await context.newPage();
    await page.goto(info.project.use.baseURL + '/blog/glaucoma-comprehensive-guide');
    await page.emulateMedia({ media: 'print' });
    const before = await page.locator('#proseZh p').first().evaluate(p => getComputedStyle(p).fontSize);
    // Remove only the new screen default to compare the actual print cascade.
    await page.evaluate(() => {
      for (const sheet of document.styleSheets) {
        if (!sheet.href || !new URL(sheet.href).pathname.endsWith('/article.css')) continue;
        for (let i = sheet.cssRules.length - 1; i >= 0; i--) {
          const rule = sheet.cssRules[i];
          if (rule.conditionText === 'screen' && rule.cssText.includes('17px')) sheet.deleteRule(i);
        }
      }
    });
    const after = await page.locator('#proseZh p').first().evaluate(p => getComputedStyle(p).fontSize);
    expect(before).toBe(after);
  } finally { await context.close(); }
});
