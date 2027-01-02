"""Generate the ophthalmology board-exam review section (/exam/**) from data/exam/.

Sources (hand-maintained):
  data/exam/questions.json      1774 past board-exam MCQs, built by _exam_import.py
  data/exam/rewrites.json       (owner order 2026-11-18) 118 questions with "origin": {"kind": "rewrite",
                                "src": [114, N]}: self-written questions on the concepts of 114 paper
                                questions the bank does not have (see load_origins()); kept apart so a
                                re-import of the PDF cannot drop them, merged after the bank in load()
  data/exam/tags.json           question number -> BCSC chapters ("12-4") it tests
  data/exam/explanations.json   answers + per-option explanations with BCSC page refs
  data/exam/chapters.json       BCSC 2025-2026 sections, chapter titles, printed pages
  data/exam/concepts.json       groups of questions that test the same concept ("考點")
  data/exam/doubts.json         flagged questions: exam-answer rationale + current concept with refs
                                (and, optionally, when it changed and how that affects the answer)
  data/exam/chapter_zh.json     chapter key -> Taiwan official Chinese names (first = display name)
  data/exam/links.json          chapter key -> EyeWiki / EyeRounds / Moran CORE links, checked by hand
  data/exam/concept_kaofa.json  concept id -> question number -> one-line 考法 (public, no answers)
  data/exam/years.json          question number -> [[ROC year, question number in that year's paper], ...]
                                for the questions whose year is known (load_years())
  data/exam/notes/bcsc<b>-<c>.htm   chapter study notes (trusted HTML fragments; .htm keeps
                                    the site-wide *.html page audits off them)

Outputs (generated, never hand-edit):
  exam/index.html, exam/bcsc<b>-<c>.html, exam/concepts.html, exam/practice.html, exam/mock.html, exam/review.html,
  exam/progress.html, exam/search.html, exam/login.html, exam/notes-data.json (public),
  exam/nav-search.json (public chapter headings for the site header search),
  api/_exam_bank.js (question bank; served only to signed-in readers by api/_exam_data.js (via api/exam/[op].js)),
  data/exam/page_dates.json (per-page dates ledger, see page_dates()) and
  data/exam/og_cards.json (share card text; _gen_exam_og.py renders assets/og/exam/ from it),
  admin/exam-preview.css (EXAM_STYLE for the /admin exam editor's sandboxed note preview)

Access: chapter notes are public. Question text, answers and explanations never appear
in public files (build() fails closed if they do); readers sign in with the shared
EXAM_PASSWORD (api/_exam_login.js) and exam.js fetches the bank from /api/exam/data.
(The bank was open to everyone from 2026-11-18 until the owner locked it again on 2026-11-25.)

The question bank carries no official answer key, so an answer exists only once
explanations.json has determined it from BCSC; unanswered questions render in
browse form with a pending note and are left out of graded practice.

Pages ship no inline executable script: unknown routes get the fail-closed
fallback CSP, so all behaviour lives in exam/exam.js. The generator runs early in
the build chain (right after halfwidth_to_fullwidth.py), applies the same
punctuation normalisation itself, and lets the later injectors post-process its
output, so every chain run regenerates byte-identical pages.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
import sys
from collections import defaultdict
from datetime import date
from urllib.parse import quote, urlsplit
from pathlib import Path

from halfwidth_to_fullwidth import convert as fullwidth
from _gen_site_chrome import home_footer, home_header

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "exam"
OUT = ROOT / "exam"
DOMAIN = "https://hsiao.chendermatologist.com"
HUB_TITLE = "眼科專科醫師考試重點及考題"
SITE_SUFFIX = " | HsiaoEye · 蕭閔謙醫師"
REFERENCE = "AAO Basic and Clinical Science Course (BCSC) 2025–2026"
TOP_N = 25


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


# Genus names (and "G. species" abbreviations) are set in italics wherever they appear.
GENERA = (
    "Staphylococcus Streptococcus Pseudomonas Neisseria Haemophilus Moraxella Chlamydia Treponema "
    "Toxoplasma Toxocara Bartonella Mycobacterium Nocardia Acanthamoeba Candida Fusarium Aspergillus "
    "Histoplasma Cryptococcus Pneumocystis Cutibacterium Propionibacterium Bacillus Serratia Klebsiella "
    "Enterococcus Escherichia Borrelia Leptospira Onchocerca Loa Cysticercus Taenia Echinococcus "
    "Microsporidia Encephalitozoon Corynebacterium Clostridium Clostridioides Listeria Rickettsia Coxiella "
    "Brucella Francisella Yersinia Acinetobacter Stenotrophomonas Actinomyces Demodex Phthirus "
    "Sporothrix Blastomyces Coccidioides Mucor Rhizopus Curvularia Alternaria Paecilomyces Trypanosoma "
    "Plasmodium Giardia Entamoeba"
).split()
EPITHETS = (
    "aureus epidermidis pneumoniae pyogenes viridans aeruginosa gonorrhoeae meningitidis influenzae "
    "catarrhalis lacunata trachomatis pallidum gondii canis cati henselae tuberculosis leprae chelonae "
    "fortuitum abscessus asteroides albicans solani fumigatus flavus capsulatum neoformans jirovecii acnes "
    "cereus marcescens faecalis coli burgdorferi interrogans volvulus loa diphtheriae difficile "
    "monocytogenes folliculorum brevis pubis schenckii dermatitidis immitis"
).split()
# A genus, optionally followed by a known species epithet, or an abbreviated "S. aureus".
TAXON_RE = re.compile(
    r"(?<![\w>])((?:" + "|".join(GENERA) + r")(?:\s(?:" + "|".join(EPITHETS) + r"))?"
    r"|[A-Z]\.\s?(?:" + "|".join(EPITHETS) + r"))(?![\w<])"
)
SIMPLIFIED = set((ROOT / "data" / "exam" / "simplified_chars.txt").read_text(encoding="utf-8").splitlines()[-1])


def taxa(text: str) -> str:
    """Italicise organism names in already-escaped text."""
    return TAXON_RE.sub(lambda m: f"<i>{m.group(1)}</i>", text)


def rich(text: str) -> str:
    return taxa(esc(text))


def taxa_html(fragment: str) -> str:
    """Italicise organism names in the text nodes of a trusted fragment, skipping <i>/<em>."""
    out, depth = [], 0
    for part in re.split(r"(<[^>]+>)", fragment):
        if part.startswith("<"):
            tag = re.match(r"</?\s*([a-z0-9]+)", part)
            if tag and tag.group(1) in ("i", "em"):
                depth += -1 if part.startswith("</") else 1
            out.append(part)
        else:
            out.append(part if depth else taxa(part))
    return "".join(out)


def check_traditional(label: str, text: str) -> None:
    bad = sorted({c for c in text if c in SIMPLIFIED})
    if bad:
        raise SystemExit(f"{label}: Simplified Chinese characters are not allowed: {''.join(bad)}")


NOTE_TAGS = {"h2", "h3", "h4", "p", "ul", "ol", "li", "strong", "em", "i", "mark", "br", "span", "div",
             "table", "thead", "tbody", "tr", "th", "td"}
NOTE_CLASSES = {"ref", "num", "ex-trap", "keypoint", "hs-tip-box", "hs-warn-box", "ted-table", "ex-ddx"}


def check_note_markup(key: str, fragment: str) -> None:
    for m in re.finditer(r"<\s*(/?)([a-zA-Z0-9]+)([^>]*)>", fragment):
        tag, attrs = m.group(2).lower(), m.group(3)
        if tag not in NOTE_TAGS:
            raise SystemExit(f"notes {key}: tag <{tag}> is not allowed")
        for name, value in re.findall(r'([a-zA-Z-]+)\s*=\s*"([^"]*)"', attrs):
            if name == "class" and not set(value.split()) <= NOTE_CLASSES:
                raise SystemExit(f"notes {key}: class {value!r} is not allowed")
            if name not in ("class", "id", "scope", "colspan", "rowspan"):
                raise SystemExit(f"notes {key}: attribute {name} is not allowed")
    # Notes are public; answers are login-only (PR #73 review, 2026-10-28). A note states
    # the textbook fact and cites {{q:N}}; it never names a question's answer or key.
    leak = ANSWER_LEAK.search(fragment)
    if leak:
        raise SystemExit(f"notes {key}: public notes must not disclose an answer: {leak.group(0)!r}")


ANSWER_LEAK = re.compile(
    r"官方答案|官方解答|官方\s*key|本題答案|考題答案|正確答案(?:為|是)|答案(?:為|是|選)\s*[（(]?[A-E]\b"
    r"|故選\s*[A-E]\b|(?:題目|考題|出題者)(?:要的|想考的)答案|exam\s+convention|answer\s+key")


H2_RE = re.compile(r'<h2[^>]*\sid="([^"]+)"[^>]*>(.*?)</h2>', re.S)


def load_toc_en(notes: dict[str, str]) -> dict[str, dict[str, str]]:
    """English labels for the sticky left outline (owner 2026-11-02: English only, so the
    outline stays short). Every <h2> of every noted chapter needs one; new chapters must
    add theirs to data/exam/toc_en.json."""
    labels = json.loads((DATA / "toc_en.json").read_text(encoding="utf-8"))
    for key, note in notes.items():
        mine = labels.get(key, {})
        ids = [hid for hid, _ in H2_RE.findall(note)]
        missing = [hid for hid in ids if hid not in mine]
        if missing:
            raise SystemExit(f"toc_en.json: chapter {key} needs English outline labels for {missing}")
        extra = sorted(set(mine) - set(ids))
        if extra:
            raise SystemExit(f"toc_en.json: chapter {key} has labels for unknown headings {extra}")
        for hid in ids:
            label = mine[hid]
            if not label or len(label) > 55 or not label.isascii() or not re.search(r"[A-Za-z]", label):
                raise SystemExit(f"toc_en.json: {key} {hid} needs a short ASCII English label, got {label!r}")
    unknown = sorted(set(labels) - set(notes))
    if unknown:
        raise SystemExit(f"toc_en.json: labels for chapters without notes {unknown}")
    return labels


def site_version() -> str:
    match = re.search(r"/assets/app\.css\?v=(\d+)", (ROOT / "index.html").read_text(encoding="utf-8"))
    if not match:
        raise SystemExit("index.html has no app.css cache-bust version")
    return match.group(1)


# ---------------------------------------------------------------- data

def load() -> dict:
    questions = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    # The rewrites live in their own file: _exam_import.py rewrites questions.json from the PDF and
    # must not drop them (PR #107 review). They are merged here, after the imported bank.
    bank_numbers = {q["n"] for q in questions}
    if any("origin" in q for q in questions):
        raise SystemExit("questions.json: rows with an origin belong in rewrites.json")
    rewrites = read_json("rewrites.json", [])
    for q in rewrites:
        if "origin" not in q:
            raise SystemExit(f"rewrites.json: Q{q.get('n')} has no origin")
        if q["n"] in bank_numbers:
            raise SystemExit(f"rewrites.json: Q{q['n']} collides with an imported bank question")
    if len({q["n"] for q in rewrites}) != len(rewrites):
        raise SystemExit("rewrites.json: duplicate question numbers")
    questions = questions + rewrites
    tags = json.loads((DATA / "tags.json").read_text(encoding="utf-8"))
    explanations = json.loads((DATA / "explanations.json").read_text(encoding="utf-8"))
    books = json.loads((DATA / "chapters.json").read_text(encoding="utf-8"))
    chapters = {}
    for book in books:
        for ch in book["chapters"]:
            key = f"{book['book']}-{ch['ch']}"
            chapters[key] = {**ch, "book": book["book"], "bookTitle": book["title"], "key": key}
    numbers = {str(q["n"]) for q in questions}
    missing = sorted(numbers - set(tags), key=int)
    if missing:
        raise SystemExit(f"tags.json is missing {len(missing)} questions, e.g. {missing[:5]}")
    for n, tag in tags.items():
        unknown = [c for c in tag["ch"] if c not in chapters]
        if unknown or not tag["ch"]:
            raise SystemExit(f"Q{n}: bad chapter tags {tag['ch']}")
    for n, expl in explanations.items():
        if n not in numbers:
            raise SystemExit(f"explanations.json has unknown question {n}")
        keys = [it["key"] for it in expl["items"]]
        if keys != ["A", "B", "C", "D"] or sum(it["answer"] for it in expl["items"]) != 1:
            raise SystemExit(f"Q{n}: explanation needs items A-D with exactly one answer")
        if next(it["key"] for it in expl["items"] if it["answer"]) != expl["answer"]:
            raise SystemExit(f"Q{n}: answer field disagrees with items")
        for it in expl["items"]:
            for book, _page in it["refs"]:
                if not any(c["book"] == book for c in chapters.values()):
                    raise SystemExit(f"Q{n}: reference to unknown BCSC section {book}")
    for q in questions:
        check_traditional(f"Q{q['n']}", q["stem"] + "".join(q["options"].values()))
    for n, expl in explanations.items():
        check_traditional(f"explanation Q{n}", json.dumps(expl, ensure_ascii=False))
    notes = {}
    for path in sorted((DATA / "notes").glob("bcsc*.htm")):
        key = path.stem.removeprefix("bcsc")
        if key not in chapters:
            raise SystemExit(f"{path.name}: no such chapter {key}")
        notes[key] = path.read_text(encoding="utf-8")
        check_traditional(path.name, notes[key])
        check_note_markup(key, notes[key])
    for key in notes:
        notes[key] = anchor_notes(key, notes[key])
    toc_en = load_toc_en(notes)
    doubts = json.loads((DATA / "doubts.json").read_text(encoding="utf-8"))
    for n, d in doubts.items():
        if n not in explanations or d.get("cat") not in DOUBT_CATS or not d.get("exam"):
            raise SystemExit(f"doubts.json: bad entry for Q{n}")
        if bool(d.get("now")) != bool(d.get("refs")) or len(d.get("refs", [])) > 3:
            raise SystemExit(f"doubts.json: Q{n} needs a current-concept text with 1-3 references, or neither")
        for r in d.get("refs", []):
            if not re.fullmatch(r"https?://[^\s\"'<>]+", r.get("u", "")) or not r.get("t"):
                raise SystemExit(f"doubts.json: Q{n} reference needs a title and an http(s) URL")
        if "dispute" in d:
            refs = d.get("drefs", [])
            if not d["dispute"] or not 1 <= len(refs) <= 3 or any(not r.get("t") for r in refs):
                raise SystemExit(f"doubts.json: Q{n} dispute needs text and 1-3 titled sources")
            for r in refs:
                if r.get("u") and not re.fullmatch(r"https?://[^\s\"'<>]+", r["u"]):
                    raise SystemExit(f"doubts.json: Q{n} dispute source URL must be http(s)")
        check_time_machine(n, d)
        check_traditional(f"doubt Q{n}", d["exam"] + d.get("now", "") + d.get("dispute", ""))
    concepts = json.loads((DATA / "concepts.json").read_text(encoding="utf-8"))
    concept_of: dict[int, dict] = {}
    for c in concepts:
        if not re.fullmatch(r"c\d+-\d{3}", c["id"]) or not 0 < len(c["title"]) <= 24 or len(c["qs"]) < 2:
            raise SystemExit(f"concepts.json: bad group {c.get('id')}")
        check_traditional(f"concept {c['id']}", c["title"])
        for n in c["qs"]:
            if str(n) not in numbers or n in concept_of:
                raise SystemExit(f"concepts.json: question {n} unknown or in two groups")
            concept_of[n] = c
    by_chapter: dict[str, list] = defaultdict(list)
    for q in questions:
        for key in tags[str(q["n"])]["ch"]:
            by_chapter[key].append(q)
    data = {"questions": questions, "tags": tags, "explanations": explanations, "books": books,
            "chapters": chapters, "notes": notes, "by_chapter": by_chapter,
            "concepts": concepts, "doubts": doubts, "toc_en": toc_en,
            "zh": load_chapter_zh(read_json("chapter_zh.json", {}), chapters),
            "links": load_links(read_json("links.json", {"_verified": "2026-11-04"}), chapters),
            "kaofa": load_kaofa(read_json("concept_kaofa.json", {}), concepts),
            "years": (years := load_years(read_json("years.json", {}), numbers)),
            "origins": load_origins(questions, years, explanations),
            "mock": load_mock(chapters, questions)}
    data["concept_rows"] = concept_rows(data)
    return data


# ---------------------------------------------------------------- mock exam data
# Owner order 2026-11-10: a public, login-free mock exam of self-written questions that
# follow the bank's chapter mix, question forms and depth. Unlike the bank the questions
# are rendered into a public page, so every field is checked here, and no stem or option
# may repeat a bank stem or option.
# Owner order 2026-11-11: 150 more questions, 200 in all, as four papers of 50; together
# the papers follow the bank's share of each BCSC section and chapter.
# The papers were pages of their own (/exam/mock, /exam/mock-2 to -4) until the owner's
# second order of 2026-11-11 made them one bank (see "mock exam page"). They remain the
# files the questions are kept in, and their order is the order of the bank. A paper id
# must not change: readers' attempts at the fixed papers were stored under it, and
# exam.js carries those over.
# Owner order 2026-11-30 (「做 模擬考擴充到約 500 題 直接一次全部做完」): 300 more questions,
# 500 in all, kept as six more files of 50 (paper5 to paper10); together the ten files still
# follow the bank's share of each BCSC section.
MOCK_FILES = [DATA / "mock" / f"{name}.json"
              for name in ("pilot1", *(f"paper{no}" for no in range(2, 11)))]
MOCK_KEYS = ["A", "B", "C", "D"]
MOCK_PAGES = re.compile(r"\d+(?:–\d+)?(?:, \d+(?:–\d+)?)*")
MOCK_WATCH = "污腭杰"   # the Taiwan forms are 汙, 顎, 傑
MOCK_MIN = 12           # shorter strings (a drug or disease name) may coincide with the bank


def mock_norm(text: str) -> str:
    """Letters and digits only, lower case: how a mock sentence is compared with the bank."""
    return re.sub(r"[\W_]+", "", text.lower())


def check_mock_text(label: str, text) -> None:
    if not isinstance(text, str) or not text or text != text.strip() or "  " in text or "\n" in text:
        raise SystemExit(f"{label}: expected non-empty text without stray whitespace")
    check_traditional(label, text)
    for ch in text:
        if ch in MOCK_WATCH:
            raise SystemExit(f"{label}: use the Taiwan form instead of {ch}")
        # English is written with ASCII letters (Behcet, Sjogren); Greek letters are fine.
        if ch.isalpha() and ord(ch) > 127 and not "\u4e00" <= ch <= "\u9fff" and not "\u0370" <= ch <= "\u03ff":
            raise SystemExit(f"{label}: unexpected letter {ch!r}")


def mock_total(data: dict) -> int:
    return sum(len(paper["questions"]) for paper in data["mock"])


def load_mock(chapters: dict, questions: list) -> list:
    """The papers in bank order. Question ids and stems are unique across all of them."""
    bank = {mock_norm(text) for q in questions for text in (q["stem"], *q["options"].values())}
    bank = {text for text in bank if len(text) >= MOCK_MIN}
    books = {c["book"] for c in chapters.values()}
    ids, stems, papers = set(), set(), []
    for no, path in enumerate(MOCK_FILES, 1):
        paper = load_mock_paper(path, no, chapters, bank, books, ids, stems)
        if any(paper["id"] == other["id"] for other in papers):
            raise SystemExit(f"mock paper {no}: repeated paper id")
        papers.append(paper)
    return papers


def load_mock_paper(path: Path, no: int, chapters: dict, bank: set, books: set, ids: set, stems: set) -> dict:
    """One paper; `ids` and `stems` collect those of the papers read so far."""
    paper = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(paper, dict) or set(paper) != {"id", "title", "questions"}:
        raise SystemExit("mock paper: expected an object with id, title and questions")
    if not isinstance(paper["id"], str) or not re.fullmatch(r"[a-z0-9]{1,16}", paper["id"]):
        raise SystemExit("mock paper: bad id")
    # A paper is named by its place.
    if paper["title"] != f"模擬考第 {no} 回":
        raise SystemExit(f"mock paper {no}: the title must be 模擬考第 {no} 回")
    rows = paper["questions"]
    if not isinstance(rows, list) or not rows:
        raise SystemExit("mock paper: no questions")
    for q in rows:
        if not isinstance(q, dict) or not isinstance(q.get("id"), str):
            raise SystemExit("mock paper: every question needs an id")
        label = f"mock {q['id']}"
        # Exactly the public fields: writer notes (seed, evidence, topic, form) stay out.
        if set(q) != {"id", "ch", "stem", "options", "answer", "summary", "items"}:
            raise SystemExit(f"{label}: unexpected or missing fields")
        if not re.fullmatch(r"[a-z0-9]+-\d{2}", q["id"]) or q["id"] in ids:
            raise SystemExit(f"{label}: bad or repeated id")
        ids.add(q["id"])
        if q["ch"] not in chapters:
            raise SystemExit(f"{label}: no such chapter {q['ch']}")
        check_mock_text(f"{label} stem", q["stem"])
        check_mock_text(f"{label} summary", q["summary"])
        options = q["options"]
        if not isinstance(options, dict) or list(options) != MOCK_KEYS:
            raise SystemExit(f"{label}: options must be A-D in order")
        for key, text in options.items():
            check_mock_text(f"{label} option {key}", text)
        if len(set(options.values())) != 4 or q["stem"] in stems:
            raise SystemExit(f"{label}: repeated option or stem")
        stems.add(q["stem"])
        for name, text in (("stem", q["stem"]), *options.items()):
            if mock_norm(text) in bank:
                raise SystemExit(f"{label}: {name} repeats a bank stem or option")
        items = q["items"]
        if (not isinstance(items, list) or len(items) != 4
                or any(not isinstance(it, dict) or set(it) != {"key", "answer", "label", "text", "refs"}
                       for it in items)
                or [it["key"] for it in items] != MOCK_KEYS):
            raise SystemExit(f"{label}: explanation needs items A-D")
        if any(not isinstance(it["answer"], bool) for it in items) or \
                [it["key"] for it in items if it["answer"]] != [q["answer"]]:
            raise SystemExit(f"{label}: exactly one item is the answer, and it must be the answer field")
        # 何者正確: the answer is the one true statement; 何者錯誤: the one false statement.
        labels = {it["key"]: it["label"] for it in items}
        other = {"正確": "錯誤", "錯誤": "正確"}.get(labels[q["answer"]])
        if other is None or any(labels[k] != other for k in MOCK_KEYS if k != q["answer"]):
            raise SystemExit(f"{label}: the answer's label must differ from the other three (正確/錯誤)")
        for it in items:
            check_mock_text(f"{label} explanation {it['key']}", it["text"])
            refs = it["refs"]
            if not isinstance(refs, list) or not refs:
                raise SystemExit(f"{label}: explanation {it['key']} needs a textbook reference")
            for ref in refs:
                if (not isinstance(ref, list) or len(ref) != 2 or type(ref[0]) is not int or ref[0] not in books
                        or not isinstance(ref[1], str) or not MOCK_PAGES.fullmatch(ref[1])):
                    raise SystemExit(f"{label}: bad reference {ref!r} in explanation {it['key']}")
    return paper


# Owner 2026-11-18: a bank question that appeared in a paper whose year is known shows
# that year and its number there, on the question card and where the notes cite it. The
# bank's own source (至 113 年公佈版本) is ordered by BCSC and carries no years; the years
# come from comparing it, question by question, with the papers by year listed on
# cougarbot.cc (113 年 123 題, 114 年 200 題; only the year and the number are taken).
def load_years(raw, numbers: set) -> dict[str, list[list[int]]]:
    years: dict[str, list[list[int]]] = {}
    for n, rows in raw.items():
        if n not in numbers or not isinstance(rows, list) or not rows:
            raise SystemExit(f"years.json: unknown question {n} or no rows")
        for row in rows:
            if (not isinstance(row, list) or len(row) != 2 or not all(type(x) is int for x in row)
                    or not 100 <= row[0] <= 200 or not 1 <= row[1] <= 300):
                raise SystemExit(f"years.json: Q{n} row must be [ROC year, question number]: {row!r}")
        if rows != sorted(rows) or len({tuple(r) for r in rows}) != len(rows):
            raise SystemExit(f"years.json: Q{n} rows must be sorted and distinct")
        years[n] = rows
    seen: dict[tuple, str] = {}
    for n, rows in years.items():
        for row in rows:
            if tuple(row) in seen:
                raise SystemExit(f"years.json: {row[0]} 年第 {row[1]} 題 is given to Q{seen[tuple(row)]} and Q{n}")
            seen[tuple(row)] = n
    return years


def year_label(rows: list[list[int]]) -> str:
    return "、".join(f"{y} 年第 {no} 題" for y, no in rows)


# Owner order 2026-11-18: 「考古豹有的題目本站沒有的 也寫進本站題目」. The 114 paper questions the bank
# lacks are not copied: each is a self-written question testing the same concept, marked
# "origin": {"kind": "rewrite", "src": [ROC year, number]}, and labelled as such wherever the
# bank shows a year, so a reader never takes it for the original question.
def load_origins(questions: list, years: dict, explanations: dict) -> dict[str, str]:
    taken = {tuple(r) for rows in years.values() for r in rows}
    seen: set[tuple] = set()
    labels: dict[str, str] = {}
    for q in questions:
        if "origin" not in q:
            continue
        origin = q["origin"]
        src = origin.get("src") if isinstance(origin, dict) else None
        if (not isinstance(origin, dict) or set(origin) != {"kind", "src"} or origin["kind"] != "rewrite" or not isinstance(src, list)
                or len(src) != 2 or not all(type(x) is int for x in src)
                or not 100 <= src[0] <= 200 or not 1 <= src[1] <= 300):
            raise SystemExit(f"Q{q['n']}: origin must be {{'kind': 'rewrite', 'src': [ROC year, number]}}")
        if tuple(src) in taken:
            raise SystemExit(f"Q{q['n']}: {src[0]} 年第 {src[1]} 題 is already a bank question (years.json)")
        if tuple(src) in seen:
            raise SystemExit(f"Q{q['n']}: two rewrites of {src[0]} 年第 {src[1]} 題")
        if str(q["n"]) in years:
            raise SystemExit(f"Q{q['n']}: a rewrite has no exam year of its own")
        if str(q["n"]) not in explanations:
            raise SystemExit(f"Q{q['n']}: a rewrite needs its explanation")
        seen.add(tuple(src))
        labels[str(q["n"])] = f"{src[0]} 年第 {src[1]} 題考點・本站改寫"
    return labels


def question_labels(data: dict) -> dict[str, str]:
    """Question number -> the text shown after it: its exam year(s), or what it rewrites."""
    out = {n: year_label(rows) for n, rows in data["years"].items()}
    out.update(data["origins"])
    return out


def read_json(name: str, default):
    path = DATA / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


# ---------------------------------------------------------------- Chinese chapter names
# Owner decision 2026-11-04 (as on the dermatology exam section): each chapter may carry
# its Taiwan official Chinese name(s); the first is shown with the English title (h1,
# <title>, description, breadcrumb, share card, hub list), every name is a search name.
# Chapters without an entry keep the English-only form.

def load_chapter_zh(raw, chapters: dict) -> dict[str, list[str]]:
    if not isinstance(raw, dict):
        raise SystemExit("chapter_zh.json: expected an object of chapter key -> names")
    for key, names in raw.items():
        if key not in chapters:
            raise SystemExit(f"chapter_zh.json: no such chapter {key}")
        if not isinstance(names, list) or not names or len(set(map(str, names))) != len(names):
            raise SystemExit(f"chapter_zh.json: {key} needs a list of distinct names")
        for name in names:
            if not isinstance(name, str) or not name or name != name.strip() or not CJK.search(name):
                raise SystemExit(f"chapter_zh.json: {key} name {name!r} must be stripped Chinese text")
        check_traditional(f"chapter_zh {key}", "".join(names))
    return raw


def chapter_zh(data: dict, key: str) -> str:
    """The chapter's Chinese display name, or ""."""
    return (data["zh"].get(key) or [""])[0]


