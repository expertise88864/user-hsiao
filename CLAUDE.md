# Claude Code instructions for HsiaoEye

## 最新使用者定案：所有 review 與第二意見一律 Gemini 4 Neon／high（2026-12-23；2026-12-19 起原為 xhigh，因太花額度改 high）

本節優先於下方及舊文件中所有 `gpt-6.3-astra`、`gpt-6.2-astra`、`gpt-6.1-sol` 的審查模型敘述（一律讀成 Gemini 4 Neon／high）；每個 PR 審一次、read-only、逐條驗證 finding、`--resume` 到 APPROVE、一次 `--rebuttal`、quota-pending、CI、資料保護、醫療內容核可與視覺基準人工確認等流程不變。
- diff review、PR review、續審、反駁續審、quota-pending 補審，以及諮詢第二意見，一律 Antigravity CLI（`agy`）的 `gemini-4-neon-high`，經 `tools/pr_review.py` → `tools/gemini_review.py`；第二意見用 `python tools/gemini_review.py ask <問題檔>`。不得 fallback 到其他模型或 effort，不再使用 `codex exec`／`scripts/codex_review.sh`（舊 wrapper 與 `scripts/codex_review_identity.py` 暫留未用，刪除需使用者同意）。
- commit status 改為 `gemini-review/gemini-4-neon-high`（`tools/pr_review.py`、`_delivery.py` 同步）；推 main 只認這個 context。`gemini-review/gemini-4-neon-xhigh` 與所有 `codex-review/gpt-*` context 的 APPROVE 只代表切換前已審（`--pending` 不再列出），不能推 main；它們的 quota-pending 以新模型補審，舊的續審綁定與未記錄裁決不能續審或補登。
- `agy` 沒有唯讀沙箱，wrapper 自己 fail closed：唯讀代理 `ro-reviewer`（只有讀檔與執行指令，無網路搜尋／瀏覽器／子代理／MCP，定義檔逐字比對）、`tools/gemini_review_settings.json`（拒絕寫檔與 URL，只允許純 git 唯讀子指令）、跑完稽核每個工具步驟與 HEAD／工作樹不變，並從本機對話紀錄證明每次生成都是 `gemini-4-neon` + high 代碼；證明不了就不算一輪（exit 6）。`last_identity.json` 不再產生：wrapper 回 APPROVE／REQUEST_CHANGES 的 exit code 就是證明。
- 補審舊 PR 仍用 `git worktree add --detach DIR <head>` 加 `python tools/pr_review.py --pr N --checkout DIR`；DIR 必須是本 checkout 的 worktree（另 clone 的不收），`.codex-review/` 狀態留在執行工具的這份 checkout。
- `tools/gemini_review_settings.json` 位在會部署的 `tools/`，已列入 `.vercelignore` 與 `_check_deploy_exposure.py`，不對外發佈。
- 只認 Antigravity CLI 1.6.1（winget `Google.AntigravityCLI`，2026-12-19 安裝並登入 Google AI Pro）；升級前須重新核對模型代碼，否則 fail closed。

## 舊定案：所有 review 與第二意見一律 gpt-6.3-astra／medium（2026-12-12，已由上方 2026-12-19 取代）

本節優先於下方及舊文件中所有 `gpt-6.2-astra`、`gpt-6.1-sol`／`xhigh` 的審查模型敘述（下方 2026-11-18 一節已由本節取代）；其餘流程不變。
- 所有 PR（首審、續審、反駁續審、pending 補審）與「諮詢第二意見」的 `codex exec` 一律 `gpt-6.3-astra`、reasoning effort `medium`、唯讀；不得 fallback 到其他模型或 effort，證明不了實際模型就 fail closed。
- commit status 名稱改為 `codex-review/gpt-6.3-astra`（`tools/pr_review.py`、`_delivery.py`、`scripts/codex_review.sh`、`scripts/codex_review_identity.py` 同步）；推 main 只認這個 context。`--pending` 與補審的 base 復原同時認得舊的 `codex-review/gpt-6.2-astra` 與 `codex-review/gpt-6.1-sol` status（舊 APPROVE 視為已審），但它們不能推 main；gpt-6.2-astra 的綁定或未記錄裁決不能續審或補登。
- 需要 Codex CLI 0.177.3 以上（2026-12-12 實測 0.169.1 被拒）；wrapper 仍只用原生 `codex.exe`、挑本機版本最高者。不支援時先問使用者，不得降級。

