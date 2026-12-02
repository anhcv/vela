"""Keyword CSV v2: measured CPC is part of the contract."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ads_p2_support  # noqa: F401,E402

from vela.ads import keywords  # noqa: E402

HEADER = "keyword,match_type,ad_group,search_volume,top_of_page_cpc\n"


def rows(*items):
    body = "".join(
        "{kw},{match}, {group},{volume},{cpc}\n".format(**item).replace(" ,", ",")
        for item in items)
    return HEADER + body


def row(keyword, group="product_terms", match="PHRASE", volume=1000, cpc=12000):
    return {"kw": keyword, "group": group, "match": match, "volume": volume, "cpc": cpc}


class KeywordCsvTest(unittest.TestCase):
    def test_cpc_is_required_and_read(self):
        text = rows(row("wide leg jeans", cpc=12463), row("mom jeans", match="EXACT"),
                    row("black jeans", match="EXACT", volume=10, cpc=""))
        items = {item["keyword"]: item for item in keywords.parse_csv(text)}
        self.assertEqual(items["wide leg jeans"]["top_of_page_cpc_vnd"], 12463)
        self.assertIsNone(items["black jeans"]["top_of_page_cpc_vnd"])

    def test_missing_cpc_column_is_refused(self):
        text = ("keyword,match_type,ad_group,search_volume\n"
                "wide leg jeans,EXACT,product_terms,1000\n")
        with self.assertRaises(keywords.KeywordError) as caught:
            keywords.parse_csv(text + "mom jeans,PHRASE,product_terms,5\n"
                               "jeans,PHRASE,long_tail,5\n")
        self.assertEqual(caught.exception.code, "csv_header")

    def test_alias_header_is_accepted(self):
        text = ("keyword,match_type,ad_group,search_volume,toppage_cpc\n"
                "a b,EXACT,product_terms,10,900\nc d,PHRASE,product_terms,10,900\n"
                "e f,PHRASE,product_terms,10,\n")
        items = keywords.parse_csv(text)
        self.assertEqual(items[0]["top_of_page_cpc_vnd"], 900)

    def test_old_group_names_are_aliased(self):
        text = rows(row("a b", group="product", match="EXACT"),
                    row("c d", group="product"),
                    row("k l", group="product", match="EXACT"),
                    row("e f", group="core", match="EXACT"),
                    row("g h", group="core", match="PHRASE"),
                    row("i j", group="core", match="PHRASE"))
        groups = {item["keyword"]: item["ad_group"] for item in keywords.parse_csv(text)}
        self.assertEqual(groups["a b"], "product_terms")
        self.assertEqual(groups["e f"], "core_brand")

    def test_a_tier_must_hold_three_to_eight(self):
        text = rows(row("a b", match="EXACT"), row("c d", match="PHRASE"))
        with self.assertRaises(keywords.KeywordError) as caught:
            keywords.parse_csv(text)
        self.assertEqual(caught.exception.code, "keyword_group_size")

    def test_duplicate_and_broad_match_are_refused(self):
        with self.assertRaises(keywords.KeywordError) as caught:
            keywords.parse_csv(rows(row("a b", match="EXACT"), row("a b"),
                                    row("c d")))
        self.assertEqual(caught.exception.code, "duplicate_keyword")
        with self.assertRaises(keywords.KeywordError) as caught:
            keywords.parse_csv(rows(row("a b", match="BROAD"), row("c d"),
                                    row("e f")))
        self.assertEqual(caught.exception.code, "broad_match_not_allowed")

    def test_a_fixture_source_is_refused_outright(self):
        items = [{"keyword": "a b", "match_type": "EXACT", "ad_group": "product_terms",
                  "search_volume": 1, "top_of_page_cpc_vnd": 1},
                 {"keyword": "c d", "match_type": "PHRASE", "ad_group": "product_terms",
                  "search_volume": 1, "top_of_page_cpc_vnd": 1},
                 {"keyword": "e f", "match_type": "PHRASE", "ad_group": "product_terms",
                  "search_volume": 1, "top_of_page_cpc_vnd": 1}]
        for label in ("fixture", "fixture:jeans-us-20261202", "Fixture:x"):
            with self.assertRaises(keywords.KeywordError) as caught:
                keywords.build_set("offer-1", items, source=label,
                                   metric_type="search_volume", fetched_at="2026-12-03")
            self.assertEqual(caught.exception.code, "keyword_source_is_fixture")
            self.assertEqual(caught.exception.exit_code, 2)

    def test_the_latest_import_wins_regardless_of_id_order(self):
        import tempfile
        from pathlib import Path
        from ads_p2_support import add_offer, ads_db, keyword_set
        from vela.ads import offer

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        conn = ads_db(Path(folder.name) / "ads.sqlite3")
        self.addCleanup(conn.close)
        add_offer(conn)
        item = offer.load_offer(conn, "10553191")
        first = keyword_set(conn, item, source="test:old")
        second = keyword_set(conn, item,
                             [{"keyword": "zz top", "match_type": "EXACT",
                               "ad_group": "core_brand", "search_volume": 5,
                               "top_of_page_cpc_vnd": 10}], source="test:new")
        loaded = keywords.load_set(conn, item["offer_id"])
        self.assertEqual(loaded["id"], second["id"])
        self.assertNotEqual(first["id"], second["id"])

    def test_score_reports_the_price_band(self):
        items = [{"keyword": "a b", "match_type": "EXACT", "ad_group": "product_terms",
                  "search_volume": 10, "top_of_page_cpc_vnd": 100},
                 {"keyword": "c d", "match_type": "PHRASE", "ad_group": "product_terms",
                  "search_volume": 10, "top_of_page_cpc_vnd": 300}]
        payload = keywords.build_set("offer-1", items, source="keyword_planner",
                                     metric_type="search_volume", fetched_at="2026-12-03")
        score = keywords.score(payload)
        self.assertEqual(score["priced"], 2)
        self.assertEqual(score["cpc_vnd"]["max"], 300)


if __name__ == "__main__":
    unittest.main()
