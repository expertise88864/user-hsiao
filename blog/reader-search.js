// Vocabulary normalization improves discovery; it does not diagnose symptoms.
const terms = [
  ['乾眼', '干眼', '眼睛乾', 'dry eye'],
  ['白內障', '白内障', 'cataract'],
  ['青光眼', 'glaucoma'],
  ['飛蚊', '飞蚊', 'floaters'],
  ['近視', '近视', 'myopia'],
  ['眼軸', '眼轴', 'axial length'],
  ['logmar', 'log mar']
];

function fold(text) {
  return String(text || '').normalize('NFKC').toLowerCase();
}

function normalize(text) {
  let value = fold(text);
  terms.forEach((group, i) => {
    group.forEach(term => { value = value.split(term).join(' term' + i + ' '); });
  });
  return value.replace(/\s+/g, ' ').trim();
}

function rankSearch(index, query) {
  const q = normalize(query);
  if (!q) return index.slice(0, 8);
  const tokens = q.split(' ');
  return index.map((item, position) => {
    const title = normalize(item.title);
    const text = normalize(item.search);
    const relevant = tokens.every(token => text.includes(token) || title.includes(token));
    const score = relevant ? 40 + (title.startsWith(q) ? 120 : title.includes(q) ? 90 : 0) : 0;
    return { item, score, position };
  }).filter(row => row.score > 0)
    .sort((a, b) => b.score - a.score || a.position - b.position)
    .slice(0, 10).map(row => row.item);
}

// ---- a query that found nothing (D-39) ----
// Typing help only. Names come from the site's own topic tags and titles and the
// list above; nothing here says what a symptom means.

// Characters typed for one another by sound or shape: the first of each group is
// the one the site's names use. None of them turns one eye term into another.
const ALIKE = ['斑班般癍', '障幛瘴', '蚊紋文', '症証證癥', '膜模摸瞙', '葡蒲匍', '萄桃陶淘', '腺線', '淚累',
  '翼冀異', '狀壯', '贅墜綴', '炎言', '糖唐醣', '眼演', '軸舳', '青清', '乾幹', '視勢示', '角腳', '飛非', '腫種', '瘤流'];
const alikeOf = {};
ALIKE.forEach(group => Array.from(group).slice(1).forEach(c => { alikeOf[c] = group[0]; }));
const soundsLike = text => Array.from(text).map(c => alikeOf[c] || c).join('');
const CJK = /[\u3400-\u9fff]/;

function names(index) {
  const cjk = new Set();
  const latin = new Set();
  const add = text => fold(text).split(/[^a-z0-9\u3400-\u9fff]+/).forEach(word => {
    if (/^[a-z]{6,}$/.test(word)) latin.add(word);
  });
  terms.forEach(group => group.forEach(term => { if (CJK.test(term)) cjk.add(term); else add(term); }));
  index.forEach(item => {
    const tag = fold(item.tag);
    if (/^[\u3400-\u9fff]{2,}$/.test(tag)) cjk.add(tag);
    add(tag);
    add(item.title);
    add(item.slug);
  });
  return { cjk: Array.from(cjk), latin: Array.from(latin) };
}

const swapped = (a, b) => {
  let i = 0;
  while (i < a.length && a[i] === b[i]) i++;
  return a.length === b.length && a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2);
};
// One character missing or extra.
const offByOne = (a, b) => {
  const [long, short] = a.length > b.length ? [a, b] : [b, a];
  if (long.length - short.length !== 1) return false;
  let i = 0;
  while (i < short.length && long[i] === short[i]) i++;
  return long.slice(i + 1) === short.slice(i);
};
const replaced = (a, b) => {
  let i = 0;
  while (i < a.length && a[i] === b[i]) i++;
  return a.length === b.length && i < a.length && a.slice(i + 1) === b.slice(i + 1);
};
// A prefix changes the meaning (esotropia, exotropia), so the first three letters must
// be right, except for two letters typed in the wrong order.
const latinSlip = (typed, name) => typed[0] === name[0] &&
  (swapped(typed, name) || (typed.slice(0, 3) === name.slice(0, 3) && (offByOne(typed, name) || replaced(typed, name))));

