import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ads_p2_support import ads_db  # noqa: E402

from vela.ads import api, metrics  # noqa: E402
from scripts import ads_metrics  # noqa: E402

CUSTOMER = "2600015713"
CAMPAIGN = "24579313626"


def row(day, cost_micros=1000000, clicks=2, impressions=20, currency="VND"):
    return {
        "campaign": {"id": CAMPAIGN, "name": "VL-J4Y-US-SRCH-PROD-V01"},
        "segments": {"date": day},
        "customer": {"currencyCode": currency},
        "metrics": {"costMicros": str(cost_micros), "clicks": str(clicks),
                    "impressions": str(impressions)},
    }


class FakeMetricsClient:
    def __init__(self, rows=None, error=None, currency="VND"):
        self.rows = list(rows or [])
        self.error = error
        self.currency = currency
        self.calls = []
        self.last_request_id = "req-12345678901234567890"

    def search(self, customer_id, query, *, login_customer_id=None, max_pages=50):
        self.calls.append({"customer": customer_id, "query": query})
        if self.error is not None:
            raise self.error
        return list(self.rows)

    def customer(self, customer_id, *, login_customer_id=None):
        self.calls.append({"customer": customer_id})
        return {"id": customer_id, "currencyCode": self.currency,
                "timeZone": "America/New_York"}


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)

    def collect(self, client, start="2026-11-24", end="2026-11-30", commit=True):
        return metrics.collect(client, self.conn, CUSTOMER, CAMPAIGN, start, end,
                               commit=commit)

    def test_complete_seven_day_window(self):
        rows = [row("2026-11-%02d" % day) for day in range(24, 31)]
        result = self.collect(FakeMetricsClient(rows))
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["dates"], 7)
        self.assertEqual(result["rows"], 7)
        self.assertEqual(result["written"], 7)
        self.assertEqual(result["currency"], "VND")
        self.assertEqual(result["spend_micros"], 7_000_000)
        self.assertEqual(result["clicks"], 14)
        coverage = self.conn.execute(
            "SELECT state, count(*) FROM report_coverage GROUP BY state").fetchall()
        self.assertEqual([(item[0], item[1]) for item in coverage], [("complete", 7)])
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM ads_cost_daily").fetchone()[0], 7)

    def test_missing_row_with_complete_coverage_is_zero(self):
        client = FakeMetricsClient([])
        result = self.collect(client)
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["rows"], 0)
        cost = metrics.cost_for(self.conn, CAMPAIGN, "2026-11-24", "2026-11-30")
        self.assertTrue(cost["complete"])
        self.assertEqual(cost["cost_micros"], 0)
        self.assertEqual(cost["clicks"], 0)

    def test_partial_result_is_not_complete(self):
        client = FakeMetricsClient(error=api.PartialResult("cap", count=3))
        result = self.collect(client)
        self.assertEqual(result["state"], "partial")
        self.assertEqual(result["rows"], 0)
        cost = metrics.cost_for(self.conn, CAMPAIGN, "2026-11-24", "2026-11-30")
        self.assertFalse(cost["complete"])
        self.assertEqual(len(cost["unknown_dates"]), 7)
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM ads_cost_daily").fetchone()[0], 0)

    def test_failed_result_is_not_complete(self):
        client = FakeMetricsClient(error=api.AuthExpired("expired"))
        result = self.collect(client)
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["error"], "auth_expired")
        self.assertFalse(metrics.cost_for(
            self.conn, CAMPAIGN, "2026-11-24", "2026-11-30")["complete"])

    def test_dry_run_writes_nothing(self):
        rows = [row("2026-11-24")]
        result = self.collect(FakeMetricsClient(rows), start="2026-11-24",
                              end="2026-11-24", commit=False)
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["written"], 0)
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM report_coverage").fetchone()[0], 0)
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM ads_cost_daily").fetchone()[0], 0)

    def test_invalid_date_window(self):
        with self.assertRaises(metrics.MetricsError):
            self.collect(FakeMetricsClient([]), start="2026-11-30", end="2026-11-24")

    def test_cli_collect_and_status(self):
        settings = None
        client = FakeMetricsClient([row("2026-11-24")])
        with patch.object(ads_metrics, "build_client", return_value=(
                type("S", (), {"customer_id": CUSTOMER, "login_customer_id": "1"})(),
                client)), \
                patch.object(ads_metrics.report, "record_run", return_value=81), \
                patch.object(sys, "argv", [
                    "ads_metrics.py", "collect", "--campaign", CAMPAIGN,
                    "--from", "2026-11-24", "--to", "2026-11-24", "--commit",
                    "--db", str(Path(self.tmp.name) / "ads.sqlite3")]), \
                redirect_stdout(io.StringIO()) as out:
            code = ads_metrics.main()
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(payload["run"], 81)
        self.assertEqual(payload["results"][0]["state"], "complete")
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM report_coverage").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