# ---------------------------------------------------------------- further reading
# Owner decision 2026-11-04: textbook figures are copyrighted, so chapter pages link out
# to clinical and pathology pictures instead, on these three sites only. Every link is
# checked by hand ("_verified" records when); the build only checks the shape.
LINK_SITES = {
    "eyewiki": ("eyewiki.org", "EyeWiki（美國眼科醫學會）"),
    "eyerounds": ("eyerounds.org", "EyeRounds（愛荷華大學）"),
    "moran": ("morancore.utah.edu", "Moran CORE（猶他大學）"),
}
# English labels: ASCII plus Latin-1 letters and typographic dashes/quotes (Behçet, Fuchs’).
LINK_LABEL = re.compile(r"[\x20-\x7eÀ-ÿ–—‘’“”]+")


def load_links(raw, chapters: dict) -> dict[str, list[dict]]:
    if not isinstance(raw, dict) or not isinstance(raw.get("_verified"), str):
        raise SystemExit('links.json: expected {"_verified": "YYYY-MM-DD", "<chapter>": [...]}')
    try:
        date.fromisoformat(raw["_verified"])
    except ValueError:
        raise SystemExit(f"links.json: _verified must be a YYYY-MM-DD date, got {raw['_verified']!r}")
    out = {}
    for key, items in raw.items():
        if key == "_verified":
            continue
        if key not in chapters or not isinstance(items, list):
            raise SystemExit(f"links.json: {key} must be a chapter key with a list of links")
        urls = set()
        for it in items:
            if not isinstance(it, dict) or set(it) != {"site", "label", "url"} or it["site"] not in LINK_SITES:
                raise SystemExit(f"links.json: {key} link needs exactly site (one of {sorted(LINK_SITES)}), label, url")
            url, label, host = it["url"], it["label"], LINK_SITES[it["site"]][0]
            try:
                parts = urlsplit(url) if isinstance(url, str) else None
                port = parts.port if parts else None
            except ValueError:
                parts = None
            if (not parts or parts.scheme != "https" or parts.hostname not in (host, "www." + host)
                    or parts.netloc.lower() not in (host, "www." + host) or port
                    or re.search(r"[\s\"'<>\\]", url)):
                raise SystemExit(f"links.json: {key} {url!r} must be an https URL on {host}")
            if url in urls:
                raise SystemExit(f"links.json: {key} lists {url} twice")
            urls.add(url)
            if (not isinstance(label, str) or label != label.strip() or not LINK_LABEL.fullmatch(label)
                    or not re.search(r"[A-Za-z]", label) or len(label) > 100):
                raise SystemExit(f"links.json: {key} label {label!r} must be a short English label")
        out[key] = items
    return out


def links_html(items: list[dict]) -> str:
    """「圖片與延伸閱讀」: the chapter's links grouped by site; nothing when there are none."""
    groups = []
    for site, (_host, name) in LINK_SITES.items():
        lis = "".join(f'<li><a href="{esc(i["url"])}" target="_blank" rel="noopener noreferrer" lang="en">'
                      f'{esc(i["label"])}</a></li>' for i in items if i["site"] == site)
        if lis:
            groups.append(f'<div class="ex-links-group" data-site="{site}"><p class="ex-links-name">{esc(name)}</p>'
                          f"<ul>{lis}</ul></div>")
    if not groups:
        return ""
    return ('<section class="ex-links" aria-labelledby="links-h"><h2 id="links-h" class="ex-h2">圖片與延伸閱讀</h2>'
            '<p class="ex-meta">課本圖片有版權，請到以下網站看臨床與病理照片（外部網站，另開新分頁）。</p>'
            f'{"".join(groups)}</section>')


# ---------------------------------------------------------------- time machine
# 「考試當年 vs 現行觀念」 (as on the dermatology exam section): a doubt with a current
# concept ("now") may also say when the concept changed ("changed") and whether the exam
# answer still holds under it ("impact"). Signed-in only; exam.js shows them in the doubt
# box, which quiz mode keeps hidden until the question is graded.
TM_LEVELS = ("不影響", "依現行觀念答案會不同")


def check_time_machine(n: str, d: dict) -> None:
    if ("changed" in d or "impact" in d) and not d.get("now"):
        raise SystemExit(f"doubts.json: Q{n} changed/impact need a current-concept text (now)")
    if "changed" in d:
        if not isinstance(d["changed"], str) or not d["changed"].strip() or d["changed"] != d["changed"].strip():
            raise SystemExit(f"doubts.json: Q{n} changed must be non-empty stripped text")
    if "impact" in d:
        impact = d["impact"]
        if (not isinstance(impact, dict) or set(impact) != {"level", "note"} or impact["level"] not in TM_LEVELS
                or not isinstance(impact["note"], str) or not impact["note"].strip()):
            raise SystemExit(f"doubts.json: Q{n} impact needs level (one of {list(TM_LEVELS)}) and a note")
    check_traditional(f"doubt Q{n}", d.get("changed", "") + (d.get("impact") or {}).get("note", ""))


# ---------------------------------------------------------------- concept 考法
# Owner decision 2026-11-04: each concept may say, per question, what the question asks
# about in one public line. No traps, misconceptions, answers or option letters.
KAOFA_MAX = 60
# 選 alone is fine (首選藥物, 術式選擇); 選項 or 選 + a letter would name an option.
# Verdicts on the question itself (歧義, 爭議…) come from the private explanation flags.
KAOFA_LEAK = re.compile(r"答案|正解|選項|歧義|爭議|疑義|誤植|選\s*[A-Ea-e](?![A-Za-z])|[（(]\s*[A-Ea-e]\s*[）)]|(?<![A-Za-z0-9])[A-E]\s*[、,/／與和及]\s*[A-E](?![A-Za-z0-9])"
                        r"|(?<![A-Za-z0-9.\-])[A-E](?=\s*(?:項|正確|錯誤|為真|為非))")


def load_kaofa(raw, concepts: list[dict]) -> dict[str, dict[int, str]]:
    if not isinstance(raw, dict):
        raise SystemExit("concept_kaofa.json: expected an object of concept id -> {question: line}")
    groups = {c["id"]: set(c["qs"]) for c in concepts}
    out: dict[str, dict[int, str]] = {}
    for cid, lines in raw.items():
        if cid not in groups or not isinstance(lines, dict) or not lines:
            raise SystemExit(f"concept_kaofa.json: {cid} must be a concept id with question lines")
        for n, text in lines.items():
            if not re.fullmatch(r"[1-9]\d*", n) or int(n) not in groups[cid]:
                raise SystemExit(f"concept_kaofa.json: Q{n} is not a question of {cid}")
            if (not isinstance(text, str) or text != text.strip() or "\n" in text or not CJK.search(text)
                    or len(text) > KAOFA_MAX):
                raise SystemExit(f"concept_kaofa.json: {cid} Q{n} needs one stripped Chinese line of at most {KAOFA_MAX} characters")
            leak = ANSWER_LEAK.search(text) or KAOFA_LEAK.search(text)
            if leak:
                raise SystemExit(f"concept_kaofa.json: {cid} Q{n} must not hint at the answer: {leak.group(0)!r}")
            check_traditional(f"concept_kaofa {cid} Q{n}", text)
        out[cid] = {int(n): text for n, text in lines.items()}
    return out


# Searchable note paragraphs: the elements note_text() indexes (li/p/td; h2/h3 only
# advance the section). anchor_notes() and note_text() walk the same matches, so the
# n-th searchable paragraph of a chapter is the element with id "np-<n>".
PARA_RE = re.compile(r"<(h2|h3|li|p|td)\b([^>]*)>(.*?)</\1>", re.S)


def para_text(inner: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"\{\{q:[^}]*\}\}", "", inner))).strip()
    return re.sub(r"\s+", " ", text)


def anchor_notes(key: str, fragment: str) -> str:
    """Give every note <h3> an id ("<h2 id>-<n>") so each subsection can be linked, and
    every searchable paragraph an id ("np-<n>") so search results can land on it."""
    h2 = {"id": "", "n": 0}

    def add_id(m: re.Match) -> str:
        if m.group(1) == "h2":
            found = re.search(r'\sid="([^"]+)"', m.group(2))
            if not found:
                raise SystemExit(f"notes {key}: every <h2> needs an id")
            h2["id"], h2["n"] = found.group(1), 0
            return m.group(0)
        if re.search(r'\sid="', m.group(2)):
            return m.group(0)
        h2["n"] += 1
        return f'<h3 id="{h2["id"] or "notes"}-{h2["n"]}"{m.group(2)}>'

    fragment = re.sub(r"<(h2|h3)\b([^>]*)>", add_id, fragment)
    ids = re.findall(r'<h[23]\b[^>]*\sid="([^"]+)"', fragment)
    if len(ids) != len(set(ids)):
        raise SystemExit(f"notes {key}: duplicate heading ids")
    para = {"n": 0}

    def number(m: re.Match) -> str:
        tag, attrs, inner = m.groups()
        if tag in ("h2", "h3") or not para_text(inner):
            return m.group(0)
        if re.search(r'\sid="', attrs):
            raise SystemExit(f"notes {key}: <{tag}> ids are generated (np-<n>); remove the id from the notes file")
        para["n"] += 1
        return f'<{tag} id="np-{para["n"]}"{attrs}>{inner}</{tag}>'

    return PARA_RE.sub(number, fragment)


def slug(key: str) -> str:
    return "bcsc" + key


def chapter_label(ch: dict) -> str:
    return f"BCSC {ch['book']} Ch.{ch['ch']}"


def indexable(key: str, data: dict) -> bool:
    """Only chapters with written notes are substantive enough to index (D-02)."""
    return key in data["notes"]


# Owner order 2026-12-13: the whole exam area (notes, questions, answers, the mock exam) is
# for signed-in readers only. middleware.js sends signed-out requests for any /exam page to
# /exam/login, so no exam page is indexed or listed in a sitemap while this holds.
EXAM_LOCKED = True


# ---------------------------------------------------------------- concepts (考點)
# Owner decision 2026-10-28 (mirrors the dermatology exam section): every chapter with
# notes lists its 考點 in a 「本章考點」 block, and one /exam/concepts page lists all of
# them. Public: concept titles, question numbers (plain text, never links) and the
# chapters involved; never question stems, options, answers or explanations.
CONCEPT_STEP = 25


def concept_rows(data: dict) -> list[dict]:
    """Each concept with its sorted question numbers, the chapters its questions are
    tagged to (BCSC order) and its home chapter: the chapter of the concept's own BCSC
    section (the book in its id, c<book>-NNN) that most of its questions are tagged to,
    ties going to the earlier chapter. Sorted by question count, then home chapter."""
    order = {k: i for i, k in enumerate(data["chapters"])}
    rows = []
    for c in data["concepts"]:
        qs = sorted(c["qs"])
        count: dict[str, int] = defaultdict(int)
        for n in qs:
            for key in data["tags"][str(n)]["ch"]:
                count[key] += 1
        chapters = sorted(count, key=order.get)
        book = int(c["id"][1:].split("-")[0])
        own = [k for k in chapters if data["chapters"][k]["book"] == book] or chapters
        home = min(own, key=lambda k: (-count[k], order[k]))
        rows.append({"id": c["id"], "title": c["title"], "qs": qs, "chapters": chapters, "home": home})
    rows.sort(key=lambda r: (-len(r["qs"]), order[r["home"]], r["id"]))
    return rows


def concept_html(row: dict, data: dict, *, current: str = "", prefix: str = "cpt-") -> str:
    """One concept as a <details>: title and count; open it for the question numbers
    (plain-text labels) and the chapters involved (chips linking to chapter pages)."""
    nums = "".join(f'<span class="ex-qno">Q{n}</span>' for n in row["qs"])
    chips = []
    for key in row["chapters"]:
        ch = data["chapters"][key]
        label = esc(chapter_label(ch))
        if key == current:
            chips.append(f'<span class="ex-chip ex-chip-on" title="{esc(ch["title"])}">{label}</span>')
        else:
            chips.append(f'<a class="ex-chip" href="/exam/{slug(key)}" title="{esc(ch["title"])}">{label}</a>')
    # 考法 (concept_kaofa.json): one line per question that has one, labelled with the
    # plain-text question number, in question order.
    how = data["kaofa"].get(row["id"], {})
    kaofa = "".join(f'<li><span class="ex-kaofa-q">Q{n}</span>{rich(how[n])}</li>' for n in row["qs"] if n in how)
    kaofa_html = (f'<div class="ex-cpt-how"><span class="ex-cpt-k">考法</span><ul class="ex-kaofa">{kaofa}</ul></div>'
                  if kaofa else "")
    return (f'<details class="ex-cpt" id="{prefix}{row["id"]}" data-n="{len(row["qs"])}" '
            f'data-home="{row["home"]}" data-ch="{" ".join(row["chapters"])}">'
            f'<summary><span class="ex-cpt-t">{rich(row["title"])}</span>'
            f'<span class="ex-count">{len(row["qs"])} 題</span></summary>'
            f'<div class="ex-cpt-body"><p class="ex-cpt-line"><span class="ex-cpt-k">題號</span>{nums}</p>'
            f"{kaofa_html}"
            f'<p class="ex-cpt-line"><span class="ex-cpt-k">章節</span><span class="ex-chips">{"".join(chips)}</span></p>'
            "</div></details>")


def chapter_concepts(data: dict, key: str) -> tuple[list[dict], list[dict]]:
    """(home concepts, other concepts) among the concepts with a question tagged to key."""
    rows = [r for r in data["concept_rows"] if key in r["chapters"]]
    return [r for r in rows if r["home"] == key], [r for r in rows if r["home"] != key]


