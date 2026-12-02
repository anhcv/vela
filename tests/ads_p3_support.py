"""Shared P3 fixtures: a stored brand blueprint and a fake Google Ads client."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _path in (ROOT / "src", ROOT / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from ads_p2_support import add_brand_offer, brand_items, copy_for  # noqa: E402
from vela.ads import blueprint, econ, offer  # noqa: E402

CUSTOMER = "2600015713"
CAMPAIGN_ID = "1234567890"
CAMPAIGN_RESOURCE = "customers/" + CUSTOMER + "/campaigns/" + CAMPAIGN_ID
START, END = "2026-12-03", "2026-12-09"


def stored_blueprint(conn, campaign_name=None, items=None, **kwargs):
    from ads_p2_support import FACTS, keyword_set
    add_brand_offer(conn)
    item = offer.load_offer(conn, "10552801")
    items = items if items is not None else brand_items()
    stored_set = keyword_set(conn, item, items)
    economics = econ.evaluate(item, 1_000_000, commission_percent=15.0,
                              cvr_floor=blueprint.BRAND_CVR_FLOOR)
    copy = copy_for(item, items, kwargs.pop("facts", None) or FACTS)
    payload = blueprint.build(item, stored_set, economics,
                              facts=kwargs.pop("facts_meta", None) or FACTS,
                              copy=copy,
                              copy_meta={"source": "ai", "provider_source": "ai",
                                         "model": "test", "page_hash": "hash-art"},
                              images=kwargs.pop("images", None),
                              start_date=START, end_date=END,
                              campaign_name_value=campaign_name, **kwargs)
    stored = blueprint.store_blueprint(conn, payload)
    return blueprint.load_blueprint(conn, stored["blueprint_id"])


def _snapshot_assets(assets):
    rows = [{"field": "SITELINK", "asset_type": "SITELINK", "text": entry["text"],
             "description1": entry.get("description1") or "",
             "description2": entry.get("description2") or "",
             "header": "", "values": []}
            for entry in assets.get("sitelinks") or []]
    rows += [{"field": "CALLOUT", "asset_type": "CALLOUT", "text": text,
              "description1": "", "description2": "", "header": "", "values": []}
             for text in assets.get("callouts") or []]
    if assets.get("snippets"):
        rows.append({"field": "STRUCTURED_SNIPPET", "asset_type": "STRUCTURED_SNIPPET",
                     "text": "", "description1": "", "description2": "",
                     "header": "Types", "values": list(assets["snippets"])})
    rows += [{"field": "IMAGE", "asset_type": "IMAGE", "text": "",
              "description1": "", "description2": "", "header": "", "values": []}
             for _entry in assets.get("images") or []]
    return rows


def matching_snapshot(payload):
    group = payload["ad_groups"][0]
    name = group["name"]
    campaign = payload["campaign"]
    assets = payload["assets"]
    snapshot = {
        "campaign": {
            "id": CAMPAIGN_ID, "name": campaign["name"], "status": "PAUSED",
            "channel": "SEARCH",
            "budget_micros": campaign["budget_amount_vnd"] * 1_000_000,
            "start_date": campaign["start_date"] + " 00:00:00",
            "end_date": campaign["end_date"] + " 23:59:59",
            "target_google_search": True, "target_search_network": False,
            "target_content_network": False, "target_partner_search_network": False,
        },
        "ad_groups": {name: {"status": "ENABLED",
                             "cpc_bid_micros": group["cpc_bid_vnd"] * 1_000_000}},
        "keywords": [{"ad_group": name, "text": keyword["text"],
                      "match_type": keyword["match_type"],
                      "cpc_bid_micros": group["cpc_bid_vnd"] * 1_000_000,
                      "status": "ENABLED"}
                     for keyword in group["keywords"]],
        "negatives": [{"text": item, "match_type": "PHRASE"}
                      for item in payload["negative_keywords"]],
        "geo": ["geoTargetConstants/2840"],
        "languages": ["languageConstants/1000"],
        "ads": [{"ad_group": name, "headlines": list(rsa["headlines"]),
                 "descriptions": list(rsa["descriptions"]),
                 "path1": rsa.get("path1", ""), "path2": rsa.get("path2", ""),
                 "strength": "EXCELLENT",
                 "final_urls": [rsa["final_url"]], "status": "ENABLED"}
                for rsa in group["rsas"]],
        "assets": _snapshot_assets(assets),
    }
    snapshot["_ids"] = {name: "1"}
    return snapshot


class FakeDeployClient:
    def __init__(self, snapshot, *, commit_response=None, validate_error=None,
                 commit_error=None, find_existing=False):
        self.snapshot = snapshot
        self.commit_response = commit_response or {
            "mutateOperationResponses": [
                {"campaignResult": {"resourceName": CAMPAIGN_RESOURCE}}]}
        self.validate_error = validate_error
        self.commit_error = commit_error
        self.find_existing = find_existing
        self.calls = []
        self.on_commit = None
        self.last_request_id = "req-12345678901234567890"
        self._ids = snapshot.get("_ids") or {}

    def mutate(self, customer_id, operations, *, login_customer_id=None,
               validate_only=False, partial_failure=False):
        self.calls.append({"kind": "validate" if validate_only else "commit",
                           "operations": operations, "customer": customer_id})
        if validate_only:
            if self.validate_error is not None:
                raise self.validate_error
            return {}
        if self.on_commit is not None:
            self.on_commit()
        if self.commit_error is not None:
            raise self.commit_error
        return self.commit_response

    def search(self, customer_id, query, *, login_customer_id=None, max_pages=50):
        self.calls.append({"kind": "search", "query": query})
        snapshot = self.snapshot
        campaign = snapshot["campaign"]
        if "WHERE campaign.name" in query:
            if isinstance(self.find_existing, list):
                value = self.find_existing.pop(0) if self.find_existing else False
            else:
                value = bool(self.find_existing)
            if not value:
                return []
            return [{"campaign": {"id": campaign["id"], "name": campaign["name"],
                                  "status": campaign["status"]}}]
        if "campaign_budget.amount_micros" in query:
            return [{
                "campaign": {
                    "id": campaign["id"], "name": campaign["name"],
                    "status": campaign["status"],
                    "advertisingChannelType": campaign["channel"],
                    "startDateTime": campaign["start_date"],
                    "endDateTime": campaign["end_date"],
                    "networkSettings": {
                        "targetGoogleSearch": campaign["target_google_search"],
                        "targetSearchNetwork": campaign["target_search_network"],
                        "targetContentNetwork": campaign["target_content_network"],
                        "targetPartnerSearchNetwork":
                            campaign["target_partner_search_network"],
                    },
                },
                "campaignBudget": {"amountMicros": str(campaign["budget_micros"])},
            }]
        if "FROM campaign_asset" in query:
            return [{"campaign": {"id": campaign["id"]},
                     "campaignAsset": {"fieldType": item["field"]},
                     "asset": {"type": item["asset_type"],
                               "sitelinkAsset": {"linkText": item["text"],
                                                 "description1": item["description1"],
                                                 "description2": item["description2"]},
                               "calloutAsset": {"calloutText": item["text"]},
                               "structuredSnippetAsset": {"header": item["header"],
                                                          "values": list(item["values"])}}}
                    for item in snapshot.get("assets") or []]
        if "ad_group_criterion" in query:
            return [{"adGroup": {"id": self._ids[item["ad_group"]],
                                 "name": item["ad_group"]},
                     "adGroupCriterion": {
                         "keyword": {"text": item["text"],
                                     "matchType": item["match_type"]},
                         "cpcBidMicros": str(item["cpc_bid_micros"]),
                         "status": item["status"]}}
                    for item in snapshot["keywords"]]
        if "campaign_criterion.negative" in query:
            return [{"campaignCriterion": {"keyword": {"text": item["text"],
                                                       "matchType": item["match_type"]}}}
                    for item in snapshot["negatives"]]
        if "type = 'LOCATION'" in query:
            return [{"campaignCriterion": {"location": {"geoTargetConstant": item}}}
                    for item in snapshot["geo"]]
        if "type = 'LANGUAGE'" in query:
            return [{"campaignCriterion": {"language": {"languageConstant": item}}}
                    for item in snapshot["languages"]]
        if "ad_group_ad" in query:
            return [{"adGroup": {"id": self._ids[item["ad_group"]],
                                 "name": item["ad_group"]},
                     "adGroupAd": {"ad": {
                         "finalUrls": item["final_urls"],
                         "responsiveSearchAd": {
                             "path1": item["path1"], "path2": item["path2"],
                             "headlines": [{"text": text} for text in item["headlines"]],
                             "descriptions": [{"text": text}
                                              for text in item["descriptions"]]}},
                         "adStrength": item["strength"],
                         "status": item["status"]}}
                    for item in snapshot["ads"]]
        if "FROM ad_group" in query:
            return [{"adGroup": {"id": self._ids[name], "name": name,
                                 "status": value["status"],
                                 "cpcBidMicros": str(value["cpc_bid_micros"])}}
                    for name, value in snapshot["ad_groups"].items()]
        raise AssertionError("unexpected query: " + query[:120])
