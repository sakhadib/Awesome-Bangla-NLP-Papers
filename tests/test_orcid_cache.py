"""Offline regressions for reusing published ORCID profiles."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import orcid as profiles

O1 = "0000-0000-0000-0001"
O2 = "0000-0000-0000-001X"
SLUG = "example-author"
RECORD = {"person": {"name": {"given-names": {"value": "Example"},
                              "family-name": {"value": "Author"}},
                     "biography": {"content": "New biography"}}}
CACHED = {"orcid": O1, "name": "Example Author", "bio": "Old biography"}


class OrcidCacheTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / "orcid.json"
        self.claims = self.root / "claims.json"
        self.data = {"papers": [{"k": "p1", "t": "Synthetic paper", "ai": [SLUG]}],
                     "meta": {"author_profiles": {SLUG: {"orcid": O1, "name": "Example Author"}}}}
        for name, value in (("SITE", self.root), ("BIB_DIR", self.root),
                            ("OUT", self.output), ("CLAIMS", self.claims)):
            p = patch.object(profiles, name, value)
            p.start()
            self.addCleanup(p.stop)
        (self.root / "openalex.json").write_text('{"papers": {}}', encoding="utf-8")
        self.claims.write_text("{}", encoding="utf-8")

    def save_data(self):
        (self.root / "papers.json").write_text(json.dumps(self.data), encoding="utf-8")

    def run_refresh(self, previous=None, record=RECORD, reuse=True, failure=None):
        self.save_data()
        args = ["orcid.py", "--reuse"] if reuse else ["orcid.py"]
        old = {SLUG: CACHED} if previous is None else previous
        with patch.object(sys, "argv", args), patch.object(profiles, "live", return_value=old), \
                patch.object(profiles, "fetch", return_value=record, side_effect=failure) as fetch:
            self.assertEqual(profiles.main(), 0)
        return json.loads(self.output.read_text(encoding="utf-8"))["people"], fetch

    def test_unchanged_automatic_identifier_is_reused_without_api_call(self):
        people, fetch = self.run_refresh()
        self.assertEqual(people, {SLUG: CACHED})
        fetch.assert_not_called()

    def test_removed_automatic_identifier_is_not_reused(self):
        self.data["meta"]["author_profiles"][SLUG]["orcid"] = None
        people, fetch = self.run_refresh()
        self.assertEqual(people, {})
        fetch.assert_not_called()

    def test_changed_automatic_identifier_removes_old_bio_until_refresh(self):
        self.data["meta"]["author_profiles"][SLUG]["orcid"] = O2
        people, fetch = self.run_refresh()
        self.assertEqual(people, {})
        fetch.assert_not_called()

    def test_conflict_removes_automatic_profile(self):
        self.data["meta"]["author_profiles"][SLUG]["conflict"] = True
        people, fetch = self.run_refresh()
        self.assertEqual(people, {})
        fetch.assert_not_called()

    def test_removed_claim_without_automatic_identifier_is_not_reused(self):
        self.data["meta"]["author_profiles"][SLUG]["orcid"] = None
        people, _ = self.run_refresh()
        self.assertEqual(people, {})

    def test_removed_claim_with_same_automatic_identifier_can_be_reused(self):
        people, fetch = self.run_refresh()
        self.assertEqual(people, {SLUG: CACHED})
        fetch.assert_not_called()

    def test_orphaned_slug_and_author_with_no_papers_are_dropped(self):
        self.data["meta"]["author_profiles"]["no-papers"] = {"orcid": O1, "name": "No Papers"}
        previous = {SLUG: CACHED, "old-slug": CACHED, "no-papers": CACHED}
        people, _ = self.run_refresh(previous=previous)
        self.assertEqual(people, {SLUG: CACHED})

    def test_changed_claim_fetches_replacement(self):
        self.claims.write_text(json.dumps({SLUG: O2}), encoding="utf-8")
        people, fetch = self.run_refresh()
        self.assertEqual(people[SLUG]["orcid"], O2)
        self.assertEqual(people[SLUG]["bio"], "New biography")
        self.assertEqual(fetch.call_args.args[1], O2)

    def test_changed_claim_with_unavailable_record_drops_old_profile(self):
        self.claims.write_text(json.dumps({SLUG: O2}), encoding="utf-8")
        people, _ = self.run_refresh(record=None)
        self.assertEqual(people, {})

    def test_changed_claim_with_fetch_error_drops_old_profile(self):
        self.claims.write_text(json.dumps({SLUG: O2}), encoding="utf-8")
        people, _ = self.run_refresh(failure=RuntimeError("offline"))
        self.assertEqual(people, {})

    def test_changed_claim_with_mismatched_name_drops_old_profile(self):
        self.claims.write_text(json.dumps({SLUG: O2}), encoding="utf-8")
        people, _ = self.run_refresh(record={"person": {"name": {"given-names": {"value": "Different"}}}})
        self.assertEqual(people, {})

    def test_existing_manual_claim_overrides_automatic_conflict(self):
        self.data["meta"]["author_profiles"][SLUG]["conflict"] = True
        self.claims.write_text(json.dumps({SLUG: O1}), encoding="utf-8")
        people, fetch = self.run_refresh()
        self.assertEqual(people, {SLUG: CACHED})
        fetch.assert_not_called()

    def test_monthly_fetch_error_keeps_only_matching_current_record(self):
        people, _ = self.run_refresh(reuse=False, failure=RuntimeError("offline"))
        self.assertEqual(people, {SLUG: CACHED})
        self.data["meta"]["author_profiles"][SLUG]["orcid"] = O2
        people, _ = self.run_refresh(reuse=False, failure=RuntimeError("offline"))
        self.assertEqual(people, {})

    def test_monthly_unavailable_record_is_not_republished(self):
        people, _ = self.run_refresh(reuse=False, record=None)
        self.assertEqual(people, {})

    def test_fallback_keeps_only_current_records(self):
        self.save_data()
        with patch.object(profiles, "live", return_value={SLUG: CACHED, "old-slug": CACHED}):
            profiles.restore_cache()
        self.assertEqual(json.loads(self.output.read_text(encoding="utf-8"))["people"], {SLUG: CACHED})

    def test_invalid_cached_record_is_omitted(self):
        people, fetch = self.run_refresh(previous={SLUG: None})
        self.assertEqual(people, {})
        fetch.assert_not_called()

    def test_fallback_after_association_removed(self):
        self.data["meta"]["author_profiles"][SLUG]["orcid"] = None
        self.save_data()
        with patch.object(profiles, "live", return_value={SLUG: CACHED}):
            profiles.restore_cache()
        self.assertEqual(json.loads(self.output.read_text(encoding="utf-8"))["people"], {})

    def test_fallback_with_malformed_cache_fails_closed(self):
        self.save_data()
        with patch.object(profiles, "live", return_value=[]):
            profiles.restore_cache()
        self.assertEqual(json.loads(self.output.read_text(encoding="utf-8"))["people"], {})

    def test_fallback_without_current_data_fails_closed(self):
        with patch.object(profiles, "live", return_value={SLUG: CACHED}):
            profiles.restore_cache()
        self.assertEqual(json.loads(self.output.read_text(encoding="utf-8"))["people"], {})


if __name__ == "__main__":
    unittest.main()
