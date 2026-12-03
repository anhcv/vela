"""The AOV record: measured from the shop, stored with its source."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from vela.ads import assumptions  # noqa: E402
from scripts import ads_aov  # noqa: E402


class SummariseTest(unittest.TestCase):
    def test_the_median_is_taken_in_vnd(self):
        result = ads_aov.summarise_prices([10, 20, 30, 40], "USD")
        self.assertEqual(result["median_native"], 25.0)
        self.assertEqual(result["aov"], int(round(25 * ads_aov.CURRENCY_VND["USD"])))
        self.assertEqual(result["prices"], 4)

    def test_an_odd_catalogue_keeps_the_middle_value(self):
        self.assertEqual(ads_aov.summarise_prices([9, 50, 300], "USD")["median_native"],
                         50.0)

    def test_an_empty_catalogue_has_no_aov(self):
        self.assertIsNone(ads_aov.summarise_prices([], "USD")["aov"])

    def test_zero_and_negative_prices_are_ignored(self):
        self.assertEqual(ads_aov.summarise_prices([0, -5, 20], "USD")["prices"], 1)


class AssumptionTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.original = assumptions.PATH
        assumptions.PATH = Path(self.dir.name) / "assumptions.json"
        self.addCleanup(lambda: setattr(assumptions, "PATH", self.original))

    def test_the_order_of_evidence_is_respected(self):
        self.assertEqual(assumptions.aov_for("o", explicit=900)["basis"], "cli")
        assumptions.set_aov("o", 500_000, note="page says 20 USD")
        self.assertEqual(assumptions.aov_for("o")["basis"], "operator")
        self.assertEqual(assumptions.aov_for("o")["aov_vnd"], 500_000)
        self.assertTrue(assumptions.aov_for(
            "other", measured={"aov": 700, "source": "browser"})["basis"].startswith("page_"))
        self.assertEqual(assumptions.aov_for("other")["basis"], "assumed_default")

    def test_a_negative_aov_is_refused(self):
        with self.assertRaises(assumptions.AssumptionError):
            assumptions.set_aov("o", -1)


if __name__ == "__main__":
    unittest.main()
