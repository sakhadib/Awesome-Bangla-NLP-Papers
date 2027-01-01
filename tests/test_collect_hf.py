"""Unit tests for scripts/collect_hf.py card cleaning."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import collect_hf  # noqa: E402


class TestCleanCard(unittest.TestCase):
    def test_strips_standard_yaml_frontmatter(self):
        raw = "---\nlicense: mit\nlanguage:\n- bn\n---\n\n# Bangla NER\nA dataset."
        self.assertEqual(collect_hf.clean_card(raw), "Bangla NER A dataset.")

    def test_strips_frontmatter_with_bom_crlf_and_trailing_spaces(self):
        raw = "\ufeff  \r\n   \r\n---  \r\nlicense: apache-2.0\r\n---   \r\nHello Bangla."
        self.assertEqual(collect_hf.clean_card(raw), "Hello Bangla.")

    def test_strips_frontmatter_closing_at_eof(self):
        raw = "---\nlicense: mit\nlanguage:\n- bn\n---"
        self.assertEqual(collect_hf.clean_card(raw), "")

    def test_strips_lone_leading_horizontal_rule(self):
        raw = "---\nবাংলা নির্দেশাবলী (Bangla Nirdeshabali)"
        self.assertEqual(collect_hf.clean_card(raw), "বাংলা নির্দেশাবলী (Bangla Nirdeshabali)")

    def test_preserves_prose_between_horizontal_rules(self):
        raw = "---\nFirst paragraph of prose.\n---\nSecond paragraph."
        self.assertEqual(collect_hf.clean_card(raw), "First paragraph of prose. --- Second paragraph.")

    def test_preserves_heading_or_list_without_yaml_keys(self):
        self.assertEqual(
            collect_hf.clean_card("---\n# My Dataset\n---\nSummary."),
            "My Dataset --- Summary.",
        )
        self.assertEqual(
            collect_hf.clean_card("---\n- item one\n---\nSummary."),
            "- item one --- Summary.",
        )

    def test_strips_yaml_with_indented_multiline_and_comments(self):
        raw = "---\n# comment\nlicense: mit\ntags:\n  - bn\n  - nlp\n---\nActual summary."
        self.assertEqual(collect_hf.clean_card(raw), "Actual summary.")

    def test_keeps_plain_prose_and_strips_code_tables_html(self):
        raw = (
            "Intro text.\n"
            "```python\nprint('hi')\n```\n"
            "| col1 | col2 |\n"
            "<div>HTML</div> [link](https://example.com) ![img](x.png)"
        )
        cleaned = collect_hf.clean_card(raw)
        self.assertIn("Intro text.", cleaned)
        self.assertIn("link", cleaned)
        self.assertNotIn("print", cleaned)
        self.assertNotIn("col1", cleaned)
        self.assertNotIn("<div>", cleaned)
        self.assertNotIn("x.png", cleaned)


if __name__ == "__main__":
    unittest.main()
