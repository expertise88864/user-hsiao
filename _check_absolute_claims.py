#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""List patient pages that promise a cure (D-35, phrase list from ChenDermatologist).

Report only: the owner has not approved the phrase list yet, so it never fails a build.

Only absolute promises are listed. Denying one is fine: a negation just before
the phrase in the same clause (「無法完全治癒」「別期待一勞永逸」), or a question
(「開完刀就一勞永逸嗎？」).
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLAIM_RE = re.compile(r'保證(?:根治|治癒|有效)|100%\s*(?:治癒|有效)|完全治癒|永久痊癒|一次治好|一勞永逸|唯一療法|最有效的療法|治療王者|神藥')
DENIAL_RE = re.compile(r'[不無非沒未別勿][^，。；！？、\n]{0,12}$|難以[^，。；！？\n]{0,8}$')
QUESTION_RE = re.compile(r'^[^，。；！\n]{0,20}[嗎？?]')


def claims(source: str) -> list[str]:
    """Each promise left standing in a page, with the words around it."""
    source = re.sub(r'<(script|style)\b(?![^>]*ld\+json)[\s\S]*?</\1>', ' ', source)
    text = html.unescape(re.sub(r'</?(?:strong|b|em|i|span|a|mark)\b[^>]*>', '', source))
    return [re.sub(r'\s+', ' ', text[max(0, m.start() - 20):m.end() + 20]) for m in CLAIM_RE.finditer(text)
            if not DENIAL_RE.search(text[max(0, m.start() - 16):m.start()]) and not QUESTION_RE.match(text[m.end():m.end() + 22])]


def main() -> int:
    sys.stdout.reconfigure(encoding='utf-8')
    pages = sorted((ROOT / 'blog').glob('*.html')) + [ROOT / n for n in ('index.html', 'tools.html', 'notes.html', 'about.html')]
    found = [(p.relative_to(ROOT).as_posix(), c) for p in pages for c in claims(p.read_text(encoding='utf-8'))]
    for page, context in found:
        print(f'[WARN] {page}: promises a cure: …{context}…')
    if not found:
        print(f'[OK] no absolute cure claims in {len(pages)} pages')
    return 0


if __name__ == '__main__':
    sys.exit(main())
