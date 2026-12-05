"""Tests for sanitization helpers."""

from __future__ import annotations

import unittest

from dcp import escape_html, sanitize_html, sanitize_text


class SanitizeTextTests(unittest.TestCase):
    def test_strips_control_characters(self):
        self.assertEqual(sanitize_text("hello\x00\x07world"), "helloworld")

    def test_collapses_whitespace(self):
        self.assertEqual(sanitize_text("a   b\tc"), "a b c")

    def test_truncates_with_ellipsis(self):
        out = sanitize_text("abcdefghij", max_length=5)
        self.assertEqual(out, "abcd…")
        self.assertEqual(len(out), 5)

    def test_none_becomes_empty(self):
        self.assertEqual(sanitize_text(None), "")

    def test_non_string_coerced(self):
        self.assertEqual(sanitize_text(42), "42")


class EscapeHtmlTests(unittest.TestCase):
    def test_escapes_markup(self):
        self.assertEqual(escape_html("<script>alert(1)</script>"), "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_escapes_quotes(self):
        self.assertEqual(escape_html('"x"'), "&quot;x&quot;")


class SanitizeHtmlTests(unittest.TestCase):
    def test_external_markup_is_escaped_not_rendered(self):
        out = sanitize_html("<b>bold</b> & <script>x</script>")
        self.assertNotIn("<b>", out)
        self.assertIn("&lt;b&gt;", out)
        self.assertIn("&lt;script&gt;", out)

    def test_long_input_truncated_before_escaping(self):
        out = sanitize_html("x" * 100, max_length=10)
        self.assertEqual(len(out), 10)
        self.assertTrue(out.endswith("…"))


if __name__ == "__main__":
    unittest.main()
