#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Every PubMed and DOI link must open the article its citation names.

Ported from ChenDermatologist (2027-01-01), where more than 50 PubMed links had
opened an unrelated article (a right citation with a wrong PMID).
`data/pubmed_refs.json` holds what PubMed or Crossref says about each linked
PMID / DOI (first author, years, title), so the check itself needs no network:

  blog/*.html and the top-level pages: the citation around the link names the
      first author and the year (print or online);
  data/exam/doubts.json references: title and year equal PubMed's.

Records are corrected by hand from PubMed or the publisher where Crossref has
the author or the year wrong. `known_wrong` in the same file lists links the
physician still has to decide on ("page pmid": reason); an entry that is no
longer needed fails too.

  python _check_pubmed_refs.py            # offline, runs in the quality gate
  python _check_pubmed_refs.py --update   # fetch records for new PMIDs and DOIs (network)
"""
from __future__ import annotations

import html
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TABLE = ROOT / "data" / "pubmed_refs.json"
PAGES = ["tools.html", "index.html", "about.html", "notes.html"]
EXAM = ["data/exam/doubts.json"]
LINK_RE = re.compile(r"pubmed\.ncbi\.nlm\.nih\.gov/(\d+)")
DOI_RE = re.compile(r'href="https?://(?:dx\.)?doi\.org/(10\.[^"]+)"')
OPENERS = ("<li", "<p", "<td", "<div", "<br", "<dd")
CLOSERS = ("</li>", "</p>", "</td>", "</div>", "<br", "</dd>")
# A DOI linked in running text or in a "part 1, part 2" line is not a reference.
REFERENCE_RE = re.compile(r"(?<![\w./])(?:19|20)\d\d\s*[;.:,()]|\bOnline\b|\bonline\b")
LIVING_RE = re.compile(r"GeneReviews|StatPearls|LactMed|Bookshelf", re.I)
CROSSREF = "https://api.crossref.org/works/"
SUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&retmode=json&id="


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.replace("ø", "o").replace("ß", "ss").replace("ł", "l").replace("‐", "-"))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def citations(src: str, link_re: re.Pattern = LINK_RE) -> list[tuple[str, str]]:
    """(PMID or DOI, text of its citation). A citation is the list item, cell or line around
    the link; when that holds several links, the text after the previous link. Only a
    bare "[Part 2]" belongs to the citation before it."""
    src = re.sub(r"<script[\s\S]*?</script>", lambda m: " " * len(m[0]), src)
    links = list(link_re.finditer(src))
    found: list[tuple[str, str]] = []
    previous = None
    for at, m in enumerate(links):
        start = max(0, max(src.rfind(tag, 0, m.start()) for tag in OPENERS))
        ends = [pos for pos in (src.find(tag, m.end()) for tag in CLOSERS) if pos > 0]
        end = min(ends, default=len(src))
        if at + 1 < len(links) and links[at + 1].start() < end:
            end = src.find("</a>", m.end(), end) if "</a>" in src[m.end():end] else end
        shares = previous is not None and previous > start
        own = plain_text(src[previous if shares else start:end])
        if shares and re.fullmatch(r"\W*Part \d\W*", own):
            own = f"{found[-1][1]} {own}"
        found.append((html.unescape(m[1]), own))
        previous = end
    return found


def plain_text(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", "", markup))).strip()


def records(value) -> list[dict]:
    if isinstance(value, dict):
        # Exam references are {"t": title, "y": year, "u": link, ...}.
        own = ([{"title": value.get("t"), "year": value.get("y"), "url": value["u"], "source": value.get("s")}]
               if LINK_RE.search(str(value.get("u", ""))) else [])
        return own + [r for v in value.values() for r in records(v)]
    if isinstance(value, list):
        return [r for v in value for r in records(v)]
    return []


def page_problem(text: str, ref: dict) -> str | None:
    cited = fold(text)
    if ref["author"] and not re.search(rf"\b{re.escape(fold(ref['author']))}\b", cited):
        return f"the citation does not name the first author {ref['author']}"
    if not any(year in text for year in ref["years"]):
        return f"the citation does not give the year {' / '.join(ref['years'])}"
    part = re.findall(r"\[Part (\d)", text)
    if part and not re.search(rf"\bpart\s+{part[-1]}\b", fold(ref["title"])):
        return f"the link says Part {part[-1]}"
    return None


def record_problem(record: dict, ref: dict) -> str | None:
    def plain(title: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", fold(html.unescape(re.sub(r"<[^>]*>", "", title)))).strip()
    # "Timolol (Drugs and Lactation Database, LactMed)" names PubMed's "Timolol."
    title = re.sub(r"\s*\([^()]*\)\s*$", "", str(record.get("title", "")))
    if plain(ref["title"]) not in (plain(title), plain(str(record.get("title", "")))):
        return f"the title is not PubMed's {ref['title']!r}"
    # Bookshelf chapters are revised in place: the citation gives the revision
    # year, PubMed the first one. Elsewhere print and online may be a year apart.
    if LIVING_RE.search(str(record.get("source", ""))):
        return None
    year = str(record.get("year", ""))
    if not any(year.isdigit() and abs(int(year) - int(known)) <= 1 for known in ref["years"]):
        return f"the year is not {' / '.join(ref['years'])}"
    return None


def inventory(root: Path = ROOT) -> list[tuple[str, str, object]]:
    found: list[tuple[str, str, object]] = []
    for path in sorted((root / "blog").glob("*.html")) + [root / p for p in PAGES]:
        if path.exists():
            rel = path.relative_to(root).as_posix()
            src = path.read_text(encoding="utf-8")
            found += [(rel, ident, text) for kind in (LINK_RE, DOI_RE) for ident, text in citations(src, kind)
                      if kind is LINK_RE or REFERENCE_RE.search(text)]
    for rel in EXAM:
        if (root / rel).exists():
            for record in records(json.loads((root / rel).read_text(encoding="utf-8"))):
                found.append((rel, LINK_RE.search(record["url"])[1], record))
    return found


def problems(found: list[tuple[str, str, object]], table: dict) -> list[str]:
    refs, known, used, out = table["refs"], table["known_wrong"], set(), []
    for rel, pmid, cited in found:
        ref = refs.get(pmid)
        if ref is None:
            out.append(f"{rel}: {pmid} is not in data/pubmed_refs.json; run _check_pubmed_refs.py --update")
            continue
        problem = record_problem(cited, ref) if isinstance(cited, dict) else page_problem(cited, ref)
        key = f"{rel} {pmid}"
        if problem and key in known:
            used.add(key)
        elif problem:
            out.append(f"{rel}: {pmid} is {ref['author'] or '(no author)'} {ref['years'][0]}, "
                       f"{ref['title'][:90]!r}; {problem}")
    out += [f"known_wrong entry is no longer needed: {key}" for key in sorted(set(known) - used)]
    out += [f"refs entry is no longer linked: {pmid}" for pmid in sorted(set(refs) - {p for _, p, _ in found})]
    return out


def crossref(doi: str) -> dict:
    import urllib.parse
    import urllib.request
    with urllib.request.urlopen(CROSSREF + urllib.parse.quote(doi), timeout=90) as reply:  # 404: no such DOI
        item = json.load(reply)["message"]
    first = (item.get("author") or [{}])[0]
    years = [((item.get(k) or {}).get("date-parts") or [[None]])[0][0] for k in ("published-print", "published-online", "issued")]
    return {"author": first.get("family", ""), "years": sorted({str(y) for y in years if y}, reverse=True),
            "title": (item.get("title") or [""])[0]}


def update(found: list[tuple[str, str, object]], table: dict) -> None:
    import urllib.request
    linked = {pmid for _, pmid, _ in found}
    refs = {pmid: ref for pmid, ref in table["refs"].items() if pmid in linked}
    missing = sorted(linked - set(refs))
    need = [ident for ident in missing if ident.isdigit()]
    for doi in (ident for ident in missing if not ident.isdigit()):
        try:
            refs[doi] = crossref(doi)
        except OSError as error:
            print(f"[ERR] {doi}: {error}")
    for at in range(0, len(need), 100):
        batch = need[at:at + 100]
        with urllib.request.urlopen(SUMMARY + ",".join(batch), timeout=90) as reply:
            result = json.load(reply)["result"]
        for pmid in batch:
            item = result.get(pmid) or {}
            if not item.get("title"):
                raise SystemExit(f"PubMed has no record for PMID {pmid}")
            authors = item.get("authors") or [{"name": ""}]
            years = [item.get(k, "")[:4] for k in ("pubdate", "epubdate")]
            refs[pmid] = {"author": authors[0]["name"].rsplit(" ", 1)[0],
                          "years": sorted({y for y in years if y}, reverse=True), "title": item["title"]}
    table["refs"] = dict(sorted(refs.items(), key=lambda kv: (not kv[0].isdigit(), int(kv[0]) if kv[0].isdigit() else 0, kv[0])))
    TABLE.write_text(json.dumps(table, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"[pubmed-refs] fetched {len(missing)} record(s), {len(refs)} in the table")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    found = inventory()
    table = json.loads(TABLE.read_text(encoding="utf-8")) if TABLE.exists() else {"refs": {}, "known_wrong": {}}
    if "--update" in sys.argv:
        update(found, table)
    errors = problems(found, table)
    for error in errors:
        print("[ERR] " + error)
    if not errors:
        print(f"[OK] {len(found)} PubMed and DOI links match their citation "
              f"({len(table['known_wrong'])} known wrong ones wait for the physician)")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
