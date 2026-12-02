"""Shared fixtures for the affiliate input tests (not a test module)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _path in (ROOT / "src", ROOT / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from vela import store  # noqa: E402
from vela.ads import store as ads_store  # noqa: E402

from aff import db, offers  # noqa: E402

FIXED_NOW = "2026-12-02T00:00:00Z"
FIXTURE = ROOT / "tests" / "fixtures" / "aff" / "four_captures.json"


def build_catalog(path) -> None:
    """Five partnerships covering every offer and application edge."""
    catalog = store.connect(path, init=True)
    try:
        catalog.execute(
            "INSERT INTO creators(id, consent_ref, identity_id, profile_id, handle)"
            " VALUES('creator-0015','c',15,'p15','vathud6740')")
        brands = [
            ("b1", "Jeans4you.shop"),
            ("b2", "Zero Waste MVMT"),
            ("b3", "Cross & Crown"),
            ("b4", "Draft Brand"),
            ("b5", "Rejected Brand"),
            ("b9", "Orphan Brand"),
        ]
        for brand_id, name in brands:
            catalog.execute(
                "INSERT INTO brands(id, name, application_url) VALUES(?,?,?)",
                (brand_id, name, "https://collabs.shopify.com/application/" + brand_id))
        partnerships = [
            ("10553191", "b1", "JOINED", "https://jeans4you.shop/VATHUD6740",
             "USD", 30, '[{"type":"PERCENTAGE","value":10.0}]'),
            ("10552904", "b2", "JOINED", "", "CAD", 30, "[]"),
            ("10554907", "b3", "JOINED", "", "USD", 45, "[]"),
            ("10552790", "b4", "DRAFT", "", "", None, "[]"),
            ("10553046", "b5", "REJECTED", "", "", None, "[]"),
        ]
        for partnership_id, brand_id, status, link, currency, holding, rules in partnerships:
            catalog.execute(
                "INSERT INTO partnerships(id, creator_id, brand_id, status,"
                " affiliate_link, currency, holding_period, commission_rules)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (partnership_id, "creator-0015", brand_id, status, link, currency,
                 holding, rules))
        catalog.execute(
            "INSERT INTO applications(creator_id, brand_id, state, partnership_id)"
            " VALUES('creator-0015','b1','approved','10553191')")
        catalog.execute(
            "INSERT INTO applications(creator_id, brand_id, state, partnership_id)"
            " VALUES('creator-0015','b9','submitted','99999999')")
        catalog.commit()
    finally:
        catalog.close()


def ready(tmp_path, now=FIXED_NOW):
    """Create a catalog and an Ads database with offers already exported."""
    catalog_path = Path(tmp_path) / "vela.sqlite3"
    ads_path = Path(tmp_path) / "vela-ads.sqlite3"
    build_catalog(catalog_path)
    ads = ads_store.connect(ads_path, init=True)
    catalog = db.open_catalog(catalog_path)
    try:
        summary = offers.export_offers(ads, catalog, now=now)
    finally:
        catalog.close()
    return catalog_path, ads_path, ads, summary


def fixture_payload(path=FIXTURE, source="fixture:four_captures"):
    with open(path, encoding="utf-8-sig") as stream:
        payload = json.load(stream)
    payload["source"] = source
    return payload


def analytics_page(nodes, has_next=False, end_cursor=None):
    return {"partnershipsForPayouts": {
        "nodes": nodes,
        "pageInfo": {"hasNextPage": has_next, "endCursor": end_cursor}}}


def analytics_node(partnership_id="10553191", commission="1.00", orders=1,
                   visits=10, currency="USD"):
    return {"id": partnership_id,
            "partnershipBrand": {"name": "Jeans4you.shop"},
            "totalCommissionEarned": {"displayValue": "$" + commission,
                                      "symbol": "$", "currency": currency},
            "totalLinkVisits": visits, "totalOrders": orders}


PAYOUTS = {
    "payouts": {"totalPaid": {"amount": 1234, "currency": "USD"},
                "totalOnHold": {"amount": 100, "currency": "USD"}},
    "manualPayouts": {"totalPending": {"amount": 50, "currency": "USD"}},
}


class FakeClient:
    """Stands in for CollabsClient without any network or session dependency."""

    def __init__(self, analytics=None, payouts=None, error=None):
        self.analytics = list(analytics or [])
        self.payouts = PAYOUTS if payouts is None else payouts
        self.error = error
        self.calls = []

    def graphql(self, operation, query, variables=None):
        self.calls.append((operation, dict(variables or {})))
        if self.error is not None:
            raise self.error
        if operation == "PartnershipsAnalyticsQuery":
            if not self.analytics:
                raise AssertionError("unexpected analytics call")
            return self.analytics.pop(0)
        if operation == "Payouts":
            return self.payouts
        raise AssertionError("unexpected operation " + str(operation))


class FakeTransport:
    """Records every probe; http_requests is the zero-tracking proof."""

    def __init__(self, addresses=("203.0.113.10",), tls=None, responses=None):
        self.addresses = list(addresses)
        self.tls_result = tls if tls is not None else {
            "ok": True, "not_after": "Dec  1 12:00:00 2027 GMT", "issuer": "CN=Test"}
        self.responses = list(responses or [])
        self.calls = []
        self.http_requests = []
        self.on_get = None

    def resolve(self, host, port):
        self.calls.append(("resolve", host, port))
        return self.addresses

    def tls(self, host, port, timeout=5):
        self.calls.append(("tls", host, port))
        return dict(self.tls_result)

    def get(self, url, timeout=30):
        self.calls.append(("get", url))
        self.http_requests.append(url)
        if self.on_get is not None:
            self.on_get(url)
        if not self.responses:
            return {"status": 200, "headers": {}, "url": url}
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
