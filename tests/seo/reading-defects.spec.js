// D-40: results only for given answers, device fonts, and the phone and dark-mode fixes.
const { test, expect } = require('@playwright/test');

const ARTICLE = '/blog/glaucoma-comprehensive-guide';
const result = (tool, part) => tool.locator(`[data-result="${part}"]`);

test('calculators show no result before every field holds an allowed value', async ({ page }) => {
  await page.goto('/tools');
  const deq = page.locator('#hs-deq5'), se = page.locator('#hs-se'), floater = page.locator('#hs-floater-rf');
  await expect(floater).toBeVisible();
  for (const tool of [deq, se, floater]) {
    await expect(result(tool, 'score')).toHaveText('—');
    await expect(result(tool, 'band')).toBeHidden();
    await expect(result(tool, 'interp')).toHaveText('填完所有欄位後，這裡會顯示結果。');
  }
  for (const input of await deq.locator('input').all()) await expect(input).toHaveValue('');

  for (const key of ['d1', 'd2', 'd3', 'd4']) await deq.locator(`[data-key="${key}"]`).fill('1');
  await expect(result(deq, 'score')).toHaveText('—');
  await expect(result(deq, 'band')).toHaveText('已填 4 / 5');
  for (const wrong of ['99', '-1', '1.5']) {
    await deq.locator('[data-key="d5"]').fill(wrong);
    await expect(result(deq, 'score')).toHaveText('—');
    await expect(result(deq, 'interp')).toHaveText('「眼睛紅 / 含淚的頻率」請填 0 到 4 的整數。');
    await expect(deq.locator('[data-key="d5"]')).toHaveAttribute('aria-invalid', 'true');
  }
  await deq.locator('[data-key="d5"]').fill('1');
  await expect(result(deq, 'score')).toHaveText('5 / 22');
  await expect(deq.locator('[aria-invalid]')).toHaveCount(0);

  await se.locator('[data-key="sph"]').fill('-3');
  await expect(result(se, 'score')).toHaveText('—');
  await se.locator('[data-key="cyl"]').fill('-0.5');
  await expect(result(se, 'score')).toHaveText('-3.25 D');
  await se.locator('[data-key="sph"]').fill('-45');
  await expect(result(se, 'score')).toHaveText('—');
  await page.selectOption('#langToggle', 'en');
  await expect(result(se, 'interp')).toHaveText('“Sphere (D)”: enter a number from -30 to 30.');
  await expect(floater.locator('option').first()).toHaveText('Choose');
});

test('an acute warning sign is answered at once; anything else waits for the six answers', async ({ page }) => {
  await page.goto('/tools');
  const tool = page.locator('#hs-floater-rf');
  await expect(tool).toBeVisible();
  for (const key of ['r1', 'r2', 'r3', 'r4']) {
    await tool.locator(`[data-key="${key}"]`).selectOption('1');
    await expect(result(tool, 'interp')).toContainText('當天就醫');
    await tool.locator(`[data-key="${key}"]`).selectOption('');
    await expect(result(tool, 'score')).toHaveText('—');
  }
  for (const key of ['r1', 'r2', 'r3', 'r4', 'r5']) await tool.locator(`[data-key="${key}"]`).selectOption('0');
  await expect(result(tool, 'band')).toHaveText('已填 5 / 6');
  await tool.locator('[data-key="r6"]').selectOption('0');
  await expect(result(tool, 'band')).toHaveText('未勾選急性警訊');
});

test('no page asks for a downloaded body-text font', async ({ page }) => {
  const fonts = [];
  page.on('request', r => { if (/fonts\.g/.test(r.url())) fonts.push(r.url()); });
  for (const path of ['/', ARTICLE, '/en' + ARTICLE, '/exam/bcsc8-6.html']) {
    await page.goto(path);
    expect(await page.evaluate(() => getComputedStyle(document.body).fontFamily), path).toMatch(/^-apple-system/);
  }
  expect(fonts.length).toBeGreaterThan(0);
  expect(fonts.filter(url => /Noto\+Sans|notosanstc/i.test(url))).toEqual([]);
});

