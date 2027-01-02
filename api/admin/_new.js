/**
 * POST /api/admin/new — create an unpublished noindex article draft.
 *
 * Body: { slug, titleZh, titleEn, tagZh, tagEn, cat }
 *
 * What it does:
 * Drafts are deliberately NOT added to DN.ARTICLES. Publishing requires the
 * full article pipeline so listings, feeds, English mirrors, search, OG cards,
 * structured data, and CSP stay consistent. The draft HTML and draft manifest
 * are written in one atomic git commit.
 *
 * After commit, user must `git pull` before doing local edits.
 */
import { requireAdmin, ghGetFile, ghCommitFiles } from './_auth.js';

const DRAFTS_PATH = '_cms/admin-drafts.json';

const MAX_TITLE_LEN = 120;
const MAX_TAG_LEN = 60;

function cleanText(value, maxLen) {
  const s = String(value || '').trim().replace(/\s+/g, ' ');
  if (!s || s.length > maxLen || /[\u0000-\u001f\u007f<>]/.test(s)) return null;
  return s;
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, ch => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[ch]);
}

function buildJsonLd(vars) {
  return JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'MedicalScholarlyArticle',
    headline: vars.rawTitleZh,
    description: `${vars.rawTitleZh} — HsiaoEye 眼科衛教筆記。`,
    datePublished: vars.today,
    dateModified: vars.today,
    inLanguage: 'zh-Hant-TW',
    author: { '@type': 'Person', name: '蕭閔謙 醫師' },
    publisher: {
      '@type': 'Person',
      name: '蕭閔謙 醫師',
      url: 'https://hsiao.chendermatologist.com/',
    },
    image: 'https://hsiao.chendermatologist.com/icon-512.png',
    mainEntityOfPage: `https://hsiao.chendermatologist.com/blog/${vars.slug}`,
  }).replace(/</g, '\\u003c');
}

