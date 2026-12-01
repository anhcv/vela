import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aff_support import ready  # noqa: E402

from aff import reconcile  # noqa: E402
from scripts import aff_reconcile  # noqa: E402

ACCOUNT = "creator-0015"
PARTNERSHIP = "10553191"


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.catalog_path, self.ads_path, self.ads, _ = ready(self.tmp.name)
        self.addCleanup(self.ads.close)

    def snapshot(self, capture_id, observed_at, commission, *, orders=1,
                 state="complete", scope=None, currency="USD", reset=False):
        raw = {"scope": scope if scope is not None else {"from": "2026-12-01"}}
        if reset:
            raw["reset"] = True
        self.ads.execute(
            "INSERT INTO aff_snapshots(account_id, partnership_id, capture_id,"
            " observed_at, source, source_cutoff, collection_start, collection_end,"
            " orders, link_visits, commission_amount, commission_currency,"
            " observation_state, coverage_note, raw_json, checksum)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (ACCOUNT, PARTNERSHIP, capture_id, observed_at, "collabs_api", None,
             observed_at, observed_at, orders, 10, commission, currency, state, "",
             json.dumps(raw), capture_id + "-sum"))

    def periods(self):
        return [dict(row) for row in self.ads.execute(
            "SELECT * FROM offer_periods ORDER BY start_at").fetchall()]

    def test_complete_series_keeps_identical_totals_as_zero_delta(self):
        self.snapshot("cap-1", "2026-12-02T09:00:00Z", 100)
        self.snapshot("cap-2", "2026-12-02T12:00:00Z", 120)
        self.snapshot("cap-3", "2026-12-02T17:00:00Z", 120)
        result = reconcile.run(self.ads, window_days=7, now="2026-12-02T18:00:00Z")
        self.assertEqual(result["periods"], 2)
        rows = self.periods()
        self.assertEqual([row["commission_delta"] for row in rows], [20, 0])
        self.assertEqual(rows[0]["method"], "delta")
        self.assertEqual(rows[0]["coverage"], "complete")

    def test_decrease_is_a_signed_correction_not_a_new_baseline(self):
        self.snapshot("cap-1", "2026-12-02T09:00:00Z", 100)
        self.snapshot("cap-2", "2026-12-02T12:00:00Z", 90)
        self.snapshot("cap-3", "2026-12-02T17:00:00Z", 100)
        result = reconcile.run(self.ads, window_days=7, now="2026-12-02T18:00:00Z")
        self.assertEqual(result["periods"], 2)
        rows = self.periods()
        self.assertEqual([row["commission_delta"] for row in rows], [-10, 10])
        self.assertEqual(rows[0]["corrections"], 1)
        self.assertEqual(rows[0]["method"], "delta_correction")
        self.assertEqual(rows[1]["corrections"], 0)
        self.assertEqual(rows[1]["method"], "delta")

    def test_scope_change_starts_a_new_baseline(self):
        self.snapshot("cap-1", "2026-12-02T09:00:00Z", 100,
                      scope={"from": "2026-12-01"})
        self.snapshot("cap-2", "2026-12-02T12:00:00Z", 90,
                      scope={"from": "2026-11-01"})
        reconcile.run(self.ads, window_days=7, now="2026-12-02T18:00:00Z")
        row = self.periods()[0]
        self.assertEqual(row["resets"], 1)
        self.assertEqual(row["corrections"], 0)
        self.assertIsNone(row["commission_delta"])
        self.assertEqual(row["coverage"], "partial")
        self.assertEqual(row["method"], "reset_scope_changed")

    def test_explicit_reset_is_not_a_correction(self):
        self.snapshot("cap-1", "2026-12-02T09:00:00Z", 100)
        self.snapshot("cap-2", "2026-12-02T12:00:00Z", 20, reset=True)
        reconcile.run(self.ads, window_days=7, now="2026-12-02T18:00:00Z")
        row = self.periods()[0]
        self.assertEqual(row["resets"], 1)
        self.assertEqual(row["method"], "reset_requested")
        self.assertIsNone(row["commission_delta"])

    def test_currency_change_starts_a_new_baseline(self):
        self.snapshot("cap-1", "2026-12-02T09:00:00Z", 100, currency="USD")
        self.snapshot("cap-2", "2026-12-02T12:00:00Z", 90, currency="CAD")
        reconcile.run(self.ads, window_days=7, now="2026-12-02T18:00:00Z")
        row = self.periods()[0]
        self.assertEqual(row["resets"], 1)
        self.assertEqual(row["method"], "reset_currency_changed")

    def test_partial_snapshot_is_excluded_before_pairing(self):
        self.snapshot("cap-1", "2026-12-02T09:00:00Z", 100)
        self.snapshot("cap-2", "2026-12-02T12:00:00Z", 900, state="partial")
        self.snapshot("cap-3", "2026-12-02T12:01:00Z", 120)
        result = reconcile.run(self.ads, window_days=7, now="2026-12-02T18:00:00Z")
        self.assertEqual(result["periods"], 1)
        self.assertEqual(result["partial_snapshots"], 1)
        row = self.periods()[0]
        self.assertEqual(row["commission_delta"], 20)
        self.assertEqual(row["coverage"], "complete")

    def test_rerun_upserts_the_same_periods(self):
        self.snapshot("cap-1", "2026-12-02T09:00:00Z", 100)
        self.snapshot("cap-2", "2026-12-02T12:00:00Z", 120)
        reconcile.run(self.ads, window_days=7, now="2026-12-02T18:00:00Z")
        reconcile.run(self.ads, window_days=7, now="2026-12-02T19:00:00Z")
        self.assertEqual(self.ads.execute(
            "SELECT count(*) FROM offer_periods").fetchone()[0], 1)
        self.assertEqual(self.periods()[0]["commission_delta"], 20)

    def test_window_excludes_older_pairs(self):
        self.snapshot("cap-1", "2026-11-01T09:00:00Z", 100)
        self.snapshot("cap-2", "2026-11-20T09:00:00Z", 120)
        result = reconcile.run(self.ads, window_days=1, now="2026-12-02T18:00:00Z")
        self.assertEqual(result["periods"], 0)
        self.assertEqual(result["skipped"], 1)

    def test_cli_run_records_one_run_row(self):
        self.snapshot("cap-1", "2026-12-02T09:00:00Z", 100)
        self.snapshot("cap-2", "2026-12-02T12:00:00Z", 120)
        captured = {}

        def fake_run(tool, scope, code, summary, started):
            captured.update({"tool": tool, "scope": scope, "code": code})
            return 11

        with patch.object(aff_reconcile.report, "record_run", side_effect=fake_run), \
                patch.object(sys, "argv", [
                    "aff_reconcile.py", "run", "--window", "7",
                    "--now", "2026-12-02T18:00:00Z", "--db", str(self.ads_path)]), \
                redirect_stdout(io.StringIO()) as out:
            code = aff_reconcile.main()
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(payload["run"], 11)
        self.assertEqual(payload["ok"], 1)
        self.assertEqual(captured["tool"], "aff_reconcile")


if __name__ == "__main__":
    unittest.main()
