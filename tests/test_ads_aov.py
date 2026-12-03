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


class RetryTest(unittest.TestCase):
    def test_a_closed_page_is_retried_on_the_next_profile(self):
        calls = []

        def fake(link, identity_id, profile_id=None):
            calls.append(identity_id)
            if len(calls) == 1:
                raise RuntimeError("TargetClosedError")
            return {"aov": 1_200_000, "prices": 10, "source": "browser"}

        original = ads_aov.measure_through_browser
        ads_aov.measure_through_browser = fake
        self.addCleanup(lambda: setattr(ads_aov, "measure_through_browser", original))
        result = ads_aov.measure_with_retry("https://example.test", 1, attempts=3)
        self.assertEqual(result["aov"], 1_200_000)
        self.assertEqual(calls, [1, 2])

    def test_every_attempt_failing_returns_the_last_reason(self):
        def always(link, identity_id, profile_id=None):
            raise RuntimeError("TargetClosedError")

        original = ads_aov.measure_through_browser
        ads_aov.measure_through_browser = always
        self.addCleanup(lambda: setattr(ads_aov, "measure_through_browser", original))
        result = ads_aov.measure_with_retry("https://example.test", 1, attempts=2)
        self.assertIsNone(result["aov"])
        self.assertIn("TargetClosedError", result["detail"])


class BestsellerTest(unittest.TestCase):
    def test_a_bestseller_price_list_is_summarised_like_any_other(self):
        result = ads_aov.summarise_prices([21.95, 21.95, 45.0, 120.0], "USD")
        self.assertEqual(result["median_native"], 33.48)
        self.assertEqual(result["prices"], 4)

    def test_the_script_asks_shopify_for_its_own_best_selling_order(self):
        self.assertIn("sort_by=best-selling", ads_aov.BESTSELLER_SCRIPT)

    def test_each_best_seller_price_comes_from_its_own_product_json(self):
        self.assertIn("/products/", ads_aov.BESTSELLER_SCRIPT)
        self.assertIn(".js", ads_aov.BESTSELLER_SCRIPT)


class LeaseTest(unittest.TestCase):
    def test_a_busy_profile_is_reported_not_crashed(self):
        import runtime_pool

        class Busy:
            def __init__(self, *args, **kwargs):
                pass

            def acquire(self, timeout=0):
                raise runtime_pool.LockBusy("held")

        original = runtime_pool.ProfileLease
        runtime_pool.ProfileLease = Busy
        self.addCleanup(lambda: setattr(runtime_pool, "ProfileLease", original))
        with self.assertRaises(RuntimeError) as caught:
            ads_aov.measure_through_browser("https://example.test", 1, profile_id="p1")
        self.assertIn("profile_busy", str(caught.exception))

    def test_the_lease_is_released_after_a_failed_read(self):
        import runtime_pool

        released = []

        class Lease:
            def __init__(self, *args, **kwargs):
                pass

            def acquire(self, timeout=0):
                return self

            def release(self):
                released.append(True)

        original_lease = runtime_pool.ProfileLease
        original_read = ads_aov._read_catalogue
        runtime_pool.ProfileLease = Lease

        def boom(*args, **kwargs):
            raise RuntimeError("page closed")

        ads_aov._read_catalogue = boom
        self.addCleanup(lambda: setattr(runtime_pool, "ProfileLease", original_lease))
        self.addCleanup(lambda: setattr(ads_aov, "_read_catalogue", original_read))
        with self.assertRaises(RuntimeError):
            ads_aov.measure_through_browser("https://example.test", 1, profile_id="p1")
        self.assertEqual(released, [True])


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
