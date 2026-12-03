import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import ap_keepalive  # noqa: E402
from ap import session  # noqa: E402
from ap.state import ApError  # noqa: E402


class RefreshTests(unittest.TestCase):
    def test_browser_closed_is_retried_once(self):
        calls = []

        def fake_browser(profile_id, alias, force_login=False):
            calls.append(profile_id)
            if len(calls) == 1:
                raise ApError("browser_closed", "closed")
            return {"cookies": [{"name": "signed_user_id"}], "saved_at": 1,
                    "profile_id": "profile-15"}

        with patch.object(session, "_browser_cookies", side_effect=fake_browser), \
                patch.object(session, "_reset_browser"), \
                patch.object(session, "_alias_for", return_value=""), \
                patch.object(session, "_load_cache", return_value={}), \
                patch.object(session, "_save_cache"):
            record = session.refresh(15, "profile-15")
        self.assertEqual(len(calls), 2)
        self.assertEqual(record["profile_id"], "profile-15")

    def test_auth_expired_is_not_retried(self):
        with patch.object(session, "_browser_cookies",
                          side_effect=ApError("auth_expired", "dead")), \
                patch.object(session, "_reset_browser"), \
                patch.object(session, "_alias_for", return_value=""):
            with self.assertRaises(ApError) as caught:
                session.refresh(15, "profile-15")
        self.assertEqual(caught.exception.reason, "auth_expired")


class KeepaliveTests(unittest.TestCase):
    def test_unexpected_refresh_error_does_not_crash_the_sweep(self):
        row = {"identity_id": 15, "handle": "vathud6740"}
        args = SimpleNamespace(refresh=True, refresh_missing=True)
        with patch.object(session, "cached", return_value=None), \
                patch.object(session, "refresh", side_effect=RuntimeError("boom")):
            result = ap_keepalive.ping_one(row, args)
        self.assertEqual(result["state"], "unknown")
        self.assertEqual(result["reason"], "unexpected")


if __name__ == "__main__":
    unittest.main()
