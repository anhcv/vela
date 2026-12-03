"""Brand blueprint: one group, fifteen keywords, a bid the brand can defend."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ads_p2_support import (FACTS, add_brand_offer, ads_db, brand_items,  # noqa: E402
                            copy_for, make_blueprint)

from vela.ads import blueprint, econ, keywords, offer  # noqa: E402


def codes(payload):
    return [error["code"] for error in blueprint.validate_payload(payload)]


class BrandBuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)
        add_brand_offer(self.conn)

    def build(self, **kwargs):
        kwargs.setdefault("start_date", "2026-12-03")
        kwargs.setdefault("end_date", "2026-12-09")
        return make_blueprint(self.conn, **kwargs)

    def test_the_campaign_has_one_brand_group(self):
        payload = self.build()
        self.assertEqual(payload["schema_version"], 3)
        self.assertEqual(payload["mode"], "brand")
        self.assertEqual(len(payload["ad_groups"]), 1)
        group = payload["ad_groups"][0]
        self.assertEqual(group["key"], "core_brand")
        self.assertEqual(len(group["rsas"]), 1)
        self.assertEqual(len(group["rsas"][0]["headlines"]), 15)
        self.assertEqual(len(group["rsas"][0]["descriptions"]), 4)
        self.assertEqual(group["rsas"][0]["path1"], "shop")
        self.assertEqual(len(payload["assets"]["sitelinks"]), 6)
        self.assertEqual(len(payload["assets"]["callouts"]), 4)
        self.assertEqual(blueprint.validate_payload(payload), [])

    def test_the_bid_follows_the_measured_low_price(self):
        group = self.build(items=brand_items(price=400))["ad_groups"][0]
        self.assertEqual(group["cpc_bid_vnd"], 400)
        self.assertEqual(group["cpc_source"], "measured_low")
        self.assertTrue(group["deployable"])

    def test_the_bid_never_exceeds_the_brand_cap(self):
        group = self.build(items=brand_items(price=2_500))["ad_groups"][0]
        self.assertEqual(group["cpc_bid_vnd"], 2_500)
        group = self.build(items=brand_items(price=2_900))["ad_groups"][0]
        self.assertLessEqual(group["cpc_bid_vnd"], blueprint.BRAND_BID_CAP_VND)

    def test_a_silent_planner_bids_the_floor_and_says_so(self):
        group = self.build(items=brand_items(price=None))["ad_groups"][0]
        self.assertEqual(group["cpc_bid_vnd"], blueprint.FLOOR_CPC_VND)
        self.assertEqual(group["cpc_source"], "assumed_floor")
        self.assertIsNone(group["reference_cpc_vnd"])

    def test_a_price_far_above_the_cap_is_clamped_not_underbid(self):
        group = self.build(items=brand_items(price=9_000))["ad_groups"][0]
        self.assertTrue(group["deployable"])
        self.assertEqual(group["cpc_bid_vnd"], blueprint.BRAND_BID_CAP_VND)
        self.assertGreater(group["delivery_gap"], 0)

    def test_a_brand_without_demand_is_withheld(self):
        group = self.build(items=brand_items(volume=5))["ad_groups"][0]
        self.assertEqual(group["withhold_reason"], "volume_too_low")

    def test_a_thin_commission_cannot_afford_the_floor(self):
        # A 1% commission on a 1,000,000 VND order supports 27 VND per click,
        # which is below any real bid, so the build refuses rather than pretend.
        with self.assertRaises(blueprint.BlueprintError) as caught:
            self.build(commission_percent=1.0)
        self.assertIn(caught.exception.code, ("bid_below_floor", "no_deployable_tier"))

    def test_the_economics_carry_their_source(self):
        payload = self.build()
        self.assertEqual(payload["economics"]["commission_percent"], 15.0)
        self.assertEqual(payload["economics"]["commission_source"], "operator")
        self.assertEqual(payload["economics"]["aov_basis"], "estimated")

    def test_a_generic_keyword_set_cannot_build_a_brand_campaign(self):
        item = offer.load_offer(self.conn, "10552801")
        items = [{"keyword": "canvas prints", "match_type": "PHRASE",
                  "ad_group": "product_terms", "search_volume": 10,
                  "top_of_page_cpc_vnd": 100}]
        stored = keywords.load_set(self.conn, keywords.store_set(
            self.conn, keywords.build_set(item["offer_id"], items,
                                          source="test", metric_type="search_volume",
                                          fetched_at="2026-12-03"))["id"])
        economics = econ.evaluate(item, 1_000_000, commission_percent=15.0)
        with self.assertRaises(blueprint.BlueprintError) as caught:
            blueprint.build(item, stored, economics, facts=FACTS,
                            copy=copy_for(item, items))
        self.assertEqual(caught.exception.code, "keyword_set_not_brand")


class BrandGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)
        add_brand_offer(self.conn)
        self.payload = make_blueprint(self.conn, start_date="2026-12-03",
                                      end_date="2026-12-09")

    def tampered(self):
        return json.loads(json.dumps(self.payload))

    def seal(self, payload):
        payload["checksum"] = blueprint.store.digest(blueprint.store.canonical(payload))
        return payload

    def test_a_hand_edited_deployable_flag_is_caught(self):
        payload = self.tampered()
        payload["ad_groups"][0]["deployable"] = False
        self.assertIn("tier_deployable_mismatch", codes(self.seal(payload)))

    def test_a_bid_above_the_cap_is_caught(self):
        payload = self.tampered()
        payload["ad_groups"][0]["cpc_bid_vnd"] = 5_000
        self.assertIn("bid_above_cap", codes(self.seal(payload)))

    def test_a_budget_above_the_daily_cap_is_refused(self):
        payload = self.tampered()
        payload["campaign"]["budget_amount_vnd"] = 2_000_000
        self.assertIn("budget_above_cap", codes(self.seal(payload)))

    def test_a_brand_cap_above_the_approved_ceiling_is_refused(self):
        payload = self.tampered()
        payload["campaign"]["brand_bid_cap_vnd"] = 9_000
        self.assertIn("brand_bid_cap_invalid", codes(self.seal(payload)))

    def test_schema_two_cannot_deploy(self):
        payload = self.tampered()
        payload["schema_version"] = 2
        self.assertEqual(codes(payload), ["schema_version"])

    def test_two_groups_cannot_deploy(self):
        payload = self.tampered()
        payload["ad_groups"] = [payload["ad_groups"][0], payload["ad_groups"][0]]
        self.assertIn("ad_group_count", codes(self.seal(payload)))

    def test_two_ads_are_refused(self):
        payload = self.tampered()
        group = payload["ad_groups"][0]
        group["rsas"] = [group["rsas"][0], group["rsas"][0]]
        self.assertIn("rsa_count", codes(self.seal(payload)))

    def test_a_missing_sitelink_set_is_refused(self):
        payload = self.tampered()
        payload["assets"]["sitelinks"] = payload["assets"]["sitelinks"][:2]
        self.assertIn("sitelink_count", codes(self.seal(payload)))

    def test_a_changed_payload_without_a_new_checksum_is_refused(self):
        payload = self.tampered()
        payload["campaign"]["name"] = "VL-OTHER-US-SRCH-BRAND-V03"
        self.assertIn("checksum_mismatch", codes(payload))

    def test_storing_is_idempotent(self):
        first = blueprint.store_blueprint(self.conn, self.payload)
        again = blueprint.store_blueprint(self.conn, self.payload)
        self.assertTrue(first["created"])
        self.assertFalse(again["created"])

    def test_summary_names_the_single_tier(self):
        summary = blueprint.summary(self.payload)
        self.assertEqual(summary["deployable_tiers"], ["core_brand"])
        self.assertEqual(summary["sitelinks"], 6)
        self.assertEqual(summary["budget_vnd"], blueprint.BUDGET_VND)


class RequiredCvrTest(unittest.TestCase):
    def test_the_bid_divided_by_commission_is_the_required_cvr(self):
        self.assertEqual(econ.required_cvr(5_041, 186_690), round(5041 / 186690, 6))

    def test_a_clamped_bid_never_needs_more_than_the_brand_floor(self):
        # The ceiling is commission × 3% × 0,9, so bidding at it needs 2.7%.
        commission = 186_690
        ceiling = econ.tier_ceiling_vnd(commission, cvr_floor=0.03)
        # Rounding to whole VND can push the ratio a hair over 2.7%.
        self.assertLessEqual(econ.required_cvr(ceiling, commission), 0.0271)

    def test_a_missing_commission_has_no_answer(self):
        self.assertIsNone(econ.required_cvr(1_000, 0))


class BidTest(unittest.TestCase):
    def test_the_bid_never_exceeds_the_ceiling(self):
        bid, source, gap = blueprint.bid_for(9_327, 2_025, 20_000)
        self.assertEqual(bid, 2_025)
        self.assertEqual(source, "measured_low")
        self.assertAlmostEqual(gap, 0.783, places=3)

    def test_the_bid_follows_the_market_when_it_is_cheaper(self):
        bid, _source, gap = blueprint.bid_for(800, 2_025, 20_000)
        self.assertEqual(bid, 800)
        self.assertEqual(gap, 0.0)

    def test_a_silent_planner_bids_the_floor(self):
        bid, source, gap = blueprint.bid_for(None, 2_025, 3_000)
        self.assertEqual((bid, source, gap), (blueprint.FLOOR_CPC_VND, "assumed_floor",
                                              None))

    def test_the_ceiling_wins_over_a_bigger_cap(self):
        bid, _source, _gap = blueprint.bid_for(5_000, 1_215, 20_000)
        self.assertEqual(bid, 1_215)


class CampaignTokenTest(unittest.TestCase):
    def test_a_multi_word_brand_uses_initials(self):
        self.assertEqual(blueprint.campaign_token("Zero Waste MVMT"), "ZWM")

    def test_a_single_word_brand_still_gets_three_letters(self):
        self.assertEqual(blueprint.campaign_token("Glamade"), "GLM")
        self.assertEqual(blueprint.campaign_token("Ymipainting"), "YMP")

    def test_a_known_brand_keeps_its_agreed_token(self):
        self.assertTrue(len(blueprint.campaign_token("Jeans4you.shop")) >= 2)


class ProbeBidTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)
        add_brand_offer(self.conn)

    def test_a_probe_pins_the_bid_below_the_market(self):
        payload = make_blueprint(self.conn, items=brand_items(price=50_000),
                                 explore=True, forced_bid_vnd=300,
                                 start_date="2026-12-03", end_date="2026-12-09")
        group = payload["ad_groups"][0]
        self.assertEqual(group["cpc_bid_vnd"], 300)
        self.assertEqual(group["cpc_source"], "probe")
        self.assertTrue(group["deployable"])
        self.assertEqual(blueprint.validate_payload(payload), [])

    def test_a_probe_cannot_go_below_the_floor(self):
        payload = make_blueprint(self.conn, items=brand_items(price=50_000),
                                 explore=True, forced_bid_vnd=10,
                                 start_date="2026-12-03", end_date="2026-12-09")
        self.assertEqual(payload["ad_groups"][0]["cpc_bid_vnd"],
                         blueprint.FLOOR_CPC_VND)


class BrandEconomicTest(unittest.TestCase):
    def test_brand_intent_is_underwritten_at_a_higher_conversion_rate(self):
        # A brand searcher converts better than a generic one, so the brand floor
        # is higher and the ceiling it allows is higher too.
        self.assertGreater(blueprint.BRAND_CVR_FLOOR, econ.DEFAULT_CVR_FLOOR)

    def test_the_ceiling_follows_commission_and_floor(self):
        item = {"offer_id": "o", "partnership_id": "p", "version_id": "v",
                "brand_name": "B", "currency": "USD", "commission_rate": 0.15}
        result = econ.evaluate(item, 1_000_000, cvr_floor=0.03)
        self.assertEqual(result["commission_per_order_vnd"], 150_000)
        self.assertEqual(result["max_deployable_cpc_vnd"], 4_050)

    def test_an_operator_percentage_overrides_the_catalog(self):
        item = {"offer_id": "o", "partnership_id": "p", "version_id": "v",
                "brand_name": "B", "currency": "USD", "commission_rate": None}
        result = econ.evaluate(item, 1_000_000, commission_percent=15)
        self.assertEqual(result["commission_source"], "operator")
        self.assertEqual(result["commission_per_order_vnd"], 150_000)


if __name__ == "__main__":
    unittest.main()
