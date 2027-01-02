"""Owner request 2026-10-18: exam chapter notes styled like the dermatology exam section.

「考題標記像是我皮膚科考試專區 用類似上標的方式做標記 也把大綱弄成像是左邊懸浮緊跟使用者的方式
 易錯陷阱欄位也用顏色淡一點如皮膚科的樣子（易混淆的也可以弄淡一點）」

- {{q:N}} citations render as small superscript links (「Q1170」, accessible name
  「考題 Q1170」) right after the tested phrase; the <mark> they cite gets the soft
  highlighter (class ex-key), other <mark>s have no marking since 2026-11-05 (owner: the underline read like the highlight).
- Page refs are grey chips; refs to other BCSC sections get a second chip colour.
- Wide screens get a sticky 「本章目錄」 left column; phones keep the inline list.
- 易錯陷阱 / 易混淆比較與口訣 boxes are soft tints with a thin left border and a small pill label.
Plus two owner-approved deletions in the same change: privacy policy section
「8. 醫療免責」 and the 「Schiffman 2000」 chip on /tools.
"""
import re
import unittest
from pathlib import Path
from unittest import mock

from bs4 import BeautifulSoup

import _gen_exam as gen

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


class CitationMarkupTests(unittest.TestCase):
    def test_cited_mark_becomes_a_key_fact_and_others_stay_plain(self):
        out = gen.key_marks("<li><mark>A</mark> 與 <mark>B</mark>。{{q:1}}</li><li><mark>C</mark>。</li>")
        self.assertEqual(out, '<li><mark class="ex-key">A</mark> 與 <mark class="ex-key">B</mark>{{q:1}}。</li>'
                              "<li><mark>C</mark>。</li>")

    def test_citation_moves_onto_the_highlighted_phrase(self):
        self.assertEqual(gen.key_marks("<p>色素性<mark>鐵質線</mark>。{{q:960}}<span>p.1</span></p>"),
                         '<p>色素性<mark class="ex-key">鐵質線</mark>{{q:960}}。<span>p.1</span></p>')
        # Without a highlighted phrase the citation still goes before the full stop.
        self.assertEqual(gen.key_marks("<li>上皮增厚。{{q:922}}</li>"), "<li>上皮增厚{{q:922}}。</li>")

    def test_a_citation_covers_only_its_own_statement(self):
        out = gen.key_marks("<li><mark>A</mark>{{q:1}}；<mark>B</mark>{{q:2}}</li><li><mark>X</mark></li><li>{{q:3}}</li>")
        self.assertEqual(out.count('class="ex-key"'), 2)
        self.assertIn("<li><mark>X</mark></li>", out)

    def test_superscript_labels_are_plain_text_not_links(self):
        # Owner 2026-10-28: the Q labels never jump to the question.
        out = gen.expand_hits("<li><mark>A</mark>{{q:922,359}}</li>", "8-6", {922, 359})
        doc = BeautifulSoup(out, "html.parser")
        sup = doc.select_one("sup.ex-qref")
        self.assertIsNotNone(sup)
        self.assertTrue(sup.previous_sibling.endswith("⁠"), "word joiner keeps the label on the phrase's line")
        self.assertEqual([s.get_text() for s in sup.select("span")], ["Q922", "Q359"])
        self.assertFalse(sup.select("a"))
        self.assertNotIn("ex-hit", out)
        self.assertNotIn("考過", out)

    def test_other_section_refs_get_their_own_chip(self):
        out = gen.expand_hits('<li>x<span class="ref">p.1</span><span class="ref">BCSC 9 p.343</span></li>', "8-6", set())
        self.assertIn('<span class="ref">p.1</span>', out)
        self.assertIn('<span class="ref ref-ext">BCSC 9 p.343</span>', out)


