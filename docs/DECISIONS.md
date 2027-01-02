# DECISIONS.md — 已定案決策帳本（Decision Ledger）

> 2026-12-23 使用者定案（2026-12-19 起為 xhigh，因太花額度改 high）：所有 PR 審查與第二意見改為 Gemini 4 Neon／high（`agy` 的 `gemini-4-neon-high`，經 `tools/gemini_review.py` 唯讀 wrapper，模型由本機對話紀錄證明），commit status 為 `gemini-review/gemini-4-neon-high`；舊的 `gemini-review/gemini-4-neon-xhigh` 與所有 `codex-review/gpt-*` status 不能推 main。下一行 2026-12-12 的 gpt-6.3-astra 與以下較早條目為當時紀錄，現行規則以此為準。
> 2026-12-12 使用者定案：所有 PR 審查與第二意見改為 `gpt-6.3-astra`／medium／read-only（需要 Codex CLI 0.177.3 以上），commit status 為 `codex-review/gpt-6.3-astra`；下一行 2026-11-18 的 gpt-6.2-astra 與以下較早條目為當時紀錄，現行規則以此為準。
> 2026-11-18 使用者定案：所有 PR 審查（首審與續審）改為 `gpt-6.2-astra`／medium／read-only，commit status 為 `codex-review/gpt-6.2-astra`；以下較早條目中的 gpt-6.1-sol／xhigh 為當時紀錄，現行規則以此為準。
> 同日補充：npm 的 `codex.cmd` 批次檔會把多行 prompt 截成第一行，wrapper 一律改用原生 `codex.exe` 並拒用 `.cmd`／`.bat`；每一輪都比對審查者實際收到的 prompt，計入的裁決、續審與補登都必須附完整 prompt 證明。

### D-41 頁首 logo 去背（2027-01-02）

- 使用者定案：「改成去背並上線」。頁首 logo 拿掉白底，改成直接寫在頁面裡的 SVG（`.hs-logo`）：字母用 `currentColor`，深色模式由 `app.css` 換成 #b7d8f5，眼睛顏色不變。圖形仍由 `_gen_logo.py` 產生，改圖後執行 `python _gen_logo.py --pages` 更新所有頁面與兩個頁面範本。
- 瀏覽器分頁、手機主畫面與結構化資料用的圖示（`icon.svg`、PNG、`favicon.ico`）保留底色：那些地方的背景不由網站控制，去背後深色分頁列會看不清楚，iPhone 會把透明處補成黑色。
- 頁首站名的漸層字只畫到行框為止，「y」的尾巴會被切掉；站名加下方內距並以負外距抵銷，位置不變。深色模式的站名在所有頁面都用 #b7d8f5（原本只有首頁與文章有，關於頁、考試登入頁等仍是深藍漸層，看不清楚）。

### D-40 內文改用裝置內建字型、計算工具填完才顯示結果（2027-01-02）

- **內文字型**（站主定案：「改用手機內建字型」）：內文不再下載 Noto Sans TC，改用裝置內建字型（iPhone 為蘋方、Android 為 Noto／思源黑體、Windows 為內建的思源黑體，較舊版本為微軟正黑體）。一篇長文原本要下載約 2 MB 的內文字型檔。明體標題（Noto Serif TC 700）仍下載。這取代 D-38 的「內文字型」一段，重點摘要的替代字型尺寸一併移除；D-27 的非阻塞載入不變。
- **計算工具**：DEQ-5、球面等價度數與飛蚊警訊不再有預設答案；每一欄都填了可接受的數值才顯示結果，超出範圍或不是整數會指出是哪一欄。**例外：飛蚊警訊的四個急性症狀只要有一個選「是」，立刻顯示「當天就醫」，不等其他題目。** 計分、切點與判讀文字沒有改。六題症狀檢視仍可略過題目；視力換算是查表，維持原樣。
- **圖表**：圖內文字互相重疊或超出方框時，同一段的字一起縮小（最多到原本的六成），換語言或改變視窗寬度會重新計算。三張圖（青光眼視野、兩把近視尺、乾眼相關係數）的標籤位置與畫布寬度重排，文字與數據未改。
- **手機**：深淺色按鈕移到選單內，網站名稱完整顯示；英文頁的底部列與選單連到英文頁（考試專區只有中文）。「上次讀到」卡片在底部列上方，有英文與深色樣式，並以標題位置返回，改字級後仍準確。
- **字級**：「大」「特大」時標題、提醒框內的清單與開頭摘要一起放大。深色模式的提醒框、分享鈕與搜尋鈕改為深色底。

### D-39 站內搜尋、離線保存、語言建議與程式拆分（2027-01-02）

- **搜尋容錯**：整句查詢在標題、段落、考試筆記與全文都找不到時，才把打錯的名稱改正（黃班部→黃斑部、glacoma→glaucoma），並明白寫出「找不到 A，以下是 B 的結果」。可改正的名稱只來自本站文章的主題標籤、標題與網址；另有一份同音、形近字表。**不得把一個眼科名詞改成另一個**（遠視、斜視、結膜炎、exotropia 不改），測試逐一檢查。首頁與文章列表的搜尋也適用。症狀對應疾病的字詞屬醫療內容，未經站主核可不加。
- **你可能想找**：仍找不到時，列出用字最接近的最多 5 篇，並說明不是完全符合。
- **標示**：搜尋視窗的標題、摘要與全文節錄標出符合的字。全文結果必須真的含有查詢字，不再列出只有單字相同的頁面。
- **離線**：讀者開第二頁起，背景保存最新 8 篇文章（該語言）與閱讀、搜尋兩個程式；省流量模式與 2G 不保存。worker 只接受 `/blog/…` 與 `/en/blog/…` 文章，考試區、後台與 API 不可能存入。文章更新日期改變或滿 7 天才重抓。離線頁列出已保存文章的標題。
- **語言建議**：瀏覽器偏好另一種語言、且該頁有那個語言版本時，讀者捲動或點按後出現一次建議；不自動轉址。英文版未開放的文章不建議。英文頁會自行寫入 `hs_lang=en`，因此讀者的選擇另記在 `hs:lang-suggest`。
- **程式拆分**：搜尋（`blog-search.js`）與計算工具（`blog-calc.js`）改為需要時才下載；`blog-shared.min.js` 由壓縮後 53 KB 降為約 44 KB，上限同步調低。計算工具的計分與文字未改。

### D-38 閱讀工具與列印（2027-01-02）

