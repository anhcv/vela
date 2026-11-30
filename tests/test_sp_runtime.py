import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_connections import CheckFailed
from sp import pipeline
from sp.inspect import safe_path
from sp.state import Blocked, parse_identities, read_incident, status, write_incident


SCHEMA = """
CREATE TABLE identity (id INTEGER PRIMARY KEY, alias TEXT, session_id TEXT, profile_id TEXT, state TEXT);
CREATE TABLE signup_run (identity_id INTEGER PRIMARY KEY, alias TEXT, profile_id TEXT, stage TEXT,
                         started_at INTEGER, updated_at INTEGER, message_id TEXT);
CREATE TABLE collabs_run (identity_id INTEGER PRIMARY KEY, alias TEXT, profile_id TEXT,
                          profile_data TEXT, stage TEXT);
"""


class SpRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.execute("INSERT INTO identity VALUES (6, 'a@example.test', 's', 'profile-6', 'profile_ready')")
        self.db.execute(
            "INSERT INTO signup_run (identity_id, alias, profile_id, stage, started_at, updated_at, message_id) "
            "VALUES (6, 'a@example.test', 'profile-6', 'verified', 0, 0, 'msg')"
        )
        self.db.execute("INSERT INTO collabs_run VALUES (6, 'a@example.test', 'profile-6', NULL, 'waiting_social')")

    def test_status_reads_both_checkpoints(self):
        row = status(self.db, 6)
        self.assertEqual(row["shopify"], "verified")
        self.assertEqual(row["collabs"], "waiting_social")
        self.assertTrue(row["profile_ready"])
        self.assertTrue(row["has_message"])

    def test_parse_identities_accepts_ranges_and_lists(self):
        self.assertEqual(parse_identities("6-8,10"), [6, 7, 8, 10])

    def test_plan_prefers_account_retry_then_collabs(self):
        row = {"profile_ready": True, "shopify": "account_click_pending", "collabs": "not_started"}
        self.assertEqual(
            pipeline.plan(row),
            ["reconcile-account", "retry-account", "collabs"],
        )

    def test_plan_skips_completed_shopify(self):
        row = {"profile_ready": True, "shopify": "verified", "collabs": "not_started"}
        self.assertEqual(pipeline.plan(row), ["collabs"])

    def test_safe_path_redacts_verification_token(self):
        self.assertEqual(
            safe_path("/email-verifications/secret-token-value"),
            "/email-verifications/<token>",
        )
        self.assertEqual(safe_path("/accounts/123/personal"), "/accounts/<id>/personal")

    def test_trial_retry_counter_migrates_and_counts(self):
        from shopify_signup import trial_retry_count
        self.db.execute("ALTER TABLE signup_run ADD COLUMN trial_retries INTEGER NOT NULL DEFAULT 0")
        self.db.execute("UPDATE signup_run SET trial_retries = 2 WHERE identity_id = 6")
        run = self.db.execute("SELECT * FROM signup_run WHERE identity_id = 6").fetchone()
        self.assertEqual(trial_retry_count(self.db, run), 2)

    def test_incident_round_trip(self):
        with tempfile.TemporaryDirectory() as folder, patch("sp.state.INCIDENTS_DIR", Path(folder)), \
                patch("sp.state.EVIDENCE_DIR", Path(folder) / "evidence"):
            path = write_incident(6, "retry-account", "account_pending", "still open", {"shopify": "account_click_pending"})
            self.assertTrue(path.exists())
            incident = read_incident(6)
            self.assertEqual(incident["reason"], "account_pending")
            self.assertIn("sp_account.py --retry", incident["next_action"])



