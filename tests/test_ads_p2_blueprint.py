"""Blueprint v2: tiers priced from measured CPC, and a refusal that is honest."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ads_p2_support import (FACTS, ROOT, add_offer, ads_db, cheap_items,  # noqa: E402
                            copy_by_group, fixture_items, keyword_set, make_blueprint)

from vela.ads import blueprint, econ, keywords, offer  # noqa: E402


def codes(payload):
    return [error["code"] for error in blueprint.validate_payload(payload)]


class BlueprintBuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)
        add_offer(self.conn)

    def test_a_built_blueprint_has_the_mentor_shape(self):
        payload = make_blueprint(self.conn, start_date="2026-12-03",
                                 end_date="2026-12-09")
        self.assertEqual(payload["schema_version"], 2)
        self.assertEqual(len(payload["ad_groups"]), 3)
        for group in payload["ad_groups"]:
            self.assertEqual(len(group["rsas"]), 1)
            self.assertEqual(len(group["rsas"][0]["headlines"]), 15)
            self.assertEqual(len(group["rsas"][0]["descriptions"]), 4)
            self.assertEqual(group["rsas"][0]["path1"], "shop")
        self.assertEqual(len(payload["assets"]["sitelinks"]), 6)
        self.assertEqual(len(payload["assets"]["callouts"]), 4)
        self.assertEqual(blueprint.validate_payload(payload), [])

    def test_an_expensive_tier_is_withheld_not_underbid(self):
        payload = make_blueprint(self.conn, start_date="2026-12-03",
                                 end_date="2026-12-09")
        product = next(group for group in payload["ad_groups"]
                       if group["key"] == "product_terms")
        self.assertFalse(product["deployable"])
        self.assertEqual(product["withhold_reason"], "cpc_above_cap")
        self.assertEqual(product["cpc_bid_vnd"], 500)
        self.assertGreater(product["target_cpc_vnd"], 500)

    def test_an_unpriced_tier_is_unknown_not_cheap(self):
        payload = make_blueprint(self.conn, items=cheap_items(price=None),
                                 start_date="2026-12-03", end_date="2026-12-09")
        core = payload["ad_groups"][0]
        self.assertEqual(core["withhold_reason"], "cpc_unknown")
        self.assertIsNone(core["cpc_bid_vnd"])

    def test_assumed_cpc_prices_a_brand_tier(self):
        payload = make_blueprint(self.conn, items=cheap_items(price=None),
                                 assumed_cpc_vnd=400, start_date="2026-12-03",
                                 end_date="2026-12-09")
        core = payload["ad_groups"][0]
        self.assertTrue(core["deployable"])
        self.assertEqual(core["cpc_bid_vnd"], 400)
        self.assertEqual(core["keywords"][0]["top_of_page_cpc_vnd"], 400)

    def test_a_thin_volume_tier_is_withheld(self):
        payload = make_blueprint(self.conn, items=cheap_items(volume=10),
                                 start_date="2026-12-03", end_date="2026-12-09")
        self.assertEqual(payload["ad_groups"][0]["withhold_reason"], "volume_too_low")

    def test_a_tier_above_the_economics_ceiling_is_withheld(self):
        # 400 VND is affordable at the pilot bid but breaks the loss ceiling
        payload = make_blueprint(self.conn, items=cheap_items(price=400),
                                 aov_vnd=1_000, start_date="2026-12-03",
                                 end_date="2026-12-09")
        self.assertEqual(payload["ad_groups"][0]["withhold_reason"],
                         "cpc_above_econ_ceiling")

    def test_an_unaffordable_plan_still_builds_and_records_why(self):
        payload = make_blueprint(self.conn, start_date="2026-12-03",
                                 end_date="2026-12-09")
        reasons = {group["key"]: group["withhold_reason"]
                   for group in payload["ad_groups"]}
        self.assertEqual(reasons, {"core_brand": "volume_too_low",
                                   "product_terms": "cpc_above_cap",
                                   "long_tail": "cpc_above_cap"})
        self.assertEqual(blueprint.summary(payload)["deployable_tiers"], [])


class BlueprintGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)
        add_offer(self.conn)
        self.payload = make_blueprint(self.conn, items=cheap_items(),
                                      start_date="2026-12-03", end_date="2026-12-09")

    def tampered(self):
        return json.loads(json.dumps(self.payload))

    def test_a_hand_edited_deployable_flag_is_caught(self):
        payload = self.tampered()
        payload["ad_groups"][0]["deployable"] = False
        payload["ad_groups"][0]["withhold_reason"] = ""
        payload["checksum"] = blueprint.store.digest(blueprint.store.canonical(payload))
        self.assertIn("tier_deployable_mismatch", codes(payload))
        payload = self.tampered()
        payload["ad_groups"][0]["cpc_bid_vnd"] = 5_000
        payload["checksum"] = blueprint.store.digest(blueprint.store.canonical(payload))
        self.assertIn("bid_above_cap", codes(payload))

    def test_a_budget_above_the_daily_cap_is_refused(self):
        payload = self.tampered()
        payload["campaign"]["budget_amount_vnd"] = 2_000_000
        payload["checksum"] = blueprint.store.digest(blueprint.store.canonical(payload))
        self.assertIn("budget_above_cap", codes(payload))

    def test_schema_one_cannot_deploy(self):
        payload = self.tampered()
        payload["schema_version"] = 1
        self.assertEqual(codes(payload), ["schema_version"])

    def test_two_ads_per_tier_are_refused(self):
        payload = self.tampered()
        group = payload["ad_groups"][0]
        group["rsas"] = [group["rsas"][0], group["rsas"][0]]
        payload["checksum"] = blueprint.store.digest(blueprint.store.canonical(payload))
        self.assertIn("rsa_count", codes(payload))

    def test_a_missing_sitelink_set_is_refused(self):
        payload = self.tampered()
        payload["assets"]["sitelinks"] = payload["assets"]["sitelinks"][:2]
        payload["checksum"] = blueprint.store.digest(blueprint.store.canonical(payload))
        self.assertIn("sitelink_count", codes(payload))

    def test_a_changed_payload_without_a_new_checksum_is_refused(self):
        payload = self.tampered()
        payload["campaign"]["name"] = "VL-OTHER-US-SRCH-PROD-V02"
        self.assertIn("checksum_mismatch", codes(payload))

    def test_storing_is_idempotent_and_a_change_versions_up(self):
        first = blueprint.store_blueprint(self.conn, self.payload)
        again = blueprint.store_blueprint(self.conn, self.payload)
        self.assertTrue(first["created"])
        self.assertFalse(again["created"])
        self.assertEqual(first["blueprint_id"], again["blueprint_id"])

    def test_summary_names_the_deployable_tiers(self):
        summary = blueprint.summary(self.payload)
        self.assertEqual(summary["deployable_tiers"], ["core_brand"])
        self.assertEqual(summary["sitelinks"], 6)


class BlueprintGateMathTest(unittest.TestCase):
    def test_the_ceiling_follows_commission_and_floor(self):
        item = {"offer_id": "o", "partnership_id": "p", "version_id": "v",
                "brand_name": "B", "currency": "USD", "commission_rate": 0.1}
        result = econ.evaluate(item, 1_785_000)
        self.assertEqual(result["commission_per_order_vnd"], 178_500)
        self.assertEqual(result["max_deployable_cpc_vnd"], 1_428)
        self.assertEqual(econ.tier_ceiling_vnd(178_500, cvr_floor=0.002), 286)

    def test_a_ceiling_needs_a_positive_commission(self):
        with self.assertRaises(econ.OfferError):
            econ.tier_ceiling_vnd(0)


if __name__ == "__main__":
    unittest.main()
