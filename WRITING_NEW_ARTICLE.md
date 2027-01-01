# Writing a new article for HsiaoEye

Quick reference for adding a new patient-education article.

## Checklist

When you add a new article, **four** places need updating:

1. ✅ Create `blog/<slug>.html` (the article itself)
2. ✅ Add an entry to `DN.ARTICLES` in `blog/blog-shared.js`
3. ✅ Add a card to `index.html` (homepage "最新文章" list)
4. ✅ Add a card to `blog/index.html` and a tile to `blog/topics.html`

CI check `_check_article_listings.py` enforces (2)–(4) — any drift fails the build.

Then run the **full build chain** below. Order matters — `halfwidth_to_fullwidth.py`
must run first (so EN mirror gets full-width zh punctuation), and `_gen_csp_hashes.py`
must run last (so hashes match the final HTML state).

```bash
# Optional for new or updated share cards:
python _gen_og_images.py
# build-chain:start
python halfwidth_to_fullwidth.py
python _gen_exam.py
python _gen_site_chrome.py
python _normalize_reviewed_by.py
python _normalize_entity_links.py
python _inject_speed_insights.py
python _gen_feeds.py
python _gen_related.py
python _gen_serp_meta.py
python _gen_diagram_readers.py
python _gen_reader_navigation.py
python _gen_blog_filter.py
python _gen_faqpage_jsonld.py
python _gen_en_pages.py
python _gen_search_index.py
python _gen_api_content_snapshot.py
python _gen_llms_txt.py
python _gen_llms_full_txt.py
python _gen_opensearch.py
python _gen_profile_schema.py
python _gen_site_graph.py
python _gen_route_canonicals.py
python _apply_i_series.py
python _apply_a11y_vt.py
python _apply_trusted_types.py
python _apply_f10_image_priority.py
python _normalize_skiplinks.py
python _extract_critical_css.py
python _gen_csp_hashes.py
# build-chain:end
python validate.py
```

### Idempotency warning

Some generators are **not perfectly idempotent on the first run** — re-running
the chain once or twice may produce additional small changes:

- `_gen_serp_meta.py` propagates `og:image:alt` into inner JSON-LD `image.name`
  and `image.caption`; if the new `og:image:alt` differs from the previous one,
  the inner copies update on a second pass.
- `_gen_profile_schema.py` and `_gen_site_graph.py` interact on the EN
  `about.html` (profile script writes ZH strings first; site-graph then
  overrides EN strings). Always run both, profile-schema **before** site-graph.
- `_gen_csp_hashes.py` re-hashes after any HTML mutation, so it always runs last.

If CI flags drift after a push, **run the full chain twice locally**, commit
the resulting changes, and push again.

### Quick chain (paste-and-go, one line)

```bash
# Optional for new or updated share cards:
python _gen_og_images.py
# build-chain:start
python halfwidth_to_fullwidth.py
python _gen_exam.py
python _gen_site_chrome.py
python _normalize_reviewed_by.py
python _normalize_entity_links.py
python _inject_speed_insights.py
python _gen_feeds.py
python _gen_related.py
python _gen_serp_meta.py
python _gen_diagram_readers.py
python _gen_reader_navigation.py
python _gen_blog_filter.py
python _gen_faqpage_jsonld.py
python _gen_en_pages.py
python _gen_search_index.py
python _gen_api_content_snapshot.py
python _gen_llms_txt.py
python _gen_llms_full_txt.py
python _gen_opensearch.py
python _gen_profile_schema.py
python _gen_site_graph.py
python _gen_route_canonicals.py
python _apply_i_series.py
python _apply_a11y_vt.py
python _apply_trusted_types.py
python _apply_f10_image_priority.py
python _normalize_skiplinks.py
python _extract_critical_css.py
python _gen_csp_hashes.py
# build-chain:end
python validate.py
```

---

## Article HTML structure

Use an existing article as a template — `blog/toric-iol-astigmatism-cataract-review.html` is the current reference (2026-05 patterns).

### Head section (essential)

```html
<head>
<script>
  // Auto cache-bust on stale SW. Copy from any existing article.
</script>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<title>… | HsiaoEye · 蕭閔謙醫師</title>
<meta name="description" content="…">   <!-- 100–170 chars -->
<meta name="theme-color" content="#3a5a7c">
<meta name="keywords" content="…">

<link rel="canonical" href="https://hsiao.chendermatologist.com/blog/<slug>">
<link rel="alternate" hreflang="x-default" href="…">
<link rel="alternate" hreflang="zh-Hant-TW" href="…">
<link rel="alternate" hreflang="en" href="…/en/…">

<!-- Open Graph + Twitter cards -->
<!-- JSON-LD: MedicalScholarlyArticle + BreadcrumbList + FAQPage (if Q&A present) -->
</head>
```

### Body sections

- **Hero figure**: `<figure class="article-fig">` with inline SVG. Must have `viewBox` AND `aspect-ratio` (set by `_apply_a11y_vt.py`). First `<img>` gets `fetchpriority="high"` auto-applied.
- **Section H2s**: numbered `一、`, `二、` …. Conventional order: 開場 → Q&A → 重點總整 → 背景 → 適應症 → 細節 → 進階 → 結語 → 參考文獻
- **No disclaimer block** (owner 2026-10-17): the site footer on every page already carries the medical disclaimer, so articles do not add their own 免責聲明 box. Study limitations, conflict-of-interest notes or red-flag advice that belong to this article go in a `<div class="hs-article-note">` (no ⚠️ / 免責聲明 label).

### Bilingual content pattern

Every visible text element should pair `data-zh` and `data-en`:

```html
<p data-zh="醫師，我覺得眼睛超乾，但檢查說沒事…"
   data-en="Doctor, my eyes feel terrible but the exam looks fine…">
  醫師，我覺得眼睛超乾，但檢查說沒事…
</p>
```

The visible text inside the tags is the ZH default. At build time, `_gen_en_pages.py` swaps `data-en` value into the inner HTML for `/en/` pages (so Google sees real English). At runtime, `DN.applyTextOnly()` swaps based on the lang toggle.

**Important — when you edit the visible text, also update `data-zh`** (the admin WYSIWYG does this automatically via `_sanitizeForSerialize()` in `blog/blog-admin.js`, but manual edits need manual sync).

## Reusable CSS components

All defined in `assets/article.css` (defensive inline copies in each article too):

| Class | Use case |
|---|---|
| `.hs-article-note` | Article-specific note (study limits, COI, NHI source date) — not a disclaimer |
| `.hs-redflag-box` + `.hs-redflag-title` + `.hs-redflag-list` | 🚨 急診紅旗 — clinical "see doctor now" warning |
| `.hs-warn-box` + `.hs-warn-title` | ⚠️ 警示框 — yellow advisory |
| `.hs-tip-box` + `.hs-tip-title` | 💡 提示框 — green tip / suggestion |
| `.hs-related-box` + `.hs-related-pills` + `.hs-related-pill` | Topic silo cross-link box at bottom |
| `.ted-table` | Clinical comparison tables (used in TED article, generic) |
| `.hs-paper-badge` | 📑 「最新研究解析」 badge |
| `.myth-card` + `.myth` + `.truth` | Q&A pattern for myths / misconceptions |
| `.keypoint` + `<h3>` 30秒重點 + `<ul>` | TL;DR keypoint box near top |
| `.references` + `<ol>` | Vancouver-style reference list at end |

## Cross-linking related articles

Do not add a 「📚 HsiaoEye「…」系列文章」 `.hs-tip-box` or a 「依照你的問題閱讀」
`.hs-reading-path` block (both removed site-wide at the owner's request,
2026-10-17). Related articles are linked by the generated 「你可能也會想看」
cards (`_gen_related.py`) and by in-text links.

## 健保條文引用

HsiaoEye 採嚴格規則：**只寫衛福部「全民健康保險藥品給付規定」實際有列的條文**。

如果該藥物沒在 docx 內，文章要明寫「健保未收載 → 全自費」並用 `.hs-warn-box` 突顯。

完整速查表見 user memory `hsiao_eye_nhi_reference.md`：
- §1.5.1 Pilocarpine
- §14.1 青光眼
- §14.4.1 quinolones (cataract postop)
- §14.5 人工淚液
- §14.8 Ketorolac
- §14.9.3 Cyclosporine
- §14.9.6 0.01% atropine (兒童近視 since 112/5/1)
- ❌ 未收載：Teprotumumab、Lifitegrast、0.05% atropine、Toric IOL、OK 鏡、近視雷射

**IOL（含 toric / multifocal）不在「藥品給付規定」內，屬「特殊材料給付規定」 — 文章要明寫此區別。**

## Categories (DN.ARTICLES `cat` field)

| `cat` value | Chinese label | English label | Usage |
|---|---|---|---|
| `alert` | 警訊辨識 | Red Flags | "急性發作" / "急診紅旗" articles |
| `rx` | 衛教 | Patient Ed | Standard treatment / disease-overview articles |
| `myth` | 迷思澄清 | Myth-busting | "X 大迷思" structured myth-card articles |
| `notes` | 學習筆記 | Notes | Internal / residency-oriented deep-dives |
| `research` | 最新研究 | Latest Research | "2026 X study" digest articles |

## Date conventions

- `date:` field in DN.ARTICLES = 西元 YYYY-MM-DD (e.g., `'2026-05-17'`)
- Article visible date can be Republic of China year (民國) — e.g., 「115/4/23 公告版本」
- Last updated badge in head: `更新日期 · 2026-05-17`

## Service Worker version

After adding any new article, no manual SW bump needed unless you also changed `blog/blog-shared.js` structure. Cache-bust stamp (`T='20260643x'` near top of every HTML) only needs bumping when structural JS changes occur.

## Testing locally

After saving, run:

```bash
python validate.py                    # title / description / OG / a11y
python _check_meta.py                 # SEO meta
python _check_internal_links.py       # 404 detection
python _check_bilingual_attrs.py      # data-zh / data-en pairs
python _check_article_listings.py     # all 4 places updated?
```

If any fail, fix and re-run. CI runs the same checks.

## Common pitfalls

1. **Forgot to add to `blog/index.html` or `topics.html`** — `_check_article_listings.py` catches this.
2. **`data-en` attribute contains escaped `\"` instead of `&quot;`** — breaks both client toggle AND `_gen_en_pages.py` swap. Use `&quot;` for inner quotes.
3. **Description >170 chars** — Google truncates; CI warns.
4. **First `<img>` missing `fetchpriority="high"`** — `_apply_f10_image_priority.py` adds it but only after a clean run.
5. **NHI claims without docx verification** — easy to make up plausible-sounding rules. Always cross-reference the user memory NHI reference file before publishing.

## See also

- `blog/blog-shared.js` — runtime behaviour reference
- `_gen_en_pages.py` — how EN mirror is built (content swap algorithm)
- `_apply_a11y_vt.py` / `_apply_i_series.py` / `_apply_f10_image_priority.py` — post-write transforms

## Before pushing a new or unpublished article

```bash
python _check_pubmed_refs.py --update   # fetch the record of every new DOI / PubMed link
python _run_pagefind.py                 # add the page to the site search (or remove it)
```

`lastReviewed` stays at the published date until the physician re-reads the article and
runs `python _record_review.py <slug>`.

