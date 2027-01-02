import { readFileSync } from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
import metrics from '../../blog/reader-metrics.js';
import search from '../../blog/reader-search.js';
import { selectCwvSamples } from '../../api/_cwv_samples.js';

test('standard CWV reports do not mix legacy algorithms or double-count a metric ID', () => {
  const rows = [
    {v:200,t:110,version:'web-vitals-6',id:'new-page'},
    {v:900,t:109},
    {v:100,t:108,version:'web-vitals-6',id:'new-page'},
    {v:300,t:107,version:'web-vitals-6',id:'other-page'},
    {v:500,t:1,version:'web-vitals-6',id:'expired-page'}
  ];
  assert.deepEqual(selectCwvSamples(rows,100).map(s => s.v),[200,300]);
  assert.deepEqual(selectCwvSamples([{v:90,t:101}],100).map(s => s.v),[90]);
});

test('foreground time accumulates across hidden intervals and starts at zero for prerender', () => {
  let now = 0;
  const clock = metrics.createVisibleClock(() => now, false);
  now = 90000;
  assert.equal(clock.elapsed(), 0);
  clock.setVisible(true);
  now += 12000;
  clock.setVisible(false);
  now += 600000;
  assert.equal(clock.elapsed(), 12000);
  clock.setVisible(true);
  now += 18000;
  assert.equal(clock.elapsed(), 30000);
});

test('reading milestones never count a hidden interval or fire twice', t => {
  let now = 0, id = 0;
  const timers = new Map();
  t.mock.method(globalThis, 'setTimeout', cb => { timers.set(++id, cb); return id; });
  t.mock.method(globalThis, 'clearTimeout', key => timers.delete(key));
  const doc = new EventTarget();
  doc.visibilityState = 'visible';
  const events = [];
  const clock = metrics.observeReadingTime(doc, name => events.push(name), () => now);
  function visibility(state) { doc.visibilityState = state; doc.dispatchEvent(new Event('visibilitychange')); }
  function advance(ms) { now += ms; [...timers.values()].forEach(cb => cb()); }
  advance(10000);
  visibility('hidden');
  advance(600000);
  visibility('visible');
  advance(19000);
  assert.deepEqual(events, []);
  advance(1000);
  assert.deepEqual(events, ['time_30s']);
  advance(90000);
  visibility('hidden');
  advance(600000);
  assert.equal(clock.elapsed(), 120000);
  visibility('visible');
  advance(600000);
  assert.equal(clock.elapsed(), 720000);
  assert.deepEqual(events, ['time_30s', 'time_2min']);
  assert.equal(timers.size, 0);
});

test('search accepts equivalent vocabulary and requires every multiword term', () => {
  const index = [
    {title:'乾眼症迷思', search:'乾眼症 人工淚液',url:'/dry'},
    {title:'近視追蹤', search:'近視 度數 眼軸',url:'/myopia'},
    {title:'視力量表', search:'logMAR 視力 換算',url:'/tools'}
  ];
  assert.equal(search.rankSearch(index, '眼睛乾')[0].url, '/dry');
  assert.equal(search.rankSearch(index, 'dry eye')[0].url, '/dry');
  assert.equal(search.rankSearch(index, '近视 眼轴')[0].url, '/myopia');
  assert.equal(search.rankSearch(index, 'log mar')[0].url, '/tools');
  assert.deepEqual(search.rankSearch(index, '近視 不存在'), []);
});

const catalog = JSON.parse(readFileSync(new URL('../../assets/search-index.json', import.meta.url), 'utf8'))
  .map(x => ({...x, heads: x.h, search: [x.title, x.tag, x.slug, x.snippet, ...x.h].join(' ').toLowerCase()}));
const zhIndex = catalog.filter(x => x.lang !== 'en'), enIndex = catalog.filter(x => x.lang === 'en');

test('a mistyped name is put right from the names the site uses', () => {
  for (const [typed, name] of [['黃班部病變','黃斑部病變'],['白內幛','白內障'],['飛紋症','飛蚊症'],['清光眼','青光眼'],
    ['葡桃膜炎','葡萄膜炎'],['黃斑病變','黃斑部病變'],['冀狀贅肉','翼狀贅肉'],['glacoma','glaucoma'],['galucoma','glaucoma'],['ptergium','pterygium']]) {
    assert.equal(search.correct(zhIndex, typed), name);
    assert.ok(search.rankSearch(zhIndex, name).length, name + ' finds articles');
  }
  assert.equal(search.correct(enIndex, 'glacoma surgery'), 'glaucoma surgery');
});

test('a real eye term is never turned into another one', () => {
  const real = ['遠視','近視','弱視','斜視','老花眼','散光','角膜','結膜炎','鞏膜炎','角膜炎','虹彩炎','視網膜','網膜','脈絡膜','黃斑部','黃斑部裂孔','視神經炎',
    '乾眼','淚管','淚囊炎','眼瞼','瞼板腺','麥粒腫','霰粒腫','圓錐角膜','角膜塑型','視野','眼壓','高眼壓','低眼壓','飛蚊','閃光','糖尿病','甲狀腺','腫瘤','內斜視','外斜視',
    'exotropia','esotropia','hypertropia','hypotropia','hyperopia','entropion','ectropion','retinitis','keratosis','scleritis','blepharitis','amblyopia','astigmatism','presbyopia','iritis'];
  for (const index of [zhIndex, enIndex]) for (const term of real) assert.equal(search.correct(index, term), '', term);
  // ... and neither is any name the site itself uses.
  for (const item of catalog) assert.equal(search.correct(item.lang === 'en' ? enIndex : zhIndex, item.tag), '', item.tag);
});

test('related articles share the words of the query, not a common ending', () => {
  assert.ok(search.related(zhIndex, '近視雷射手術').some(x => x.slug === 'pediatric-myopia-control'));
  for (const q of ['結膜炎', '鞏膜炎', '眼睛紅', '遠視', 'exotropia', '一']) assert.deepEqual(search.related(zhIndex, q), [], q);
});

test('highlights and reasons are escaped text', () => {
  assert.equal(search.highlight('<b>Dry</b> & dry', 'dry'), '&lt;b&gt;<mark>Dry</mark>&lt;/b&gt; &amp; <mark>dry</mark>');
  assert.equal(search.highlight('a & b', 'amp'), 'a &amp; b');
  assert.equal(search.highlight('1.0%', '.'), '1<mark>.</mark>0%');
  const item = {title: 'T', snippet: 'x'.repeat(120) + ' 眼軸 end', heads: ['一、SLT 雷射']};
  assert.match(search.reason(item, '眼軸'), /^….*眼軸/);
  assert.equal(search.reason(item, '雷射'), '› 一、SLT 雷射');
});