class NoAnswerInPublicNotesTests(unittest.TestCase):
    """Notes are public; question answers are login-only (PR #73 review, 2026-10-28)."""

    def test_answer_disclosures_are_rejected(self):
        for text in ("<li>課本寫 X。本題官方答案為 A。</li>", "<li>答案為 B。</li>", "<li>故選 C。</li>",
                     "<li>key B is the exam convention</li>", "<li>考題要的答案是外直肌</li>"):
            with self.subTest(text=text), self.assertRaises(SystemExit):
                gen.check_note_markup("6-2", text)

    def test_textbook_facts_with_citations_pass(self):
        gen.check_note_markup("6-2", "<li>上直肌附著點距角膜緣最遠（7.7 mm）{{q:640}}<span class=\"ref\">p.21</span></li>")

    def test_no_shipped_note_discloses_an_answer(self):
        for path in sorted((gen.DATA / "notes").glob("bcsc*.htm")):
            with self.subTest(note=path.name):
                self.assertIsNone(gen.ANSWER_LEAK.search(path.read_text(encoding="utf-8")))


class ChapterPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = gen.load()
        cls.version = gen.site_version()

    def page(self, key):
        return BeautifulSoup(gen.chapter_page(self.data, key, self.version), "html.parser")

    def test_every_noted_chapter_has_superscripts_and_no_old_badges(self):
        for key in self.data["notes"]:
            doc = self.page(key)
            with self.subTest(key=key):
                self.assertFalse(doc.select(".ex-hit"))
                sups = doc.select(".ex-note sup.ex-qref")
                # Chapters with no tagged questions (eg, 1-1) have notes but no citations.
                self.assertEqual(bool(sups), bool(self.data["by_chapter"].get(key)))
                self.assertFalse(doc.select(".ex-note sup.ex-qref a"))
                # Q123, Q123（114 年第 8 題） where the exam year is known, or
                # Q1800（114 年第 31 題考點・本站改寫） for a rewrite (owner 2026-11-18)
                for label in doc.select(".ex-note sup.ex-qref span"):
                    self.assertRegex(label.get_text(), r"^Q\d+(?:（\d{3} 年第 \d+ 題(?:、\d{3} 年第 \d+ 題)*）"
                                                       r"|（\d{3} 年第 \d+ 題考點・本站改寫）)?$")

    def test_sticky_outline_mirrors_the_inline_outline(self):
        key = "8-6"
        doc = self.page(key)
        main = doc.select_one("main#main-content")
        self.assertIn("ex-has-side", main["class"])
        side = main.find(True)
        self.assertEqual((side.name, side["class"], side["aria-label"]), ("nav", ["ex-toc-side"], "本章目錄"))
        self.assertEqual(side.select_one("details")["open"], "")
        self.assertEqual(side.summary.get_text(), "本章目錄")
        content = main.select_one(":scope > .ex-content")
        self.assertTrue(content.select_one(".ex-crumbs") and content.select_one("h1.ex-h1"))
        inline = [a["href"] for a in doc.select("nav.ex-toc a")]
        sticky = [a["href"] for a in side.select("a")]
        self.assertEqual(inline, sticky)
        self.assertEqual(sticky[-1], "#qs-h")
        for href in sticky:
            self.assertIsNotNone(doc.find(id=href[1:]), href)
        self.assertEqual(side.select_one(".ex-toc-qs").get_text(), f"考題（{len(self.data['by_chapter'][key])} 題）")

    def test_sticky_outline_sections_are_short_english_labels(self):
        # Owner 2026-11-02: the left outline shows English only so it stays short; the
        # inline outline keeps the full bilingual headings.
        for key in self.data["notes"]:
            doc = self.page(key)
            with self.subTest(key=key):
                sections = [a for a in doc.select("nav.ex-toc-side a")
                            if a["href"] not in ("#links-h", "#cpts-h", "#qs-h")]
                self.assertTrue(sections)
                for i, a in enumerate(sections, 1):
                    text = a.get_text()
                    self.assertRegex(text, rf"^{i}\. \S")
                    self.assertIsNone(re.search(r"[　-〿一-鿿＀-￯]", text), text)
                    self.assertEqual(a.get("lang"), "en")
                inline = [a.get_text() for a in doc.select("nav.ex-toc a")][:len(sections)]
                self.assertTrue(any(re.search(r"[一-鿿]", t) for t in inline))

    def test_every_heading_needs_an_english_outline_label(self):
        note = '<h2 id="x-s1">一、概論</h2><h2 id="x-s2">二、Tests</h2>'
        with mock.patch.object(gen.json, "loads", return_value={"6-2": {"x-s1": "Overview"}}):
            with self.assertRaises(SystemExit):
                gen.load_toc_en({"6-2": note})
        with mock.patch.object(gen.json, "loads", return_value={"6-2": {"x-s1": "概論", "x-s2": "Tests"}}):
            with self.assertRaises(SystemExit):
                gen.load_toc_en({"6-2": note})

    def test_chapters_without_notes_keep_the_plain_layout(self):
        # Every chapter has notes since 2026-11-04, so drop one chapter's notes.
        key = "8-6"
        data = {**self.data, "notes": {k: v for k, v in self.data["notes"].items() if k != key}}
        doc = BeautifulSoup(gen.chapter_page(data, key, self.version), "html.parser")
        self.assertFalse(doc.select(".ex-toc-side, .ex-content"))
        self.assertNotIn("ex-has-side", doc.select_one("main")["class"])

    def test_legend_explains_the_markers(self):
        legend = self.page("8-6").select_one(".ex-notes .ex-legend")
        self.assertIn("考過（後附題號）", legend.get_text())
        self.assertIn("門檻值", legend.get_text())
        self.assertNotIn("底線", legend.get_text())
        self.assertIn("易錯陷阱", legend.get_text())


