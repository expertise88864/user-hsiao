/* Reading tools for article pages and exam chapters (D-38), loaded on demand by
 * blog-shared.js after the page is usable. Everything here is an enhancement:
 * without this file the article keeps its static contents list, scrolling
 * tables, inline diagram controls and open reference list.
 * Never loaded in editor mode (?admin=1), so it cannot change saved HTML. */
(function () {
  'use strict';
  var DN = window.DN;
  if (!DN || DN._readingReady) return;
  DN._readingReady = true;

  var CSS =
    /* phone bar + sheet */
    '#hs-read-sheet{box-sizing:border-box;width:100%;max-width:100%;max-height:78vh;max-height:78dvh;margin:auto 0 0;padding:0;border:0;border-radius:16px 16px 0 0;background:var(--surface);color:var(--ink);overflow:hidden}' +
    '#hs-read-sheet[open]{display:flex;flex-direction:column}' +
    '#hs-read-sheet::backdrop,#hs-diagram-view::backdrop{background:rgba(15,23,42,.55)}' +
    '.hs-sheet-head{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:10px 12px 10px 20px;border-bottom:1px solid var(--border)}' +
    '.hs-sheet-head h2{margin:0;font-size:17px;line-height:1.5;font-weight:700}' +
    '.hs-sheet-close{font:inherit;font-size:14px;min-height:44px;min-width:60px;padding:8px 12px;border:1px solid var(--border);border-radius:8px;background:transparent;color:inherit;cursor:pointer}' +
    '.hs-sheet-body{overflow-y:auto;overscroll-behavior:contain;padding:6px 20px calc(18px + env(safe-area-inset-bottom))}' +
    '.hs-sheet-body ol{list-style:none;margin:0;padding:0}' +
    '.hs-sheet-body li+li{border-top:1px solid var(--line)}' +
    '.hs-sheet-body li a{display:block;padding:12px 0;min-height:44px;box-sizing:border-box;color:var(--ink);font-size:16px;line-height:1.55;text-decoration:none}' +
    '.hs-sheet-body li a[aria-current]{color:var(--hs-link-ink,var(--blue-deep));font-weight:700}' +
    '.hs-size-row{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;padding:14px 0 6px}' +
    '.hs-size-row button{font:inherit;min-height:56px;border:1px solid var(--border);border-radius:8px;background:transparent;color:var(--ink);cursor:pointer}' +
    '.hs-size-row button[aria-pressed="true"]{background:#3a5a7c;border-color:#3a5a7c;color:#fff;font-weight:700}' +
    '.hs-sheet-close:focus-visible,.hs-sheet-body a:focus-visible,.hs-size-row button:focus-visible,.hs-view-scroll:focus-visible,.hs-fold>summary:focus-visible{outline:2px solid var(--hs-link-ink,#3a5a7c);outline-offset:2px}' +
    '@media (min-width:721px){#hs-read-sheet{display:none!important}}' +
    '@media (max-width:720px){body.hs-read-bar.hs-article-page #hs-font-sizer{display:none!important}body.hs-read-bar.hs-article-page #hs-totop{bottom:calc(var(--hs-nav-h) + 18px)!important}}' +
    /* drawing viewer: drawings are authored on white */
    '#hs-diagram-view{box-sizing:border-box;width:100vw;max-width:100vw;height:100vh;height:100dvh;max-height:none;margin:0;padding:0;border:0;background:#fff;color:#2a2620}' +
    '#hs-diagram-view[open]{display:flex;flex-direction:column}' +
    '#hs-diagram-view .hs-sheet-head{border-color:#dcd5c8}#hs-diagram-view .hs-sheet-head h2{font-size:16px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}' +
    '#hs-diagram-view .hs-sheet-close{flex:none;border-color:#b9b1a3}' +
    '.hs-view-hint{margin:0;padding:8px 20px 0;font-size:13px;line-height:1.6;color:#5e574e}' +
    '.hs-view-scroll{flex:1;min-height:0;display:flex;overflow:auto;padding:12px;box-sizing:border-box}' +
    '.hs-view-scroll svg{display:block;flex:none;margin:auto;max-width:none;cursor:zoom-out}' +
    '.hs-view-scroll.hs-whole svg{cursor:zoom-in}' +
    /* folded sections */
    '.hs-fold{margin:36px 0 0}.hs-fold[open]{margin-bottom:24px}' +
    '.hs-fold>summary{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 16px;position:relative;padding:14px 36px 14px 0;border-top:1px solid var(--ink);border-bottom:1px solid var(--border);list-style:none;cursor:pointer}' +
    '.hs-fold>summary::-webkit-details-marker{display:none}' +
    '.hs-fold>summary::after{content:"";position:absolute;right:8px;top:24px;width:8px;height:8px;border:solid var(--ink-2);border-width:0 2px 2px 0;transform:rotate(45deg)}' +
    '.hs-fold[open]>summary::after{top:28px;transform:rotate(225deg)}' +
    '.prose .hs-fold>summary>h2{margin:0!important;padding:0!important;border:0!important}' +
    '.hs-fold-note{min-width:0;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:14px;line-height:1.6;color:var(--ink-2)}' +
    '@media print{.hs-fold>summary::after,.hs-fold-note{display:none}#hs-read-sheet,#hs-diagram-view{display:none!important}}' +
    /* a row per block on phones */
    '@media screen and (max-width:640px){' +
      '.hs-table-reader:has(.hs-stack)>.hs-table-hint,.hs-table-hint:has(+.hs-table-scroll>.hs-stack){display:none}' +
      '.hs-table-scroll>table.hs-stack{display:block;width:100%!important;min-width:0!important;overflow-x:clip}' +
      '.hs-stack>caption{display:block;text-align:left}' +
      '.hs-stack>thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}' +
      '.hs-stack>tbody{display:block}' +
      '.hs-stack>tbody>tr{display:block;padding:12px 0;border-bottom:1px solid var(--border)}' +
      '.hs-stack>tbody>tr>*{display:block;width:auto!important;padding:3px 0!important;border:0!important;text-align:left!important;overflow-wrap:anywhere}' +
      '.hs-stack>tbody>tr>:first-child{font-weight:700;color:var(--ink);padding-bottom:5px!important}' +
      '.hs-stack>tbody>tr>[data-label]::before{content:attr(data-label);display:block;font-size:.82em;line-height:1.6;color:var(--ink-2);font-weight:700}' +
    '}';

  function isEnglish() { return document.documentElement.lang.indexOf('en') === 0; }
  function words(el, zh, en) {
    el.setAttribute('data-zh', zh);
    el.setAttribute('data-en', en);
    el.textContent = isEnglish() ? en : zh;
    return el;
  }
  function make(tag, className, parent) {
    var el = document.createElement(tag);
    if (className) el.className = className;
    if (tag === 'button') el.type = 'button';
    if (parent) parent.appendChild(el);
    return el;
  }
  function visibleProse() {
    return Array.prototype.find.call(document.querySelectorAll('article .prose, #proseZh, #proseEn'), function (el) {
      return el.getClientRects().length > 0;
    }) || null;
  }

  // A modal <dialog> with a title, a close button and a body; a tap outside closes it.
  function makeDialog(id) {
    var dialog = make('dialog', '', document.body);
    dialog.id = id;
    var head = make('div', 'hs-sheet-head', dialog);
    var title = make('h2', '', head);
    title.id = id + '-title';
    dialog.setAttribute('aria-labelledby', title.id);
    var close = words(make('button', 'hs-sheet-close', head), '關閉', 'Close');
    close.addEventListener('click', function () { dialog.close(); });
    dialog.addEventListener('click', function (event) { if (event.target === dialog) dialog.close(); });
    return { dialog: dialog, title: title };
  }

  // ---------- phone bar: contents, questions, text size ----------
  var ICON = {
    toc: '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>',
    size: '<path d="M3 19 8.5 5 14 19"/><path d="M5 14h7"/><path d="M15 19l3-8 3 8"/><path d="M16 16.5h4"/>',
    questions: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 12l3 3 5-6"/>'
  };

  function addPhoneBar() {
    var nav = document.getElementById('hs-mobile-nav');
    var outline = document.querySelector('nav.ex-toc');
    if (!nav || !window.HTMLDialogElement || !HTMLDialogElement.prototype.showModal) return;
    var sheet = null, body = null;

    function open(zh, en, fill) {
      if (!sheet) {
        sheet = makeDialog('hs-read-sheet');
        body = make('div', 'hs-sheet-body', sheet.dialog);
      }
      if (sheet.dialog.open) return;
      words(sheet.title, zh, en);
      body.textContent = '';
      fill(body);
      sheet.dialog.showModal();
      body.scrollTop = 0;
      var here = body.querySelector('[aria-current]');
      if (here) here.scrollIntoView({ block: 'center' });
    }

    window.matchMedia('(max-width:720px)').addEventListener('change', function () { if (sheet && sheet.dialog.open) sheet.dialog.close(); });

    function entries() {
      if (outline) {
        return Array.prototype.map.call(outline.querySelectorAll('a[href^="#"]'), function (a) {
          return { id: a.getAttribute('href').slice(1), text: a.textContent.trim(), lang: a.lang };
        });
      }
      var prose = visibleProse();
      return prose ? Array.prototype.map.call(prose.querySelectorAll('h2[id]'), function (h2) {
        return { id: h2.id, text: h2.textContent.trim() };
      }) : [];
    }

    function fillContents(into) {
      var list = make('ol', '', into), current = null;
      entries().forEach(function (entry) {
        var link = make('a', '', make('li', '', list));
        link.href = '#' + entry.id;
        link.textContent = entry.text;
        if (entry.lang) link.lang = entry.lang;
        var target = document.getElementById(entry.id);
        if (target && target.getBoundingClientRect().top < 130) current = link;
        // Close first: the browser then follows the link and scrolls the page itself.
        link.addEventListener('click', function () { sheet.dialog.close(); });
      });
      if (current) current.setAttribute('aria-current', 'location');
    }

    function fillSizes(into) {
      var row = make('div', 'hs-size-row', into);
      var saved = DN.fontSize();
      Object.keys(DN.FONT_SIZES).forEach(function (size, i) {
        var button = words(make('button', '', row), ['小', '中', '大', '特大'][i], size);
        button.dataset.size = size;
        button.style.fontSize = DN.FONT_SIZES[size];
        button.setAttribute('aria-pressed', String(size === saved));
        button.addEventListener('click', function () {
          DN.setFontSize(size);
          row.querySelectorAll('button').forEach(function (other) { other.setAttribute('aria-pressed', String(other === button)); });
        });
      });
    }

    function item(tag, icon, zh, en, id) {
      var el = make(tag);
      el.id = id;
      el.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + icon + '</svg>';
      words(make('span', '', el), zh, en);
      return el;
    }

    var added = [];
    if (entries().length > 2) {
      var toc = item('button', ICON.toc, '目錄', 'Contents', 'hs-mn-toc');
      toc.setAttribute('aria-haspopup', 'dialog');
      toc.addEventListener('click', function () { open('目錄', 'Contents', fillContents); });
      added.push(toc);
    }
    if (outline && document.getElementById('qs-h')) {
      var questions = item('a', ICON.questions, '考題', 'Questions', 'hs-mn-questions');
      questions.href = '#qs-h';
      added.push(questions);
    }
    if (!outline && DN.setFontSize) {
      var size = item('button', ICON.size, '字級', 'Text size', 'hs-mn-size');
      size.setAttribute('aria-haspopup', 'dialog');
      size.addEventListener('click', function () { open('字級', 'Text size', fillSizes); });
      added.push(size);
    }
    if (!added.length) return;
    document.body.classList.remove('hs-nav-hidden');
    document.body.classList.add('hs-read-bar');
    // 「關於我」 stays in the header menu; its place goes to the reading buttons.
    var about = nav.querySelector('a[href$="/about"]');
    if (about) about.remove();
    var search = document.getElementById('hs-mn-search');
    added.forEach(function (el) { nav.insertBefore(el, search); });
    if (outline) {
      var first = nav.querySelector('a');
      first.href = '/exam';
      words(first.querySelector('span'), '考試專區', 'Exam');
    }
  }

  // ---------- drawings: words that do not fit ----------
  // Longer English labels ran over the words beside them or out of their box. The lines of one
  // paragraph are set smaller together, until they fit; 0.6 of their size is the limit.
  function fitWords(svg) {
    var frame = svg.viewBox.baseVal, matrix = svg.getScreenCTM && svg.getScreenCTM();
    if (!frame || !frame.width || !matrix || !svg.getBoundingClientRect().width) return;
    var back = matrix.inverse(), items = [], groups = {};
    var all = Array.prototype.slice.call(svg.querySelectorAll('text'));
    function box(node) {
      var b = node.getBoundingClientRect();
      return { x: back.a * b.left + back.e, X: back.a * b.right + back.e, y: back.d * b.top + back.f, Y: back.d * b.bottom + back.f };
    }
    all.forEach(function (node) {
      if (node._hsOwn === undefined) node._hsOwn = node.style.fontSize;
      node.style.fontSize = node._hsOwn;
    });
    all.forEach(function (node) {
      // Turned words (axis titles) are measured differently.
      var own = node.getScreenCTM(), at = box(node), size = parseFloat(getComputedStyle(node).fontSize) || 12;
      if (!own || Math.abs(own.b) > 0.01 || !node.textContent.trim() || at.X - at.x < 1) return;
      var key = [size, node.getAttribute('x'), node.getAttribute('text-anchor'), Math.round(own.e), node.getAttribute('font-weight')].join('|');
      var group = groups[key] = groups[key] || { size: size, scale: 1, nodes: [] };
      group.nodes.push(node);
      items.push({ node: node, at: at, group: group, room: [frame.x, frame.x + frame.width] });
    });
    var rects = Array.prototype.map.call(svg.querySelectorAll('rect'), box);
    items.forEach(function (item) {
      var a = item.at, cx = (a.x + a.X) / 2, high = a.Y - a.y, best = Infinity;
      rects.forEach(function (r) {
        var width = r.X - r.x;
        if (width < 60 || r.Y - r.y < high * 1.3 || cx < r.x || cx > r.X || a.y < r.y - 2 || a.Y > r.Y + 2 || width >= best) return;
        if (a.X - a.x > width * 2.2) return;  // a label over a bar, not words in a box
        best = width;
        item.room = [Math.max(frame.x, r.x + 2), Math.min(frame.x + frame.width, r.X - 2)];
      });
    });
    function crowded() {
      var found = [];
      function add(item) { if (item.group.scale > 0.6 && found.indexOf(item.group) < 0) found.push(item.group); }
      items.forEach(function (a, i) {
        if (a.at.x < a.room[0] - 0.8 || a.at.X > a.room[1] + 0.8) add(a);
        for (var j = i + 1; j < items.length; j++) {
          var b = items[j], high = Math.min(a.at.Y - a.at.y, b.at.Y - b.at.y);
          if (Math.min(a.at.Y, b.at.Y) - Math.max(a.at.y, b.at.y) > high * 0.45 &&
            Math.min(a.at.X, b.at.X) - Math.max(a.at.x, b.at.x) > 0) { add(a); add(b); }
        }
      });
      return found;
    }
    for (var turn = 0, now; turn < 20 && (now = crowded()).length; turn++) {
      now.forEach(function (group) {
        group.scale *= 0.965;
        group.nodes.forEach(function (node) { node.style.setProperty('font-size', Math.round(group.size * group.scale * 100) / 100 + 'px', 'important'); });
      });
      items.forEach(function (item) { if (now.indexOf(item.group) >= 0) item.at = box(item.node); });
    }
  }

  function fitDrawings() {
    var drawings = Array.prototype.filter.call(document.querySelectorAll('article figure svg, article .dn-figure svg'), function (svg) { return svg.querySelector('text'); });
    if (!drawings.length || !window.IntersectionObserver) return;
    var near = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        near.unobserve(entry.target);
        fitWords(entry.target);
        entry.target.setAttribute('data-hs-fitted', document.documentElement.lang);
      });
    }, { rootMargin: '800px' });
    function again() {
      near.disconnect();
      drawings.forEach(function (svg) { near.observe(svg); });
    }
    again();
    // The letters are sized by the window's width, the words by the page's language.
    var width = innerWidth, later = 0;
    window.addEventListener('resize', function () {
      if (innerWidth === width) return;
      width = innerWidth;
      clearTimeout(later);
      later = setTimeout(again, 200);
    });
    new MutationObserver(again).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
  }

  // ---------- drawings: whole screen, tap to enlarge ----------
  var copies = 0;
  function cloneDrawing(svg) {
    var clone = svg.cloneNode(true), ids = Object.create(null), prefix = 'hs-view-' + (++copies) + '-';
    var all = [clone].concat(Array.prototype.slice.call(clone.querySelectorAll('*')));
    all.forEach(function (el) { if (el.id) { ids[el.id] = prefix + el.id; el.id = ids[el.id]; } });
    // The copy keeps its own title, gradients and arrowheads without repeating an id.
    all.forEach(function (el) {
      Array.prototype.slice.call(el.attributes).forEach(function (attr) {
        var value = attr.value;
        if (attr.name === 'aria-labelledby' || attr.name === 'aria-describedby') {
          value = value.replace(/\S+/g, function (id) { return ids[id] || id; });
        } else if (attr.localName === 'href' && value.charAt(0) === '#') {
          value = '#' + (ids[value.slice(1)] || value.slice(1));
        } else if (value.indexOf('url(') >= 0) {
          value = value.replace(/url\(\s*(['"]?)#([^)'"\s]+)\1\s*\)/g, function (match, quote, id) { return ids[id] ? 'url(#' + ids[id] + ')' : match; });
        }
        if (value !== attr.value) el.setAttributeNS(attr.namespaceURI, attr.name, value);
      });
    });
    return clone;
  }

  function addDrawingViewer() {
    var readers = document.querySelectorAll('.hs-diagram-mode');
    if (!readers.length || !window.HTMLDialogElement || !HTMLDialogElement.prototype.showModal) return;
    var view = null, stage = null, ratio = 1, wide = 0;

    function layout(whole) {
      var svg = stage.firstElementChild;
      if (!svg) return;
      var room = { width: stage.clientWidth - 24, height: stage.clientHeight - 24 };
      var fit = Math.min(room.width, room.height * ratio);
      var width = whole ? fit : Math.max(wide, fit * 2);
      svg.style.width = width + 'px';
      svg.style.height = width / ratio + 'px';
      stage.classList.toggle('hs-whole', whole);
    }
    function zoom(event) {
      var svg = stage.firstElementChild;
      if (!svg) return;
      var was = svg.getBoundingClientRect(), frame = stage.getBoundingClientRect();
      var x = ((event ? event.clientX : frame.left + frame.width / 2) - was.left) / was.width;
      var y = ((event ? event.clientY : frame.top + frame.height / 2) - was.top) / was.height;
      var whole = !stage.classList.contains('hs-whole');
      layout(whole);
      if (whole) return;
      stage.scrollLeft = x * svg.clientWidth - frame.width / 2 + 12;
      stage.scrollTop = y * svg.clientHeight - frame.height / 2 + 12;
    }
    function build() {
      view = makeDialog('hs-diagram-view');
      words(make('p', 'hs-view-hint', view.dialog), '點圖可放大或縮小；放大後可拖曳移動。', 'Tap the drawing to enlarge or shrink it; drag to move around.');
      stage = make('div', 'hs-view-scroll', view.dialog);
      stage.tabIndex = 0;
      stage.setAttribute('role', 'region');
      stage.setAttribute('aria-labelledby', view.title.id);
      stage.addEventListener('click', zoom);
      stage.addEventListener('keydown', function (event) {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        event.preventDefault();
        zoom();
      });
      view.dialog.addEventListener('close', function () { stage.textContent = ''; });
      window.addEventListener('resize', function () { if (view.dialog.open) layout(stage.classList.contains('hs-whole')); });
    }

    readers.forEach(function (mode) {
      var region = mode.nextElementSibling, svg = region && region.querySelector('svg'), summary = mode.querySelector('summary');
      var box = svg && svg.viewBox.baseVal;
      if (!summary || !box || !box.width || !box.height) return;
      mode.open = false;
      function show(event) {
        event.preventDefault();
        if (!view) build();
        if (view.dialog.open) return;
        var name = svg.querySelector('title');
        var caption = region.closest('figure') && region.closest('figure').querySelector('figcaption');
        view.title.textContent = (name || caption || summary).textContent.trim();
        ratio = box.width / box.height;
        var copy = cloneDrawing(svg);
        copy.removeAttribute('width');
        copy.removeAttribute('height');
        copy.removeAttribute('style');
        stage.appendChild(copy);
        view.dialog.showModal();
        // The large view shows the smallest words at 13px or more. Measured on the copy:
        // the article's own rules can give the drawing other letter sizes.
        var smallest = Math.min.apply(null, Array.prototype.map.call(copy.querySelectorAll('text, tspan'), function (word) {
          return parseFloat(getComputedStyle(word).fontSize) || 16;
        }).concat(16));
        wide = Math.max(box.width, box.width * 13 / smallest);
        layout(true);
        stage.scrollTop = stage.scrollLeft = 0;
      }
      summary.setAttribute('aria-haspopup', 'dialog');
      summary.addEventListener('click', show);
    });
  }

  // ---------- long articles: references and the advanced part start folded ----------
  function addressed() {
    try { return location.hash.length > 1 ? document.getElementById(decodeURIComponent(location.hash.slice(1))) : null; } catch (e) { return null; }
  }
  function unfold(target) {
    var fold = target && target.closest('details.hs-fold');
    if (fold) fold.open = true;
  }
  function fold(h2) {
    var part = [], next = h2.nextElementSibling;
    while (next && next.tagName !== 'H2') { part.push(next); next = next.nextElementSibling; }
    if (!part.length || h2.closest('details')) return;
    var target = addressed();
    var details = document.createElement('details'), row = make('summary', '', details);
    details.className = 'hs-fold';
    // Someone who is already there (a link into it, the back button) finds it open.
    details.open = (window.scrollY > 0 && h2.getClientRects().length > 0 && h2.getBoundingClientRect().top < window.innerHeight) ||
      !!target && (target === h2 || part.some(function (node) { return node.contains(target); }));
    var note = make('span', 'hs-fold-note');
    if (/^references/.test(h2.id)) {
      var count = part.reduce(function (sum, node) { return sum + (node.matches('ol') ? node.children.length : node.querySelectorAll('ol>li').length); }, 0);
      if (count) words(note, count + ' 篇', count + ' sources');
    } else {
      var topics = [];
      part.forEach(function (node) { topics = topics.concat(node.tagName === 'H3' ? [node] : Array.prototype.slice.call(node.querySelectorAll('h3'))); });
      var name = function (key) { return topics.slice(0, 4).map(function (h3) { return (h3.dataset[key] || h3.textContent).replace(/<[^>]*>/g, '').trim(); }).join('、'); };
      if (topics.length) words(note, name('zh'), name('en').replace(/、/g, '; '));
    }
    h2.parentNode.insertBefore(details, h2);
    row.appendChild(h2);
    if (note.textContent) row.appendChild(note);
    part.forEach(function (node) { details.appendChild(node); });
  }
  function foldSections() {
    var heads = document.querySelectorAll('article .prose > h2[id^="references"], article .prose > h2[id^="advanced"]');
    if (!heads.length) return;
    heads.forEach(fold);
    document.addEventListener('click', function (event) {
      var link = event.target.closest && event.target.closest('a[href^="#"]');
      if (!link) return;
      try { unfold(document.getElementById(decodeURIComponent(link.getAttribute('href').slice(1)))); } catch (e) { /* not an id */ }
    }, true);
    window.addEventListener('hashchange', function () { unfold(addressed()); });
  }

  // ---------- tables of sentences: one block per row on phones ----------
  // Short values stay a table that scrolls sideways.
  function stackTables() {
    var phone = window.matchMedia('(max-width:640px)'), done = false;
    function size(text) {
      var wide = (text.match(/[\u3000-\u30ff\u3400-\u9fff\uff00-\uffef]/g) || []).length;
      return wide + (text.length - wide) / 2;
    }
    function run() {
      if (done || !phone.matches) return;
      done = true;
      document.querySelectorAll('article .hs-table-scroll>table').forEach(function (table) {
        var head = table.tHead && table.tHead.rows.length === 1 && table.tHead.rows[0];
        if (!head || head.cells.length < 3 || table.tFoot || table.querySelector('[colspan],[rowspan]')) return;
        var rows = Array.prototype.concat.apply([], Array.prototype.map.call(table.tBodies, function (body) { return Array.prototype.slice.call(body.rows); }));
        if (!rows.length || rows.some(function (row) { return row.cells.length !== head.cells.length; })) return;
        var total = 0, cells = 0, longest = 0;
        rows.forEach(function (row) {
          for (var i = 1; i < row.cells.length; i++) {
            var one = size(row.cells[i].textContent.trim());
            total += one; cells++; longest = Math.max(longest, one);
          }
        });
        // Room for one line of a column, in characters, on a 390px phone.
        if (total / cells < 48 / head.cells.length && longest < 40) return;
        table.classList.add('hs-stack');
        // display:block drops the table meaning: say it again for screen readers.
        table.setAttribute('role', 'table');
        table.tHead.setAttribute('role', 'rowgroup');
        head.setAttribute('role', 'row');
        Array.prototype.forEach.call(head.cells, function (cell) { cell.setAttribute('role', 'columnheader'); });
        Array.prototype.forEach.call(table.tBodies, function (body) { body.setAttribute('role', 'rowgroup'); });
        rows.forEach(function (row) {
          row.setAttribute('role', 'row');
          Array.prototype.forEach.call(row.cells, function (cell, i) {
            cell.setAttribute('role', i || cell.tagName === 'TD' ? 'cell' : 'rowheader');
          });
        });
      });
      label();
    }
    // Column names follow the page language.
    function label() {
      document.querySelectorAll('table.hs-stack').forEach(function (table) {
        var head = table.tHead.rows[0];
        Array.prototype.forEach.call(table.tBodies, function (body) {
          Array.prototype.forEach.call(body.rows, function (row) {
            for (var i = 1; i < row.cells.length; i++) row.cells[i].setAttribute('data-label', head.cells[i].textContent.trim());
          });
        });
      });
    }
    // A stacked table has nothing to scroll: no tab stop and no "scroll sideways" name meanwhile.
    function wrappers() {
      document.querySelectorAll('.hs-table-scroll').forEach(function (box) {
        if (!box.querySelector(':scope>.hs-stack')) return;
        if (!box._hsScroll) box._hsScroll = ['tabindex', 'role', 'aria-labelledby'].map(function (name) { return [name, box.getAttribute(name)]; });
        box._hsScroll.forEach(function (pair) {
          if (phone.matches || pair[1] === null) box.removeAttribute(pair[0]);
          else box.setAttribute(pair[0], pair[1]);
        });
      });
    }
    run();
    wrappers();
    phone.addEventListener('change', function () { run(); wrappers(); });
    new MutationObserver(label).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
  }

  make('style', '', document.head).textContent = CSS;
  [foldSections, stackTables, fitDrawings, addDrawingViewer, addPhoneBar].forEach(function (step) {
    try { step(); } catch (error) { if (window.console) console.warn('[hs-reading] ' + step.name + ' failed:', error); }
  });
})();
