import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from scripts import ads_account
from vela.ads import api
from vela.ads.config import AdsSettings

SETTINGS = AdsSettings(
    project="vela-ads", api_version="v26", login_customer_id="1112223333",
    customer_id="4445556666", client_id="cid", client_secret="secret", refresh_token="rt",
)


class FakeClient:
    def __init__(self, node=None, error=None, customers=None):
        self.node = node or {}
        self.error = error
        self.customers = customers or []
        self.last_request_id = "req-1"

    def customer(self, customer_id, login_customer_id=None):
        if self.error:
            raise self.error
        return self.node

    def list_accessible_customers(self):
        return self.customers


def run(argv, client):
    with patch.object(ads_account, "build_client", return_value=(SETTINGS, client)), \
            patch.object(sys, "argv", ["ads_account.py"] + argv), \
            patch.object(ads_account.report, "write_incident",
                         return_value=".local/incidents/ads/x.json"), \
            patch.object(ads_account.report, "record_run", return_value=None), \
            redirect_stdout(io.StringIO()) as out:
        code = ads_account.main()
    return code, json.loads(out.getvalue())


NODE = {"id": "4445556666", "descriptiveName": "Vela US", "currencyCode": "USD",
        "timeZone": "America/New_York", "status": "ENABLED",
        "manager": False, "testAccount": False}


class AccountCliTests(unittest.TestCase):
    def test_inspect_reports_account_type_and_proven_access(self):
        code, payload = run(["inspect", "--customer", "444-555-6666", "--json"],
                            FakeClient(node=dict(NODE)))
        self.assertEqual(code, 0)
        result = payload["results"][0]
        self.assertEqual(result["currency_code"], "USD")
        self.assertEqual(result["account_type"], "production")
        self.assertEqual(result["production_access"], "proven")
        self.assertEqual(payload["incident"], None)

    def test_manager_account_is_rejected(self):
        node = dict(NODE, manager=True)
        code, payload = run(["inspect", "--json"], FakeClient(node=node))
        self.assertEqual(code, 2)
        self.assertEqual(payload["incident"]["reason"], "manager_account")
        self.assertIn("client account", payload["incident"]["next_action"])

    def test_disabled_customer_is_reported_separately(self):
        error = api.CustomerNotEnabled("not enabled")
        code, payload = run(["inspect", "--json"], FakeClient(error=error))
        self.assertEqual(code, 2)
        self.assertEqual(payload["incident"]["reason"], "customer_not_enabled")
        self.assertIn("finish setup", payload["incident"]["next_action"])

    def test_access_level_error_returns_two_with_next_action(self):
        error = api.AccessLevelTooLow("project on test access")
        code, payload = run(["inspect", "--json"], FakeClient(error=error))
        self.assertEqual(code, 2)
        self.assertEqual(payload["incident"]["reason"], "access_level_test_only")
        self.assertIn("Explorer", payload["incident"]["next_action"])

    def test_invalid_request_is_a_code_error_and_exits_one(self):
        error = api.InvalidRequest("bad query")
        code, payload = run(["inspect", "--json"], FakeClient(error=error))
        self.assertEqual(code, 1)
        self.assertEqual(payload["incident"]["reason"], "invalid_request")

    def test_returned_id_must_match_the_request(self):
        node = dict(NODE, id="9999999999")
        code, payload = run(["inspect", "--json"], FakeClient(node=node))
        self.assertEqual(code, 1)
        self.assertEqual(payload["incident"]["reason"], "invalid_response")

    def test_permission_denied_points_at_mcc_access(self):
        error = api.PermissionDenied("denied")
        code, payload = run(["inspect", "--json"], FakeClient(error=error))
        self.assertEqual(code, 2)
        self.assertIn("grant", payload["incident"]["next_action"])
        self.assertIn("4445556666", payload["incident"]["next_action"])

    def test_list_prints_customer_ids(self):
        code, payload = run(["list", "--json"], FakeClient(customers=["111", "222"]))
        self.assertEqual(code, 0)
        self.assertEqual(payload["results"][0]["customers"], ["111", "222"])

    def test_missing_customer_configuration_is_exit_one(self):
        with patch.object(ads_account, "build_client",
                          side_effect=ads_account.config.ConfigError("missing --customer")), \
                patch.object(sys, "argv", ["ads_account.py", "inspect", "--json"]), \
                patch.object(ads_account.report, "record_run", return_value=None), \
                redirect_stdout(io.StringIO()) as out:
            code = ads_account.main()
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue())["incident"]["reason"], "config")


if __name__ == "__main__":
    unittest.main()
