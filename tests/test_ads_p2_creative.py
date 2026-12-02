"""The copy ladder: keywords first, then the model, then the pool."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ads_p2_support  # noqa: F401,E402 - puts src on sys.path

from vela.ads import creative  # noqa: E402

FACTS = {
    "domain": "jeans4you.shop",
    "brand": "Jeans4you.shop",
    "product_type": "Denim",
    "products": [{"title": "The Straight Leg Jean", "type": "Denim"}],
    "headings": ["Denim for everyone"],
    "facts_source": "products_json",
    "page_hash": "abc",
}
KEYWORDS = [
    {"text": "wide leg jeans", "search_volume": 18100},
    {"text": "skinny jeans", "search_volume": 40500},
    {"text": "mom jeans", "search_volume": 49500},
    {"text": "black jeans", "search_volume": 14800},
    {"text": "high waisted jeans", "search_volume": 22200},
    {"text": "slim fit jeans", "search_volume": 9900},
    {"text": "relaxed fit jeans", "search_volume": 6600},
    {"text": "dave's jeans", "search_volume": 10},
    {"text": "daves jeans", "search_volume": 9},
]
GENERATED = {
    "headlines": ["Denim Made For Every Day", "Shop The New Season Denim",
                  "Straight Leg Styles Online", "Wide leg jeans online",
                  "Free shipping on every order", "Find Your Everyday Pair",
                  "Classic Denim, Modern Cut", "Shop Jeans4you Online Today",
                  "Premium Denim Essentials", "Everyday Denim Staples",
                  "New Denim Just Landed", "The Fit You Have Been After",
                  "Denim For Work And Weekend", "Soft Denim, Honest Prices",
                  "Browse The Full Denim Range"],
    "descriptions": ["Shop the full denim range at Jeans4you.shop online today.",
                     "New denim styles land every week. Find your fit online.",
                     "Classic and modern denim for every day of the week.",
                     "Browse every style in one place and shop online."],
    "sitelinks": [{"text": "Shop Denim", "description1": "The full range",
                   "description2": "Every style online"},
                  {"text": "New In", "description1": "Fresh denim",
                   "description2": "Just added"}],
    "callouts": ["Shop Denim", "New In"],
}


class LadderTest(unittest.TestCase):
    def test_fit_trims_at_a_word_boundary(self):
        self.assertEqual(creative.fit("Denim for every single day", 18), "Denim for every")
        self.assertEqual(creative.fit("Short", 30), "Short")

    def test_keyword_headlines_come_first_by_volume(self):
        copy = creative.assemble(FACTS, GENERATED, KEYWORDS, brand="Jeans4you.shop")
        self.assertEqual(copy["headlines"][:6],
                         ["mom jeans", "skinny jeans", "high waisted jeans",
                          "wide leg jeans", "black jeans", "slim fit jeans"])

    def test_keyword_headlines_are_capped_at_six(self):
        copy = creative.assemble(FACTS, GENERATED, KEYWORDS, brand="Jeans4you.shop")
        keyword_rows = [headline for headline in copy["headlines"]
                        if headline in {item["text"] for item in KEYWORDS}]
        self.assertEqual(len(keyword_rows), 6)

    def test_only_an_exact_duplicate_keyword_is_dropped(self):
        # both spellings are distinct queries and both must survive the first pass
        keywords = [{"text": "dave's jeans", "search_volume": 10},
                    {"text": "daves jeans", "search_volume": 9},
                    {"text": "daves jeans", "search_volume": 9}]
        copy = creative.assemble(FACTS, {}, keywords, brand="x", )
        self.assertEqual(copy["headlines"].count("daves jeans"), 1)
        self.assertIn("dave's jeans", copy["headlines"])

    def test_a_similar_model_sentence_wastes_no_slot(self):
        copy = creative.assemble(FACTS, {"headlines": ["wide leg jeans online"]},
                                 KEYWORDS, brand="Jeans4you.shop")
        self.assertNotIn("wide leg jeans online", copy["headlines"])
        self.assertGreaterEqual(copy["dropped"]["similar"], 1)

    def test_fifteen_headlines_and_no_gaps(self):
        copy = creative.assemble(FACTS, GENERATED, KEYWORDS, brand="Jeans4you.shop")
        self.assertEqual(len(copy["headlines"]), 15)
        self.assertTrue(all(text and len(text) <= 30 for text in copy["headlines"]))

    def test_four_descriptions_within_ninety_characters(self):
        copy = creative.assemble(FACTS, GENERATED, KEYWORDS, brand="Jeans4you.shop")
        self.assertEqual(len(copy["descriptions"]), 4)
        self.assertTrue(all(len(text) <= 90 for text in copy["descriptions"]))

    def test_six_sitelinks_and_four_callouts(self):
        copy = creative.assemble(FACTS, GENERATED, KEYWORDS, brand="Jeans4you.shop")
        self.assertEqual(len(copy["sitelinks"]), 6)
        self.assertEqual(len(copy["callouts"]), 4)
        self.assertTrue(all(len(item["text"]) <= 25 for item in copy["sitelinks"]))
        self.assertTrue(all(len(text) <= 25 for text in copy["callouts"]))

    def test_banned_promises_never_survive(self):
        copy = creative.assemble(FACTS, GENERATED, KEYWORDS, brand="Jeans4you.shop")
        for text in copy["headlines"] + copy["descriptions"] + copy["callouts"]:
            self.assertEqual(creative.banned(text), "", text)
        self.assertNotIn("Free shipping on every order", copy["headlines"])

    def test_no_model_material_still_produces_a_valid_ad(self):
        copy = creative.assemble(FACTS, None, KEYWORDS, brand="Jeans4you.shop")
        self.assertEqual(copy["source"], "fallback")
        rsa = creative.build_rsa(FACTS, copy, "https://jeans4you.shop/VATHUD6740")
        self.assertEqual(creative.validate_rsa(rsa), [])
        self.assertEqual(len(copy["headlines"]), 15)
        self.assertEqual(creative.validate_assets(copy["sitelinks"], copy["callouts"]), [])

    def test_model_material_is_marked_as_such(self):
        copy = creative.assemble(FACTS, GENERATED, KEYWORDS, brand="Jeans4you.shop")
        self.assertEqual(copy["source"], "ai")
        self.assertGreater(copy["written_by_model"], 6)

    def test_paths_stay_alphanumeric_and_short(self):
        path1, path2 = creative.paths("Art-O-Rama Shop")
        self.assertEqual(path1, "shop")
        self.assertEqual(path2, "ArtORamaShop")

    def test_validator_rejects_long_duplicate_and_banned_headlines(self):
        rsa = {"headlines": ["Denim", "Denim", "x" * 31], "descriptions": ["a", "b"],
               "path1": "shop", "path2": "jeans", "final_url": "https://example.com/x"}
        codes = [error["code"] for error in creative.validate_rsa(rsa)]
        self.assertIn("duplicate_headline", codes)
        self.assertIn("headline_too_long", codes)
        rsa["headlines"] = ["Denim", "Free shipping", "Jeans"]
        self.assertIn("headline_banned",
                      [error["code"] for error in creative.validate_rsa(rsa)])

    def test_validator_rejects_a_bad_path(self):
        rsa = {"headlines": ["Denim"], "descriptions": ["a", "b"],
               "path1": "shop now", "path2": "x" * 16, "final_url": "https://example.com"}
        codes = [error["code"] for error in creative.validate_rsa(rsa)]
        self.assertIn("path_invalid", codes)
        self.assertIn("path_too_long", codes)

    def test_asset_validator_rejects_a_short_or_duplicate_set(self):
        codes = [error["code"] for error in creative.validate_assets(
            [{"text": "A"}, {"text": "A"}], ["One"])]
        self.assertIn("sitelink_count", codes)
        self.assertIn("duplicate_sitelink", codes)
        self.assertIn("callout_count", codes)


BRAND_FACTS = {
    "domain": "artoramashop.com",
    "brand": "Art-O-Rama Shop",
    "product_type": "Art",
    "products": [{"title": "Wave Print", "type": "Art"}],
    "headings": [],
    "facts_source": "keywords",
    "page_hash": "hash-art",
}
BRAND_KEYWORDS = [
    {"text": "artoramashop.com"}, {"text": "artoramashop"}, {"text": "art o rama"},
    {"text": "art o rama t shirts"}, {"text": "art o rama prints"},
    {"text": "artorama"}, {"text": "art o rama shop"},
]


class BrandCopyTest(unittest.TestCase):
    def test_every_keyword_reaches_a_headline(self):
        copy = creative.assemble_brand(BRAND_FACTS, BRAND_KEYWORDS, "Art-O-Rama Shop",
                                       GENERATED)
        for item in BRAND_KEYWORDS:
            self.assertIn(item["text"], copy["headlines"])

    def test_keyword_headlines_stop_at_ten(self):
        many = [{"text": "art o rama " + str(index)} for index in range(14)]
        copy = creative.assemble_brand(BRAND_FACTS, many, "Art-O-Rama Shop")
        keyword_rows = [text for text in copy["headlines"] if text.startswith("art o rama")]
        self.assertLessEqual(len(keyword_rows), 10)

    def test_the_ad_always_reaches_fifteen_headlines(self):
        copy = creative.assemble_brand(BRAND_FACTS, [], "Art-O-Rama Shop")
        self.assertEqual(len(copy["headlines"]), 15)
        self.assertEqual(len(copy["descriptions"]), 4)

    def test_every_description_names_the_brand(self):
        copy = creative.assemble_brand(BRAND_FACTS, BRAND_KEYWORDS,
                                       "Art-O-Rama Shop", GENERATED)
        self.assertEqual(len(copy["descriptions"]), 4)
        for text in copy["descriptions"]:
            self.assertTrue(creative.has_brand(text, "Art-O-Rama Shop"), text)

    def test_a_model_description_without_the_brand_is_dropped(self):
        generated = {"descriptions": ["A print for every wall in the house."]}
        copy = creative.assemble_brand(BRAND_FACTS, BRAND_KEYWORDS,
                                       "Art-O-Rama Shop", generated)
        self.assertNotIn("A print for every wall in the house.", copy["descriptions"])

    def test_snippets_need_three_grounded_values(self):
        core_only = [{"text": "artoramashop.com"}, {"text": "artoramashop"},
                     {"text": "art o rama"}]
        self.assertEqual(creative.snippet_values(BRAND_FACTS, core_only,
                                                 "Art-O-Rama Shop"), [])
        values = creative.snippet_values(BRAND_FACTS, BRAND_KEYWORDS,
                                         "Art-O-Rama Shop")
        self.assertIn("Art", values)
        self.assertIn("prints", values)
        self.assertNotIn("artoramashop com", values)

    def test_the_brand_copy_passes_its_own_validator(self):
        copy = creative.assemble_brand(BRAND_FACTS, BRAND_KEYWORDS,
                                       "Art-O-Rama Shop", GENERATED)
        rsa = creative.build_rsa(BRAND_FACTS, copy, "https://artoramashop.com?dt_id=1",
                                 brand="Art-O-Rama Shop")
        self.assertEqual(creative.validate_rsa(rsa), [])
        self.assertEqual(creative.validate_assets(copy["sitelinks"], copy["callouts"]), [])


if __name__ == "__main__":
    unittest.main()
