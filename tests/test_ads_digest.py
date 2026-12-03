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