class SpRunnerTests(unittest.TestCase):
    def test_completed_identity_returns_done_without_browser(self):
        done = {"identity_id": 6, "profile_ready": True, "shopify": "verified", "collabs": "waiting_social"}
        with patch("sp.pipeline.status", return_value=done), \
                patch("sp.pipeline.steps.prepare_identity") as prepare:
            self.assertEqual(pipeline.run_identity(None, 6, quiet=True), "done")
            prepare.assert_not_called()

    def test_pending_account_raises_after_one_retry(self):
        pending = {"identity_id": 6, "profile_ready": True, "shopify": "account_click_pending", "collabs": "not_started"}
        with patch("sp.pipeline.status", return_value=pending), \
                patch("sp.pipeline.steps.reconcile_account") as reconcile, \
                patch("sp.pipeline.steps.retry_account") as retry:
            with self.assertRaises(Blocked) as caught:
                pipeline.run_identity(None, 6, quiet=True)
        self.assertEqual(caught.exception.reason, "account_pending")
        self.assertEqual(reconcile.call_count, 1)
        self.assertEqual(retry.call_count, 1)

    def test_plan_retries_an_unconfirmed_trial_before_resubmitting_signup(self):
        row = {"profile_ready": True, "shopify": "trial_click_pending", "collabs": "not_started"}
        self.assertEqual(pipeline.plan(row), ["retry-trial", "collabs"])

    def test_unconfirmed_trial_retry_stops_with_its_own_reason(self):
        pending = {"identity_id": 6, "profile_ready": True, "shopify": "trial_click_pending", "collabs": "not_started"}
        with patch("sp.pipeline.status", return_value=pending), \
                patch("sp.pipeline.steps.retry_trial") as retry:
            with self.assertRaises(Blocked) as caught:
                pipeline.run_identity(None, 6, quiet=True)
        self.assertEqual(caught.exception.reason, "trial_unconfirmed")
        self.assertEqual(retry.call_count, 1)

    def test_bot_check_text_is_recognized(self):
        from shopify_signup import is_bot_check_text
        self.assertTrue(is_bot_check_text("Your connection needs to be verified before you can proceed"))
        self.assertTrue(is_bot_check_text("Verifying your connection..."))
        self.assertFalse(is_bot_check_text("Start your free trial"))
        self.assertFalse(is_bot_check_text(""))

    def test_classify_separates_a_connection_check(self):
        self.assertEqual(
            pipeline.classify(CheckFailed("Shopify is still checking the connection. Rerun when the tab is clear.")),
            "bot_check",
        )

    def test_classify_treats_a_collabs_tunnel_drop_as_gpm_unavailable(self):
        self.assertEqual(
            pipeline.classify(CheckFailed(
                "Collabs did not load through the proxy tunnel (ERR_TUNNEL_CONNECTION_FAILED)."
            )),
            "gpm_unavailable",
        )

    def test_classify_keeps_gpm_and_collabs_separate(self):
        self.assertEqual(pipeline.classify(CheckFailed("GPM did not confirm the browser")), "gpm_unavailable")
        self.assertEqual(pipeline.classify(CheckFailed("Collabs social screen not reached")), "collabs_state")


class ReasonCoverageTests(unittest.TestCase):
    """An incident without a machine-readable next action costs an agent a whole session."""

    def test_every_blocked_reason_has_a_next_action(self):
        import re
        from ig.config import NEXT_ACTION as IG_NEXT
        from sp.config import NEXT_ACTION as SP_NEXT

        root = Path(__file__).resolve().parents[1] / "scripts"
        missing = []
        for folder, mapping in (("ig", IG_NEXT), ("sp", SP_NEXT)):
            for path in sorted((root / folder).glob("*.py")):
                text = path.read_text(encoding="utf-8")
                for reason in sorted(set(re.findall(r'Blocked\(\s*"([a-z_]+)"', text))):
                    if reason not in mapping:
                        missing.append(f"{folder}:{reason}")
        self.assertEqual(missing, [])

    def test_incidents_carry_the_next_action(self):
        from ig.config import NEXT_ACTION
        self.assertIn("ig_recover.py", NEXT_ACTION["account_suspended"])
        self.assertIn("needs_human", NEXT_ACTION["login_challenge"])


if __name__ == "__main__":
    unittest.main()