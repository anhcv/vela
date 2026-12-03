import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import chain_run  # noqa: E402
from ap import outcome, runner, session  # noqa: E402
from ap.state import ApError  # noqa: E402
from vela import applystore  # noqa: E402


class VerifyIdentityTests(unittest.TestCase):
    def check(self, user, mapping):
        return session.verify_identity(user, mapping)

    def test_a_stored_creator_id_must_match_exactly(self):
        state, _ = self.check(
            {"creator_id": "gid://shopify/Creator/1", "email": "person@example.com"},
            {"alias": "person@example.com", "collabs_creator_id": "gid://shopify/Creator/1"})
        self.assertEqual(state, outcome.ALIVE)

    def test_a_different_creator_id_is_a_mismatch(self):
        state, detail = self.check(
            {"creator_id": "gid://shopify/Creator/2", "email": "person@example.com"},
            {"alias": "person@example.com", "collabs_creator_id": "gid://shopify/Creator/1"})
        self.assertEqual(state, outcome.MISMATCH)
        self.assertTrue(detail)

    def test_the_first_run_learns_the_mapping_from_the_email(self):
        state, _ = self.check(
            {"creator_id": "gid://shopify/Creator/1", "email": "Person@Example.com"},
            {"alias": "person@example.com", "collabs_creator_id": ""})
        self.assertEqual(state, outcome.ALIVE)

    def test_a_different_email_is_a_mismatch(self):
        state, _ = self.check(
            {"creator_id": "gid://shopify/Creator/9", "email": "other@example.com"},
            {"alias": "person@example.com", "collabs_creator_id": ""})
        self.assertEqual(state, outcome.MISMATCH)

    def test_an_empty_subject_is_unverified(self):
        state, _ = self.check({}, {"alias": "person@example.com"})
        self.assertEqual(state, outcome.UNVERIFIED)
        self.assertEqual(outcome.reason(state), "identity_missing")

    def test_no_local_alias_cannot_be_verified(self):
        state, _ = self.check({"creator_id": "gid://shopify/Creator/1", "email": "a@b.c"}, {})
        self.assertEqual(state, outcome.UNVERIFIED)

    def test_an_unverified_identity_is_fatal_but_not_terminal(self):
        self.assertTrue(outcome.fatal(outcome.UNVERIFIED))
        self.assertFalse(outcome.terminal(outcome.UNVERIFIED))


class ProbeIdentityTests(unittest.TestCase):
    def _record(self):
        return {"cookies": [{"name": "signed_user_id", "expires": 9e12}],
                "user_agent": "ua", "profile_id": "p", "saved_at": 1}

    def test_a_mismatched_session_is_never_cached(self):
        user = {"email": "other@example.com", "creator_id": "gid://shopify/Creator/2",
                "submitted": 0, "limit": 10}
        with patch.object(session, "cached", return_value=self._record()), \
                patch.object(session, "profile_proxy", return_value=(None, "")), \
                patch.object(session, "_creator_mapping",
                             return_value={"alias": "person@example.com",
                                           "collabs_creator_id": ""}), \
                patch.object(session, "remember") as remember, \
                patch("ap.api.CollabsClient") as client:
            client.return_value.user_data.return_value = user
            result = session.probe(15, "p", attempts=1)
        self.assertEqual(result["state"], outcome.MISMATCH)
        remember.assert_not_called()


class SyncBoundaryTests(unittest.TestCase):
    def test_sync_refuses_a_session_for_another_account(self):
        class Client:
            def user_data(self):
                return {"email": "other@example.com", "creator_id": "gid://shopify/Creator/2",
                        "submitted": 0, "limit": 10}

        creator = {"alias": "person@example.com", "collabs_creator_id": ""}
        with self.assertRaises(ApError) as caught:
            runner.sync_account(object(), Client(), {"id": 1}, creator)
        self.assertEqual(caught.exception.reason, "identity_mismatch")

    def test_a_verified_first_sync_records_the_creator_id(self):
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE creators (identity_id INTEGER, "
                   "alias TEXT NOT NULL DEFAULT '', collabs_creator_id TEXT NOT NULL DEFAULT '')")
        db.execute("INSERT INTO creators(identity_id,alias) VALUES(1,'person@example.com')")
        self.assertTrue(applystore.set_collabs_creator_id(db, 1, "gid://shopify/Creator/1"))
        self.assertEqual(applystore.collabs_creator_id(db, 1), "gid://shopify/Creator/1")
        # A second, different value must not overwrite the learned mapping.
        self.assertFalse(applystore.set_collabs_creator_id(db, 1, "gid://shopify/Creator/9"))
        self.assertEqual(applystore.collabs_creator_id(db, 1), "gid://shopify/Creator/1")


class ChainOrderTests(unittest.TestCase):
    def _args(self, commit):
        return type("Args", (), {"commit": commit, "identities": "1-2", "workers": 2,
                                 "apply_limit": 10})()

    def test_plan_mode_does_not_mint_a_session(self):
        calls = []

        def fake_tool(cmd):
            calls.append([str(item) for item in cmd])
            return {"exit": 0, "stdout": "{}", "stderr": "", "seconds": 0.1,
                    "cmd": " ".join(map(str, cmd))}

        with patch.object(chain_run, "run_tool", side_effect=fake_tool), \
                patch.object(chain_run, "apply_eligible", return_value=[1, 2]), \
                patch.object(chain_run, "mint_plan") as mint:
            chain_run.run_apply(self._args(commit=False))
        mint.assert_not_called()
        flattened = " ".join(" ".join(call) for call in calls)
        self.assertNotIn("ap_session.py", flattened)

    def test_a_failed_profile_step_does_not_start_apply(self):
        calls = []

        def fake_tool(cmd):
            calls.append([str(item) for item in cmd])
            if any("ap_profile.py" in str(item) for item in cmd):
                return {"exit": 2, "stdout": "{}", "stderr": "", "seconds": 0.1,
                        "cmd": "ap_profile"}
            return {"exit": 0, "stdout": "{}", "stderr": "", "seconds": 0.1,
                    "cmd": " ".join(map(str, cmd))}

        with patch.object(chain_run, "run_tool", side_effect=fake_tool), \
                patch.object(chain_run, "apply_eligible", return_value=[1, 2]), \
                patch.object(chain_run, "mint_plan", return_value=[]), \
                patch.object(chain_run.ap_config, "SESSION_STORE",
                             ROOT / ".local" / "does-not-exist.json"):
            result = chain_run.run_apply(self._args(commit=True))
        self.assertEqual(result["exit"], 2)
        self.assertEqual(result["error"], "profile_step_failed")
        self.assertFalse(any("ap_run.py" in " ".join(call) for call in calls))


if __name__ == "__main__":
    unittest.main()