// Lines of words that cover each other, or leave the drawing.
const crowded = () => {
  const found = [];
  document.querySelectorAll('article figure svg').forEach(svg => {
    const frame = svg.getBoundingClientRect();
    const words = [...svg.querySelectorAll('text')].map(t => [t.textContent, t.getBoundingClientRect()]).filter(w => w[1].width > 1);
    words.forEach(([text, a], i) => {
      if (a.left < frame.left - 2 || a.right > frame.right + 2) found.push('outside: ' + text);
      for (const [other, b] of words.slice(i + 1)) {
        if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 &&
          Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0.5 * Math.min(a.height, b.height)) found.push(text + ' | ' + other);
      }
    });
  });
  return found;
};
const seeDrawings = page => page.evaluate(async () => {
  for (const svg of document.querySelectorAll('article figure svg')) { svg.scrollIntoView(); await new Promise(r => setTimeout(r, 120)); }
});

for (const slug of ['glaucoma-comprehensive-guide', 'monitoring-myopia-ser-vs-axial-length', 'dry-eye-symptom-sign-discordance-dream', 'thyroid-eye-disease']) {
  test(`labels of the drawings fit in both languages: ${slug}`, async ({ page }) => {
    await page.goto('/en/blog/' + slug);
    await page.waitForFunction(() => window.DN && DN._readingReady);
    await seeDrawings(page);
    await expect.poll(() => page.evaluate(crowded)).toEqual([]);
    const small = await page.evaluate(() => Math.min(...[...document.querySelectorAll('article figure svg text')].map(t => parseFloat(getComputedStyle(t).fontSize))));
    expect(small).toBeGreaterThan(7);
    // Chinese labels get their own sizes back.
    await page.goto('/blog/' + slug);
    await page.waitForFunction(() => window.DN && DN._readingReady);
    await seeDrawings(page);
    await expect.poll(() => page.evaluate(crowded)).toEqual([]);
  });
}

test('switching the language sizes the labels again', async ({ page }) => {
  await page.goto('/blog/thyroid-eye-disease');
  await page.waitForFunction(() => window.DN && DN._readingReady);
  const sizes = () => page.evaluate(() => [...document.querySelector('article figure svg').querySelectorAll('text')].map(t => getComputedStyle(t).fontSize).join());
  await seeDrawings(page);
  const chinese = await sizes();
  await page.selectOption('#langToggle', 'en');
  await seeDrawings(page);
  await expect.poll(() => page.evaluate(crowded)).toEqual([]);
  expect(await sizes()).not.toBe(chinese);
  await page.selectOption('#langToggle', 'zh');
  await seeDrawings(page);
  await expect.poll(sizes).toBe(chinese);
});