def chapter_concepts_html(data: dict, key: str) -> str:
    home, other = chapter_concepts(data, key)
    if not home and not other:
        return ""
    parts = [f'<section class="ex-cpts" aria-labelledby="cpts-h"><h2 id="cpts-h" class="ex-h2">本章考點</h2>'
             '<p class="ex-meta">考同一個觀念的考題歸成一個考點，依題數排序；點開看題號與涉及的章節。'
             '考題內容在下方「考題」，需要登入。<a href="/exam/concepts">看全部考點總覽</a></p>']
    if home:
        parts.append(f'<div class="ex-cpt-list">{"".join(concept_html(r, data, current=key) for r in home)}</div>')
    else:
        parts.append('<p class="ex-pending">沒有以本章為主的考點。</p>')
    if other:
        parts.append(f'<details class="ex-cpt-other"><summary>本章考題也考到的其他章考點'
                     f'<span class="ex-count">{len(other)} 個</span></summary><div class="ex-cpt-list">'
                     f'{"".join(concept_html(r, data, current=key) for r in other)}</div></details>')
    return "".join(parts) + "</section>"


# ---------------------------------------------------------------- page shell



def font_bootstrap() -> str:
    """The site's non-blocking font loader (preload + noscript + inline swap), copied
    byte-for-byte from 404.html. /exam routes are not in the CSP route map, so they get
    the fallback (404) hashes; reusing the identical inline script keeps it allowed."""
    src = (ROOT / "404.html").read_text(encoding="utf-8")
    match = re.search(r'<link rel="preload" as="style" href="https://fonts\.googleapis\.com[^>]*id="hs-fonts" />'
                      r"<noscript>.*?</noscript><script>.*?</script>", src, re.S)
    if not match:
        raise SystemExit("404.html no longer carries the hs-fonts bootstrap that /exam pages reuse")
    return match.group(0)


def head(*, title: str, description: str, path: str, robots: str, jsonld: list[dict], version: str,
         image: str) -> str:
    url = DOMAIN + path
    full_title = title + SITE_SUFFIX
    hreflang = ""
    if robots.startswith("index"):
        hreflang = (f'<link rel="alternate" hreflang="zh-Hant-TW" href="{url}" />\n'
                    f'<link rel="alternate" hreflang="x-default" href="{url}" />\n')
    blocks = "".join(
        '<script type="application/ld+json">'
        + json.dumps(block, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        + "</script>\n"
        for block in jsonld
    )
    return (
        "<!doctype html>\n"
        '<html lang="zh-Hant-TW">\n<head>\n'
        f'<script src="/assets/trusted-types.js?v={version}"></script>\n'
        '<meta charset="UTF-8" />\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />\n'
        f"<title>{esc(full_title)}</title>\n"
        f'<meta name="description" content="{esc(description)}" />\n'
        '<meta name="theme-color" content="#3a5a7c" />\n'
        f'<meta name="robots" content="{robots}" />\n'
        f'<link rel="canonical" href="{url}" />\n'
        f"{hreflang}"
        '<link rel="icon" type="image/svg+xml" href="/icon.svg?v=2" />\n'
        '<link rel="icon" sizes="any" href="/favicon.ico?v=2" />\n'
        '<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png?v=2" />\n'
        '<link rel="manifest" href="/manifest.json" />\n'
        '<meta property="og:type" content="website" />\n'
        f'<meta property="og:url" content="{url}" />\n'
        f'<meta property="og:title" content="{esc(full_title)}" />\n'
        f'<meta property="og:description" content="{esc(description)}" />\n'
        f'<meta property="og:image" content="{image}" />\n'
        '<meta property="og:image:width" content="1200" />\n'
        '<meta property="og:image:height" content="630" />\n'
        '<meta property="og:locale" content="zh_TW" />\n'
        '<meta property="og:site_name" content="HsiaoEye" />\n'
        '<meta name="twitter:card" content="summary_large_image" />\n'
        f'<meta name="twitter:title" content="{esc(full_title)}" />\n'
        f'<meta name="twitter:image" content="{image}" />\n'
        f"{blocks}"
        '<link rel="preconnect" href="https://fonts.googleapis.com" /><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />\n'
        f"{font_bootstrap()}\n"
        f'<link rel="stylesheet" href="/assets/app.css?v={version}">\n'
        f"{EXAM_STYLE}"
        f'<script defer src="/assets/telemetry.js?v={version}"></script>\n'
        "</head>\n"
    )


def header() -> str:
    # Owner decision 2026-10-17: exam pages use the homepage header verbatim
    # (single source of truth: index.html via _gen_site_chrome.py).
    return home_header(ROOT) + "\n"


def footer() -> str:
    return home_footer(ROOT) + "\n"


def breadcrumb(items: list[tuple[str, str]], path: str) -> dict:
    return {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "@id": f"{DOMAIN}{path}#breadcrumb",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": DOMAIN + href}
            for i, (name, href) in enumerate(items)
        ],
    }


def crumbs_html(items: list[tuple[str, str]]) -> str:
    parts = []
    for i, (name, href) in enumerate(items):
        parts.append(f"<span>{esc(name)}</span>" if i == len(items) - 1 else f'<a href="{href}">{esc(name)}</a>')
    sep = '<span class="ex-sep" aria-hidden="true">/</span>'
    return f'<nav class="ex-crumbs" aria-label="麵包屑">{sep.join(parts)}</nav>'


TITLE_MAX = 70   # validate.py --strict warns above these (escaped length)
DESC_MAX = 160


def fit(text: str, limit: int) -> str:
    """Shorten text (with an ellipsis) so its HTML-escaped form fits in limit characters."""
    if len(esc(text)) <= limit:
        return text
    while text and len(esc(text)) > limit - 1:
        text = text[:-1]
    return text.rstrip(" ,:–-") + "…"


# ---------------------------------------------------------------- page dates
# Ported from the dermatology exam section (2026-11-04). data/exam/page_dates.json is the
# committed date ledger: page path -> {hash of the page's visible text, published,
# modified}. A page keeps its dates while the hash matches; new or changed text takes the
# build's content date (today, or --content-date YYYY-MM-DD). CI's drift check rebuilds
# the pages on whatever day it runs, so an unchanged tree reproduces every date, and an
# edit committed without regenerating fails that check instead of silently restamping.
# The dates feed JSON-LD datePublished/dateModified, the visible 「最後更新」 line and the
# sitemap <lastmod> of the exam routes (_gen_feeds.py, api/sitemap.js via _exam_routes.js).
# The first ledger (2026-11-04) was seeded from git history: published = the commit that
# first added the generated page, modified = the last commit that changed the page's
# notes file (chapter pages) or the generated page itself (the others), before the
# 2026-11-04 Chinese-name / link / 考法 data; pages that data changes carry that day.
PAGE_DATES = DATA / "page_dates.json"
LEDGER: dict[str, dict] = {}       # committed ledger, loaded on first use or by build()
NEW_LEDGER: dict[str, dict] = {}   # this build's ledger, filled by page()
CONTENT_DATE = [""]                # set by build(); "" = today
LEDGER_LOADED = [False]
# Navigation that repeats other text (the inline outline) is not content.
NOT_CONTENT = re.compile(r"<nav\b.*?</nav>", re.S)
# Pages that show 「最後更新」 under the h1 (the tools pages only carry it in JSON-LD).
STAMPED = {"hub", "chapter", "concepts"}


def content_hash(body: str) -> str:
    """Hash of the text a reader sees in a page body. Markup, link targets and
    whitespace do not count, so a template or styling change keeps every date."""
    text = re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", NOT_CONTENT.sub("", body))))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def load_ledger() -> dict[str, dict]:
    if not PAGE_DATES.exists():
        return {}
    ledger = json.loads(PAGE_DATES.read_text(encoding="utf-8"))
    day = re.compile(r"\d{4}-\d{2}-\d{2}")
    bad = [p for p, e in ledger.items()
           if not isinstance(e, dict) or set(e) != {"hash", "published", "modified"}
           or not all(isinstance(e[k], str) for k in e)
           or not day.fullmatch(e["published"]) or not day.fullmatch(e["modified"])
           or e["modified"] < e["published"]]
    if bad:
        raise SystemExit(f"page_dates.json has invalid entries {bad[:5]}")
    return ledger


