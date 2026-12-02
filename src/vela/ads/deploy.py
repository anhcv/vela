"""Deploy one validated blueprint as a PAUSED campaign.

The order is deliberate: validate-only first, persist the intent before the one
committed send, read the campaign back, and only then create the binding. An
ambiguous committed request is never retried; it is reconciled by name. A crash
between the mutate and the local write leaves the intent pending, which the next
run reads back instead of creating a duplicate.

Google Ads REST shapes used here follow the v26 MutateOperation oneof and the
mutateOperationResponses acknowledgement; the response parser does not accept
the service-level "results" key.
"""

from __future__ import annotations

import base64
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from . import api, blueprint, store
from .config import clean_customer_id

ENVIRONMENT = "production"
EXPERIMENT = "pilot"
US_GEO = "geoTargetConstants/2840"
ENGLISH = "languageConstants/1000"
MICROS = 1_000_000
TEMP_BUDGET = -1
TEMP_CAMPAIGN = -2
TEMP_AD_GROUP_BASE = -10
TEMP_ASSET_BASE = -30
CAMPAIGN_NAME = re.compile(r"^VL-[A-Za-z0-9 _-]{1,120}$")
CAMPAIGN_ID = re.compile(r"^[0-9]{1,20}$")

CAMPAIGN_QUERY = """
SELECT campaign.id, campaign.name, campaign.status,
       campaign.advertising_channel_type,
       campaign_budget.amount_micros, campaign.start_date_time, campaign.end_date_time,
       campaign.network_settings.target_google_search,
       campaign.network_settings.target_search_network,
       campaign.network_settings.target_content_network,
       campaign.network_settings.target_partner_search_network
FROM campaign
WHERE campaign.id = %s
"""
AD_GROUP_QUERY = """
SELECT ad_group.id, ad_group.name, ad_group.status, ad_group.cpc_bid_micros
FROM ad_group
WHERE campaign.id = %s
"""
KEYWORD_QUERY = """
SELECT ad_group.id, ad_group.name, ad_group_criterion.keyword.text,
       ad_group_criterion.keyword.match_type, ad_group_criterion.cpc_bid_micros,
       ad_group_criterion.status
FROM ad_group_criterion
WHERE campaign.id = %s AND ad_group_criterion.type = 'KEYWORD'
"""
NEGATIVE_QUERY = """
SELECT campaign_criterion.keyword.text, campaign_criterion.keyword.match_type
FROM campaign_criterion
WHERE campaign.id = %s AND campaign_criterion.negative = TRUE
"""
GEO_QUERY = """
SELECT campaign_criterion.location.geo_target_constant
FROM campaign_criterion
WHERE campaign.id = %s AND campaign_criterion.type = 'LOCATION'
"""
LANGUAGE_QUERY = """
SELECT campaign_criterion.language.language_constant
FROM campaign_criterion
WHERE campaign.id = %s AND campaign_criterion.type = 'LANGUAGE'
"""
AD_QUERY = """
SELECT ad_group.id, ad_group.name, ad_group_ad.ad.final_urls,
       ad_group_ad.ad.responsive_search_ad.headlines,
       ad_group_ad.ad.responsive_search_ad.descriptions,
       ad_group_ad.ad.responsive_search_ad.path1,
       ad_group_ad.ad.responsive_search_ad.path2, ad_group_ad.ad_strength,
       ad_group_ad.status
FROM ad_group_ad
WHERE campaign.id = %s
"""
ASSET_QUERY = """
SELECT campaign.id, campaign_asset.field_type,
       asset.type,
       asset.sitelink_asset.link_text,
       asset.sitelink_asset.description1,
       asset.sitelink_asset.description2,
       asset.callout_asset.callout_text,
       asset.structured_snippet_asset.header,
       asset.structured_snippet_asset.values
FROM campaign_asset
WHERE campaign.id = %s
"""


class DeployError(RuntimeError):
    def __init__(self, code, message, exit_code=1):
        super().__init__(message)
        self.code = code
        self.exit_code = int(exit_code)


