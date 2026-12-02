import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ads_p2_support import add_offer, ads_db  # noqa: E402

from vela.ads import pnl, reconcile  # noqa: E402
from scripts import vela_dashboard, vela_pnl  # noqa: E402

CUSTOMER = "2600015713"
CAMPAIGN = "24579313626"
DAY = "2026-12-02"


def snapshot(conn, capture, observed, orders, visits, commission,
             source="collabs_api"):
    conn.execute(
        "INSERT INTO aff_snapshots(account_id, partnership_id, capture_id,"
        " observed_at, source, source_cutoff, collection_start, collection_end,"
        " orders, link_visits, commission_amount, commission_currency,"
        " observation_state, coverage_note, raw_json, checksum)"
        " VALUES('creator-0015','10553191',?,?,?,NULL,?,?,?,?,?,"
        " 'USD','complete','','{}',?)",
        (capture, observed, source, observed, observed, orders, visits, commission,
         capture))


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)
        add_offer(self.conn)
        self.conn.execute(
            "INSERT INTO campaign_bindings(customer_id, campaign_id, offer_version_id,"
            " experiment, effective_from) VALUES(?,?,?,?,?)",
            (CUSTOMER, CAMPAIGN, "offer-10553191-v1", "pilot", DAY + "T00:00:00Z"))
        self.conn.execute(
            "INSERT INTO report_coverage(customer_id, campaign_id, date, state,"
            " query_id, checked_at) VALUES(?,?,?,'complete','q','now')",
            (CUSTOMER, CAMPAIGN, DAY))
        self.conn.execute(
            "INSERT INTO ads_cost_daily(customer_id, campaign_id, date, currency,"
            " impressions, clicks, cost_micros) VALUES(?,?,?,'VND',40,5,2000000)",
            (CUSTOMER, CAMPAIGN, DAY))
        snapshot(self.conn, "cap-09", DAY + "T09:00:00Z", 5, 50, 100)
        snapshot(self.conn, "cap-12", DAY + "T12:00:00Z", 6, 60, 120)
        snapshot(self.conn, "cap-17", DAY + "T17:00:00Z", 7, 70, 110)
        for end, commission, corrections, coverage in (
                ("2026-12-02T12:00:00Z", 20, 0, "complete"),
                ("2026-12-02T17:00:00Z", -10, 1, "complete")):
            self.conn.execute(
                "INSERT INTO offer_periods(offer_id, start_at, end_at, orders_delta,"
                " commission_delta, corrections, resets, coverage, method)"
                " VALUES('offer-10553191','2026-12-02T09:00:00Z',?,1,?,?,0,?,"
                " 'delta')",
                (end, commission, corrections, coverage))

    def test_pnl_row_has_separate_money_columns(self):
        result = reconcile.run(self.conn, "10553191", DAY, DAY, commit=True)
        self.assertEqual(result["spend_vnd"], 2)
        self.assertEqual(result["clicks"], 5)
        self.assertEqual(result["earned"], 2_550)
        self.assertEqual(result["pending"], 2_550)
        self.assertEqual(result["settled"], 0)
        self.assertEqual(result["cash"], 0)
        self.assertEqual(result["coverage"], "complete")
        self.assertEqual(result["link_visits"], 20)
        self.assertEqual(result["traffic_scope"],
                         "ads_clicks=5; link_visits=20; ads_share=0.2")
        stored = self.conn.execute("SELECT * FROM offer_performance").fetchone()
        self.assertEqual(stored["earned"], 2_550)
        self.assertEqual(stored["pending"], 2_550)
        self.assertEqual(stored["settled"], 0)
        self.assertEqual(stored["cash"], 0)

    def test_fixture_snapshots_are_ignored(self):
        snapshot(self.conn, "cap-fixture", DAY + "T17:30:00Z", 99, 999, 9_999,
                 source="fixture:four_captures")
        result = reconcile.run(self.conn, "10553191", DAY, DAY, commit=True)
        self.assertEqual(result["earned"], 2_550)
        self.assertEqual(result["link_visits"], 20)
        self.assertEqual(result["coverage"], "complete")

    def test_fixture_only_coverage_is_unknown(self):
        self.conn.execute("DELETE FROM aff_snapshots")
        self.conn.execute("DELETE FROM offer_periods")
        snapshot(self.conn, "cap-fixture", DAY + "T17:30:00Z", 99, 999, 9_999,
                 source="fixture:four_captures")
        result = reconcile.run(self.conn, "10553191", DAY, DAY, commit=True)
        self.assertEqual(result["coverage"], "unknown")
        self.assertEqual(result["earned"], 0)
        self.assertIn("affiliate_captures_insufficient", result["coverage_reasons"])

    def test_incomplete_coverage_leaves_spend_unknown(self):
        self.conn.execute("DELETE FROM report_coverage")
        result = reconcile.run(self.conn, "10553191", DAY, DAY, commit=True)
        self.assertEqual(result["coverage"], "unknown")
        self.assertIsNone(result["spend_vnd"])
        self.assertIsNone(result["clicks"])
        self.assertIn("cost_coverage_incomplete", result["coverage_reasons"])

    def test_pnl_reads_the_stored_columns(self):
        reconcile.run(self.conn, "10553191", DAY, DAY, commit=True)
        rows = pnl.load_rows(self.conn, DAY, DAY)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["earned"], 2_550)
        self.assertEqual(rows[0]["pending"], 2_550)
        self.assertEqual(rows[0]["settled"], 0)
        self.assertEqual(rows[0]["cash"], 0)
        self.assertEqual(rows[0]["net_vnd"], 2_548)
        totals = pnl.totals(rows)
        self.assertEqual(totals["earned"], 2_550)

    def test_cli_pnl_report(self):
        reconcile.run(self.conn, "10553191", DAY, DAY, commit=True)
        with patch.object(vela_pnl.report, "record_run", return_value=91), \
                patch.object(sys, "argv", [
                    "vela_pnl.py", "report", "--from", DAY, "--to", DAY,
                    "--db", str(Path(self.tmp.name) / "ads.sqlite3")]), \
                redirect_stdout(io.StringIO()) as out:
            code = vela_pnl.main()
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(payload["run"], 91)
        self.assertEqual(payload["results"][0]["earned"], 2_550)
        self.assertEqual(payload["checkpoint"]["columns"],
                         ["earned", "pending", "settled", "cash"])

    def test_dashboard_builds_html_and_json(self):
        reconcile.run(self.conn, "10553191", DAY, DAY, commit=True)
        out = Path(self.tmp.name) / "dash" / "ads.html"
        with patch.object(vela_dashboard.report, "record_run", return_value=92), \
                patch.object(sys, "argv", [
                    "vela_dashboard.py", "build", "--from", DAY, "--to", DAY,
                    "--out", str(out), "--db",
                    str(Path(self.tmp.name) / "ads.sqlite3")]), \
                redirect_stdout(io.StringIO()) as stdout:
            code = vela_dashboard.main()
        payload = json.loads(stdout.getvalue())
        self.assertEqual(code, 0)
        self.assertTrue(out.is_file())
        self.assertTrue(out.with_suffix(".json").is_file())
        text = out.read_text(encoding="utf-8")
        for heading in ("Earned", "Pending", "Settled", "Cash"):
            self.assertIn(heading, text)
        self.assertEqual(payload["results"][0]["rows"], 1)


if __name__ == "__main__":
    unittest.main()
