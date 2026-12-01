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

from vela.ads import econ, offer  # noqa: E402
from scripts import ads_econ  # noqa: E402


class EconTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)
        add_offer(self.conn)

    def test_plan_scenarios_and_break_even(self):
        item = offer.load_offer(self.conn, "10553191")
        result = econ.evaluate(item, 1_785_000)
        self.assertEqual(result["commission_per_order_vnd"], 178_500)
        self.assertEqual([row["break_even_cpc_vnd"] for row in result["scenarios"]],
                         [357, 500, 714, 1071])
        self.assertEqual([row["verdict_at_pilot_cpc"] for row in result["scenarios"]],
                         ["loss", "break_even", "profit", "profit"])
        self.assertEqual(result["break_even_cvr_percent"], 0.2801)
        self.assertEqual(result["pilot_max_cpc_vnd"], 500)
        self.assertEqual(result["hard_ceiling_cpc_vnd"], 1000)

    def test_three_cvr_scenarios_are_reported(self):
        item = offer.load_offer(self.conn, "offer-10553191")
        result = econ.evaluate(item, 1_785_000, [0.002, 0.0028, 0.004])
        self.assertEqual(len(result["scenarios"]), 3)
        self.assertEqual([row["cvr_percent"] for row in result["scenarios"]],
                         [0.2, 0.28, 0.4])

    def test_bid_501_is_above_the_pilot_maximum(self):
        with self.assertRaises(econ.BidRejected) as caught:
            econ.check_pilot_bid(501)
        self.assertEqual(caught.exception.code, "bid_above_pilot_max")

    def test_bid_1000_is_at_or_above_the_hard_ceiling(self):
        with self.assertRaises(econ.BidRejected) as caught:
            econ.check_pilot_bid(1000)
        self.assertEqual(caught.exception.code, "bid_at_or_above_hard_ceiling")

    def test_bid_500_is_the_pilot_value(self):
        self.assertEqual(econ.check_pilot_bid(500), 500)

    def test_invalid_aov_and_cvr_are_refused(self):
        item = offer.load_offer(self.conn, "10553191")
        with self.assertRaises(offer.OfferError):
            econ.evaluate(item, 0)
        with self.assertRaises(offer.OfferError):
            econ.evaluate(item, 1_785_000, [0])
        with self.assertRaises(offer.OfferError):
            econ.evaluate(item, 1_785_000, [1.2])

    def test_unreadable_commission_is_refused(self):
        self.conn.execute("UPDATE offer_versions SET commission_json=?",
                          ('[{"type":"FIXED","value":10}]',))
        with self.assertRaises(offer.OfferError) as caught:
            offer.load_offer(self.conn, "10553191")
        self.assertEqual(caught.exception.code, "commission_unsupported")

    def test_cli_prints_one_object_and_records_a_run(self):
        captured = {}

        def fake_run(tool, scope, code, summary, started):
            captured.update({"tool": tool, "scope": scope, "code": code})
            return 31

        with patch.object(ads_econ.report, "record_run", side_effect=fake_run), \
                patch.object(sys, "argv", [
                    "ads_econ.py", "evaluate", "--offer", "10553191",
                    "--aov-vnd", "1785000", "--cvr", "0.002,0.0028,0.004",
                    "--db", str(Path(self.tmp.name) / "ads.sqlite3")]), \
                redirect_stdout(io.StringIO()) as out:
            code = ads_econ.main()
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(payload["run"], 31)
        self.assertEqual(payload["results"][0]["commission_per_order_vnd"], 178_500)
        self.assertEqual(captured["tool"], "ads_econ")


if __name__ == "__main__":
    unittest.main()