def ledger_text(ledger: dict[str, dict]) -> str:
    return json.dumps(ledger, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def page_dates(path: str, body: str) -> tuple[str, str]:
    if not LEDGER_LOADED[0]:
        LEDGER.update(load_ledger())
        LEDGER_LOADED[0] = True
    digest = content_hash(body)
    old = LEDGER.get(path)
    if old and old["hash"] == digest:
        entry = {"hash": digest, "published": old["published"], "modified": old["modified"]}
    else:
        today = CONTENT_DATE[0] or date.today().isoformat()
        published = old["published"] if old else today
        entry = {"hash": digest, "published": published, "modified": max(today, published)}
    NEW_LEDGER[path] = entry
    return entry["published"], entry["modified"]


def with_updated(body: str, modified: str) -> str:
    """「最後更新」 at the end of the meta line under the h1 (its own line if there is none)."""
    stamp = f'<span class="ex-updated">最後更新：<time datetime="{modified}">{modified}</time></span>'
    end = body.index("</h1>") + len("</h1>")
    if body.startswith('<p class="ex-meta">', end):
        close = body.index("</p>", end)
        return body[:close] + " · " + stamp + body[close:]
    return body[:end] + f'<p class="ex-meta">{stamp}</p>' + body[end:]


# ---------------------------------------------------------------- share cards
# Every chapter page names its own 1200x630 card under assets/og/exam/ (bcsc<b>-<c>.png);
# the hub and the tool pages share hub.png. The card text is written to
# data/exam/og_cards.json with the pages; _gen_exam_og.py renders the PNGs from it, and
# its --check (run by _check_exam_og_cards.py in CI) fails while a card is missing or
# older than its text.
OG_SPECS = DATA / "og_cards.json"
OG_URL = DOMAIN + "/assets/og/exam/"
OG_CARDS: dict[str, dict] = {}   # card name -> text fields, filled by the page builders
HUB_CARD = "hub"


def page(*, path, title, description, crumbs, schema_type, body, kind, robots, version, side="",
         card: str = HUB_CARD) -> str:
    if len(esc(title + SITE_SUFFIX)) > TITLE_MAX or not 50 <= len(esc(description)) <= DESC_MAX:
        raise SystemExit(f"{path}: title/description outside validate.py limits")
    items = [("首頁", "/"), ("專科考試", "/exam")] + crumbs
    image = f"{OG_URL}{card}.png"
    published, modified = page_dates(path, body)
    if kind in STAMPED:
        body = with_updated(body, modified)
    jsonld = [
        {"@context": "https://schema.org", "@type": schema_type, "@id": f"{DOMAIN}{path}#webpage",
         "name": title, "description": description, "url": DOMAIN + path, "inLanguage": "zh-Hant-TW",
         "datePublished": published, "dateModified": modified,
         "image": {"@type": "ImageObject", "url": image, "width": 1200, "height": 630},
         "isPartOf": {"@id": f"{DOMAIN}/#website"}, "publisher": {"@id": f"{DOMAIN}/about#person"},
         "audience": {"@type": "MedicalAudience", "audienceType": ["MedicalResident", "Resident"]},
         "breadcrumb": {"@id": f"{DOMAIN}{path}#breadcrumb"}},
        breadcrumb(items, path),
    ]
    content = f'{crumbs_html(items)}{"" if kind in ("login", "mock") else AUTH_BAR}{body}'
    if side:
        content = f'{side}<div class="ex-content">{content}</div>'
    out = (
        head(title=title, description=description, path=path,
             robots="noindex,nofollow" if EXAM_LOCKED else robots, jsonld=jsonld, version=version,
             image=image)
        + f'<body class="hs-exam" data-exam-page="{kind}">\n'
        + header()
        + f'<main id="main-content" class="ex-main{" ex-has-side" if side else ""} max-w-3xl mx-auto px-5 sm:px-8 pt-10 pb-16">{content}</main>\n'
        + footer()
        + f'<script src="/blog/blog-shared.min.js?v={version}" defer></script>\n'
        + f'<script src="/exam/exam.js?v={version}" defer></script>\n'
        + "</body>\n</html>\n"
    )
    return fullwidth(out)[0]


# Chapter notes key, as on the dermatology exam section (owner request 2026-10-18).
NOTES_LEGEND = (
    # Owner 2026-11-05, as on the dermatology site: the underline is gone because it read
    # too much like the highlight, so only three markers remain.
    '<p class="ex-legend"><span><mark class="ex-key">螢光</mark>＝考過（後附題號）</span>'
    '<span><span class="ex-legend-trap">紅框</span>＝易錯陷阱</span>'
    '<span><span class="ex-num-hl">粗體數字</span>＝門檻值</span></p>'
)

# Filled by exam.js: "已登入題庫 · 登出" when signed in, a login link otherwise.
AUTH_BAR = '<div class="ex-auth" aria-live="polite" hidden></div>'

# Hub disease search (owner request 2026-10-17). exam.js searches the public notes
# (notes-data.json) as the reader types and lists the chapters and paragraphs that
# mention the term; without JavaScript the form falls back to /exam/search?q=.
HUB_SEARCH = (
    '<form class="ex-find" role="search" action="/exam/search" method="get" data-hub-search>'
    '<label class="ex-label" for="ex-find-q">搜尋疾病（全名或縮寫）</label>'
    '<div class="ex-find-row"><input id="ex-find-q" name="q" type="search" class="ex-input" '
    'placeholder="例如 PVRL、Vogt-Koyanagi-Harada、圓錐角膜" autocomplete="off" aria-describedby="ex-find-hint">'
    '<button type="submit" class="ex-cta-btn">找章節</button></div>'
    '<p id="ex-find-hint" class="ex-meta">列出提到這個病的章節與段落，點段落會直接跳到課本重點的那一段。只搜尋課本重點，不含考題。</p>'
    '</form>'
    '<p class="ex-find-status" aria-live="polite"></p>'
    '<div id="ex-find-results" class="ex-find-results"></div>'
)

MODE_BAR = (
    '<div class="ex-toolbar" role="group" aria-label="作答模式">'
    '<button type="button" class="ex-mode" data-mode="quiz" aria-pressed="false">作答模式</button>'
    '<button type="button" class="ex-mode" data-mode="browse" aria-pressed="true">瀏覽模式</button>'
    '<span class="ex-toolbar-hint">作答模式：選完送出才顯示答案與詳解。瀏覽模式：直接顯示答案與詳解。</span>'
    "</div>"
)


# ---------------------------------------------------------------- questions

def ref_label(ref) -> str:
    book, pages = ref
    return f"BCSC {book} p.{pages}"


# doubts.json "cat" values; exam.js DOUBT_CATS shows them with these labels (derm wording).
DOUBT_CAT_LABELS = {
    "outdated": "舊版觀念", "bcsc_silent": "課本未提及", "bcsc_conflict": "說法矛盾",
    "ambiguous": "選項模稜兩可", "typo": "題目誤植",
}
DOUBT_CATS = set(DOUBT_CAT_LABELS)


def cite_meta(ref: dict) -> str:
    parts = [str(ref.get("s") or "").strip(), str(ref.get("y") or "").strip()]
    meta = " ".join(p for p in parts if p)
    return meta + (f" · PMID {ref['pmid']}" if ref.get("pmid") else "")


def login_href(target: str) -> str:
    return "/exam/login?next=" + quote(target, safe="/")


# Owner request 2026-10-18: question citations look like the dermatology exam section
# (chendermatologist.com/exam): the tested phrase carries a soft highlighter and the
# question numbers follow it as small superscript links.
# A citation separated from the highlighted phrase by one punctuation mark moves onto
# the phrase: 「<mark>鐵質線</mark>。{{q:960}}」 -> 「<mark>鐵質線</mark>{{q:960}}。」
LIFT_RE = re.compile(r"(</mark>)([。；，、：）]?)(\{\{q:[0-9,\s]+\}\})")
# Elsewhere a citation after a sentence-ending mark goes before it, footnote style:
# 「上皮增厚。{{q:922}}」 -> 「上皮增厚{{q:922}}。」
STOP_RE = re.compile(r"([。；，、：])(\{\{q:[0-9,\s]+\}\})")
# Tokens that end a cited statement: block tags, line breaks and the citation itself.
CITE_SCAN = re.compile(r"<mark>|\{\{q:[0-9,\s]+\}\}|</?(?:li|p|td|th|ul|ol|h[1-6]|div|table|tr)\b[^>]*>|<br\s*/?>")


def key_marks(fragment: str) -> str:
    """Tag each <mark> that a {{q:...}} citation follows within the same statement
    (no block boundary or earlier citation in between) as a tested fact (class ex-key)."""
    fragment = STOP_RE.sub(r"\2\1", LIFT_RE.sub(r"\1\3\2", fragment))
    cited, pending = set(), []
    for m in CITE_SCAN.finditer(fragment):
        token = m.group(0)
        if token == "<mark>":
            pending.append(m.start())
        elif token.startswith("{{"):
            cited.update(pending)
            pending = []
        else:
            pending = []
    out, pos = [], 0
    for start in sorted(cited):
        out.append(fragment[pos:start])
        out.append('<mark class="ex-key">')
        pos = start + len("<mark>")
    out.append(fragment[pos:])
    return "".join(out)

# Chapter reading rounds (owner 2026-11-02, as on the dermatology exam section): exam.js
# fills this line with the round and how much of the notes has been read.
READING_STATUS = '<p class="ex-reading" id="ex-reading" hidden></p>'


def note_weights(fragment: str) -> str:
    """Give every note <h2> a data-w: the visible characters (no spaces, no question
    labels) up to the next <h2>. exam.js counts a section as read after it has been on
    screen for a time that grows with this weight, and weighs coverage by it."""
    parts = re.split(r"(<h2\b[^>]*>)", fragment)
    for i in range(1, len(parts), 2):
        text = re.sub(r'<sup class="ex-qref">.*?</sup>', "", parts[i + 1], flags=re.S)
        text = html.unescape(re.sub(r"<[^>]+>", "", text))
        weight = max(1, len(re.sub(r"\s+", "", text)))
        parts[i] = parts[i][:-1] + f' data-w="{weight}">'
    return "".join(parts)


def expand_hits(fragment: str, key: str, on_page: set[int], labels: dict | None = None) -> str:
    def repl(m: re.Match) -> str:
        nums = [int(i) for i in re.split(r"\s*,\s*", m.group(1).strip()) if i]
        bad = [i for i in nums if i not in on_page]
        if bad:
            raise SystemExit(f"notes {key}: {{{{q:...}}}} cites questions not on this chapter page: {bad}")
        # Plain labels, not links (owner 2026-10-28): clicking never jumps to the
        # question, signed in or not.
        # A question whose exam year is known also shows the year and its number there; a
        # rewrite shows which paper question's concept it tests.
        tags = " ".join(f"<span>Q{i}" + (f'<small class="ex-qyr">（{labels[str(i)]}）</small>'
                                        if labels and str(i) in labels else "") + "</span>" for i in nums)
        # U+2060 WORD JOINER: the superscript never wraps onto a line of its own.
        return f'⁠<sup class="ex-qref">{tags}</sup>'
    out = re.sub(r"\{\{q:([0-9,\s]+)\}\}", repl, key_marks(fragment))
    if "{{" in out:
        raise SystemExit(f"notes {key}: unexpanded placeholder")
    # Page references to other BCSC sections (「BCSC 8 p.429」) get their own chip colour.
    return out.replace('<span class="ref">BCSC ', '<span class="ref ref-ext">BCSC ')


def wrap_tables(fragment: str) -> str:
    """Each note table scrolls inside its own box (ported from the dermatology exam section,
    2026-11-03), so a wide table never makes the whole note scroll sideways."""
    return re.sub(r"(<table\b[^>]*>.*?</table>)", r'<div class="ex-table-wrap">\1</div>', fragment, flags=re.S)


# ---------------------------------------------------------------- pages

def chapter_page(data: dict, key: str, version: str) -> str:
    ch = data["chapters"][key]
    qs = data["by_chapter"].get(key, [])
    note = data["notes"].get(key)
    zh = chapter_zh(data, key)
    zh_h1 = f' <span class="ex-h1-zh">{esc(zh)}</span>' if zh else ""
    # 圖片與延伸閱讀 sits right after the notes it illustrates and before 本章考點, so the
    # 考點 block still leads straight into the 考題 it points to.
    links = links_html(data["links"].get(key, []))
    side = ""
    if note:
        heads = H2_RE.findall(note)
        toc = "".join(
            f'<li><a href="#{hid}">{esc(html.unescape(re.sub(r"<[^>]+>", "", text)).strip())}</a></li>'
            for hid, text in heads
        )
        # The sticky left outline shows short English labels only (owner 2026-11-02);
        # the inline outline above the notes keeps the full bilingual headings.
        side_toc = "".join(
            f'<li><a href="#{hid}" lang="en">{i}. {esc(data["toc_en"][key][hid])}</a></li>'
            for i, (hid, _) in enumerate(heads, 1)
        )
        concepts_html = chapter_concepts_html(data, key)
        n_concepts = sum(map(len, chapter_concepts(data, key)))
        toc_links = '<li><a href="#links-h">圖片與延伸閱讀</a></li>' if links else ""
        side_links = '<li class="ex-toc-links"><a href="#links-h">圖片與延伸閱讀</a></li>' if links else ""
        toc_cpts = '<li><a href="#cpts-h">本章考點</a></li>' if concepts_html else ""
        side_cpts = (f'<li class="ex-toc-cpts"><a href="#cpts-h">本章考點（{n_concepts} 個）</a></li>'
                     if concepts_html else "")
        toc_html = (f'<nav class="ex-toc" aria-label="章節目錄"><details><summary>章節目錄</summary><ol>{toc_links}{toc}'
                    f'{toc_cpts}<li><a href="#qs-h">考題</a></li></ol></details></nav>') if toc else ""
        # Wide screens: the same list as a sticky left column that follows the reader
        # (like the dermatology exam section); the inline list above serves phones.
        side = (f'<nav class="ex-toc-side" aria-label="本章目錄"><details open><summary>本章目錄</summary>'
                f'<ol>{side_links}{side_toc}{side_cpts}<li class="ex-toc-qs"><a href="#qs-h">考題（{len(qs)} 題）</a></li></ol></details></nav>'
                ) if toc else ""
        notes_html = (f'<section class="ex-notes" aria-labelledby="notes-h"><h2 id="notes-h" class="ex-h2">課本重點整理</h2>{toc_html}'
                      f'<p class="ex-meta">依 BCSC {ch["book"]} 第 {ch["ch"]} 章自行摘要整理，非原文；'
                      f'<span class="ex-ref">p.</span> 標示為原書印刷頁碼。</p>'
                      f"{NOTES_LEGEND}{READING_STATUS}"
                      f'<div class="ex-note">{wrap_tables(note_weights(taxa_html(expand_hits(note, key, {q["n"] for q in qs}, question_labels(data)))))}</div></section>'
                      f"{concepts_html}")
    else:
        notes_html = ('<section class="ex-notes" aria-labelledby="notes-h"><h2 id="notes-h" class="ex-h2">課本重點整理</h2>'
                      '<p class="ex-pending">這一章的重點尚未整理。</p></section>')
    if qs:
        # Questions, answers and explanations are served only to signed-in readers by
        # /api/exam/data; exam.js renders them here (grouped by concept) after login.
        q_html = (f'<div class="ex-qs-tools" hidden>{MODE_BAR}</div>'
                  f'<div id="ex-chapter-qs" class="ex-list" data-chapter="{key}">'
                  f'<p class="ex-locked">本章考題 {len(qs)} 題。<a href="{login_href(f"/exam/{slug(key)}")}">登入</a>'
                  '後可以作答、看答案與詳解。</p></div>')
    else:
        q_html = '<p class="ex-pending">題庫中沒有標到這一章的題目。</p>'
    body = (
        f'<p class="ex-kicker">BCSC {ch["book"]} · {esc(ch["bookTitle"])}</p>'
        f'<h1 class="ex-h1">Ch.{ch["ch"]} {esc(ch["title"])}{zh_h1}</h1>'
        f'<p class="ex-meta">原書 p.{esc(ch["pages"])} · 考題 {len(qs)} 題</p>'
        # Owner 2026-11-05: images and further reading right under the title.
        f"{links}"
        f'<div class="ex-strip" data-progress-chapter="{key}" hidden>'
        f'<label class="ex-check"><input type="checkbox" class="ex-read-box" value="{key}"> 課本已讀完</label>'
        '<span class="ex-strip-text" aria-live="polite"></span>'
        '<a class="ex-strip-link" href="/exam/progress">讀書進度</a></div>'
        f"{notes_html}"
        f'<section aria-labelledby="qs-h"><h2 id="qs-h" class="ex-h2">考題</h2>{q_html}</section>'
    )
    head_label = f"BCSC {ch['book']} Ch.{ch['ch']} "
    room = TITLE_MAX - len(SITE_SUFFIX) - len(head_label) - len("：重點與考題")
    title = head_label + titled_name(zh, ch["title"], room) + "：重點與考題"
    tail = ("的課本重點整理，" if note else "，") + f"以及標到本章的考題 {len(qs)} 題。"
    lead = f"眼科專科醫師考試讀書筆記：BCSC 2025–2026 第 {ch['book']} 冊第 {ch['ch']} 章 "
    room = DESC_MAX - len(lead) - len(tail)
    if zh and len(esc(zh)) + 2 + 8 <= room:
        named = f"{zh}（{fit(ch['title'], room - len(esc(zh)) - 2)}）"
    else:
        named = fit(zh or ch["title"], room)
    desc = lead + named + tail
    OG_CARDS[slug(key)] = {
        "kicker": chapter_label(ch), "title": zh or ch["title"], "subtitle": ch["title"] if zh else "",
        "foot": " · ".join(([f"考題 {len(qs)} 題"] if qs else []) + (["重點整理"] if note else []))}
    return page(path=f"/exam/{slug(key)}", title=title, description=desc,
                crumbs=[(f"BCSC {ch['book']} Ch.{ch['ch']}" + (f" {zh}" if zh else ""), f"/exam/{slug(key)}")],
                schema_type="WebPage", body=body, kind="chapter", version=version, side=side, card=slug(key),
                robots="index,follow,max-image-preview:large" if indexable(key, data) else "noindex,follow")


def titled_name(zh: str, english: str, room: int) -> str:
    """「中文 English」 within room escaped characters: the Chinese name stays whole and the
    English title is shortened, or left out when fewer than 8 characters of it would fit."""
    if not zh:
        return fit(english, room)
    rest = room - len(esc(zh)) - 1
    return f"{zh} {fit(english, rest)}" if rest >= 8 else fit(zh, room)


def hub_page(data: dict, version: str) -> str:
    chapters, by_chapter = data["chapters"], data["by_chapter"]
    # Every chapter with questions is ranked; exam.js shows TOP_N rows at a time
    # ("載入更多"), and without JavaScript the whole table stays visible.
    ranked = sorted(by_chapter.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    peak = len(ranked[0][1]) if ranked else 1
    # Every chapter has notes since 2026-11-04, so the 有重點 badge is gone (owner
    # 2026-11-04); data-notes on the chapter list still tells exam.js which ones do.
    rows = "".join(
        f'<tr data-ch="{k}"><td><a href="/exam/{slug(k)}">BCSC {chapters[k]["book"]} Ch.{chapters[k]["ch"]} {esc(chapters[k]["title"])}</a>'
        f'</td><td class="ex-num">{len(qs)}</td>'
        f'<td class="ex-bar-cell"><span class="ex-bar" style="width:{round(100 * len(qs) / peak)}%"></span></td></tr>'
        for k, qs in ranked
    )
    books_html = []
    totals = {b["book"]: sum(len(by_chapter.get(f"{b['book']}-{c['ch']}", [])) for c in b["chapters"])
              for b in data["books"]}
    most = max(totals.values(), default=0) or 1
    for book in data["books"]:
        items = []
        count = 0
        for ch in book["chapters"]:
            key = f"{book['book']}-{ch['ch']}"
            n = len(by_chapter.get(key, []))
            count += n
            zh = chapter_zh(data, key)
            label = f"Ch.{ch['ch']} {esc(ch['title'])}" + (f' <span class="ex-ch-zh">{esc(zh)}</span>' if zh else "")
            extra = f' <span class="ex-count">{n} 題</span>'
            noted = ' data-notes=""' if key in data["notes"] else ""
            # id: /exam#ch-12-11 opens the closed BCSC 12 list (exam.js revealTarget).
            items.append(f'<li id="ch-{key}" data-ch="{key}"{noted}><a href="/exam/{slug(key)}">{label}</a>{extra}</li>' if n or key in data["notes"]
                         else f'<li class="ex-none">{label}{extra}</li>')
        books_html.append(
            f'<details class="ex-part"><summary><span>BCSC {book["book"]} {esc(book["title"])}</span> '
            f'<span class="ex-count">{count} 題次</span>'
            f'<span class="ex-part-bar" aria-hidden="true"><span style="width:{round(100 * count / most)}%"></span></span>'
            f'</summary><ul class="ex-chapter-list">{"".join(items)}</ul></details>'
        )
    # Owner order 2027-01-02 (D-37), as on the dermatology exam section: search → 考古卷／
    # 模擬考／考點總覽 → the other tools → access note → 繼續閱讀 → chapters → frequency.
    # It replaces the order of 2026-10-18 (tools first).
    body = (
        f'<h1 class="ex-h1">{HUB_TITLE}</h1>'
        f'<p class="ex-lead">依 {esc(REFERENCE)} 章節整理課本重點，並把考題標到每一題考到的所有章節；'
        "讀完一章就能在同一頁快速複習重點與考題。陸續更新中。</p>"
        f"{HUB_SEARCH}"
        '<div class="ex-hub-cards">'
        '<section class="ex-hub-card" aria-labelledby="hub-practice-h"><h2 class="ex-h2" id="hub-practice-h">考古卷</h2>'
        '<p class="ex-meta">從歷屆考題自選 BCSC 冊別與題數，隨機或依題號出題，計時作答、交卷計分。</p>'
        '<a class="ex-cta" href="/exam/practice">自選範圍／隨機出題</a></section>'
        # Owner order 2026-11-10: the mock exam (self-written questions); behind the login
        # with the rest of the exam area since 2026-12-13.
        '<section class="ex-hub-card" aria-labelledby="hub-mock-h"><h2 class="ex-h2" id="hub-mock-h">模擬考</h2>'
        f'<p class="ex-meta">自編 {mock_total(data)} 題單選題，不是歷屆考題；可選冊別、題數與順序，附逐選項詳解。</p>'
        '<a class="ex-cta" href="/exam/mock">開始模擬考</a></section>'
        '<section class="ex-hub-card" aria-labelledby="hub-concepts-h"><h2 class="ex-h2" id="hub-concepts-h">考點總覽</h2>'
        f'<p class="ex-meta">考同一個觀念的考題歸成一個考點，共 {len(data["concept_rows"])} 個，依題數排序，可搜尋、依章節篩選。</p>'
        '<a class="ex-cta" href="/exam/concepts">看考點總覽</a></section></div>'
        '<ul class="ex-tools">'
        '<li><a href="/exam/progress">讀書進度</a></li>'
        '<li><a href="/exam/review">錯題本與 Anki 匯出</a></li>'
        '<li><a href="/exam/login">登入／登出題庫</a></li></ul>'
        '<p class="ex-meta">整個考試區的內容都需要登入；登入後 30 天內不需要再輸入密碼。</p>'
        # 「繼續閱讀」 (as on the dermatology exam section, 2026-11-03): after the search block,
        # before the chapters. Filled by exam.js from this device's saved reading positions;
        # stays hidden without JS, storage or positions.
        '<section class="ex-continue" aria-labelledby="ex-continue-h" hidden></section>'
        '<h2 class="ex-h2">依 BCSC 章節瀏覽</h2>' + "".join(books_html)
        + '<h2 class="ex-h2" id="rank-h">出題頻率：最常考</h2>'
        f'<p class="ex-meta">依題數排序，共 {len(ranked)} 章有考題，先顯示前 {TOP_N} 章；'
        "按表格右下角的「載入更多」再顯示下一批。"
        "一題可能同時考到多章，會計入每一章，所以加總會超過題數。這裡統計的是累計題數。</p>"
        f'<table class="ex-rank" aria-labelledby="rank-h" data-rank-step="{TOP_N}">'
        '<thead><tr><th scope="col">章節</th><th scope="col">題數</th>'
        '<th scope="col"><span class="ex-sr">相對比例</span></th></tr></thead>'
        f"<tbody>{rows}</tbody></table>"
        '<div class="ex-more" hidden><span class="ex-more-status" aria-live="polite"></span>'
        '<button type="button" class="ex-more-btn">載入更多</button></div>'
    )
    OG_CARDS[HUB_CARD] = {"kicker": "眼科專科考試", "title": HUB_TITLE, "subtitle": "BCSC 2025–2026",
                          "foot": f"考題 {len(data['questions'])} 題 · {len(data['notes'])} 章重點整理"}
    desc = ("眼科專科醫師考試讀書筆記：依 BCSC 2025–2026 章節整理課本重點，收錄考題並標註所屬章節，"
            "附疾病搜尋、出題頻率、作答與瀏覽模式、考古卷、自編模擬考、錯題本、讀書進度與 Anki 匯出。")
    return page(path="/exam", title=HUB_TITLE, description=desc, crumbs=[], schema_type="CollectionPage",
                body=body, kind="hub", robots="index,follow,max-image-preview:large", version=version)


def concepts_page(data: dict, version: str) -> str:
    rows = data["concept_rows"]
    used = {k for r in rows for k in r["chapters"]}
    per_ch: dict[str, int] = defaultdict(int)
    for r in rows:
        for k in r["chapters"]:
            per_ch[k] += 1
    groups = []
    for book in data["books"]:
        opts = "".join(
            f'<option value="{k}">{esc(chapter_label(data["chapters"][k]))} {esc(data["chapters"][k]["title"])}'
            f'（{per_ch[k]}）</option>'
            for k in (f"{book['book']}-{ch['ch']}" for ch in book["chapters"]) if k in used)
        if opts:
            groups.append(f'<optgroup label="BCSC {book["book"]} {esc(book["title"])}">{opts}</optgroup>')
    total_q = sum(len(r["qs"]) for r in rows)
    # Without JavaScript the whole list shows (sorted by question count) and the
    # filter form stays hidden; exam.js reveals it, filters, sorts and pages the list
    # CONCEPT_STEP at a time, and mirrors the state in ?kw=&ch=&sort=.
    body = (
        '<p class="ex-kicker">考點</p><h1 class="ex-h1">考點總覽</h1>'
        f'<p class="ex-lead">把考同一個觀念的考題歸成一個考點，共 {len(rows)} 個考點、涵蓋 {total_q} 題，'
        "依題數由多到少排列。點開考點可以看題號與涉及的章節，點章節進入該章的課本重點與考題。</p>"
        '<p class="ex-meta">題號只是編號；考題、答案與詳解需要登入，在各章頁面的「考題」裡。</p>'
        '<form class="ex-cpt-form" role="search" data-concept-filter hidden>'
        '<div class="ex-cpt-field ex-cpt-kw"><label class="ex-label" for="cpt-kw">關鍵字</label>'
        '<input id="cpt-kw" name="kw" type="search" class="ex-input" placeholder="例如 HIV、青光眼、Q120" autocomplete="off"></div>'
        '<div class="ex-cpt-field"><label class="ex-label" for="cpt-ch">章節</label>'
        f'<select id="cpt-ch" name="ch" class="ex-select"><option value="">全部章節</option>{"".join(groups)}</select></div>'
        '<div class="ex-cpt-field"><label class="ex-label" for="cpt-sort">排序</label>'
        '<select id="cpt-sort" name="sort" class="ex-select"><option value="count">依題數</option>'
        '<option value="chapter">依章節</option></select></div></form>'
        '<p class="ex-cpt-status" aria-live="polite"></p>'
        f'<div id="ex-cpt-all" class="ex-cpt-list" data-cpt-step="{CONCEPT_STEP}">'
        f'{"".join(concept_html(r, data, prefix="") for r in rows)}</div>'
        '<p class="ex-pending ex-cpt-empty" hidden>沒有符合的考點。</p>'
        '<div class="ex-more" data-cpt-more hidden><span class="ex-more-status" aria-live="polite"></span>'
        '<button type="button" class="ex-more-btn">載入更多</button></div>'
    )
    return page(path="/exam/concepts", title="考點總覽",
                description=f"眼科專科醫師考試讀書筆記的考點總覽：把考同一觀念的考題歸成 {len(rows)} 個考點，"
                            "依題數排序，可用關鍵字搜尋、依 BCSC 章節篩選，並連到各章課本重點。",
                crumbs=[("考點總覽", "/exam/concepts")], schema_type="CollectionPage", body=body,
                kind="concepts", robots="noindex,follow", version=version)


def practice_page(data: dict, version: str) -> str:
    per_book = defaultdict(int)
    for q in data["questions"]:
        for b in {data["chapters"][k]["book"] for k in data["tags"][str(q["n"])]["ch"]}:
            per_book[b] += 1
    boxes = "".join(
        f'<label class="ex-check"><input type="checkbox" name="ex-book" value="{b["book"]}" checked> '
        f'BCSC {b["book"]} <span class="ex-count">（{per_book.get(b["book"], 0)} 題）</span></label>'
        for b in data["books"]
    )
    body = (
        '<p class="ex-kicker">考古卷</p><h1 class="ex-h1">自選範圍／隨機出題</h1>'
        '<p class="ex-meta">一題考到多冊時，勾選其中任一冊就會被抽到。</p>'
        '<form class="ex-practice-form" data-practice-form>'
        '<fieldset class="ex-fieldset"><legend>出題範圍（BCSC 冊別）</legend>'
        f'<div class="ex-checks">{boxes}</div>'
        '<div class="ex-toolbar"><button type="button" class="ex-books-all">全選</button>'
        '<button type="button" class="ex-books-none">全不選</button></div></fieldset>'
        '<fieldset class="ex-fieldset"><legend>題數</legend>'
        '<select name="ex-count" class="ex-select" aria-label="題數">'
        '<option value="10">10 題</option><option value="25">25 題</option><option value="50" selected>50 題</option>'
        '<option value="100">100 題</option><option value="0">全部</option></select></fieldset>'
        '<fieldset class="ex-fieldset"><legend>出題順序</legend>'
        '<label class="ex-check"><input type="radio" name="ex-order" value="random" checked> 隨機</label>'
        '<label class="ex-check"><input type="radio" name="ex-order" value="number"> 依題號</label></fieldset>'
        '<div class="ex-toolbar"><button type="button" class="ex-build">產生試卷並開始計時</button>'
        '<span class="ex-build-note" aria-live="polite"></span></div></form>'
        '<div class="ex-exam-bar" data-exam-bar hidden>'
        '<span class="ex-timer" aria-live="off">00:00</span>'
        '<button type="button" class="ex-finish">交卷並計分</button>'
        '<button type="button" class="ex-discard" hidden>放棄這份試卷</button>'
        '<span class="ex-score" aria-live="polite"></span></div>'
        '<div id="ex-practice-list" class="ex-list">'
        '<p class="ex-pending">選好範圍、題數與順序後按「產生試卷」。這個功能需要啟用 JavaScript。</p></div>'
    )
    return page(path="/exam/practice", title="眼科專科考試考古卷：自選範圍與隨機出題",
                description="眼科專科醫師考試考古卷：從考題中自選 BCSC 冊別與題數，隨機或依題號出題，計時作答、交卷計分，並對照答案與 BCSC 詳解。",
                crumbs=[("考古卷", "/exam/practice")], schema_type="WebPage", body=body, kind="practice",
                robots="noindex,follow", version=version)


# ---------------------------------------------------------------- mock exam page
# /exam/mock is public and complete without the API: every question of the mock bank, its
# answer and its explanation are in the page, in a pool the stylesheet hides.
# Owner order 2026-11-11: the reader picks how many questions and the order, as on the
# past-paper page (自選／隨機出題), instead of reading four fixed papers. exam.js initMock
# moves the cards drawn from the pool into the paper and keeps the timer, the grading and
# the saved paper; the stylesheet keeps the explanations closed until the paper is handed
# in. A browser without scripting cannot draw a paper, so it shows the whole pool with the
# explanations (@media (scripting:none)). The cards use their own classes (ex-mq, ex-mopt)
# so nothing written for the signed-in bank cards (quiz/browse mode, answer storage, the
# public-output guard in build()) applies to them.
MOCK_SIZES = (10, 25, 50, 100, 200)   # the paper sizes offered, besides the whole bank
MOCK_SIZE = 50                   # the size selected when the page opens


def mock_card(data: dict, q: dict, no: int, paper: str) -> str:
    """One question. `no` is its place in the bank: the number a reader without scripting
    sees (exam.js renumbers the cards of a paper). `paper` is the id of the fixed paper the
    question was published in; exam.js needs it to carry over an attempt saved under it."""
    chapter = data["chapters"][q["ch"]]
    qid = esc(q["id"])
    options = "".join(
        f'<label class="ex-mopt" data-key="{key}"><input type="radio" name="mq-{qid}" value="{key}">'
        f'<span class="ex-opt-key">{key}</span><span class="ex-opt-text">{rich(text)}</span></label>'
        for key, text in q["options"].items()
    )
    items = "".join(
        f'<li class="{"ex-ok" if it["answer"] else "ex-no"}"><span class="ex-item-key">{it["key"]}</span>'
        f'<span class="ex-item-label">{esc(it["label"])}</span><span class="ex-item-text">{rich(it["text"])}</span>'
        '<span class="ex-item-refs">'
        + "".join(f'<span class="ex-ref">{esc(ref_label(ref))}</span>' for ref in it["refs"])
        + "</span></li>"
        for it in q["items"]
    )
    # The chapter is named only inside the explanation, so it is no hint while answering.
    name = f'{chapter_label(chapter)} {esc(chapter["title"])}'
    key = q["ch"]
    if data["by_chapter"].get(key) or key in data["notes"]:
        name = f'<a href="/exam/{slug(key)}">{name}</a>'
    return (
        f'<div class="ex-mq" id="mq-{qid}" data-mq="{qid}" data-paper="{esc(paper)}" '
        f'data-book="{chapter["book"]}" data-answer="{q["answer"]}">'
        f'<div class="ex-q-head"><span class="ex-q-no">第 {no} 題</span></div>'
        f'<p class="ex-stem">{rich(q["stem"])}</p>'
        f'<fieldset class="ex-opts"><legend class="ex-sr">第 {no} 題的選項</legend>{options}</fieldset>'
        '<p class="ex-mq-result"></p>'
        '<details class="ex-mq-exp"><summary>答案與詳解</summary>'
        f'<p class="ex-answer">答案：<strong>{q["answer"]}</strong></p>'
        f'<p class="ex-summary">{rich(q["summary"])}</p>'
        f'<ul class="ex-items">{items}</ul>'
        f'<p class="ex-meta">出題章節：{name}</p></details></div>'
    )


def mock_page(data: dict, version: str) -> str:
    rows = [(paper["id"], q) for paper in data["mock"] for q in paper["questions"]]
    total = len(rows)
    per_book = defaultdict(int)
    for _, q in rows:
        per_book[data["chapters"][q["ch"]]["book"]] += 1
    books = set(per_book)
    cards = "".join(mock_card(data, q, n, paper) for n, (paper, q) in enumerate(rows, 1))
    sizes = "".join(
        f'<option value="{n}"{" selected" if n == MOCK_SIZE else ""}>{n} 題</option>'
        for n in MOCK_SIZES if n < total
    ) + f'<option value="0">全部（{total} 題）</option>'
    # One row for every book in the bank; exam.js fills in the counts of the paper drawn
    # and hides the books it has no question from.
    table = "".join(
        f'<tr data-book="{b["book"]}"><th scope="row">BCSC {b["book"]} {esc(b["title"])}</th>'
        '<td class="ex-num" data-total></td><td class="ex-num" data-right></td></tr>'
        for b in data["books"] if b["book"] in books
    )
    # The reader may draw from some books only (owner 2026-12-01), and may leave out the
    # questions drawn into earlier papers on this device; exam.js keeps that record.
    boxes = "".join(
        f'<label class="ex-check"><input type="checkbox" name="ex-book" value="{b["book"]}" checked> '
        f'BCSC {b["book"]} <span class="ex-count">（{per_book[b["book"]]} 題）</span></label>'
        for b in data["books"] if b["book"] in books
    )
    body = (
        '<p class="ex-kicker">模擬考</p><h1 class="ex-h1">自選題數／隨機出題</h1>'
        f'<p class="ex-lead">題庫共 {total} 題單選題，由本站依考題在各冊的比例、題型與深度自編；'
        f"每一題都依 {esc(REFERENCE)} 的課本內容出題，並附逐選項詳解與課本頁碼。</p>"
        '<p class="ex-meta">這些是自編的練習題，不是歷屆考題；歷屆考題在<a href="/exam/practice">考古卷</a>。'
        "題目與詳解仍會修訂。</p>"
        '<p class="ex-meta ex-mock-how">選好冊別、題數與順序後按「產生試卷並開始計時」，就從題庫抽題並開始計時，'
        "只計算這一頁顯示在畫面上的時間；交卷後顯示得分、各題的答案與詳解。"
        "勾選「避開已抽過的題目」時，只從這台裝置還沒抽過的題目出題。"
        "試卷與作答內容只存在這台裝置的瀏覽器裡，中途離開再回來可以接著作答。</p>"
        '<p class="ex-meta ex-mock-nojs">瀏覽器沒有啟用 JavaScript 時不能出題、計時與計分；'
        "下面列出題庫的全部題目，各題的答案與詳解可以直接展開來看。</p>"
        '<form class="ex-practice-form ex-mock-form" data-mock-form>'
        '<fieldset class="ex-fieldset"><legend>出題範圍（BCSC 冊別）</legend>'
        f'<div class="ex-checks">{boxes}</div>'
        '<div class="ex-toolbar"><button type="button" class="ex-books-all">全選</button>'
        '<button type="button" class="ex-books-none">全不選</button></div></fieldset>'
        '<fieldset class="ex-fieldset"><legend>題數</legend>'
        f'<select name="ex-count" class="ex-select" aria-label="題數">{sizes}</select></fieldset>'
        '<fieldset class="ex-fieldset"><legend>出題順序</legend>'
        '<label class="ex-check"><input type="radio" name="ex-order" value="random" checked> 隨機</label>'
        '<label class="ex-check"><input type="radio" name="ex-order" value="number"> 依序（從題庫第 1 題起）</label></fieldset>'
        '<fieldset class="ex-fieldset"><legend>已抽過的題目</legend>'
        '<label class="ex-check"><input type="checkbox" name="ex-fresh"> 避開已抽過的題目</label>'
        '<p class="ex-meta ex-mock-seen" aria-live="polite"></p>'
        '<div class="ex-toolbar"><button type="button" class="ex-seen-clear">清除抽題紀錄</button></div></fieldset>'
        '<div class="ex-toolbar"><button type="button" class="ex-build">產生試卷並開始計時</button>'
        '<span class="ex-build-note" aria-live="polite"></span></div></form>'
        '<div class="ex-exam-bar ex-mock-bar" data-mock-bar hidden>'
        '<span class="ex-timer" aria-live="off">00:00</span>'
        '<span class="ex-mock-count"></span>'
        '<button type="button" class="ex-mock-finish" disabled>交卷並計分</button>'
        '<button type="button" class="ex-mock-reset">放棄這份試卷</button>'
        '<span class="ex-score" aria-live="polite"></span></div>'
        '<section class="ex-mock-result" data-mock-result aria-labelledby="ex-mock-result-h" hidden>'
        '<h2 class="ex-h2" id="ex-mock-result-h" tabindex="-1">成績</h2>'
        '<p class="ex-mock-total"></p>'
        '<table class="ex-rank ex-mock-table"><thead><tr><th scope="col">冊別</th><th scope="col">題數</th>'
        f'<th scope="col">答對</th></tr></thead><tbody>{table}</tbody></table>'
        '<p class="ex-meta ex-mock-missed"></p></section>'
        '<div class="ex-list ex-mock-list" data-mock-list>'
        '<p class="ex-pending">選好題數與順序後按「產生試卷並開始計時」。這個功能需要啟用 JavaScript。</p></div>'
        '<section class="ex-mock-pool" aria-labelledby="ex-mock-pool-h">'
        f'<h2 class="ex-h2" id="ex-mock-pool-h">題庫的全部題目（{total} 題）</h2>'
        f'<div class="ex-list" data-mock-pool>{cards}</div></section>'
    )
    return page(path="/exam/mock", title=f"眼科專科考試模擬考：自編 {total} 題，自選題數與順序",
                description=f"眼科專科醫師考試模擬考：依考題在各冊的比例、題型與深度自編 {total} 題單選題，"
                            "可自選題數、隨機或依序出題，計時作答、交卷計分，並對照逐選項詳解與 BCSC 2025–2026 課本頁碼。",
                crumbs=[("模擬考", "/exam/mock")], schema_type="WebPage", body=body, kind="mock",
                # Indexed and in the sitemap: the owner read the pilot (2026-11-10) and said
                # the questions that follow may be indexed too.
                robots="index,follow,max-image-preview:large", version=version)


def review_page(version: str) -> str:
    body = (
        '<p class="ex-kicker">複習工具</p><h1 class="ex-h1">錯題本與 Anki 匯出</h1>'
        '<p class="ex-meta">在作答模式答錯的題目會自動記在這台裝置的瀏覽器裡（不同電腦或手機不會同步）。答對後可以把題目移出錯題本。</p>'
        '<div class="ex-toolbar"><button type="button" class="ex-anki" data-scope="wrong">錯題匯出 Anki（CSV）</button>'
        '<button type="button" class="ex-anki" data-scope="answered">已整理題目匯出 Anki（CSV）</button>'
        '<button type="button" class="ex-clear-wrong">清空錯題本</button></div>'
        '<p class="ex-meta">Anki 匯入：檔案 → 匯入，欄位分隔選逗號，第一欄為正面、第二欄為背面，並勾選「允許在欄位中使用 HTML」。</p>'
        f"{MODE_BAR}"
        '<div id="ex-review-list" class="ex-list"><p class="ex-pending">目前沒有錯題，或瀏覽器停用了 JavaScript。</p></div>'
    )
    return page(path="/exam/review", title="眼科專科考試錯題本與 Anki 匯出",
                description="眼科專科醫師考試讀書筆記的錯題本：集中重練作答模式答錯的考題，並可把題目與詳解匯出成 Anki 卡片。",
                crumbs=[("錯題本", "/exam/review")], schema_type="WebPage", body=body, kind="review",
                robots="noindex,follow", version=version)


def progress_page(version: str) -> str:
    body = (
        '<p class="ex-kicker">複習工具</p><h1 class="ex-h1">讀書進度</h1>'
        '<p class="ex-meta">依 BCSC 章節統計已作答題數、正確率與最後讀的日期，並可勾選「課本已讀完」。'
        '正確率以每題最近一次作答計算；作答紀錄只存在這台裝置的瀏覽器裡（不同電腦或手機不會同步）。</p>'
        '<p class="ex-meta">「重點閱讀」欄記錄各章重點整理讀了幾次：每一段在畫面上停留夠久才算讀過，'
        '讀過約 75% 算讀完一次（✓ 後面是次數），之後從 0% 開始下一輪；同樣只存在這台裝置。'
        '讀完過的章節在考試區首頁也會打勾。</p>'
        # Sort order for the chapters in each book table (as on the dermatology exam
        # section, 2026-11-03); exam.js shows the bar, enables it and remembers the choice.
        '<p class="ex-warn ex-prog-store" role="status" hidden></p>'
        '<div class="ex-toolbar ex-prog-bar" hidden>'
        '<label class="ex-check">排序 <select class="ex-select ex-progress-sort" aria-label="章節排序" aria-controls="ex-progress" disabled>'
        '<option value="order">章節順序</option><option value="todo">尚未作答優先</option>'
        '<option value="low">正確率低優先</option><option value="reading">閱讀進度低優先</option></select></label></div>'
        '<div id="ex-progress" class="ex-list"><p class="ex-pending">進度載入中；這個功能需要啟用 JavaScript。</p></div>'
        '<div class="ex-toolbar"><button type="button" class="ex-clear-progress">清除作答紀錄</button></div>'
    )
    return page(path="/exam/progress", title="眼科專科考試讀書進度：各章作答與正確率",
                description="眼科專科醫師考試讀書筆記的讀書進度：依 BCSC 章節顯示已作答題數、正確率與最後讀的日期，標記課本已讀完的章節，找出需要優先複習的章節。",
                crumbs=[("讀書進度", "/exam/progress")], schema_type="WebPage", body=body, kind="progress",
                robots="noindex,follow", version=version)


# Owner order 2026-12-13: the whole exam area is behind this page; the wording of the
# request (請輸入密碼，或是寄信 … 詢問詳情) is the owner's.
EXAM_CONTACT = "f94001115@gmail.com"


def login_page(version: str) -> str:
    body = (
        '<p class="ex-kicker">考試區登入</p><h1 class="ex-h1">登入考試區</h1>'
        f'<p class="ex-lead ex-login-ask">請輸入密碼，或是寄信 <a href="mailto:{EXAM_CONTACT}">{EXAM_CONTACT}</a> 詢問詳情。</p>'
        '<p class="ex-meta">考試區的課本重點、考題、答案與詳解及模擬考都需要登入才能看。登入後 30 天內不需要再輸入密碼。</p>'
        '<p class="ex-login-msg" role="alert" hidden></p>'
        '<form class="ex-login" method="post" action="/api/exam/login">'
        '<input type="hidden" name="next" value="/exam">'
        '<label class="ex-label" for="ex-password">密碼</label>'
        '<input id="ex-password" name="password" type="password" class="ex-input" autocomplete="current-password" required>'
        '<button type="submit" class="ex-cta-btn">登入</button></form>'
        '<form class="ex-logout" method="post" action="/api/exam/logout">'
        '<button type="submit" class="ex-link-btn">登出這台裝置</button></form>'
    )
    return page(path="/exam/login", title="眼科專科考試區登入",
                description="眼科專科醫師考試讀書筆記的登入頁：請輸入密碼登入，登入後可以看各章課本重點、考題、答案與詳解及模擬考。",
                crumbs=[("登入", "/exam/login")], schema_type="WebPage", body=body, kind="login",
                robots="noindex,nofollow", version=version)


def search_page(version: str) -> str:
    body = (
        '<p class="ex-kicker">搜尋</p><h1 class="ex-h1">搜尋課本重點與考題</h1>'
        '<form class="ex-search" role="search" data-search-form>'
        '<label class="ex-sr" for="ex-q">關鍵字</label>'
        '<input id="ex-q" name="q" type="search" class="ex-input" placeholder="例如 HLA-B*1502、AREDS2、Protocol T" autocomplete="off">'
        '<button type="submit" class="ex-cta-btn">搜尋</button></form>'
        '<p class="ex-meta">搜尋各章重點整理；登入後也會搜尋題幹、選項與詳解。英文不分大小寫，多個關鍵字以空白分隔（需全部符合）。</p>'
        '<div id="ex-search-results" class="ex-list" aria-live="polite"></div>'
    )
    return page(path="/exam/search", title="搜尋眼科專科考試重點與考題",
                description="在眼科專科醫師考試讀書筆記中搜尋關鍵字，例如藥名、試驗名稱或基因，同時找出相關的 BCSC 課本重點整理與考題詳解。",
                crumbs=[("搜尋", "/exam/search")], schema_type="WebPage", body=body, kind="search",
                robots="noindex,follow", version=version)


def note_text(fragment: str) -> list[dict]:
    """Split a notes fragment into searchable paragraphs keyed by their section heading."""
    """Paragraph i (0-based) is the note element with id "np-<i+1>" (see anchor_notes)."""
    out, heading = [], ""
    for m in PARA_RE.finditer(fragment):
        tag, attrs, inner = m.groups()
        found = re.search(r'\sid="([^"]+)"', attrs)
        text = para_text(inner)
        if tag == "h2":
            heading = found.group(1) if found else ""
        if text and tag in ("li", "p", "td"):
            if not found or found.group(1) != f"np-{len(out) + 1}":
                raise SystemExit("notes: paragraph ids are out of step with the search index")
            out.append({"h": heading, "t": text})
    return out


def note_sections(fragment: str) -> dict[str, str]:
    """h2 id -> plain heading text, for labelling search hits with their section."""
    return {hid: html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
            for hid, text in re.findall(r'<h2[^>]*\sid="([^"]+)"[^>]*>(.*?)</h2>', fragment, re.S)}


def notes_data(data: dict) -> dict:
    """Public: chapter labels, note text for search, and question→chapter numbers for progress.
    Each chapter carries its question count ("q", so the hub search can tell which chapters
    have a page), when it has notes, its section titles ("secs") and, when it has one, its
    Chinese name ("zh", shown after the English title in hub search results)."""
    chapters = {}
    for k, c in data["chapters"].items():
        chapters[k] = {"label": f"BCSC {c['book']} Ch.{c['ch']}", "title": c["title"],
                       "q": len(data["by_chapter"].get(k, []))}
        if k in data["notes"]:
            chapters[k]["secs"] = note_sections(data["notes"][k])
        if chapter_zh(data, k):
            chapters[k]["zh"] = chapter_zh(data, k)
    notes = {k: note_text(v) for k, v in data["notes"].items()}
    books = {str(b["book"]): b["title"] for b in data["books"]}
    qs = [[q["n"], data["tags"][str(q["n"])]["ch"]] for q in data["questions"] if str(q["n"]) in data["explanations"]]
    return {"chapters": chapters, "notes": notes, "books": books, "qs": qs, "taxa": TAXON_RE.pattern,
            "find": search_index(data)}


# ---------------------------------------------------------------- hub search ranking
# Ported from the dermatology exam section (owner request 2026-11-03). Each chapter page
# and each note section (h2) gets the names a reader would type: the h2 itself (primary),
# h3 headings, the first cell of each table row, and English <strong>/<em> terms.
# "Full name（ABBR）", "ABBR（full name）" and "English（中文）" anywhere in the notes build
# a glossary, so an abbreviation also finds sections that only spell the name out (and
# the reverse), and an English name also finds its Chinese name. exam.js ranks:
# exact abbreviation > exact name > prefix > word start > substring.
TAG = re.compile(r"<[^>]+>")
BLOCK_TAG = re.compile(r"</?(?:p|li|ul|ol|td|th|tr|thead|tbody|table|h[1-6]|div|br)\b[^>]*>")
CJK = re.compile(r"[㐀-鿿]")
LATIN = re.compile(r"[A-Za-z]")
PAREN = re.compile(r"[（(]([^（）()]*)[）)]")
H2_SECTION = re.compile(r'<h2\b[^>]*\sid="([^"]+)"[^>]*>(.*?)</h2>(.*?)(?=<h2\b|\Z)', re.S)
NAME_SOURCES = (
    ("h3", re.compile(r"<h[34]\b[^>]*>(.*?)</h[34]>", re.S)),
    ("cell", re.compile(r"<tr\b[^>]*>\s*<td\b[^>]*>(.*?)</td>", re.S)),
    ("term", re.compile(r"<(?:strong|em)\b[^>]*>(.*?)</(?:strong|em)>", re.S)),
)
HEAD_NUMBER = re.compile(r"^\s*(?:\d+|[一二三四五六七八九十百]+)[.)、．]\s*")
# Separators between several names in one heading: 「AZOOR、AMN、AIM」,
# 「Vogt-Koyanagi-Harada disease 與 Sympathetic ophthalmia」, 「Uveitis masquerade：…」.
NAME_SPLIT = re.compile(r"[，,、：:；;。]|\s*(?:與|以及|及|和|包括|合併|對比|vs\.?)\s*")


def plain(fragment: str) -> str:
    text = re.sub(r"\{\{q:[^}]*\}\}", "", fragment)
    text = BLOCK_TAG.sub(" ", text)   # 「…gland</td><td>Lens」 must not read 「glandLens」
    return re.sub(r"\s+", " ", html.unescape(TAG.sub("", text))).strip()


def is_abbr(text: str) -> bool:
    """PVRL, VKH, MEWDS, IgG4, HLA-B27 — short tokens that are mostly capitals."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9\-]{1,9}", text):
        return False
    letters = [c for c in text if c.isalpha()]
    caps = sum(c.isupper() for c in letters)
    return caps >= 2 and caps * 2 >= len(letters)


def long_form(abbr: str, before: str) -> str | None:
    """Schwartz-Hearst: the shortest run of words ending at `before` whose letters spell ABBR."""
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-]*", re.split(r"[^A-Za-z0-9'\- ]", before)[-1])
    letters = [c.lower() for c in abbr if c.isalnum()]
    if not words or not letters:
        return None
    words = words[-min(len(letters) + 5, len(letters) * 2):]
    text = " ".join(words)
    si, li = len(text) - 1, len(letters) - 1
    while li >= 0:
        ch = letters[li]
        while si >= 0 and (text[si].lower() != ch or (li == 0 and si > 0 and text[si - 1].isalnum())):
            si -= 1
        if si < 0:
            return None
        si -= 1
        li -= 1
    found = text[text.rfind(" ", 0, si + 1) + 1:]
    if found.lower() == abbr.lower() or len(found) <= len(abbr):
        return None
    return found


def usable(part: str) -> bool:
    return (2 <= len(part) <= 80 and not re.fullmatch(r"(?:p\.|Table|Fig|Box).*|[\d\s.,\-–+%≥≤<>=/×]+", part)
            and bool(LATIN.search(part) or CJK.search(part)))


def split_name(raw: str) -> tuple[list[str], list[str], list[tuple[str, str]]]:
    """'六、Multifocal choroiditis（MFC，多灶性脈絡膜炎），包括 PIC' -> names
    [Multifocal choroiditis, 多灶性脈絡膜炎], abbrs [MFC, PIC], pairs
    [(Multifocal choroiditis, MFC), (Multifocal choroiditis, 多灶性脈絡膜炎)]: a name with
    the abbreviation or the other-language name given in brackets right after it."""
    text = HEAD_NUMBER.sub("", plain(raw)).strip(" ：:;；，,。")
    names, abbrs, pairs = [], [], []

    def add(part: str) -> None:
        part = part.strip(" ：:;；，,。.")
        if not usable(part):
            return
        if is_abbr(part):
            abbrs.append(part)
        elif not (CJK.search(part) and (re.search(r"[，。；！？]", part) or
                                        (not LATIN.search(part) and re.search(r"\d", part)))):
            names.append(part)
        if CJK.search(part) and LATIN.search(part):
            # 「PVRL 的診斷」, 「其他 anticytokine agents」: the English inside is a name too.
            for run in re.findall(r"[A-Za-z][A-Za-z0-9'\-]*(?: [A-Za-z0-9][A-Za-z0-9'\-]*)*", part):
                if is_abbr(run):
                    abbrs.append(run)
                elif len(run) >= 4 and usable(run):
                    names.append(run)

    at = 0
    for m in PAREN.finditer(text):
        head = NAME_SPLIT.split(text[at:m.start()])[-1].strip()
        for seg in NAME_SPLIT.split(text[at:m.start()]):
            add(seg)
        inner = [p.strip() for p in re.split(r"[，,、；;/]", m.group(1)) if p.strip()]
        for part in inner:
            add(part)
        head_abbr = is_abbr(head)
        for part in inner:
            if not usable(part):
                continue
            if is_abbr(part) and not head_abbr and LATIN.search(head) and long_form(part, head):
                pairs.append((long_form(part, head) or head, part))
            elif head_abbr and LATIN.search(part) and not CJK.search(part) and long_form(head, part):
                pairs.append((part, head))
            elif CJK.search(part) and not LATIN.search(part) and LATIN.search(head) and not CJK.search(head):
                pairs.append((head, part))
        at = m.end()
    for seg in NAME_SPLIT.split(text[at:]):
        add(seg)
    return names, abbrs, pairs


def prose_pairs(text: str) -> list[tuple[str, str]]:
    """'…primary vitreoretinal lymphoma（PVRL，原發性…）' anywhere in a section -> (full name, PVRL).
    English–Chinese pairs come only from names (headings, table first cells, bold terms):
    in running text the words before 「（中文）」 are often not the whole name."""
    pairs = []
    for m in PAREN.finditer(text):
        before = text[max(0, m.start() - 160):m.start()]
        for part in re.split(r"[，,、；;]", m.group(1)):
            part = part.strip()
            if is_abbr(part):
                full = long_form(part, before)
                if full:
                    pairs.append((full, part))
    return pairs


def name_key(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\-‐–—_/]", " ", text.lower())).strip()


def gloss_key(text: str) -> str:
    """name_key without plural -s, so 'White dot syndromes' and '… syndrome' meet."""
    return re.sub(r"(?<=[a-z]{3})s\b", "", name_key(text))


class Terms:
    """Names and abbreviations of one index entry, de-duplicated in first-seen order."""

    def __init__(self) -> None:
        self.names: list[str] = []
        self.abbrs: list[str] = []
        self.seen: set[str] = set()

    def add(self, names=(), abbrs=()) -> None:
        for target, items in ((self.names, names), (self.abbrs, abbrs)):
            for item in items:
                key = name_key(item)
                if key and key not in self.seen:
                    self.seen.add(key)
                    target.append(item)


def search_index(data: dict) -> dict:
    """Hub search entries: [chapter, section id ("" = chapter page), section title, names,
    abbreviations, n primary names, n primary abbreviations]. Primary terms come from the
    section's own h2 (or the chapter title) and rank above terms found inside the section."""
    chapters = data["chapters"]
    pages = [k for k in chapters if data["by_chapter"].get(k) or k in data["notes"]]
    abbr_of: dict[str, set[str]] = defaultdict(set)     # gloss_key(full name) -> abbreviations
    full_of: dict[str, list[str]] = defaultdict(list)   # abbreviation -> full names
    zh_of: dict[str, list[str]] = defaultdict(list)     # gloss_key(English or abbr) -> Chinese names
    en_of: dict[str, list[str]] = defaultdict(list)     # Chinese name -> English names
    raw_sections = []
    h3_chapters: dict[str, set[str]] = defaultdict(set)
    for key in pages:
        for sid, heading, body in H2_SECTION.findall(data["notes"].get(key) or ""):
            found = []
            for kind, pattern in NAME_SOURCES:
                for m in pattern.finditer(body):
                    names, abbrs, pairs = split_name(m.group(1))
                    if kind == "term":   # bold prose: only English terms and their brackets
                        names = [n for n in names if LATIN.search(n) or pairs]
                    if kind != "h3":     # mixed 「常見於 posterior uveitis」 is a phrase, not a name
                        names = [n for n in names if not (CJK.search(n) and LATIN.search(n))]
                    if kind in ("h3", "cell"):
                        for n in names:
                            h3_chapters[name_key(n)].add(key)
                    found.append((kind, names, abbrs, pairs))
            raw_sections.append((key, sid, heading, body, found))

    def learn(full: str, other: str) -> None:
        if CJK.search(other):
            if other not in zh_of[gloss_key(full)]:
                zh_of[gloss_key(full)].append(other)
            if full not in en_of[other]:
                en_of[other].append(full)
        else:
            abbr_of[gloss_key(full)].add(other)
            if full not in full_of[other]:
                full_of[other].append(full)

    sections = []
    for key, sid, heading, body, found in raw_sections:
        terms = Terms()
        names, abbrs, pairs = split_name(heading)
        terms.add(names, abbrs)
        primary = (len(terms.names), len(terms.abbrs))
        for kind, got_names, got_abbrs, got_pairs in found:
            # Subheadings and row labels such as 「治療」「易錯陷阱」「Treatment」 recur in
            # many chapters: not a name (a several-word English name always counts).
            if kind in ("h3", "cell"):
                got_names = [n for n in got_names if len(h3_chapters[name_key(n)]) < 4
                             or (not CJK.search(n) and " " in n.strip() and kind == "cell")]
            terms.add(got_names, got_abbrs)
            pairs += got_pairs
        for full, other in pairs + prose_pairs(plain(body)):
            learn(full, other)
            if not CJK.search(other):
                terms.add([full], [other])
        sections.append((key, sid, HEAD_NUMBER.sub("", plain(heading)), terms, primary))

    # Multi-word names only: a one-word long form (「magnification」 for MT) is too loose.
    fulls = sorted((f for f in abbr_of if len(f) >= 6 and " " in f), key=lambda f: (-len(f), f))
    known = (re.compile(r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, fulls)) + r")(?![a-z0-9])")
             if fulls else None)

    def glossary_abbrs(texts) -> list[str]:
        """An abbreviation defined anywhere also finds names that only spell it out."""
        out = []
        for text in texts:
            for m in (known.finditer(gloss_key(text)) if known else ()):
                out.extend(sorted(abbr_of[m.group(0)]))
        return out

    def glossary_fulls(abbrs) -> list[str]:
        """…and a full name finds sections that only use the abbreviation."""
        return [f for a in abbrs for f in full_of.get(a, [])[:2]]

    def other_language(texts) -> list[str]:
        """Chinese names the notes give for exactly this English name (or abbreviation), and the
        English names of a Chinese one when the notes use it for at most two of them."""
        out = []
        for text in texts:
            if CJK.search(text) and not LATIN.search(text):
                if len(en_of.get(text, [])) <= 2:
                    out.extend(en_of.get(text, []))
            else:
                out.extend(zh_of.get(gloss_key(text), [])[:3])
        return out

    entries = []
    for key in pages:
        title = chapters[key]["title"]
        terms = Terms()
        # Titles such as 「…of the Conjunctiva, Cornea, and Sclera」 are one name; only an
        # abbreviation in brackets is split off.
        terms.add([title], split_name(title)[1])
        # Chinese chapter names (chapter_zh.json) are names of the chapter page too.
        terms.add(data.get("zh", {}).get(key, []))
        terms.add(other_language(terms.names + terms.abbrs), glossary_abbrs(terms.names))
        primary = (len(terms.names), len(terms.abbrs))
        entries.append([key, "", "", terms.names, terms.abbrs, *primary])
    for key, sid, heading, terms, primary in sections:
        own_names, own_abbrs = terms.names[:primary[0]], terms.abbrs[:primary[1]]
        extra_names = other_language(own_names + own_abbrs) + glossary_fulls(own_abbrs)
        extra_abbrs = glossary_abbrs(own_names)
        # Glossary names of the heading itself rank as the heading, even when the
        # section also mentions them further down.
        rest = Terms()
        rest.seen = {name_key(t) for t in own_names + own_abbrs}
        rest.add(extra_names, extra_abbrs)
        moved = {name_key(t) for t in rest.names + rest.abbrs}
        terms.names = own_names + rest.names + [t for t in terms.names[primary[0]:] if name_key(t) not in moved]
        terms.abbrs = own_abbrs + rest.abbrs + [t for t in terms.abbrs[primary[1]:] if name_key(t) not in moved]
        terms.seen |= moved
        primary = (primary[0] + len(rest.names), primary[1] + len(rest.abbrs))
        inner_names, inner_abbrs = terms.names[primary[0]:], terms.abbrs[primary[1]:]
        terms.add(glossary_fulls(inner_abbrs), glossary_abbrs(inner_names))
        entries.append([key, sid, heading, terms.names, terms.abbrs, *primary])
    return {"entries": entries}