- **只在文章頁與考試章節載入**：`blog/blog-reading.js`（壓縮後約 15 KB）由 `blog-shared.js` 在頁面可用後才載入；編輯模式（`?admin=1`）不載入，不會改到存檔內容。沒有 JavaScript 時，文章維持原樣：靜態目錄、可捲動表格、原本的放大圖表、展開的參考文獻。
- **手機底部列（720px 以下）**：文章頁為「最新文章／目錄／字級／找文章」，考試章節為「考試專區／目錄／考題／找文章」。「關於我」仍在上方選單。這兩種頁面的底部列固定顯示（其他頁面往下捲仍會收起）。手機不再顯示浮動字級按鈕；電腦與平板維持原樣。
- **表格**：手機上，三欄以上、內容是句子的表格改成一列一塊並標出欄名；數字或短詞的表格維持左右捲動。含合併儲存格的表格不轉換。
- **圖表**：「放大圖表」改為全螢幕檢視，點圖放大或縮小。
- **收合**：參考文獻與「進階補充」預設收合，標題旁列出篇數或小節。從連結、目錄或網址 `#references` 進入時自動展開。醫療重點、健保與警訊不收合。
- **列印**：公開頁的收合內容（常見問題、參考文獻、進階補充）一律印出；考試專區收合的答案仍不印。
- **內文字型**：內文改為 Noto Sans TC 優先。Inter 只載入 600 字重，原本的英文與數字因此全部偏粗。這取代 D-36「內文字型依 D-27 使用系統字型」的部分；D-27 的非阻塞載入不變。重點摘要的替代字型尺寸改依 Noto Sans TC 的英數字實測值。

### D-37 考試專區改用同一套版面（2027-01-02）

- 站主定案：「可以上線 考試區也要換」。章節清單、考點、搜尋結果、設定表單與提示區改用線條分區；只有考題卡與選項保留框線。首頁順序改為搜尋 → 考古卷／模擬考／考點總覽 → 其他工具 → 章節 → 出題頻率，取代 2026-10-18 的順序。
- 內文字型由 Inter 改為與文章相同的 Noto Sans TC：Inter 只載入 600 字重，英文詞全部顯示成粗體，和真正的重點粗體分不出來。重點整理 14.5 → 16px，灰字加深，頁碼不再有底色。
- 手機版章節目錄預設收合；寬螢幕左側目錄不變。內容、答案、登入鎖與作答紀錄都沒有改。

### D-36 版面改用皮膚科站的排版語彙（2027-01-01）

- 首頁、文章列表與文章頁改用**線條分區**，取代圓角卡片、陰影與左側色條；只有提醒框（急症、重點）保留底色。標題不用斜體，明體標題載入 700 字重（公開頁；考試專區見 D-37）。
- **文章頁**：內文 17px／行高 1.8、欄寬 45rem；主標下方副標縮小一級；字級按鈕為小／中／大／特大（15／17／19／22px），圖說與參考文獻跟著放大。內文字型仍依 D-27 使用系統字型。
- **首頁順序**：主視覺 → 最新文章（一大四小）→ 快速查找 → 「給醫師」深色橫幅 → 常見問題。考試專區卡片移出文章清單；文章列表頁仍置頂。
- 快速查找在最新文章下方，所以篩選結果列在查找區正下方（`#hs-hub-results`），最新文章不變動，畫面不會跳。
- 深色模式的清單不再有卡片底色；原本看不見的「15 個常見眼科問題」「眼科衛教文章」標題一併修正；隱私權、量表、關於與 404 頁的深色字色也補齊。
- 沒有移植：醫師審閱徽章（D-07）、上一篇／下一篇、PDF 按鈕、電子報、便民工具。

### D-35 從皮膚科站移植的內容工具（2027-01-01）

- **審閱日期只由醫師申報**：`lastReviewed` 代表「醫師在這天讀過這篇」。原本建置時自動跟著修改日期走，每次改稿都等於宣稱重新審閱過。現在日期記在 `_review_dates.json`，建置只讀不寫；起始值是發布日；4 篇未發布草稿沒有發布日，沿用頁面原有日期（2026-05-10）。真的重讀後執行 `python _record_review.py <slug> [日期]`。
- **移除自稱的臨床指引標記**：7 篇文章的 `MedicalGuideline`（證據等級 A／B、認可單位寫本站）刪除，產生它的 `_inject_medical_guideline.py` 一併刪除。衛教文章不是指引；引用的指引仍列在參考文獻。
- **站內全文搜尋**：`python _run_pagefind.py` 重建 `/pagefind/`，只收錄可被索引的公開頁；`_check_pagefind_fresh.py` 比對頁面清單，少收或多收都不通過。舊索引（2026-05-16）漏了 7 篇文章，還公開了後台頁、4 篇未發布草稿與未核可英文翻譯的文字。文章內文修改後索引不會自動更新，標題與清單仍正確；有大改時再重建。
- **IndexNow 只送真正改過的頁面**：`_submit_indexnow.py` 比對標題、描述與 `<main>`，等正式站已是新內容才送；原本每次推 main 都送全部網址。
- **引用核對**：`_check_pubmed_refs.py` 離線比對每個 DOI／PubMed 連結與旁邊的引用（資料存 `data/pubmed_refs.json`，新增引用後加 `--update`）。2027-01-01 首次檢查 248 筆全部正確。
- **絕對療效用語**：`_check_absolute_claims.py` 列出「保證根治」「完全治癒」「一勞永逸」等說法；否定句與問句不算。只提醒、不擋上線，詞表經醫師核可後才改成必過。
- **失效連結**：`.github/workflows/link-rot.yml` 每週一檢查外部連結，有失效就開 GitHub issue，不影響上線。

### D-34 logo：H、M、C 方格與杏仁眼（2027-01-01）

- 使用者定案：「可以 用D」。2×2 方格放 H、M、C（Hsiao Min-Chien），第四格是一隻杏仁形的眼睛；幾何與皮膚科站 logo 相同，顏色 #2f4a66／#8fb3d4。圓眼睛的版本因為接在 C 後面容易讀成「HMCO」而不採用。
- `_gen_logo.py` 一次產生 `icon.svg`、`icon-16/32/192/512.png`、`apple-touch-icon.png`、`favicon.ico`；16／32 px 加粗筆畫並省略反光點。手機會把圖示裁成圓形，所以 192／512／apple-touch 的底色滿版、圖案只佔 55%。
- 瀏覽器會保留 `/icon.svg` 與 `/favicon.ico` 30 天，頁面的圖示連結一律加 `?v=2`（換圖時遞增），service worker 快取改為 `hs-v76`，回訪者才會馬上看到新圖。

### D-33 從皮膚科站移植的基礎功能：第一批（2027-01-01）