class ExamStyleTests(unittest.TestCase):
    css = gen.EXAM_STYLE

    def test_sticky_outline_only_on_wide_screens(self):
        self.assertIn(".ex-toc-side{display:none}", self.css)
        wide = re.search(r"@media \(min-width:1100px\)\{(.*?)\}\n", self.css).group(1)
        self.assertIn("position:sticky", wide)
        self.assertIn("overflow:auto", wide)
        self.assertIn(".ex-has-side .ex-toc{display:none}", wide)

    def test_css_has_no_broken_escape(self):
        # EXAM_STYLE is a normal string: a CSS escape such as "\\2212" becomes a control character.
        self.assertNotRegex(self.css, r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
        self.assertIn('.ex-toc details[open]>summary::before{content:"−"}', self.css)

    def test_dark_mode_keeps_the_coloured_rules(self):
        # The left bar of 繼續閱讀 and the top rule of a mock result are their only edges;
        # dark mode takes their colours from the variables, never a flat border-color.
        for name in (".ex-continue", ".ex-mock-result"):
            self.assertNotRegex(self.css, r'\[data-theme="dark"\] ' + re.escape(name) + r'[^{\n]*\{[^}]*border-color')

    def test_trap_and_tip_boxes_are_soft(self):
        self.assertIn(".ex-note .ex-trap{background:#fef5f5;border-left:3px solid #f87171", self.css)
        self.assertNotIn("⚠", self.css)
        self.assertRegex(self.css, r"\.ex-note \.hs-tip-box\{background:#f3f9f5;border-left:3px solid")
        self.assertNotRegex(self.css, r"\.ex-hit(?!box)")


class OwnerDeletionTests(unittest.TestCase):
    def test_privacy_policy_has_no_medical_disclaimer_section(self):
        for rel in ("privacy.html", "en/privacy.html"):
            html = read(rel)
            body = re.sub(r"<footer\b.*?</footer>", "", html.split("<body", 1)[1], flags=re.S)
            with self.subTest(page=rel):
                self.assertNotIn("醫療免責", body)
                self.assertNotIn("Medical disclaimer", body)
                numbers = [int(n) for n in re.findall(r'<h2 [^>]*\bdata-zh="(\d+)\. ', html)]
                self.assertEqual(numbers, list(range(1, len(numbers) + 1)))
        self.assertNotIn("醫療衛教內容與個人醫療建議的界線", read("privacy.html"))

    def test_tools_page_drops_the_schiffman_label_but_keeps_the_tool(self):
        for rel in ("tools.html", "en/tools.html"):
            html = read(rel)
            with self.subTest(page=rel):
                self.assertNotIn("Schiffman 2000", html)
                self.assertIn('data-calc="osdi"', html)
                self.assertIn('<span class="ref">DEWS II 2017</span>', html)


if __name__ == "__main__":
    unittest.main()