// The query with a mistyped name put right, or ''. Two possible names: none.
function correct(index, query) {
  const known = names(index);
  const q = fold(query).replace(/\s+/g, ' ').trim();
  if (q.length < 2 || q.length > 60) return '';
  if (CJK.test(q)) {
    const said = soundsLike(q);
    let best = '';
    let at = -1;
    known.cjk.forEach(name => {
      const i = said.indexOf(soundsLike(name));
      if (i >= 0 && name.length > best.length) { best = name; at = i; }
    });
    if (best) {
      const fixed = q.slice(0, at) + best + q.slice(at + best.length);
      return fixed === q ? '' : fixed;
    }
    const close = known.cjk.filter(name => name.length > 4 && q.length > 3 && (offByOne(q, name) || swapped(q, name)));
    return close.length === 1 ? close[0] : '';
  }
  let changed = false;
  const words = q.split(' ').map(word => {
    if (!/^[a-z]{5,}$/.test(word) || known.latin.includes(word)) return word;
    const close = known.latin.filter(name => latinSlip(word, name));
    if (close.length !== 1) return word;
    changed = true;
    return close[0];
  });
  return changed ? words.join(' ') : '';
}

// Articles that share enough of a query nothing answers: a third of its neighbouring
// character pairs, or half of its longer words. Words that fit every article do not count.
const COMMON = new Set(['眼睛', '症狀', '治療', '醫師', '檢查', '問題', '可以', '怎麼', '什麼', '為什', '會不', '不會', '需要', '眼科', '一直',
  '手術', '病變', '膜炎', 'surgery', 'disease', 'what', 'with', 'from', 'that', 'this', 'when', 'does', 'have', 'eyes', 'treatment', 'symptoms', 'should', 'about']);
function related(index, query) {
  const q = fold(query);
  const parts = new Set();
  (q.match(/[\u3400-\u9fff]{2,}/g) || []).forEach(run => {
    for (let i = 0; i < run.length - 1; i++) parts.add(run.slice(i, i + 2));
  });
  const pairs = Array.from(parts).filter(part => !COMMON.has(part));
  const words = (q.match(/[a-z]{4,}/g) || []).filter(word => !COMMON.has(word));
  const need = pairs.length * 0.33 + words.length * 0.5;
  if (!need) return [];
  return index.map((item, position) => {
    const text = fold(item.title + ' ' + (item.tag || '') + ' ' + (item.slug || '') + ' ' + (item.heads || []).join(' '));
    const share = pairs.concat(words).filter(part => text.includes(part)).length;
    return { item, share, position };
  }).filter(row => row.share >= need)
    .sort((a, b) => b.share - a.share || a.position - b.position)
    .slice(0, 5).map(row => row.item);
}

// ---- showing why a row matched ----
function escapeHtml(value) {
  return String(value == null ? '' : value).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
// Escaped text with the typed words in <mark>. The raw text is split first, so a
// match never lands inside an entity.
function highlight(text, query) {
  const words = String(query || '').normalize('NFKC').split(/\s+/).filter(Boolean)
    .map(word => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  if (!words.length) return escapeHtml(text);
  return String(text || '').split(new RegExp('(' + words.join('|') + ')', 'gi'))
    .map((piece, i) => i % 2 ? '<mark>' + escapeHtml(piece) + '</mark>' : escapeHtml(piece)).join('');
}
// The line under a title: the part of the summary, or the section, that holds the query.
function reason(item, query, size = 96) {
  const text = String(item.snippet || '');
  const word = fold(query).split(/\s+/).filter(Boolean).find(w => !fold(item.title).includes(w));
  if (!word) return text.slice(0, size);
  const at = text.toLowerCase().indexOf(word);
  if (at >= 0) {
    const from = at + word.length > size ? Math.max(0, at - 24) : 0;
    return (from ? '…' : '') + text.slice(from, from + size);
  }
  const head = (item.heads || []).find(h => fold(h).includes(word));
  return head ? '› ' + head : text.slice(0, size);
}

module.exports = { rankSearch, correct, related, highlight, reason, escapeHtml };
