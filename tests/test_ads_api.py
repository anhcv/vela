import json
import unittest

import requests

from vela.ads import api
from vela.ads.config import AdsSettings


def settings(**overrides):
    values = dict(
        project="vela-ads", api_version="v26", login_customer_id="1112223333",
        customer_id="4445556666", client_id="cid", client_secret="secret", refresh_token="rt",
    )
    values.update(overrides)
    return AdsSettings(**values)


class FakeResponse:
    def __init__(self, status, payload=None, headers=None, text=None, bad_json=False):
        self.status_code = status
        self._payload = {} if payload is None else payload
        self.headers = headers or {}
        self.text = text if text is not None else json.dumps(self._payload)
        self._bad_json = bad_json

    def json(self):
        if self._bad_json:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, headers=None, data=None, timeout=None):
        self.calls.append({"method": method, "url": url,
                           "headers": dict(headers or {}), "data": data})
        if not self.responses:
            raise AssertionError("unexpected extra call")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeCredentials:
    def __init__(self, error=None):
        self.token = None if error else "t0"
        self.expired = False
        self.refreshes = 0
        self.error = error

    def refresh(self, request):
        self.refreshes += 1
        if self.error:
            raise self.error
        self.token = "t" + str(self.refreshes)
        self.expired = False


def build(responses, credentials=None, **kwargs):
    session = FakeSession(responses)
    credentials = credentials or FakeCredentials()
    sleeps = []
    client = api.GoogleAdsClient(settings(), session=session, credentials=credentials,
                                 sleep=sleeps.append, **kwargs)
    return client, session, credentials, sleeps


def forbidden(code):
    return {"error": {"code": 403, "message": "denied", "status": "PERMISSION_DENIED",
                      "details": [{"errors": [{"errorCode": {"authorizationError": code},
                                               "message": "denied"}]}]}}


