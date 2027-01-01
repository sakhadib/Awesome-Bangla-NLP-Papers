"""Offline regression tests for author identities (fictional IDs, not real people)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from author_identity import align, extract, match_key, openalex_id, orcid, resolve
from enrich import record

# Valid checksums on artificial inputs; no claim about registration/ownership.
O1 = "0000-0000-0000-0001"
O2 = "0000-0000-0000-001X"


def row(name, a=None, o=None, display=None):
    return {"name": name, "id": a, "orcid": o, "display": display or name}


def run(bylines, rows):
    papers = [{"k": str(i), "a": names[:]} for i, names in enumerate(bylines)]
    meta = {str(i): {"authorships": r} for i, r in enumerate(rows)}
    profiles, aliases = resolve(papers, meta)
    return papers, profiles, aliases


class IdentifierTests(unittest.TestCase):
    def test_orcid_formats_and_checksum(self):
        self.assertEqual(orcid(" https://orcid.org/" + O1 + " "), O1)
        self.assertEqual(orcid(O2.lower()), O2)
        for invalid in (None, 123, "", "0000-0000-0000-0002", "https://example.org/" + O1,
                        O1 + "/other", "0000-0000-0000-000１", "০০০০-0000-0000-0001"):
            self.assertIsNone(orcid(invalid), invalid)

    def test_openalex_formats_and_validation(self):
        self.assertEqual(openalex_id("https://openalex.org/A123"), "A123")
        self.assertEqual(openalex_id("a123"), "A123")
        for invalid in (None, "", "W123", "A0", "https://evil.test/A123", "A123?x", "A9999999999", "A5317838346", "A1২3", "A1３"):
            self.assertIsNone(openalex_id(invalid))

    def test_enrichment_preserves_order_and_same_name_authorships(self):
        work = {"id": "https://openalex.org/W1", "authorships": [
            {"raw_author_name": "Test, Person", "author": {"id": "https://openalex.org/A1", "orcid": O1}},
            {"raw_author_name": "Person Test", "author": {"id": "A2", "orcid": O2}},
            {"raw_author_name": "Missing ID", "author": None},
            None,
        ]}
        out = record(work)
        self.assertEqual(out["a"], ["Person Test", "Missing ID"])
        self.assertEqual([r["id"] for r in out["authorships"]], ["A1", "A2", None])
        self.assertEqual([r["orcid"] for r in out["authorships"]], [O1, O2, None])

    def test_missing_metadata(self):
        self.assertEqual(extract({}), [])
        self.assertEqual(record({"id": "W1"})["authorships"], [])


class RefreshPipelineTests(unittest.TestCase):
    """Exercise the cache refresh and site builder without a live API quota."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.cache = self.root / "openalex.json"
        (self.root / "papers.bib").write_text(
            '@article{one,\n title={First work},\n author={Same Name},\n year={2025}\n}\n'
            '@article{two,\n title={Second work},\n author={Same Name},\n year={2025}\n}\n'
            '@article{three,\n title={Third work},\n year={2025}\n}\n',
            encoding="utf-8",
        )
        self.old = {"papers": {k: {"id": "W" + str(i), "a": ["Same Name"], "refs": [], "n": 0, "pdf": ""}
                               for i, k in enumerate(("one", "two", "three"), 1)}, "tried": {}}
        self.cache.write_text(json.dumps(self.old), encoding="utf-8")

    @staticmethod
    def work(i, pairs, refs=()):
        return {"id": f"https://openalex.org/W{i}", "authorships": [
            {"raw_author_name": "Same Name", "author": {"id": f"https://openalex.org/{a}",
                                                         "orcid": f"https://orcid.org/{o}"}}
            for a, o in pairs], "referenced_works": [f"https://openalex.org/W{r}" for r in refs],
            "cited_by_count": 4, "locations": []}

    def test_refresh_cache_to_site_with_same_name_authors(self):
        import enrich
        import build_site
        works = [self.work(1, [("A1", O1)], [2]), self.work(2, [("A2", O2)]),
                 self.work(3, [("A1", O1), ("A2", O2)])]
        with patch.object(enrich, "BIB_DIR", self.root), patch.object(enrich, "OUT", self.cache), \
             patch.object(enrich, "call", return_value=works) as call, \
             patch.object(sys, "argv", ["enrich.py", "--no-search"]):
            self.assertEqual(enrich.main(), 0)
            self.assertEqual(call.call_count, 1)
        saved = json.loads(self.cache.read_text())["papers"]
        self.assertEqual(saved["one"]["refs"], ["two"])
        self.assertEqual(len(saved["three"]["authorships"]), 2)
        with patch.object(build_site, "BIB_DIR", self.root), patch.object(build_site, "RESULTS", self.root):
            meta, papers = build_site.build()
        by_key = {p["k"]: p for p in papers}
        self.assertNotEqual(by_key["one"]["ai"], by_key["two"]["ai"])
        self.assertEqual(by_key["three"]["ai"], by_key["one"]["ai"] + by_key["two"]["ai"])
        self.assertEqual(by_key["three"]["a"], ["Same Name", "Same Name"])
        self.assertEqual(len(meta["author_profiles"]), 2)
        self.assertEqual(by_key["one"]["refs"], ["two"])

    def test_failed_refresh_does_not_overwrite_old_cache(self):
        import enrich
        previous_bytes = self.cache.read_bytes()
        with patch.object(enrich, "BIB_DIR", self.root), patch.object(enrich, "OUT", self.cache), \
             patch.object(enrich, "call", side_effect=RuntimeError("HTTP 429")), \
             patch.object(sys, "argv", ["enrich.py", "--no-search"]):
            with self.assertRaisesRegex(RuntimeError, "429"):
                enrich.main()
        self.assertEqual(self.cache.read_bytes(), previous_bytes)