## 已由 2026-12-12 定案取代：所有 PR 審查改為 gpt-6.2-astra／medium（2026-11-18）

本節優先於下方及舊文件中所有「gpt-6.1-sol」「xhigh」的審查模型與 effort 敘述；其餘流程（每個 PR 審一次、read-only、`--ignore-user-config`、逐條驗證 finding、`--resume` 直到 APPROVE、一次 `--rebuttal`、quota-pending、CI 與資料保護）不變。
- 所有 PR（首審與續審）一律 `gpt-6.2-astra`、reasoning effort `medium`；不得 fallback 到其他模型或 effort，證明不了實際模型就 fail closed。
- commit status 名稱改為 `codex-review/gpt-6.2-astra`（`tools/pr_review.py`、`_delivery.py`、`scripts/codex_review.sh`、`scripts/codex_review_identity.py` 同步）。
- wrapper 自動挑本機版本最高的 Codex CLI，但**不可經 npm 的 `codex.cmd` 批次檔執行**：Windows 批次檔會把多行 prompt 截成第一行（2026-11-18 實測，審查者只收到第一行）。選擇時改用它背後的原生 `codex.exe`，指定 `.cmd`／`.bat` 會被拒絕；identity 檢查比對 session 紀錄中審查者實際收到的 prompt，不一致就不算一輪。APPROVE／REQUEST_CHANGES 必須附這個 prompt 證明（`last_identity.json` 的 `promptVerified`，且為同一 session），續審綁定與 `--retry-record` 補登也都要求它。
- 補審切換前發佈的舊 PR：不可在舊 head 的 checkout 內跑（會連舊 wrapper 一起用）；另開 `git worktree add --detach DIR <head>`，以目前的工具執行 `python tools/pr_review.py --pr N --checkout DIR`。`--pending` 與補審的 base 復原同時認得舊的 `codex-review/gpt-6.1-sol` status（舊 APPROVE 視為已審）；新結論一律只記在 `codex-review/gpt-6.2-astra`。

## 最新使用者定案：每個 PR review 一次（2026-10-15）

本節優先於下方及舊文件中所有「逐 commit review」「review trailer」「audit commit」規則；模型、CI、資料保護、醫療內容核可與視覺基準人工確認要求不變。
- 不再逐 commit review，也不用 pre-commit／commit-msg hook 審查；commit 不需要 review trailer。
- 分支推上 `codex/*` 後執行 `python tools/pr_review.py`：開（或找到）指向 main 的 same-repository PR，以 `gpt-6.3-astra`／`medium`（2026-12-12 起）經 `scripts/codex_review.sh` 唯讀審查 `merge-base(main, head)..head` 整段 diff（wrapper 以 session 紀錄驗證實際模型），結論與 findings 寫成 PR comment，並在 exact head SHA 設 `codex-review/gpt-6.3-astra` commit status。
- findings 逐條驗證（CONFIRMED／REJECTED／UNCERTAIN），只修 CONFIRMED；修正後 push，再跑 `python tools/pr_review.py --resume`（同一 session）直到 APPROVE。head 一變，舊 APPROVE 即作廢。
- 有 finding 經驗證為 REJECTED、程式不該改時：把證據寫成反駁檔（不可含 diff），執行 `python tools/pr_review.py --resume --rebuttal 反駁檔`，在同一 session 請審查者重新查證；同一 head 只能反駁一次，審查者不接受就維持 REQUEST_CHANGES（使用者定案 2026-10-15）。
- 推 main 時 pre-push hook（`_delivery.py`）除候選 CI 外，還要求 exact head 有本人建立的 APPROVE status，且審查範圍涵蓋所有要進 main 的 commit。額度不足時 status 為 quota-pending：可照常發佈但不是通過；額度恢復後用 `python tools/pr_review.py --pending` 找出並補審，結果寫在同一 PR。
- 不再產生 audit commit；「空 audit commit 也走候選流程」已刪除。純文件變更仍走候選分支、CI 與 PR review。
- 切換前帶 `Claude-Opus-5-Review: pending` 的舊 commit 仍以 `claude-opus-5-5`／high 補審，結果記在 PR comment 或 issue，不再寫 audit commit。

