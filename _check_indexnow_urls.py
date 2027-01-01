#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Audit both IndexNow senders.

CI sends the pages a push changed (_submit_indexnow.py); the admin button sends
the full list, which must cover every public entry page in both locales.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent
HOST = "hsiao.chendermatologist.com"
WORKFLOW = ROOT / ".github" / "workflows" / "quality.yml"
ADMIN = ROOT / "api" / "admin" / "_indexnow.js"

STATIC_PATHS = [
    "/",
    "/blog",
    "/blog/topics",
    "/about",
    "/tools",
    "/notes",
    "/privacy",
    "/sitemap.xml",
    "/llms.txt",
    "/opensearch.xml",
    "/blog/feed.xml",
    "/blog/atom.xml",
    "/blog/feed.json",
    "/assets/search-index.json",
    "/en",
    "/en/blog",
    "/en/blog/topics",
    "/en/about",
    "/en/tools",
    "/en/notes",
    "/en/privacy",
]


def admin_pattern(path: str) -> str:
    return f"`https://${{HOST}}{path}`"


def main() -> int:
    errors: list[str] = []
    workflow = WORKFLOW.read_text(encoding="utf-8") if WORKFLOW.exists() else ""
    admin = ADMIN.read_text(encoding="utf-8") if ADMIN.exists() else ""

    submit = (ROOT / "_submit_indexnow.py").read_text(encoding="utf-8")
    key = re.search(r"[0-9a-f]{32}", admin)
    admin_key = key.group() if key else "no IndexNow key in the admin sender"

    if not workflow:
        errors.append(".github/workflows/quality.yml missing")
    if not admin:
        errors.append("api/admin/_indexnow.js missing")

    for path in STATIC_PATHS:
        if admin_pattern(path) not in admin:
            errors.append(f"admin IndexNow fallback list missing {path}")

    for source_name, source in [("api/admin/_indexnow.js", admin)]:
        if "/blog/${s}" not in source and "/blog/{s}" not in source:
            errors.append(f"{source_name}: missing Chinese article URL expansion")
        if "/en/blog/${s}" not in source and "/en/blog/{s}" not in source:
            errors.append(f"{source_name}: missing English article URL expansion")

    if 'python _submit_indexnow.py --before "$BEFORE"' not in workflow:
        errors.append("quality.yml: the IndexNow job must send only changed pages with _submit_indexnow.py")
    if admin_key not in submit:
        errors.append("_submit_indexnow.py and api/admin/_indexnow.js use different IndexNow keys")
    if "EN_STUB_SLUGS" not in admin or "enStubs.has(s)" not in admin:
        errors.append("api/admin/_indexnow.js: English article IndexNow expansion must skip untranslated mirrors")

    if errors:
        print("[FAIL] IndexNow URL audit failed:")
        for err in errors:
            print("  - " + err)
        return 1

    print(f"[OK] IndexNow URL audit passed: {len(STATIC_PATHS)} static URLs plus publishable article locales")
    return 0


if __name__ == "__main__":
    sys.exit(main())