class ClientTests(unittest.TestCase):
    def test_search_never_sends_page_size(self):
        client, session, _, _ = build([FakeResponse(200, {"results": []})])
        client.search("4445556666", "q")
        body = json.loads(session.calls[0]["data"].decode("utf-8"))
        self.assertEqual(set(body), {"query"})
        self.assertEqual(session.calls[0]["headers"]["login-customer-id"], "1112223333")

    def test_search_follows_page_tokens_without_page_size(self):
        client, session, _, _ = build([
            FakeResponse(200, {"results": [{"a": 1}], "nextPageToken": "p2"}),
            FakeResponse(200, {"results": [{"a": 2}]}),
        ])
        rows = client.search("4445556666", "q")
        self.assertEqual(len(rows), 2)
        second = json.loads(session.calls[1]["data"].decode("utf-8"))
        self.assertEqual(second, {"query": "q", "pageToken": "p2"})

    def test_page_cap_raises_partial_result(self):
        client, session, _, _ = build([
            FakeResponse(200, {"results": [{"a": 1}], "nextPageToken": "t1"}),
            FakeResponse(200, {"results": [{"a": 2}], "nextPageToken": "t2"}),
        ], attempts=1)
        with self.assertRaises(api.PartialResult) as caught:
            client.search("4445556666", "q", max_pages=2)
        self.assertEqual(caught.exception.count, 2)
        self.assertEqual(len(session.calls), 2)

    def test_repeated_page_token_is_an_invalid_response(self):
        client, session, _, _ = build([
            FakeResponse(200, {"results": [], "nextPageToken": "same"}),
            FakeResponse(200, {"results": [], "nextPageToken": "same"}),
        ], attempts=1)
        with self.assertRaises(api.InvalidResponse):
            client.search("4445556666", "q")

    def test_malformed_success_body_is_an_error_not_an_empty_list(self):
        client, _, _, _ = build([FakeResponse(200, bad_json=True, text="<html>oops</html>")],
                                attempts=1)
        with self.assertRaises(api.InvalidResponse):
            client.search("4445556666", "q")

    def test_authorization_codes_map_to_specific_reasons(self):
        cases = [
            ("CUSTOMER_NOT_ENABLED", api.CustomerNotEnabled),
            ("CUSTOMER_NOT_FOUND", api.CustomerNotFound),
            ("CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION", api.AccessLevelTooLow),
            ("USER_PERMISSION_DENIED", api.PermissionDenied),
        ]
        for code, expected in cases:
            client, _, _, _ = build([FakeResponse(403, forbidden(code))], attempts=1)
            with self.assertRaises(expected):
                client.search("4445556666", "q")

    def test_transport_timeout_on_read_retries_then_reports_transient(self):
        client, session, _, _ = build([requests.Timeout("slow"), requests.Timeout("slow")],
                                      attempts=2)
        with self.assertRaises(api.Transient) as caught:
            client.search("4445556666", "q")
        self.assertEqual(len(session.calls), 2)
        self.assertFalse(caught.exception.unknown_outcome)

    def test_transport_timeout_on_mutation_is_unknown_after_one_send(self):
        client, session, _, _ = build([requests.Timeout("slow")])
        with self.assertRaises(api.Transient) as caught:
            client.mutate("4445556666", [{"campaignOperation": {}}])
        self.assertTrue(caught.exception.unknown_outcome)
        self.assertEqual(len(session.calls), 1)

    def test_validate_only_server_error_is_not_unknown_outcome(self):
        client, _, _, _ = build([FakeResponse(500, {"error": {"message": "boom"}})], attempts=1)
        with self.assertRaises(api.Transient) as caught:
            client.mutate("4445556666", [{"campaignOperation": {}}], validate_only=True)
        self.assertFalse(caught.exception.unknown_outcome)

    def test_401_keeps_one_reserved_retry_after_backoff_budget(self):
        client, session, credentials, _ = build([
            FakeResponse(429, {"error": {"code": 429, "message": "quota"}}),
            FakeResponse(503, {"error": {"message": "unavailable"}}),
            FakeResponse(401, {"error": {"message": "expired"}}),
            FakeResponse(200, {"results": []}),
        ], attempts=3)
        self.assertEqual(client.search("4445556666", "q"), [])
        self.assertEqual(credentials.refreshes, 1)
        self.assertEqual(len(session.calls), 4)

    def test_second_401_is_not_retried_forever(self):
        client, session, credentials, _ = build([
            FakeResponse(401, {}), FakeResponse(401, {})], attempts=3)
        with self.assertRaises(api.AuthExpired):
            client.search("4445556666", "q")
        self.assertEqual(credentials.refreshes, 1)
        self.assertEqual(len(session.calls), 2)

    def test_mutation_with_400_and_validate_only_flag(self):
        client, session, _, _ = build([FakeResponse(200, {"results": []})])
        client.mutate("444-555-6666", [{"campaignOperation": {}}], validate_only=True)
        call = session.calls[0]
        body = json.loads(call["data"].decode("utf-8"))
        self.assertTrue(body["validateOnly"])
        self.assertFalse(body["partialFailure"])
        self.assertTrue(call["url"].endswith("/v26/customers/4445556666/googleAds:mutate"))

    def test_customer_reads_node_and_records_request_id(self):
        client, _, _, _ = build([FakeResponse(
            200, {"results": [{"customer": {"id": "4445556666", "currencyCode": "USD",
                                            "timeZone": "America/New_York"}}]},
            headers={"request-id": "abc123"})])
        node = client.customer("4445556666")
        self.assertEqual(node["currencyCode"], "USD")
        self.assertEqual(client.last_request_id, "abc123")

    def test_request_id_falls_back_to_the_error_body(self):
        payload = {"error": {"message": "nope", "details": [{"requestId": "body-rid"}]}}
        client, _, _, _ = build([FakeResponse(404, payload)], attempts=1)
        with self.assertRaises(api.CustomerNotFound) as caught:
            client.search("4445556666", "q")
        self.assertEqual(caught.exception.request_id, "body-rid")

    def test_list_accessible_customers_strips_resource_prefix(self):
        client, session, _, _ = build([FakeResponse(
            200, {"resourceNames": ["customers/111", "customers/222"]})])
        self.assertEqual(client.list_accessible_customers(), ["111", "222"])
        self.assertIn("customers:listAccessibleCustomers", session.calls[0]["url"])

    def test_refresh_error_never_echoes_credentials(self):
        error = RuntimeError("client_secret=SUPERSECRET refresh_token=TOKENVALUE")
        client, _, _, _ = build([], credentials=FakeCredentials(error=error))
        with self.assertRaises(api.AuthExpired) as caught:
            client.search("4445556666", "q")
        message = str(caught.exception)
        self.assertNotIn("SUPERSECRET", message)
        self.assertNotIn("TOKENVALUE", message)
        self.assertIn("RuntimeError", message)

    def test_settings_repr_hides_secrets(self):
        text = repr(settings())
        self.assertNotIn("secret", text)
        self.assertNotIn("rt", text)


if __name__ == "__main__":
    unittest.main()
