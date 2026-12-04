"""The digest is the only place a person reads the engine; it must say something."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vela.ads import digest  # noqa: E402


def campaign(**overrides):
    item = {"brand_name": "Test", "offer_id": "offer-1", "status": "ENABLED",
            "campaign": {"budget_amount_vnd": 50_000},
            "economics": {"max_deployable_cpc_vnd": 2_025},
            "group": {"cpc_bid_vnd": 2_025},
            "spend": {"vnd": 0, "clicks": 0, "impressions": 0},
            "orders": 0, "earned": 0, "ad_strength": "EXCELLENT"}
    item.update(overrides)
    return item


def item(**overrides):
    base = {"brand_name": "Test", "offer_id": "offer-1", "status": "ENABLED",
            "ad_strength": "EXCELLENT", "bid": 1_000, "target": 5_000,
            "ceiling": 5_000, "budget": 50_000, "age_days": 3,
            "spend": {"vnd": 0, "clicks": 0, "impressions": 0, "today": 0},
            "orders": 0, "earned": 0}
    base.update(overrides)
    return base


class SignalTest(unittest.TestCase):
    def test_a_stalled_bid_below_target_asks_for_the_ladder(self):
        found = digest.signals([item()], {"ready": []}, {})
        self.assertEqual(found[0]["code"], "ladder_due")

    def test_a_campaign_at_its_ceiling_for_a_week_is_given_up(self):
        found = digest.signals(
            [item(age_days=7, bid=5_000, target=5_000)], {"ready": []}, {})
        self.assertEqual(found[0]["code"], "give_up")
        self.assertIn("dừng", found[0]["action"])

    def test_six_days_is_still_worth_the_last_rung(self):
        found = digest.signals(
            [item(age_days=5, bid=5_000, target=5_000)], {"ready": []}, {})
        self.assertFalse(any(entry["code"] == "give_up" for entry in found))

    def test_a_new_campaign_is_not_an_action_yet(self):
        self.assertEqual(digest.signals([item(age_days=1)], {"ready": []}, {}), [])

    def test_a_ready_offer_is_work_and_a_blocked_one_is_not(self):
        pending = {"ready": [{"brand": "A", "reason": ""}],
                   "blocked": [{"brand": "B", "reason": "volume_too_low"}],
                   "without_link": 3}
        found = digest.signals([], pending, {})
        self.assertEqual([entry["code"] for entry in found], ["publish"])
        self.assertEqual(found[0]["brands"], ["A"])

    def test_money_moving_outranks_cosmetics(self):
        found = digest.signals(
            [item(ad_strength="POOR"),
             item(brand_name="Burner", spend={"vnd": 90_000, "clicks": 30,
                                              "impressions": 900, "today": 45_000})],
            {"ready": []}, {})
        self.assertEqual(found[0]["code"], "budget")


class AnomalyTest(unittest.TestCase):
    def test_a_live_campaign_without_impressions_is_flagged(self):
        findings = digest.anomalies([campaign()], {}, None)
        self.assertTrue(any("impression" in item["what"] for item in findings))
        self.assertTrue(all(item["action"] for item in findings))

    def test_a_healthy_campaign_raises_nothing(self):
        item = campaign()
        item["spend"] = {"vnd": 1_000, "clicks": 2, "impressions": 30}
        self.assertEqual(digest.anomalies([item], {}, None), [])

    def test_spending_past_the_budget_share_is_an_alert(self):
        item = campaign()
        item["spend"] = {"vnd": 45_000, "clicks": 10, "impressions": 100}
        findings = digest.anomalies([item], {}, None)
        self.assertTrue(any(item["level"] == "alert" for item in findings))

    def test_a_weak_ad_strength_is_flagged(self):
        item = campaign()
        item["spend"] = {"vnd": 1_000, "clicks": 2, "impressions": 30}
        item["ad_strength"] = "AVERAGE"
        findings = digest.anomalies([item], {}, None)
        self.assertTrue(any("Ad Strength" in item["what"] for item in findings))

    def test_a_killed_guard_is_reported(self):
        findings = digest.anomalies([], {"killed": True}, None)
        self.assertTrue(any("Kill switch" in item["what"] for item in findings))


if __name__ == "__main__":
    unittest.main()
