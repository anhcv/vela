import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import ap_keepalive  # noqa: E402
import ap_run  # noqa: E402
from ap import session  # noqa: E402


class ProbeTests(unittest.TestCase):
    """A probe must answer over HTTP and never open a profile."""

    def _record(self):
        return {"cookies": [{"name": "signed_user_id", "expires": 9e12}],
                "user_agent": "ua", "profile_id": "profile-15", "saved_at": 1}

    def _user(self, **extra):
        payload = {"submitted": 10, "limit": 10, "email": "person@example.com",
                   "creator_id": "gid://shopify/Creator/1"}
        payload.update(extra)
        return payload

    def _mapping(self, **extra):
        mapping = {"alias": "person@example.com", "collabs_creator_id": ""}
        mapping.update(extra)
        return mapping

    def test_missing_cache_is_no_session(self):
        with patch.object(session, "cached", return_value=None):
            result = session.probe(15, "profile-15")
        self.assertEqual(result["state"], "no_session")

    def test_valid_cookie_is_alive_and_slides_the_cache(self):
        with patch.object(session, "cached", return_value=self._record()), \
                patch.object(session, "profile_proxy", return_value=(None, "")), \
                patch.object(session, "remember") as remember, \
                patch.object(session, "_creator_mapping", return_value=self._mapping()), \
                patch("ap.api.CollabsClient") as client:
            client.return_value.user_data.return_value = self._user()
            result = session.probe(15, "profile-15")
        self.assertEqual(result["state"], "alive")
        remember.assert_called_once()

    def test_remember_is_skipped_when_asked(self):
        with patch.object(session, "cached", return_value=self._record()), \
                patch.object(session, "profile_proxy", return_value=(None, "")), \
                patch.object(session, "remember") as remember, \
                patch.object(session, "_creator_mapping", return_value=self._mapping()), \
                patch("ap.api.CollabsClient") as client:
            client.return_value.user_data.return_value = self._user()
            result = session.probe(15, "profile-15", remember_ok=False)
        self.assertEqual(result["state"], "alive")
        remember.assert_not_called()

    def test_auth_error_is_dead(self):
        from ap.api import AuthError

        with patch.object(session, "cached", return_value=self._record()), \
                patch.object(session, "profile_proxy", return_value=(None, "")), \
                patch("ap.api.CollabsClient") as client:
            client.return_value.user_data.side_effect = AuthError("gone")
            result = session.probe(15, "profile-15")
        self.assertEqual(result["state"], "dead")
        self.assertEqual(result["reason"], "auth_expired")

    def test_transport_failure_is_unknown_not_dead(self):
        from ap.api import Transient

        with patch.object(session, "cached", return_value=self._record()), \
                patch.object(session, "profile_proxy", return_value=(None, "")), \
                patch("ap.api.CollabsClient") as client:
            client.return_value.user_data.side_effect = Transient("reset")
            result = session.probe(15, "profile-15", attempts=1)
        self.assertEqual(result["state"], "unknown")

    def test_transport_failure_is_retried_before_reporting_unknown(self):
        from ap.api import Transient

        with patch.object(session, "cached", return_value=self._record()), \
                patch.object(session, "profile_proxy", return_value=(None, "")), \
                patch.object(session, "remember"), \
                patch.object(session.time, "sleep"), \
                patch.object(session, "_creator_mapping", return_value=self._mapping()), \
                patch("ap.api.CollabsClient") as client:
            client.return_value.user_data.side_effect = [Transient("reset"), self._user()]
            result = session.probe(15, "profile-15", attempts=2)
        self.assertEqual(result["state"], "alive")
        self.assertEqual(client.return_value.user_data.call_count, 2)

    def test_auth_error_is_never_retried(self):
        from ap.api import AuthError

        with patch.object(session, "cached", return_value=self._record()), \
                patch.object(session, "profile_proxy", return_value=(None, "")), \
                patch("ap.api.CollabsClient") as client:
            client.return_value.user_data.side_effect = AuthError("gone")
            result = session.probe(15, "profile-15", attempts=3)
        self.assertEqual(result["state"], "dead")
        self.assertEqual(client.return_value.user_data.call_count, 1)

    def test_unexpected_error_never_raises(self):
        with patch.object(session, "cached", return_value=self._record()), \
                patch.object(session, "profile_proxy", side_effect=RuntimeError("boom")):
            result = session.probe(15, "profile-15")
        self.assertEqual(result["state"], "unknown")
        self.assertEqual(result["reason"], "unexpected")


