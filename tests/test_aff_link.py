import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aff_support import FIXED_NOW, FakeTransport, ready  # noqa: E402

from aff import link  # noqa: E402

LINK = "https://jeans4you.shop/VATHUD6740"


class LinkCheckTests(unittest.TestCase):
    def test_check_performs_zero_tracking_requests(self):
        transport = FakeTransport()
        result = link.check_url(LINK, transport=transport)
        self.assertTrue(result["ok"])
        self.assertEqual(result["tracking_http_requests"], 0)
        self.assertEqual(transport.http_requests, [])
        self.assertEqual({call[0] for call in transport.calls}, {"resolve", "tls"})
        self.assertTrue(result["syntax"]["ok"])
        self.assertTrue(result["dns"]["ok"])
        self.assertTrue(result["tls"]["ok"])

    def test_check_reports_dns_failure_without_http(self):
        transport = FakeTransport(addresses=[])
        result = link.check_url(LINK, transport=transport)
        self.assertFalse(result["ok"])
        self.assertFalse(result["dns"]["ok"])
        self.assertEqual(transport.http_requests, [])

    def test_check_compares_the_declared_destination(self):
        transport = FakeTransport()
        same = link.check_url(LINK, destination="https://jeans4you.shop",
                              transport=transport)
        self.assertTrue(same["destination"]["match"])
        self.assertTrue(same["ok"])
        bare = link.check_url(LINK, destination="jeans4you.shop", transport=transport)
        self.assertTrue(bare["destination"]["match"])
        different = link.check_url(LINK, destination="https://other.example",
                                   transport=transport)
        self.assertFalse(different["destination"]["match"])
        self.assertFalse(different["ok"])
        self.assertEqual(transport.http_requests, [])

    def test_check_rejects_a_link_without_a_path(self):
        result = link.check_url("https://jeans4you.shop", transport=FakeTransport())
        self.assertFalse(result["syntax"]["ok"])
        self.assertEqual(result["syntax"]["reason"], "path")

    def test_http_link_fails_the_tls_check(self):
        result = link.check_url("http://jeans4you.shop/CODE",
                                transport=FakeTransport())
        self.assertFalse(result["tls"]["ok"])
        self.assertEqual(result["tls"]["error"], "not_https")
        self.assertFalse(result["ok"])


class VerifyDestinationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.catalog_path, self.ads_path, self.ads, _ = ready(self.tmp.name)
        self.addCleanup(self.ads.close)

    def test_attempt_is_reserved_before_the_get_and_rate_limits(self):
        seen = {}

        def before_get(url):
            row = self.ads.execute(
                "SELECT state FROM link_observations ORDER BY id DESC LIMIT 1").fetchone()
            seen["state"] = row["state"] if row is not None else None

        transport = FakeTransport()
        transport.on_get = before_get
        result = link.verify_destination(self.ads, "10553191", transport=transport,
                                        now="2026-12-03T00:00:00Z")
        self.assertFalse(result["skipped"])
        self.assertEqual(result["state"], "confirmed")
        self.assertEqual(result["deliberate"], 1)
        self.assertEqual(seen["state"], "attempted")
        self.assertEqual(len(transport.http_requests), 1)

        limited = link.verify_destination(self.ads, "10553191", transport=transport,
                                         now="2026-12-03T01:00:00Z")
        self.assertTrue(limited["skipped"])
        self.assertEqual(limited["reason"], "rate_limited")
        self.assertEqual(len(transport.http_requests), 1)

        later = link.verify_destination(self.ads, "10553191", transport=transport,
                                       now="2026-12-04T02:00:00Z")
        self.assertFalse(later["skipped"])
        self.assertEqual(len(transport.http_requests), 2)

    def test_timeout_counts_as_an_attempted_visit(self):
        transport = FakeTransport(responses=[TimeoutError("timed out")])
        result = link.verify_destination(self.ads, "10553191", transport=transport,
                                        now="2026-12-03T00:00:00Z")
        self.assertEqual(result["state"], "failed_sync")
        self.assertIsNone(result["http_status"])
        row = self.ads.execute("SELECT state, http_status, deliberate FROM link_observations"
                               " ORDER BY id DESC LIMIT 1").fetchone()
        self.assertEqual(row["state"], "failed_sync")
        self.assertEqual(row["deliberate"], 1)
        limited = link.verify_destination(self.ads, "10553191", transport=transport,
                                         now="2026-12-03T01:00:00Z")
        self.assertTrue(limited["skipped"])
        self.assertEqual(len(transport.http_requests), 1)

    def test_redirect_back_to_the_tracking_url_is_not_requested_again(self):
        transport = FakeTransport(responses=[
            {"status": 302, "headers": {"Location": LINK}, "url": LINK}])
        result = link.verify_destination(self.ads, "10553191", transport=transport,
                                        now="2026-12-03T00:00:00Z")
        self.assertEqual(result["state"], "stale")
        self.assertEqual(result["note"], "tracking_url")
        self.assertEqual(len(transport.http_requests), 1)

    def test_destination_mismatch_is_stale(self):
        transport = FakeTransport(responses=[
            {"status": 200, "headers": {}, "url": "https://other.example/landing"}])
        result = link.verify_destination(
            self.ads, "10553191", destination="https://jeans4you.shop",
            transport=transport, now="2026-12-03T00:00:00Z")
        self.assertEqual(result["state"], "stale")
        self.assertEqual(result["note"], "destination_mismatch")
        self.assertEqual(result["final_host"], "other.example")


if __name__ == "__main__":
    unittest.main()
