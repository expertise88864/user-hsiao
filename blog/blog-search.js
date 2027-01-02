/* Search dialog engine (D-39), loaded by DN.initCmdK in blog-shared.js when the
 * dialog first opens, and by the home and article-list filters when a query finds
 * nothing. The dialog itself (input, keys, focus) stays in blog-shared.js.
 * Order of answers: title and heading matches, exam notes (signed-in readers only),
 * then the full text. A mistyped name is put right only when all of them are empty,
 * and the reader is told what was searched instead. */
(function () {
  'use strict';
  var DN = window.DN;
  if (!DN || DN.createSearch) return;
  var match = require('./reader-search.js');
  function cmdkEscape(value) { return match.escapeHtml(value); }

  // The home and article-list filters: the query with a mistyped name put right, or ''.
  DN.correctQuery = function (q) {
    return match.correct((DN.ARTICLES || []).filter(function (a) { return !DN.isStub(a.slug); }).reduce(function (all, a) {
      return all.concat([{ title: a.title, tag: a.tag, slug: a.slug }, { title: a.title_en, tag: a.tag_en, slug: a.slug }]);
    }, []), q);
  };

  DN.createSearch = function (S) {
    var overlay = S.overlay, input = S.input, results = S.results;
    var epoch = 0;      // a newer query, or a closed dialog, makes older answers void
    var painted = null; // the query on screen

    function cmdkLang() {
      return ((DN.detectLang && DN.detectLang()) || (location.pathname.indexOf('/en/') === 0 ? 'en' : 'zh')) === 'en' ? 'en' : 'zh';
    }
    function cmdkStaticPages() {
      var en = cmdkLang() === 'en';
      var p = en ? '/en' : '';
      return en ? [
        { title: 'Eye Tools', meta: 'Tools · Dry-eye symptoms / DEQ-5 / SE', url: p + '/tools', search: 'tools calculator osdi deq snellen logmar spherical equivalent floaters' },
        { title: 'Topic Map', meta: 'Topics', url: p + '/blog/topics', search: 'topics topic map glaucoma cataract myopia dry eye floaters' },
        { title: 'About the Author', meta: 'About', url: p + '/about', search: 'about author Min-Chien Hsiao ophthalmology' },
        { title: 'Article Index', meta: 'Articles', url: p + '/blog/', search: 'blog articles index education ophthalmology' },
        { title: 'Privacy Policy', meta: 'Privacy', url: p + '/privacy', search: 'privacy policy' }
      ] : [
        { title: '眼科衛教工具', meta: 'Tools · 症狀檢視與計算', url: '/tools', search: 'tools 量表 計算 osdi deq snellen logmar se 球面 飛蚊' },
        { title: '主題地圖', meta: 'Topic Map', url: '/blog/topics', search: 'topics 主題 地圖 青光眼 白內障 近視 乾眼 飛蚊' },
        { title: '關於作者', meta: 'About', url: '/about', search: 'about 作者 蕭閔謙 眼科' },
        { title: '衛教文章索引', meta: 'Articles', url: '/blog/', search: 'blog articles 文章 索引 衛教' },
        { title: '眼科專科醫師考試重點及考題', meta: 'Exam · 專科考試筆記', url: '/exam', search: 'exam bcsc 專科 考試 考題 重點 筆記 讀書' },
        { title: '隱私權政策', meta: 'Privacy', url: '/privacy', search: 'privacy 隱私' }
      ];
    }
    function indexRowsFromGenerated(rows) {
      var want = cmdkLang() === 'en' ? 'en' : 'zh-Hant-TW';
      return (rows || []).filter(function (item) {
        return item && item.lang === want && item.url && item.title;
      }).map(function (item) {
        var headings = Array.isArray(item.h) ? item.h.join(' ') : '';
        return {
          title: item.title || item.slug,
          meta: ((item.tag || '') + (item.updated || item.date ? ' · ' + (item.updated || item.date) : '')).replace(/^ · /, ''),
          snippet: item.snippet || '',
          url: item.url,
          slug: item.slug,
          tag: item.tag || '',
          heads: Array.isArray(item.h) ? item.h.map(String) : [],
          search: [
            item.title, item.tag, item.slug, item.snippet, headings
          ].join(' ').toLowerCase()
        };
      }).concat(cmdkStaticPages());
    }
    function buildIndex() {
      var en = cmdkLang() === 'en';
      var _searchUrlPrefix = en ? '/en' : '';
      var idx = [];
      (DN.ARTICLES || []).forEach(function (a) {
        if (DN.isStub && DN.isStub(a.slug)) return;
        idx.push({
          title: (en && a.title_en ? a.title_en : a.title) || a.slug,
          meta: ((en ? (a.tag_en || a.tag) : (a.tag || a.tag_en)) || '') + ' · ' + (a.updated || a.date || ''),
          slug: a.slug,
          tag: (en ? a.tag_en : a.tag) || '',
          heads: [],
          url: en && DN.hasEnglishMirror && !DN.hasEnglishMirror(a.slug) ? '/blog/' + a.slug : _searchUrlPrefix + '/blog/' + a.slug,
          search: ((a.title || '') + ' ' + (a.title_en || '') + ' ' + (a.tag || '') + ' ' + (a.tag_en || '') + ' ' + a.slug).toLowerCase()
        });
      });
      return idx.concat(cmdkStaticPages());
    }
    var INDEX = null;
    var generatedShown = false;   // the dialog has been painted from the generated index
    var _cmdkIndexPromise = null;
    function loadGeneratedSearchIndex() {
      if (_cmdkIndexPromise) return _cmdkIndexPromise;
      _cmdkIndexPromise = fetch('/assets/search-index.json')
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (rows) {
          if (!Array.isArray(rows)) return false;
          INDEX = indexRowsFromGenerated(rows);
          return true;
        })
        .catch(function () { return false; });
      return _cmdkIndexPromise;
    }

    // Exam notes (2026-11-03, ported from the dermatology site): /exam/nav-search.json,
    // generated by _gen_exam.py, lists the chapters with notes and their section headings.
    // Matches are listed after the article results, never instead of them. Since
    // 2026-12-13 the exam area is for signed-in readers only: the index comes with the
    // session cookie, and a signed-out reader (401) gets no exam matches and no retries.
    var EXAM = null;
    var _cmdkExamPromise = null;
    var _cmdkExamDenied = false;
    // Exam rows show only once the server has confirmed the session for the current opening
    // of the search (the reader may have logged out in another tab since the index was
    // fetched, or while it was being fetched); an answer that belongs to an earlier opening
    // does not count.
    var _cmdkExamOk = false;
    var _cmdkOpening = 0;
    var MAX_EXAM = 5;
    function examNorm(text) {
      var s = String(text || '');
      if (s.normalize) s = s.normalize('NFKC');
      return s.toLowerCase().replace(/[\-‐-―_\/]/g, ' ').replace(/\s+/g, ' ').trim();
    }
    function examHas(text, word) {
      // A short Latin query (RP, VKH) matches whole words only, as in the exam hub search.
      if (/^[a-z0-9]{1,6}$/.test(word)) return new RegExp('(^|[^a-z0-9])' + word + 's?(?![a-z0-9])').test(text);
      return text.indexOf(word) >= 0;
    }
    function loadExamIndex() {
      if (cmdkLang() === 'en' || _cmdkExamDenied) return Promise.resolve(false);
      if (_cmdkExamPromise) return _cmdkExamPromise;
      var script = document.querySelector('script[src^="/blog/blog-shared"]');
      var v = script ? (script.getAttribute('src').split('?v=')[1] || '') : '';
      _cmdkExamPromise = fetch('/exam/nav-search.json' + (v ? '?v=' + encodeURIComponent(v) : ''), { credentials: 'same-origin' })
        .then(function (r) {
          if (r.status === 401) _cmdkExamDenied = true;
          return r.ok ? r.json() : null;
        })
        .then(function (rows) {
          if (!Array.isArray(rows)) throw new Error('exam index');
          EXAM = [];
          rows.forEach(function (row) {
            if (!Array.isArray(row) || !/^\d+-\d+$/.test(String(row[0]))) return;
            var label = String(row[1] || '');
            var title = String(row[2] || '');
            var names = Array.isArray(row[4]) ? row[4].map(String) : [];
            EXAM.push({
              url: '/exam/bcsc' + row[0], label: label, title: title,
              norm: examNorm(label + ' ' + title + ' ' + names.join(' ')),
              exact: [title].concat(names).map(examNorm),
              heads: (Array.isArray(row[3]) ? row[3] : []).filter(function (h) {
                return Array.isArray(h) && /^[A-Za-z0-9_-]+$/.test(String(h[0]));
              }).map(function (h) { return { id: String(h[0]), text: String(h[1] || ''), norm: examNorm(h[1]) }; })
            });
          });
          return true;
        })
        .catch(function () { _cmdkExamPromise = null; return false; });
      return _cmdkExamPromise;
    }
    function recheckExam(opening) {
      return fetch('/api/exam/data?check=1', { credentials: 'same-origin', cache: 'no-store' })
        .then(function (r) {
          if (opening !== _cmdkOpening) return false;
          if (r.status === 204) { _cmdkExamOk = true; return true; }
          EXAM = null;
          _cmdkExamPromise = null;
          _cmdkExamDenied = true;
          return false;
        })
        .catch(function () { return false; });
    }
    function examMatches(q) {
      q = examNorm(q);
      if (!EXAM || !_cmdkExamOk || !q) return [];
      var words = q.split(' ');
      var hits = [];
      EXAM.forEach(function (ch) {
        var heads = ch.heads.filter(function (h) { return words.every(function (w) { return examHas(h.norm, w); }); });
        var inTitle = words.every(function (w) { return examHas(ch.norm, w); });
        if (!inTitle && !heads.length) return;
        var exact = ch.exact.indexOf(q) >= 0;
        hits.push({ ch: ch, heads: heads, score: exact ? 99 : inTitle ? 95 : 70 + Math.min(heads.length, 9) });
      });
      hits.sort(function (a, b) { return b.score - a.score; });
      var rows = [];
      hits.slice(0, MAX_EXAM).forEach(function (hit) {
        rows.push({ title: hit.ch.label + ' ' + hit.ch.title, meta: '專科考試筆記', url: hit.ch.url });
        hit.heads.slice(0, 2).forEach(function (h) {
          rows.push({ sub: true, title: '› ' + h.text, meta: hit.ch.label, url: hit.ch.url + '#' + h.id });
        });
      });
      return rows;
    }

    // ---------- painting ----------
    function say(text) { S.status.textContent = text; }
    function t(zh, en) { return cmdkLang() === 'en' ? en : zh; }
    function addNote(text) {
      var box = document.createElement('div');
      box.className = 'hs-cmdk-note';
      box.textContent = text;
      results.appendChild(box);
    }
    function addGroup(text) {
      var box = document.createElement('div');
      box.className = 'hs-cmdk-group';
      box.textContent = text;
      results.appendChild(box);
    }
    // `line` is HTML that is already escaped.
    function addRow(url, title, meta, line, words, sub) {
      var a = document.createElement('a');
      a.className = 'row' + (sub ? ' sub' : '');
      a.href = url;
      a.innerHTML = '<span class="t">' + match.highlight(title, words) + '</span>' +
        (meta ? '<span class="m">' + cmdkEscape(meta) + '</span>' : '') + (line ? '<span class="s">' + line + '</span>' : '');
      results.appendChild(a);
    }
    function addArticles(rows, words) {
      rows.forEach(function (m) {
        addRow(m.url, m.title, m.meta, match.highlight(match.reason(m, words), words), words);
      });
    }
    function addExam(rows, words) {
      if (!rows.length) return;
      addGroup('專科考試筆記');
      rows.forEach(function (m) { addRow(m.url, m.title, m.meta, '', words, m.sub); });
    }
    // Repainting the same query keeps the row picked with the arrow keys.
    function finish(q, keep) {
      var rows = S.rows();
      var row = (keep && rows.find(function (r) { return r.getAttribute('href') === keep; })) || rows[0];
      if (row) row.classList.add('active');
      painted = q;
    }
    function empty() {
      var prefix = t('', '/en');
      results.innerHTML = '<div id="hs-cmdk-empty">' + t('找不到符合的文章。可試試較短的疾病名稱，或瀏覽：', 'No matching articles. Try a shorter topic, or browse:') +
        '<p><a href="' + prefix + '/blog/topics">' + t('主題地圖', 'Topic map') + '</a> · <a href="' + prefix + '/tools">' + t('工具與量表', 'Tools and scales') + '</a></p></div>';
    }
    function count(n) {
      say(n ? t('找到 ' + n + ' 筆結果', n + (n === 1 ? ' result' : ' results')) : t('找不到符合的文章', 'No matching articles'));
    }

    function render() {
      var q = input.value.trim();
      var mine = ++epoch;
      var active = results.querySelector('a.row.active');
      var keep = q && q === painted && active ? active.getAttribute('href') : '';
      var rows = match.rankSearch(INDEX, q);
      var exam = examMatches(q);
      results.textContent = '';
      addArticles(rows, q);
      addExam(exam, q);
      finish(q, keep);
      if (!q) { say(''); return; }
      var answered = rows.length + exam.length > 0;
      if (!answered) addNote(t('搜尋全文中…', 'Searching the full text…'));
      // `hits`: the full text's answer, null when it cannot be read, undefined when it is slow.
      function settle(hits) {
        if (mine !== epoch) return;
        if (!answered) results.textContent = '';
        if (hits && hits.length) {
          addGroup(t('文章內文', 'In the articles'));
          hits.forEach(function (h) { addRow(h.url, h.title, '', h.line, q); });
        } else if (!answered) {
          instead(q);
        }
        if (hits === null) addNote(t('⚠ 全文搜尋暫時無法使用，標題搜尋仍可用', 'Full-text search is not available right now; titles are still searched.'));
        if (!answered) finish(q, '');
        count(S.rows().length);
      }
      // A slow connection: show the nearest names now, and the full text when it arrives
      // unless the reader has already moved into the results.
      var slow = answered ? 0 : setTimeout(settle, 2500);
      fullText(q, rows.map(function (m) { return m.url; })).then(function (hits) {
        clearTimeout(slow);
        if (answered || !results.contains(document.activeElement)) settle(hits);   // appended, or repainted
      });
    }
    // Nothing holds the query: the same search with the name put right, else the nearest articles.
    function instead(q) {
      var fixed = match.correct(INDEX, q);
      var rows = fixed ? match.rankSearch(INDEX, fixed) : [];
      if (rows.length) {
        addNote(t('找不到「' + q + '」，以下是「' + fixed + '」的結果：', 'Nothing found for “' + q + '”. Showing results for “' + fixed + '”:'));
        addArticles(rows, fixed);
        return;
      }
      rows = match.related(INDEX, q);
      if (!rows.length) { empty(); return; }
      addNote(t('沒有完全符合「' + q + '」的文章，你可能想找：', 'No exact match for “' + q + '”. You may be looking for:'));
      addArticles(rows, q);
    }

    // ---------- full text (Pagefind) ----------
    var pagefind = null;
    function loadPagefind() {
      if (!pagefind) pagefind = import('/pagefind/pagefind.js').then(function (pf) {
        // One index per language: without this, searching on /en/ returned Chinese pages.
        var lang = { language: cmdkLang() === 'en' ? 'en' : 'zh-hant-tw' };
        return Promise.resolve(pf.options ? pf.options(lang) : null).catch(function () {}).then(function () { return pf; });
      }, function () { pagefind = null; return null; });
      return pagefind;
    }
    // Hits that really hold the query, or null when the index cannot be read. Pagefind matches
    // Chinese character by character, and an unknown Latin word by its nearest shorter one.
    function fullText(q, shown) {
      if (q.length < 2) return Promise.resolve([]);
      return loadPagefind().then(function (pf) {
        if (!pf) return null;
        return pf.search(q).then(function (found) {
          return Promise.all(((found && found.results) || []).slice(0, 8).map(function (r) { return r.data(); }));
        }).then(function (datas) {
          var en = cmdkLang() === 'en';
          return datas.map(function (d) {
            var url = new URL(String((d && d.url) || '/'), location.href);
            var path = url.pathname.replace(/(?:\/index)?\.html$/, '').replace(/(.)\/$/, '$1') || '/';
            return { path: path, url: path, title: (d && d.meta && d.meta.title) || path, line: excerpt(d && d.excerpt, q) };
          }).filter(function (h) {
            var slug = (h.path.match(/\/blog\/([^/]+)$/) || [])[1];
            return h.line && shown.indexOf(h.path) < 0 && !(slug && DN.isStub(slug)) && !/^\/exam(?:\/|$)/.test(h.path) &&
              /^\/en(?:\/|$)/.test(h.path) === en;
          }).slice(0, 5);
        });
      }).catch(function () { return null; });
    }
    // The excerpt with every typed word marked, or '' when it does not hold them all.
    function excerpt(html, q) {
      var text = String(html || '').replace(/<[^>]*>|\u200b/g, '')
        .replace(/&(lt|gt|quot|#39|amp);/g, function (m, name) { return { lt: '<', gt: '>', quot: '"', '#39': "'", amp: '&' }[name]; });
      var low = text.toLowerCase();
      var words = q.toLowerCase().split(/\s+/);
      if (!words.every(function (w) { return low.indexOf(w) >= 0; })) return '';
      var at = low.indexOf(words[0]);
      var from = at > 60 ? at - 24 : 0;
      return match.highlight((from ? '…' : '') + text.slice(from, from + 110), q);
    }

    return {
      search: render,
      opened: function () {
        if (!INDEX) INDEX = buildIndex();
        loadGeneratedSearchIndex().then(function (changed) {
          if (changed && !generatedShown && overlay.classList.contains('open')) { generatedShown = true; render(); }
        });
        var opening = ++_cmdkOpening;
        _cmdkExamOk = false;
        if (cmdkLang() !== 'en' && !_cmdkExamDenied) {
          Promise.all([loadExamIndex(), recheckExam(opening)]).then(function (done) {
            if (done[0] !== false && done[1] && opening === _cmdkOpening && EXAM
                && overlay.classList.contains('open') && input.value.trim()) render();
          });
        }
        render();
      },
      closed: function () {
        epoch += 1;
        _cmdkOpening += 1;   // answers still on their way belong to a closed search
        _cmdkExamOk = false;
      }
    };
  };
})();