const TEMPLATE = (vars) => `<!doctype html>
<html lang="zh-Hant-TW">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
<title>${vars.titleZh} | HsiaoEye · 蕭閔謙醫師</title>
<meta name="description" content="${vars.titleZh} — 蕭閔謙醫師（眼科）整理的衛教筆記。" />
<meta name="theme-color" content="#3a5a7c" />
<meta name="keywords" content="${vars.tagZh},${vars.tagEn},蕭閔謙醫師,眼科衛教,HsiaoEye" />
<meta name="author" content="蕭閔謙 醫師 · HsiaoEye" />
<meta name="robots" content="noindex,nofollow,noarchive" />

<link rel="canonical" href="https://hsiao.chendermatologist.com/blog/${vars.slug}" />

<link rel="icon" type="image/svg+xml" href="/icon.svg?v=2" />
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png?v=2" />
<link rel="manifest" href="/manifest.json" />

<meta property="og:type" content="article" />
<meta property="og:url" content="https://hsiao.chendermatologist.com/blog/${vars.slug}" />
<meta property="og:title" content="${vars.titleZh}" />
<meta property="og:description" content="${vars.titleZh} — HsiaoEye 眼科衛教筆記。" />
<meta property="og:image" content="https://hsiao.chendermatologist.com/icon-512.png" />
<meta property="og:locale" content="zh_TW" />
<meta property="og:site_name" content="HsiaoEye" />

<link rel="dns-prefetch" href="https://www.googletagmanager.com" />
<link rel="dns-prefetch" href="https://www.google-analytics.com" />
<link rel="preload" as="style" href="/assets/app.css?v=20260755" />
<link rel="preconnect" href="https://fonts.googleapis.com" /><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link rel="preload" as="style" href="https://fonts.googleapis.com/css2?family=Fraunces:wght@600&family=Inter:wght@600&family=JetBrains+Mono:wght@500&family=Noto+Serif+TC:wght@700&display=swap" id="hs-fonts" /><noscript><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:wght@600&family=Inter:wght@600&family=JetBrains+Mono:wght@500&family=Noto+Serif+TC:wght@700&display=swap" /></noscript><script>(function(){var l=document.getElementById('hs-fonts');if(!l)return;function apply(){l.rel='stylesheet';}l.addEventListener('load',apply,{once:true});if(window.performance&&performance.getEntriesByName&&performance.getEntriesByName(l.href).length)apply();})();</script>
<link rel="stylesheet" href="/assets/app.css?v=20260755" />
<link rel="preload" as="style" href="/assets/article.css?v=20260755" />
<link rel="stylesheet" href="/assets/article.css?v=20260755" />
<style>
  :root{
    --bg:#faf7f2; --surface:#ffffff; --ink:#2a2620; --ink-2:#5e574e; --muted:#8b8378;
    --teal:#6b8caf; --teal-deep:#3a5a7c; --teal-bright:#a4c4dd; --mint-soft:#dcd9d1;
    --blue:#6b8caf; --blue-deep:#3a5a7c; --blue-soft:#d6e4f0;
    --gold:#c9a961; --border:#dcd5c8; --line:#ebe4d8;
  }
  html,body{ background:var(--bg); color:var(--ink); font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'PingFang TC','Noto Sans TC','Microsoft JhengHei',sans-serif; }
  body::before{ content:''; position:fixed; inset:0; pointer-events:none; z-index:-1; background: radial-gradient(800px 500px at 12% -8%, rgba(143,179,212,.18), transparent 60%), linear-gradient(180deg,#f7f5f0 0%, #fbfaf6 40%, #f7f5f0 100%); }
  .blue-text{ background:linear-gradient(180deg,#6b8caf 0%, #243b56 100%); -webkit-background-clip:text; background-clip:text; color:transparent; }
  .lang-select{ appearance:none; padding:6px 26px 6px 12px; font-size:12px; font-weight:600; color:var(--ink); border:1px solid var(--border); border-radius:9999px; background:#fff; cursor:pointer; }
</style>

<script type="application/ld+json">
${vars.jsonLd}
</script>

<script defer src="/assets/telemetry.js?v=20260755"></script>
</head>
<body class="font-sans antialiased text-ink-900">
<style>.dn-skiplinks{position:absolute;left:-9999px;top:auto;z-index:9999}.dn-skiplinks:focus-within{position:fixed;top:8px;left:8px;display:flex;gap:6px}.dn-skiplinks a{background:#0c5159;color:#fff;padding:8px 14px;border-radius:8px;text-decoration:none;font-size:13px;font-weight:600;box-shadow:0 4px 12px rgba(0,0,0,.2)}.dn-skiplinks a:focus{outline:2px solid #fff;outline-offset:2px}</style><nav class="dn-skiplinks" aria-label="Skip navigation"><a href="#main-content" data-zh="跳至主要內容" data-en="Skip to main content">跳至主要內容</a></nav>

<header class="sticky top-0 z-40 backdrop-blur border-b" style="background:rgba(247,245,240,.92); border-color:var(--border)">
  <div class="max-w-6xl mx-auto px-5 sm:px-8">
    <div class="h-16 flex items-center justify-between gap-4">
      <a href="/" class="flex items-center gap-3 min-w-0">
        <svg class="hs-logo w-9 h-9 flex-shrink-0" width="36" height="36" viewBox="-8 -8 216 216" color="#2f4a66" aria-hidden="true"><path d="M7 0V92M85 0V92M7 46H85M115 0V92M193 0V92M92 115H46A39 39 0 0 0 46 193H92" fill="none" stroke="currentColor" stroke-width="14"/><path d="M108.00 0.00L126.39 0.00L154.00 32.41L181.61 0.00L200.00 0.00L154.00 54.00Z" fill="currentColor"/><path d="M106 154Q154 76 202 154Q154 232 106 154Z" fill="#8fb3d4"/><circle cx="154" cy="154" r="20" fill="#2f4a66"/><circle cx="147" cy="147" r="6" fill="#fdfcfa"/></svg>
        <div class="min-w-0 leading-tight">
          <div class="font-display font-semibold text-[16px] sm:text-[18px] blue-text">HsiaoEye</div>
          <div class="text-[10.5px] sm:text-[11.5px] text-ink-500 mt-0.5 truncate" data-zh="蕭閔謙醫師 · 眼科衛教筆記" data-en="Dr. Min-Chien Hsiao · Ophthalmology Notes">蕭閔謙醫師 · 眼科衛教筆記</div>
        </div>
      </a>
      <div class="flex items-center gap-2 sm:gap-3 flex-shrink-0">
        <a href="/blog" class="hidden sm:inline-flex items-center px-3 py-1.5 rounded-full text-[12px] font-semibold" style="color:var(--blue-deep)" data-zh="衛教文章" data-en="Articles">衛教文章</a>
        <a href="/exam" class="hidden sm:inline-flex items-center px-3 py-1.5 rounded-full text-[12px] font-semibold" style="color:var(--blue-deep)" data-zh="眼科專科醫師考試" data-en="Board Exam">眼科專科醫師考試</a>
        <a href="/about" class="hidden sm:inline-flex items-center px-3 py-1.5 rounded-full text-[12px] font-semibold" style="color:var(--blue-deep)" data-zh="關於我" data-en="About">關於我</a>
        <button type="button" aria-label="搜尋" title="搜尋 (Cmd/Ctrl + K)" class="inline-flex items-center justify-center w-9 h-9 rounded-full" style="background:#fff;border:1px solid var(--border);color:var(--blue-deep)">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.5" y2="16.5"/></svg>
        </button>
        <select id="langToggle" class="lang-select" aria-label="Language">
          <option value="zh">中文</option>
          <option value="en">EN</option>
        </select>
      </div>
    </div>
  </div>
</header>

<main id="main-content">

<section class="pt-12 sm:pt-14 pb-6">
  <div class="max-w-3xl mx-auto px-5 sm:px-8">
    <div class="text-[11px] uppercase tracking-[.24em] font-semibold mb-3" style="color:var(--blue-deep)" data-zh="衛教 · ${vars.tagZh}" data-en="Patient Ed · ${vars.tagEn}">衛教 · ${vars.tagZh}</div>
    <h1 class="font-display font-bold leading-[1.18] text-[32px] sm:text-[44px]" style="color:var(--ink)">
      <span data-zh="${vars.titleZh}" data-en="${vars.titleEn}">${vars.titleZh}</span>
    </h1>
    <p class="mt-6 text-[15.5px] leading-[1.95] tldr" style="color:var(--ink-2)">
      在這裡寫一段精簡的引言（TLDR）—— 點開 admin 模式（網址加 ?admin=1）即可所見即所得編輯。
    </p>
  </div>
</section>

<article class="max-w-3xl mx-auto px-5 sm:px-8 mb-16">

<div id="proseZh" class="prose">

<h2 id="section-1">第一段標題</h2>
<p data-zh="從這裡開始寫文章內容。在 admin 模式下，選取文字後會出現浮動工具列。" data-en="Start writing here. Select text in admin mode to open the formatting toolbar.">從這裡開始寫文章內容。在 admin 模式下，選取文字後會出現浮動工具列。</p>

<h2 id="section-2">第二段標題</h2>
<p data-zh="每個章節標題都會自動進入文章大綱。" data-en="Each section heading is added to the article outline automatically.">每個章節標題都會自動進入文章大綱。</p>

<h2 id="references">主要參考文獻</h2>
<ol class="references">
  <li>第一篇文獻 — 期刊年份。</li>
</ol>

</div>

</article>
</main>

<footer class="mag-footer cv-auto-short">
  <div class="mag-foot-top">
    <div class="mag-foot-brand">
      <h2 class="mag-foot-brand-h3" data-zh="HsiaoEye<br>蕭閔謙醫師 眼科筆記" data-en="HsiaoEye<br>Dr. Min-Chien Hsiao · Ophthalmology Notes">HsiaoEye<br>蕭閔謙醫師 眼科筆記</h2>
    </div>
    <div class="mag-foot-cols">
      <div>
        <h3 data-zh="網站" data-en="Site">網站</h3>
        <ul>
          <li><a href="/" data-zh="首頁" data-en="Home">首頁</a></li>
          <li><a href="/blog" data-zh="衛教文章" data-en="Articles">衛教文章</a></li>
          <li><a href="/about" data-zh="關於作者" data-en="About">關於作者</a></li>
        </ul>
      </div>
      <div>
        <h3 data-zh="關於" data-en="About">關於</h3>
        <ul>
          <li><a href="/privacy" data-zh="隱私權政策" data-en="Privacy">隱私權政策</a></li>
          <li><a href="mailto:f94001115@gmail.com" data-zh="聯絡 Email" data-en="Contact">聯絡 Email</a></li>
        </ul>
      </div>
      <div>
        <h3 id="dn-subscribe" data-zh="訂閱" data-en="Subscribe">訂閱</h3>
        <ul>
          <li><a href="/blog/feed.xml">RSS Feed</a></li>
          <li><a href="/blog/atom.xml">Atom Feed</a></li>
        </ul>
      </div>
    </div>
  </div>

  <div class="mag-foot-disclaimer">
    <span class="mag-disc-tag">Disclaimer</span>
    <p data-zh="本網站內容僅作為一般醫學教育與資訊參考，不構成個別醫療建議，亦不能取代面對面的問診、檢查與處方。任何用藥、停藥、調整劑量或就醫決定，請以您的主治醫師判斷為準。" data-en="This website is for general medical education and information only. It is not individual medical advice and cannot replace an in-person consultation, examination or prescription. For any decision to start, stop or adjust a medication, or to seek care, follow your treating physician's judgement.">本網站內容僅作為一般醫學教育與資訊參考，不構成個別醫療建議，亦不能取代面對面的問診、檢查與處方。任何用藥、停藥、調整劑量或就醫決定，請以您的主治醫師判斷為準。</p>
  </div>

  <div class="mag-foot-bot">
    <span>© <span id="yr">2026</span> Min-Chien Hsiao M.D. · <span data-zh="眼科衛教筆記" data-en="Ophthalmology Notes">眼科衛教筆記</span></span>
    <span data-zh="Made with patience, in Taiwan." data-en="Made with patience, in Taiwan.">Made with patience, in Taiwan.</span>
  </div>
</footer>

<script src="/blog/blog-shared.min.js?v=20260755" defer></script>
<script>document.addEventListener('DOMContentLoaded', function () { if (window.DN) DN.initBlog({}); });</script>
</body>
</html>
`;