## 最新使用者定案：遠端 CI 候選驗證與正式發佈（2026-09-06）
本節取代下方／舊任務／舊排程中「每次候選 push 前完整本機 CI」及「直接推 main 再修」的規則；不變更醫療內容核可、獨立 Codex/Claude review 或資料保護要求。
- 四個專案採本機快速檢查與相關回歸測試 → codex/* 候選分支 → 完整遠端 CI → 已驗證同一 SHA 才正常快轉進 main；候選 push 不要求先有完整本機 CI。
- 使用 _delivery.py 與 _delivery_policy.json；正式 push 的 pre-push hook 必須驗證 exact SHA 的候選 push workflows/jobs/steps 成功，並確認最新 main 是候選祖先。新的修改、生成、整合或 rebase 使旧證據失效。
- 網站還須 same-repository PR、exact-SHA Vercel Preview 與瀏覽器檢查；Vercel 正式建置前另驗證候選 CI，未驗證版本不可上線。部署成功不等於 CI 通過。
- HsiaoEye 視覺基準只能由 Ubuntu 產生並人工確認，不自動接受差異；保留 CMS 新修改，衝突停止，不 force-push。CMS 存檔不等於正式發佈完成。
- 晨報候選 CI 不得寄信、寫回正式 state 或觸發正式排程；變更產報/LLM/外部資料關鍵路徑時另做不寄信 dry-run。既有正式寄信排程不得因候選驗證中斷。
- CI 失敗持續診斷並修正可確認缺陷，修正後重跑完整遠端驗證；取消、逾時、缺失、讀不到及應跑卻跳過皆不通過。禁止 skip-ci、降門檻或繞 hook 製造全綠。
- 審查方式見上方 2026-10-15 定案（每個 PR 一次；現行模型為 Gemini 4 Neon／high／read-only，見上方 2026-12-19 定案）；quota pending 只延後模型審查，不豁免正式發佈的遠端 CI。
- main 發佈後還要驗證 exact-SHA 正式 CI／部署及適用 smoke checks，才可宣告交付；純文件變更也走候選流程。
- 詳細入口、範圍與限制見 REMOTE_CI_DELIVERY.md。不得把本機快速檢查說成完整 CI，也不得把候選 CI 綠燈當作正式部署成功。

## 使用者最新定案：本機 CI 全過後推送，GitHub CI 全綠才交付（2026-09-06）

- 所有專案、所有改動與任何分支均適用，包括文件、設定、生成物及修正。
- 每次 push 前，實際待推送版本必須通過完整適用的本機 CI 等效檢查，保存版本與結果證據；模型 review 不能替代 CI。
- 使用者已明確授權「本機 CI 全過 → push → 驗證該 SHA 的 GitHub CI」流程，不要求第一次 push 前先取得尚未觸發的遠端 CI。
- push 後核對該 SHA 所有適用 GitHub CI checks，全部成功才可宣告交付完成。失敗、取消、逾時、排隊、執行中、缺失、無法查證或應跑卻跳過都不是全綠；沒有 CI 也不能當成通過。
- 修正、重新生成、合併、rebase 或新增 commit 後，重新驗證受影響的最終版本；不能拿舊 SHA 的結果替代新 SHA。
- 審查額度不足僅延後 PR review：status 記為 quota-pending，額度恢復後以 `python tools/pr_review.py --pending` 補審；該 SHA 的 GitHub CI 全綠前仍不得宣告完成。
- 不得用 --no-verify、skip-ci 標記、關閉檢查、降低門檻、修改 branch protection 或 force-push 繞過驗證。
- 本規則取代舊的「遠端 CI 必須先於第一次 push」敘述；既有內容核可、模型、effort、審查、推送範圍與防覆寫規則仍須遵守。

## 📚 START HERE — institutional docs (read before non-trivial work)

This repo is maintained by rotating AI sessions (often smaller models). The
`docs/` folder is the **durable institution** — read the ones relevant to your
task first; they encode decisions already made so you don't re-litigate them:

- **docs/DECISIONS.md** — 23 settled decisions (robots/schema/security/content
  policy) with "reopen conditions". If your idea matches one, it's already
  done; if it reverses one, only proceed under its reopen condition.
- **docs/MODEL-GUIDE.md** — which tasks need which model level, escalation
  paths, harness limits, the honesty clause, and the pre-push ritual.
- **docs/REVIEW-PLAYBOOK.md** — 10-dimension review handbook + current-state
  verdicts (SEO/schema/CWV/metadata/internal-linking/RAG/AI-search/a11y/
  security/maintainability). Use its check commands before claiming a finding.
- **docs/BACKLOG.md** — open tech debt, each with acceptance criteria + model level.
- **docs/GROWTH-PLAYBOOK.md** — search-performance diagnosis and measurement
  workflow; use current GSC and live-site evidence before prioritizing changes.
- **docs/ARTICLE-STANDARDS.md** — content rules (FAQ pattern, answer-first,
  medical sourcing, stub lifecycle, cluster linking). Pairs with WRITING_NEW_ARTICLE.md.

**Tools** (run, don't reinvent): `python preflight.py` (generation/static sub-gate — runs
the chain, proves a fixed point, validates) · `python _ci_status.py <sha> --watch`
(CI status without `gh`). The pre-push ritual is DECISIONS.md D-20.

## 🛑 ANTI-OVERWRITE PROTOCOL — read this before any edit

The site owner uses an in-browser CMS at `/admin/` that commits **directly
to `main`** via the GitHub Contents API. Those commits land in the repo
without going through your local working tree. **If you don't pull first,
your push will overwrite the owner's work.**

### Required workflow at the start of any editing session

```bash
# 1. ALWAYS pull before any edit
git pull --rebase origin main

# 2. Note the latest commit
git log -1 --format='%h %ai %an %s'

# 3. If the latest commit author is "HsiaoEye Admin" and you're about to
#    edit the same file, READ THE FILE FROM DISK before editing (your
#    in-context version may be stale).
```

### Required workflow before any commit

```bash
# 1. Check git status
git status

# 2. Pull again right before push (rebase any new admin commits)
git pull --rebase origin main

# 3. Push
git push origin main
```

If `git pull --rebase` produces a conflict:
- **Stop**. Do not attempt to auto-resolve.
- Show the conflicting hunks to the user.
- Ask which side wins.

### Why this matters

The user spends time hand-editing in the admin (typo fixes, content
tweaks, image uploads). Those edits are stored only in `main`. If you:
- Edit a file based on stale in-context content
- Skip `git pull`
- Force push or use `--no-verify`

… you will silently undo their work, with no easy recovery without
spelunking through `git reflog`. **Never do this.**

## CI drift diagnosis — exact revision evidence is required

The quality workflow regenerates artifacts and fails when committed output
is not a fixed point. Diagnose the failed job and synchronize any CMS commits
before making corrections; do not presume all drift is platform noise.

A later regeneration commit does not make the earlier failure pass. Validate
the actual final tree locally before every push, then verify every applicable
GitHub check for the exact pushed SHA. Pending, missing, cancelled or failed
checks are not green. Do not use skip-ci or the legacy automatic-baseline
update route to evade this gate. See DECISIONS D-20/D-21 and the latest policy
at the top of this file.

## Site overview

- Static HTML site, no build step required for content
- Hosted at `hsiao.chendermatologist.com` (auto-deploy from `main`)
- Owner: 蕭閔謙 醫師 (ophthalmology resident, Taiwan)
- Wife of the dermatology-site owner; this is her personal patient-ed site
- Content is **bilingual** (Chinese primary, English secondary), encoded
  via paired `data-zh` / `data-en` attributes on every meaningful element
- All blog articles live in `/blog/{slug}.html`
- English mirror is auto-generated by `_gen_en_pages.py` into `/en/blog/`

## File / folder conventions

- `/blog/{slug}.html` — Chinese article (canonical)
- `/en/blog/{slug}.html` — auto-generated English mirror (DO NOT edit by hand)
- `/blog/blog-shared.js` — shared JS, contains the `DN.ARTICLES` catalog
- `/blog/topics.html` — topic index
- `/assets/uploads/` — admin-uploaded images (WebP, auto-compressed)
- `/admin/` — in-browser CMS (do not modify unless asked)

## Build pipeline

When you make content edits, the typical pipeline is:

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

Set `PYTHONIOENCODING=utf-8` if `validate.py` errors on Unicode.

## Editing guidelines

- **Never** touch files in `/en/blog/` directly — they are regenerated.
- The site header and footer live **only** in `index.html`; `_gen_site_chrome.py`
  copies them onto every other page (owner decision 2026-10-17, guarded by
  `tests/python/test_site_chrome.py`). Edit them in `index.html`, never per page.
- **Never** use `--no-verify`, `--force`, or amend old commits.
- **Always** prefer creating a new commit over rewriting history.
- Commit message format: `<type>(<scope>): <imperative summary>`
  - `type` ∈ feat / fix / docs / refactor / chore
  - `scope` is usually `hsiaoeye` or the article slug
- After significant changes, bump the cache-bust version (`v=20260641` →
  next number) site-wide; this forces browsers to re-fetch CSS/JS.

## Article catalog format (`DN.ARTICLES`)

```js
{ slug:'glaucoma-comprehensive-guide',
  title:'青光眼完整衛教',
  title_en:'Glaucoma — Patient Education',
  cat:'alert',           // alert | rx | myth | notes | research
  tag:'青光眼',
  tag_en:'Glaucoma',
  date:'2026-05-09' }
```

Categories:
- `alert`  (red, 警訊辨識) — disease red flags / acute presentations
- `rx`     (purple, 衛教) — general patient education
- `myth`   (yellow, 迷思澄清) — myth-busting
- `notes`  (teal, 學習筆記) — deeper academic / learning notes for the author
- `research` (green, 最新研究) — paper summaries / new evidence

## Style / formatting principles

- Tone: professional but accessible to general public; never alarmist;
  never commercialized
- For medical acronyms, always provide the Chinese name on first mention
- Use `.myth-card` / `.myth` / `.truth` pattern for Q&A or myth sections
- Use `.hs-redflag-box` for danger callouts, `.hs-warn-box` for cautions,
  `.hs-tip-box` for tips/recommendations, `.keypoint` for key takeaways
- Every meaningful element must have paired `data-zh` and `data-en`
- Tables: `class="ted-table"`

## Full rebuild — when you've touched articles, CSS, or scripts

**You must run the entire chain below — not a subset.** The CI quality workflow
runs all generators in lockstep and fails on any drift. The chain that previously
shipped in this doc was incomplete and produced false "OK" locally while CI
flagged drift in `_gen_serp_meta`, `_gen_related`, `_gen_faqpage_jsonld`,
`_gen_search_index`, `_gen_llms_txt`, `_gen_profile_schema`, `_gen_site_graph`,
`_gen_route_canonicals`, and the `_apply_*` injectors.

Order matters. Run as a single chain (sequential, no `&`):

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

### ⚠️ `_gen_csp_hashes.py` MUST be the last build step

`_extract_critical_css.py` injects an inline `<style data-critical-css>` block
into every page. Its SHA-256 has to be in the CSP allowlist in `middleware.js`,
which `_gen_csp_hashes.py` writes. **If csp_hashes runs first**, middleware.js
lists the hash of the *previous* build's critical-CSS block. This is normally
invisible because the extracted critical CSS is a fixed point (build N's hash
already matches build N+1's content) — but the instant you change `app.css` or
`article.css`, the extracted critical CSS changes too, the stale hash no longer
matches, and CI's drift check fails on a 1-line `middleware.js` diff. Fixed
permanently in `quality.yml` + this doc 2026-05: **extract_critical_css → csp_hashes**.
If you ever reorder the build chain, keep csp_hashes dead last.

### Two-pass convergence

`_gen_serp_meta.py` is **not idempotent on the first run** when `og:image:alt`
changes (it propagates the new alt into inner JSON-LD `image.name`/`image.caption`
on a *subsequent* pass). Run `python preflight.py` to verify the complete chain
converges, then complete all other applicable local checks and independent
review before pushing. Verify GitHub CI for the exact new SHA afterward.
See WRITING_NEW_ARTICLE.md for full details.
