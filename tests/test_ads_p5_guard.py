import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ads_p2_support import add_offer, ads_db  # noqa: E402

from vela.ads import api, guard, launch  # noqa: E402
from scripts import ads_guard, ads_launch  # noqa: E402

CUSTOMER = "2600015713"
CAMPAIGN = "24579313626"
ENVELOPE = {"daily_cap_native": 1_000_000, "total_cap_vnd": 20_000_000}


class FakeLaunchClient:
    def __init__(self, status="PAUSED", spend_micros=0, search_error=None,
                 spend_error=None, mutate_error=None):
        self.status = status
        self.spend_micros = spend_micros
        self.search_error = search_error
        self.spend_error = spend_error
        self.mutate_error = mutate_error
        self.calls = []
        self.last_request_id = "req-12345678901234567890"

    def search(self, customer_id, query, *, login_customer_id=None, max_pages=50):
        self.calls.append({"kind": "search", "query": query})
        if self.search_error is not None:
            raise self.search_error
        if "segments.date" in query:
            if self.spend_error is not None:
                raise self.spend_error
            return [{"campaign": {"id": CAMPAIGN},
                     "metrics": {"costMicros": str(self.spend_micros)}}]
        if "campaign.status" in query:
            return [{"campaign": {"id": CAMPAIGN, "status": self.status}}]
        if "campaign_budget.amount_micros" in query:
            return [{"campaign": {"id": CAMPAIGN},
                     "campaignBudget": {"amountMicros": "50000000000"}}]
        if "ad_group.cpc_bid_micros" in query:
            return [{"adGroup": {"id": "1", "cpcBidMicros": "2500000000"}}]
        return []

    def mutate(self, customer_id, operations, *, login_customer_id=None,
               validate_only=False, partial_failure=False):
        self.calls.append({"kind": "mutate", "validate": validate_only,
                           "operations": operations})
        if validate_only:
            return {}
        if self.mutate_error is not None:
            raise self.mutate_error
        for operation in operations:
            update = (operation.get("campaignOperation") or {}).get("update")
            if isinstance(update, dict) and update.get("status"):
                self.status = update["status"]
        return {"mutateOperationResponses": [{} for _ in operations]}


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = str(Path(self.tmp.name) / "guard.json")
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)
        add_offer(self.conn)

    def check(self, client, commit=True, now=None):
        return guard.check(self.conn, client, CUSTOMER, CAMPAIGN,
                           now=now, commit=commit, state_path=self.state,
                           envelope=ENVELOPE)

    def test_overspend_pauses_and_verifies(self):
        client = FakeLaunchClient(spend_micros=810_000_000_000)
        result = self.check(client)
        self.assertEqual(result["reason"], "pause_threshold")
        self.assertEqual(result["action"], "paused")
        self.assertTrue(result["verified"])
        self.assertEqual(client.status, "PAUSED")
        event = self.conn.execute("SELECT * FROM guard_events").fetchone()
        self.assertEqual(event["verified"], 1)
        self.assertEqual(event["reason"], "pause_threshold")

    def test_spend_below_threshold_does_not_pause(self):
        client = FakeLaunchClient(spend_micros=100_000_000_000)
        result = self.check(client)
        self.assertEqual(result["action"], "none")
        self.assertEqual(result["reason"], "ok")
        self.assertFalse(any(call["kind"] == "mutate" for call in client.calls))

    def test_kill_switch_survives_a_restart(self):
        guard.kill(self.state)
        self.assertTrue(guard.load_state(self.state)["killed"])
        client = FakeLaunchClient(spend_micros=0)
        result = self.check(client)
        self.assertEqual(result["reason"], "kill_switch")
        self.assertEqual(result["action"], "paused")
        self.assertTrue(guard.load_state(self.state)["killed"])
        guard.arm(self.state)
        self.assertFalse(guard.load_state(self.state)["killed"])

    def test_stale_spend_pauses_with_buffer(self):
        state = guard.load_state(self.state)
        state.update({"account_date": launch.account_today().isoformat(),
                      "last_spend_vnd": 750_000,
                      "last_spend_at": (datetime.now(timezone.utc)
                                        - timedelta(minutes=30)).isoformat()})
        guard.save_state(state, self.state)
        client = FakeLaunchClient(spend_error=api.Transient("stale"))
        result = self.check(client)
        self.assertTrue(result["stale"])
        self.assertEqual(result["reason"], "stale_spend")
        self.assertEqual(result["action"], "paused")

    def test_lost_pause_response_blocks_following_checks(self):
        client = FakeLaunchClient(
            spend_micros=900_000_000_000,
            mutate_error=api.Transient("timeout", unknown_outcome=True,
                                       request_id="req-12345678901234567890"))
        result = self.check(client)
        self.assertEqual(result["action"], "pause_unverified")
        self.assertTrue(result["blocks_enable"])
        self.assertTrue(guard.load_state(self.state)["pause_unverified"])
        second = self.check(FakeLaunchClient(spend_micros=900_000_000_000))
        self.assertEqual(second["action"], "blocked")
        self.assertEqual(second["reason"], "pause_unverified")

    def test_account_midnight_resets_the_daily_baseline(self):
        state = guard.load_state(self.state)
        state.update({"account_date": "2026-01-01", "last_spend_vnd": 900_000,
                      "last_spend_at": "2026-01-01T23:00:00+00:00"})
        guard.save_state(state, self.state)
        client = FakeLaunchClient(spend_micros=0)
        now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
        result = self.check(client, now=now)
        self.assertEqual(result["account_date"], "2026-12-02")
        self.assertEqual(result["spend_vnd"], 0)
        self.assertEqual(result["action"], "none")

    def test_restore_disarms_the_guard(self):
        guard.disarm(self.state)
        client = FakeLaunchClient(spend_micros=999_000_000_000)
        result = self.check(client)
        self.assertTrue(result["disarmed"])
        self.assertEqual(result["action"], "none")
        self.assertFalse(any(call["kind"] == "mutate" for call in client.calls))

    def test_verify_clears_a_paused_block(self):
        self.conn.execute(
            "INSERT INTO guard_events(at, kind, action, verified, reason)"
            " VALUES('now','pause','pause_unverified',0,'test')")
        state = guard.load_state(self.state)
        state["pause_unverified"] = True
        guard.save_state(state, self.state)
        result = guard.verify_pause(self.conn, FakeLaunchClient(status="PAUSED"),
                                    CUSTOMER, CAMPAIGN, state_path=self.state)
        self.assertTrue(result["cleared"])
        self.assertFalse(guard.load_state(self.state)["pause_unverified"])


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)
        add_offer(self.conn)
        self.today = launch.account_today()
        self.end = self.today + timedelta(days=6)
        self.prepared = launch.prepare(
            self.conn, "10553191", self.today.isoformat(), self.end.isoformat(),
            customer_id=CUSTOMER)

    def test_prepare_creates_approval_and_envelope(self):
        approval = self.conn.execute("SELECT * FROM launch_approvals").fetchone()
        envelope = self.conn.execute("SELECT * FROM envelopes").fetchone()
        self.assertEqual(approval["daily_cap_native"], 1_000_000)
        self.assertEqual(approval["bid_cap_native"], 500)
        self.assertEqual(approval["bid_cap_brand"], launch.BID_CAP_BRAND_VND)
        self.assertEqual(approval["total_cap_vnd"], 20_000_000)
        self.assertEqual(envelope["total_cap_vnd"], 20_000_000)

    def test_prepare_rejects_caps_outside_the_envelope(self):
        for kwargs in ({"daily_cap_vnd": 1_000_001}, {"bid_cap_vnd": 501},
                       {"total_cap_vnd": 20_000_001},
                       {"bid_cap_brand_vnd": launch.BID_CAP_BRAND_VND + 1}):
            with self.assertRaises(launch.LaunchError):
                launch.prepare(self.conn, "10553191", self.today.isoformat(),
                               self.end.isoformat(), customer_id=CUSTOMER, **kwargs)
        with self.assertRaises(launch.LaunchError):
            launch.prepare(self.conn, "10553191", self.today.isoformat(),
                           (self.today + timedelta(days=5)).isoformat(),
                           customer_id=CUSTOMER)

    def test_enable_requires_commit_and_live_flags(self):
        client = FakeLaunchClient()
        with self.assertRaises(launch.LaunchError) as caught:
            launch.enable(client, self.conn, CAMPAIGN, self.prepared["approval_id"],
                          self.prepared["envelope_id"], customer_id=CUSTOMER,
                          guard_state={}, commit=False, allow_live=False)
        self.assertEqual(caught.exception.code, "commit_required")

    def test_enable_sets_the_seven_day_tranche_and_reads_back(self):
        client = FakeLaunchClient()
        result = launch.enable(
            client, self.conn, CAMPAIGN, self.prepared["approval_id"],
            self.prepared["envelope_id"], customer_id=CUSTOMER, guard_state={},
            commit=True, allow_live=True)
        self.assertEqual(result["status"], "ENABLED")
        self.assertEqual(result["start_date"], self.today.isoformat() + " 00:00:00")
        self.assertEqual(result["end_date"], self.end.isoformat() + " 23:59:59")
        self.assertEqual(client.status, "ENABLED")
        self.assertEqual(sum(1 for call in client.calls
                             if call["kind"] == "mutate"), 2)
        state = self.conn.execute(
            "SELECT budget_micros, bid_micros FROM campaign_state"
            " WHERE campaign_id=?", (CAMPAIGN,)).fetchone()
        self.assertEqual(state["budget_micros"], 50_000_000_000)
        self.assertEqual(state["bid_micros"], 2_500_000_000)

    def test_stale_approval_blocks_enable(self):
        yesterday = (self.today - timedelta(days=1)).isoformat()
        old = launch.prepare(self.conn, "10553191", yesterday,
                             (self.today + timedelta(days=5)).isoformat(),
                             customer_id=CUSTOMER)
        client = FakeLaunchClient()
        with self.assertRaises(launch.LaunchError) as caught:
            launch.enable(client, self.conn, CAMPAIGN, old["approval_id"],
                          old["envelope_id"], customer_id=CUSTOMER, guard_state={},
                          commit=True, allow_live=True)
        self.assertEqual(caught.exception.code, "approval_stale")

    def test_pause_reads_back_and_records_verification(self):
        client = FakeLaunchClient(status="ENABLED")
        self.conn.execute(
            "INSERT INTO campaign_state(customer_id, campaign_id, status, checked_at)"
            " VALUES(?,?,'ENABLED','2026-12-03T00:00:00Z')", (CUSTOMER, CAMPAIGN))
        result = launch.pause(client, self.conn, CAMPAIGN, customer_id=CUSTOMER,
                              reason="drill")
        self.assertTrue(result["verified"])
        self.assertEqual(client.status, "PAUSED")
        event = self.conn.execute("SELECT * FROM guard_events").fetchone()
        self.assertEqual(event["verified"], 1)
        state = self.conn.execute(
            "SELECT status FROM campaign_state WHERE campaign_id=?", (CAMPAIGN,)).fetchone()
        self.assertEqual(state["status"], "PAUSED")


if __name__ == "__main__":
    unittest.main()

