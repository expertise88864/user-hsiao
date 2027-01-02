"""Every page header shows the mark that _gen_logo.py draws."""
import subprocess
import tempfile
import unittest
from pathlib import Path

import _gen_logo

ROOT = Path(__file__).resolve().parents[2]


class HeaderLogoTests(unittest.TestCase):
    def test_pages_and_templates_carry_the_current_mark(self):
        names = subprocess.run(["git", "ls-files", "-z", "*.html", "api/admin/_new.js", "new-article.py"],
                               cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8").split("\0")
        seen = 0
        for name in filter(None, names):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r'<img\b[^>]*src="/icon\.svg', name)
            for mark in _gen_logo.HEADER_MARK.findall(text):
                seen += 1
                # The English mirror is written by a parser that orders the attributes itself.
                if not name.startswith("en/"):
                    self.assertEqual(mark, _gen_logo.header_mark(), name)
                self.assertIn('stroke="currentColor"', mark, name)
        self.assertGreater(seen, 280)

    def test_the_page_tool_changes_nothing_when_up_to_date_and_leaves_the_mirror_alone(self):
        old = '<svg class="hs-logo" width="1"><path/></svg>'
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "en").mkdir()
            for name in ("index.html", "en/index.html"):
                (root / name).write_text(old, encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True, capture_output=True)
            self.assertEqual(_gen_logo.put_in_pages(root), 1)
            self.assertEqual((root / "index.html").read_text(encoding="utf-8"), _gen_logo.header_mark())
            self.assertEqual((root / "en/index.html").read_text(encoding="utf-8"), old)
            self.assertEqual(_gen_logo.put_in_pages(root), 0)


if __name__ == "__main__":
    unittest.main()
