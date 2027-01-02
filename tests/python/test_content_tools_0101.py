import json
import unittest
from pathlib import Path
from unittest import mock

import _check_absolute_claims as absolute
import _check_pagefind_fresh as fresh
import _check_pubmed_refs as refs
import _normalize_reviewed_by as reviewed
import _run_pagefind as pagefind
import _submit_indexnow as indexnow

ROOT = Path(__file__).resolve().parents[2]


class AbsoluteClaims(unittest.TestCase):
    def test_promises_are_found(self):
        for text in ('這個手術保證根治。', '<p>雷射後<strong>完全治癒</strong>，不用回診。</p>', '不痛，一勞永逸。'):
            self.assertEqual(len(absolute.claims(text)), 1, text)

    def test_denials_and_questions_are_not_promises(self):
        for text in ('青光眼無法完全治癒。', '別期待「一勞永逸」。', '開完青光眼手術後就一勞永逸嗎？', '沒有任何藥水保證有效'):
            self.assertEqual(absolute.claims(text), [], text)


class SearchIndex(unittest.TestCase):
    def test_private_pages_are_never_indexable(self):
        pages = pagefind.indexable(ROOT)
        self.assertIn('blog/dry-eye-myths.html', pages)
        self.assertFalse([p for p in pages if p.startswith(('exam/', 'admin')) or 'reset-sw' in p])
        self.assertNotIn('blog/red-eye-conjunctivitis.html', pages, 'noindex draft')

    def test_committed_index_matches_the_public_pages(self):
        self.assertEqual(fresh.indexed(ROOT), set(pagefind.indexable(ROOT)))


class IndexNow(unittest.TestCase):
    def test_routes(self):
        self.assertEqual([indexnow.route(p) for p in ('index.html', 'en/index.html', 'blog/index.html', 'blog/a-b.html')],
                         ['/', '/en', '/blog', '/blog/a-b'])

    def test_only_reader_visible_changes_count(self):
        page = '<title>A</title><header>{h}</header><main><p>{b}</p><img src="/x.png?v={v}"></main>'
        base = indexnow.reader_text(page.format(h='old', b='text', v=1))
        self.assertEqual(base, indexnow.reader_text(page.format(h='new', b='text', v=2)))
        self.assertNotEqual(base, indexnow.reader_text(page.format(h='old', b='edited', v=1)))

    def test_opening_a_noindex_page_counts(self):
        page = '<title>A</title>{r}<main><p>same words</p></main>'
        held = page.format(r='<meta name="robots" content="noindex, follow" />')
        opened = page.format(r='<meta name="robots" content="index, follow" />')
        self.assertNotEqual(indexnow.reader_text(held), indexnow.reader_text(opened))
        with mock.patch.object(indexnow, 'indexable', return_value=['index.html']), \
                mock.patch.object(indexnow.subprocess, 'run'), \
                mock.patch.object(indexnow, 'previous', side_effect=lambda sha, p: (ROOT / p).read_text(encoding='utf-8')
                                  .replace('<title>', '<meta name="robots" content="noindex" /><title>', 1)):
            self.assertEqual(indexnow.changed_pages('old'), ['index.html'])

    def test_nothing_is_sent_before_production_serves_the_page(self):
        with mock.patch.object(indexnow, 'live', side_effect=lambda p: p == 'a.html'), \
                mock.patch.object(indexnow.time, 'sleep'):
            self.assertEqual(indexnow.wait_until_live(['a.html', 'b.html'], 0), ['a.html'])


class ReviewDates(unittest.TestCase):
    PAGE = '<meta property="article:modified_time" content="2027-03-03">"datePublished":"2026-05-04","lastReviewed":"2027-03-03"'

    def test_an_edit_never_moves_the_review_date(self):
        ledger = {'x': {'date': '2026-06-01', 'source': 'reviewed'}}
        out, _ = reviewed.normalize(self.PAGE, reviewed.review_date('x', self.PAGE, ledger))
        self.assertIn('"lastReviewed":"2026-06-01"', out)
        out, _ = reviewed.normalize(self.PAGE, reviewed.review_date('new-article', self.PAGE, ledger))
        self.assertIn('"lastReviewed":"2026-05-04"', out)

    def test_ledger_covers_the_articles_and_is_never_later_than_the_page_says(self):
        ledger = json.loads((ROOT / '_review_dates.json').read_text(encoding='utf-8'))
        for slug in set(ledger) - {'_README'}:
            page = (ROOT / 'blog' / f'{slug}.html').read_text(encoding='utf-8')
            self.assertIn(f'"lastReviewed":"{ledger[slug]["date"]}"', page, slug)


class References(unittest.TestCase):
    REF = {'author': 'Yam', 'years': ['2019'], 'title': 'Low-Concentration Atropine for Myopia Progression.'}

    def test_citation_must_name_the_linked_article(self):
        self.assertIsNone(refs.page_problem('Yam JC, et al. LAMP. Ophthalmology. 2019;126:113', self.REF))
        self.assertIn('first author', refs.page_problem('Lam CS, et al. 2019;104', self.REF))

    def test_exam_reference_year(self):
        cited = {'title': 'Low-Concentration Atropine for Myopia Progression', 'year': 2012, 'source': 'Ophthalmology'}
        self.assertIn('year', refs.record_problem(cited, self.REF))
        self.assertIsNone(refs.record_problem({**cited, 'source': 'StatPearls'}, self.REF))


if __name__ == '__main__':
    unittest.main()
