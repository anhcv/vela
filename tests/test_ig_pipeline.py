from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ig.pipeline as pipeline
import ig.state as state


class PipelineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.addCleanup(patch.stopall)
        patch.object(state, "IDENTITY_DB", self.root / "identity.sqlite3").start()
        patch.object(state, "TOKEN_STORE", self.root / "tokens.json").start()
        patch.object(pipeline, "INCIDENTS_DIR", self.root / "incidents").start()
        patch.object(pipeline, "EVIDENCE_ROOT", self.root / "evidence").start()
        patch.object(pipeline, "LOGS_DIR", self.root / "logs").start()
        with closing(sqlite3.connect(self.root / "identity.sqlite3")) as db:
            db.execute("CREATE TABLE identity (id INTEGER PRIMARY KEY, alias TEXT, profile_id TEXT)")
            db.execute("INSERT INTO identity VALUES (1, 'a@example.invalid', 'profile-1')")
            db.commit()

    def make_run(self, **fields):
        with closing(state.connect_db()) as db:
            state.ensure_run(db, 1)
            if fields:
                state.update_run(db, 1, **fields)

    def test_batch_runs_every_step_and_reports_success(self):
        self.make_run()
        calls = []

        def fake_buy(db, identity_id, config, limit=None):
            calls.append("buy")
            return {"token": "t", "handle": "creator"}

        def fake_import(db, identity_id, account):
            calls.append("import")
            state.update_run(db, identity_id, stage="ig_logged_in", handle="creator")
            return "creator"

        def fake_connect(db, identity_id, account):
            calls.append("connect")
            state.update_run(db, identity_id, stage="waitlist_ineligible", handle="creator")
            return "creator"

        with (
            patch.object(pipeline, "buy_identity", fake_buy),
            patch.object(pipeline, "import_identity", fake_import),
            patch.object(pipeline, "connect_identity", fake_connect),
        ):
            summary = pipeline.run_batch([1], quiet=True)

        self.assertEqual(calls, ["buy", "import", "connect"])
        self.assertEqual(summary["ok"], 1)
        self.assertEqual(summary["results"]["1"], "waitlist_ineligible")
        self.assertFalse((self.root / "incidents" / "0001.json").exists())
        self.assertTrue((self.root / "logs").is_dir())

    def test_blocked_connect_preserves_the_stage_for_resume(self):
        self.make_run(stage="ig_logged_in", handle="creator")

        def fake_connect(db, identity_id, account):
            raise state.Blocked("not_connected", "Collabs did not show the handle.")

        with (
            patch.object(pipeline, "load_store", lambda: {"accounts": {"1": {"token": "t", "handle": "creator"}}}),
            patch.object(pipeline, "connect_identity", fake_connect),
        ):
            summary = pipeline.run_batch([1], quiet=True)

        self.assertEqual(summary["results"]["1"], "blocked:not_connected")
        incident = json.loads((self.root / "incidents" / "0001.json").read_text(encoding="utf-8"))
        self.assertEqual(incident["reason"], "not_connected")
        self.assertEqual(incident["step"], "connect")
        self.assertEqual(incident["handle"], "creator")
        with closing(state.connect_db()) as db:
            # A connect failure must resume at connect, not rank zero and
            # re-import the token.
            self.assertEqual(state.ensure_run(db, 1)["stage"], "ig_logged_in")

    def test_token_rejection_buys_one_replacement_then_succeeds(self):
        self.make_run()
        calls = {"buy": 0, "import": 0}
        account = {"token": "t1", "handle": "creator"}

        def fake_buy(db, identity_id, config, limit=None):
            calls["buy"] += 1
            state.update_run(db, identity_id, stage="token_purchased", purchase_attempts=calls["buy"])
            return {"token": f"t{calls['buy']}", "handle": "creator"}

        def fake_import(db, identity_id, current):
            calls["import"] += 1
            if calls["import"] <= 2:
                raise state.Blocked("token_invalid", "Instagram rejected the cookie session.")
            state.update_run(db, identity_id, stage="ig_logged_in", handle="creator")
            return "creator"

        def fake_connect(db, identity_id, current):
            state.update_run(db, identity_id, stage="waitlist_ineligible", handle="creator")
            return "creator"

        with (
            patch.object(pipeline, "buy_identity", fake_buy),
            patch.object(pipeline, "import_identity", fake_import),
            patch.object(pipeline, "connect_identity", fake_connect),
        ):
            summary = pipeline.run_batch([1], quiet=True)

        self.assertEqual(summary["results"]["1"], "waitlist_ineligible")
        self.assertEqual(calls["buy"], 2)
        self.assertEqual(calls["import"], 3)  # one retry with the same token, then the replacement

    def test_dry_run_never_calls_a_step(self):
        self.make_run()
        with (
            patch.object(pipeline, "buy_identity") as buy,
            patch.object(pipeline, "import_identity") as import_step,
            patch.object(pipeline, "connect_identity") as connect,
        ):
            summary = pipeline.run_batch([1], dry_run=True, quiet=True)
        self.assertEqual(summary["results"]["1"], "dry_run:buy")
        buy.assert_not_called()
        import_step.assert_not_called()
        connect.assert_not_called()

    def test_completed_identity_is_skipped_without_network(self):
        self.make_run(stage="waitlist_ineligible", handle="creator")
        with (
            patch.object(pipeline, "buy_identity") as buy,
            patch.object(pipeline, "import_identity") as import_step,
        ):
            summary = pipeline.run_batch([1], quiet=True)
        self.assertEqual(summary["results"]["1"], "waitlist_ineligible")
        buy.assert_not_called()
        import_step.assert_not_called()

    def test_transient_timeout_is_retried_once(self):
        calls = []

        def fake_run(identity_id, **kwargs):
            calls.append(identity_id)
            if len(calls) == 1:
                raise state.Blocked("network_timeout", "Instagram did not load.")
            return "waitlist_ineligible"

        with (
            patch.object(pipeline, "run_identity", fake_run),
            patch.object(pipeline.time, "sleep", lambda seconds: None),
        ):
            summary = pipeline.run_batch([1], quiet=True)

        self.assertEqual(calls, [1, 1])
        self.assertEqual(summary["results"]["1"], "waitlist_ineligible")

    def test_non_transient_reason_is_not_retried(self):
        calls = []

        def fake_run(identity_id, **kwargs):
            calls.append(identity_id)
            raise state.Blocked("ui_changed", "Unknown screen.")

        with (
            patch.object(pipeline, "run_identity", fake_run),
            patch.object(pipeline.time, "sleep", lambda seconds: None),
        ):
            summary = pipeline.run_batch([1], quiet=True)

        self.assertEqual(calls, [1])
        self.assertEqual(summary["results"]["1"], "blocked:ui_changed")

    def test_identity_ranges_are_parsed(self):
        self.assertEqual(pipeline.parse_identities("2-5, 4"), [2, 3, 4, 5])


if __name__ == "__main__":
    unittest.main()
