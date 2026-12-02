"""Shared P3 fixtures: a stored blueprint and a fake Google Ads client."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _path in (ROOT / "src", ROOT / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from vela.ads import blueprint, econ, keywords, offer, store  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "ads" / "jeans_us_keywords.csv"
CUSTOMER = "2600015713"
CAMPAIGN_ID = "1234567890"
CAMPAIGN_RESOURCE = "customers/" + CUSTOMER + "/campaigns/" + CAMPAIGN_ID
START, END = "2026-12-03", "2026-12-09"


def stored_blueprint(conn, campaign_name=None):
    conn.execute(
        "INSERT INTO offers(id, partnership_id, creator_id, brand_id, brand_name,"
        " store_id, status) VALUES('offer-10553191','10553191','creator-0015',"
        "'brand-1','Jeans4you.shop','130878','open')")
    conn.execute(
        "INSERT INTO offer_versions(id, offer_id, link, link_state, link_observed_at,"
        " currency, holding_days, commission_json, checksum, effective_from)"
        " VALUES('offer-10553191-v1','offer-10553191',"
        "'https://jeans4you.shop/VATHUD6740','retained',NULL,'USD',30,"
        "'[{\"type\":\"PERCENTAGE\",\"value\":10.0}]','sum-1',"
        "'2026-12-01T00:00:00Z')")
    item = offer.load_offer(conn, "10553191")
    items = keywords.parse_csv(FIXTURE.read_text(encoding="utf-8-sig"))
    keyword_payload = keywords.build_set(
        item["offer_id"], items, source="fixture", metric_type="search_volume",
        fetched_at="2026-12-02")
    keyword_set = keywords.load_set(
        conn, keywords.store_set(conn, keyword_payload)["id"])
    economics = econ.evaluate(item, 1_785_000)
    payload = blueprint.build(item, keyword_set, economics, start_date=START,
                              end_date=END, campaign_name_value=campaign_name)
    stored = blueprint.store_blueprint(conn, payload)
    return blueprint.load_blueprint(conn, stored["blueprint_id"])


def matching_snapshot(payload):
    campaign = payload["campaign"]
    id_by_name = {group["name"]: str(index + 1)
                  for index, group in enumerate(payload["ad_groups"])}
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
        "ad_groups": {group["name"]: {"status": "ENABLED", "cpc_bid_micros": 500_000_000}
                      for group in payload["ad_groups"]},
        "keywords": [{"ad_group": group["name"], "text": keyword["text"],
                      "match_type": keyword["match_type"],
                      "cpc_bid_micros": 500_000_000, "status": "ENABLED"}
                     for group in payload["ad_groups"] for keyword in group["keywords"]],
        "negatives": [{"text": item, "match_type": "PHRASE"}
                      for item in payload["negative_keywords"]],
        "geo": ["geoTargetConstants/2840"],
        "languages": ["languageConstants/1000"],
        "ads": [{"ad_group": group["name"], "headlines": list(rsa["headlines"]),
                 "descriptions": list(rsa["descriptions"]),
                 "final_urls": [rsa["final_url"]], "status": "ENABLED"}
                for group in payload["ad_groups"] for rsa in group["rsas"]],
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
                             "headlines": [{"text": text} for text in item["headlines"]],
                             "descriptions": [{"text": text}
                                              for text in item["descriptions"]]}},
                         "status": item["status"]}}
                    for item in snapshot["ads"]]
        if "FROM ad_group" in query:
            return [{"adGroup": {"id": self._ids[name], "name": name,
                                 "status": value["status"],
                                 "cpcBidMicros": str(value["cpc_bid_micros"])}}
                    for name, value in snapshot["ad_groups"].items()]
        raise AssertionError("unexpected query: " + query[:120])