class AlignmentTests(unittest.TestCase):
    def test_reordered_byline(self):
        self.assertEqual([r["id"] for r in align(["Avi Test", "Sam Test"],
                         [row("Sam Test", "A2"), row("Avi Test", "A1")])], ["A1", "A2"])

    def test_partial_match_without_positional_guess(self):
        self.assertEqual(align(["Avi Test", "Sam Test"], [row("Wrong Name", "A1"), row("Sam Test", "A2")]),
                         [{}, row("Sam Test", "A2")])

    def test_ambiguous_reordered_byline(self):
        self.assertEqual(align(["Same Name"], [row("Same Name", "A1"), row("Same Name", "A2")]), [{}])

    def test_raw_name_takes_precedence(self):
        self.assertEqual(align(["Different Person"], [row("Raw Author", "A1", O1, "Different Person")]), [{}])

    def test_bengali_distinctions_and_normalization(self):
        import unicodedata
        self.assertNotEqual(match_key("রিমা"), match_key("রামা"))
        self.assertEqual(match_key("নয়ন"), match_key(unicodedata.normalize("NFD", "নয়ন")))
        self.assertNotEqual(match_key("আ বি"), match_key("আবি"))

    def test_latin_accents_initials(self):
        self.assertEqual(match_key("A. K. José"), match_key("AK Jose"))