def nav_search(data: dict, index: dict) -> list:
    """Exam chapters for the site header search (Cmd+K, blog-shared.js), ported from the
    dermatology exam section: [[chapter key, "BCSC 12 Ch.11", title, [[h2 id, heading], ...],
    [other names of the chapter, e.g. Chinese names from the glossary]], ...]. Public note
    headings of chapters with notes only, never questions."""
    names = {e[0]: [t for t in e[3][:e[5]] + e[4][:e[6]] if t != data["chapters"][e[0]]["title"]]
             for e in index["entries"] if e[1] == ""}
    out = []
    for key, ch in data["chapters"].items():
        if key not in data["notes"]:
            continue
        heads = [[sid, HEAD_NUMBER.sub("", plain(text))] for sid, text, _ in H2_SECTION.findall(data["notes"][key])]
        out.append([key, f"BCSC {ch['book']} Ch.{ch['ch']}", ch["title"], heads, names.get(key, [])])
    return out


def bank_data(data: dict) -> dict:
    """Signed-in only (served by /api/exam/data): question text, answers, explanations, concept groups."""
    questions = []
    for q in data["questions"]:
        row = {"n": q["n"], "stem": q["stem"], "options": q["options"], "ch": data["tags"][str(q["n"])]["ch"]}
        if str(q["n"]) in data["years"]:
            row["yr"] = year_label(data["years"][str(q["n"])])
        if str(q["n"]) in data["origins"]:
            row["src"] = data["origins"][str(q["n"])]
        if q.get("image"):
            # Exam figures are question content: embed them in the signed-in bank
            # (data/exam/figures is never deployed) instead of serving a public file.
            img = q["image"]
            fig = (DATA / img["src"]).resolve()
            if fig.parent != (DATA / "figures").resolve() or fig.suffix != ".webp":
                raise SystemExit(f"Q{q['n']}: figure must be data/exam/figures/*.webp")
            row["image"] = {"src": "data:image/webp;base64," + base64.b64encode(fig.read_bytes()).decode("ascii"),
                            "width": img["width"], "height": img["height"]}
        expl = data["explanations"].get(str(q["n"]))
        if expl:
            row["answer"] = expl["answer"]
            doubt = data["doubts"].get(str(q["n"]))
            row["expl"] = {"summary": expl["summary"], "flags": [] if doubt else expl.get("flags", []), "items": [
                {"key": it["key"], "label": it["label"], "text": it["text"], "ok": it["answer"],
                 "refs": [ref_label(r) for r in it["refs"]]} for it in expl["items"]]}
            if doubt:
                if doubt.get("dispute"):
                    row["dispute"] = {"text": doubt["dispute"], "refs": [
                        {"t": r["t"], "u": r.get("u", ""), "s": cite_meta(r)} for r in doubt["drefs"]]}
                row["doubt"] = {"cat": doubt["cat"], "exam": doubt["exam"], "now": doubt.get("now", ""), "refs": [
                    {"t": r["t"], "u": r["u"], "s": cite_meta(r)} for r in doubt.get("refs", [])]}
                for field in ("changed", "impact"):   # time machine (check_time_machine)
                    if field in doubt:
                        row["doubt"][field] = doubt[field]
        questions.append(row)
    concepts = [{"id": c["id"], "t": c["title"], "qs": c["qs"]} for c in data["concepts"]]
    return {"questions": questions, "concepts": concepts}


