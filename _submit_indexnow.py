#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tell IndexNow engines (Bing, Yandex, Naver) which pages really changed (D-35).

Until 2027-01-01 every push to main sent all published URLs, changed or not,
after a fixed 75 second wait. Now a page is sent only when what a reader sees
(title, description, <main>) differs between the two commits, and only once
production serves the new file.

    python _submit_indexnow.py --before OLD_SHA            # CI, after a push
    python _submit_indexnow.py --before OLD_SHA --dry-run  # print, send nothing
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from _run_pagefind import NOINDEX_RE, indexable

ROOT = Path(__file__).resolve().parent
HOST = 'hsiao.chendermatologist.com'
KEY = 'bfc071112dd2988a75988a1249d0ce44'      # public: matches /<key>.txt at the root
AGENT = {'User-Agent': 'HsiaoEye-IndexNow/1.0'}


def route(path: str) -> str:
    """blog/index.html -> /blog, en/about.html -> /en/about, index.html -> /"""
    clean = re.sub(r'(^|/)index$', '', path.removesuffix('.html'))
    return '/' + clean


def reader_text(html: str) -> str:
    """What a visitor or a search engine reads; cache versions and page chrome left out.

    noindex counts: a held-back page that is opened with the same words is new to search engines,
    and production is not ready while it still answers with noindex."""
    parts = re.findall(r'<title>[\s\S]*?</title>|<meta\s+name="description"[^>]*>|<main\b[\s\S]*</main>', html)
    hidden = 'noindex ' if NOINDEX_RE.search(html) else ''
    return hidden + re.sub(r'\s+', ' ', re.sub(r'\?v=\d+', '', ' '.join(parts)))


def previous(sha: str, path: str) -> str | None:
    shown = subprocess.run(['git', 'show', f'{sha}:{path}'], cwd=ROOT, capture_output=True)
    return shown.stdout.decode('utf-8') if shown.returncode == 0 else None


def changed_pages(before: str) -> list[str]:
    subprocess.run(['git', 'cat-file', '-e', before + '^{commit}'], cwd=ROOT, check=True)
    out = []
    for path in indexable(ROOT):
        old = previous(before, path)
        if old is None or reader_text(old) != reader_text((ROOT / path).read_text(encoding='utf-8')):
            out.append(path)
    return out


def live(path: str) -> bool:
    try:
        with urllib.request.urlopen(urllib.request.Request(f'https://{HOST}{route(path)}', headers=AGENT), timeout=30) as r:
            return reader_text(r.read().decode('utf-8')) == reader_text((ROOT / path).read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError):
        return False


def wait_until_live(pages: list[str], seconds: int) -> list[str]:
    """The pages production already serves in their new form, after at most `seconds`."""
    waiting, done, deadline = list(pages), [], time.monotonic() + seconds
    while waiting:
        # One request per round until the first page is new (D-31: few requests), then the rest.
        probe = waiting if done else waiting[:1]
        ready = [p for p in probe if live(p)]
        done += ready
        waiting = [p for p in waiting if p not in ready]
        if waiting and not ready:
            if time.monotonic() >= deadline:
                break
            time.sleep(30)
    return done


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--before', required=True)
    parser.add_argument('--wait', type=int, default=2400)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if not re.fullmatch(r'[0-9a-f]{40}', args.before):
        parser.error('--before must be a full commit SHA')
    pages = changed_pages(args.before)
    print(f'{len(pages)} changed page(s): ' + ' '.join(route(p) for p in pages))
    if args.dry_run or not pages:
        return 0
    ready = wait_until_live(pages, args.wait)
    for path in sorted(set(pages) - set(ready)):
        print(f'::warning::not live yet, not sent: {route(path)}')
    if not ready:
        return 1
    body = json.dumps({'host': HOST, 'key': KEY, 'keyLocation': f'https://{HOST}/{KEY}.txt',
                       'urlList': [f'https://{HOST}{route(p)}' for p in ready]}).encode('utf-8')
    request = urllib.request.Request('https://api.indexnow.org/IndexNow', data=body,
                                     headers={**AGENT, 'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(request, timeout=30) as reply:
        print(f'IndexNow HTTP {reply.status}: {len(ready)} URL(s) sent')
    return 0


if __name__ == '__main__':
    sys.exit(main())
