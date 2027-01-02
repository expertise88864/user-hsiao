"""Every page header shows the mark that _gen_logo.py draws."""
import subprocess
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


if __name__ == "__main__":
    unittest.main()
