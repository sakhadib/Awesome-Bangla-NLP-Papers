"""Unit tests for scripts/collect_openreview.py."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import collect_openreview as orv  # noqa: E402


class TestMatchingAndKeys(unittest.TestCase):
    def test_norm_title_ignores_case_punctuation_and_braces(self):
        self.assertEqual(
            orv.norm_title("{BaFCo}: A Document-Understanding Benchmark!"),
            "bafcoadocumentunderstandingbenchmark",
        )

    def test_surname_handles_both_name_formats(self):
        self.assertEqual(orv.surname("Sakhawat, Adib"), "sakhawat")
        self.assertEqual(orv.surname("Adib Sakhawat"), "sakhawat")

    def test_seen_exact_and_fuzzy_dedup(self):
        seen = orv.Seen()
        seen.add("Bangla Sentiment Analysis Using Transformer Models", "Jane Doe")
        self.assertTrue(seen.has("bangla sentiment analysis using transformer models!", "Other Author"))
        # 6 of 7 words with len > 2 shared (0.857 >= FUZZY 0.8) with matching first-author surname.
        self.assertTrue(seen.has("Bangla Sentiment Analysis Using Transformer Models in News", "Doe, Jane"))
        self.assertFalse(seen.has("Bangla Sentiment Analysis Using Transformer Models in News", "Someone Else"))

    def test_to_bibtex_deduplicates_keys_and_sets_entry_type(self):
        taken = set()
        rec = {
            "id": "abc123",
            "title": "Bangla Form Parsing",
            "authors": ["Jane Doe"],
            "venue": "arXiv",
            "year": 2026,
            "html": "https://arxiv.org/abs/2601.00001",
            "pdf": "https://arxiv.org/pdf/2601.00001",
            "abstract": "Short abstract.",
        }
        e1 = orv.to_bibtex(rec, taken)
        e2 = orv.to_bibtex(rec, taken)
        self.assertTrue(e1.startswith("@article{doe-2026-bangla,"))
        self.assertTrue(e2.startswith("@article{doe-2026-bangla-2,"))

    def _rec(self, i, title, html=""):
        return {"id": i, "title": title, "authors": [], "venue": "IMCOM 2022", "year": 2022,
                "html": html, "pdf": "", "abstract": "", "content": {}}

    def test_a_new_paper_never_takes_an_old_papers_key(self):
        old = orv.to_bibtex(self._rec("old1", "Bangla-BERT for Language Understanding"), set())
        self.assertIn("{anon-2022-bangla,", old)
        prev = orv.previous_keys(old + "\n\n" + orv.to_bibtex(self._rec("gone", "Speech in Bangla"), set()))
        recs = [self._rec("new1", "Bangla Character Recognition"), self._rec("old1", "Bangla-BERT for Language Understanding"),
                self._rec("new2", "Speech for Bengali")]
        with mock.patch.multiple(orv, about_bangla=lambda r: True, published=lambda r: True, rank=lambda r: 0):
            entries, _ = orv.collect(orv.Seen(), set(), fetched=(recs, {}, True), previous=prev)
        keys = {orv.get_field(e, "openreview")[-4:]: e.split("{")[1].split(",")[0] for e in entries}
        self.assertEqual(keys, {"old1": "anon-2022-bangla", "new1": "anon-2022-bangla-2", "new2": "anon-2022-speech-2"})

    def test_publons_links_become_openreview_links(self):
        e = orv.to_bibtex(self._rec("x", "Bangla Digits", "https://publons.com/wos-op/publon/1/"), set())
        self.assertEqual(orv.get_field(e, "url"), "https://openreview.net/forum?id=x")


if __name__ == "__main__":
    unittest.main()
