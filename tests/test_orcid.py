"""ORCID profiles: read the real format, never show the wrong person, never pass on markup."""
import copy
import json
import re
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import orcid as oc
import orcid_view as ov

RECORD = json.loads((Path(__file__).parent / "fixtures" / "orcid_record.json").read_text(encoding="utf-8"))
ME, OTHER = "0000-0001-5109-3700", "0000-0002-1825-0097"


def record(name=("Rahim", "Uddin"), titles=(), bio="", **person):
    r = {"person": {"name": {"given-names": {"value": name[0]}, "family-name": {"value": name[1]}, "credit-name": None}, "biography": {"content": bio} if bio else None, **person},
         "activities-summary": {"works": {"group": [{"external-ids": {"external-id": []}, "work-summary": [{"title": {"title": {"value": t}}}]} for t in titles]}}}
    return r


def person(papers, by_hand=False, name="Md. Rahim Uddin"):
    return {"orcid": ME, "name": name, "by_hand": by_hand, "papers": [{"k": str(i), "t": t, "doi": ""} for i, t in enumerate(papers)]}


class OrcidTests(unittest.TestCase):
    def test_reads_the_official_sample(self):
        s = oc.summary(RECORD, set())
        self.assertEqual(s["jobs"][0]["org"], "common:name")
        for k in ("study", "quals", "awards", "invited", "member", "service", "grants", "links", "keywords", "also", "other"):
            self.assertTrue(s[k], k)
        self.assertGreater(s["reviews"], 0)
        self.assertEqual(s["other"][0]["u"], "https://doi.org/10.1087/20120404")

    def test_works_already_listed_are_not_repeated(self):
        self.assertNotIn("10.1087/20120404", json.dumps(oc.summary(RECORD, {"10.1087/20120404"}).get("other", [])))

    def test_never_keeps_an_email(self):
        r = record(emails={"email": [{"email": "someone@example.org"}]})
        self.assertNotIn("someone@example.org", json.dumps(oc.summary(r, set())))

    def test_name_and_papers_must_agree(self):
        c = person(["Bangla OCR", "Bangla speech"])
        self.assertTrue(oc.belongs(c, record(titles=["Bangla OCR."]), {}))
        self.assertFalse(oc.belongs(c, record(titles=["Soil science"]), {}), "same name, other person")
        self.assertFalse(oc.belongs(c, record(("Karim", "Uddin"), ["Bangla OCR"]), {}), "other name")
        self.assertFalse(oc.belongs(person(["Bangla OCR", "B", "C"]), record(titles=["Bangla OCR"]), {}), "one paper of three is not enough")

    def test_orcid_printed_on_the_paper_counts(self):
        meta = {"0": {"authorships": [{"name": "Rahim Uddin", "orcid": ME, "raw_orcid": ME}]}}
        self.assertTrue(oc.belongs(person(["X"]), record(), meta))
        meta["0"]["authorships"][0]["raw_orcid"] = meta["0"]["authorships"][0]["orcid"] = OTHER
        self.assertFalse(oc.belongs(person(["X"]), record(), meta))

    def test_an_orcid_added_by_hand_still_needs_the_name(self):
        self.assertTrue(oc.belongs(person(["X"], True), record(), {}))
        self.assertFalse(oc.belongs(person(["X"], True), record(("Karim", "Mia")), {}))

    def test_a_claim_is_read_without_waiting_for_the_month(self):
        c = {"rahim": person(["X"], True), "karim": person(["Y"]), "kept": person(["Z"], True)}
        old = {"kept": {"orcid": ME}}
        with patch.object(oc, "fetch", return_value=record(bio="Hello")) as f:
            self.assertEqual(oc.add_claims(old, {"papers": []}, c), 1)
        self.assertEqual(f.call_count, 1)
        self.assertEqual(old["rahim"]["bio"], "Hello")
        self.assertNotIn("karim", old)
        self.assertEqual(old["kept"], {"orcid": ME})

    def test_markup_and_bad_links_do_not_get_through(self):
        r = record(bio='Hi <script>alert(1)</script> & "you"', **{"researcher-urls": {"researcher-url": [
            {"url-name": "<b>x</b>", "url": {"value": "javascript:alert(1)"}}, {"url-name": 'My "site"', "url": {"value": "www.example.org/a"}}]}})
        o = {"orcid": ME, **oc.summary(r, set())}
        self.assertEqual([u for _, u in o["links"]], ["https://www.example.org/a"])
        page = ov.about({**o, "bio": o["bio"] + " <img src=x onerror=y>"}) + ov.side(o)
        self.assertNotRegex(page, r"<script|<img|javascript:")

    def test_long_biography_folds_without_losing_a_word(self):
        bio = " ".join(f"Sentence number {i} is here." for i in range(60))
        page = ov.about({"orcid": ME, "bio": bio})
        self.assertIn("<details", page)
        self.assertEqual(re.sub(r"\W", "", re.sub(r"<summary>.*?</summary>|<[^>]+>", "", page)), re.sub(r"\W", "", bio))

    def test_current_position_leads(self):
        o = {"orcid": ME, "jobs": [{"role": "Lecturer", "org": "A", "from": 2010, "to": 2015}, {"role": "Professor", "org": "B", "from": 2015}]}
        self.assertEqual(ov.headline(o), "Professor, B")
        self.assertEqual(ov.person_ld(o)["worksFor"]["name"], "B")
        self.assertEqual(ov.headline({"jobs": [{"role": "Lecturer", "org": "A", "to": 2015}]}), "")

    def test_empty_record_shows_nothing_odd(self):
        o = {"orcid": ME, **oc.summary(copy.deepcopy(record()), set())}
        self.assertEqual(ov.about(o), "")
        self.assertEqual(ov.after_papers(o, lambda *x: "X"), "")
        self.assertFalse(ov.rich(o))


if __name__ == "__main__":
    unittest.main()
