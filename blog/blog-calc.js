/* Calculators of /tools and of three articles, loaded on demand by blog-shared.js
 * (D-39). A result appears only for answers the reader gave (D-40). */
(function () {
  var DN = window.DN;
  if (!DN || DN.mountCalculators) return;
  var attrEsc = require('./reader-search.js').escapeHtml;

  // =====================================================================
  // CALCULATOR FRAMEWORK (DermNotes-parity)
  // ---------------------------------------------------------------------
  // Generic config-driven calculator builder used by all ophth calculators.
  // Each calculator declares: id, title, sub-text, rows (number/select/buttons),
  // calc(values) → { score, band, bg, fg, interp }, and disclaimer.
  // Calculators auto-mount inside <article.max-w-3xl> (article context) or
  // inside any <div data-calc="<name>"> placeholder (e.g. on /tools).
  // =====================================================================
  DN.calcStyles = function () {
    if (document.getElementById('hs-calc-css')) return;
    var st = document.createElement('style');
    st.id = 'hs-calc-css';
    st.textContent =
      '.hs-calc{background:#fff;border:1px solid var(--border,#dcd5c8);border-radius:14px;padding:18px 22px;margin:24px 0;box-shadow:0 8px 24px -14px rgba(58,90,124,.2)}' +
      '.hs-calc h3.hs-calc-title{font-family:\'Noto Serif TC\',Georgia,serif;font-size:18px;font-weight:700;color:#0f172a;margin:0 0 4px}' +
      '.hs-calc .hs-calc-sub{font-size:12.5px;color:#5e574e;margin-bottom:14px;line-height:1.6}' +
      '.hs-calc-row{display:grid;grid-template-columns:1fr auto;align-items:center;gap:10px;padding:8px 0;border-top:1px solid #ebe4d8}' +
      '.hs-calc-row:first-of-type{border-top:0}' +
      '.hs-calc-row label{font-size:13.5px;color:#2a2620;font-weight:600}' +
      '.hs-calc-row .hs-calc-hint{display:block;font-size:11.5px;color:#6e6759;font-weight:400;margin-top:2px;line-height:1.4}' +
      '.hs-calc-input{width:90px;padding:6px 10px;border:1px solid var(--border,#dcd5c8);border-radius:8px;font-size:14px;text-align:center;color:#0f172a;font-weight:700;background:#fff}' +
      '.hs-calc-input[aria-invalid="true"]{border-color:#b91c1c;background:#fef2f2}' +
      '.hs-calc-band:empty{display:none}' +
      '.hs-calc-interp.is-wrong{color:#991b1b;font-weight:600}' +
      '.hs-calc-input:focus{outline:none;border-color:rgba(58,90,124,.6);box-shadow:0 0 0 3px rgba(143,179,212,.20)}' +
      '.hs-calc-result{margin-top:14px;padding:14px 16px;background:linear-gradient(135deg,#e3edf6,#f0f6f4);border:1px solid #b8cfe3;border-radius:12px}' +
      '.hs-calc-score{font-family:\'Noto Serif TC\',Georgia,serif;font-size:32px;font-weight:800;color:#243b56;line-height:1;margin:0}' +
      '.hs-calc-band{display:inline-block;margin-left:10px;padding:4px 12px;border-radius:9999px;font-size:12px;font-weight:700;letter-spacing:.04em;vertical-align:middle}' +
      '.hs-calc-interp{font-size:13px;color:#0f172a;line-height:1.7;margin-top:6px}' +
      '.hs-calc-disclaimer{font-size:11px;color:#6e6759;margin-top:10px;line-height:1.6;font-style:italic}' +
      '.hs-calc-tools-link{display:inline-flex;align-items:center;gap:5px;margin-top:10px;padding:6px 12px;border-radius:9999px;background:var(--mint-soft,#dde7e2);color:#243b56;font-size:12px;font-weight:700;text-decoration:none;border:1px solid #b8cfe3}' +
      '.hs-calc-tools-link:hover{background:#b8cfe3}' +
      '.hs-radio-group{display:flex;gap:6px;flex-wrap:wrap}' +
      '.hs-radio-group button{padding:5px 10px;border-radius:8px;border:1px solid var(--border,#dcd5c8);background:#fff;font-size:12.5px;font-weight:600;color:#5e574e;cursor:pointer;min-width:34px}' +
      '.hs-radio-group button.active{background:linear-gradient(180deg,#8fb3d4,#243b56);color:#fff;border-color:transparent}';
    document.head.appendChild(st);
  };

  // Generic builder. Number fields start empty and lists start at 「請選擇」 unless the row has a
  // `def`. Nothing is calculated until every field holds an allowed value, except that
  // `cfg.early(values)` may name an answer that decides the result on its own (an acute
  // warning sign must never wait for the other questions).
  // cfg: { id, tool, title, sub, rows[], calc(v)->result, disclaimer, toolsAnchor?, mountSel? }
  DN._buildCalc = function (cfg) {
    DN.calcStyles();
    // mountSel can be a CSS selector for a specific placeholder; otherwise mount after article
    var mountAfter = null, mountInto = null;
    if (cfg.mountSel) {
      mountInto = document.querySelector(cfg.mountSel);
      if (!mountInto) return null;
    } else {
      mountAfter = document.querySelector('article.max-w-3xl');
      if (!mountAfter) return null;
    }
    if (document.getElementById(cfg.id)) return null;

    var rowsHTML = (cfg.rows || []).map(function (r, index) {
      var inputId = attrEsc(cfg.id + '-field-' + index);
      var hint = r.hint ? '<span class="hs-calc-hint">' + r.hint + '</span>' : '';
      if (r.type === 'number') {
        return '<div class="hs-calc-row"><label for="' + inputId + '">' + r.label + hint + '</label>' +
          '<input id="' + inputId + '" type="number" min="' + (r.min != null ? r.min : 0) + '" max="' + (r.max != null ? r.max : 100) + '" step="' + (r.step || 1) + '" value="' + (r.def != null ? r.def : '') + '" class="hs-calc-input" data-key="' + r.key + '" /></div>';
      } else if (r.type === 'select') {
        var opts = r.options.map(function (o) { return '<option value="' + o.v + '"' + (o.def ? ' selected' : '') + (o.en ? ' data-zh="' + o.label + '" data-en="' + o.en + '"' : '') + '>' + o.label + '</option>'; }).join('');
        if (!r.options.some(function (o) { return o.def; })) opts = '<option value="" selected data-zh="請選擇" data-en="Choose">請選擇</option>' + opts;
        return '<div class="hs-calc-row"><label for="' + inputId + '">' + r.label + hint + '</label>' +
          '<select id="' + inputId + '" class="hs-calc-input" data-key="' + r.key + '" style="width:auto;min-width:140px">' + opts + '</select></div>';
      }
      return '';
    }).join('');

    var inner =
      '<div class="hs-calc" id="' + cfg.id + '">' +
        '<h3 class="hs-calc-title">' + cfg.title + '</h3>' +
        '<div class="hs-calc-sub">' + cfg.sub + '</div>' +
        rowsHTML +
        '<div class="hs-calc-result" role="status">' +
          '<div><span class="hs-calc-score" data-result="score">—</span><span class="hs-calc-band" data-result="band"></span></div>' +
          '<div class="hs-calc-interp" data-result="interp"></div>' +
        '</div>' +
        (cfg.toolsAnchor ? '<a href="/tools#' + cfg.toolsAnchor + '" class="hs-calc-tools-link" data-zh="查看完整 ' + (cfg.guideLabelZh || cfg.tool) + ' 使用指南 →" data-en="View full ' + (cfg.guideLabelEn || cfg.tool) + ' guide →">查看完整 ' + (cfg.guideLabelZh || cfg.tool) + ' 使用指南 →</a>' : '') +
        '<div class="hs-calc-disclaimer">' + cfg.disclaimer + '</div>' +
      '</div>';

    var box;
    if (mountInto) {
      mountInto.innerHTML = inner;
      box = mountInto.querySelector('.hs-calc');
    } else {
      box = document.createElement('section');
      // M-07: the fallback wrapper carries its own id so the admin sanitizer
      // can strip the WHOLE section. Stripping only the inner #hs-<calc> would
      // leave an empty <section> baked into the source, and the next save would
      // add another one. Both ids are in the strip lists (see blog-admin.js /
      // api/admin/_save.js); D-24 keeps the two lists in sync.
      box.id = cfg.id + '-wrap';
      box.className = 'max-w-3xl mx-auto px-5 sm:px-8 my-6';
      box.innerHTML = inner;
      // DN.loadCalculators noted this place before the blocks that follow the article were
      // added, so the order on the page does not depend on how fast this file arrived.
      var before = DN._calcBefore;
      mountAfter.parentNode.insertBefore(box, before && before.parentNode === mountAfter.parentNode ? before : mountAfter.nextSibling);
      DN._calcBefore = box;
    }

    var fields = Array.prototype.slice.call(box.querySelectorAll('[data-key]'));
    var byKey = {};
    (cfg.rows || []).forEach(function (r) { byKey[r.key] = r; });
    // '' (not answered), 'bad' (not an allowed value) or 'ok'.
    function state(el) {
      if (el.tagName === 'SELECT') return el.value === '' ? '' : 'ok';
      if (el.value.trim() === '') return el.validity && el.validity.badInput && el !== document.activeElement ? 'bad' : '';
      var n = Number(el.value), whole = (byKey[el.dataset.key].step || 1) === 1;
      return Number.isFinite(n) && n >= Number(el.min) && n <= Number(el.max) && (!whole || Number.isInteger(n)) ? 'ok' : 'bad';
    }
    function name(el, lang) {
      var words = el.closest('.hs-calc-row').querySelector('label [data-zh]');
      return words ? words.getAttribute('data-' + lang) : '';
    }
    function put(el, zh, en) {
      var lang = DN.detectLang() === 'en' ? en : zh;
      el.innerHTML = lang;
      // Without a tag the page's language switch writes plain text: keep < as a character.
      [['data-zh', zh], ['data-en', en]].forEach(function (pair) {
        var probe = document.createElement('div');
        probe.innerHTML = pair[1];
        el.setAttribute(pair[0], probe.childElementCount ? pair[1] : probe.textContent);
      });
    }
    function show(r, wrong) {
      box.querySelector('[data-result="score"]').textContent = r.score;
      var bEl = box.querySelector('[data-result="band"]');
      put(bEl, r.band, r.bandEn || r.band);
      bEl.style.background = r.bg; bEl.style.color = r.fg;
      var iEl = box.querySelector('[data-result="interp"]');
      put(iEl, r.interp, r.interpEn || r.interp);
      iEl.classList.toggle('is-wrong', !!wrong);
    }
    function update() {
      var v = {}, answered = 0, wrong = null;
      fields.forEach(function (el) {
        var is = state(el);
        if (is === 'bad') { el.setAttribute('aria-invalid', 'true'); wrong = wrong || el; }
        else el.removeAttribute('aria-invalid');
        if (is === 'ok') answered++;
        v[el.dataset.key] = is !== 'ok' ? null : el.tagName === 'SELECT' ? el.value : Number(el.value);
      });
      if (cfg.allowUnanswered || (cfg.early && cfg.early(v)) || (!wrong && answered === fields.length)) return show(cfg.calc(v));
      var count = answered + ' / ' + fields.length;
      var range = wrong && [wrong.min, wrong.max], whole = wrong && (byKey[wrong.dataset.key].step || 1) === 1;
      show({
        score: '—', band: answered ? '已填 ' + count : '', bandEn: answered ? count + ' filled in' : '', bg: '#e3edf6', fg: '#243b56',
        interp: wrong ? '「' + name(wrong, 'zh') + '」請填 ' + range.join(' 到 ') + (whole ? ' 的整數。' : ' 之間的數字。') : '填完所有欄位後，這裡會顯示結果。',
        interpEn: wrong ? '“' + name(wrong, 'en') + '”: enter a ' + (whole ? 'whole ' : '') + 'number from ' + range.join(' to ') + '.' : 'Fill in every field to see the result here.'
      }, !!wrong);
    }
    fields.forEach(function (el) {
      el.addEventListener('input', update);
      el.addEventListener('change', update);
      el.addEventListener('blur', update);
    });
    update();
    if (typeof gtag === 'function') {
      try {
        var view = { tool: cfg.tool, page_path: location.pathname };
        if (cfg.definitionVersion) view.definition_version = cfg.definitionVersion;
        gtag('event', 'calculator_view', view);
      } catch (e) {}
    }
    return box;
  };

  // ---------------------------------------------------------------------
  // CALCULATOR 1 — custom six-item dry-eye symptom check (乾眼症狀檢視).
  // Keep the legacy function/DOM/anchor names for saved links and CMS stripping.
  // Version the event identity: historical OSDI views are not comparable scores.
  // ---------------------------------------------------------------------
  DN.injectOSDI = function (mountSel) {
    DN._buildCalc({
      id: 'hs-osdi', tool: 'DryEyeSymptoms6', toolsAnchor: 'osdi',
      definitionVersion: 'custom-six-v1',
      guideLabelZh: '乾眼症狀檢視', guideLabelEn: 'dry-eye symptom check',
      mountSel: mountSel, allowUnanswered: true,
      title: '<span data-zh="乾眼症狀檢視（6題）" data-en="Dry-eye symptom check (6 questions)">乾眼症狀檢視（6題）</span>',
      sub: '<span data-zh="回想最近一週，0=從未、4=一直；可略過不適用的題目。" data-en="Recall the past week: 0=never, 4=all the time; skip items that do not apply.">回想最近一週，0=從未、4=一直；可略過不適用的題目。</span>',
      rows: [
        { type:'number', key:'q1', min:0, max:4, def:'', label:'<span data-zh="眼睛畏光" data-en="Eyes sensitive to light">眼睛畏光</span>', hint:'0–4' },
        { type:'number', key:'q2', min:0, max:4, def:'', label:'<span data-zh="眼睛有沙礫感 / 異物感" data-en="Gritty / foreign-body sensation">眼睛有沙礫感 / 異物感</span>', hint:'0–4' },
        { type:'number', key:'q3', min:0, max:4, def:'', label:'<span data-zh="眼睛痠痛 / 灼熱" data-en="Painful or sore">眼睛痠痛 / 灼熱</span>', hint:'0–4' },
        { type:'number', key:'q4', min:0, max:4, def:'', label:'<span data-zh="視力模糊" data-en="Blurred vision">視力模糊</span>', hint:'0–4' },
        { type:'number', key:'q5', min:0, max:4, def:'', label:'<span data-zh="使用 3C 螢幕時症狀加重" data-en="Worse with screens">使用 3C 螢幕時症狀加重</span>', hint:'0–4' },
        { type:'number', key:'q6', min:0, max:4, def:'', label:'<span data-zh="冷氣 / 風 / 乾燥環境加重" data-en="Worse in AC / wind">冷氣 / 風 / 乾燥環境加重</span>', hint:'0–4' }
      ],
      calc: function (v) {
        var answers = ['q1','q2','q3','q4','q5','q6'].map(function (k) { return v[k]; })
          .filter(function (n) { return typeof n === 'number' && Number.isInteger(n) && n >= 0 && n <= 4; });
        var average = answers.length ? (answers.reduce(function (sum, n) { return sum + n; }, 0) / answers.length).toFixed(1) : '—';
        return { score: answers.length + ' / 6', band: '已完成題數', bandEn: 'Answered items', bg: '#e3edf6', fg: '#243b56',
          interp: '平均頻率：' + average + ' / 4。無論頻率高低，都不能確認或排除乾眼；持續或影響生活請就醫，突然視力變化或劇痛請儘速就醫。',
          interpEn: 'Mean frequency: ' + average + ' / 4. Frequency alone does not confirm or exclude dry eye. Seek assessment for persistent or troublesome symptoms; sudden vision changes or severe pain need urgent care.' };
      },
      disclaimer: '<span data-zh="結果可協助向眼科醫師描述症狀。" data-en="Use the result to describe your symptoms to your ophthalmologist.">結果可協助向眼科醫師描述症狀。</span>'
    });
  };

  // ---------------------------------------------------------------------
  // CALCULATOR 2 — DEQ-5 (Dry Eye Questionnaire, 5 items, 0-22)
  // Validated: Chalmers RL et al, Cont Lens Anterior Eye 2010.
  // ≥6 = likely dry eye; ≥12 = consider Sjögren screening.
  // ---------------------------------------------------------------------
  DN.injectDEQ5 = function (mountSel) {
    DN._buildCalc({
      id: 'hs-deq5', tool: 'DEQ-5', toolsAnchor: 'deq5',
      mountSel: mountSel,
      title: '<span data-zh="DEQ-5 — 5 題快速乾眼篩檢" data-en="DEQ-5 — 5-item dry-eye screen">DEQ-5 — 5 題快速乾眼篩檢</span>',
      sub: '<span data-zh="5 題版本,1 分鐘填完。≥ 6 分高度懷疑乾眼;≥ 12 分建議篩檢修格蘭氏症 (anti-SSA/Ro)。" data-en="5 items, ~1 min. ≥6 suggestive of DED; ≥12 prompts Sjögren screening.">5 題版本，1 分鐘填完。≥ 6 分高度懷疑乾眼；≥ 12 分建議篩檢修格蘭氏症 (anti-SSA/Ro)。</span>',
      rows: [
        { type:'number', key:'d1', min:0, max:4, label:'<span data-zh="眼睛不適頻率" data-en="Discomfort frequency">眼睛不適頻率 (0–4)</span>', hint:'0=從未  ·  4=一直' },
        { type:'number', key:'d2', min:0, max:5, label:'<span data-zh="眼睛不適在一天結束時的嚴重度" data-en="End-of-day intensity">不適嚴重度 (0–5)</span>', hint:'0=無  ·  5=非常嚴重' },
        { type:'number', key:'d3', min:0, max:4, label:'<span data-zh="眼睛乾燥頻率" data-en="Dryness frequency">乾燥頻率 (0–4)</span>', hint:'0–4' },
        { type:'number', key:'d4', min:0, max:5, label:'<span data-zh="一天結束時乾燥嚴重度" data-en="End-of-day dryness intensity">乾燥嚴重度 (0–5)</span>', hint:'0–5' },
        { type:'number', key:'d5', min:0, max:4, label:'<span data-zh="眼睛紅 / 含淚的頻率" data-en="Watery eyes frequency">眼睛紅 / 含淚 (0–4)</span>', hint:'0–4' }
      ],
      calc: function (v) {
        var s = v.d1 + v.d2 + v.d3 + v.d4 + v.d5;
        var band, bg, fg, interp;
        if (s < 6)       { band = '正常';     bg = '#dcfce7'; fg = '#14532d'; interp = '正常 (DEQ-5 &lt; 6) — 乾眼症可能性低。維持每 20–20–20 螢幕休息與環境保濕即可。'; }
        else if (s < 12) { band = '可能乾眼'; bg = '#fef9c3'; fg = '#854d0e'; interp = '可能乾眼 (DEQ-5 6–11) — 建議眼科門診做 <strong>TBUT + Schirmer 試驗</strong> 確認嚴重度。'; }
        else             { band = '高度懷疑'; bg = '#fee2e2'; fg = '#991b1b'; interp = '高度懷疑 (DEQ-5 ≥ 12) — 除乾眼外，應抽血篩檢 <strong>修格蘭氏症 (anti-SSA/Ro, anti-SSB/La, ANA)</strong> 與紅斑性狼瘡。'; }
        return { score: s + ' / 22', band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* DEQ-5: Chalmers RL et al, <em>Cont Lens Anterior Eye</em> 2010. 修格蘭氏症初篩切點：DEQ-5 ≥ 12（Bunya VY 2018）。'
    });
  };

  // ---------------------------------------------------------------------
  // CALCULATOR 3 — Snellen ↔ LogMAR converter (utility, lookup table)
  // ---------------------------------------------------------------------
  DN.injectSnellenLogMAR = function (mountSel) {
    DN._buildCalc({
      id: 'hs-snellen', tool: 'Snellen↔LogMAR', toolsAnchor: 'snellen',
      mountSel: mountSel,
      title: '<span data-zh="Snellen ↔ LogMAR 視力換算" data-en="Snellen ↔ LogMAR converter">Snellen ↔ LogMAR 視力換算</span>',
      sub: '<span data-zh="LogMAR = log₁₀(1 ÷ Snellen 小數)。臨床研究多用 LogMAR(線性可加減)。" data-en="LogMAR = log10(1 ÷ Snellen decimal). Used in clinical trials for additive properties.">LogMAR = log₁₀(1 ÷ Snellen 小數)。臨床研究多用 LogMAR（線性可加減）。</span>',
      rows: [
        { type:'select', key:'snellen', label:'<span data-zh="Snellen 小數" data-en="Snellen decimal">Snellen 視力</span>', hint:'',
          options: [
            { v:'2.0',  label:'2.0  (20/10)' },
            { v:'1.5',  label:'1.5  (20/13)' },
            { v:'1.2',  label:'1.2  (20/17)' },
            { v:'1.0',  label:'1.0  (20/20)', def:true },
            { v:'0.8',  label:'0.8  (20/25)' },
            { v:'0.63', label:'0.63 (20/32)' },
            { v:'0.5',  label:'0.5  (20/40)' },
            { v:'0.4',  label:'0.4  (20/50)' },
            { v:'0.32', label:'0.32 (20/63)' },
            { v:'0.25', label:'0.25 (20/80)' },
            { v:'0.2',  label:'0.2  (20/100)' },
            { v:'0.16', label:'0.16 (20/125)' },
            { v:'0.125',label:'0.125 (20/160)' },
            { v:'0.1',  label:'0.1  (20/200) · 法定低視力' },
            { v:'0.05', label:'0.05 (20/400) · 法定盲' },
            { v:'0.025',label:'0.025 (20/800)' }
          ]
        }
      ],
      calc: function (v) {
        var dec = parseFloat(v.snellen) || 1.0;
        var logmar = Math.log10(1 / dec);
        var ft = (20 / dec).toFixed(0);
        var band = '視力換算', bg = '#e3edf6', fg = '#243b56';
        var legal = '';
        if (dec <= 0.05) legal = '<br/>⚠ <strong>WHO 法定盲</strong> (best-corrected ≤ 20/400 / 0.05 / LogMAR ≥ 1.30)';
        else if (dec <= 0.1) legal = '<br/>⚠ <strong>低視力</strong> (best-corrected 20/70 ~ 20/200 / 0.1 ~ 0.3)';
        var interp = 'Snellen <strong>20/' + ft + '</strong> = 小數 <strong>' + dec.toFixed(3) + '</strong> = LogMAR <strong>' + logmar.toFixed(2) + '</strong>。' +
          '<br/>每改善 1 行（5 字母）= LogMAR 減少 0.10。' + legal;
        return { score: 'logMAR ' + logmar.toFixed(2), band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* 換算公式：LogMAR = -log₁₀(decimal Snellen)。臨床/研究用 ETDRS 視力表，每行 5 字母線性間距。'
    });
  };

  // ---------------------------------------------------------------------
  // CALCULATOR 4 — Spherical Equivalent (SE = sphere + cylinder/2)
  // Used to track myopia progression independently of astigmatism axis.
  // ---------------------------------------------------------------------
  DN.injectSphericalEquivalent = function (mountSel) {
    DN._buildCalc({
      id: 'hs-se', tool: 'SE', toolsAnchor: 'se',
      mountSel: mountSel,
      title: '<span data-zh="球面等價度數 SE 計算器" data-en="Spherical Equivalent (SE) calculator">球面等價度數 SE 計算器</span>',
      sub: '<span data-zh="SE = sphere + cylinder ÷ 2。追蹤近視進展時最常用,可比較不同散光軸的兩次驗光。" data-en="SE = sphere + cyl/2. Used for tracking myopia progression across visits.">SE = sphere + cylinder ÷ 2。追蹤近視進展時最常用，可比較不同散光軸的兩次驗光。</span>',
      rows: [
        { type:'number', key:'sph', min:-30, max:30, step:0.25, label:'<span data-zh="球面度數 Sphere (D)" data-en="Sphere (D)">Sphere · 球面 (D)</span>', hint:'近視為負；遠視為正' },
        { type:'number', key:'cyl', min:-10, max:10, step:0.25, label:'<span data-zh="散光度數 Cylinder (D)" data-en="Cylinder (D)">Cylinder · 散光 (D)</span>', hint:'散光通常為負（minus-cyl form）；沒有散光填 0' }
      ],
      calc: function (v) {
        var se = v.sph + v.cyl / 2;
        var band, bg, fg, interp;
        if (se >= 0)              { band = '遠視 / 正視';   bg = '#dcfce7'; fg = '#14532d'; interp = 'SE = ' + se.toFixed(2) + ' D — 遠視或正視範圍。'; }
        else if (se > -3)         { band = '輕度近視';     bg = '#fef9c3'; fg = '#854d0e'; interp = 'SE = ' + se.toFixed(2) + ' D — <strong>輕度近視 (&lt; -3.00 D)</strong>。每年進展 &gt; -0.50 D 應介入近視控制（兒童）。'; }
        else if (se > -6)         { band = '中度近視';     bg = '#fed7aa'; fg = '#9a3412'; interp = 'SE = ' + se.toFixed(2) + ' D — <strong>中度近視 (-3.00 ~ -6.00 D)</strong>。視網膜剝離風險增加，建議每年散瞳眼底檢查。'; }
        else if (se > -10)        { band = '高度近視';     bg = '#fee2e2'; fg = '#991b1b'; interp = 'SE = ' + se.toFixed(2) + ' D — <strong>高度近視 (-6.00 ~ -10.00 D)</strong>。視網膜剝離、近視性黃斑病變、青光眼風險升高，建議每 6–12 個月眼底 + OCT 追蹤。'; }
        else                      { band = '極度近視';     bg = '#fee2e2'; fg = '#991b1b'; interp = 'SE = ' + se.toFixed(2) + ' D — <strong>病理性近視 (≤ -10.00 D)</strong>。眼軸 ≥ 26.5 mm，黃斑部出血/萎縮、青光眼風險顯著升高，需每 6 個月專科追蹤。'; }
        return { score: se.toFixed(2) + ' D', band: band, bg: bg, fg: fg, interp: interp };
      },
      disclaimer: '* 兒童近視控制目標：減緩進展速率 50%（IMI 2023 共識）。低濃度阿托品 0.05% 為目前實證最強。'
    });
  };

  // ---------------------------------------------------------------------
  // CALCULATOR 5 — Floater Red-Flag self-check (decision support, NOT diagnosis)
  // Acute symptoms require same-day assessment; history alone is not an acute symptom.
  // ---------------------------------------------------------------------
  DN.injectFloaterRedFlag = function (mountSel) {
    DN._buildCalc({
      id: 'hs-floater-rf', tool: 'FloaterRedFlag', toolsAnchor: 'floater',
      definitionVersion: 'acute-symptoms-v2',
      guideLabelZh: '飛蚊警訊', guideLabelEn: 'floater red-flag', mountSel: mountSel,
      early: function (v) { return ['r1','r2','r3','r4'].some(function (k) { return v[k] === '1'; }); },
      title: '<span data-zh="飛蚊症 6 大警訊 自我檢核" data-en="Floater Red-Flag self-check">飛蚊症 6 大警訊 自我檢核</span>',
      sub: '<span data-zh="突然增加大量飛蚊、閃光、黑幕／視野缺損或視力下降，請當天就醫做眼科評估。本工具不能排除視網膜裂孔或剝離；病史風險與急性症狀分開判讀。" data-en="A sudden shower of floaters, flashes, a curtain/field defect or reduced vision requires same-day ophthalmic assessment. This tool cannot rule out a retinal tear or detachment; history risk is separate from acute symptoms.">突然增加大量飛蚊、閃光、黑幕／視野缺損或視力下降，請當天就醫做眼科評估。本工具不能排除視網膜裂孔或剝離；病史風險與急性症狀分開判讀。</span>',
      rows: [
        { type:'select', key:'r1', label:'<span data-zh="1. 飛蚊突然爆增 (數十個以上、像下雪)" data-en="1. Sudden shower of new floaters">1. 飛蚊突然爆增（像下雪）</span>',
          options:[{v:'0',label:'否',en:'No'},{v:'1',label:'是',en:'Yes'}] },
        { type:'select', key:'r2', label:'<span data-zh="2. 突然看到閃光 (像閃電/煙火)" data-en="2. New flashes of light">2. 突然看到閃光（像閃電）</span>',
          options:[{v:'0',label:'否',en:'No'},{v:'1',label:'是',en:'Yes'}] },
        { type:'select', key:'r3', label:'<span data-zh="3. 視野有黑影/黑幕從周邊往中間侵入" data-en="3. Curtain / shadow encroaching">3. 視野有黑幕侵入</span>',
          options:[{v:'0',label:'否',en:'No'},{v:'1',label:'是',en:'Yes'}] },
        { type:'select', key:'r4', label:'<span data-zh="4. 中央視力突然下降" data-en="4. Sudden central VA drop">4. 中央視力突然下降</span>',
          options:[{v:'0',label:'否',en:'No'},{v:'1',label:'是',en:'Yes'}] },
        { type:'select', key:'r5', label:'<span data-zh="5. 高度近視 (≤ -6.00 D) 或眼睛外傷史" data-en="5. High myopia / trauma">5. 高度近視或外傷史</span>',
          options:[{v:'0',label:'否',en:'No'},{v:'1',label:'是',en:'Yes'}] },
        { type:'select', key:'r6', label:'<span data-zh="6. 對側眼曾有視網膜裂孔/剝離" data-en="6. Fellow eye RD history">6. 對側眼曾有視網膜剝離</span>',
          options:[{v:'0',label:'否',en:'No'},{v:'1',label:'是',en:'Yes'}] }
      ],
      calc: function (v) {
        var n = ['r1','r2','r3','r4','r5','r6'].reduce(function (s, k) { return s + (parseInt(v[k]) || 0); }, 0);
        var acute = ['r1','r2','r3','r4'].some(function (k) { return v[k] === '1'; });
        var history = v.r5 === '1' || v.r6 === '1';
        var band = acute ? '急性警訊' : history ? '病史風險' : '未勾選急性警訊';
        var bandEn = acute ? 'Acute red flag' : history ? 'History risk' : 'No acute symptoms selected';
        return { score: n + ' / 6', band: band, bandEn: bandEn,
          bg: acute ? '#fee2e2' : '#e3edf6', fg: acute ? '#991b1b' : '#243b56',
          interp: acute ? '已勾選急性警訊，請<strong>當天就醫</strong>做眼科評估，必要時急診。本工具不能排除視網膜裂孔或剝離。' : '請與眼科醫師安排檢查；長期穩定且沒有新警訊的飛蚊可依醫師建議追蹤。若出現突發大量飛蚊、閃光、黑幕或視力下降，請當天就醫；本工具不能排除裂孔或剝離。',
          interpEn: acute ? 'An acute red flag is selected: seek <strong>same-day</strong> ophthalmic assessment, with emergency care when needed. This tool cannot rule out a retinal tear or detachment.' : 'Arrange assessment with your ophthalmologist; long-standing stable floaters without new red flags can be followed according to medical advice. A sudden shower of floaters, flashes, a curtain or reduced vision requires same-day care; this tool cannot exclude a tear or detachment.' };
      },
      disclaimer: '<span data-zh="本工具只協助整理警訊，不能診斷或排除視網膜裂孔／剝離。急性警訊請當天就醫；參考AAO PPP及NEI視網膜剝離衛教。" data-en="This tool organizes red flags and cannot diagnose or exclude a retinal tear/detachment. Acute red flags require same-day care; see AAO PPP and NEI retinal-detachment education.">本工具只協助整理警訊，不能診斷或排除視網膜裂孔／剝離。急性警訊請當天就醫；參考AAO PPP及NEI視網膜剝離衛教。</span>'
    });
  };

  // ---------------------------------------------------------------------
  // Article feedback widget — "Spot an error?" mailto card at end of article
  // Pre-fills subject + body with article title/URL for easier triage.
  // ---------------------------------------------------------------------
  // (Cookie consent banner removed per user request. Consent Mode v2 default
  // remains set in <head> of every HTML — analytics granted, ads denied.
  // For users that need explicit opt-out, /privacy still describes the GA
  // opt-out browser add-on. If GDPR/EU users become a major audience, add
  // a banner back via gtag('consent', 'update', {...}).)

  // Article-context auto-injection — calls the right calculator based on slug
  DN.injectArticleCalculators = function () {
    var slug = DN.currentSlug && DN.currentSlug();
    if (!slug) return;
    if (slug === 'dry-eye-myths')                  { DN.injectOSDI(); DN.injectDEQ5(); }
    else if (slug === 'pediatric-myopia-control')  { DN.injectSphericalEquivalent(); }
    else if (slug === 'floaters-retinal-detachment') { DN.injectFloaterRedFlag(); }
  };

  // One calculator that fails must not stop the next (M-15).
  DN.mountCalculators = function () {
    function run(name, fn) {
      try { fn(); } catch (e) {
        if (window.console && console.warn) console.warn('[hs-init] ' + name + ' failed:', e);
        if (DN.gaEvent) DN.gaEvent('init_error', { phase: name, msg: String((e && e.message) || e).slice(0, 120) });
      }
    }
    var KINDS = { osdi: 'injectOSDI', deq5: 'injectDEQ5', snellen: 'injectSnellenLogMAR', se: 'injectSphericalEquivalent', floater: 'injectFloaterRedFlag' };
    document.querySelectorAll('[data-calc]').forEach(function (el) {
      var name = el.getAttribute('data-calc');
      if (KINDS[name]) run('calculator:' + name, function () { DN[KINDS[name]]('[data-calc="' + name + '"]'); });
    });
    run('injectArticleCalculators', function () { DN.injectArticleCalculators(); });
  };
})();
