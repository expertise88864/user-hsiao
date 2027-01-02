from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import _extract_critical_css as critical


class SummaryCriticalCss(unittest.TestCase):
    def test_body_text_uses_the_device_fonts_from_the_first_paint(self):
        source = (ROOT / 'assets/app.css').read_text(encoding='utf-8')
        self.assertRegex(source, r"\.font-sans\s*\{ font-family:-apple-system,BlinkMacSystemFont,")
        self.assertNotIn('@font-face', critical.build_critical_css(source))

    def test_font_faces_are_not_inlined(self):
        for body in ['font-family:"Other";src:local("Arial");', 'font-family:"Other";src:url("remote.woff2");']:
            with self.subTest(body=body):
                self.assertEqual(critical.build_critical_css('@font-face{' + body + '}'), '')

    def test_no_page_downloads_a_body_text_font(self):
        found = [str(path.relative_to(ROOT)) for pattern in ('*.html', 'blog/*.html', 'en/**/*.html', 'exam/**/*.html', 'tools/*.html', 'api/admin/_new.js')
                 for path in ROOT.glob(pattern) if 'Noto+Sans+TC' in path.read_text(encoding='utf-8')]
        self.assertEqual(found, [])

    def test_media_and_supports_keep_their_conditions(self):
        result = critical.build_critical_css(
            '@media (min-width:640px){main .tldr{padding:1px}.noncritical{color:red}}'
            '@supports (font-size-adjust:ic-width 1){main h1{font-size-adjust:ic-width 1}}')
        self.assertIn('@media (min-width:640px){main .tldr{padding:1px}}', result)
        self.assertIn('@supports (font-size-adjust:ic-width 1){main h1{font-size-adjust:ic-width 1}}', result)
        self.assertNotIn('.noncritical', result)

    def test_regeneration_updates_one_inline_block_and_reaches_fixed_point(self):
        source = '<head><link rel="stylesheet" href="/assets/app.css?v=1"><style data-critical-css>old</style></head>'
        updated, changed = critical.patch_html(source, '.font-sans{color:red}')
        self.assertTrue(changed)
        self.assertEqual(updated.count('data-critical-css'), 1)
        self.assertEqual(critical.patch_html(updated, '.font-sans{color:red}'), (updated, False))
        self.assertIn('href="/assets/app.css?v=1"', updated)


if __name__ == '__main__':
    unittest.main()
