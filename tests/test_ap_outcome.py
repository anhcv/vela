import sqlite3
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import outcome, session  # noqa: E402
from ap.api import AuthError, CollabsClient, Denied  # noqa: E402
from vela import applystore  # noqa: E402


class FleetExitTests(unittest.TestCase):
    def test_a_confirmed_dead_session_fails_the_sweep(self):
        self.assertEqual(outcome.fleet_exit(["alive"] * 99 + ["dead"]), 2)

    def test_a_denied_session_fails_the_sweep(self):
        self.assertEqual(outcome.fleet_exit(["alive"] * 99 + ["denied"]), 2)

    def test_a_fleet_with_no_usable_observation_fails(self):
        self.assertEqual(outcome.fleet_exit(["no_session"] * 100), 2)
        self.assertEqual(outcome.fleet_exit(["unknown"] * 100), 2)

    def test_transport_noise_alone_does_not_fail(self):
        self.assertEqual(outcome.fleet_exit(["alive"] * 98 + ["unknown"] * 2), 0)
        self.assertEqual(outcome.fleet_exit(["alive", "no_session"]), 0)

    def test_many_transport_failures_do_fail(self):
        self.assertEqual(outcome.fleet_exit(["alive"] * 60 + ["unknown"] * 40), 2)

    def test_an_empty_selection_is_not_an_error(self):
        self.assertEqual(outcome.fleet_exit([]), 0)

    def test_ok_is_an_alias_for_alive(self):
        self.assertTrue(outcome.verified("ok"))
        self.assertEqual(outcome.reason("ok"), "")


class DeniedTests(unittest.TestCase):
    def _client(self, status):
        client = CollabsClient(cookies=[], user_agent="ua")
        response = SimpleNamespace(status_code=status, headers={}, text="", json=lambda: {})
        client.session = SimpleNamespace(head=lambda *a, **k: response,
                                         post=lambda *a, **k: response)
        return client

    def test_ping_401_is_an_expired_session(self):
        with self.assertRaises(AuthError):
            self._client(401)._ping()

    def test_ping_403_is_a_denial_not_an_expiry(self):
        with self.assertRaises(Denied):
            self._client(403)._ping()

    def test_probe_reports_denied_separately(self):
        record = {"cookies": [{"name": "signed_user_id"}], "user_agent": "ua",
                  "profile_id": "p", "saved_at": 1}
        with patch.object(session, "cached", return_value=record), \
                patch.object(session, "profile_proxy", return_value=(None, "")), \
                patch("ap.api.CollabsClient") as client:
            client.return_value.user_data.side_effect = Denied("no")
            result = session.probe(15, "p", attempts=1)
        self.assertEqual(result["state"], "denied")
        self.assertEqual(result["reason"], "denied")

    def test_a_denial_is_never_retried(self):
        record = {"cookies": [{"name": "signed_user_id"}], "user_agent": "ua",
                  "profile_id": "p", "saved_at": 1}
        with patch.object(session, "cached", return_value=record), \
                patch.object(session, "profile_proxy", return_value=(None, "")), \
                patch("ap.api.CollabsClient") as client:
            client.return_value.user_data.side_effect = Denied("no")
            session.probe(15, "p", attempts=3)
        self.assertEqual(client.return_value.user_data.call_count, 1)


class AuditObservationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE session_keepalive (
            identity_id INTEGER PRIMARY KEY, last_ok_at TEXT, last_checked_at TEXT,
            next_due_at TEXT, last_error TEXT NOT NULL DEFAULT '',
            refreshes INTEGER NOT NULL DEFAULT 0)""")

    def test_a_scheduled_ping_advances_the_due_date(self):
        applystore.save_keepalive(self.db, 1, True, "", 21600)
        row = self.db.execute("SELECT next_due_at FROM session_keepalive").fetchone()
        self.assertTrue(row["next_due_at"])

    def test_an_audit_does_not_postpone_maintenance(self):
        applystore.save_keepalive(self.db, 1, True, "", 21600)
        before = self.db.execute("SELECT next_due_at FROM session_keepalive").fetchone()[0]
        applystore.save_keepalive(self.db, 1, False, "dead", 21600, advance_due=False)
        row = self.db.execute("SELECT next_due_at, last_error FROM session_keepalive").fetchone()
        self.assertEqual(row["next_due_at"], before)
        self.assertEqual(row["last_error"], "dead")

    def test_an_audit_on_a_new_identity_leaves_it_due(self):
        applystore.save_keepalive(self.db, 2, False, "dead", 21600, advance_due=False)
        row = self.db.execute(
            "SELECT next_due_at FROM session_keepalive WHERE identity_id=2").fetchone()
        self.assertIsNone(row["next_due_at"])


if __name__ == "__main__":
    unittest.main()
