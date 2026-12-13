// Owner order 2026-12-13: the whole exam area is for signed-in readers only. middleware.js
// checks the exam session cookie (the one /api/exam/login sets) on every /exam request and
// sends signed-out readers to /exam/login; data files answer 401. The local static server
// used by the browser tests does not run middleware, so the gate is tested here.
import test from 'node:test';
import assert from 'node:assert/strict';

const PASSWORD = 'fixture-exam-password';

async function load() {
  process.env.EXAM_PASSWORD = PASSWORD;
  const session = await import('../../api/_exam_session.js');
  const mw = await import('../../middleware.js');
  return { session, mw, middleware: mw.default };
}

function req(path, cookie) {
  const headers = cookie ? { cookie } : {};
  return new Request(`https://hsiao.chendermatologist.com${path}`, { headers });
}

const signedIn = session => `hs_exam_session=${encodeURIComponent(session.makeExamToken(PASSWORD))}`;

test('every exam page and data file is gated; the login page, its script and the rest of the site are not', async () => {
  const { mw } = await load();
  const gated = ['/exam', '/exam/', '/exam.html', '/exam/bcsc6-2', '/exam/bcsc6-2/', '/exam/bcsc6-2.html',
    '/exam/mock', '/exam/practice', '/exam/concepts', '/exam/search', '/exam/notes-data.json',
    '/exam/nav-search.json', '/EXAM/bcsc6-2', '//exam/bcsc6-2', '/exam%2Fbcsc6-2', '/%65xam/mock',
    '/exam/%E0%A4%A', '/exam/login/../bcsc6-2'];
  for (const path of gated) assert.equal(mw.examGated(path), true, path);
  const open = ['/', '/blog', '/blog/dry-eye-myths', '/exam/login', '/exam/login/', '/exam/login.html',
    '/exam/exam.js', '/examples', '/assets/og/exam/bcsc6-2.png', '/api/exam/login', '/api/exam/data'];
  for (const path of open) assert.equal(mw.examGated(path), false, path);
});

test('signed out: a page goes to the login page with a safe return address; data answers 401', async () => {
  const { middleware } = await load();
  const page = await middleware(req('/exam/bcsc6-2'));
  assert.equal(page.status, 307);
  assert.equal(page.headers.get('location'), '/exam/login?next=%2Fexam%2Fbcsc6-2');
  assert.equal(page.headers.get('cache-control'), 'private, no-store');
  const hub = await middleware(req('/exam'));
  assert.equal(hub.headers.get('location'), '/exam/login?next=%2Fexam');
  const search = await middleware(req('/exam/search?q=PVRL'));
  assert.equal(search.headers.get('location'), '/exam/login?next=%2Fexam%2Fsearch%3Fq%3DPVRL');
  // anything the login page would not return to falls back to the hub
  const odd = await middleware(req('/exam/bcsc6-2.html'));
  assert.equal(odd.headers.get('location'), '/exam/login?next=%2Fexam');
  for (const path of ['/exam/notes-data.json', '/exam/nav-search.json?v=20260749']) {
    const data = await middleware(req(path));
    assert.equal(data.status, 401, path);
    assert.equal(data.headers.get('cache-control'), 'private, no-store');
    assert.equal(await data.text(), 'Sign in at /exam/login.');
  }
});

test('signed in: the request goes through, with the page CSP and no shared caching', async () => {
  const { middleware, session } = await load();
  for (const path of ['/exam/bcsc6-2', '/exam/notes-data.json', '/exam']) {
    const res = await middleware(req(path, `other=1; ${signedIn(session)}; x=2`));
    assert.equal(res.headers.get('x-middleware-next'), '1', path);
    assert.equal(res.headers.get('cache-control'), 'private, no-store', path);
    assert.match(res.headers.get('content-security-policy'), /script-src 'self'/);
  }
  // outside the exam area nothing changes, and the answer is synchronous (the editor test
  // servers read its headers directly)
  assert.ok(!(middleware(req('/blog/dry-eye-myths')) instanceof Promise));
  const home = await middleware(req('/'));
  assert.equal(home.headers.get('x-middleware-next'), '1');
  assert.equal(home.headers.get('cache-control'), null);
  const login = await middleware(req('/exam/login'));
  assert.equal(login.headers.get('x-middleware-next'), '1');
});

test('expired, tampered, foreign and malformed tokens, and a missing password, do not get in', async () => {
  const { mw, session } = await load();
  const now = Date.now();
  const good = session.makeExamToken(PASSWORD, now);
  const cookie = token => `hs_exam_session=${encodeURIComponent(token)}`;
  assert.equal(await mw.examSignedIn(cookie(good), PASSWORD, now), true);
  // expired, or claiming to run longer than a session can
  assert.equal(await mw.examSignedIn(cookie(session.makeExamToken(PASSWORD, now - 31 * 864e5)), PASSWORD, now), false);
  const far = now + 60 * 864e5;
  assert.equal(await mw.examSignedIn(cookie(`${far}.${good.split('.')[1]}`), PASSWORD, now), false);
  // signed with another password (the password was changed)
  assert.equal(await mw.examSignedIn(cookie(session.makeExamToken('another', now)), PASSWORD, now), false);
  // tampered signature or expiry
  const [exp, sig] = good.split('.');
  const flipped = sig.slice(0, -1) + (sig.endsWith('0') ? '1' : '0');
  assert.equal(await mw.examSignedIn(cookie(`${exp}.${flipped}`), PASSWORD, now), false);
  assert.equal(await mw.examSignedIn(cookie(`${Number(exp) - 1}.${sig}`), PASSWORD, now), false);
  for (const junk of ['', 'x', `${exp}`, `${exp}.zz`, `${exp}.${sig}.1`, '%E0%A4%A']) {
    assert.equal(await mw.examSignedIn(`hs_exam_session=${junk}`, PASSWORD, now), false, junk);
  }
  assert.equal(await mw.examSignedIn('', PASSWORD, now), false);
  assert.equal(await mw.examSignedIn('not_hs_exam_session=' + encodeURIComponent(good), PASSWORD, now), false);
  // no password set: nothing verifies, and the middleware turns everyone away
  assert.equal(await mw.examSignedIn(cookie(good), '', now), false);
  assert.equal(await mw.examSignedIn(cookie(good), undefined, now), false);
  delete process.env.EXAM_PASSWORD;
  try {
    const res = await mw.default(req('/exam/bcsc6-2', cookie(good)));
    assert.equal(res.status, 307);
  } finally {
    process.env.EXAM_PASSWORD = PASSWORD;
  }
});

test('the session cookie is sent on links from other sites (SameSite=Lax)', async () => {
  const { session } = await load();
  assert.match(session.examCookie('1.a'), /; SameSite=Lax;/);
  assert.match(session.clearedExamCookie(), /; SameSite=Lax;/);
});
