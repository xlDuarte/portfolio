"""The site generator must produce the same bytes on Windows and on Linux.

CI fails when the committed ``site/`` differs from a fresh Linux build, so a build on
Windows may not introduce CRLF line endings or backslashes in URLs.
"""
from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path, PureWindowsPath
from unittest import mock

try:
    import bs4  # noqa: F401
except ImportError:
    raise unittest.SkipTest("beautifulsoup4 is not installed (requirements/site.txt)")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_site as B  # noqa: E402


class TestPortableBuild(unittest.TestCase):
    def test_write_lf_never_writes_crlf(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "page.html"
            B.write_lf(file, "<p>ação</p>\n<p>fim</p>\n")
            self.assertEqual(file.read_bytes(), "<p>ação</p>\n<p>fim</p>\n".encode("utf-8"))

    def test_every_write_goes_through_write_lf(self):
        """A direct write_text would bring CRLF back on Windows; Linux CI could not see it."""
        source = (ROOT / "scripts" / "build_site.py").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"\.write_text\(", source)), 1, "use write_lf() to write site files")

    def test_url_path_uses_forward_slashes_for_windows_paths(self):
        site = PureWindowsPath(r"C:\repo\site")
        with mock.patch.object(B, "SITE", site):
            self.assertEqual(B.url_path(site / "cases" / "018"), "/cases/018")
            self.assertEqual(B.url_path(site / "cases" / "018" / "interactive.html"), "/cases/018/interactive.html")

    def test_published_links_have_no_backslash(self):
        bad = [str(f.relative_to(B.SITE)) for f in sorted(B.SITE.rglob("*.html"))
               if re.search(r'(?:href|src)="/[^"]*\\', f.read_text(encoding="utf-8"))]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