export function todayISO(now = new Date()) {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Taipei',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(now);
}

export default async function handler(req, res) {
  if (!requireAdmin(req, res)) return;
  if (req.method !== 'POST') return res.status(405).json({ error: 'Method not allowed' });

  let body = req.body;
  if (typeof body === 'string') { try { body = JSON.parse(body); } catch (e) { body = {}; } }
  const { slug, titleZh, titleEn, tagZh, tagEn, cat } = body || {};

  if (!slug || !/^[a-z0-9-]+$/.test(slug)) return res.status(400).json({ error: 'Invalid slug' });
  if (!titleZh || !titleEn || !tagZh || !tagEn) return res.status(400).json({ error: 'Missing required fields' });
  const rawTitleZh = cleanText(titleZh, MAX_TITLE_LEN);
  const rawTitleEn = cleanText(titleEn, MAX_TITLE_LEN);
  const rawTagZh = cleanText(tagZh, MAX_TAG_LEN);
  const rawTagEn = cleanText(tagEn, MAX_TAG_LEN);
  if (!rawTitleZh || !rawTitleEn || !rawTagZh || !rawTagEn) {
    return res.status(400).json({ error: 'Invalid title/tag text' });
  }
  const validCats = ['alert', 'rx', 'myth', 'notes', 'research'];
  const safeCat = validCats.includes(cat) ? cat : 'myth';

  const today = todayISO();

  try {
    // 1. Check article doesn't already exist
    const existing = await ghGetFile(`blog/${slug}.html`);
    if (existing) {
      return res.status(409).json({ error: `Article ${slug}.html already exists` });
    }

    // 2. Reject a slug already present in the public catalog.
    const sharedJs = await ghGetFile('blog/blog-shared.js');
    if (!sharedJs) return res.status(500).json({ error: 'blog-shared.js not found' });
    if (new RegExp(`slug\\s*:\\s*'${slug.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}'`).test(sharedJs.content)) {
      return res.status(409).json({ error: `Article ${slug} is already registered in DN.ARTICLES` });
    }

    // 3. Update the deployment-excluded CMS draft manifest.
    const draftFile = await ghGetFile(DRAFTS_PATH);
    let draftState = { drafts: {} };
    if (draftFile) {
      try { draftState = JSON.parse(draftFile.content); } catch (e) { draftState = { drafts: {} }; }
    }
    draftState.drafts = draftState.drafts || {};
    if (draftState.drafts[slug]) {
      return res.status(409).json({ error: `Draft ${slug} already exists` });
    }
    draftState.drafts[slug] = {
      slug,
      title: rawTitleZh,
      title_en: rawTitleEn,
      cat: safeCat,
      tag: rawTagZh,
      tag_en: rawTagEn,
      date: today,
      status: 'draft',
    };

    // 4. Create draft HTML + manifest in one commit.
    const html = TEMPLATE({
      slug,
      titleZh: escapeHtml(rawTitleZh),
      titleEn: escapeHtml(rawTitleEn),
      tagZh: escapeHtml(rawTagZh),
      tagEn: escapeHtml(rawTagEn),
      rawTitleZh,
      today,
      jsonLd: buildJsonLd({ slug, rawTitleZh, today }),
    });
    const created = await ghCommitFiles([
      { path: `blog/${slug}.html`, content: html, expectedSha: null },
      {
        path: DRAFTS_PATH,
        content: JSON.stringify(draftState, null, 2) + '\n',
        expectedSha: draftFile ? draftFile.sha : null,
      },
    ], `admin: create draft ${slug}`);

    res.status(200).json({
      ok: true,
      draft: true,
      slug,
      commit: created.commitSha,
      message: 'Unpublished draft created as noindex. Run the full publication pipeline before adding it to DN.ARTICLES.',
    });
  } catch (e) {
    res.status(500).json({ error: String(e.message || e) });
  }
}
