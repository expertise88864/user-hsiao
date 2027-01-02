const { test, expect } = require('@playwright/test');
const AxeBuilder = require('@axe-core/playwright').default;

// D-39: search that forgives typing errors, the newest articles saved for offline
// reading, a language suggestion, and scripts that load only when they are needed.

const rows = page => page.locator('#hs-cmdk-results a.row');
const note = page => page.locator('#hs-cmdk-results .hs-cmdk-note').first();
// The local server has no Pagefind index: answer with the given pages, or with none.
async function fullText(page, pages = []) {
  await page.route('**/pagefind/pagefind.js', route => route.fulfill({ contentType: 'application/javascript',
    body: `const pages=${JSON.stringify(pages)};export async function options(){}export async function search(){return{results:pages.map(p=>({data:async()=>p}))}}` }));
}
async function openSearch(page, path = '/') {
  await page.route('**/api/search-log', route => route.fulfill({ status: 204 }));
  await page.route('**/api/exam/**', route => route.fulfill({ status: 401, body: '' }));
  await page.route('**/exam/nav-search.json*', route => route.fulfill({ status: 401, body: '' }));
  await page.goto(path);
  await page.keyboard.press('Control+k');
  await expect(page.locator('#hs-cmdk-input')).toBeFocused();
}

test.describe('search', () => {
  test.use({ serviceWorkers: 'block' });

  test('a mistyped name is searched under the right one, and the reader is told', async ({ page }) => {
    await fullText(page);
    await openSearch(page);
    await page.locator('#hs-cmdk-input').fill('黃班部病變');
    await expect(note(page)).toHaveText('找不到「黃班部病變」，以下是「黃斑部病變」的結果：');
    await expect(rows(page).first()).toBeVisible();
    await expect(rows(page).locator('mark').first()).toHaveText('黃斑部病變');
    await expect(page.locator('#hs-cmdk-status')).toHaveText(/^找到 \d+ 筆結果$/);
  });

  test('words that stand in the text of an article come before any correction', async ({ page }) => {
    await fullText(page, [{ url: '/blog/thyroid-eye-disease.html', excerpt: 'the <mark>glacoma</mark> typo &lt;b&gt;', meta: { title: 'TED' } },
      { url: '/blog/glaucoma-warnings.html', excerpt: 'glacoma stub', meta: { title: 'Stub' } },
      { url: '/exam/bcsc1-1.html', excerpt: 'glacoma exam', meta: { title: 'Exam' } },
      { url: '/blog/dry-eye-myths.html', excerpt: 'only gla coma apart', meta: { title: 'Not whole' } }]);
    await openSearch(page);
    await page.locator('#hs-cmdk-input').fill('glacoma');
    await expect(rows(page)).toHaveCount(1);
    await expect(rows(page)).toHaveAttribute('href', '/blog/thyroid-eye-disease');
    await expect(rows(page).locator('mark')).toHaveText('glacoma');
    await expect(rows(page)).toContainText('typo <b>');
    await expect(page.locator('#hs-cmdk-results .hs-cmdk-note')).toHaveCount(0);
  });

  test('a slow full text does not keep the reader waiting', async ({ page }) => {
    let answer;
    const held = new Promise(resolve => { answer = resolve; });
    await page.route('**/pagefind/pagefind.js', async route => { await held; await route.fulfill({ contentType: 'application/javascript',
      body: 'export async function options(){}export async function search(){return{results:[{data:async()=>({url:"/blog/thyroid-eye-disease.html",excerpt:"glacoma here",meta:{title:"TED"}})}]}}' }); });
    await openSearch(page);
    await page.locator('#hs-cmdk-input').fill('glacoma');
    await expect(note(page)).toHaveText('搜尋全文中…');
    await expect(note(page)).toContainText('以下是「glaucoma」的結果');
    answer();
    await expect(rows(page)).toHaveCount(1);
    await expect(rows(page)).toHaveAttribute('href', '/blog/thyroid-eye-disease');
  });

  test('a term the site does not cover is not turned into another disease', async ({ page }) => {
    await fullText(page);
    await openSearch(page);
    for (const term of ['遠視', 'exotropia', '結膜炎']) {
      await page.locator('#hs-cmdk-input').fill(term);
      await expect(page.locator('#hs-cmdk-empty')).toBeVisible();
      await expect(rows(page)).toHaveCount(0);
    }
  });

  test('near matches are offered as such', async ({ page }) => {
    await fullText(page);
    await openSearch(page);
    await page.locator('#hs-cmdk-input').fill('近視雷射手術');
    await expect(note(page)).toContainText('你可能想找');
    await expect(rows(page).first()).toBeVisible();
  });

  test('the English dialog is in English', async ({ page }) => {
    await fullText(page);
    await openSearch(page, '/en');
    await expect(page.locator('#hs-cmdk-input')).toHaveAttribute('placeholder', /Search articles/);
    await expect(page.locator('#hs-cmdk-foot')).toContainText('Move');
    await page.locator('#hs-cmdk-input').fill('glacoma');
    await expect(note(page)).toContainText('Showing results for “glaucoma”');
    const hrefs = await rows(page).evaluateAll(list => list.map(a => a.getAttribute('href')));
    for (const href of hrefs) expect(href).toMatch(/^\/en\//);
  });

  test('arrow keys and Enter open the chosen row', async ({ page }) => {
    await fullText(page);
    await openSearch(page);
    const input = page.locator('#hs-cmdk-input');
    await input.fill('青光眼');
    await expect(rows(page).nth(1)).toBeVisible();
    await input.press('ArrowDown');
    await expect(rows(page).nth(1)).toHaveClass(/active/);
    const href = await rows(page).nth(1).getAttribute('href');
    await input.press('Enter');
    await page.waitForURL(url => url.pathname === href);
  });

  test('a failed download says so and the next opening tries again', async ({ page }) => {
    let fail = true;
    await page.route('**/blog/blog-search.min.js*', route => fail ? route.abort() : route.continue());
    await openSearch(page);
    await expect(note(page)).toContainText('搜尋暫時無法使用');
    await expect(rows(page)).toHaveAttribute('href', '/blog');
    fail = false;
    await page.keyboard.press('Escape');
    await page.keyboard.press('Control+k');
    await expect.poll(() => rows(page).count()).toBeGreaterThan(3);
  });

  for (const colorScheme of ['light', 'dark']) {
    test(`search results pass axe (${colorScheme})`, async ({ page }) => {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
      await fullText(page);
      await openSearch(page);
      await page.locator('#hs-cmdk-input').fill('glacoma');
      await expect(rows(page).first()).toBeVisible();
      const result = await new AxeBuilder({ page }).include('#hs-cmdk-modal').withTags(['wcag2a', 'wcag2aa']).analyze();
      expect(result.violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).join(', '))).toEqual([]);
    });
  }

  test('the home hub and the article list correct a mistyped name too', async ({ page }) => {
    await page.goto('/');
    await page.locator('#hs-search-input').fill('白內幛');
    await expect(page.locator('#hs-hub-status')).toHaveText(/^找不到「白內幛」，改找「白內障」：\d+ 篇文章$/);
    await expect(page.locator('#hs-hub-results .article-list-item').first()).toBeVisible();
    // What the reader typed stays text when the language changes.
    await page.locator('#hs-search-input').fill('glacoma <b>x</b>');
    await expect(page.locator('#hs-hub-status')).toHaveAttribute('data-hs-text', '');
    expect(await page.evaluate(() => {
      const status = document.querySelector('#hs-hub-status');
      status.setAttribute('data-en', 'Nothing found for “<b>x</b>”.');
      DN.applyTextOnly('en');
      const shown = [status.childElementCount, status.textContent];
      DN.applyTextOnly('zh');
      return shown;
    })).toEqual([0, 'Nothing found for “<b>x</b>”.']);
    await page.locator('#hs-search-input').fill('白內障');
    await expect(page.locator('#hs-hub-status')).toHaveText(/^找到 \d+ 篇文章$/);

    await page.goto('/blog?q=' + encodeURIComponent('清光眼'));
    await expect(page.locator('.hs-blog-instead')).toHaveText('找不到「清光眼」，改列「青光眼」的文章。');
    await expect(page.locator('.article-list-item:visible').first()).toBeVisible();
    await page.locator('#hs-blog-search').fill('青光眼');
    await expect(page.locator('.hs-blog-instead')).toHaveCount(0);
  });
});

