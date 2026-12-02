import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vela.ads import store  # noqa: E402


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "vela-ads.sqlite3"
        self.db = store.connect(self.path, init=True)
        self.addCleanup(self.db.close)

    def test_default_path_is_anchored_to_the_repository(self):
        self.assertTrue(store.DEFAULT_PATH.is_absolute())

    def test_schema_is_current_with_all_tables(self):
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone()[0],
                         store.SCHEMA_VERSION)
        tables = {row[0] for row in self.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        for name in ("launch_approvals", "report_coverage", "report_watermarks",
                     "deployment_intents", "guard_events", "offer_versions", "runs"):
            self.assertIn(name, tables)
        self.assertEqual(len(tables), 23)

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

    def test_upgrade_from_v1_matches_a_fresh_install(self):
        legacy = Path(self.tmp.name) / "legacy.sqlite3"
        raw = sqlite3.connect(legacy)
        raw.execute("CREATE TABLE offers (id TEXT PRIMARY KEY, partnership_id TEXT NOT NULL UNIQUE,"
                    " creator_id TEXT NOT NULL, brand_id TEXT NOT NULL, brand_name TEXT NOT NULL DEFAULT '',"
                    " store_id TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open',"
                    " created_at TEXT NOT NULL DEFAULT 'x')")
        raw.execute("PRAGMA user_version=1")
        raw.commit()
        raw.close()
        db = store.connect(legacy, init=True)
        try:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],
                             store.SCHEMA_VERSION)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO offers(id,partnership_id,creator_id,brand_id,status)"
                           " VALUES('o','p','c','b','bogus')")
        finally:
            db.close()

    def test_upgrade_refuses_a_non_empty_database(self):
        legacy = Path(self.tmp.name) / "dirty.sqlite3"
        raw = sqlite3.connect(legacy)
        raw.execute("CREATE TABLE offers (id TEXT PRIMARY KEY)")
        raw.execute("INSERT INTO offers(id) VALUES('keep-me')")
        raw.execute("PRAGMA user_version=1")
        raw.commit()
        raw.close()
        with self.assertRaises(ValueError):
            store.connect(legacy, init=True)
        check = sqlite3.connect(legacy)
        try:
            self.assertEqual(check.execute("SELECT count(*) FROM offers").fetchone()[0], 1)
        finally:
            check.close()

    def test_snapshot_identity_is_the_capture_not_the_clock(self):
        self._snapshot("cap-1", "2026-12-01T09:00:00Z")
        with self.assertRaises(sqlite3.IntegrityError):
            self._snapshot("cap-1", "2026-12-01T09:00:05Z")   # replay of one capture
        self._snapshot("cap-2", "2026-12-01T12:00:00Z")       # later capture, same totals

    def test_v3_snapshot_table_upgrades_to_v4(self):
        legacy = Path(self.tmp.name) / "v3.sqlite3"
        raw = sqlite3.connect(legacy)
        raw.execute("CREATE TABLE aff_snapshots (id INTEGER PRIMARY KEY, account_id TEXT NOT NULL,"
                    " partnership_id TEXT NOT NULL, observed_at TEXT NOT NULL, source TEXT NOT NULL,"
                    " source_cutoff TEXT NOT NULL, observation_state TEXT NOT NULL, checksum TEXT NOT NULL)")
        raw.execute("PRAGMA user_version=3")
        raw.commit()
        raw.close()
        upgraded = store.connect(legacy, init=True)
        try:
            columns = {row[1] for row in upgraded.execute("PRAGMA table_info(aff_snapshots)")}
            self.assertIn("capture_id", columns)
            self.assertEqual(upgraded.execute("PRAGMA user_version").fetchone()[0],
                             store.SCHEMA_VERSION)
        finally:
            upgraded.close()

    def _snapshot(self, capture_id, observed):
        self.db.execute("INSERT INTO aff_snapshots(account_id,partnership_id,capture_id,observed_at,"
                        "source,observation_state,checksum)"
                        " VALUES('a','p',?,?,'collabs','complete','sum')", (capture_id, observed))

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