class ResolutionTests(unittest.TestCase):
    def test_same_name_different_orcids(self):
        p, profiles, older = run([["Same Name"], ["Same Name"]],
                                 [[row("Same Name", "A1", O1)], [row("Same Name", "A2", O2)]])
        self.assertNotEqual(p[0]["ai"], p[1]["ai"])
        self.assertEqual(p[0]["a"], p[1]["a"])
        self.assertEqual(set(older["same-name"]), set(profiles))

    def test_two_orcids_with_two_shared_coauthors_are_one_person(self):
        team = [row("First Friend"), row("Second Friend")]
        names = ["Same Name", "First Friend", "Second Friend"]
        p, profiles, _ = run([names, names], [[row("Same Name", "A1", O1), *team], [row("Same Name", "A2", O2), *team]])
        self.assertEqual(p[0]["ai"][0], "same-name")
        self.assertEqual(p[1]["ai"][0], "same-name")
        self.assertIn(profiles["same-name"]["orcid"], {O1, O2})

    def test_one_shared_coauthor_is_not_enough_to_join(self):
        names = ["Same Name", "First Friend"]
        p, _, _ = run([names, names], [[row("Same Name", "A1", O1), row("First Friend")],
                                       [row("Same Name", "A2", O2), row("First Friend")]])
        self.assertNotEqual(p[0]["ai"][0], p[1]["ai"][0])

    def test_people_named_on_the_same_paper_are_never_joined(self):
        both = ["Same Name", "Same Name", "First Friend", "Second Friend"]
        one = ["Same Name", "First Friend", "Second Friend"]
        team = [row("First Friend"), row("Second Friend")]
        p, _, _ = run([both, one, one], [[row("Same Name", "A1", O1), row("Same Name", "A2", O2), *team],
                                         [row("Same Name", "A1", O1), *team], [row("Same Name", "A2", O2), *team]])
        self.assertNotEqual(p[1]["ai"][0], p[2]["ai"][0])

    def test_same_orcid_different_spellings_and_openalex_ids(self):
        p, profiles, _ = run([["A. K. Sam"], ["AK Sam"]], [[row("A. K. Sam", "A1", O1)], [row("AK Sam", "A2", O1)]])
        self.assertEqual(p[0]["ai"], p[1]["ai"])
        self.assertEqual(len(profiles), 1)
        self.assertEqual(next(iter(profiles.values()))["openalex"], ["A1", "A2"])

    def test_openalex_ids_never_split_name(self):
        p, profiles, _ = run([["Sam Test"]] * 4,
                       [[row("Sam Test", "A1")], [row("Sam Test", "A2")], [], [row("Sam Test", "A3")]])
        self.assertEqual([x["ai"] for x in p], [["sam-test"]] * 4)
        self.assertEqual(profiles["sam-test"]["openalex"], ["A1", "A2", "A3"])

    def test_unambiguous_orcid_propagation_within_confirmed_homonyms(self):
        p, profiles, older = run([["Sam Test"]] * 4,
            [[row("Sam Test", "A1", O1)], [row("Sam Test", "A2", O2)], [row("Sam Test", "A1")], []])
        self.assertEqual(p[0]["ai"], p[2]["ai"])
        self.assertNotEqual(p[0]["ai"], p[1]["ai"])
        self.assertTrue(profiles[p[3]["ai"][0]]["unresolved"])
        self.assertEqual(set(older["sam-test"]), set(profiles))

    def test_different_names_not_merged_by_openalex(self):
        p, profiles, _ = run([["Sam Test"], ["Another Person"]],
            [[row("Sam Test", "A1")], [row("Another Person", "A1")]])
        self.assertEqual(set(profiles), {"sam-test", "another-person"})
        self.assertNotEqual(p[0]["ai"], p[1]["ai"])

    def test_77_papers_remain_a_single_profile_with_partial_coverage(self):
        bylines = [["Sivaji Bandyopadhyay"]] * 77
        rows = [[row("Sivaji Bandyopadhyay", "A1", O1)]] * 64 + [[]] * 13
        p, profiles, aliases = run(bylines, rows)
        self.assertEqual(set(profiles), {"sivaji-bandyopadhyay"})
        self.assertEqual(sum("sivaji-bandyopadhyay" in paper["ai"] for paper in p), 77)
        self.assertEqual(profiles["sivaji-bandyopadhyay"]["orcid"], O1)
        self.assertTrue(profiles["sivaji-bandyopadhyay"]["name_only"])
        self.assertFalse(aliases)

    def test_single_orcid_and_multiple_openalex_ids_keep_name_url(self):
        p, profiles, _ = run([["Ram Sarkar"]] * 4,
            [[row("Ram Sarkar", "A1", O1)], [row("Ram Sarkar", "A2")], [], [row("Ram Sarkar", "A3", O1)]])
        self.assertEqual([x["ai"] for x in p], [["ram-sarkar"]] * 4)
        self.assertEqual(profiles["ram-sarkar"]["orcid"], O1)
        self.assertEqual(profiles["ram-sarkar"]["openalex"], ["A1", "A2", "A3"])

    def test_conflicting_orcids_never_merge_or_propagate(self):
        p, profiles, _ = run([["Sam Test"]] * 3,
            [[row("Sam Test", "A1", O1)], [row("Sam Test", "A1", O2)], [row("Sam Test", "A1")]])
        self.assertEqual(len(profiles), 3)
        self.assertTrue(all(x["conflict"] for x in profiles.values()))
        self.assertIsNone(profiles[p[2]["ai"][0]]["orcid"])

    def test_work_level_orcid_precedence_and_conflict(self):
        r = dict(row("Sam Test", "A1", O1), raw_orcid=O2)
        p, profiles, _ = run([["Sam Test"], ["Sam Test"]], [[r], [row("Sam Test", "A1")]])
        self.assertEqual(profiles[p[0]["ai"][0]]["orcid"], O2)
        self.assertEqual(p[0]["ai"], p[1]["ai"])
        self.assertEqual(set(profiles), {"sam-test"})
        self.assertTrue(all(profile["conflict"] for profile in profiles.values()))

    def test_multiple_observed_orcids_abstain_without_work_level_id(self):
        r = dict(row("Sam Test", "A1", O1), observed_orcids=[O1, O2])
        p, profiles, _ = run([["Sam Test"]], [[r]])
        self.assertIsNone(profiles[p[0]["ai"][0]]["orcid"])
        self.assertTrue(profiles[p[0]["ai"][0]]["conflict"])

    def test_special_openalex_ids_do_not_group_unrelated_authors(self):
        p, profiles, _ = run([["First Name"], ["Other Name"]],
            [[row("First Name", "A9999999999")], [row("Other Name", "A9999999999")]])
        self.assertEqual(len(profiles), 2)
        self.assertNotEqual(p[0]["ai"], p[1]["ai"])

    def test_name_only_attaches_when_no_distinct_orcid(self):
        p, profiles, _ = run([["Sam Test"]] * 3, [[row("Sam Test", "A1", O1)], [], []])
        self.assertEqual([x["ai"] for x in p], [["sam-test"]] * 3)
        self.assertEqual(profiles["sam-test"]["orcid"], O1)
        self.assertTrue(profiles["sam-test"]["name_only"])

    def test_unknown_id_in_ambiguous_group_not_guessed(self):
        p, profiles, _ = run([["Sam Test"]] * 4,
            [[row("Sam Test", "A1", O1)], [row("Sam Test", "A2", O2)], [row("Sam Test", "A3")], []])
        self.assertEqual(p[2]["ai"], p[3]["ai"])
        self.assertTrue(profiles[p[2]["ai"][0]]["unresolved"])
        self.assertEqual(len(profiles), 3)

    def test_two_homonyms_on_one_paper(self):
        p, profiles, _ = run([["Same Name", "Same Name"]],
                             [[row("Same Name", "A1", O1), row("Same Name", "A2", O2)]])
        self.assertEqual(len(p[0]["a"]), 2)
        self.assertEqual(len(set(p[0]["ai"])), 2)
        self.assertEqual(len(profiles), 2)

    def test_same_identity_on_one_paper_deduplicated(self):
        p, _, _ = run([["A. K. Sam", "AK Sam"]], [[row("A. K. Sam", "A1", O1), row("AK Sam", "A1", O1)]])
        self.assertEqual(len(p[0]["a"]), 1)

    def test_invalid_orcid_falls_back_to_openalex(self):
        p, profiles, _ = run([["Sam Test"]], [[row("Sam Test", "A42", "invalid")]])
        self.assertEqual(p[0]["ai"], ["sam-test"])
        self.assertIsNone(profiles["sam-test"]["orcid"])

    def test_same_orcid_in_multiple_ambiguous_name_groups_has_unique_urls(self):
        names = [["Sam Test"], ["Sam Test"], ["Other Name"], ["Other Name"]]
        p, profiles, aliases = run(names, [[row("Sam Test", "A1", O1)], [row("Sam Test", "A2", O2)],
                                           [row("Other Name", "A3", O1)], [row("Other Name", "A4", O2)]])
        self.assertEqual(len(profiles), 4)
        self.assertEqual(len({q["ai"][0] for q in p}), 4)
        self.assertEqual(len(aliases["sam-test"]), 2)
        self.assertEqual(len(aliases["other-name"]), 2)

    def test_existing_curated_alias_remains_one_profile_without_conflict(self):
        names = [["Dipak K. Basu"], ["Dipak Kumar Basu"]]
        with tempfile.TemporaryDirectory() as d:
            alias = Path(d) / "aliases.json"
            alias.write_text(json.dumps({"Dipak K. Basu": "Dipak Kumar Basu"}))
            with patch("people.ALIASES", alias):
                p, profiles, _ = run(names, [[row("Dipak K. Basu", "A1", O1)], []])
        self.assertEqual(p[0]["ai"], p[1]["ai"])
        self.assertEqual(set(profiles), {"dipak-kumar-basu"})

    def test_legacy_name_urls_and_old_cache(self):
        p, profiles, older = run([["First Last"], ["First Last"], []], [[], [], []])
        self.assertEqual(p[0]["ai"], ["first-last"])
        self.assertEqual(p[1]["ai"], p[0]["ai"])
        self.assertEqual(p[2]["ai"], [])
        self.assertEqual(older, {})
        self.assertEqual(len(profiles), 1)

    def test_non_latin_slug_collisions_do_not_merge(self):
        p, profiles, older = run([["রিমা"], ["রামা"]], [[], []])
        self.assertEqual(len(profiles), 2)
        self.assertNotEqual(p[0]["ai"], p[1]["ai"])
        self.assertEqual(len(older["র-ম"]), 2)

    def test_resolution_order_independent_for_identifiers(self):
        p, profiles, older = run([["Sam Test"], ["Sam Test"]], [[row("Sam Test", "A1", O1)], [row("Sam Test", "A2", O2)]])
        q, second, aliases = run([["Sam Test"], ["Sam Test"]], [[row("Sam Test", "A2", O2)], [row("Sam Test", "A1", O1)]])
        self.assertEqual(profiles, second)
        self.assertEqual(older, aliases)
        self.assertEqual(p[0]["ai"], q[1]["ai"])


if __name__ == "__main__":
    unittest.main()