test.describe('scripts on demand', () => {
  test.use({ serviceWorkers: 'block' });
  test('search and calculators are downloaded only when they are needed', async ({ page }) => {
    const parts = [];
    page.on('request', r => { const m = r.url().match(/\/blog\/blog-(search|calc)\.min\.js/); if (m) parts.push(m[1]); });
    await page.goto('/blog/glaucoma-comprehensive-guide');
    await page.waitForFunction(() => window.DN && DN._readingReady);
    expect(parts).toEqual([]);
    await page.goto('/blog/dry-eye-myths');
    await expect(page.locator('#hs-osdi, .hs-calc').first()).toBeAttached();
    expect(parts).toEqual(['calc']);
    // Always in the same place: after the feedback block, in this order.
    expect(await page.evaluate(() => [...document.querySelectorAll('#hs-feedback, #hs-deq5, #hs-osdi')].map(e => e.id))).toEqual(['hs-feedback', 'hs-deq5', 'hs-osdi']);
    await page.goto('/tools');
    await expect(page.locator('.hs-calc')).toHaveCount(5);
  });
});

test.describe('offline reading', () => {
  test.use({ serviceWorkers: 'allow' });
  const ready = page => page.evaluate(async () => { await navigator.serviceWorker.ready; if (!navigator.serviceWorker.controller) await new Promise(r => navigator.serviceWorker.addEventListener('controllerchange', r, { once: true })); });
  const saved = page => page.evaluate(async () => (await (await caches.open('hs-saved-v1')).keys()).map(r => new URL(r.url).pathname));

  test('the newest eight articles open without a network, with their styles and tools', async ({ page, context }) => {
    test.setTimeout(60000);
    await page.goto('/');
    await ready(page);
    await page.evaluate(() => { DN.prefetchAllowed = () => true; DN.saveNewestArticles(); });
    await expect.poll(async () => (await saved(page)).length, { timeout: 30000 }).toBe(10);
    const articles = (await saved(page)).filter(p => !p.endsWith('.js'));
    expect(articles).toHaveLength(8);
    await context.setOffline(true);
    await page.goto(articles[7]);
    await expect(page.locator('main h1')).toBeVisible();
    await page.waitForFunction(() => window.DN && DN._readingReady);
    expect(await page.evaluate(() => getComputedStyle(document.body).fontFamily)).toContain('Noto Sans TC');
    await page.goto('/blog/never-saved-page');
    await expect(page.locator('#retryConnection')).toBeVisible();
    for (const path of articles) await expect(page.locator(`#cached-list a[href="${path}"]`)).toHaveText(/\S{4,}/);
  });

  test('only article pages can be saved, and a saved page is not fetched twice', async ({ page, context }) => {
    await page.goto('/');
    await ready(page);
    const asked = [];
    context.on('request', r => asked.push(new URL(r.url()).pathname));
    const send = items => page.evaluate(list => navigator.serviceWorker.controller.postMessage({ type: 'SAVE_ARTICLES', items: list }), items);
    const ok = { url: '/blog/dry-eye-myths', rev: '2026-01-01' };
    await send([{ url: '/exam', rev: '1' }, { url: '/exam/bcsc1-1', rev: '1' }, { url: '/api/exam/data', rev: '1' }, { url: '/admin', rev: '1' }, { url: '/en/admin', rev: '1' },
      { url: 'https://example.com/blog/x', rev: '1' }, { url: '//example.com/blog/x', rev: '1' }, { url: '/blog/../exam', rev: '1' }, { url: '/blog/blog-admin.js', rev: '1' }, { url: '/blog/x?admin=1', rev: '1' }, ok]);
    await expect.poll(() => saved(page)).toEqual(['/blog/dry-eye-myths']);
    await send([ok]);
    await send([ok, { url: '/blog/thyroid-eye-disease', rev: '1' }]);
    await expect.poll(() => saved(page)).toEqual(['/blog/dry-eye-myths', '/blog/thyroid-eye-disease']);
    expect(asked.filter(p => p === '/blog/dry-eye-myths').length).toBeLessThanOrEqual(1);
    await send([{ url: '/blog/thyroid-eye-disease', rev: '1' }]);   // no longer among the newest
    await expect.poll(() => saved(page)).toEqual(['/blog/thyroid-eye-disease']);
  });
});

