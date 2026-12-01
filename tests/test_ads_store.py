import sqlite3
import tempfile
import unittest
from pathlib import Path

from vela.ads import store


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "vela-ads.sqlite3"
        self.db = store.connect(self.path, init=True)
        self.addCleanup(self.db.close)

    def test_schema_is_v2_with_all_tables(self):
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone()[0], 2)
        tables = {row[0] for row in self.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        for name in ("launch_approvals", "report_coverage", "report_watermarks",
                     "deployment_intents", "guard_events", "offer_versions", "runs"):
            self.assertIn(name, tables)
        self.assertEqual(len(tables), 22)

    def test_init_is_idempotent(self):
        self.db.close()
        store.connect(self.path, init=True).close()

    def test_future_schema_version_is_refused(self):
        self.db.execute("PRAGMA user_version=99")
        with self.assertRaises(ValueError):
            store.connect(self.path, init=True)

    def test_coverage_state_is_constrained(self):
        self.db.execute("INSERT INTO report_coverage(customer_id,campaign_id,date,state,"
                        "checked_at) VALUES('c','*','2026-12-01','complete','now')")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO report_coverage(customer_id,campaign_id,date,state,"
                            "checked_at) VALUES('c','*','2026-12-02','complte','now')")

    def test_observation_state_is_required(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO aff_snapshots(account_id,partnership_id,observed_at,"
                            "source,checksum) VALUES('a','p','now','api','x')")

    def test_only_one_active_binding_per_offer_version(self):
        self.db.execute("INSERT INTO offers(id,partnership_id,creator_id,brand_id)"
                        " VALUES('o1','p1','c1','b1')")
        self.db.execute("INSERT INTO offer_versions(id,offer_id,checksum,effective_from)"
                        " VALUES('v1','o1','sum','2026-12-01')")
        self.db.execute("INSERT INTO campaign_bindings(customer_id,campaign_id,offer_version_id,"
                        "effective_from) VALUES('1111111111','k1','v1','2026-12-01')")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO campaign_bindings(customer_id,campaign_id,"
                            "offer_version_id,effective_from)"
                            " VALUES('1111111111','k2','v1','2026-12-02')")

    def test_campaign_state_is_keyed_by_customer_and_campaign(self):
        self.db.execute("INSERT INTO campaign_state(customer_id,campaign_id,checked_at)"
                        " VALUES('1111111111','999','now')")
        self.db.execute("INSERT INTO campaign_state(customer_id,campaign_id,checked_at)"
                        " VALUES('2222222222','999','now')")
        rows = self.db.execute("SELECT count(*) FROM campaign_state").fetchone()[0]
        self.assertEqual(rows, 2)

    def test_unfinished_run_has_null_exit(self):
        run_id = store.start_run(self.db, "ads_metrics", "all")
        self.assertIsNone(self.db.execute("SELECT exit FROM runs WHERE id=?",
                                          (run_id,)).fetchone()[0])
        store.finish_run(self.db, run_id, 0, {"ok": 1})
        row = self.db.execute("SELECT exit, finished_at FROM runs WHERE id=?",
                              (run_id,)).fetchone()
        self.assertEqual(row["exit"], 0)
        self.assertIsNotNone(row["finished_at"])


if __name__ == "__main__":
    unittest.main()