test.describe('phone', () => {
  test.use({ viewport: { width: 360, height: 800 }, hasTouch: true });

  test('the header shows the whole site name; the theme button is in the menu', async ({ page }) => {
    for (const path of ['/', '/en/about', ARTICLE]) {
      await page.goto(path);
      await expect(page.locator('#hsMobileMenuBtn')).toBeVisible();
      const name = await page.locator('header .blue-text').first().evaluate(el => {
        const range = document.createRange(); range.selectNodeContents(el);
        return [range.getBoundingClientRect().right, el.closest('a').getBoundingClientRect().right];
      });
      expect(name[0], path).toBeLessThanOrEqual(name[1] + 0.5);
    }
    await expect(page.locator('#hs-theme-toggle')).toBeHidden();
    await page.locator('#hsMobileMenuBtn').click();
    const was = await page.evaluate(() => document.documentElement.dataset.theme);
    await page.locator('#hs-theme-toggle').click();
    expect(await page.evaluate(() => document.documentElement.dataset.theme)).not.toBe(was);
    await page.setViewportSize({ width: 1000, height: 800 });
    await expect(page.locator('#hs-theme-toggle + #langToggle')).toBeVisible();
    // Opened wide, then narrowed: the menu's words follow the page language.
    await page.goto('/en/about');
    await expect(page.locator('#hs-theme-toggle + #langToggle')).toBeVisible();
    await page.setViewportSize({ width: 360, height: 800 });
    await expect(page.locator('#hs-theme-row span')).toHaveText('Dark / light');
  });

  test('English pages keep their readers in English', async ({ page }) => {
    await page.goto('/en/about');
    await expect(page.locator('#hs-mobile-nav a')).toHaveCount(3);
    const links = () => page.evaluate(() => [...document.querySelectorAll('#hs-mobile-nav a, #hsMobileDrawer a')].map(a => a.getAttribute('href')));
    expect(await links()).toEqual(expect.arrayContaining(['/en/blog', '/en#hs-search-input', '/en/about', '/en', '/exam']));
    expect((await links()).filter(href => !/^\/(en|exam)(?=$|[/#])/.test(href))).toEqual([]);
    await page.goto('/about');
    expect((await links()).filter(href => href.startsWith('/en'))).toEqual([]);
  });

  for (const lang of ['zh', 'en']) {
    test(`the saved-place card stands above the bar and returns to the same line: ${lang}`, async ({ page }) => {
      await page.addInitScript(() => localStorage.setItem('hs_theme', 'dark'));
      const path = (lang === 'en' ? '/en' : '') + ARTICLE;
      const top = () => page.evaluate(() => Math.round(document.getElementById('symptoms').getBoundingClientRect().top));
      await page.goto(path);
      await page.waitForFunction(() => window.DN && DN._readingReady);
      await expect.poll(async () => {
        await page.evaluate(() => scrollTo({ top: document.getElementById('symptoms').getBoundingClientRect().top + scrollY + 120, behavior: 'instant' }));
        return page.evaluate(() => (JSON.parse(localStorage.getItem('hs:scroll:glaucoma-comprehensive-guide') || '{}').id));
      }, { timeout: 15000 }).toBe('symptoms');
      await page.goto(path);
      const card = page.locator('#hs-resume-toast');
      await expect(card).toBeVisible({ timeout: 10000 });
      await expect(card).toContainText(lang === 'en' ? 'Start over' : '從頭開始');
      await page.waitForTimeout(500);
      const box = await card.boundingBox(), bar = await page.locator('#hs-mobile-nav').boundingBox();
      expect(box.y + box.height).toBeLessThanOrEqual(bar.y);
      expect(await card.evaluate(el => getComputedStyle(el).backgroundColor)).toBe('rgb(37, 34, 32)');
      // A larger text size moves every line: the heading still marks the place.
      await page.evaluate(() => DN.setFontSize('XL'));
      await card.locator('[data-resume-yes]').click();
      await expect.poll(async () => Math.abs(await top() + 120), { timeout: 10000 }).toBeLessThan(40);
    });
  }

  // Four articles keep the two languages in separate blocks.
  for (const [saved, opened] of [['en', 'en'], ['zh', 'en']]) {
    test(`the saved place survives two language blocks: ${saved} to ${opened}`, async ({ page }) => {
      const path = lang => (lang === 'en' ? '/en' : '') + '/blog/dry-eye-myths';
      const read = () => page.evaluate(() => JSON.parse(localStorage.getItem('hs:scroll:dry-eye-myths') || '{}'));
      await page.goto(path(saved));
      await page.waitForFunction(() => window.DN && DN._readingReady);
      await expect.poll(async () => {
        await page.evaluate(() => scrollTo({ top: document.documentElement.scrollHeight * 0.4, behavior: 'instant' }));
        return (await read()).y || 0;
      }, { timeout: 15000 }).toBeGreaterThan(1000);
      const place = await read();
      expect(await page.evaluate(id => document.getElementById(id).getClientRects().length, place.id)).toBeGreaterThan(0);
      if (saved === 'en') expect(place.h2).not.toMatch(/[\u4e00-\u9fff]{4}/);
      await page.goto(path(opened));
      await page.locator('#hs-resume-toast [data-resume-yes]').click({ timeout: 10000 });
      await expect.poll(() => page.evaluate(() => scrollY), { timeout: 10000 }).toBeGreaterThan(place.y * 0.8);
    });
  }

  test('headings, lists in boxes and the summary grow with the text size', async ({ page }) => {
    await page.goto('/blog/cataract-surgery-selection');
    await page.waitForFunction(() => window.DN && DN.setFontSize);
    const sizes = () => page.evaluate(() => ['.prose h2', '.prose h3', '.hs-warn-box li', '.hs-warn-title', '.keypoint h3', '.tldr'].map(q => {
      const el = [...document.querySelectorAll(q)].find(e => e.offsetParent);
      return el ? parseFloat(getComputedStyle(el).fontSize) : 0;
    }));
    await page.evaluate(() => DN.setFontSize('M'));
    const normal = await sizes();
    await page.evaluate(() => DN.setFontSize('XL'));
    const large = await sizes();
    normal.forEach((size, i) => { if (size) expect(large[i], String(i)).toBeGreaterThan(size); });
    expect(large[0]).toBeGreaterThan(22);
  });
});

test('dark mode: the warning box, share buttons and header buttons are dark', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('hs_theme', 'dark'));
  await page.goto('/blog/cataract-surgery-selection');
  await expect(page.locator('#hs-copylink')).toBeAttached();
  const light = await page.evaluate(() => {
    const at = color => (color.match(/[\d.]+/g) || []).slice(0, 3).reduce((sum, n) => sum + Number(n), 0) / 3;
    const back = [...document.querySelectorAll('.hs-warn-box, header button, #hs-copylink, [aria-label*="LINE"], [aria-label*="Facebook"]')].filter(e => e.offsetParent);
    return { count: back.length, bright: back.filter(e => at(getComputedStyle(e).backgroundColor) > 128).map(e => e.outerHTML.slice(0, 80)),
      dim: [...document.querySelectorAll('.hs-warn-box :is(p, li)')].filter(e => e.offsetParent && at(getComputedStyle(e).color) < 150).length };
  });
  expect(light.count).toBeGreaterThan(3);
  expect(light.bright).toEqual([]);
  expect(light.dim).toBe(0);
});

test('the header logo has no ground, and its letters follow the theme', async ({ page }) => {
  for (const path of ['/', '/en/about', '/blog/glaucoma-comprehensive-guide', '/exam/login']) {
    await page.goto(path);
    const logo = page.locator('header svg.hs-logo');
    await expect(logo).toHaveCount(1);
    await expect(logo.locator('rect')).toHaveCount(0);
    await expect(page.locator('header img')).toHaveCount(0);
    const inks = [];
    for (const theme of ['light', 'dark']) {
      await page.evaluate(t => { document.documentElement.dataset.theme = t; }, theme);
      inks.push(await logo.locator('path').first().evaluate(el => getComputedStyle(el).stroke));
    }
    expect(inks).toEqual(['rgb(47, 74, 102)', 'rgb(183, 216, 245)']);
    // Dark now: the site name is light on every page, not the dark gradient.
    await expect(page.locator('header .blue-text').first()).toHaveCSS('color', 'rgb(183, 216, 245)');
    await expect(page.locator('header .blue-text').first()).toHaveCSS('background-image', 'none');
    // The gradient of the site name reaches below the line, where the tail of the y is.
    const name = page.locator('header .blue-text').first();
    expect(await name.evaluate(el => parseFloat(getComputedStyle(el).paddingBottom))).toBeGreaterThan(2);
  }
});
