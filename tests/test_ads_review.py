import csv
from pathlib import Path
import tempfile
import unittest

from scripts.ads_review import ADS_FIELDS, LEDGER_FIELDS, review


class AdsReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ads = Path(temp.name) / "ads.csv"
        self.events = Path(temp.name) / "events.csv"
        self.date = "2026-11-28"
        self.prefix = [self.date, "Asia/Ho_Chi_Minh", "VND"]

    def write(self, path, headers, rows):
        with path.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.writer(stream)
            writer.writerow(headers)
            for row in rows:
                writer.writerow(self.prefix + row)

    def report(self):
        return review(self.ads, self.events, self.date, self.date)

    def test_aggregation_excludes_double_counting_and_preserves_unmatched_cost(self):
        ad = ["c1", "cam1", "p1", "allowed", 10, 5000]
        self.write(self.ads, ADS_FIELDS, [ad, ad, ["c2", "cam1", "", "unknown", 2, 1000],
                                          ["c1", "cam2", "p1|p2", "denied", 1, 700]])
        order = ["creator:event1", "p1", "valid_order", 0]
        self.write(self.events, LEDGER_FIELDS, [order, order, ["creator:income", "p1", "commission", 11000],
                                                ["creator:refund", "p1", "reversal", 500],
                                                ["creator:cash", "p1", "payout", 7000]])
        result = self.report()
        p = result["portfolio"]
        self.assertEqual(p["cost_vnd"], 6700)
        self.assertEqual(p["commission_less_ads_vnd"], 3800)
        self.assertEqual(p["payout_vnd"], 7000)
        self.assertEqual(p["net_orders"], 1)
        self.assertIsNone(result["pilot"]["daily_loss_limit_vnd"])
        decisions = {g["attribution"]: g["proposal"] for g in result["partnerships"]}
        self.assertEqual(decisions["ambiguous"], "review_stop_paid_search")
        self.assertEqual(decisions["unknown"], "resolve_attribution")
        self.assertEqual(decisions["matched"], "review_profitable_partnership")

    def test_conflicting_duplicate_is_rejected(self):
        ad = ["c1", "cam1", "p1", "allowed", 10, 5000]
        self.write(self.ads, ADS_FIELDS, [ad, [*ad[:-1], 6000]])
        self.write(self.events, LEDGER_FIELDS, [])
        with self.assertRaisesRegex(ValueError, "conflicting rows"):
            self.report()

    def test_inconsistent_currency_is_rejected(self):
        self.write(self.ads, ADS_FIELDS, [])
        self.prefix[2] = "USD"
        self.write(self.events, LEDGER_FIELDS, [["event1", "p1", "commission", 5]])
        with self.assertRaisesRegex(ValueError, "currency or reporting timezone"):
            self.report()

    def test_outside_period_excluded_from_current_cash_and_revenue(self):
        self.write(self.ads, ADS_FIELDS, [])
        self.prefix[0] = "2026-11-27"
        self.write(self.events, LEDGER_FIELDS, [["event1", "p1", "commission", 5000]])
        self.assertEqual(self.report()["portfolio"]["commission_less_ads_vnd"], 0)


if __name__ == "__main__":
    unittest.main()
