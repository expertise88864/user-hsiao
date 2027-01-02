const { test, expect } = require('@playwright/test');

// /reset-sw deletes only this site's caches (hs-vNN, hs-runtime-vNN) and its
// own service worker. Editor drafts, the offline queue and reading settings in
// LocalStorage / IndexedDB must survive.
for (const [route, lang, done] of [['/reset-sw', 'zh-Hant-TW', '清除完成'], ['/en/reset-sw', 'en', 'Reset complete']]) {
  test(`${route} clears only site caches and keeps local data`, async ({ page }) => {
    await page.goto(route);
    await expect(page.locator('html')).toHaveAttribute('lang', lang);
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute('content', 'noindex,nofollow');
    // One skip link, in the page's language, off screen until it is focused.
    const skip = page.locator('a[href="#main-content"]');
    await expect(skip).toHaveText(lang === 'en' ? 'Skip to main content' : '跳至主要內容');
    expect((await skip.boundingBox()).x).toBeLessThan(0);
    await page.keyboard.press('Tab');
    await expect(skip).toBeFocused();
    expect((await skip.boundingBox()).x).toBeGreaterThanOrEqual(0);
    await page.evaluate(async () => {
      localStorage.setItem('hs_theme', 'dark');
      localStorage.setItem('hs-test-draft', 'keep me');
      await caches.open('hs-v1');
      await caches.open('hs-runtime-v1');
      await caches.open('someone-else');
      await new Promise((resolve, reject) => {
        const request = indexedDB.open('hs-test-db', 1);
        request.onupgradeneeded = () => request.result.createObjectStore('drafts');
        request.onsuccess = () => { request.result.close(); resolve(); };
        request.onerror = () => reject(request.error);
      });
    });
    await page.locator('#resetStart').click();
    await expect(page.locator('#r4')).toContainText(done);
    await expect(page.locator('#r4 .ok')).toHaveCount(1);
    await expect(page.locator('#resetStart')).toBeDisabled();
    const state = await page.evaluate(async () => ({
      caches: (await caches.keys()).sort(),
      draft: localStorage.getItem('hs-test-draft'),
      theme: localStorage.getItem('hs_theme'),
      dbs: (await indexedDB.databases()).map(d => d.name),
    }));
    expect(state.caches).toEqual(['someone-else']);
    expect(state.draft).toBe('keep me');
    expect(state.theme).toBe('dark');
    expect(state.dbs).toContain('hs-test-db');
  });
}

test('the reset script is inert on other pages', async ({ page }) => {
  await page.goto('/blog/cataract-surgery-faq');
  const hasButton = await page.evaluate(() => !!document.getElementById('resetStart'));
  expect(hasButton).toBe(false);
});