- 使用者定案：「派出子代理查詢我的個人專案 皮膚科 有哪些功能 介面 UI/UX seo geo 等等基礎功能可以儘量移植到我這個我太太的專案中」「全部都作」。不移植中國醫便民工具；外觀改動另做預覽、經使用者同意與 Ubuntu 基準後才上線。
- 暗色模式在第一次繪製前套用：`/assets/trusted-types.js`（每頁最先同步載入）依 `hs_theme`（只認 `dark`／`light`）或系統設定設好 `data-theme`；暗色色票從 `blog-shared.js` 的執行期注入搬到 `app.css` 結尾，規則與優先順序不變。切換按鈕與系統即時跟隨仍在 `blog-shared.js`。
- `/reset-sw`、`/en/reset-sw`：取消註冊本站 `/sw.js`，只刪 `hs-vNN`／`hs-runtime-vNN` 快取；不碰 LocalStorage、SessionStorage、IndexedDB（編輯草稿、離線待送資料、閱讀設定）。noindex,nofollow，robots 與 service worker 早已排除這兩個網址；樣式與程式都外部載入，不新增 CSP hash。
- 404 頁多一張「最新文章」卡片，由 `_gen_feeds.py` 依發布日期取最新 3 篇、只改寫標記區塊；原本手選的熱門清單不變。
- 舊文章的麵包屑補上 `aria-label="Breadcrumb"`（新文章原本就有）；新增 `/.well-known/security.txt`（聯絡信箱與網站公開信箱相同）。
- 沒有移植：閱讀時間 twitter label／`timeRequired`（要改 CMS 兩端剝除規則，效益小）、`zh-Hant` 額外 hreflang（已有 `zh-Hant-TW`）。

### D-32 考試區整區需要登入（2026-12-13）

- 使用者定案：「把考試區整個鎖起來 需要輸入密碼（同題目密碼）才能登入進入看重點及題目及答案」。取代先前「課本重點公開、可被索引」「模擬考免登入」的安排。
- 做法：`middleware.js` 對 `/exam` 與 `/exam/*`（含 `notes-data.json`、`nav-search.json`）每個請求檢查 `/api/exam/login` 發的 session cookie（與題庫同一個 `EXAM_PASSWORD`，Web Crypto 驗 HMAC；沒設密碼一律拒絕）。未登入：頁面 307 到 `/exam/login?next=…`，資料檔 401；都不快取（`private, no-store`）。開放的只有 `/exam/login` 與 `/exam/exam.js`。
- 登入 cookie 改為 `SameSite=Lax`，讓已登入的人從其他網站的連結點進來也認得；登入／登出仍只接受同站表單。
- 所有考試頁 `noindex,nofollow`，sitemap 與 `api/_exam_routes.js` 不列考試頁（`_gen_exam.py` 的 `EXAM_LOCKED`）；service worker 不經手 `/exam`（CACHE `hs-v76`）；首頁 Cmd+K 帶 cookie 取考試索引，未登入不顯示考試結果。
- 登入頁文字依使用者：「請輸入密碼，或是寄信 f94001115@gmail.com 詢問詳情」。
- 限制：GitHub repo 是公開的，`data/exam/` 與產生的 `exam/*.html` 仍可在 GitHub 讀到；改成私人 repo 由使用者決定。
- 重新開放條件：使用者明說要公開哪一部分。

### D-31 CI 對 Vercel 的請求預算（2026-10-18）

