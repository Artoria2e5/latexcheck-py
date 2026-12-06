import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from latexcheck import html_to_console


class HtmlTests(unittest.TestCase):
    def test_emphasis_allows_nested_markup(self):
        self.assertEqual(html_to_console("<em>a <code>b</code></em>", rich_text=False), "a b")

    def test_emphasis_allows_escaped_angle_bracket(self):
        self.assertEqual(html_to_console("<em>a &lt; b</em>", rich_text=False), "a < b")

    def test_anchor_allows_nested_markup(self):
        self.assertEqual(
            html_to_console('<a href="u">a <code>b</code></a>', rich_text=False),
            "[a b](u)",
        )
