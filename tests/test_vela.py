import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vela.cli import main


class VelaTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "vela.sqlite3"
        self.run_cli("init")

    def run_cli(self, *args, fails=False):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--db", str(self.db), *args])
        self.assertEqual(code, 1 if fails else 0, (out.getvalue(), err.getvalue()))
        return json.loads(err.getvalue() if fails else out.getvalue())

    def write_catalog(self, *rows):
        path = self.root / "brands.csv"
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["brand_name", "application_url", "external_id"])
            w.writerows(rows)
        return str(path)

    def seed(self):
        path = self.write_catalog(("A", "https://example.test/apply", "b"))
        self.run_cli("import-catalog", path)
        self.run_cli("register", "c", "consent:test")

    def post(self, event, kind, amount, *args, date="2026-11-01", fails=False):
        return self.run_cli("ledger", event, "c", "b", kind, str(amount), date, *args, fails=fails)

    def test_catalog_replay_and_conflict_rollback(self):
        row = ("", "https://example.test/apply", "")
        path = self.write_catalog(row, row)
        self.assertEqual(self.run_cli("import-catalog", path), {"inserted": 1, "existing": 1})
        self.assertEqual(self.run_cli("import-catalog", path)["existing"], 2)
        b = self.run_cli("brands")[0]
        self.assertTrue(b["id"].startswith("brand-"))
        self.assertEqual(b["name"], "example.test")
        path = self.write_catalog(("New", "https://else.test", "new"),
                                  ("Bad", "https://example.test/apply", "collision"))
        self.run_cli("import-catalog", path, fails=True)
        self.assertEqual(self.run_cli("status")["brands"], 1)

    def test_links_terms_and_pause(self):
        self.seed()
        self.run_cli("application", "unauthorized", "b", "submitted", fails=True)
        self.run_cli("application", "c", "b", "submitted")
        self.run_cli("application", "c", "b", "approved")
        self.assertEqual(self.run_cli("report")["approved_waiting_link_current"], 1)
        self.assertEqual(self.run_cli("report")["approved_with_link_current"], 0)
        self.run_cli("application", "c", "b", "approved", "--link", "https://example.test/r/creator")
        self.assertEqual(self.run_cli("cohorts")[0]["approved_link_percent"], 100)
        self.run_cli("terms", "b", "allowed", "contract:demo")
        self.assertEqual(self.run_cli("partnerships", "c", "--show-links")[0]["link"],
                         "https://example.test/r/creator")
        self.run_cli("application", "c", "b", "draft", fails=True)
        self.run_cli("pause")
        self.assertTrue(self.run_cli("init")["paused"])
        self.run_cli("application", "c", "b", "ended", fails=True)
        self.assertEqual(self.run_cli("report")["approved_with_link_current"], 1)
        self.run_cli("resume")
        self.run_cli("application", "c", "b", "ended")
        self.assertEqual(self.run_cli("report")["approved_with_link_current"], 0)

    def test_ledger_replay_refunds_and_dates(self):
        self.seed()
        self.run_cli("application", "c", "b", "approved", "--link", "https://example.test/r")
        self.assertTrue(self.post("sale-1", "commission", 160)["inserted"])
        self.assertFalse(self.post("sale-1", "commission", 160)["inserted"])
        self.post("sale-1", "commission", 161, fails=True)
        self.post("p", "payout", 120)
        self.post("a", "ad_cost", 45)
        self.post("r", "refund", 30, "--sale", "sale-1")
        self.post("wrong", "refund", 131, "--sale", "sale-1", fails=True)
        self.post("refund-2", "refund", 130, "--sale", "sale-1", date="2026-11-20")
        r = self.run_cli("report", "--until", "2026-11-01", "--by-partnership")
        self.assertEqual(r["contribution_after_ads_vnd"], 85)
        self.assertEqual(r["payout_received_vnd"], 120)
        self.assertEqual(r["active_profitable_pairs_with_valid_sale"], 1)
        self.assertEqual(r["valid_sales_in_period_as_of_end"], 1)
        self.assertEqual(r["partnerships_with_events"][0]["contribution"], 85)
        r = self.run_cli("report")
        self.assertEqual(r["valid_sales_in_period_as_of_end"], 0)
        self.assertEqual(r["contribution_after_ads_vnd"], -45)
        self.run_cli("report", "--since", "2026-11-02", "--until", "2026-11-01", fails=True)

    def test_survey_missing_information_stays_open(self):
        self.seed()
        path = self.root / "survey.json"
        path.write_text(json.dumps({"questions": ["Niche?", "Audience?"], "facts": {"Niche?": "Books"}}))
        out = self.run_cli("draft", "c", "b", "--input", str(path))
        self.assertEqual(out["answers"][0]["answer"], "Books")
        self.assertEqual(out["answers"][1]["state"], "needs_creator_input")
        self.assertFalse(out["submitted"])


if __name__ == "__main__":
    unittest.main()