test.describe('language suggestion', () => {
  async function visit(browser, baseURL, locale, path, width = 1280) {
    const context = await browser.newContext({ locale, baseURL, serviceWorkers: 'block', viewport: { width, height: 844 } });
    const page = await context.newPage();
    await page.goto(path);
    await page.waitForFunction(() => window.DN && document.getElementById('hs-totop'));   // the idle pass has run
    return { context, page, bar: page.locator('#hs-lang-suggest') };
  }

  test('an English browser is offered the English page after the reader scrolls, once', async ({ browser, baseURL }) => {
    const { context, page, bar } = await visit(browser, baseURL, 'en-US', '/blog/glaucoma-comprehensive-guide');
    await page.waitForTimeout(300);
    await expect(bar).toHaveCount(0);
    await page.mouse.wheel(0, 400);
    await expect(bar).toContainText('available in English');
    await bar.getByRole('button', { name: 'Read in English' }).click();
    await page.waitForURL('**/en/blog/glaucoma-comprehensive-guide');
    await page.goto('/blog/glaucoma-comprehensive-guide');
    await page.mouse.wheel(0, 400);
    await page.waitForTimeout(300);
    await expect(bar).toHaveCount(0);
    await context.close();
  });

  test('a Chinese browser on an English page is offered the Chinese page; staying is remembered', async ({ browser, baseURL }) => {
    const { context, page, bar } = await visit(browser, baseURL, 'zh-TW', '/en/blog/glaucoma-comprehensive-guide', 390);
    await page.mouse.wheel(0, 400);
    await expect(bar).toContainText('這一頁有中文版');
    const box = await bar.boundingBox(), nav = await page.locator('#hs-mobile-nav').boundingBox();
    expect(box.y + box.height).toBeLessThanOrEqual(nav.y);
    const axe = await new AxeBuilder({ page }).include('#hs-lang-suggest').withTags(['wcag2a', 'wcag2aa']).analyze();
    expect(axe.violations).toEqual([]);
    await bar.getByRole('button', { name: 'Stay in English' }).click();
    await page.goto('/en');
    await page.waitForFunction(() => window.DN && document.getElementById('hs-totop'));
    await page.mouse.wheel(0, 400);
    await page.waitForTimeout(300);
    await expect(bar).toHaveCount(0);
    await context.close();
  });

  test('a Chinese address left in English by an English page can be put back into Chinese', async ({ browser, baseURL }) => {
    const { context, page, bar } = await visit(browser, baseURL, 'zh-TW', '/en/blog/glaucoma-comprehensive-guide');
    await page.goto('/blog/glaucoma-comprehensive-guide#references');
    await page.waitForFunction(() => window.DN && document.getElementById('hs-totop'));
    await page.mouse.wheel(0, 200);
    await bar.getByRole('button', { name: '閱讀中文版' }).click();
    await expect(page.locator('html')).toHaveAttribute('lang', /^zh/);
    await expect(page.locator('#langToggle')).toHaveValue('zh');
    await context.close();
  });

  test('the language menu answers the suggestion, whether it is showing or not', async ({ browser, baseURL }) => {
    for (const scroll of [0, 400]) {
      const { context, page, bar } = await visit(browser, baseURL, 'en-US', '/blog/glaucoma-comprehensive-guide');
      if (scroll) { await page.mouse.wheel(0, scroll); await expect(bar).toBeVisible(); }
      await page.locator('#langToggle').dispatchEvent('pointerdown');
      await expect(bar).toHaveCount(scroll ? 1 : 0);
      await page.locator('#langToggle').selectOption('en');
      await page.waitForTimeout(300);
      await page.mouse.wheel(0, 200);
      await page.waitForTimeout(300);
      await expect(bar).toHaveCount(0);
      await context.close();
    }
  });

  test('no suggestion without a published English page, in the matching language, or after a choice', async ({ browser, baseURL }) => {
    for (const [locale, path, lang] of [['en-US', '/blog/dry-eye-myths'], ['zh-TW', '/blog'], ['en-US', '/en'], ['ja-JP', '/'], ['en-US', '/blog/glaucoma-comprehensive-guide', 'zh']]) {
      const { context, page, bar } = await visit(browser, baseURL, locale, path);
      if (lang) { await page.evaluate(() => localStorage.setItem('hs_lang', 'zh')); await page.reload(); await page.waitForFunction(() => window.DN && document.getElementById('hs-totop')); }
      await page.mouse.wheel(0, 400);
      await page.waitForTimeout(300);
      await expect(bar, locale + ' ' + path).toHaveCount(0);
      await context.close();
    }
  });
});
