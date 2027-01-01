#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Rebuild /pagefind/, the full-text index behind the site search (D-35).

The index is committed, so a new article is missing from search until this runs
again: from 2026-05-16 to 2027-01-01 nobody did, and 7 articles were missing.
_check_pagefind_fresh.py now fails when the indexed pages differ from the
public ones. Run it after adding, removing or publishing a page:

    python _run_pagefind.py        # needs Node; fetches the pinned pagefind once

Pagefind knows nothing about robots rules, so the page list is built here.
Login-only exam pages and every other noindex page must never be indexed: the
files under /pagefind/ are public and hold each page's whole text.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION = '1.5.2'
FOLDERS = ('.', 'blog', 'en', 'en/blog')
NOINDEX_RE = re.compile(r'<meta\b(?=[^>]*\bname=["\']robots["\'])(?=[^>]*\bcontent=["\'][^"\']*noindex)[^>]*>', re.I)
SKIP = {'404.html', 'offline.html', 'admin.html', 'reset-sw.html'}


def indexable(root: Path = ROOT) -> list[str]:
    """Root-relative paths of the public, indexable pages."""
    return [path.relative_to(root).as_posix()
            for folder in FOLDERS for path in sorted((root / folder).glob('*.html'))
            if path.name not in SKIP and not NOINDEX_RE.search(path.read_text(encoding='utf-8'))]


def main() -> int:
    pages = indexable()
    npx = shutil.which('npx')
    if not pages or not npx:
        print('[pagefind] no indexable pages' if npx else '[pagefind] npx not found; install Node')
        return 1
    fresh = ROOT / 'pagefind.new'
    shutil.rmtree(fresh, ignore_errors=True)
    env = dict(os.environ, PAGEFIND_GLOB='{' + ','.join(pages) + '}')
    result = subprocess.run([npx, '--yes', f'pagefind@{VERSION}', '--site', str(ROOT), '--output-path', str(fresh),
                             '--root-selector', 'main'], cwd=ROOT, env=env, text=True, encoding='utf-8',
                            errors='replace', capture_output=True, timeout=300)
    if result.returncode or not (fresh / 'pagefind-entry.json').is_file():
        print((result.stdout + result.stderr)[-3000:])
        shutil.rmtree(fresh, ignore_errors=True)
        return 1
    # Replace only after a successful build: a failed run keeps the old index.
    shutil.rmtree(ROOT / 'pagefind', ignore_errors=True)
    fresh.rename(ROOT / 'pagefind')
    print(f'[pagefind] indexed {len(pages)} pages')
    return 0


if __name__ == '__main__':
    sys.exit(main())
