"""Keyword Planner is the only honest source of volume and top-of-page CPC."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ads_p2_support  # noqa: F401,E402

from vela.ads import keywordplan  # noqa: E402

PAYLOAD = {
    "results": [
        {"text": "jeans4you", "keywordIdeaMetrics": {"avgMonthlySearches": "10"}},
        {"text": "jeans for women", "keywordIdeaMetrics": {
            "avgMonthlySearches": "40500",
            "lowTopOfPageBidMicros": "12463680057",
            "highTopOfPageBidMicros": "80007452242",
            "competition": "HIGH"}},
        {"text": "straight leg jeans", "keywordIdeaMetrics": {
            "avgMonthlySearches": "33100",
            "highTopOfPageBidMicros": "53542930886"}},
    ]
}


class FakeClient:
    def __init__(self, payload=None):
        self.payload, self.calls = payload or PAYLOAD, []

    def request(self, method, path, *, body=None, login_customer_id=None,
                mutate=False, validate_only=False):
        self.calls.append({"method": method, "path": path, "body": body,
                           "login": login_customer_id})
        return self.payload


class TierTest(unittest.TestCase):
    def test_brand_query_is_core_brand(self):
        self.assertEqual(keywordplan.tier_of("jeans4you", "Jeans4you.shop"), "core_brand")

    def test_three_words_is_long_tail(self):
        self.assertEqual(keywordplan.tier_of("wide leg jeans for women", "Jeans4you.shop"),
                         "long_tail")

    def test_a_category_word_inside_the_brand_does_not_make_it_branded(self):
        brand = "Taylor Mafia Surf Store"
        self.assertEqual(keywordplan.tier_of("surf shop", brand), "product_terms")
        self.assertEqual(keywordplan.tier_of("taylor mafia surf", brand), "core_brand")
        self.assertEqual(keywordplan.tier_of("mafia", brand), "product_terms")
        self.assertEqual(keywordplan.tier_of("taylor mafia jeans", brand), "core_brand")

    def test_a_generic_word_does_not_make_a_query_branded(self):
        self.assertEqual(keywordplan.tier_of("jeans shop near me", "Jeans4you.shop"),
                         "long_tail")
        self.assertEqual(keywordplan.tier_of("jeans for women", "Jeans4you.shop"),
                         "product_terms")

    def test_two_words_is_product_terms(self):
        self.assertEqual(keywordplan.tier_of("mom jeans", "Jeans4you.shop"),
                         "product_terms")


class ParseTest(unittest.TestCase):
    def test_micros_become_vnd(self):
        items = {item["keyword"]: item for item in keywordplan.parse_ideas(PAYLOAD)}
        self.assertEqual(items["jeans for women"]["top_of_page_cpc_vnd"], 80007)
        self.assertEqual(items["jeans for women"]["low_cpc_vnd"], 12464)
        self.assertEqual(items["jeans for women"]["search_volume"], 40500)

    def test_a_missing_bid_stays_empty(self):
        items = {item["keyword"]: item for item in keywordplan.parse_ideas(PAYLOAD)}
        self.assertIsNone(items["jeans4you"]["top_of_page_cpc_vnd"])

    def test_a_response_without_results_is_an_error(self):
        with self.assertRaises(keywordplan.PlanError) as caught:
            keywordplan.parse_ideas({})
        self.assertEqual(caught.exception.code, "plan_response")


class RequestTest(unittest.TestCase):
    def test_body_has_no_page_size(self):
        body = keywordplan.request_body(["jeans"])
        self.assertNotIn("pageSize", body)
        self.assertEqual(body["keywordPlanNetwork"], "GOOGLE_SEARCH")
        self.assertEqual(body["geoTargetConstants"], ["geoTargetConstants/2840"])

    def test_no_seed_is_refused(self):
        with self.assertRaises(keywordplan.PlanError) as caught:
            keywordplan.request_body([])
        self.assertEqual(caught.exception.code, "no_seeds")

    def test_ideas_calls_the_right_service(self):
        client = FakeClient()
        keywordplan.ideas(client, "2600015713", ["jeans"], login_customer_id="2666152335")
        call = client.calls[0]
        self.assertEqual(call["path"], "customers/2600015713:generateKeywordIdeas")
        self.assertEqual(call["login"], "2666152335")


class SelectTest(unittest.TestCase):
    def test_selection_keeps_the_highest_volume_per_tier(self):
        items = [{"keyword": "mom jeans", "search_volume": 10},
                 {"keyword": "black jeans", "search_volume": 30},
                 {"keyword": "slim jeans", "search_volume": 20},
                 {"keyword": "wide jeans", "search_volume": 5}]
        selected = keywordplan.select(items, "brand", per_group=3)
        self.assertEqual([item["keyword"] for item in selected["product_terms"]],
                         ["black jeans", "slim jeans", "mom jeans"])

    def test_a_thin_tier_is_dropped_entirely(self):
        items = [{"keyword": "mom jeans", "search_volume": 10},
                 {"keyword": "black jeans", "search_volume": 30},
                 {"keyword": "slim jeans", "search_volume": 20},
                 {"keyword": "taylor mafia surf store", "search_volume": 5}]
        selected = keywordplan.select(items, "Taylor Mafia Surf Store")
        self.assertEqual(selected["core_brand"], [])
        self.assertEqual(len(selected["product_terms"]), 3)

    def test_duplicates_are_dropped_once(self):
        items = [{"keyword": "mom jeans", "search_volume": 10},
                 {"keyword": "MOM JEANS", "search_volume": 10},
                 {"keyword": "slim jeans", "search_volume": 10},
                 {"keyword": "wide jeans", "search_volume": 10}]
        selected = keywordplan.select(items, "brand")
        self.assertEqual(len(selected["product_terms"]), 3)

    def test_rows_always_hold_an_exact_keyword(self):
        selected = {"core_brand": [], "product_terms": [
            {"keyword": "a b", "search_volume": 1, "top_of_page_cpc_vnd": 5}],
            "long_tail": []}
        rows = keywordplan.to_rows(selected)
        self.assertEqual(rows[0]["match_type"], "EXACT")


class BrandTest(unittest.TestCase):
    BRAND = "Art-O-Rama Shop"
    LINK = "https://artoramashop.com?dt_id=3808987"

    def test_the_three_core_variants_are_domain_stem_and_brand(self):
        self.assertEqual(keywordplan.brand_variants(self.BRAND, self.LINK),
                         ["artoramashop.com", "artoramashop", "art o rama"])

    def test_core_variants_never_depend_on_the_planner(self):
        rows = keywordplan.brand_keywords(self.BRAND, self.LINK, [])
        self.assertEqual([row["keyword"] for row in rows],
                         ["artoramashop.com", "artoramashop", "art o rama"])
        self.assertTrue(all(row["search_volume"] == 0 for row in rows))

    def test_brand_keywords_stop_at_fifteen(self):
        ideas = [{"keyword": "art o rama " + str(index), "search_volume": 100 - index}
                 for index in range(20)]
        rows = keywordplan.brand_keywords(self.BRAND, self.LINK, ideas)
        self.assertEqual(len(rows), 15)

    def test_only_brand_ideas_are_added(self):
        ideas = [{"keyword": "art o rama t shirts", "search_volume": 40},
                 {"keyword": "canvas prints", "search_volume": 900}]
        rows = keywordplan.brand_keywords(self.BRAND, self.LINK, ideas)
        self.assertIn("art o rama t shirts", [row["keyword"] for row in rows])
        self.assertNotIn("canvas prints", [row["keyword"] for row in rows])

    def test_hyphen_and_space_forms_are_both_kept(self):
        ideas = [{"keyword": "art-o-rama", "search_volume": 210}]
        rows = keywordplan.brand_keywords(self.BRAND, self.LINK, ideas)
        self.assertIn("art-o-rama", [row["keyword"] for row in rows])
        self.assertIn("art o rama", [row["keyword"] for row in rows])

    def test_rows_put_the_three_core_words_on_exact(self):
        rows = keywordplan.brand_rows(self.BRAND, self.LINK, [])
        self.assertEqual([row["match_type"] for row in rows],
                         ["EXACT", "EXACT", "EXACT"])
        self.assertTrue(all(row["ad_group"] == "core_brand" for row in rows))

    def test_rows_use_phrase_after_the_core(self):
        ideas = [{"keyword": "art o rama t shirts", "search_volume": 40}]
        rows = keywordplan.brand_rows(self.BRAND, self.LINK, ideas)
        self.assertEqual(rows[-1]["match_type"], "PHRASE")

    def test_a_missing_link_still_gives_a_brand_keyword(self):
        self.assertEqual(keywordplan.brand_variants("Jeans4you.shop", ""),
                         ["jeans4you"])


class CsvTest(unittest.TestCase):
    def test_csv_is_written_for_excel_and_reads_back(self):
        rows = [{"keyword": "mom jeans", "match_type": "PHRASE",
                 "ad_group": "product_terms", "search_volume": 49500,
                 "top_of_page_cpc": 12463}]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "nested" / "kw.csv"
            self.assertEqual(keywordplan.write_csv(path, rows), 1)
            raw = path.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            self.assertIn("top_of_page_cpc", raw.decode("utf-8-sig").splitlines()[0])

    def test_seeds_come_from_the_product_type(self):
        facts = {"product_type": "Denim", "products": [{"title": "Straight Leg Jean"}]}
        self.assertEqual(keywordplan.seeds_from(facts, "Jeans4you", limit=2)[0], "denim")


if __name__ == "__main__":
    unittest.main()