- 背景：Vercel Hobby 帳號 30 天 100 萬次 CDN 請求（所有專案共用）在 2026-10-18 用完、網站被暫停；本專案用量最大（改動前每次推 codex/* 約 6,700 次、推 main 約 2,000 次）。使用者核可下列做法，品質門檻不變。
- 同一個 SHA 只對部署跑一次瀏覽器檢查：`visual-regression.yml` 只在 push（codex/** 與 main）與手動觸發執行；`quality.yml` 的 Lighthouse 與 axe 只在 push／手動執行，pull_request 只跑不連部署的驗證與連結檢查；刪除與 Preview browser job 重複的 `pr-preview-screenshots.yml`。交付證據（`_delivery.py`、`_vercel_gate.cjs`）本來就只讀 push run。候選分支的新 push 取消舊 run，main 從不取消。
- CI 瀏覽器不預抓：`DN.prefetchAllowed()` 在 `navigator.webdriver` 為真時停用 `prefetchOnIdle` 與下一篇預抓（預抓只是提示、不改畫面）；一般讀者也不再預抓目前頁面本身。
- 內容檢查與截圖封鎖 service worker（Playwright `serviceWorkers: 'block'`）；`scripts/sw-smoke.cjs` 在 Preview browser job 對 `/` 驗證註冊、啟用、SHELL 預快取（不得是轉址回應）與離線頁，為必要步驟，與 `_check_pwa.py` 互補。`sw.js` 的清單只用 cleanUrls／無結尾斜線的正式網址，安裝時不重抓已開啟的頁面（CACHE `hs-v76`）；整個 `/exam` 不經 service worker（2026-12-13 起考試區需登入）。
- Lighthouse 的字型環境準備頁每個 URL 只跑一次；計分仍是每 URL 3 runs、門檻不變。
- 視覺測試不自動重試（`retries: 0`）：10/14–10/17 歷史沒有任何「重試後通過」，重試只讓確定性差異的請求變三倍。失敗要診斷，不重擲。
- Preview／正式部署等待由 600 秒改為 2400 秒：重跑的主因是 Hobby 建置排隊（10/14–10/17 實測首次 Preview 完成最慢 2,227 秒），不是測試不穩。部署失敗仍由既有 finality 判斷提早結束。重跑時只用「Re-run failed jobs」。
- 各 job 在 log 印出 `[vercel-requests]` 行（`scripts/vercel-request-meter.cjs`、`scripts/count-lighthouse-requests.cjs`），加總即為每次 push 的實際用量。
- 不做：減少 Lighthouse runs、視覺頁數／viewport、axe 範圍或 main 上對正式站的檢查；不改 branch protection；不使用 skip-ci。runner 本機 `vercel build` 服務（需 project 範圍的 `VERCEL_TOKEN`）尚未採用，須先證明與 Preview 一致並重新取得 Ubuntu 基準的人工核可。
- 重開條件：Vercel 方案或計費方式改變，或使用者另定預算。

### D-28 候選 CI 與 Preview 驗證後才正式發佈（2026-09-06）

- 決策：使用者核可候選分支遠端完整 CI → PR/Preview 瀏覽器與視覺回歸 → 同一 SHA 正常快轉 main → 核對正式 CI/部署。
- SUPERSEDED：D-20 的「候選 push 前完整本機 CI」與直接 main 發佈順序，以及 D-13 基準更新後的舊發佈順序；模型審查、生成固定點、Ubuntu 基準及醫療核可不變。
- 耦合：`_delivery.py`、policy、`.githooks/pre-push`、Vercel ignored-build gate、`REMOTE_CI_DELIVERY.md`。不得使用其他 push helper 避開。
- CMS 新 commit 必須納入候選祖先；整合後 SHA 改變就重驗，不 force-push。存檔與正式發佈分開。
- 視覺基準：只能在 codex/* 的已部署 Preview 上產生 Ubuntu artifact；HTTP 錯誤、登入導向、空主內容不得成為新基準，必須人工確認且另走候選 CI。
- Codex 使用既有 `scripts/codex_review.sh`，依 2026-11-18 使用者定案（取代 2026-10-14 的 gpt-6.1-sol／xhigh）一律 `gpt-6.2-astra`／medium／read-only（wrapper 以 session 紀錄驗證實際模型，證明不了不算一輪），不使用舊文中的 MCP／貼 diff 範例。Claude `claude-opus-5-5`／high 只用於切換前帶 Claude pending 的補審；保留已完成歷史審查的真實模型。
- 2026-10-15 使用者定案：每個 PR review 一次，不再逐 commit review、review trailer 或 audit commit。`python tools/pr_review.py` 審 `merge-base(main, head)..head`，結論寫 PR comment 與 exact head 的 `codex-review/gpt-6.2-astra` status（2026-10-15 當時為 `codex-review/gpt-6.1-sol`，2026-11-18 改名）；`_delivery.py` 推 main 前要求本人建立的 APPROVE（或註記的 quota-pending）且審查 base 涵蓋所有要進 main 的 commit。
- 範圍：本機 hook 與 Git 自動部署防護，不宣稱已設定 GitHub server rules 或能阻止管理員手動繞過 Vercel ignored-build。
- 錨：本次 delivery 設定 commit；重開條件：使用者另行定案。

> **讀者**：未來在此 repo 工作的每一個 AI session（任何模型等級）與站主本人。
> **用途**：這裡的每一條都是「已經審查過、討論過、定案」的決策。
> **鐵律**：在提出任何 SEO / 架構 / 安全 / 內容政策變更之前，先讀完本檔。
> 若你的建議與某條決策相同 → 不必重提，那是已知狀態。
> 若你的建議要**推翻**某條決策 → 只有滿足該條「重開條件」才可提出，且必須明說「這會推翻 D-xx」。
> 審查工具（自動或人工）重複標記這些項目時，回覆「intentional, see docs/DECISIONS.md D-xx」即可，不要修。
>
> 事實基準：commit `66745a6`（cache-bust `v=20260664`）。每條附錨定 commit，可用 `git show <sha>` 查證。

---

## A. SEO / 索引政策

### D-01 robots.txt 對所有 AI/LLM 爬蟲開放（v35 政策）
- **決策**：移除 GPTBot/CCBot/anthropic-ai/cohere-ai/Amazonbot/FacebookBot/Bytespider/ImagesiftBot/Diffbot 的 `Disallow: /` 群組；它們落入萬用 `*` 群組（可爬公開內容；`/admin`、`/api/`、`/reset-sw` 仍擋）。查詢型引用爬蟲（ChatGPT-User、OAI-SearchBot、PerplexityBot、Claude-User、ClaudeBot）保留顯式放行群組。
- **理由**：新站需要最大化 AI 語料存在感；訓練爬蟲不帶直接點擊，但長期讓 LLM「認識」本站。站主明示決定。
- **錨**：`4aded2b`（robots.txt）＋ `03e1577`（測試同步）。
- **耦合**（改 robots 政策必須同步改，缺一 CI 就紅）：
  1. `robots.txt` 本體
  2. `tests/seo/head.spec.js` 的 robots 測試（斷言 GPTBot **沒有**自己的 Disallow 群組）
  3. `_check_robots.py` — 注意陷阱：它把 `\n\n` 分隔的**註解區塊**也當群組解析；robots.txt 的註解裡不要同時出現字面 `User-agent:` 與 `Allow: /`（會誤判成缺 internal disallows 的群組）。
- **重開條件**：站主要求，或出現爬蟲濫用（頻寬/成本異常）證據。

### D-02 `/notes`（+`/en/notes`）= noindex,follow 且不在 sitemap
- **決策**：`/notes` 是「籌備中」薄頁，設 `noindex,follow`、從兩份 sitemap（`_gen_feeds.py` 靜態 + `api/sitemap.js` 動態）的 STATIC_PAGES 移除，並登記於 `_check_index_boundaries.py` 的 `PRIVATE_PAGES`。
- **理由**：薄頁被索引是年輕 YMYL 站的品質負債。
- **錨**：`9303014`。
- **重開條件**：/notes 寫出實質內容後 → 反向操作全部三處 + 恢復 sitemap，一次做完。
- **2026-10-09 入口整理**：連到既有已發布研究，不等於新增完整課程；維持 noindex 與 sitemap 邊界。移除 Course、課程時長與資格標記，保留 CollectionPage 與導覽關聯。

### D-03 兩篇佔位文 301 轉址到完整指南
- **決策**：`/blog/cataract-surgery-faq` → `/blog/cataract-comprehensive-guide`、`/blog/glaucoma-warnings` → `/blog/glaucoma-comprehensive-guide`（含 `/en/` 鏡像，共 4 條，`vercel.json` redirects，301）。
- **重要**：這兩篇的 `.html` 檔**仍在 repo**（noindex），但路由層被轉址攔截、線上到不了。這不是 bug。**不要**「清理孤兒 HTML」，也**不要**移除轉址——除非文章真的寫成完整內容（屆時：移除轉址 + 解除 stub + 進目錄，見 docs/ARTICLE-STANDARDS.md 的 stub 生命週期）。
- **理由**：解 GSC「遭 noindex 排除」驗證失敗 + 把信號導給活頁。
- **錨**：`9f9beba`。

### D-04 `contact-lens-safety`、`red-eye-conjunctivitis` 維持 noindex 佔位
- **決策**：這兩篇（+en）是刻意未發布的「預告」佔位頁，維持 noindex、留在 `DN.STUB_SLUGS`、不在 sitemap。GSC 把它們列在「遭 noindex 排除」是**預期且無害**——那是資訊性分類，不是錯誤。
- **給站主**：不要對這兩頁按 GSC 的「驗證修正」，會永遠失敗。
- **重開條件**：寫成完整文章時（高搜尋量主題，值得寫；見 docs/BACKLOG.md C-01）。

### D-05 動態 sitemap 的 lastmod 後備 = 目錄 `updated` 欄位
- **決策**：`api/sitemap.js` 的文章 lastmod：GitHub commits API 優先，失敗時退回 `a.updated || a.date`（不是只有 date）。
- **殘餘風險 → 已解決（2026-07 工單 Phase 3 核實，非本次修）**：原記「`parseArticles()` 靠 `ghGetFile('blog/blog-shared.js')`，token 失效時回 `[]` → 線上 sitemap 可能只剩靜態頁」。現況：`api/sitemap.js` 的 **`parseArticles()` 內容來源／解析失敗路徑**（`ghGetFile` throw/回 null、regex 不 match、解析出空陣列）皆退回 `api/_content_snapshot.js` 的 `FALLBACK_ARTICLES`（凍結全量快照，`_gen_api_content_snapshot.py` 產）→ 原「token 失效 ⇒ 只剩靜態頁」的 SPOF 消除。**範圍註**：handler 最外層 `catch` 仍回 HTTP 500（`api/sitemap.js:303`），非 snapshot 路徑。**BACKLOG T-01 ✅ 關閉**，勿重開。
- **錨**：`9303014`。

### D-06 快取破壞（cache-bust）政策
- **決策**：全站 `?v=2026xxxx` 單調遞增版本，以 `index.html` 的快取清除 bootstrap `var T` 為準；改了 CSS/JS 內容就全站 bump（純字串取代，涵蓋 *.html + admin/admin.js 等）。
- **⚠ 有兩個版本紀元，bump 必須同時動**（2026-07-26 round-3 外審發現：只 bump 了 `?v=`，21 個檔的 `hs:siteVer` 還停在舊值）：
  1. 資產 URL 的 `?v=NNNNNNNN`；
  2. `hs:siteVer` 強制重置戳記——內容頁寫成 `var T='NNNNNNNN'`、`admin.html` 寫成 `TARGET = 'NNNNNNNN'`。這個戳記與 localStorage 比對，不一致才觸發 SW/快取強制重置。**只 bump `?v=` 的話戳記仍相符 → 重置不會發生**，回訪的 admin 會帶著舊 editor bundle 對上新伺服器（實際發生過，見 BACKLOG Round 3）。
  最省事的做法是直接取代裸數字(例如 `20260665` → `20260666`,涵蓋兩個紀元),再跑 `npm run minify`。文件曾因記錄「目前值」而漂移；這裡不再複製現行版號，以 `index.html` 的 `var T` 為準。CLI 新文章模板也在每次產生時讀取該值，缺少或不唯一就停止產生。
- **釐清（原文易誤讀）**：`v=20260520`／`v=20260525` **不是**活的釘選 URL——它們現在只存在於 `sw.js` 的變更日誌註解裡，不會被字串取代影響。
- **耦合**：`sw.js` 的 SHELL precache 也含版本概念；`_check_performance_budget.py` 查**兩個紀元**的一致性（`?v=` 對首頁、`hs:siteVer` 對 `?v=`），變異測試已驗證會轉紅。

---

## B. Schema / E-E-A-T

### D-07 reviewedBy = inline Person/Physician（codex 升級版），且可見徽章 =「最後更新」
- **現狀（兩個互補決策並存）**：
  1. 文章 JSON-LD 的 `reviewedBy` 已從 bare `@id` 升級為**完整 inline Person/Physician 物件**（含姓名、學位、專科；保留 `@id` 供實體對齊），由 `_normalize_reviewed_by.py` 維護、冪等（錨：`e760b1c`）。
  2. 文章可見徽章文字是「**最後更新 / Last updated**」不是「最後審閱」——因為該日期值 = `meta.updated||meta.date`（更新/發布日），不是獨立編輯審查事件；YMYL 不可暗示不存在的審查（錨：`9303014`，`blog/blog-shared.js` 的 `addReadingMeta`）。
- **仍然事實**：作者＝審閱者（自我審閱）。schema 誠實揭露 Resident 身分，所以是「冗餘但誠實」訊號，非欺騙。
- **重開條件**：招募到真正的獨立專科審閱醫師時 → 新增獨立 reviewer Person 節點（含其真實外部檔案 URL）、`reviewedBy` 指向該節點、徽章可改回「最後審閱」並顯示審閱者名。這是內容端最大的 E-E-A-T 槓桿（見 docs/GROWTH-PLAYBOOK.md）。

### D-08 作者頁（about）硬性內容限制 — 站主明令，**絕對優先於任何 SEO 建議**
- **禁止**：作者頁與全站不得出現作者任職/受訓**醫療機構名稱**；不得出現掛號、門診時間、預約連結等任何招攬/廣告性內容。
- **允許的 E-E-A-T 補強方向**：教育宗旨、引用/編輯方針、更正政策、衛教免責立場、學歷（高雄醫學大學已公開使用）、`sameAs` 外部檔案（ORCID/LinkedIn/衛福部醫事查詢——**僅限站主親自提供的 URL，AI 絕不可自行編造或搜尋填入**）。
- **法規框架**：所有內容以《醫療法》衛教框架撰寫——病人視角、不宣稱療效、不用最高級形容。
- **重開條件**：僅站主本人可修改此條。

### D-09 FAQPage 產生方式 = on-page `<details>` → 自動 JSON-LD，不手寫
- **決策**：文章 FAQ 一律用 `<section class="hs-faq">` + `<details><summary>` 標記寫在頁面上（樣式在 `assets/article.css`），FAQPage JSON-LD 由 `_gen_faqpage_jsonld.py` 掃描自動產生（`data-faq-auto` 屬性標記）。**不要**在文章手寫 FAQPage JSON-LD（產生器看到手寫版會跳過，造成雙軌）。
- **產生器的門檻**（寫 FAQ 時必須滿足，否則默默不收錄）：zh 問題須含問號/迷思等 hint、≤140 字；答案 ≥20 中文字（實務用 ≥30）；CJK 比例 ≥0.18；每頁 ≤15 題；noindex 頁跳過；只處理 zh 源（EN 鏡像繼承）。
- **錨**：`9303014`（7 篇文章的 FAQ 即此模式）。

---

## C. 前端 / 效能

### D-10 mag-footer 樣式單一來源 = `assets/app.css`
- **決策**：正式頁的 authored `.mag-footer` 排版樣式集中於 `app.css`；`article.css` 只留指標註解。生成的 critical CSS 與編輯模式的透明度提示不是第二份 authored 排版來源。
- **現況（2026-09-06）**：六個非文章頁的 authored footer CSS 已移入 app.css，以低 specificity 的頁型範圍保留原差異。英文由生成器產生；18 個 viewport 對照的頁尾像素與 computed style 相同。generated critical CSS 不算第二份 authored 來源。驗收見 BACKLOG M-17。
- **歷史教訓**：曾把 footer CSS 抽到 article.css 導致首頁/about/privacy 等非文章頁頁尾全裸跑版（回歸 commit `918dae6`，修復 `e69526d`）。**不要**再把它搬回 article.css 或 inline。

### D-11 版本化資產 = immutable 快取
- **決策**：`/assets/app.css`、`/assets/article.css`、`/blog/blog-shared.min.js` 的 Cache-Control = `public, max-age=31536000, immutable`（`?v=` bump 即失效機制）。
- **耦合**：`vercel.json` headers ↔ `_check_static_asset_headers.py` 的 `EXPECTED` dict——**兩處必須同改**，只改一處 CI 紅。
- **錨**：`9303014`。

### D-12 Google Fonts 的歷史同步載入決策（已由 D-27 取代）
- 早期曾接受同步載入的效能債；2026-07-27 站主改採 D-27 的非阻塞方案，現行 HTML 與 CMS scaffold 均已實作。
- 不得重加 inline onload handler；CSP 相容 loader 與 noscript 後備由 performance guard 驗證。

### D-13 視覺回歸基準圖只能由 CI 產生
- **決策**：`tests/visual/snapshots/` 的 PNG 基準只能來自 GitHub Actions（Ubuntu/Chromium 對 exact-SHA Preview 截圖），並由站主確認實際畫面。Windows 截圖不能替代 Ubuntu 基準；不自動接受差異或調低比較門檻。
- **現行範圍**：27 張、9 個 URL（各 desktop/tablet/mobile）：`/`、`/en/`、`/blog/`、`/tools`、`/blog/dry-eye-myths`、`/blog/floaters-retinal-detachment`、`/blog/pediatric-myopia-control`、`/blog/lacrimal-gland-tumor`、`/blog/glaucoma-comprehensive-guide`。可見變更需提供新的實際前後對照；過往核可不授權未來差異。
- **基準更新程序**：manual force_update 僅產生 Ubuntu 候選 artifact，不自動 commit／push。站主確認後恰納入核可的原圖，走 D-28 的獨立審查、新 SHA 完整候選 CI／Preview 與正式交付流程。
- **已交付紀錄（2026-10-05）**：站主在臨床圖庫回覆「都核可」。`d1f535e892815a691c08d159f5a140946b747de4` 恰納入 15 張原始 Ubuntu 圖（9 既有變更、6 新增），12 張原樣保留；來源 run `37215095946`／artifact `11307644702`，archive SHA256 `8502d782af9a43afe659714d454ac53d5952e4f868790bde28bddcdfe6c85ebb`。候選 push／PR 與正式 main 各 27/27 通過，閾值未改。這不是對另一份像素變體或未來圖的核可。
- **錨**：`.github/workflows/visual-regression.yml`、`tests/visual/hsiao.spec.js`；歷史 21 張／7 URL 記錄保留於 `d1f535e^:docs/DECISIONS.md`。

### D-14 Playwright 產物永不入庫
- **決策**：`playwright-report/`、`test-results/`、`blob-report/` 已入 `.gitignore`。曾發生 `git add -A` 誤收（`03e1577`，`2abef07` 清除）。commit 前看一眼 `git status -s` 的清單。

---

## D. 安全

### D-15 SVG 上傳全面禁止
- **決策**：`api/admin/_upload.js` 的 `ALLOWED_EXT` 不含 svg，另有 base64 頭部嗅探擋改名混入。理由：SVG 是活性 XML 文件，regex 消毒可繞過（`<svg:script>`、`/onclick=` 等），且上傳資產無 per-file CSP。
- **重開條件**：同時做到三件事才可解禁：allowlist 解析式消毒（DOMPurify SVG profile 級）+ 上傳資產回應加 `Content-Security-Policy: default-src 'none'; sandbox` + middleware CSP matcher 不再排除 `.svg`。

### D-16 CSP fail-closed
- **決策**：`middleware.js` 的 `buildCsp()` **永遠**用 hash 模式；`INLINE_SCRIPT_HASHES` 為空時寧可 inline script 大聲壞掉，也不退回 `'unsafe-inline'`。
- **不要**：任何「hash 空就放寬」的 fallback。那會讓建置滑跤靜默移除全站最重要的 XSS 防線。
- **錨**：`9303014`。

### D-17 /admin 有自己的 CSP（vercel.json）
- **決策**：`/admin(.*)` 回應帶顯式 CSP：`connect-src 'self' https://api.github.com https://*.githubusercontent.com`（限制 PAT 外洩面）、`object-src 'none'`、`frame-ancestors 'none'` 等。
- **若 admin 功能壞掉**：最小幅度放寬對應指令（多半是 connect-src 或 img-src），**不要**刪整條 header。
- **原記「已知殘債」→ 已核實不存在（2026-07 工單 Phase 4）**：曾記為「admin 用 localStorage 存 GitHub PAT 的雙軌認證模式」。**現行碼中無此路徑**：**客戶端** grep（`*.html`/`*.js`，**排除 `api/`**、`node_modules`、`*.min.js`）對 `hs:admin:gh-pat` / `gh-pat` / `githubToken` / `api.github.com` **0 命中**；`admin.html` 的 `localStorage` 只存 `hs:siteVer`；認證是密碼（`ADMIN_PASSWORD` env）→ `/api/admin/login` → HMAC cookie → **所有特權 admin 呼叫**帶 `credentials:'include'`（公開的 A/B 端點不帶），`GITHUB_TOKEN` **只在 server env**。（註：`api.github.com` **確實**出現在 **server 端** 6 支：`api/admin/_github.js`、`_history.js`、`_rollback.js`、`_upload.js`、`_upload-srcset.js`、`api/sitemap.js`——那正是正確架構：GitHub 呼叫本就該在 server 用 env token，不是客戶端 PAT。）即 S-01 想要的目標態**已是現況**。**BACKLOG S-01 ✅ 關閉**，勿重開。

### D-18 Markdown 渲染輸出必經消毒
- **決策**：`api/admin/_md.js` 對連結/圖片 URL 做 scheme allowlist（http/https/mailto/tel、data:image 僅圖片）、raw-HTML passthrough 剝除 `<script>`/`on*=`/`javascript:`。任何新的「內容→提交 HTML」路徑都必須套同等消毒。
- **錨**：`9303014`。

### D-19 push 訂閱防濫用
- **決策**：`api/push/_subscribe.js`：`MAX_SUBS=5000` 上限 + endpoint host 白名單（googleapis/apple/windows/mozilla push 網域）。放寬前先想清楚無認證端點的存儲膨脹與 SSRF 放大。
- **撤除（2026-10-17）**：站主要求移除「訂閱新文章通知」。`api/push/*`、`api/admin/_push-stats.js`、文章內 🔔 按鈕、後台推播面板與 Service Worker 的 push／notificationclick handler 已刪；RSS／Atom 保留。日後若重新加入 Web Push，須重新評估並沿用本條的上限與白名單。

---

## E. 流程 / 工作方式

### D-20 發佈閘門（依 2026-09-06 D-28 與 2026-09-23 模型定案）
1. 本機快速檢查與相關回歸；涉及生成時跑必要產生器及固定點驗證。動態建置鏈以 `.github/workflows/quality.yml` 為準。本機結果不能冒充完整遠端 CI。
2. 每個 PR 一次獨立 Codex `gpt-6.3-astra/medium/read-only` 審查（2026-10-15 定案；2026-11-18 起模型由 gpt-6.1-sol/xhigh 改為 gpt-6.2-astra/medium，2026-12-12 起改為 gpt-6.3-astra/medium；不逐 commit、無 trailer、無 audit commit）：候選推上 `codex/*` 後跑 `python tools/pr_review.py`，經 `scripts/codex_review.sh` 審整段 `merge-base(main, head)..head` 並以 session 紀錄驗證實際模型；修正 CONFIRMED findings 後 `--resume` 至 APPROVE。切換前帶 Claude pending 的 commit 仍以 Claude Code 精確 `claude-opus-5-5/high`、唯讀工具補審，結果記在 PR。額度不足時 status 為 quota-pending 並以 `--pending` 補審；不是 APPROVE，也不豁免 CI。
3. 正常推 `codex/*` 候選；同 SHA 的完整候選 workflows/jobs/steps、same-repository PR、exact Preview/browser 與適用 Ubuntu 人工視覺核可全部符合，才正常快轉 main。新的修改、生成或整合需要新 SHA 證據，保留 CMS 新提交與受保護修改。
4. main 後再驗證 exact-SHA 正式 CI、部署與 smoke，才算該批交付；純文件變更同樣適用。缺失、取消、逾時及應跑卻跳過均不通過，禁止 force、no-verify、skip-ci 或降低門檻。
- **錨**：D-28、`REMOTE_CI_DELIVERY.md`、`_delivery.py`、`_delivery_policy.json`。早期完整本機 CI 後直接 main／歷史 MCP 入口已被取代。

### D-21 CI drift 也必須核對最終 SHA
- 歷史的「看到自動 regen commit 就忽略紅燈」規則已由最新使用者 CI 定案取代。先診斷 drift 或真缺陷；任何新 commit 都需要重新驗證，舊 SHA 紅燈不能算作新 SHA 綠燈。
- 不得加 skip-ci 或使用會跳過必要 CI 的更新流程；修正後必須保存最終 SHA 與所有適用 checks 的成功證據。

### D-22 內部文件（docs/、*.md）不進搜尋索引
- **決策**：`vercel.json` 對 `/docs/(.*)` 回 `X-Robots-Tag: noindex,nofollow`。內部流程文件是薄的非醫療內容，不該進 YMYL 站的索引。
- **錨**：本檔所屬 commit。

### D-23 三大主題叢集的內鏈已完整，不要過度加鏈
- **事實（審計結論，錨 `4aded2b`）**：兒童近視控制、乾眼症、飛蚊症-視網膜剝離三個叢集的文章間**已全數雙向互連**（文內「延伸閱讀」清單 + `.hs-related-pill` + 靜態 related 區塊三層）。當時唯一缺口（floaters → high-myopia-maculopathy）已補。
- **規則**：新文章發布時把它接進所屬叢集（雙向、描述性錨點）即可；**不要**對既有文章批量「補內鏈」——審查工具若建議大量加鏈，先跑 `grep -oE 'href="/blog/[a-z0-9-]+"' blog/<slug>.html | sort | uniq -c` 驗證是否真缺。

### D-24 admin 儲存的 runtime-helper strip 清單是「雙檔耦合、由 checker 強制同步」
- **決策**：WYSIWYG 存檔要剝除 blog-shared.js 注入的 runtime helper，此清單**必存在兩處**——客戶端 `blog/blog-admin.js` 的 `_sanitizeForSerialize`（preview/draft/save 前跑）與伺服器端 `api/admin/_save.js` 的 `RUNTIME_HELPER_IDS`（commit 前的 defense-in-depth）。兩個 runtime 無法共用 module，所以**不追求「一份檔案」，改用 `_check_runtime_helper_sync.py` 強制兩份等價**（client = server ∪ {hs-admin-bar, hs-admin-status, hs-admin-css}）。
- **理由**：server 剝而 client 沒剝 → admin preview 顯示的與入庫的不一致（preview 說謊）；client 剝而 server 沒剝 → 過時 helper 混入 commit（reload 時因注入器 `if(getElementById)return` 不重建 → 永久化）。等價才能同時避免兩者。
- **耦合（三處，改一處要改三處）**：`blog/blog-admin.js` 的 strip 陣列 ↔ `api/admin/_save.js` 的 `RUNTIME_HELPER_IDS` ↔ `_check_runtime_helper_sync.py`（在 `_check_all.py --quick` 內，pre-push 會擋）。**server 為 canonical**。
- **陷阱**：新增/移除任一 runtime helper（`DN.inject*`/`add*`/一次性 `<style id="hs-*-css">`）時，兩清單都要同步；checker 會擋 drift。但**有 authored 佔位的 id 不可加入**（`hs-related`/`hs-feedback`/`hs-support`——見 BACKLOG M-06/M-07：strip 它們＝刪文章原始碼裡的掛載點＝data-loss）。判斷準則：純 `createElement` 且無對應 authored `<div id>` 才可 strip。
- **重開條件**：若日後把 admin 前端改成 ESM 並能與 server 共用一份 `RUNTIME_HELPER_IDS`（例如 build 期注入或共用 config JSON），可退役 checker、改真單一來源。

---

## 附：本帳本的維護規則
- 新決策定案時**立即**追加一條（格式照舊：決策/理由/錨/耦合/重開條件），並在 commit message 註明 `docs: DECISIONS +D-xx`。
- 決策被正式推翻時**不要刪除**，改為 `~~刪除線~~ + SUPERSEDED by D-yy (commit)`——歷史脈絡本身是資產。
- 本檔與現實衝突時：以 repo 現狀 + git log 為準，並修正本檔（先查證，再改文件）。


### D-25 實體連結（entity linking）政策：`sameAs` 只給「同一個實體」
- **決策**：文章 `about` 的每個 `MedicalCondition` 節點加 `sameAs: [Wikidata, en.wikipedia]`，**但只有在該節點的 `name` 恰好就是該實體時才加**。手術/治療決策主題（「白內障手術選擇」「青光眼治療」）、複合主題（「白內障合併散光」）、比實體更窄的亞型（「非感染性葡萄膜炎」「兒童近視」「帶狀疱疹眼疾合併角膜基質炎」）、部位限定疾病（「淚腺腺樣囊狀癌」）、以及無對應實體者（「近視性黃斑部病變」——`Degenerative myopia` 只是 `Myopia#Types` 的轉址）**一律不加**，改列入 `UNMAPPED` 並寫明理由。目前 **16 個 condition 對應、9 個明確豁免 = 25 個全數決定**。
- **為什麼**：schema.org 定義 `sameAs` 是「明確指出該項目**身分**的 URL」。近似連結等於宣稱文章講的是**另一種病**，比不標更糟。
- **表以 `(slug, condition name)` 為鍵,不以 slug 為鍵**（外審第 3 點）：slug 鍵表達不了兩件本 repo 實際需要的事——(a) 一篇文章可有**多個** condition（`floaters-retinal-detachment` 的 飛蚊症／視網膜剝離 是兩個獨立節點、各有身分,slug 鍵會把它們併成一個連結）；(b) **身分屬於名稱**：slug 鍵之下,把 condition 改名成更窄或複合的病名仍會蓋上舊 URI,守衛看不出來。改名現在會讓建置失敗。
- **Q-id 來源紀律**：只能經 Wikipedia API（`action=query&prop=pageprops&ppprop=wikibase_item&redirects=1`）解析——它回傳轉址後的正規標題與對應 Wikidata item。**禁止憑記憶手加 Q-id。** 曾試過用既有 ICD-10 碼經 Wikidata P494 批次解析,回傳 `H16 → Q4393309 = dextran-40`(一種多醣,不是角膜炎),因為 Wikidata 該項目帶有錯誤陳述。其中 5 項另經該 ICD-10 查詢交叉驗證且一致(結膜炎/乾眼/甲狀腺眼疾/飛蚊/近視)。
- **守門**：`_check_entity_links.py` **fail-closed**——每個 about-MedicalCondition 必須恰好落在兩表之一;**沒有 condition 的文章也是錯誤**(只有 `index`/`topics` 這類列表頁在 `NO_CONDITION_OK` 白名單,且它們若宣告 MedicalWebPage 也會報錯);另檢查 Q-id 格式、殘留鍵(改名/改檔後對不到任何 condition)、兩表重複、豁免理由不得是佔位字串、URI 前綴不得被改指他處。JSON-LD 解析走**任意深度、任意屬性**——不只 top-level 與 `@graph`,連 `mainEntity`／`subjectOf` 這類節點值屬性底下的 condition 也看得到(外審 round-2:原本只遞迴 `@graph`,藏在 `mainEntity` 底下的第二個 condition 兩邊都看不到,而同層既有的 condition 又讓頁面看起來已被清點——**docstring 宣稱的覆蓋大於實作**,正是本守衛要抓的那一類缺陷);單／雙引號的 script tag 都接受。變異測試 12/12。checker **import** normalizer 的表與解析器而非各自維護（同 D-24 的耦合紀律）。
- **順帶修正的內容錯誤**：`飛蚊症` 的 `alternateName` 原列「後玻璃體剝離」——PVD 是飛蚊症的**成因**不是同義詞,與 `sameAs: Floater` 的身分宣告自相矛盾。已從 `_inject_medicalwebpage.py` 的 metadata 與文章 HTML 兩處移除。
- **鏈位置**：排在 `_normalize_reviewed_by.py` 之後、`_gen_en_pages.py` **之前**,讓 `/en/` 鏡像繼承。**更正一個曾寫錯的理由**：ld+json 的改動**不影響** CSP hash——`_gen_csp_hashes.py` 的 `is_executable_script()` 明確把 `application/ld+json` 視為 inert 並排除。
- **重開條件**：若 Wikidata 日後為上述豁免主題建立精確項目,逐案移入 `ENTITY_BY_CONDITION`（仍須經 Wikipedia API 核實）。
- **錨**：本次 commit。**關聯**：D-08（`sameAs` 只能用站主提供的 URL——那條規範**人物**身分；本條是**疾病**實體,屬公開事實,不受該限制）、D-24。


### D-26 SW 生命週期檢查器維持文字比對,不引入 JS parser
- **決策(站主定案 2026-07-27)**:`_check_pwa.py` 對 install／`warmPopular` 的斷言**維持正則 + 括號配對 + 值位置判定**,**不**引入 acorn 之類的 JS parser 改寫成 AST 查詢。BACKLOG `R-01` 標為 ⛔ 不修。
- **理由**:codex GPT-5.6-sol 在 P-04 補審第 8 輪明確判定,剩下的規避「需要刻意寫誤導性的結構改寫,不是普通的未來修改會無聲重新引入的缺陷」。為一個已判定夠用的迴歸守衛增加供應鏈依賴與 CI 複雜度,投報率為負。
- **仍然成立的前提**:該檢查器在程式碼裡**自述**它是文字比對而非資料流證明,且對合理重構 **fail-closed**(大聲失敗優於假綠)。變異矩陣 15/15 涵蓋每一輪外審提出的繞過。
- **重開條件(已收窄)**:只有在專案**因其他理由**引入 JS parser 時,才順手把那些斷言改寫成 AST 查詢。**在那之前不要重開。**
- **錨**:本次 commit。**關聯**:P-04、BACKLOG R-01、REVIEW-PLAYBOOK §6。


### D-27 P-01 字型載入償還方案 = 非阻塞 + CSP 相容 bootstrap
- **決策(站主定案 2026-07-27)**:償還 D-12 接受的字型債,採 **(b) 非阻塞載入並讓它相容 CSP**;不採 (a) 自架 woff2、不採 (c) 砍裝飾字型。
- **關鍵限制(定案時已知)**:**不得**使用 `onload="this.media='all'"`。`_gen_csp_hashes.py` 只對 `<script>`／`<style>` **內容**算 hash,**不涵蓋屬性上的 inline event handler**,而 D-16 的 CSP 是 fail-closed 且無 `'unsafe-hashes'` → 該 handler 會被擋,字型永不載入。必須改用 `rel="preload" as="style"` + `<script>` 內的 `addEventListener`,並保留 `<noscript>` 後備。
- **狀態**：已施作。現行 HTML 與 `api/admin/_new.js` 均非阻塞，`_check_performance_budget.py` 同時檢查產物與 scaffold。歷史漏改 scaffold 已在 `433ce06` 修復。
- **錨**:本次 commit。**關聯**:D-12(原始接受)、D-16(fail-closed CSP)、BACKLOG P-01。


### D-29 一般衛教與醫師研究筆記並重（2026-09-06）
- 使用者已選定兩類內容並重。首頁提供同等清楚的入口，保留研究深度；文章以靜態段落捷徑服務不同問題。
- 推薦排序先看疾病與臨床主題，再看內容分類與日期。此為調整既有推薦的相關性，並非推翻 D-23 或批量增加文內連結。
- 先落實可量測的閱讀試點；不以增加字數、重複關鍵字或縮短醫療限制換取點擊。醫療核可規則不變。
- 重開條件：站主改變主要讀者定位，或分眾實測支持新的入口安排。
- 詳細範圍與事件定義見 READER-EXPERIENCE.md。

### D-30 首次閱讀語言依網址決定（2026-10-02）
- 沒有有效 Cookie 或 localStorage 語言偏好時，中文 canonical 網址以中文呈現，`/en` 與 `/en/…` 以英文呈現；不依瀏覽器語系自動改寫中文網址的正文。
- 手動切換、已保存的有效語言偏好及編輯器預覽語言維持原優先序。英文生成頁的既有 bootstrap、stub／noindex 邊界與未翻譯內容政策保持原狀。
- 搜尋爬蟲與一般訪客使用相同規則，不以 user-agent 或國家提供不同內容。語言預設修正不保證索引、排名或點擊成長。
- 依據：[Google 語言適應頁面指引](https://developers.google.com/search/docs/specialty/international/locale-adaptive-pages?hl=en)。重開條件：站主另定語言導覽政策，或已量測的讀者任務需求支持改變。
