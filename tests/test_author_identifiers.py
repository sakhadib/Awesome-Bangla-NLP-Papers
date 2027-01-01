"""Author identifier presentation and link behavior."""
import sys
import unittest
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_pages import person_sidebar
import orcid_view

ORCID = "0000-0000-0000-0001"
OPENALEX = "A123"
ORCID_URL = "https://orcid.org/" + ORCID
OPENALEX_URL = "https://openalex.org/" + OPENALEX


class Links(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.links = []
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs))


class AuthorIdentifiersTests(unittest.TestCase):
    def sidebar(self, profile, public=None, coauthors=None):
        coauthors = Counter({"partner": 2}) if coauthors is None else coauthors
        return person_sidebar([], coauthors, {"partner": "Partner"}, profile,
                              "Example", "author/example.html", public)[1]

    def assert_new_tab(self, markup, url):
        matching = [link for link in Links(markup).links if link.get("href") == url]
        self.assertTrue(matching)
        for link in matching:
            self.assertEqual(link.get("target"), "_blank")
            self.assertEqual(set(link.get("rel", "").split()), {"noopener", "noreferrer"})

    def test_openalex_has_own_section_after_coauthors(self):
        markup = self.sidebar({"openalex": [OPENALEX]})
        self.assertLess(markup.index("Co-authors"), markup.index("Author identifiers"))
        self.assertIn('<h2>Author identifiers</h2><ul class="side-l">', markup)
        self.assert_new_tab(markup, OPENALEX_URL)
        partner = next(link for link in Links(markup).links if "partner.html" in link.get("href", ""))
        self.assertNotIn("target", partner)

    def test_orcid_only_has_correct_source_label(self):
        markup = self.sidebar({"orcid": ORCID})
        self.assertIn("ORCID (via OpenAlex):", markup)
        self.assertNotIn(OPENALEX_URL, markup)
        self.assert_new_tab(markup, ORCID_URL)

    def test_both_identifiers_are_grouped(self):
        markup = self.sidebar({"orcid": ORCID, "openalex": [OPENALEX, "A456"]})
        self.assertEqual(markup.count("Author identifiers"), 1)
        self.assert_new_tab(markup, ORCID_URL)
        self.assert_new_tab(markup, OPENALEX_URL)
        self.assert_new_tab(markup, "https://openalex.org/A456")

    def test_public_orcid_appears_in_identifiers_not_links(self):
        public = {"orcid": ORCID, "links": [["Website", "https://example.org"],
                                             ["ORCID", ORCID_URL]], "reviews": 2}
        markup = self.sidebar({"openalex": [OPENALEX]}, public)
        self.assertIn("<h2>Links</h2>", markup)
        self.assertNotIn(">ORCID</a>", markup)
        self.assertIn("2 peer reviews recorded on ORCID", markup)
        self.assertIn("ORCID: ", markup)
        self.assert_new_tab(markup, ORCID_URL)
        self.assert_new_tab(markup, OPENALEX_URL)
        website = next(link for link in Links(markup).links if link.get("href") == "https://example.org")
        self.assertNotIn("target", website)

    def test_public_orcid_without_other_links_has_no_empty_links_section(self):
        markup = self.sidebar({}, {"orcid": ORCID})
        self.assertNotIn("<h2>Links</h2>", markup)
        self.assertIn("Author identifiers", markup)
        self.assert_new_tab(markup, ORCID_URL)

    def test_review_count_wording_is_preserved(self):
        for count, expected in (
            (0, ""),
            (1, '<p class="side-p">1 peer review recorded on ORCID.</p>'),
            (2, '<p class="side-p">2 peer reviews recorded on ORCID.</p>'),
            (1000, '<p class="side-p">1,000 peer reviews recorded on ORCID.</p>'),
        ):
            with self.subTest(count=count):
                self.assertEqual(orcid_view.side({"orcid": ORCID, "reviews": count}), expected)

    def test_no_identifiers_has_no_empty_section(self):
        self.assertNotIn("Author identifiers", self.sidebar({}))

    def test_single_author_with_identifier(self):
        markup = self.sidebar({"openalex": [OPENALEX]}, coauthors=Counter())
        self.assertNotIn("Co-authors", markup)
        self.assertIn("Author identifiers", markup)

    def test_other_research_orcid_link_opens_in_new_tab(self):
        public = {"orcid": ORCID, "other": [{"t": "Other paper"}], "works": 2}
        markup = orcid_view.after_papers(public, lambda title, body, note="": body + note)
        self.assert_new_tab(markup, ORCID_URL)

    def test_non_identifier_links_keep_existing_target(self):
        self.assertNotIn("target=", orcid_view.a("https://example.org/orcid.org", "Website"))
        self.assertNotIn("target=", orcid_view.a("https://orcid.org.example.com", "Website"))


if __name__ == "__main__":
    unittest.main()