def bank_module(data: dict) -> str:
    payload = json.dumps(bank_data(data), ensure_ascii=False, separators=(",", ":"))
    return ("// Generated by _gen_exam.py — do not edit. Signed-in exam bank, read only by api/_exam_data.js (via api/exam/[op].js).\n"
            "// Underscore-prefixed api/ modules are not routes, so this is never served directly.\n"
            f"export const EXAM_BANK_JSON = {json.dumps(payload, ensure_ascii=False)};\n")


def build(content_date: str | None = None) -> dict[str, str]:
    """Every output by path relative to exam/. Fills NEW_LEDGER (page dates) and OG_CARDS
    (share card text) on the way; their files are part of the result."""
    data = load()
    version = site_version()
    LEDGER.clear()
    LEDGER.update(load_ledger())
    LEDGER_LOADED[0] = True
    NEW_LEDGER.clear()
    OG_CARDS.clear()
    CONTENT_DATE[0] = content_date or date.today().isoformat()
    files: dict[str, str] = {"index.html": hub_page(data, version)}
    for key in data["chapters"]:
        if data["by_chapter"].get(key) or key in data["notes"]:
            files[f"{slug(key)}.html"] = chapter_page(data, key, version)
    files["concepts.html"] = concepts_page(data, version)
    files["practice.html"] = practice_page(data, version)
    files["mock.html"] = mock_page(data, version)
    files["review.html"] = review_page(version)
    files["progress.html"] = progress_page(version)
    files["search.html"] = search_page(version)
    files["login.html"] = login_page(version)
    public = notes_data(data)
    files["notes-data.json"] = json.dumps(public, ensure_ascii=False, separators=(",", ":")) + "\n"
    files["nav-search.json"] = json.dumps(nav_search(data, public["find"]), ensure_ascii=False, separators=(",", ":")) + "\n"
    files["../api/_exam_routes.js"] = routes_module(data)
    files["../api/_exam_bank.js"] = bank_module(data)
    files["../data/exam/page_dates.json"] = ledger_text(NEW_LEDGER)
    files["../data/exam/og_cards.json"] = json.dumps(OG_CARDS, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    # Fail closed: no public file may carry question cards or question text.
    stems = [q["stem"].strip()[:60] for q in data["questions"] if len(q["stem"].strip()) >= 30]
    for name, content in files.items():
        if name == "../api/_exam_bank.js":
            continue
        if '<article class="ex-q' in content or any(stem in content for stem in stems):
            raise SystemExit(f"{name}: public exam output must not contain question text")
    return files


def indexed_routes(data: dict | None = None) -> list[str]:
    """Indexable exam routes, for the sitemap generators (_gen_feeds.py, api/sitemap.js)."""
    data = data or load()
    if EXAM_LOCKED:
        return []
    return ["/exam", "/exam/mock"] + [f"/exam/{slug(k)}" for k in data["chapters"] if indexable(k, data)]


def routes_module(data: dict) -> str:
    rows = []
    for route in indexed_routes(data):
        priority = "0.8" if route == "/exam" else "0.6"
        lastmod = NEW_LEDGER[route]["modified"]
        rows.append(f"  {{ url: '{route}', priority: '{priority}', changefreq: 'monthly', lastmod: '{lastmod}', has_en: false }},")
    lines = ["// Generated by _gen_exam.py — do not edit. Indexable /exam routes for api/sitemap.js.",
             "export const EXAM_ROUTES = [", *rows, "];"]
    return "\n".join(lines) + "\n"


EXAM_STYLE = """<style data-exam-style>
:root{--bg:#faf7f2;--surface:#fff;--ink:#2a2620;--ink-2:#5e574e;--muted:#6f675c;--teal-deep:#3a5a7c;--blue-deep:#3a5a7c;--blue-soft:#d6e4f0;--border:#dcd5c8;--line:#ebe4d8;--ex-accent:#3a5a7c;--ex-card:#fff;--ex-soft:#eef3f8}
html,body{background:var(--bg);color:var(--ink);font-family:'Noto Sans TC','PingFang TC','Microsoft JhengHei',system-ui,sans-serif}
.ex-main{padding-top:36px;padding-bottom:64px}
.blue-text{background:linear-gradient(180deg,#6b8caf 0%,#243b56 100%);-webkit-background-clip:text;background-clip:text;color:transparent}
.lang-select{appearance:none;-webkit-appearance:none;padding:6px 26px 6px 12px;font-size:12px;font-weight:600;color:var(--ink);border:1px solid var(--border);border-radius:9999px;background:#fff;cursor:pointer}
header a[aria-current="page"]{background:var(--blue-soft)}
.ex-crumbs{font-size:13px;color:var(--muted);margin-bottom:22px}
.ex-crumbs a{color:var(--ex-accent);font-weight:600;text-decoration:none}
.ex-sep{margin:0 6px;opacity:.5}
.ex-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.ex-kicker{font-size:13px;letter-spacing:.06em;color:var(--ex-accent);font-weight:700;margin:0 0 8px}
.ex-h1{font-family:'Noto Serif TC',Georgia,serif;font-weight:700;font-size:clamp(25px,7vw,32px);line-height:1.35;margin:0 0 12px;overflow-wrap:break-word}
.ex-h2{font-family:'Noto Serif TC',Georgia,serif;font-weight:700;font-size:22px;line-height:1.45;margin:44px 0 14px;padding-top:12px;border-top:1px solid var(--ink)}
.ex-lead{font-size:16px;line-height:1.85;color:var(--ink-2)}
.ex-meta{font-size:14px;color:var(--ink-2);line-height:1.8;margin:4px 0}
.ex-note h2{font-family:'Noto Serif TC',Georgia,serif;font-weight:700;font-size:20px;line-height:1.5;margin:34px 0 10px;padding-top:12px;border-top:1px solid var(--border)}
.ex-note h3{font-family:'Noto Serif TC',Georgia,serif;font-weight:700;font-size:17px;line-height:1.5;margin:22px 0 8px}
.ex-note h4{font-size:16px;font-weight:700;margin:16px 0 6px}
.ex-note p,.ex-note li{font-size:16px;line-height:1.8}
.ex-note ul{list-style:none;padding-left:4px;margin:6px 0}
.ex-note ul>li{position:relative;padding-left:20px;margin:4px 0}
.ex-note ul>li::before{content:"";position:absolute;left:5px;top:.72em;width:7px;height:7px;border-radius:50%;background:var(--ex-accent)}
.ex-note ul ul>li::before{background:transparent;border:1.5px solid var(--ex-accent);width:6px;height:6px}
.ex-note ol{list-style:decimal;padding-left:24px;margin:6px 0}
.ex-note mark,.ex-legend mark{background:none;color:inherit;padding:0 1px}
.ex-note mark.ex-key,.ex-legend mark.ex-key{background:linear-gradient(transparent 42%,#fde9a8 42%)}
.ex-qref{font-size:11px;line-height:0;margin-left:1px;font-weight:600}
.ex-qref span{color:#a0460a;white-space:nowrap;padding:0 1px;border-radius:3px}
.ex-qyr{font-size:inherit;font-weight:500}
.ex-q-yr{display:inline-block;font-size:12.5px;font-weight:700;color:#0f5c4d;background:#e6f4f0;border-radius:999px;padding:1px 9px;margin-left:6px}
.ex-q-yr.ex-q-rw{color:#8a4b08;background:#fdf1dc}
.ex-legend{display:flex;flex-wrap:wrap;gap:2px 16px;font-size:13px;color:var(--ink-2);line-height:1.9;margin:4px 0 12px}
.ex-legend-trap{border-left:3px solid #f87171;background:#fef5f5;padding:0 6px;border-radius:4px}
.ex-note .num,.ex-num-hl{font-weight:700;color:#0c5159;white-space:nowrap}
.ex-note .ex-trap{background:#fef5f5;border-left:3px solid #f87171;border-radius:8px;padding:8px 14px;margin:12px 0}
.ex-note .ex-trap>h3:first-child,.ex-note .hs-tip-box>:is(h3,h4):first-child{display:inline-block;margin:2px 0 4px;padding:0 8px;border-radius:6px;background:#c62828;color:#fff;font-size:11.5px;font-weight:700;line-height:1.7;letter-spacing:.04em}
.ex-note .hs-tip-box>:is(h3,h4):first-child{background:#2f7a4d}
.ex-note .ex-trap ul>li::before{background:#f87171}
.ex-note .ex-ddx tbody td:first-child{font-weight:700;background:#f6f8fb;width:26%;min-width:8.5em}
.ex-note .ex-ddx thead th{background:var(--ex-soft);color:var(--ex-accent)}
.ex-note .ex-ddx{table-layout:auto;min-width:560px}
.ex-note .ex-ddx td,.ex-note .ex-ddx th{word-break:normal;overflow-wrap:break-word}
.ex-toc{border-top:1px solid var(--border);border-bottom:1px solid var(--border);margin:12px 0 18px;font-size:15px}
.ex-toc summary{display:flex;align-items:center;min-height:48px;cursor:pointer;font-size:16px;font-weight:600;color:var(--ex-accent);list-style:none}
.ex-toc summary::-webkit-details-marker{display:none}
.ex-toc summary::before{content:"+";flex:none;width:1.4em;font-weight:400}
.ex-toc details[open]>summary::before{content:"\2212"}
.ex-toc ol{margin:0;padding:0 0 12px 1.4em;list-style:none;columns:2 220px;column-gap:24px;line-height:1.6}
.ex-toc a{display:block;padding:6px 0;color:var(--ink-2);text-decoration:none}
.ex-toc a:hover{color:var(--ex-accent);text-decoration:underline}
.ex-note h2,.ex-note h3{scroll-margin-top:80px}
.ex-content{min-width:0}
.ex-toc-side{display:none}
@media (min-width:1100px){main.ex-has-side{max-width:76rem;display:grid;grid-template-columns:230px minmax(0,46rem);gap:40px;justify-content:center;align-items:start}.ex-toc-side{display:block;position:sticky;top:84px;max-height:calc(100vh - 110px);overflow:auto;overscroll-behavior:contain}.ex-has-side .ex-toc{display:none}}
.ex-toc-side{border-right:1px solid var(--border);padding:0 16px 0 0;font-size:13.5px;scrollbar-width:thin;scrollbar-color:var(--border) transparent}
.ex-toc-side::-webkit-scrollbar{width:6px}
.ex-toc-side::-webkit-scrollbar-thumb{background:var(--border);border-radius:6px}
.ex-toc-side summary{font-weight:700;cursor:pointer;color:var(--ink)}
.ex-toc-side ol{list-style:none;margin:6px 0 0;padding:0;line-height:1.55}
.ex-toc-side a{display:block;padding:4px 8px;margin:1px 0;border-left:2px solid transparent;border-radius:0 6px 6px 0;color:var(--ink-2);text-decoration:none}
.ex-toc-side a:hover{color:var(--ex-accent);background:var(--ex-soft)}
.ex-toc-side a[aria-current]{color:var(--ex-accent);background:var(--ex-soft);border-left-color:var(--ex-accent);font-weight:700}
.ex-toc-qs{border-top:1px solid var(--line);margin-top:6px;padding-top:6px}
.ex-note .keypoint,.ex-note .hs-tip-box,.ex-note .hs-warn-box{border-radius:8px;padding:8px 14px;margin:12px 0}
.ex-note .keypoint{background:#f3f7fb;border-left:3px solid #8fb0cf}
.ex-note .hs-tip-box{background:#f3f9f5;border-left:3px solid #6fbf8a}
.ex-note .hs-warn-box{background:#fffaf0;border-left:3px solid #f0b453}
.ex-note .ted-table,.ex-rank{width:100%;border-collapse:collapse;font-size:14px;line-height:1.65;margin:10px 0;background:var(--ex-card)}
.ex-note .ted-table th,.ex-note .ted-table td,.ex-rank th,.ex-rank td{border:1px solid var(--border);padding:6px 9px;text-align:left;vertical-align:top}
.ex-rank{background:none}
.ex-rank th,.ex-rank td{border-width:0 0 1px;padding:10px 8px 10px 0;vertical-align:middle}
.ex-note .ted-table th,.ex-rank th{background:var(--ex-soft)}
.ex-rank th{background:none;font-size:13px;color:var(--ink-2)}
.ex-rank th[scope="row"]{font-size:14px;color:inherit}
.ex-rank a{color:var(--ink);text-decoration:none;font-weight:600}
.ex-rank a:hover{color:var(--ex-accent);text-decoration:underline;text-underline-offset:3px}
.ex-table-wrap{overflow-x:auto;max-width:100%;margin:10px 0;-webkit-overflow-scrolling:touch}
.ex-table-wrap>.ted-table{margin:0}
.ex-table-wrap:focus-visible{outline:2px solid var(--ex-accent);outline-offset:2px}
.ex-note{overflow-wrap:break-word}
/* Long page-reference and number chips wrap instead of widening the note (2026-11-03). */
.ex-note .ref,.ex-note .num{white-space:normal;-webkit-box-decoration-break:clone;box-decoration-break:clone}
.ref,.ex-ref{font-size:12px;color:var(--muted);margin-left:4px;white-space:nowrap}
.ref-ext{color:#5b21b6}
.ex-num{text-align:right;width:3.5em}
.ex-bar-cell{width:30%}
.ex-bar{display:block;height:4px;border-radius:2px;background:var(--ex-accent)}
.ex-count{font-size:13px;color:var(--muted)}
.ex-part{border-bottom:1px solid var(--border)}
.ex-part summary{display:flex;align-items:center;gap:12px;min-height:50px;padding:8px 0;cursor:pointer;font-weight:600;font-size:16px;line-height:1.45;list-style:none}
.ex-part summary::-webkit-details-marker{display:none}
.ex-part summary::before{content:"";flex:none;width:6px;height:6px;border:solid var(--ex-accent);border-width:0 2px 2px 0;transform:rotate(-45deg)}
.ex-part[open]>summary::before{transform:rotate(45deg)}
.ex-part summary .ex-count{margin-left:auto;font-weight:400;white-space:nowrap}
.ex-part-bar{flex:none;width:72px;height:4px;border-radius:2px;background:var(--line);overflow:hidden}
.ex-part-bar span{display:block;height:100%;background:var(--ex-accent)}
@media (max-width:639px){.ex-part-bar{display:none}}
.ex-chapter-list{list-style:none;padding:0 0 12px 18px;margin:0;font-size:15px;line-height:1.6}
.ex-chapter-list li{padding:6px 0}
.ex-chapter-list a{color:var(--ex-accent)}
.ex-none{color:var(--muted)}
.ex-tools{display:flex;flex-wrap:wrap;gap:4px 24px;list-style:none;padding:0;margin:18px 0 0;font-size:15px}
.ex-tools a{display:inline-block;padding:6px 0;color:var(--ex-accent);font-weight:600;text-decoration:underline;text-decoration-color:var(--border);text-underline-offset:4px}
.ex-tools a:hover{text-decoration-color:currentColor}
.ex-hub-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:0 32px;margin:30px 0 0;border-top:1px solid var(--ink)}
.ex-hub-card{display:flex;flex-direction:column;align-items:flex-start;padding:16px 0 20px;border-bottom:1px solid var(--border)}
.ex-hub-card .ex-h2{font-size:18px;margin:0 0 4px;padding:0;border:0}
.ex-hub-card .ex-meta{margin:0 0 14px}
.ex-hub-card .ex-cta{margin-top:auto}
.ex-cta,.ex-cta-btn{display:inline-block;border-radius:8px;padding:8px 16px;background:var(--ex-accent);color:#fff;font-weight:700;font-size:14px;text-decoration:none;border:1px solid var(--ex-accent);cursor:pointer}
.ex-cta-alt{background:transparent;color:var(--ex-accent)}
.ex-toolbar,.ex-exam-bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:14px 0}
.ex-toolbar button,.ex-exam-bar button,.ex-actions button{border:1px solid var(--ex-accent);border-radius:8px;padding:7px 14px;font-size:14px;font-weight:600;background:var(--ex-card);color:var(--ex-accent);cursor:pointer}
.ex-mode[aria-pressed="true"]{background:var(--ex-accent);color:#fff}
.ex-toolbar button.ex-build{background:var(--ex-accent);color:#fff;font-weight:700;padding:9px 18px}
.ex-toolbar-hint{font-size:13px;color:var(--muted)}
.ex-exam-bar{position:sticky;top:64px;z-index:5;background:var(--bg);padding:8px 0;border-bottom:1px solid var(--line)}
.ex-timer{font-variant-numeric:tabular-nums;font-size:16px;font-weight:700;min-width:4.5em}
.ex-score{font-weight:700;color:var(--ex-accent)}
.ex-exam-bar[hidden]{display:none}
.ex-exam-bar button:disabled{opacity:.5;cursor:default}
.ex-exam-bar .ex-ans-bar{position:static;flex-basis:100%;margin:0;padding:2px 0 0;border:0;background:transparent}
.ex-q{background:var(--ex-card);border:1px solid var(--border);border-radius:10px;padding:18px 20px;margin:16px 0;scroll-margin-top:80px}
.ex-q-head{display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px;font-size:13px;color:var(--muted);margin-bottom:8px}
.ex-q-no{font-weight:700;color:var(--ink-2)}
.ex-chips{display:flex;flex-wrap:wrap;gap:4px}
.ex-chip{font-size:12px;font-weight:600;border-radius:9999px;padding:1px 9px;background:var(--ex-soft);color:var(--ex-accent);text-decoration:none}
.ex-chip-on{background:var(--ex-accent);color:#fff}
.ex-stem{font-size:16px;line-height:1.8;font-weight:600;margin:0 0 10px}
.ex-fig{display:block;max-width:100%;height:auto;border-radius:8px;margin:6px 0 10px}
.ex-opts{border:0;padding:0;margin:0}
.ex-opt{display:flex;gap:8px;align-items:flex-start;border:1px solid var(--line);border-radius:8px;padding:8px 12px;margin:6px 0;font-size:15.5px;line-height:1.7;cursor:pointer}
.ex-opt input{margin-top:6px}
.ex-opt-key{font-weight:700;min-width:1.2em}
.ex-actions{display:none;flex-wrap:wrap;align-items:center;gap:8px;margin-top:10px}
.ex-result{font-weight:700;font-size:14px}
.ex-reveal{margin-top:12px;border-top:1px dashed var(--border);padding-top:10px}
.ex-answer{font-size:15px;margin:0 0 6px}
.ex-answer-src{margin-left:8px;font-size:12px;color:var(--muted)}
.ex-summary{font-size:15px;font-weight:600;margin:6px 0;line-height:1.75}
.ex-items{list-style:none;padding:0;margin:0}
.ex-items li{display:grid;grid-template-columns:1.6em auto 1fr;gap:4px 8px;font-size:15px;line-height:1.75;padding:8px 0;border-bottom:1px solid var(--line)}
.ex-item-key{font-weight:700}
.ex-item-label{font-size:12px;font-weight:700;border-radius:6px;padding:1px 6px;height:fit-content;white-space:nowrap}
.ex-ok .ex-item-label{background:#dcfce7;color:#14532d}
.ex-no .ex-item-label{background:#f1f0ee;color:#57534e}
.ex-item-text{grid-column:3}
.ex-item-refs{grid-column:3;display:flex;flex-wrap:wrap;row-gap:3px}
.ex-warn{font-size:13px;color:#854d0e;background:#fffbeb;border-radius:8px;padding:6px 10px;margin:8px 0 0}
.ex-mq{background:var(--ex-card);border:1px solid var(--border);border-radius:10px;padding:18px 20px;margin:16px 0;scroll-margin-top:var(--ex-mock-top,130px)}
.ex-mopt{display:flex;gap:8px;align-items:flex-start;border:1px solid var(--line);border-radius:8px;padding:8px 12px;margin:6px 0;font-size:15.5px;line-height:1.7;cursor:pointer}
.ex-mopt input{margin-top:6px}
.ex-mopt.ex-picked{border-color:var(--ex-accent);background:var(--ex-soft)}
.ex-mq.ex-done .ex-mopt{cursor:default}
.ex-mq.ex-done .ex-mopt.ex-right{border-color:#16a34a;background:#f0fdf4}
.ex-mq.ex-done .ex-mopt.ex-wrong{border-color:#dc2626;background:#fef2f2}
.ex-mq-result{font-size:14px;font-weight:700;margin:8px 0 0}
.ex-mq-result:empty{display:none}
.ex-mq[data-outcome="right"] .ex-mq-result{color:#166534}
.ex-mq[data-outcome="wrong"] .ex-mq-result,.ex-mq[data-outcome="blank"] .ex-mq-result{color:#b91c1c}
.ex-mq-exp{display:none;margin-top:10px;border-top:1px solid var(--line);padding-top:8px}
.ex-mq.ex-done .ex-mq-exp{display:block}
.ex-mq-exp summary{cursor:pointer;font-size:14px;font-weight:700;color:var(--ex-accent);margin-bottom:6px}
.ex-mock-count{font-size:14px;color:var(--ink-2)}
.ex-mock-form{scroll-margin-top:var(--ex-mock-top,130px)}
.ex-mock-nojs,.ex-mock-pool{display:none}
.ex-mock-result{border-top:1px solid var(--ink);border-bottom:1px solid var(--border);padding:0 0 14px;margin:18px 0;scroll-margin-top:var(--ex-mock-top,130px)}
.ex-mock-result[hidden]{display:none}
.ex-mock-result .ex-h2{font-size:20px;margin:12px 0 8px;padding:0;border:0}
.ex-mock-result .ex-h2:focus{outline:none}
.ex-mock-total{font-size:16px;font-weight:700;margin:0 0 6px}
.ex-mock-missed a{margin-right:6px;white-space:nowrap}
.ex-mock-missed:empty{display:none}
@media (scripting:none){.ex-mq-exp,.ex-mock-nojs,.ex-mock-pool{display:block}.ex-mock-bar,.ex-mock-how,.ex-mock-form,.ex-mock-list{display:none}}
.ex-pending{font-size:14px;color:var(--muted)}
.ex-unanswered .ex-opt{cursor:default}
body.ex-quiz .ex-actions{display:flex}
body.ex-quiz .ex-q:not(.ex-done):not(.ex-unanswered) .ex-reveal{display:none}
body.ex-quiz .ex-q:not(.ex-done) .ex-opt[data-correct]{border-color:var(--line);background:transparent}
.ex-q.ex-done .ex-opt[data-correct],body:not(.ex-quiz) .ex-opt[data-correct]{border-color:#16a34a;background:#f0fdf4}
.ex-q.ex-done .ex-opt.ex-picked:not([data-correct]){border-color:#dc2626;background:#fef2f2}
body:not(.ex-quiz) .ex-opt input{display:none}
.ex-fieldset{border:0;border-top:1px solid var(--border);padding:0 0 16px;margin:0}
.ex-fieldset legend{float:left;width:100%;font-weight:700;font-size:16px;padding:14px 0 8px}
.ex-fieldset legend+*{clear:both}
.ex-practice-form{border-bottom:1px solid var(--border);margin:20px 0}
.ex-fieldset .ex-toolbar{margin:10px 0 0}
.ex-checks{display:grid;grid-template-columns:repeat(auto-fill,minmax(9.6em,1fr));gap:2px 8px}
.ex-checks .ex-check{margin-right:0}
.ex-check{font-size:15px;min-height:32px;display:inline-flex;align-items:center;gap:6px;margin-right:12px}
.ex-select,.ex-input{border:1px solid var(--border);border-radius:8px;padding:8px 12px;font-size:16px;background:var(--ex-card);color:inherit}
.ex-search{display:flex;gap:8px;margin:12px 0}
.ex-input{flex:1;min-width:0}
.ex-hitbox{border-bottom:1px solid var(--border);padding:14px 0;font-size:15px;line-height:1.8}
.ex-hitbox a{color:var(--ex-accent);font-weight:700}
.ex-hitbox mark{background:#fef08a;color:inherit;border-radius:3px}
.ex-locked{border-top:1px solid var(--border);border-bottom:1px solid var(--border);padding:14px 0;font-size:16px;line-height:1.8}
.ex-locked a{font-weight:700}
.ex-login{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:14px 0}
.ex-label{font-weight:700;font-size:15px}
.ex-login .ex-input{flex:1;min-width:12em}
.ex-login-msg{background:#fef2f2;border:1px solid #fecaca;border-radius:10px;padding:8px 12px;font-size:14px;color:#991b1b}
.ex-link-btn{background:none;border:0;padding:0;color:var(--ex-accent);text-decoration:underline;cursor:pointer;font-size:14px}
.ex-qs-tools[hidden]{display:none}
.ex-auth{display:flex;flex-wrap:wrap;align-items:center;justify-content:flex-end;gap:6px 10px;font-size:14px;color:var(--ink-2);margin:-12px 0 12px}
.ex-auth[hidden]{display:none}
.ex-auth form{display:inline;margin:0}
.ex-auth a{color:var(--ex-accent);font-weight:600}
.ex-doubt{margin:12px 0 0;border:0;border-left:3px solid #f0b453;background:#fffbeb;border-radius:0 8px 8px 0;padding:8px 14px;font-size:14.5px;line-height:1.8}
.ex-doubt p{margin:4px 0}
.ex-doubt-h{font-weight:700;color:#92400e}
.ex-doubt-tag{display:inline-block;font-size:12px;font-weight:700;border-radius:6px;padding:0 7px;margin-right:6px;background:#fde68a;color:#713f12}
.ex-doubt-tag-dispute{background:#fecaca;color:#7f1d1d}
.ex-doubt-tag-now{background:#dbeafe;color:#1e3a8a}
.ex-cites{margin:2px 0 4px;padding-left:22px;font-size:13px;line-height:1.7}
.ex-cites a{color:var(--ex-accent);word-break:break-word}
.ex-cite-meta{margin-left:6px;color:var(--muted)}
.ex-concept{font-size:17px;font-weight:700;margin:30px 0 4px;padding-top:12px;border-top:1px solid var(--border);color:var(--ex-accent);scroll-margin-top:80px}
.ex-concept .ex-count{margin-left:8px;font-weight:500}
.ex-strip{display:flex;flex-wrap:wrap;align-items:center;gap:6px 14px;border-top:1px solid var(--border);border-bottom:1px solid var(--border);padding:8px 0;margin:16px 0 0;font-size:14px}
.ex-strip[hidden]{display:none}
.ex-strip-text{color:var(--ink-2)}
.ex-strip-link{color:var(--ex-accent);font-weight:600;margin-left:auto}
.ex-summary-box{border-top:1px solid var(--border);border-bottom:1px solid var(--border);padding:12px 0;margin:16px 0;font-size:15px;line-height:1.9}
.ex-weak a{color:#b91c1c;font-weight:600}
.ex-prog{width:100%;border-collapse:collapse;font-size:14px;margin:0 0 14px}
.ex-prog th,.ex-prog td{border-bottom:1px solid var(--line);padding:6px 6px;text-align:left;vertical-align:top}
.ex-prog th{font-size:13px;color:var(--muted);font-weight:600}
.ex-prog td.ex-num,.ex-prog th.ex-num{text-align:right;white-space:nowrap}
.ex-prog a{color:var(--ex-accent)}
.ex-prog .ex-low{color:#b91c1c;font-weight:700}
.ex-find{margin:24px 0 0}
.ex-find .ex-input{border:1.5px solid var(--ex-accent);padding:12px 16px}
.ex-find .ex-cta-btn{font-size:15px;padding:8px 20px}
.ex-find-row{display:flex;gap:8px;margin:6px 0 4px}
.ex-find-status{font-size:14px;color:var(--ink-2);margin:6px 0}
.ex-find-title{font-size:16px;font-weight:700;margin:12px 0 4px}
.ex-find-group{border-top:1px solid var(--border);padding:12px 0}
.ex-find-h{font-size:16px;font-weight:700;line-height:1.6;margin:0}
.ex-find-h a{color:var(--ex-accent)}
.ex-find-h .ex-count{margin-left:8px;font-weight:500;color:var(--ink-2)}
.ex-find-list{list-style:none;padding:0;margin:6px 0 0;font-size:15px;line-height:1.75}
.ex-find-list li{border-top:1px solid var(--line);padding:6px 0}
.ex-find-list a{display:block;color:var(--ink);text-decoration:none}
.ex-find-list a:hover .ex-find-snip,.ex-find-list a:focus-visible .ex-find-snip{text-decoration:underline}
.ex-find-sec{display:block;font-size:13px;font-weight:600;color:var(--ex-accent)}
.ex-find-results[hidden]{display:none}
.ex-find-h a[aria-selected="true"],.ex-find-names a[aria-selected="true"],.ex-find-list a[aria-selected="true"],.ex-find-more[aria-selected="true"]{background:var(--ex-soft);box-shadow:inset 3px 0 0 var(--ex-accent);border-radius:6px}
.ex-find-h a[aria-selected="true"]{padding:0 4px}
.ex-find-names{list-style:none;padding:0;margin:6px 0 0;font-size:15px;line-height:1.7}
.ex-find-names li{border-top:1px solid var(--line);padding:5px 0}
.ex-find-names a{display:block;color:var(--ink);text-decoration:none;padding:0 6px}
.ex-find-names a:hover .ex-find-sec{text-decoration:underline}
.ex-find-why{display:block;font-size:13px;color:var(--ink-2);overflow-wrap:anywhere}
.ex-find-list a[role=option]{padding:0 6px}
.ex-find-results mark,.ex-note mark.ex-find-hl{background:#bfdbfe;color:#0f172a;font-weight:inherit;border-radius:3px;padding:0 1px}
.ex-find-more,.ex-more-btn{border:1px solid var(--ex-accent);border-radius:8px;padding:7px 16px;font-size:14px;font-weight:600;background:var(--ex-card);color:var(--ex-accent);cursor:pointer;margin-top:4px}
.ex-continue{border-left:3px solid var(--ex-accent);padding:2px 0 2px 18px;margin:32px 0 0}
.ex-continue[hidden]{display:none}
.ex-continue .ex-h2{font-size:18px;margin:0 0 4px;padding:0;border:0}
.ex-continue-main{margin:0;font-size:16px;line-height:1.6;font-weight:700;overflow-wrap:anywhere}
.ex-continue-sub{margin:2px 0 0;font-size:14px;line-height:1.7;color:var(--muted)}
.ex-continue-go{margin:10px 0 0}
.ex-continue-more{margin:10px 0 0;font-size:14px;line-height:1.8;color:var(--ink-2)}
.ex-continue-more a{color:var(--ex-accent);text-underline-offset:2px;overflow-wrap:anywhere}
.ex-continue-sep{margin:0 6px;opacity:.5}
.ex-prog-bar{margin:8px 0 0}
.ex-prog-bar[hidden]{display:none}
.ex-prog-bar .ex-select{font-size:14px;padding:4px 8px}
.ex-more{display:flex;flex-wrap:wrap;justify-content:flex-end;align-items:center;gap:6px 12px;margin:10px 0 12px;font-size:14px;color:var(--ink-2)}
.ex-more[hidden],.ex-rank tr[hidden]{display:none}
.ex-note [id^="np-"]{scroll-margin-top:96px}
.ex-note [id^="np-"]:target{background:var(--ex-soft);outline:2px solid var(--ex-accent);outline-offset:-2px;border-radius:6px}
.ex-resume{position:sticky;top:72px;z-index:6;display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;background:var(--ex-card);border:1px solid var(--border);border-left:4px solid var(--ex-accent);border-radius:10px;padding:6px 8px 6px 12px;margin:8px 0 12px;font-size:13px;line-height:1.6;box-shadow:0 -8px 0 var(--bg),0 6px 16px -10px rgba(15,23,42,.35)}
.ex-resume-text{flex:1;min-width:12em}
.ex-resume-top{border:1px solid var(--ex-accent);border-radius:9999px;padding:3px 12px;font-size:12.5px;font-weight:600;background:var(--ex-card);color:var(--ex-accent);cursor:pointer}
.ex-resume-close{border:0;background:none;color:var(--ink-2);font-size:18px;line-height:1;padding:4px 8px;border-radius:6px;cursor:pointer}
.ex-resume-close:hover{background:var(--ex-soft)}
.ex-reading{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;background:rgba(58,90,124,.07);border-radius:8px;padding:6px 14px;margin:0 0 12px;font-size:14px;color:var(--ink-2)}
.ex-reading[hidden]{display:none}
.ex-reading-reset{border:0;background:none;color:var(--ex-accent);font-size:14px;padding:2px 4px;cursor:pointer;text-decoration:underline;text-underline-offset:2px}
.ex-reading-reset:hover{background:var(--ex-soft)}
.ex-toast{position:fixed;left:50%;bottom:20px;top:auto;transform:translateX(-50%);z-index:40;width:max-content;max-width:calc(100vw - 32px);margin:0}
.ex-rd-badge{display:inline-block;font-size:12px;font-weight:700;color:#14532d;background:#dcfce7;border-radius:9999px;padding:0 6px;margin-left:6px;white-space:nowrap}
.ex-prog .ex-rd-badge{margin:0 6px 0 0}
.ex-rd-meter{display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
.ex-rd-bar{display:inline-block;width:40px;height:6px;border-radius:9999px;background:#e7e0d3;overflow:hidden}
.ex-rd-fill{display:block;height:100%;background:#3a5a7c}
.ex-prog td.ex-rd{white-space:nowrap}
@media (max-width:600px){.ex-prog td.ex-rd{white-space:normal}.ex-rd-bar{display:none}.ex-prog .ex-rd-badge{display:table;margin:0 0 2px}.ex-prog th,.ex-prog td{padding:6px 4px}}
.ex-ans-bar{position:sticky;top:64px;z-index:5;display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;background:var(--bg);padding:8px 0;margin:0 0 4px;border-bottom:1px solid var(--line);font-size:13px}
.ex-ans-text{color:var(--ink-2);font-weight:600}
.ex-ans-next,.ex-ans-only,.ex-ans-clear{border:1px solid var(--ex-accent);border-radius:8px;padding:6px 13px;font-size:14px;font-weight:600;background:var(--ex-card);color:var(--ex-accent);cursor:pointer}
.ex-ans-only[aria-pressed="true"]{background:var(--ex-accent);color:#fff}
body.ex-quiz .ex-q.ex-hide,body.ex-quiz .ex-concept.ex-hide{display:none}
.ex-ans-next:disabled{opacity:.5;cursor:default}
.ex-ans-clear{margin:0 0 6px}
.ex-ans-bar[hidden],.ex-ans-clear[hidden],body:not(.ex-quiz) .ex-ans-bar,body:not(.ex-quiz) .ex-ans-clear{display:none}
body.ex-quiz .ex-q:not(.ex-done):not(.ex-unanswered){box-shadow:inset 4px 0 0 #b8cfe3}
body.ex-quiz .ex-q:not(.ex-done):not(.ex-unanswered) .ex-q-no::after{content:"・未作答";font-weight:500;color:var(--muted)}
.ex-q:focus{outline:2px solid var(--ex-accent);outline-offset:2px}
.ex-toc-cpts{border-top:1px solid var(--line);margin-top:6px;padding-top:6px}
.ex-toc-cpts+.ex-toc-qs{border-top:0;margin-top:0;padding-top:0}
#cpts-h,#qs-h{scroll-margin-top:80px}
.ex-cpt-list{margin:8px 0;border-top:1px solid var(--border)}
.ex-cpt{border-bottom:1px solid var(--border)}
.ex-cpt[hidden]{display:none}
.ex-cpt summary{display:flex;align-items:baseline;gap:10px;cursor:pointer;padding:12px 0;font-size:16px;font-weight:600;line-height:1.55;list-style:none}
.ex-cpt summary::-webkit-details-marker{display:none}
.ex-cpt summary::before{content:"";flex:none;width:6px;height:6px;border:solid var(--ex-accent);border-width:0 2px 2px 0;transform:translateY(-2px) rotate(-45deg)}
.ex-cpt[open]>summary::before{transform:translateY(-3px) rotate(45deg)}
.ex-cpt-t{flex:1;min-width:0}
.ex-cpt summary .ex-count,.ex-cpt-other summary .ex-count{white-space:nowrap;margin-left:8px;color:var(--ink-2);font-weight:500}
.ex-cpt-body{padding:0 0 14px 18px}
.ex-cpt-line{display:flex;flex-wrap:wrap;align-items:center;gap:4px 6px;margin:4px 0;font-size:14px;line-height:1.7}
.ex-cpt-k{font-size:13px;font-weight:700;color:var(--ink-2);margin-right:4px}
.ex-qno{font-variant-numeric:tabular-nums;font-size:13px;font-weight:600;color:var(--ink-2);background:var(--ex-soft);border-radius:5px;padding:0 6px}
.ex-cpt .ex-chip{font-size:12px;padding:2px 9px}
.ex-cpt .ex-chip:hover{text-decoration:underline}
.ex-cpt-other{margin:12px 0}
.ex-cpt-other>summary{cursor:pointer;font-weight:600;font-size:16px;padding:8px 0;color:var(--ex-accent)}
.ex-cpt-form{display:flex;flex-wrap:wrap;align-items:flex-end;gap:12px 14px;border-top:1px solid var(--border);border-bottom:1px solid var(--border);padding:16px 0;margin:20px 0 8px}
.ex-cpt-form[hidden],.ex-cpt-empty[hidden]{display:none}
.ex-cpt-field{display:flex;flex-direction:column;gap:4px;min-width:0}
.ex-cpt-kw{flex:1 1 100%}
.ex-cpts .ex-meta a{color:var(--ex-accent);font-weight:600}
.ex-cpt-field .ex-select{max-width:100%}
#cpt-ch{max-width:min(22em,100%)}
.ex-cpt-status{font-size:14px;color:var(--ink-2);margin:6px 0}
.ex-h1-zh{display:block;font-size:20px;font-weight:700;color:var(--ink-2);margin-top:4px}
.ex-ch-zh{margin-left:6px;color:var(--muted);font-size:14px}
.ex-updated{white-space:nowrap}
.ex-links{border-top:1px solid var(--border);padding:0;margin:20px 0 0}
.ex-links .ex-h2{font-size:18px;margin:12px 0 4px;padding:0;border:0}
.ex-links-name{font-weight:700;font-size:14px;margin:10px 0 0}
.ex-links ul{margin:2px 0 6px;padding-left:20px;font-size:15px;line-height:1.8;list-style:disc}
.ex-links a{color:var(--ex-accent);text-decoration:underline;text-underline-offset:2px;overflow-wrap:anywhere}
.ex-toc-links{border-top:1px solid var(--line);margin-top:6px;padding-top:6px}
.ex-toc-links+.ex-toc-cpts,.ex-toc-links+.ex-toc-qs{border-top:0;margin-top:0;padding-top:0}
.ex-cpt-how{margin:4px 0;font-size:14px;line-height:1.7}
.ex-kaofa{list-style:none;margin:2px 0 0;padding:0}
.ex-kaofa li{display:flex;gap:8px;align-items:baseline;padding:1px 0}
.ex-kaofa-q{font-variant-numeric:tabular-nums;font-size:13px;font-weight:600;color:var(--ink-2);white-space:nowrap;min-width:3.4em}
.ex-tm-rows{display:grid;grid-template-columns:auto 1fr;gap:2px 10px;margin:6px 0 4px}
.ex-tm-rows dt{font-weight:700;color:#92400e;white-space:nowrap}
.ex-tm-rows dd{margin:0}
.ex-tm-level{display:inline-block;font-size:11.5px;font-weight:700;border-radius:6px;padding:0 7px;margin-right:6px}
.ex-tm-same{background:#dcfce7;color:#14532d}
.ex-tm-diff{background:#fee2e2;color:#7f1d1d}
:root[data-theme="dark"] .ex-h1-zh{color:#c9c3b8}
:root[data-theme="dark"] .ex-ch-zh{color:#a8a29e}
:root[data-theme="dark"] .ex-links{border-color:#36404b}
:root[data-theme="dark"] .ex-kaofa-q{color:#e7e5e4}
:root[data-theme="dark"] .ex-tm-rows dt{color:#fcd34d}
:root[data-theme="dark"] .ex-tm-same{background:#14532d;color:#dcfce7}
:root[data-theme="dark"] .ex-tm-diff{background:#7f1d1d;color:#fee2e2}
:root[data-theme="dark"]{--ex-accent:#a4c4dd;--ex-card:#1f242b;--ex-soft:#28313b;--border:#36404b;--line:#2c343d;--muted:#a8a29e}
:root[data-theme="dark"] .ex-q,:root[data-theme="dark"] .ex-part,:root[data-theme="dark"] .ex-hitbox{border-color:#36404b}
:root[data-theme="dark"] .ex-opt,:root[data-theme="dark"] .ex-items li{border-color:#36404b}
:root[data-theme="dark"] .ex-mq,:root[data-theme="dark"] .ex-mopt,:root[data-theme="dark"] .ex-mock-result{border-color:#36404b}
:root[data-theme="dark"] .ex-mopt.ex-picked{border-color:var(--ex-accent)}
:root[data-theme="dark"] .ex-mq.ex-done .ex-mopt.ex-right{background:#12301d;border-color:#16a34a}
:root[data-theme="dark"] .ex-mq.ex-done .ex-mopt.ex-wrong{background:#3a1a1a;border-color:#dc2626}
:root[data-theme="dark"] .ex-mq[data-outcome="right"] .ex-mq-result{color:#86efac}
:root[data-theme="dark"] .ex-mq[data-outcome="wrong"] .ex-mq-result,:root[data-theme="dark"] .ex-mq[data-outcome="blank"] .ex-mq-result{color:#fca5a5}
:root[data-theme="dark"] .ex-warn{background:#332a14;color:#fde68a}
:root[data-theme="dark"] .ex-ok .ex-item-label{background:#14532d;color:#dcfce7}
:root[data-theme="dark"] .ex-no .ex-item-label{background:#36404b;color:#e7e5e4}
:root[data-theme="dark"] .ref,:root[data-theme="dark"] .ex-ref{color:#a8a29e}
:root[data-theme="dark"] .ref-ext{color:#c4b5fd}
:root[data-theme="dark"] .ex-mode[aria-pressed="true"],:root[data-theme="dark"] .ex-chip-on,:root[data-theme="dark"] .ex-cta,:root[data-theme="dark"] .ex-cta-btn{color:#14181d}
:root[data-theme="dark"] .ex-toolbar button.ex-build{color:#14181d}
:root[data-theme="dark"] .ex-cta.ex-cta-alt{color:var(--ex-accent)}
:root[data-theme="dark"] .ex-note .hs-tip-box{background:rgba(20,83,45,.3);border-left-color:#3f8a5c}
:root[data-theme="dark"] .ex-note .hs-warn-box{background:rgba(120,83,14,.3);border-left-color:#b9852c}
:root[data-theme="dark"] .ex-note .keypoint{background:rgba(58,90,124,.3);border-left-color:#5f86ab}
:root[data-theme="dark"] .ex-q.ex-done .ex-opt[data-correct],:root[data-theme="dark"] body:not(.ex-quiz) .ex-opt[data-correct]{background:#12301d;border-color:#16a34a}
:root[data-theme="dark"] .ex-q.ex-done .ex-opt.ex-picked:not([data-correct]){background:#3a1a1a;border-color:#dc2626}
:root[data-theme="dark"] .ex-hitbox mark{background:#854d0e;color:#fff}
:root[data-theme="dark"] .ex-note mark,:root[data-theme="dark"] .ex-legend mark{background:none}
:root[data-theme="dark"] .ex-note mark.ex-key,:root[data-theme="dark"] .ex-legend mark.ex-key{background:linear-gradient(transparent 42%,rgba(234,179,8,.32) 42%)}
:root[data-theme="dark"] .ex-qref span{color:#f2c14e}
:root[data-theme="dark"] .ex-q-yr{color:#9fe3d2;background:#173a33}
:root[data-theme="dark"] .ex-q-yr.ex-q-rw{color:#f6cf8f;background:#3d2c12}
:root[data-theme="dark"] .ex-note .num,:root[data-theme="dark"] .ex-num-hl{color:#a4b5a8}
:root[data-theme="dark"] .ex-note .ex-trap,:root[data-theme="dark"] .ex-legend-trap{background:rgba(127,29,29,.3);border-left-color:#b45454}
:root[data-theme="dark"] .ex-note .ex-trap>h3:first-child{background:#c24141}
:root[data-theme="dark"] .ex-note .ex-ddx tbody td:first-child{background:var(--ex-soft)}
:root[data-theme="dark"] .ex-toc{border-color:#36404b}
:root[data-theme="dark"] .ex-locked{border-color:#36404b}
:root[data-theme="dark"] .ex-login-msg{background:#3a1a1a;border-color:#7f1d1d;color:#fecaca}
:root[data-theme="dark"] .ex-doubt{background:#2a2414;border-color:#b9852c}
:root[data-theme="dark"] .ex-doubt-tag{background:#5c4a1a;color:#fde68a}
:root[data-theme="dark"] .ex-doubt-h{color:#fcd34d}
:root[data-theme="dark"] .ex-doubt-tag-dispute{background:#7f1d1d;color:#fee2e2}
:root[data-theme="dark"] .ex-doubt-tag-now{background:#1e3a5f;color:#dbeafe}
:root[data-theme="dark"] .ex-strip,:root[data-theme="dark"] .ex-summary-box{border-color:#36404b}
:root[data-theme="dark"] .ex-continue{border-color:#36404b}
:root[data-theme="dark"] .ex-weak a,:root[data-theme="dark"] .ex-prog .ex-low{color:#fca5a5}
:root[data-theme="dark"] .ex-toc a,:root[data-theme="dark"] .ex-toc-side a{color:#d6d3d1}
:root[data-theme="dark"] .ex-toc-side{border-color:#36404b}
:root[data-theme="dark"] .ex-toc-side a:hover,:root[data-theme="dark"] .ex-toc-side a[aria-current]{color:var(--ex-accent)}
:root[data-theme="dark"] .ex-find,:root[data-theme="dark"] .ex-find-group{border-color:#36404b}
:root[data-theme="dark"] .ex-find-list li,:root[data-theme="dark"] .ex-find-names li{border-color:#36404b}
:root[data-theme="dark"] .ex-find-results mark,:root[data-theme="dark"] .ex-note mark.ex-find-hl{background:#1e3a8a;color:#fff}
:root[data-theme="dark"] .ex-resume{border-color:#36404b;border-left-color:var(--ex-accent);box-shadow:0 -8px 0 var(--bg),0 6px 16px -10px rgba(0,0,0,.7)}
:root[data-theme="dark"] .ex-reading{background:rgba(164,196,221,.1)}
:root[data-theme="dark"] .ex-rd-badge{background:#14532d;color:#dcfce7}
:root[data-theme="dark"] .ex-rd-bar{background:#36404b}
:root[data-theme="dark"] .ex-rd-fill{background:#a4c4dd}
:root[data-theme="dark"] .ex-ans-bar{border-color:#36404b}
:root[data-theme="dark"] .ex-ans-only[aria-pressed="true"]{color:#14181d}
:root[data-theme="dark"] body.ex-quiz .ex-q:not(.ex-done):not(.ex-unanswered){box-shadow:inset 4px 0 0 #4a6178}
:root[data-theme="dark"] .ex-cpt,:root[data-theme="dark"] .ex-cpt-form,:root[data-theme="dark"] .ex-cpt-other{border-color:#36404b}
:root[data-theme="dark"] .ex-cpt-body{border-color:#36404b}
:root[data-theme="dark"] .ex-qno{color:#e7e5e4}
:root[data-theme="dark"] .ex-cpt .ex-chip-on{color:#14181d}
</style>
"""


PREVIEW_CSS = ROOT / "admin" / "exam-preview.css"

# The admin exam editor (admin/exam-editor.js) previews a note in a script-less
# sandboxed iframe that loads only this file. EXAM_STYLE already carries the page
# variables and fonts; the base adds the page padding and the table scrolling that
# the chapter page gets from its shell and wrap_tables().
PREVIEW_BASE = """/* Generated by _gen_exam.py from EXAM_STYLE: do not edit. Used only by the admin
   exam editor's note preview (admin/exam-editor.js). */
body{margin:0;padding:16px 20px 32px;font-size:15px;line-height:1.75}
.ex-main{max-width:60rem;overflow-wrap:anywhere}
.ex-main table{display:block;overflow-x:auto}
"""


def preview_css() -> str:
    match = re.fullmatch(r"<style data-exam-style>\n(.*)</style>\n", EXAM_STYLE, re.S)
    if not match:
        raise SystemExit("EXAM_STYLE is no longer a single <style data-exam-style> block")
    return PREVIEW_BASE + match.group(1)


def content_date_argument(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {value!r}")


# Outputs no later build step rewrites: --check compares them byte for byte (the pages
# themselves are post-processed by the rest of the chain, so only their presence is checked).
EXACT = ("../data/exam/page_dates.json", "../data/exam/og_cards.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the /exam/** pages from data/exam/.")
    parser.add_argument("--check", action="store_true", help="report missing or stale outputs; write nothing")
    parser.add_argument("--content-date", type=content_date_argument,
                        help="date for new or changed pages (YYYY-MM-DD; default today)")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if args.check and args.content_date:
        parser.error("--content-date has no effect with --check")
    check = args.check
    files = build(args.content_date)
    stale = []
    preview = preview_css()
    if check:
        if not PREVIEW_CSS.exists() or PREVIEW_CSS.read_text(encoding="utf-8") != preview:
            stale.append("../admin/exam-preview.css")
    else:
        PREVIEW_CSS.write_text(preview, encoding="utf-8", newline="\n")
    for name, content in files.items():
        path = {EXACT[0]: PAGE_DATES, EXACT[1]: OG_SPECS}.get(name, OUT / name)
        if check:
            if not path.exists() or (name in EXACT and path.read_text(encoding="utf-8") != content):
                stale.append(name)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    if check:
        if stale:
            print(f"exam outputs missing or stale: {stale[:5]} (run python _gen_exam.py)")
            return 1
        return 0
    expected = {name for name in files if "/" not in name} | {"exam.js"}
    for path in OUT.iterdir():
        if path.is_file() and path.name not in expected:
            path.unlink()
    print(f"wrote {len(files)} exam files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