def now_iso() -> str:
    stamp = datetime.now(timezone.utc)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S") + "." + f"{stamp.microsecond // 1000:03d}Z"


def intent_key(customer_id, environment, experiment, checksum) -> str:
    body = "|".join([str(customer_id), str(environment), str(experiment),
                     str(checksum)])
    return store.digest(body)


def _resource(customer_id, collection, temporary_id):
    return "customers/" + customer_id + "/" + collection + "/" + str(temporary_id)


def _validate_name(name):
    if not CAMPAIGN_NAME.match(name):
        raise DeployError("campaign_name_invalid",
                          "Campaign name is not a safe Vela name.")
    return name


def _start_datetime(value) -> str:
    """Campaign start in the v26 account-local date-time form."""
    return str(value) + " 00:00:00"


def _end_datetime(value) -> str:
    """Campaign end in the v26 account-local date-time form (inclusive day)."""
    return str(value) + " 23:59:59"


def build_operations(payload: dict, customer_id: str) -> list:
    """One ordered list of operations with temporary resource names."""
    customer = clean_customer_id(customer_id)
    errors = blueprint.validate_payload(payload)
    if errors:
        raise DeployError("blueprint_invalid",
                          "Blueprint validation failed: "
                          + ", ".join(error["code"] for error in errors))
    campaign = payload["campaign"]
    deployable = [group for group in payload["ad_groups"] if group.get("deployable")]
    if not deployable:
        reasons = sorted({group.get("withhold_reason") or "unknown"
                          for group in payload["ad_groups"]})
        raise DeployError("no_deployable_tier",
                          "No tier is deployable at this bid cap (" + ", ".join(reasons)
                          + ").", exit_code=2)
    name = _validate_name(campaign["name"])
    budget_resource = _resource(customer, "campaignBudgets", TEMP_BUDGET)
    campaign_resource = _resource(customer, "campaigns", TEMP_CAMPAIGN)
    bid_micros = str(int(campaign["max_cpc_bid_vnd"]) * MICROS)
    budget_micros = str(int(campaign["budget_amount_vnd"]) * MICROS)

    operations = [
        {"campaignBudgetOperation": {"create": {
            "resourceName": budget_resource,
            "name": name + " Budget",
            "amountMicros": budget_micros,
            "deliveryMethod": "STANDARD",
            "explicitlyShared": False,
        }}},
        {"campaignOperation": {"create": {
            "resourceName": campaign_resource,
            "name": name,
            "status": "PAUSED",
            "advertisingChannelType": "SEARCH",
            "campaignBudget": budget_resource,
            "manualCpc": {"enhancedCpcEnabled": False},
            "networkSettings": {
                "targetGoogleSearch": True,
                "targetSearchNetwork": False,
                "targetContentNetwork": False,
                "targetPartnerSearchNetwork": False,
            },
            "startDateTime": _start_datetime(campaign["start_date"]),
            "endDateTime": _end_datetime(campaign["end_date"]),
            "containsEuPoliticalAdvertising":
                "DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING",
        }}},
    ]
    ad_groups = {}
    for index, group in enumerate(deployable):
        temporary = TEMP_AD_GROUP_BASE - index
        ad_groups[group["key"]] = temporary
        operations.append({"adGroupOperation": {"create": {
            "resourceName": _resource(customer, "adGroups", temporary),
            "name": group["name"],
            "campaign": campaign_resource,
            "status": "ENABLED",
            "type": "SEARCH_STANDARD",
            "cpcBidMicros": str(int(group["cpc_bid_vnd"]) * MICROS),
        }}})
    operations.append({"campaignCriterionOperation": {"create": {
        "campaign": campaign_resource,
        "location": {"geoTargetConstant": US_GEO},
    }}})
    operations.append({"campaignCriterionOperation": {"create": {
        "campaign": campaign_resource,
        "language": {"languageConstant": ENGLISH},
    }}})
    for group in deployable:
        ad_group_resource = _resource(customer, "adGroups", ad_groups[group["key"]])
        for keyword in group["keywords"]:
            operations.append({"adGroupCriterionOperation": {"create": {
                "adGroup": ad_group_resource,
                "status": "ENABLED",
                "keyword": {"text": keyword["text"],
                            "matchType": keyword["match_type"]},
            }}})
    for negative in payload["negative_keywords"]:
        operations.append({"campaignCriterionOperation": {"create": {
            "campaign": campaign_resource,
            "negative": True,
            "keyword": {"text": negative, "matchType": "PHRASE"},
        }}})
    for group in deployable:
        ad_group_resource = _resource(customer, "adGroups", ad_groups[group["key"]])
        for rsa in group["rsas"]:
            operations.append({"adGroupAdOperation": {"create": {
                "adGroup": ad_group_resource,
                "status": "ENABLED",
                "ad": {
                    "finalUrls": [rsa["final_url"]],
                    "responsiveSearchAd": {
                        "path1": rsa.get("path1", ""),
                        "path2": rsa.get("path2", ""),
                        "headlines": [{"text": text} for text in rsa["headlines"]],
                        "descriptions": [{"text": text} for text in rsa["descriptions"]],
                    },
                },
            }}})
    operations.extend(_asset_operations(payload, customer, campaign_resource))
    return operations


def _asset_operations(payload: dict, customer: str, campaign_resource: str) -> list:
    """Sitelinks and callouts are campaign-level assets with their own link."""
    assets = payload.get("assets") or {}
    final_url = str((payload.get("offer") or {}).get("link") or "").strip()
    operations, index = [], 0
    for entry in assets.get("sitelinks") or []:
        index += 1
        resource = _resource(customer, "assets", TEMP_ASSET_BASE - index)
        operations.append({"assetOperation": {"create": {
            "resourceName": resource,
            "finalUrls": [final_url],
            "sitelinkAsset": {
                "linkText": entry.get("text", ""),
                "description1": entry.get("description1", ""),
                "description2": entry.get("description2", ""),
            },
        }}})
        operations.append({"campaignAssetOperation": {"create": {
            "campaign": campaign_resource,
            "asset": resource,
            "fieldType": "SITELINK",
        }}})
    for text in assets.get("callouts") or []:
        index += 1
        resource = _resource(customer, "assets", TEMP_ASSET_BASE - index)
        operations.append({"assetOperation": {"create": {
            "resourceName": resource,
            "calloutAsset": {"calloutText": text},
        }}})
        operations.append({"campaignAssetOperation": {"create": {
            "campaign": campaign_resource,
            "asset": resource,
            "fieldType": "CALLOUT",
        }}})
    snippets = assets.get("snippets") or []
    if snippets:
        index += 1
        resource = _resource(customer, "assets", TEMP_ASSET_BASE - index)
        operations.append({"assetOperation": {"create": {
            "resourceName": resource,
            "structuredSnippetAsset": {"header": "Types", "values": list(snippets)},
        }}})
        operations.append({"campaignAssetOperation": {"create": {
            "campaign": campaign_resource,
            "asset": resource,
            "fieldType": "STRUCTURED_SNIPPET",
        }}})
    # Image extensions are not linkable to a SEARCH campaign through this API
    # version: AD_IMAGE, IMAGE, MARKETING_IMAGE and SQUARE_MARKETING_IMAGE are all
    # refused at validate time (assetLinkError). The image stays in the blueprint
    # as evidence, and the campaign ships without it.
    return operations


MIME_TYPES = {"image/png": "IMAGE_PNG", "image/jpeg": "IMAGE_JPEG",
              "image/webp": "IMAGE_WEBP", "image/gif": "IMAGE_GIF"}


def _image_bytes(entry) -> str:
    """Read a cached image and return it base64 encoded, or an empty string."""
    path = str((entry or {}).get("path") or "")
    if not path:
        return ""
    try:
        return base64.b64encode(Path(path).read_bytes()).decode("ascii")
    except OSError:
        return ""


def campaign_resource_from_response(data) -> str:
    responses = data.get("mutateOperationResponses") if isinstance(data, dict) else None
    if not isinstance(responses, list):
        return ""
    for item in responses:
        if not isinstance(item, dict):
            continue
        result = item.get("campaignResult")
        if isinstance(result, dict):
            resource = result.get("resourceName")
            if isinstance(resource, str):
                return resource
    return ""


def campaign_id_from_resource(resource: str) -> str:
    parts = str(resource or "").split("/")
    if len(parts) != 4 or parts[0] != "customers" or parts[2] != "campaigns":
        raise DeployError("invalid_response", "Mutate response campaign resource is malformed.")
    if not CAMPAIGN_ID.fullmatch(parts[3]):
        raise DeployError("invalid_response", "Mutate response campaign id is malformed.")
    return parts[3]


def _row(row, *path):
    value = row
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def _int(value):
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def find_campaigns_by_name(client, customer_id, name) -> list:
    _validate_name(name)
    query = ("SELECT campaign.id, campaign.name, campaign.status FROM campaign"
             " WHERE campaign.name = '" + name + "'")
    rows = client.search(customer_id, query)
    found = []
    for row in rows:
        campaign = row.get("campaign") if isinstance(row, dict) else None
        if isinstance(campaign, dict) and CAMPAIGN_ID.fullmatch(str(campaign.get("id") or "")):
            found.append({"id": str(campaign["id"]), "name": campaign.get("name", ""),
                          "status": campaign.get("status", "")})
    return found


def read_snapshot(client, customer_id: str, campaign_id: str,
                  login_customer_id=None) -> dict:
    if not CAMPAIGN_ID.fullmatch(str(campaign_id)):
        raise DeployError("campaign_id_invalid", "Campaign id must be digits.")
    cid = clean_customer_id(customer_id)
    campaign_rows = client.search(cid, CAMPAIGN_QUERY % campaign_id,
                                  login_customer_id=login_customer_id)
    if not campaign_rows:
        raise DeployError("campaign_not_found", "Campaign " + campaign_id + " was not found.")
    row = campaign_rows[0]
    campaign = _row(row, "campaign") or {}
    budget = _row(row, "campaignBudget") or {}
    settings = campaign.get("networkSettings") or {}
    snapshot = {
        "campaign": {
            "id": str(campaign.get("id") or ""),
            "name": campaign.get("name", ""),
            "status": campaign.get("status", ""),
            "channel": campaign.get("advertisingChannelType", ""),
            "budget_micros": _int(budget.get("amountMicros")),
            "start_date": campaign.get("startDateTime", ""),
            "end_date": campaign.get("endDateTime", ""),
            "target_google_search": bool(settings.get("targetGoogleSearch")),
            "target_search_network": bool(settings.get("targetSearchNetwork")),
            "target_content_network": bool(settings.get("targetContentNetwork")),
            "target_partner_search_network": bool(
                settings.get("targetPartnerSearchNetwork")),
        },
        "ad_groups": {},
        "keywords": [],
        "negatives": [],
        "geo": [],
        "languages": [],
        "ads": [],
        "assets": [],
    }
    group_rows = client.search(cid, AD_GROUP_QUERY % campaign_id,
                               login_customer_id=login_customer_id)
    group_names = {}
    group_bids = {}
    for row in group_rows:
        group = row.get("adGroup") or {}
        name = group.get("name")
        group_names[str(group.get("id"))] = name or ""
        if name:
            snapshot["ad_groups"][name] = {
                "status": group.get("status", ""),
                "cpc_bid_micros": _int(group.get("cpcBidMicros")),
            }
            group_bids[str(group.get("id"))] = _int(group.get("cpcBidMicros"))
    for row in client.search(cid, KEYWORD_QUERY % campaign_id,
                             login_customer_id=login_customer_id):
        group = row.get("adGroup") or {}
        criterion = row.get("adGroupCriterion") or {}
        keyword = criterion.get("keyword") or {}
        inherited = group_bids.get(str(group.get("id")))
        snapshot["keywords"].append({
            "ad_group": group_names.get(str(group.get("id")), group.get("name", "")),
            "text": keyword.get("text", ""),
            "match_type": keyword.get("matchType", ""),
            # A keyword without its own bid inherits the ad group's.
            "cpc_bid_micros": _int(criterion.get("cpcBidMicros")) or inherited,
            "status": criterion.get("status", ""),
        })
    for row in client.search(cid, NEGATIVE_QUERY % campaign_id,
                             login_customer_id=login_customer_id):
        criterion = row.get("campaignCriterion") or {}
        keyword = criterion.get("keyword") or {}
        snapshot["negatives"].append({"text": keyword.get("text", ""),
                                      "match_type": keyword.get("matchType", "")})
    for row in client.search(cid, GEO_QUERY % campaign_id,
                             login_customer_id=login_customer_id):
        criterion = row.get("campaignCriterion") or {}
        snapshot["geo"].append(
            str((criterion.get("location") or {}).get("geoTargetConstant") or ""))
    for row in client.search(cid, LANGUAGE_QUERY % campaign_id,
                             login_customer_id=login_customer_id):
        criterion = row.get("campaignCriterion") or {}
        snapshot["languages"].append(
            str((criterion.get("language") or {}).get("languageConstant") or ""))
    for row in client.search(cid, AD_QUERY % campaign_id,
                             login_customer_id=login_customer_id):
        group = row.get("adGroup") or {}
        ad_group_ad = row.get("adGroupAd") or {}
        ad = ad_group_ad.get("ad") or {}
        rsa = ad.get("responsiveSearchAd") or {}
        snapshot["ads"].append({
            "ad_group": group_names.get(str(group.get("id")), group.get("name", "")),
            "headlines": [item.get("text", "") for item in rsa.get("headlines") or []
                          if isinstance(item, dict)],
            "descriptions": [item.get("text", "") for item in rsa.get("descriptions") or []
                             if isinstance(item, dict)],
            "path1": rsa.get("path1", ""),
            "path2": rsa.get("path2", ""),
            "strength": ad_group_ad.get("adStrength", ""),
            "final_urls": list(ad.get("finalUrls") or []),
            "status": ad_group_ad.get("status", ""),
        })
    for row in client.search(cid, ASSET_QUERY % campaign_id,
                             login_customer_id=login_customer_id):
        wrapper = row.get("campaignAsset") or {}
        asset = row.get("asset") or {}
        link = asset.get("sitelinkAsset") or {}
        callout = asset.get("calloutAsset") or {}
        snippet = asset.get("structuredSnippetAsset") or {}
        snapshot["assets"].append({
            "field": str(wrapper.get("fieldType") or ""),
            "asset_type": str(asset.get("type") or ""),
            "text": str(link.get("linkText") or callout.get("calloutText") or ""),
            "description1": str(link.get("description1") or ""),
            "description2": str(link.get("description2") or ""),
            "header": str(snippet.get("header") or ""),
            "values": [str(value) for value in snippet.get("values") or []],
        })
    snapshot["assets"].sort(key=lambda item: (item["field"], item["text"]))
    snapshot["keywords"].sort(key=lambda item: (item["ad_group"], item["text"]))
    snapshot["negatives"].sort(key=lambda item: item["text"])
    snapshot["geo"] = sorted(snapshot["geo"])
    snapshot["languages"] = sorted(snapshot["languages"])
    snapshot["ads"].sort(key=lambda item: (item["ad_group"], item["headlines"],
                                           item["descriptions"]))
    return snapshot


def compare_snapshot(snapshot: dict, payload: dict) -> list:
    campaign = payload["campaign"]
    expected_bid = int(campaign["max_cpc_bid_vnd"]) * MICROS
    actual = snapshot["campaign"]
    differences = []

    def diff(field, expected, found):
        if expected != found:
            differences.append({"field": field, "expected": expected, "actual": found})

    diff("campaign.name", campaign["name"], actual.get("name"))
    diff("campaign.status", "PAUSED", actual.get("status"))
    diff("campaign.budget_micros", int(campaign["budget_amount_vnd"]) * MICROS,
         actual.get("budget_micros"))
    # Google may round a start that is already in the past to the creation moment,
    # so the date is the contract, not the minute.
    diff("campaign.start_date", campaign["start_date"],
         str(actual.get("start_date") or "")[:10])
    diff("campaign.end_date", campaign["end_date"],
         str(actual.get("end_date") or "")[:10])
    diff("campaign.target_google_search", True, actual.get("target_google_search"))
    diff("campaign.target_search_network", False, actual.get("target_search_network"))
    diff("campaign.target_content_network", False, actual.get("target_content_network"))
    diff("campaign.target_partner_search_network", False,
         actual.get("target_partner_search_network"))
    diff("campaign.geo", True, US_GEO in snapshot["geo"])
    diff("campaign.language", True, ENGLISH in snapshot["languages"])

    tiers = [group for group in payload["ad_groups"] if group.get("deployable")]
    expected_groups = {group["name"]: int(group["cpc_bid_vnd"]) * MICROS for group in tiers}
    diff("ad_groups.names", sorted(expected_groups), sorted(snapshot["ad_groups"]))
    for name, bid in expected_groups.items():
        found = snapshot["ad_groups"].get(name) or {}
        diff("ad_group." + name + ".status", "ENABLED", found.get("status"))
        diff("ad_group." + name + ".cpc_bid_micros", bid, found.get("cpc_bid_micros"))

    expected_keywords = sorted(
        (group["name"], keyword["text"], keyword["match_type"],
         int(group["cpc_bid_vnd"]) * MICROS)
        for group in tiers for keyword in group["keywords"])
    actual_keywords = sorted(
        (item["ad_group"], item["text"], item["match_type"], item["cpc_bid_micros"])
        for item in snapshot["keywords"])
    diff("keywords", expected_keywords, actual_keywords)

    expected_negatives = sorted((item, "PHRASE") for item in payload["negative_keywords"])
    actual_negatives = sorted((item["text"], item["match_type"])
                              for item in snapshot["negatives"])
    diff("negatives", expected_negatives, actual_negatives)

    expected_ads = sorted(
        (group["name"], tuple(sorted(rsa["headlines"])),
         tuple(sorted(rsa["descriptions"])), rsa.get("path1", ""), rsa.get("path2", ""),
         rsa["final_url"])
        for group in tiers for rsa in group["rsas"])
    actual_ads = sorted(
        (item["ad_group"], tuple(sorted(item["headlines"])),
         tuple(sorted(item["descriptions"])), item.get("path1", ""), item.get("path2", ""),
         (item["final_urls"][0] if item["final_urls"] else ""))
        for item in snapshot["ads"])
    diff("ads", expected_ads, actual_ads)

    assets = payload.get("assets") or {}
    if assets:
        expected_assets = (
            [("SITELINK", entry["text"], entry.get("description1", ""),
              entry.get("description2", "")) for entry in assets.get("sitelinks") or []]
            + [("CALLOUT", text, "", "") for text in assets.get("callouts") or []])
        if assets.get("snippets"):
            expected_assets.append(("STRUCTURED_SNIPPET", "Types", "",
                                    ",".join(assets["snippets"])))
        actual_assets = sorted(
            (item["field"], item["text"], item["description1"],
             (item["description2"] if item["field"] != "STRUCTURED_SNIPPET"
              else ",".join(item.get("values") or [])))
            for item in snapshot.get("assets") or []
            if item["field"] != "IMAGE")
        diff("assets", sorted(expected_assets), actual_assets)
        # Images are recorded in the blueprint but cannot be linked to a SEARCH
        # campaign in this API version, so they are not part of the read-back
        # contract.
    return differences[:50]


def validate_only(client, customer_id: str, operations: list,
                  login_customer_id=None) -> dict:
    data = client.mutate(customer_id, operations, login_customer_id=login_customer_id,
                         validate_only=True)
    return {"operations": len(operations),
            "request_id": getattr(client, "last_request_id", "") or "",
            "response_keys": sorted(data.keys()) if isinstance(data, dict) else []}


def _intent(conn, key):
    return conn.execute("SELECT * FROM deployment_intents WHERE intent_key=?",
                        (key,)).fetchone()


def _deployment(conn, key):
    return conn.execute("SELECT * FROM deployments WHERE intent_key=?",
                        (key,)).fetchone()


def _active_binding(conn, offer_version_id):
    return conn.execute(
        "SELECT * FROM campaign_bindings WHERE offer_version_id=?"
        " AND effective_to IS NULL", (offer_version_id,)).fetchone()


def _persist_pending(conn, key, customer, checksum):
    conn.execute(
        "INSERT INTO deployment_intents(intent_key, customer_id, environment,"
        " experiment, blueprint_checksum, request_id, state)"
        " VALUES(?,?,?,?,?,'','pending')"
        " ON CONFLICT(intent_key) DO UPDATE SET state='pending', request_id='',"
        " resolved_at=NULL",
        (key, customer, ENVIRONMENT, EXPERIMENT, checksum))


def _mark_intent(conn, key, state, request_id, at):
    conn.execute(
        "UPDATE deployment_intents SET state=?, request_id=?, resolved_at=? WHERE intent_key=?",
        (state, str(request_id or ""), at, key))


def _save_deployment(conn, key, customer, campaign_id, resource, operations, at):
    payload = store.canonical({"campaign": resource, "operations": operations})
    conn.execute(
        "INSERT INTO deployments(intent_key, customer_id, campaign_id,"
        " resource_names_json, state, updated_at) VALUES(?,?,?,?, 'staged', ?)"
        " ON CONFLICT(intent_key) DO UPDATE SET campaign_id=excluded.campaign_id,"
        " resource_names_json=excluded.resource_names_json, state='staged',"
        " updated_at=excluded.updated_at",
        (key, customer, campaign_id, payload, at))


def _bind(conn, customer, campaign_id, offer_version_id, at):
    existing = _active_binding(conn, offer_version_id)
    if existing is not None:
        if str(existing["campaign_id"]) == str(campaign_id):
            return dict(existing)
        raise DeployError("already_bound",
                          "Another campaign is already active for this offer version.",
                          exit_code=2)
    try:
        conn.execute(
            "INSERT INTO campaign_bindings(customer_id, campaign_id, offer_version_id,"
            " experiment, effective_from) VALUES(?,?,?,?,?)",
            (customer, campaign_id, offer_version_id, EXPERIMENT, at))
    except sqlite3.IntegrityError:
        raise DeployError("already_bound",
                          "Another campaign is already active for this offer version.",
                          exit_code=2) from None
    return dict(conn.execute(
        "SELECT * FROM campaign_bindings WHERE offer_version_id=?"
        " AND effective_to IS NULL", (offer_version_id,)).fetchone())


def _upsert_campaign_state(conn, customer, campaign_id, snapshot, bid_micros, at):
    campaign = snapshot["campaign"]
    conn.execute(
        "INSERT INTO campaign_state(customer_id, campaign_id, status, budget_micros,"
        " bid_micros, start_date, end_date, checked_at) VALUES(?,?,?,?,?,?,?,?)"
        " ON CONFLICT(customer_id, campaign_id) DO UPDATE SET status=excluded.status,"
        " budget_micros=excluded.budget_micros, bid_micros=excluded.bid_micros,"
        " start_date=excluded.start_date, end_date=excluded.end_date,"
        " checked_at=excluded.checked_at",
        (customer, campaign_id, campaign.get("status", ""),
         campaign.get("budget_micros"), bid_micros, campaign.get("start_date"),
         campaign.get("end_date"), at))


def readback(client, customer_id: str, campaign_id: str, payload: dict,
             login_customer_id=None) -> dict:
    snapshot = read_snapshot(client, customer_id, campaign_id,
                             login_customer_id=login_customer_id)
    differences = compare_snapshot(snapshot, payload)
    return {"campaign_id": campaign_id, "snapshot": snapshot,
            "matches": not differences, "differences": differences}


def _finalize(conn, client, payload, key, customer, campaign_id, resource,
              request_id, operations, login_customer_id, at):
    result = readback(client, customer, campaign_id, payload,
                      login_customer_id=login_customer_id)
    # The deployment row is written before the committed state so a crash
    # cannot leave a committed intent with no campaign record.
    _save_deployment(conn, key, customer, campaign_id, resource, operations, at)
    _mark_intent(conn, key, "committed", request_id, at)
    if not result["matches"]:
        return {"matches": False, "bound": False, "skipped": False,
                "needs_human": True, "reason": "readback_mismatch",
                "campaign_id": campaign_id, "intent_key": key,
                "differences": result["differences"]}
    binding = _bind(conn, customer, campaign_id,
                    payload["offer"]["offer_version_id"], at)
    _upsert_campaign_state(conn, customer, campaign_id, result["snapshot"],
                           int(payload["campaign"]["max_cpc_bid_vnd"]) * MICROS, at)
    return {"matches": True, "bound": True, "skipped": False, "needs_human": False,
            "campaign_id": campaign_id, "intent_key": key,
            "binding_id": binding.get("id"), "request_id": request_id,
            "differences": result["differences"]}


def stage(conn, client, blueprint_row: dict, *, customer_id: str,
          login_customer_id=None, commit: bool = False, now: str | None = None) -> dict:
    payload = blueprint_row["payload"]
    errors = blueprint.validate_payload(payload)
    if errors:
        raise DeployError("blueprint_invalid",
                          "Blueprint validation failed: "
                          + ", ".join(error["code"] for error in errors))
    customer = clean_customer_id(customer_id)
    offer_version_id = payload["offer"]["offer_version_id"]
    checksum = payload["checksum"]
    key = intent_key(customer, ENVIRONMENT, EXPERIMENT, checksum)

    binding = _active_binding(conn, offer_version_id)
    if binding is not None:
        return {"skipped": True, "commit": commit, "reason": "already_bound",
                "campaign_id": binding["campaign_id"], "intent_key": key,
                "binding_id": binding["id"]}

    intent = _intent(conn, key)
    if intent is not None and intent["state"] == "committed":
        deployment = _deployment(conn, key)
        return {"skipped": True, "commit": commit, "reason": "already_committed",
                "campaign_id": deployment["campaign_id"] if deployment else "",
                "intent_key": key}

    if intent is not None and intent["state"] in ("pending", "unknown"):
        found = find_campaigns_by_name(client, customer, payload["campaign"]["name"])
        if len(found) == 1:
            campaign_id = found[0]["id"]
            resource = _resource(customer, "campaigns", campaign_id)
            result = _finalize(conn, client, payload, key, customer, campaign_id,
                               resource, intent["request_id"], 0,
                               login_customer_id, now or now_iso())
            result.update({"reconciled": True, "intent_key": key})
            return result
        return {"needs_human": True, "commit": commit, "reason": "intent_unresolved",
                "intent_key": key, "campaigns": found,
                "next_action": "read the intent and the live campaign before retrying"}

    existing = find_campaigns_by_name(client, customer, payload["campaign"]["name"])
    if existing:
        return {"needs_human": True, "commit": commit,
                "reason": "campaign_name_exists", "intent_key": key,
                "campaigns": existing}

    operations = build_operations(payload, customer)
    validation = validate_only(client, customer, operations,
                               login_customer_id=login_customer_id)
    if not commit:
        return {"planned": True, "commit": False, "intent_key": key,
                "operations": len(operations),
                "request_id": validation["request_id"],
                "campaign": payload["campaign"]}

    _persist_pending(conn, key, customer, checksum)
    request_id, resource, reconciled = "", "", False
    try:
        data = client.mutate(customer, operations,
                             login_customer_id=login_customer_id,
                             validate_only=False)
        request_id = getattr(client, "last_request_id", "") or ""
        resource = campaign_resource_from_response(data)
        if not resource:
            found = find_campaigns_by_name(client, customer,
                                           payload["campaign"]["name"])
            if len(found) == 1:
                resource = _resource(customer, "campaigns", found[0]["id"])
            else:
                _mark_intent(conn, key, "unknown", request_id, now or now_iso())
                return {"needs_human": True, "commit": True,
                        "reason": "unknown_outcome", "intent_key": key}
    except api.Transient as exc:
        request_id = getattr(exc, "request_id", "") or ""
        found = find_campaigns_by_name(client, customer, payload["campaign"]["name"])
        if len(found) == 1:
            resource = _resource(customer, "campaigns", found[0]["id"])
            reconciled = True
        else:
            _mark_intent(conn, key, "unknown", request_id, now or now_iso())
            return {"needs_human": True, "commit": True,
                    "reason": "unknown_outcome", "intent_key": key,
                    "request_id": request_id}
    except api.AdsError as exc:
        _mark_intent(conn, key, "abandoned", getattr(exc, "request_id", ""),
                     now or now_iso())
        raise

    campaign_id = campaign_id_from_resource(resource)
    result = _finalize(conn, client, payload, key, customer, campaign_id, resource,
                       request_id, len(operations), login_customer_id,
                       now or now_iso())
    result["reconciled"] = reconciled
    result["intent_key"] = key
    return result


def adopt(conn, client, blueprint_row: dict, *, customer_id: str, campaign_id: str,
          login_customer_id=None, commit: bool = False, now: str | None = None) -> dict:
    """Finish a committed deployment whose read-back previously failed.

    A campaign can exist with a committed intent and no binding when the read-back
    raised after the mutate. Adoption re-reads the live campaign, refuses to bind
    if it does not match the blueprint, and only then writes the binding.
    """
    payload = blueprint_row["payload"]
    errors = blueprint.validate_payload(payload)
    if errors:
        raise DeployError("blueprint_invalid",
                          "Blueprint validation failed: "
                          + ", ".join(error["code"] for error in errors))
    customer = clean_customer_id(customer_id)
    key = intent_key(customer, ENVIRONMENT, EXPERIMENT, payload["checksum"])
    intent = _intent(conn, key)
    if intent is None:
        raise DeployError("intent_missing",
                          "No deployment intent exists for this blueprint.",
                          exit_code=2)
    if not CAMPAIGN_ID.fullmatch(str(campaign_id)):
        raise DeployError("campaign_id_invalid", "Campaign id must be digits.")
    snapshot = read_snapshot(client, customer, str(campaign_id), login_customer_id)
    differences = compare_snapshot(snapshot, payload)
    if not commit:
        return {"planned": True, "matches": not differences,
                "differences": differences, "campaign_id": str(campaign_id)}
    if differences:
        return {"needs_human": True, "matches": False, "differences": differences,
                "campaign_id": str(campaign_id),
                "reason": "readback_mismatch"}
    result = _finalize(conn, client, payload, key, customer, str(campaign_id),
                       _resource(customer, "campaigns", str(campaign_id)),
                       intent["request_id"] or "", 0, login_customer_id,
                       now or now_iso())
    result["adopted"] = True
    result["intent_key"] = key
    return result


def release(conn, client, *, customer_id: str, campaign_id: str, reason: str,
            login_customer_id=None, commit: bool = False,
            now: str | None = None) -> dict:
    """Retire a binding after the live campaign is verified stopped.

    A binding is the promise that this offer version is served by this campaign.
    Retiring it is only safe when the campaign is no longer ENABLED, so the live
    status is read first and a mismatch refuses.
    """
    customer = clean_customer_id(customer_id)
    if not CAMPAIGN_ID.fullmatch(str(campaign_id)):
        raise DeployError("campaign_id_invalid", "Campaign id must be digits.")
    row = conn.execute(
        "SELECT * FROM campaign_bindings WHERE customer_id=? AND campaign_id=?"
        " AND effective_to IS NULL", (customer, str(campaign_id))).fetchone()
    if row is None:
        raise DeployError("not_bound", "No active binding for campaign " + str(campaign_id),
                          exit_code=2)
    status = ""
    rows = client.search(customer, "SELECT campaign.id, campaign.status FROM campaign"
                                   " WHERE campaign.id = " + str(campaign_id),
                         login_customer_id=login_customer_id)
    if rows:
        status = str((rows[0].get("campaign") or {}).get("status") or "")
    if status == "ENABLED":
        raise DeployError("campaign_enabled",
                          "Pause the campaign before retiring its binding.", exit_code=2)
    stamp = now or now_iso()
    if commit:
        conn.execute("UPDATE campaign_bindings SET effective_to=? WHERE id=?",
                     (stamp, row["id"]))
    return {"planned": not commit, "released": bool(commit), "binding_id": row["id"],
            "campaign_id": str(campaign_id), "status": status, "reason": reason,
            "effective_to": stamp if commit else None}


def find_campaign_id_for_blueprint(conn, blueprint_row: dict):
    offer_version_id = blueprint_row["payload"]["offer"]["offer_version_id"]
    binding = _active_binding(conn, offer_version_id)
    if binding is None:
        raise DeployError("not_bound",
                          "No active campaign binding exists for this blueprint.",
                          exit_code=2)
    return binding["campaign_id"]
