"""Shared P3 fixtures: a stored blueprint and a fake Google Ads client."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _path in (ROOT / "src", ROOT / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from ads_p2_support import (add_offer, cheap_items, copy_by_group,  # noqa: E402
                            fixture_items, keyword_set)
from vela.ads import blueprint, econ, offer  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "ads" / "jeans_us_keywords.csv"
CUSTOMER = "2600015713"
CAMPAIGN_ID = "1234567890"
CAMPAIGN_RESOURCE = "customers/" + CUSTOMER + "/campaigns/" + CAMPAIGN_ID
START, END = "2026-12-03", "2026-12-09"


def stored_blueprint(conn, campaign_name=None, items=None, **kwargs):
    add_offer(conn)
    item = offer.load_offer(conn, "10553191")
    items = items if items is not None else cheap_items()
    stored_set = keyword_set(conn, item, items)
    economics = econ.evaluate(item, 1_785_000)
    copy = copy_by_group(item, items)
    payload = blueprint.build(item, stored_set, economics, facts=kwargs.pop("facts", None)
                              or __import__("ads_p2_support").FACTS,
                              copy_by_group=copy,
                              copy_meta={"source": "ai", "provider_source": "ai",
                                         "model": "test", "page_hash": "hash-jeans"},
                              start_date=START, end_date=END,
                              campaign_name_value=campaign_name, **kwargs)
    stored = blueprint.store_blueprint(conn, payload)
    return blueprint.load_blueprint(conn, stored["blueprint_id"])


def matching_snapshot(payload):
    tiers = [group for group in payload["ad_groups"] if group.get("deployable")]
    id_by_name = {group["name"]: str(index + 1)
                  for index, group in enumerate(tiers)}
    campaign = payload["campaign"]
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
        "ad_groups": {group["name"]: {"status": "ENABLED",
                                      "cpc_bid_micros": group["cpc_bid_vnd"] * 1_000_000}
                      for group in tiers},
        "keywords": [{"ad_group": group["name"], "text": keyword["text"],
                      "match_type": keyword["match_type"],
                      "cpc_bid_micros": group["cpc_bid_vnd"] * 1_000_000,
                      "status": "ENABLED"}
                     for group in tiers for keyword in group["keywords"]],
        "negatives": [{"text": item, "match_type": "PHRASE"}
                      for item in payload["negative_keywords"]],
        "geo": ["geoTargetConstants/2840"],
        "languages": ["languageConstants/1000"],
        "ads": [{"ad_group": group["name"], "headlines": list(rsa["headlines"]),
                 "descriptions": list(rsa["descriptions"]),
                 "path1": rsa.get("path1", ""), "path2": rsa.get("path2", ""),
                 "strength": "GOOD",
                 "final_urls": [rsa["final_url"]], "status": "ENABLED"}
                for group in tiers for rsa in group["rsas"]],
        "assets": ([{"field": "SITELINK", "text": entry["text"],
                     "description1": entry.get("description1") or "",
                     "description2": entry.get("description2") or ""}
                    for entry in (payload.get("assets") or {}).get("sitelinks") or []]
                   + [{"field": "CALLOUT", "text": text, "description1": "",
                       "description2": ""}
                      for text in (payload.get("assets") or {}).get("callouts") or []]),
    }
    snapshot["_ids"] = id_by_name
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
        if query.strip().startswith("SELECT campaign.id"):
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
            return [{"fieldType": item["field"],
                     "sitelinkAsset": {"linkText": item["text"],
                                       "description1": item["description1"],
                                       "description2": item["description2"]},
                     "calloutAsset": {"calloutText": item["text"]}}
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
                         "path1": item["path1"], "path2": item["path2"],
                         "responsiveSearchAd": {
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