class RefreshBudgetTests(unittest.TestCase):
    def test_budget_deferrs_instead_of_opening_more_profiles(self):
        budget = ap_keepalive.RefreshBudget(1)
        self.assertTrue(budget.take())
        self.assertFalse(budget.take())
        self.assertEqual(budget.used, 1)

    def test_zero_budget_means_unlimited(self):
        budget = ap_keepalive.RefreshBudget(0)
        self.assertTrue(all(budget.take() for _ in range(5)))

    def test_spent_budget_reports_deferred(self):
        from ap.api import AuthError

        row = {"identity_id": 15, "handle": "vathud6740", "profile_id": "profile-15"}
        args = SimpleNamespace(refresh=True, refresh_missing=True, audit=False)
        budget = ap_keepalive.RefreshBudget(1)
        self.assertTrue(budget.take())  # the only refresh this sweep may spend
        with patch.object(session, "cached", return_value={"cookies": []}), \
                patch.object(ap_keepalive.state, "identity",
                             return_value={"id": 15, "profile_id": "profile-15"}), \
                patch.object(session, "profile_proxy", return_value=(None, "")), \
                patch.object(session, "refresh") as refresh, \
                patch("ap.api.CollabsClient") as client:
            client.return_value.user_data.side_effect = AuthError("gone")
            result = ap_keepalive.ping_one(row, args, budget)
        refresh.assert_not_called()
        self.assertEqual(result["state"], "deferred")


class AuditTests(unittest.TestCase):
    def test_audit_probes_without_a_browser_and_reports_ok(self):
        row = {"identity_id": 15, "handle": "vathud6740", "profile_id": "profile-15"}
        args = SimpleNamespace(audit=True)
        with patch.object(session, "probe", return_value={"identity_id": 15,
                                                          "state": "alive"}) as probe:
            result = ap_keepalive.ping_one(row, args)
        probe.assert_called_once()
        self.assertEqual(result["state"], "alive")


class AuthBreakerTests(unittest.TestCase):
    def test_trips_after_three_consecutive_auth_failures(self):
        breaker = ap_run.AuthBreaker(3)
        breaker.record("auth_expired")
        breaker.record("auth_expired")
        self.assertFalse(breaker.tripped)
        breaker.record("auth_expired")
        self.assertTrue(breaker.tripped)

    def test_success_resets_the_run(self):
        breaker = ap_run.AuthBreaker(3)
        breaker.record("auth_expired")
        breaker.record("auth_expired")
        breaker.record(None)
        breaker.record("auth_expired")
        self.assertFalse(breaker.tripped)

    def test_unrelated_failure_breaks_the_chain(self):
        breaker = ap_run.AuthBreaker(2)
        breaker.record("auth_expired")
        breaker.record("quota")
        breaker.record("auth_expired")
        self.assertFalse(breaker.tripped)

    def test_zero_limit_disables_the_breaker(self):
        breaker = ap_run.AuthBreaker(0)
        for _ in range(10):
            breaker.record("auth_expired")
        self.assertFalse(breaker.tripped)

    def test_tripped_breaker_opens_no_browser(self):
        breaker = ap_run.AuthBreaker(1)
        breaker.record("auth_expired")
        with patch.object(ap_run, "state") as fake_state:
            result = ap_run.run_identity(15, None, [], None, breaker=breaker)
        self.assertEqual(result["state"], "stopped:auth_circuit")
        fake_state.open_catalog.assert_not_called()


class GateTests(unittest.TestCase):
    """Admission admits verified identities and holds the rest individually."""

    def _gate(self, identities, probes):
        with patch.object(ap_run.state, "identity",
                          side_effect=lambda i: {"id": i, "profile_id": f"p{i}"}), \
                patch.object(session, "probe", side_effect=lambda i, p="": probes[i]):
            return ap_run.gate_sessions(identities, workers=1)

    def test_a_mixed_batch_admits_only_the_verified(self):
        result = self._gate([1, 2, 3], {
            1: {"identity_id": 1, "state": "alive"},
            2: {"identity_id": 2, "state": "dead", "reason": "auth_expired"},
            3: {"identity_id": 3, "state": "no_session"}})
        self.assertEqual(result["verified"], [1])
        self.assertEqual([item["identity_id"] for item in result["held"]], [2, 3])
        self.assertFalse(result["abort"])

    def test_no_verified_identity_closes_admission(self):
        result = self._gate([1, 2], {
            1: {"identity_id": 1, "state": "no_session"},
            2: {"identity_id": 2, "state": "unknown"}})
        self.assertTrue(result["abort"])
        self.assertEqual(result["abort_reason"], "no_verified_session")

    def test_an_identity_mismatch_closes_the_whole_selection(self):
        result = self._gate([1, 2], {
            1: {"identity_id": 1, "state": "alive"},
            2: {"identity_id": 2, "state": "identity_mismatch"}})
        self.assertTrue(result["abort"])
        self.assertEqual(result["abort_reason"], "identity_integrity")

    def test_missing_identity_row_is_held_not_a_crash(self):
        def boom(_):
            raise KeyError("nope")

        with patch.object(ap_run.state, "identity", side_effect=boom), \
                patch.object(session, "probe") as probe:
            result = ap_run.gate_sessions([7], workers=1)
        probe.assert_not_called()
        self.assertEqual(result["held_count"], 1)
        self.assertTrue(result["abort"])


if __name__ == "__main__":
    unittest.main()
