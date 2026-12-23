import copy
import json
import re
import unittest
from pathlib import Path

from wellcheck import checks, extract
from wellcheck.verify import problem, verify

ROOT = Path(__file__).resolve().parent.parent
WELLS = {w["slug"]: w for w in extract.load_wells()}


def facts(slug):
    raw = extract.read_recording(ROOT / "evals/recorded.jsonl")[slug]["raw"]
    return verify(extract.parse_facts(raw), WELLS[slug])[0]


class Verifier(unittest.TestCase):
    well = WELLS["moonshine-5wb"]
    good = {"field": "w2_tvd", "value": 9246, "unit": "ft", "doc": "w2", "page": "1", "quote": "Total depth TVD 9246 Total depth MD 22144"}

    def test_accepts_exact_quote(self):
        self.assertIsNone(problem(self.good, self.well))

    def test_rejects_untrustworthy_facts(self):
        for change, why in [
            ({"page": "4"}, "quote is not on the cited page"),
            ({"page": "9"}, "cites a page that does not exist"),
            ({"doc": "w15"}, "cites a document that does not exist"),
            ({"quote": "Total depth TVD 9999"}, "quote is not on the cited page"),
            ({"quote": ""}, "quote is not on the cited page"),
            ({"value": 924}, "value is not in the quote"),
            ({"value": None}, "value is not a number"),
        ]:
            with self.subTest(why=why, change=change):
                self.assertEqual(problem({**self.good, **change}, self.well), why)

    def test_malformed_model_output_yields_no_facts(self):
        for raw in ("", "sorry", '{"facts": ', "[]", '{"other": 1}'):
            self.assertEqual(extract.parse_facts(raw), [])


class Checks(unittest.TestCase):
    def test_volume_numbers(self):
        f = checks.run(facts("moonshine-5wb"), WELLS["moonshine-5wb"])["findings"][0]
        self.assertEqual(f["metrics"], {"interval_ft": 12567, "gal_per_ft": 51, "sand_lb_per_gal": 40.2,
                                        "if_barrels_gal_per_ft": 2137, "if_barrels_sand_lb_per_gal": 0.96})

    def test_same_volume_in_barrels_is_clean(self):
        f = facts("moonshine-5wb")
        f["water_volume"]["unit"] = "bbl"
        self.assertEqual(checks.run(f, WELLS["moonshine-5wb"])["findings"], [])

    def test_depth_tolerance_covers_datum_but_not_a_real_gap(self):
        for shift, count in ((26, 0), (100, 0), (150, 1)):
            f = facts("silvertip-63h")
            f["fracfocus_tvd"]["value"] = f["w2_tvd"]["value"] + shift
            self.assertEqual(len(checks.run(f, WELLS["silvertip-63h"])["findings"]), count)

    def test_missing_fact_is_not_run_rather_than_clean(self):
        for slug, field, check in (("moonshine-5wb", "water_volume", "volume"), ("dark-helmet-a-1dn", "survey_tvd", "depth"), ("silvertip-63h", "w15_casing_shoe", "casing")):
            f = facts(slug)
            del f[field]
            r = checks.run(f, WELLS[slug])
            self.assertIn(check, [n["check"] for n in r["not_run"]])
            self.assertNotIn(check, r["passed"])

    def test_unknown_unit_is_not_run(self):
        f = facts("moonshine-5wb")
        f["water_volume"]["unit"] = None
        self.assertEqual(checks.run(f, WELLS["moonshine-5wb"])["not_run"][0]["check"], "volume")


class Recording(unittest.TestCase):
    def test_changed_prompt_is_stale(self):
        rec = extract.read_recording(ROOT / "evals/recorded.jsonl")
        self.assertEqual(extract.stale(rec, ROOT / "prompts/extract.md"), [])
        self.assertEqual(len(extract.stale(rec, ROOT / "prompts/extract_simplified.md")), len(WELLS))


class Privacy(unittest.TestCase):
    def test_no_contact_details_or_pdfs_in_repo(self):
        self.assertEqual([p for p in ROOT.rglob("*.pdf")], [])
        for p in (ROOT / "fixtures").glob("*.json"):
            for doc in json.loads(p.read_text(encoding="utf8"))["docs"]:
                text = " ".join(t for lines in doc["pages"].values() for t in lines)
                self.assertIsNone(re.search(r"(?i)\(?\d{3}\)?[ -]\d{3}-\d{4}|@|printed|telephone|engr|attn|p\.? ?o\.? box|analyst|advisor", text), p.name)


if __name__ == "__main__":
    unittest.main()
