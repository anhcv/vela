import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ads_p2_support import ads_db  # noqa: E402
from ads_p3_support import (CAMPAIGN_ID, CAMPAIGN_RESOURCE, CUSTOMER,  # noqa: E402
                            FakeDeployClient, matching_snapshot, stored_blueprint)

from vela.ads import api, deploy  # noqa: E402
from vela.ads.config import AdsSettings  # noqa: E402
from scripts import ads_deploy  # noqa: E402


class DeployUnitTests(unittest.TestCase):
    def test_operations_count_and_money_invariants(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = ads_db(Path(tmp.name) / "ads.sqlite3")
        self.addCleanup(conn.close)
        stored = stored_blueprint(conn)
        payload = stored["payload"]
        operations = deploy.build_operations(payload, CUSTOMER)
        tiers = [group for group in payload["ad_groups"] if group["deployable"]]
        assets = payload["assets"]
        self.assertEqual(len(tiers), 1)
        self.assertEqual(len(operations),
                         2 + len(tiers) + 2
                         + sum(len(group["keywords"]) for group in tiers)
                         + len(payload["negative_keywords"]) + len(tiers)
                         + 2 * len(assets["sitelinks"]) + 2 * len(assets["callouts"]))
        budget = operations[0]["campaignBudgetOperation"]["create"]
        self.assertEqual(budget["amountMicros"],
                         str(payload["campaign"]["budget_amount_vnd"] * 1_000_000))
        campaign = operations[1]["campaignOperation"]["create"]
        self.assertEqual(campaign["status"], "PAUSED")
        self.assertEqual(campaign["name"], "VL-AOR-US-SRCH-BRAND-V03")
        self.assertEqual(campaign["startDateTime"], "2026-12-03 00:00:00")
        self.assertEqual(campaign["endDateTime"], "2026-12-09 23:59:59")
        self.assertFalse(campaign["networkSettings"]["targetContentNetwork"])
        self.assertEqual(operations[2]["adGroupOperation"]["create"]["cpcBidMicros"],
                         "400000000")
        self.assertIn({"campaignCriterionOperation": {"create": {
            "campaign": "customers/" + CUSTOMER + "/campaigns/-2",
            "location": {"geoTargetConstant": "geoTargetConstants/2840"}}}}, operations)
        keywords = [item for item in operations if "adGroupCriterionOperation" in item]
        self.assertEqual(len(keywords), len(tiers[0]["keywords"]))
        self.assertTrue(all("cpcBidMicros"
                            not in item["adGroupCriterionOperation"]["create"]
                            for item in keywords))
        ads = [item for item in operations if "adGroupAdOperation" in item]
        self.assertEqual(len(ads), 1)
        self.assertEqual(ads[0]["adGroupAdOperation"]["create"]["ad"]
                         ["responsiveSearchAd"]["path1"], "shop")
        expected_assets = (len(assets["sitelinks"]) + len(assets["callouts"])
                           + (1 if assets.get("snippets") else 0)
                           + len(assets.get("images") or []))
        self.assertEqual(len([item for item in operations
                              if "assetOperation" in item]), expected_assets)
        self.assertEqual(len([item for item in operations
                              if "campaignAssetOperation" in item]), expected_assets)

    def test_intent_key_is_stable_and_checksum_scoped(self):
        first = deploy.intent_key(CUSTOMER, "production", "pilot", "abc")
        self.assertEqual(first, deploy.intent_key(CUSTOMER, "production", "pilot", "abc"))
        self.assertNotEqual(first, deploy.intent_key(CUSTOMER, "production", "pilot", "def"))

    def test_campaign_resource_parsing(self):
        self.assertEqual(deploy.campaign_id_from_resource(CAMPAIGN_RESOURCE), CAMPAIGN_ID)
        with self.assertRaises(deploy.DeployError):
            deploy.campaign_id_from_resource("customers/1/campaigns/x")


class DeployStageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = ads_db(Path(self.tmp.name) / "ads.sqlite3")
        self.addCleanup(self.conn.close)
        self.stored = stored_blueprint(self.conn)
        self.payload = self.stored["payload"]
        self.snapshot = matching_snapshot(self.payload)

    def client(self, **kwargs):
        return FakeDeployClient(self.snapshot, **kwargs)

    def counts(self):
        return tuple(self.conn.execute(
            "SELECT count(*) FROM " + table).fetchone()[0]
            for table in ("deployment_intents", "deployments", "campaign_bindings"))

    def test_dry_run_writes_nothing(self):
        client = self.client()
        result = deploy.stage(self.conn, client, self.stored, customer_id=CUSTOMER,
                              commit=False)
        self.assertTrue(result["planned"])
        self.assertEqual(result["operations"],
                         len(deploy.build_operations(self.payload, CUSTOMER)))
        self.assertEqual(self.counts(), (0, 0, 0))
        self.assertEqual([call["kind"] for call in client.calls], ["search", "validate"])

    def test_commit_persists_intent_before_mutate_and_binds(self):
        client = self.client()
        seen = {}

        def before_commit():
            row = self.conn.execute(
                "SELECT state FROM deployment_intents").fetchone()
            seen["state"] = row["state"] if row else None

        client.on_commit = before_commit
        result = deploy.stage(self.conn, client, self.stored, customer_id=CUSTOMER,
                              commit=True)
        self.assertEqual(seen["state"], "pending")
        self.assertTrue(result["matches"])
        self.assertTrue(result["bound"])
        self.assertEqual(result["campaign_id"], CAMPAIGN_ID)
        self.assertEqual([call["kind"] for call in client.calls],
                         ["search", "validate", "commit", "search", "search",
                          "search", "search", "search", "search", "search",
                          "search"])
        intent = self.conn.execute("SELECT * FROM deployment_intents").fetchone()
        self.assertEqual(intent["state"], "committed")
        self.assertEqual(self.conn.execute(
            "SELECT campaign_id FROM deployments").fetchone()[0], CAMPAIGN_ID)
        binding = self.conn.execute("SELECT * FROM campaign_bindings").fetchone()
        self.assertEqual(binding["campaign_id"], CAMPAIGN_ID)
        state = self.conn.execute("SELECT * FROM campaign_state").fetchone()
        self.assertEqual(state["status"], "PAUSED")
        self.assertEqual(state["budget_micros"],
                         self.payload["campaign"]["budget_amount_vnd"] * 1_000_000)

    def test_validate_failure_sends_no_commit(self):
        client = self.client(validate_error=api.InvalidRequest("bad"))
        with self.assertRaises(api.InvalidRequest):
            deploy.stage(self.conn, client, self.stored, customer_id=CUSTOMER,
                         commit=True)
        self.assertFalse(any(call["kind"] == "commit" for call in client.calls))
        self.assertEqual(self.counts(), (0, 0, 0))

    def test_timeout_after_commit_is_reconciled_by_name(self):
        client = self.client(
            find_existing=[False, True],
            commit_error=api.Transient("timeout", unknown_outcome=True,
                                       request_id="req-12345678901234567890"))
        result = deploy.stage(self.conn, client, self.stored, customer_id=CUSTOMER,
                              commit=True)
        self.assertTrue(result["matches"])
        self.assertTrue(result["bound"])
        self.assertTrue(result["reconciled"])
        self.assertEqual([call["kind"] for call in client.calls].count("commit"), 1)
        intent = self.conn.execute("SELECT * FROM deployment_intents").fetchone()
        self.assertEqual(intent["state"], "committed")

    def test_timeout_without_campaign_leaves_an_unknown_intent(self):
        client = self.client(
            find_existing=[False, False],
            commit_error=api.Transient("timeout", unknown_outcome=True,
                                       request_id="req-12345678901234567890"))
        result = deploy.stage(self.conn, client, self.stored, customer_id=CUSTOMER,
                              commit=True)
        self.assertTrue(result["needs_human"])
        self.assertEqual(result["reason"], "unknown_outcome")
        intent = self.conn.execute("SELECT * FROM deployment_intents").fetchone()
        self.assertEqual(intent["state"], "unknown")
        self.assertEqual(self.counts(), (1, 0, 0))

    def test_rerun_after_success_does_not_mutate_again(self):
        client = self.client()
        deploy.stage(self.conn, client, self.stored, customer_id=CUSTOMER, commit=True)
        calls = len(client.calls)
        again = deploy.stage(self.conn, client, self.stored, customer_id=CUSTOMER,
                             commit=True)
        self.assertTrue(again["skipped"])
        self.assertEqual(again["reason"], "already_bound")
        self.assertEqual(len(client.calls), calls)

    def test_readback_mismatch_stays_unbound(self):
        snapshot = copy.deepcopy(self.snapshot)
        snapshot["campaign"]["budget_micros"] = 1
        client = FakeDeployClient(snapshot)
        result = deploy.stage(self.conn, client, self.stored, customer_id=CUSTOMER,
                              commit=True)
        self.assertTrue(result["needs_human"])
        self.assertEqual(result["reason"], "readback_mismatch")
        self.assertIn("campaign.budget_micros",
                      [item["field"] for item in result["differences"]])
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM campaign_bindings").fetchone()[0], 0)
        self.assertEqual(self.conn.execute(
            "SELECT state FROM deployment_intents").fetchone()[0], "committed")

    def test_existing_active_binding_wins(self):
        self.conn.execute(
            "INSERT INTO campaign_bindings(customer_id, campaign_id, offer_version_id,"
            " experiment, effective_from) VALUES(?,?,?,?,?)",
            (CUSTOMER, "999", self.payload["offer"]["offer_version_id"], "pilot",
             "2026-12-01T00:00:00Z"))
        client = self.client()
        result = deploy.stage(self.conn, client, self.stored, customer_id=CUSTOMER,
                              commit=True)
        self.assertTrue(result["skipped"])
        self.assertEqual(result["reason"], "already_bound")
        self.assertEqual(client.calls, [])

    def test_readback_reports_a_keyword_difference(self):
        snapshot = copy.deepcopy(self.snapshot)
        snapshot["keywords"] = snapshot["keywords"][:-1]
        result = deploy.readback(FakeDeployClient(snapshot), CUSTOMER, CAMPAIGN_ID,
                                 self.payload)
        self.assertFalse(result["matches"])
        self.assertIn("keywords", [item["field"] for item in result["differences"]])


class DeployCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "ads.sqlite3"
        self.conn = ads_db(self.path)
        self.addCleanup(self.conn.close)
        self.stored = stored_blueprint(self.conn)
        self.snapshot = matching_snapshot(self.stored["payload"])
        self.settings = AdsSettings(
            project="p", api_version="v26", login_customer_id="2666152335",
            customer_id=CUSTOMER, client_id="cid", client_secret="secret",
            refresh_token="rt")

    def run_cli(self, client, argv, run_id=71):
        with patch.object(ads_deploy, "build_client",
                          return_value=(self.settings, client)), \
                patch.object(ads_deploy.report, "record_run", return_value=run_id), \
                patch.object(sys, "argv", ["ads_deploy.py"] + argv + [
                    "--db", str(self.path), "--customer", CUSTOMER]), \
                redirect_stdout(io.StringIO()) as out:
            code = ads_deploy.main()
        return code, json.loads(out.getvalue())

    def test_cli_validate(self):
        code, payload = self.run_cli(
            FakeDeployClient(self.snapshot), ["validate", "--blueprint",
                                              self.stored["blueprint_id"]])
        self.assertEqual(code, 0)
        self.assertEqual(payload["run"], 71)
        self.assertEqual(payload["results"][0]["operations"],
                         len(deploy.build_operations(self.stored["payload"], CUSTOMER)))

    def test_cli_stage_plan_then_commit(self):
        client = FakeDeployClient(self.snapshot)
        code, plan = self.run_cli(
            client, ["stage", "--blueprint", self.stored["blueprint_id"]])
        self.assertEqual(code, 0)
        self.assertTrue(plan["results"][0]["planned"])
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM deployment_intents").fetchone()[0], 0)
        code, committed = self.run_cli(
            client, ["stage", "--blueprint", self.stored["blueprint_id"], "--commit"])
        self.assertEqual(code, 0)
        self.assertTrue(committed["results"][0]["bound"])


if __name__ == "__main__":
    unittest.main()
