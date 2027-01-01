/* /reset-sw — unregister this site's service worker and delete its caches.
 * Ported from ChenDermatologist. Only the site's own worker (/sw.js at the
 * origin scope) and its own caches (hs-vNN, hs-runtime-vNN) are touched.
 * LocalStorage, SessionStorage and IndexedDB are deliberately left alone:
 * they hold editor drafts, the offline send queue and reading settings,
 * not stale website responses.
 */
(function () {
  'use strict';
  var path = location.pathname.replace(/\.html$/, '');
  if (path !== '/reset-sw' && path !== '/en/reset-sw') return;
  var start = document.getElementById('resetStart');
  if (!start || start.dataset.hsResetBound === 'true') return;
  start.dataset.hsResetBound = 'true';
  var english = document.documentElement.lang === 'en';
  var text = english ? {
    running: 'Resetting…', waiting: 'Waiting', retry: 'Retry cache reset', finished: 'Reset complete',
    workers: function (n) { return '✓ Unregistered ' + n + ' site service worker(s).'; },
    noWorkers: 'This browser does not support service workers.',
    workerError: '✗ Service worker reset failed. Try again.',
    caches: function (n) { return '✓ Deleted ' + n + ' site cache(s).'; },
    noCaches: 'This browser does not support Cache Storage.',
    cacheError: '✗ Cache reset failed. Try again.',
    kept: '✓ Editor drafts, the offline queue and reading settings are preserved.',
    done: '✓ Reset complete. Open the home page. Save edits before reloading any other open tab.',
    failed: 'Some steps failed. Your drafts are preserved. Retry the reset.'
  } : {
    running: '清除中…', waiting: '等待中', retry: '重新清除網站快取', finished: '已清除快取',
    workers: function (n) { return '✓ 已取消註冊 ' + n + ' 個本站 Service Worker。'; },
    noWorkers: '此瀏覽器不支援 Service Worker，無須清除。',
    workerError: '✗ Service Worker 清除失敗，請重試。',
    caches: function (n) { return '✓ 已刪除 ' + n + ' 個本站快取。'; },
    noCaches: '此瀏覽器不支援 Cache Storage，無須清除。',
    cacheError: '✗ 快取清除失敗，請重試。',
    kept: '✓ 保留編輯草稿、離線待送資料與閱讀設定。',
    done: '✓ 清除完成，請回到首頁。其他開啟中的分頁若要重新載入，請先儲存編輯。',
    failed: '部分步驟失敗，草稿仍保留。請重新清除快取。'
  };
  var log = document.getElementById('log');
  function note(message) { log.textContent += message + '\n'; }
  function setResult(id, className, message) {
    var target = document.getElementById(id);
    target.textContent = '';
    var span = document.createElement('span');
    span.className = className;
    span.textContent = message;
    target.appendChild(span);
  }
  function isSiteWorker(registration) {
    if (registration.scope !== location.origin + '/') return false;
    return [registration.active, registration.waiting, registration.installing].some(function (worker) {
      if (!worker) return false;
      var url = new URL(worker.scriptURL);
      return url.origin === location.origin && url.pathname === '/sw.js';
    });
  }
  var running = false;
  var completed = false;
  start.addEventListener('click', async function () {
    if (running || completed) return;
    running = true;
    start.disabled = true;
    start.textContent = text.running;
    log.textContent = '';
    setResult('r1', 'pending', text.running);
    setResult('r2', 'pending', text.waiting);
    setResult('r3', 'ok', text.kept);
    setResult('r4', 'pending', text.running);
    var failed = false;
    try {
      if ('serviceWorker' in navigator) {
        var registrations = (await navigator.serviceWorker.getRegistrations()).filter(isSiteWorker);
        var workers = 0;
        for (var i = 0; i < registrations.length; i++) {
          if (!await registrations[i].unregister()) throw new Error('Service worker was not unregistered');
          workers++;
        }
        setResult('r1', 'ok', text.workers(workers));
        note(text.workers(workers));
      } else {
        setResult('r1', 'ok', text.noWorkers);
      }
    } catch (error) {
      failed = true;
      setResult('r1', 'err', text.workerError);
      note(text.workerError);
    }
    try {
      if ('caches' in window) {
        var names = (await caches.keys()).filter(function (name) { return /^hs-(?:v\d+|runtime-v\d+)$/.test(name); });
        var deleted = 0;
        for (var j = 0; j < names.length; j++) {
          if (!await caches.delete(names[j])) throw new Error('Site cache was not deleted');
          deleted++;
        }
        setResult('r2', 'ok', text.caches(deleted));
        note(text.caches(deleted));
      } else {
        setResult('r2', 'ok', text.noCaches);
      }
    } catch (error) {
      failed = true;
      setResult('r2', 'err', text.cacheError);
      note(text.cacheError);
    }
    setResult('r4', failed ? 'err' : 'ok', failed ? text.failed : text.done);
    note(failed ? text.failed : text.done);
    completed = !failed;
    running = false;
    start.disabled = completed;
    start.textContent = failed ? text.retry : text.finished;
  });
})();
