import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ads_p2_support import add_offer, ads_db  # noqa: E402

from vela.ads import actions, decide  # noqa: E402
from scripts import vela_alert, vela_backup  # noqa: E402

CUSTOMER = "2600015713"
CAMPAIGN = "24579313626"


class FakeActionClient:
    def __init__(self, status="ENABLED", bid=400_000_000):
        self.status = status
        self.bid = bid
        self.negatives = []
        self.calls = []

    def search(self, customer_id, query, *, login_customer_id=None, max_pages=50):
        self.calls.append({"kind": "search", "query": query})
        if "ad_group_criterion.cpc_bid_micros" in query:
            return [{"adGroupCriterion": {"cpcBidMicros": str(self.bid)}}]
        if "campaign_criterion.keyword.text" in query:
            return [{"campaignCriterion": {"keyword": {"text": text}}}
                    for text in self.negatives]
        return [{"campaign": {"id": CAMPAIGN, "status": self.status}}]

    def mutate(self, customer_id, operations, *, login_customer_id=None,
               validate_only=False, partial_failure=False):
        self.calls.append({"kind": "mutate", "validate": validate_only})
        if not validate_only:
            for operation in operations:
                update = (operation.get("campaignOperation") or {}).get("update")
                if isinstance(update, dict) and update.get("status"):
                    self.status = update["status"]
                criterion = (operation.get("adGroupCriterionOperation") or {}).get(
                    "update")
                if isinstance(criterion, dict) and criterion.get("cpcBidMicros"):
                    self.bid = int(criterion["cpcBidMicros"])
                create = (operation.get("campaignCriterionOperation") or {}).get(
                    "create")
                if isinstance(create, dict) and create.get("negative"):
                    self.negatives.append(create["keyword"]["text"])
        return {"mutateOperationResponses": [{} for _ in operations]}


class ActionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)

    def create(self, before=None, after=None, key=None):
        return actions.create(self.conn, "pause", CAMPAIGN,
                              before or {"status": "ENABLED"},
                              after or {"status": "PAUSED"},
                              idempotency_key=key)

    def apply(self, action_id, client, **kwargs):
        return actions.apply(
            self.conn, client, action_id, customer_id=CUSTOMER, guard_state={},
            envelope={"daily_cap_native": 1_000_000},
            approval={"state": "active"}, commit=True, allow_live=True, **kwargs)

    def test_repeated_ab_after_ba_is_not_suppressed(self):
        first = self.create()
        back = self.create({"status": "PAUSED"}, {"status": "ENABLED"})
        again = self.create()
        keys = {first["action"]["idempotency_key"],
                back["action"]["idempotency_key"],
                again["action"]["idempotency_key"]}
        self.assertEqual(len(keys), 3)
        self.assertNotEqual(first["action"]["idempotency_key"],
                            again["action"]["idempotency_key"])

    def test_explicit_key_is_idempotent(self):
        first = self.create(key="fixed-key")
        second = self.create(key="fixed-key")
        self.assertTrue(first["created"])
        self.assertFalse(second["created"])
        self.assertEqual(first["action"]["id"], second["action"]["id"])

    def test_apply_requires_commit_and_live(self):
        action = self.create()["action"]
        with self.assertRaises(actions.ActionError) as caught:
            actions.apply(self.conn, FakeActionClient(), action["id"],
                          customer_id=CUSTOMER, guard_state={},
                          envelope={}, approval={"state": "active"},
                          commit=False, allow_live=False)
        self.assertEqual(caught.exception.code, "commit_required")

    def test_apply_rechecks_live_state_before_mutating(self):
        action = self.create()["action"]
        client = FakeActionClient(status="PAUSED")   # before said ENABLED
        with self.assertRaises(actions.ActionError) as caught:
            self.apply(action["id"], client)
        self.assertEqual(caught.exception.code, "state_changed")
        self.assertFalse(any(call["kind"] == "mutate" for call in client.calls))

    def test_apply_rechecks_expiry(self):
        action = self.create()["action"]
        self.conn.execute("UPDATE actions SET expires_at='2020-01-01T00:00:00Z'"
                          " WHERE id=?", (action["id"],))
        with self.assertRaises(actions.ActionError) as caught:
            self.apply(action["id"], FakeActionClient())
        self.assertEqual(caught.exception.code, "action_expired")
        self.assertEqual(self.conn.execute(
            "SELECT status FROM actions WHERE id=?", (action["id"],)).fetchone()[0],
            "expired")

    def test_apply_blocks_when_guard_has_an_unverified_pause(self):
        action = self.create()["action"]
        with self.assertRaises(actions.ActionError) as caught:
            actions.apply(self.conn, FakeActionClient(), action["id"],
                          customer_id=CUSTOMER,
                          guard_state={"pause_unverified": True},
                          envelope={}, approval={"state": "active"},
                          commit=True, allow_live=True)
        self.assertEqual(caught.exception.code, "pause_unverified")

    def test_pause_applies_and_verifies_by_readback(self):
        action = self.create()["action"]
        client = FakeActionClient()
        result = self.apply(action["id"], client)
        self.assertTrue(result["verified"])
        self.assertEqual(client.status, "PAUSED")
        row = self.conn.execute("SELECT status FROM actions WHERE id=?",
                                (action["id"],)).fetchone()
        self.assertEqual(row[0], "verified")

    def test_bid_above_500_is_rejected(self):
        criterion = "customers/2600015713/adGroupCriteria/1~2"
        action = actions.create(
            self.conn, "bid", CAMPAIGN,
            {"status": "ENABLED", "criterion_resource": criterion,
             "criterion_bid_micros": 400_000_000},
            {"criterion_resource": criterion, "bid_micros": 500_000_001})
        client = FakeActionClient()
        with self.assertRaises(actions.ActionError) as caught:
            self.apply(action["action"]["id"], client)
        self.assertEqual(caught.exception.code, "bid_above_pilot_max")
        self.assertFalse(any(call["kind"] == "mutate" for call in client.calls))

    def test_bid_applies_and_verifies_by_readback(self):
        criterion = "customers/2600015713/adGroupCriteria/1~2"
        action = actions.create(
            self.conn, "bid", CAMPAIGN,
            {"status": "ENABLED", "criterion_resource": criterion,
             "criterion_bid_micros": 400_000_000},
            {"criterion_resource": criterion, "bid_micros": 500_000_000})
        client = FakeActionClient(bid=400_000_000)
        result = self.apply(action["action"]["id"], client)
        self.assertTrue(result["verified"])
        self.assertEqual(client.bid, 500_000_000)

    def test_bid_state_changed_is_refused_before_mutating(self):
        criterion = "customers/2600015713/adGroupCriteria/1~2"
        action = actions.create(
            self.conn, "bid", CAMPAIGN,
            {"status": "ENABLED", "criterion_resource": criterion,
             "criterion_bid_micros": 400_000_000},
            {"criterion_resource": criterion, "bid_micros": 500_000_000})
        client = FakeActionClient(bid=450_000_000)
        with self.assertRaises(actions.ActionError) as caught:
            self.apply(action["action"]["id"], client)
        self.assertEqual(caught.exception.code, "state_changed")
        self.assertFalse(any(call["kind"] == "mutate" for call in client.calls))

    def test_negative_applies_and_verifies_by_readback(self):
        action = actions.create(
            self.conn, "negative", CAMPAIGN, {"status": "ENABLED"},
            {"keyword": "free shipping", "match_type": "PHRASE"})
        client = FakeActionClient()
        result = self.apply(action["action"]["id"], client)
        self.assertTrue(result["verified"])
        self.assertIn("free shipping", client.negatives)


class DecideTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)
        add_offer(self.conn)
        self.conn.execute(
            "INSERT INTO campaign_bindings(customer_id, campaign_id, offer_version_id,"
            " experiment, effective_from) VALUES(?,?,?,?,?)",
            (CUSTOMER, CAMPAIGN, "offer-10553191-v1", "pilot", "2026-12-01T00:00:00Z"))

    def performance(self, spend, earned, coverage="complete", orders=2, clicks=0):
        self.conn.execute(
            "INSERT INTO offer_performance(offer_id, period_start, period_end,"
            " spend_vnd, clicks, orders, earned, pending, settled, cash, coverage,"
            " maturity, traffic_scope) VALUES('offer-10553191','2026-12-01',"
            "'2026-12-01',?,?,?,?,0,0,0,?,'pending','organic_only')",
            (spend, clicks, orders, earned, coverage))

    def test_no_spend_holds(self):
        self.performance(0, 2550)
        result = decide.evaluate(self.conn, "offer-10553191", "2026-12-01",
                                 "2026-12-01")
        self.assertEqual(result["proposal"], "hold")
        self.assertEqual(result["reason"], "no_spend")

    def test_a_young_loss_keeps_learning(self):
        self.performance(1000, 500, clicks=40)
        result = decide.evaluate(self.conn, "offer-10553191", "2026-12-01",
                                 "2026-12-01")
        self.assertEqual(result["proposal"], "hold")
        self.assertEqual(result["reason"], "learning")

    def test_loss_proposes_pause_without_mutating(self):
        self.performance(1000, 500, clicks=250)
        result = decide.evaluate(self.conn, "offer-10553191", "2026-12-01",
                                 "2026-12-01")
        self.assertEqual(result["proposal"], "pause")
        self.assertEqual(result["reason"], "roas_below_1_after_200_clicks")
        proposed = decide.propose(self.conn, "offer-10553191", "2026-12-01",
                                  "2026-12-01")
        self.assertIn("action_id", proposed)
        row = self.conn.execute("SELECT status, kind FROM actions").fetchone()
        self.assertEqual(tuple(row), ("proposed", "pause"))

    def test_unknown_coverage_holds(self):
        self.performance(1000, 5000, coverage="unknown")
        result = decide.evaluate(self.conn, "offer-10553191", "2026-12-01",
                                 "2026-12-01")
        self.assertEqual(result["proposal"], "hold")
        self.assertEqual(result["reason"], "coverage_unknown")


class BackupAlertTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.live = Path(self.tmp.name) / "live.sqlite3"
        self.conn = ads_db(self.live)
        self.addCleanup(self.conn.close)
        add_offer(self.conn)
        self.conn.commit()

    def test_backup_verify_and_restore_on_a_copy(self):
        with patch.object(vela_backup, "LIVE", self.live):
            created = vela_backup.create(str(Path(self.tmp.name) / "backup.sqlite3"))
        self.assertEqual(created["integrity"], "ok")
        self.assertEqual(created["counts"]["offers"], 1)
        restored = vela_backup.restore(
            created["backup"], str(Path(self.tmp.name) / "restore.sqlite3"))
        self.assertEqual(restored["integrity"], "ok")
        self.assertEqual(restored["counts"]["offers"], 1)
        self.assertFalse(restored["live"])

    def test_restore_refuses_the_live_database_without_flag(self):
        with patch.object(vela_backup, "LIVE", self.live):
            created = vela_backup.create(str(Path(self.tmp.name) / "backup2.sqlite3"))
            with self.assertRaises(ValueError):
                vela_backup.restore(created["backup"], str(self.live))

    def test_alert_falls_back_to_the_local_outbox(self):
        outbox = Path(self.tmp.name) / "outbox.jsonl"
        with patch.object(vela_alert, "OUTBOX", outbox), \
                patch.object(vela_alert, "credentials", return_value=("", "")):
            result = vela_alert.deliver("test incident")
        self.assertFalse(result["sent"])
        self.assertTrue(result["simulated"])
        self.assertTrue(outbox.is_file())

    def test_alert_sends_when_configured(self):
        with patch.object(vela_alert, "credentials",
                          return_value=("token", "123")), \
                patch("telegram_console.telegram",
                      return_value={"message_id": 7}) as sender:
            result = vela_alert.deliver("test incident")
        self.assertTrue(result["sent"])
        self.assertEqual(result["message_id"], 7)
        self.assertTrue(sender.called)

    def test_alert_builds_the_telegram_send_request(self):
        import telegram_console

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"ok": true, "result": {"message_id": 9}}'

        captured = {}

        def fake_urlopen(request, timeout=45):
            captured["url"] = request.full_url
            captured["body"] = request.data.decode("utf-8")
            return FakeResponse()

        with patch.object(vela_alert, "credentials",
                          return_value=("token-123", "456")), \
                patch.object(telegram_console, "urlopen", side_effect=fake_urlopen):
            result = vela_alert.deliver("simulated incident body")
        self.assertTrue(result["sent"])
        self.assertIn("/bottoken-123/sendMessage", captured["url"])
        self.assertIn("chat_id=456", captured["body"])
        self.assertIn("simulated+incident+body", captured["body"])

    def test_flush_outbox_sends_and_clears(self):
        outbox = Path(self.tmp.name) / "outbox.jsonl"
        outbox.write_text('{"text": "one"}\n{"text": "two"}\n', encoding="utf-8")
        with patch.object(vela_alert, "OUTBOX", outbox), \
                patch.object(vela_alert, "deliver",
                             return_value={"sent": True}) as sender:
            result = vela_alert.flush_outbox()
        self.assertEqual(result["sent"], 2)
        self.assertEqual(result["remaining"], 0)
        self.assertFalse(outbox.exists())
        self.assertEqual(sender.call_count, 2)

    def test_flush_outbox_keeps_failures(self):
        outbox = Path(self.tmp.name) / "outbox.jsonl"
        outbox.write_text('{"text": "one"}\n{"text": "two"}\n', encoding="utf-8")
        with patch.object(vela_alert, "OUTBOX", outbox), \
                patch.object(vela_alert, "deliver",
                             return_value={"sent": False,
                                           "reason": "telegram_not_configured"}):
            result = vela_alert.flush_outbox()
        self.assertEqual(result["sent"], 0)
        self.assertEqual(result["remaining"], 2)
        self.assertTrue(outbox.exists())


if __name__ == "__main__":
    unittest.main()
