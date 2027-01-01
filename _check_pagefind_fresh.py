#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""The committed search index must hold exactly the public, indexable pages.

A missing page is absent from site search; an extra one publishes the text of a
noindex or login-only page under /pagefind/. Fix: python _run_pagefind.py
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

from _run_pagefind import ROOT, indexable

MAGIC = b'pagefind_dcd'


def indexed(root: Path = ROOT) -> set[str]:
    """Page paths named by the index fragments ("/blog/x.html" -> "blog/x.html")."""
    found = set()
    for path in (root / 'pagefind' / 'fragment').glob('*.pf_fragment'):
        raw = gzip.decompress(path.read_bytes())
        if not raw.startswith(MAGIC):
            raise ValueError(f'{path.name}: not a Pagefind fragment')
        url = json.loads(raw[len(MAGIC):])['url'].lstrip('/')
        found.add(url + 'index.html' if url == '' or url.endswith('/') else url)
    return found


def main() -> int:
    public, have = set(indexable()), indexed()
    errors = [f'missing from search: {p}' for p in sorted(public - have)]
    errors += [f'must not be indexed: {p}' for p in sorted(have - public)]
    for error in errors:
        print('[ERR] ' + error)
    print('[FAIL] run: python _run_pagefind.py' if errors else f'[OK] search index holds the {len(public)} public pages')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
