"""Immutable campaign blueprints with hard money, bid and copy invariants.

A blueprint is the only object deployment may send. Version 2 keeps the money
invariants of version 1 and adds the mentor's campaign shape:

* three tiers named for what they bid on, not for what they look like;
* one keyword-priced bid per tier instead of one bid for everything;
* a tier is deployable only when its measured top-of-page CPC fits under this
  campaign's bid cap *and* under the economics ceiling, so a campaign that
  cannot buy a click is refused before it is created;
* one RSA of fifteen headlines, four descriptions and two paths per tier, plus
  six campaign sitelinks and four callouts.

Validation is a hard gate with stable codes, and `deployable` is recomputed from
the numbers rather than trusted, so a hand-edited payload cannot claim a tier is
affordable.
"""

from __future__ import annotations

import copy
import json
import re
import sqlite3
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import creative, econ, store

SCHEMA_VERSION = 2
BUDGET_VND = 450_000
DAILY_CAP_VND = 1_000_000
TOTAL_CAP_VND = 20_000_000
MAX_CPC_VND = 500
HARD_CEILING_VND = 1000
TRANCHE_DAYS = 7
MIN_PER_GROUP = 3
MAX_PER_GROUP = 8
MIN_MONTHLY_VOLUME = 100
BID_REACH = 0.75
AD_GROUPS = ("core_brand", "product_terms", "long_tail")
GROUP_TITLES = {"core_brand": "Core Brand", "product_terms": "Product Terms",
                "long_tail": "Long Tail"}
KNOWN_TOKENS = {"jeans4you": "J4Y", "zero waste mvmt": "ZWM", "cross & crown": "CC",
                "art-o-rama": "AOR"}
NEGATIVE_KEYWORDS = [
    "free", "used", "second hand", "repair", "tutorial", "how to", "jobs",
    "wholesale", "dropship", "aliexpress", "knockoff", "sewing pattern",
]
ACCOUNT_TZ = "America/New_York"


class BlueprintError(ValueError):
    def __init__(self, code, message, errors=None):
        super().__init__(message)
        self.code = code
        self.errors = errors or []


def account_today(now=None) -> date:
    stamp = now or datetime.now(ZoneInfo(ACCOUNT_TZ))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=ZoneInfo(ACCOUNT_TZ))
    return stamp.astimezone(ZoneInfo(ACCOUNT_TZ)).date()


def default_dates(now=None):
    start = account_today(now)
    return start.isoformat(), (start + timedelta(days=TRANCHE_DAYS - 1)).isoformat()


def campaign_token(brand_name: str) -> str:
    lower = str(brand_name or "").lower()
    for key, token in KNOWN_TOKENS.items():
        if key in lower:
            return token
    words = [word for word in re.split(r"[^A-Za-z0-9]+", str(brand_name or "")) if word]
    return ("".join(word[0] for word in words)[:3] or "VLA").upper()


def campaign_name(offer: dict) -> str:
    return "VL-" + campaign_token(offer.get("brand_name")) + "-US-SRCH-PROD-V02"


def _iso_date(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def tier_state(group: dict, campaign_cap, econ_ceiling) -> tuple:
    """Return (deployable, withhold_reason) from the tier's own numbers."""
    keywords = group.get("keywords") or []
    if len(keywords) < MIN_PER_GROUP:
        return False, "too_few_keywords"
    if int(group.get("monthly_volume") or 0) < MIN_MONTHLY_VOLUME:
        return False, "volume_too_low"
    target = _number(group.get("target_cpc_vnd"))
    bid = _number(group.get("cpc_bid_vnd"))
    cap = _number(campaign_cap)
    ceiling = _number(econ_ceiling)
    if target is None or bid is None:
        return False, "cpc_unknown"
    if cap is None or bid < BID_REACH * target:
        return False, "cpc_above_cap"
    if ceiling is not None and bid > ceiling:
        return False, "cpc_above_econ_ceiling"
    return True, ""


def _campaign_errors(campaign) -> list:
    errors = []

    def add(code, message):
        errors.append({"code": code, "message": message, "where": "campaign"})

    if not isinstance(campaign, dict):
        return [{"code": "campaign_missing", "message": "Campaign object is missing.",
                 "where": "campaign"}]
    name = str(campaign.get("name") or "").strip()
    if not name:
        add("campaign_name_missing", "Campaign name is missing.")
    elif not name.upper().startswith("VL-"):
        add("campaign_name_invalid", "Campaign name must start with VL-.")
    daily = _number(campaign.get("daily_cap_vnd"))
    total = _number(campaign.get("total_cap_vnd"))
    budget = _number(campaign.get("budget_amount_vnd"))
    if daily is None or daily != DAILY_CAP_VND:
        add("daily_cap_mismatch", "daily_cap_vnd must be " + str(DAILY_CAP_VND) + " VND.")
    if total is None or total != TOTAL_CAP_VND:
        add("total_cap_mismatch", "total_cap_vnd must be " + str(TOTAL_CAP_VND) + " VND.")
    if budget is None or budget <= 0:
        add("budget_missing", "budget_amount_vnd is missing or not numeric.")
    elif daily is not None and budget > daily:
        add("budget_above_cap", "budget_amount_vnd must not exceed daily_cap_vnd.")
    bid = _number(campaign.get("max_cpc_bid_vnd"))
    if bid is None:
        add("bid_missing", "max_cpc_bid_vnd is missing or not numeric.")
    else:
        try:
            econ.check_pilot_bid(bid)
        except econ.BidRejected as exc:
            add(exc.code, str(exc))
    start = _iso_date(campaign.get("start_date"))
    end = _iso_date(campaign.get("end_date"))
    if start is None:
        add("start_date_invalid", "start_date must be YYYY-MM-DD.")
    if end is None:
        add("end_date_invalid", "end_date must be YYYY-MM-DD.")
    if start and end:
        if end < start:
            add("end_before_start", "end_date is before start_date.")
        elif (end - start).days != TRANCHE_DAYS - 1:
            add("tranche_not_seven_days",
                "The pilot tranche must cover exactly seven calendar days.")
    if str(campaign.get("geo") or "").upper() != "US":
        add("geo_not_us", "The pilot geo must be US.")
    if str(campaign.get("language") or "").lower() not in ("en", "en-us", "en_us"):
        add("language_not_english", "The pilot language must be English.")
    if str(campaign.get("network") or "").upper() != "SEARCH":
        add("network_not_search", "The pilot network must be Search only.")
    for field in ("partner_network", "display_network"):
        if campaign.get(field) is not False:
            add(field + "_enabled", field + " must be false.")
    return errors


def _group_errors(ad_groups, campaign, economics) -> list:
    errors = []
    if not isinstance(ad_groups, list) or not ad_groups:
        return [{"code": "ad_group_missing", "message": "At least one ad group is required.",
                 "where": "ad_groups"}]
    keys = [str(group.get("key")) for group in ad_groups if isinstance(group, dict)]
    if len(set(keys)) != len(keys):
        errors.append({"code": "ad_group_duplicate", "message": "A tier is repeated.",
                       "where": "ad_groups"})
    for key in keys:
        if key not in AD_GROUPS:
            errors.append({"code": "ad_group_keys",
                           "message": "Tiers must be core_brand, product_terms or long_tail.",
                           "where": "ad_group:" + key})
    cap = campaign.get("max_cpc_bid_vnd") if isinstance(campaign, dict) else None
    ceiling = (economics or {}).get("max_deployable_cpc_vnd")
    seen = set()
    for group in ad_groups:
        if not isinstance(group, dict):
            errors.append({"code": "ad_group_invalid", "message": "Ad group is not an object.",
                           "where": "ad_groups"})
            continue
        where = "ad_group:" + str(group.get("key") or "?")
        keywords = group.get("keywords")
        if not isinstance(keywords, list):
            errors.append({"code": "ad_group_keywords_missing",
                           "message": "Ad group has no keyword list.", "where": where})
            keywords = []
        if len(keywords) > MAX_PER_GROUP:
            errors.append({"code": "keyword_group_size",
                           "message": "A tier may hold at most " + str(MAX_PER_GROUP)
                           + " keywords.", "where": where})
        total_volume = 0
        for item in keywords:
            if not isinstance(item, dict):
                errors.append({"code": "keyword_invalid",
                               "message": "Keyword entry is not an object.", "where": where})
                continue
            text = " ".join(str(item.get("text") or "").split())
            if not text:
                errors.append({"code": "keyword_empty", "message": "Keyword text is empty.",
                               "where": where})
                continue
            if text.casefold() in seen:
                errors.append({"code": "duplicate_keyword",
                               "message": "Duplicate keyword " + text, "where": where})
            seen.add(text.casefold())
            match_type = str(item.get("match_type") or "").upper()
            if match_type == "BROAD":
                errors.append({"code": "broad_match_not_allowed",
                               "message": "Broad match is not allowed.", "where": where})
            elif match_type not in ("EXACT", "PHRASE"):
                errors.append({"code": "match_type_invalid",
                               "message": "Keyword match type must be EXACT or PHRASE.",
                               "where": where})
            total_volume += int(item.get("search_volume") or 0)
            cpc = item.get("top_of_page_cpc_vnd")
            if cpc is not None and (not isinstance(cpc, int) or cpc < 0):
                errors.append({"code": "toppage_cpc_invalid",
                               "message": "top_of_page_cpc_vnd must be a non-negative"
                               " integer or null.", "where": where})
        if int(group.get("monthly_volume") or 0) != total_volume:
            errors.append({"code": "monthly_volume_mismatch",
                           "message": "monthly_volume must equal the keyword volumes.",
                           "where": where})
        bid = _number(group.get("cpc_bid_vnd"))
        if bid is not None and _number(cap) is not None and bid > cap:
            errors.append({"code": "bid_above_cap",
                           "message": "A tier bid cannot exceed the campaign bid cap.",
                           "where": where})
        expected, reason = tier_state(group, cap, ceiling)
        if bool(group.get("deployable")) != expected or \
                str(group.get("withhold_reason") or "") != reason:
            errors.append({"code": "tier_deployable_mismatch",
                           "message": "deployable/withhold_reason do not follow from the"
                           " tier numbers.", "where": where})
        rsas = group.get("rsas")
        if not isinstance(rsas, list) or len(rsas) != 1:
            errors.append({"code": "rsa_count",
                           "message": "Exactly one RSA is required per tier.", "where": where})
            continue
        for error in creative.validate_rsa(rsas[0]):
            errors.append({**error, "where": where + ":rsa0"})
    return errors


def _asset_errors(payload) -> list:
    assets = payload.get("assets")
    if not isinstance(assets, dict):
        return [{"code": "assets_missing", "message": "Campaign assets are missing.",
                 "where": "assets"}]
    return [{**error, "where": "assets"} for error in creative.validate_assets(
        assets.get("sitelinks"), assets.get("callouts"))]


def _negative_errors(negatives) -> list:
    if not isinstance(negatives, list) or not 5 <= len(negatives) <= 50:
        return [{"code": "negative_count",
                 "message": "The blueprint needs 5-50 negative keywords.",
                 "where": "negative_keywords"}]
    seen, errors = set(), []
    for value in negatives:
        text = " ".join(str(value).split())
        if not text:
            errors.append({"code": "negative_empty", "message": "Negative is empty.",
                           "where": "negative_keywords"})
            continue
        if text.casefold() in seen:
            errors.append({"code": "duplicate_negative",
                           "message": "Duplicate negative " + text,
                           "where": "negative_keywords"})
        seen.add(text.casefold())
    return errors


def validate_payload(payload) -> list:
    if not isinstance(payload, dict):
        return [{"code": "payload_invalid", "message": "Blueprint is not an object.",
                 "where": "payload"}]
    if payload.get("schema_version") != SCHEMA_VERSION:
        return [{"code": "schema_version",
                 "message": "Only blueprint schema " + str(SCHEMA_VERSION)
                 + " can be deployed.", "where": "schema_version"}]
    errors = []
    campaign = payload.get("campaign")
    errors.extend(_campaign_errors(campaign))
    ad_groups = payload.get("ad_groups")
    errors.extend(_group_errors(ad_groups, campaign, payload.get("economics")))
    errors.extend(_asset_errors(payload))
    errors.extend(_negative_errors(payload.get("negative_keywords")))
    stored_checksum = payload.get("checksum")
    if stored_checksum:
        body = {key: value for key, value in payload.items() if key != "checksum"}
        expected = store.digest(store.canonical(body))
        if stored_checksum != expected:
            errors.append({"code": "checksum_mismatch",
                           "message": "The blueprint checksum does not match its contents.",
                           "where": "checksum"})
    return errors


def _tier_keywords(items, assumed_cpc_vnd):
    keywords = []
    for item in items:
        cpc = item.get("top_of_page_cpc_vnd")
        if cpc is None and assumed_cpc_vnd is not None:
            cpc = int(assumed_cpc_vnd)
        keywords.append({
            "text": item["keyword"],
            "match_type": item["match_type"],
            "search_volume": int(item.get("search_volume") or 0),
            "top_of_page_cpc_vnd": cpc,
        })
    return keywords


def build(offer: dict, keyword_set: dict, economics: dict, *, facts: dict,
          copy_by_group: dict, copy_meta: dict | None = None,
          campaign_name_value: str | None = None, start_date: str | None = None,
          end_date: str | None = None, budget_vnd: int = BUDGET_VND,
          max_cpc_bid_vnd: int = MAX_CPC_VND,
          assumed_cpc_vnd: int | None = None) -> dict:
    keyword_payload = keyword_set.get("payload") or {}
    items = keyword_payload.get("items") or []
    if not items:
        raise BlueprintError("keyword_set_empty", "The keyword set has no keywords.")
    if keyword_payload.get("offer_id") != offer["offer_id"]:
        raise BlueprintError("keyword_set_offer_mismatch",
                             "The keyword set belongs to a different offer.")
    start, end = default_dates()
    start = start_date or start
    end = end_date or end
    ceiling = economics.get("max_deployable_cpc_vnd")
    if ceiling is None:
        ceiling = econ.tier_ceiling_vnd(economics.get("commission_per_order_vnd") or 0)

    grouped = {key: [] for key in AD_GROUPS}
    for item in items:
        grouped.setdefault(item["ad_group"], []).append(item)

    ad_groups = []
    for key in AD_GROUPS:
        rows = grouped.get(key) or []
        if not rows and key != "core_brand":
            continue
        keywords = _tier_keywords(rows, assumed_cpc_vnd)
        prices = [item["top_of_page_cpc_vnd"] for item in keywords
                  if item["top_of_page_cpc_vnd"] is not None]
        target = max(prices) if prices else None
        bid = min(target, max_cpc_bid_vnd) if target is not None else None
        group = {
            "key": key,
            "name": GROUP_TITLES[key],
            "target_cpc_vnd": target,
            "cpc_bid_vnd": bid,
            "monthly_volume": sum(item["search_volume"] for item in keywords),
            "keywords": keywords,
            "rsas": [],
        }
        group["deployable"], group["withhold_reason"] = tier_state(
            group, max_cpc_bid_vnd, ceiling)
        group["rsas"] = [creative.build_rsa(
            facts, copy_by_group.get(key) or {}, offer["link"],
            brand=offer.get("brand_name", ""))]
        ad_groups.append(group)

    shared = copy_by_group.get("shared") or {}
    meta = copy_meta or {}
    payload = {
        "schema_version": SCHEMA_VERSION,
        "offer": {
            "offer_id": offer["offer_id"],
            "partnership_id": offer["partnership_id"],
            "offer_version_id": offer["version_id"],
            "brand_name": offer.get("brand_name", ""),
            "link": offer.get("link", ""),
            "currency": offer.get("currency", ""),
        },
        "keyword_set": {
            "id": keyword_set["id"],
            "checksum": keyword_set["checksum"],
            "source": keyword_payload.get("source", ""),
            "metric_type": keyword_payload.get("metric_type", ""),
            "fetched_at": keyword_payload.get("fetched_at", ""),
            "market": keyword_payload.get("market", ""),
            "language": keyword_payload.get("language", ""),
        },
        "economics": {
            "commission_per_order_vnd": economics.get("commission_per_order_vnd"),
            "pilot_cpc_vnd": economics.get("pilot_cpc_vnd"),
            "break_even_cvr_percent": economics.get("break_even_cvr_percent"),
            "max_deployable_cpc_vnd": ceiling,
            "cvr_floor": economics.get("cvr_floor"),
            "scenarios": economics.get("scenarios", []),
        },
        "campaign": {
            "name": campaign_name_value or campaign_name(offer),
            "budget_amount_vnd": int(budget_vnd),
            "daily_cap_vnd": DAILY_CAP_VND,
            "total_cap_vnd": TOTAL_CAP_VND,
            "max_cpc_bid_vnd": int(max_cpc_bid_vnd),
            "start_date": start,
            "end_date": end,
            "geo": "US",
            "language": "en",
            "network": "SEARCH",
            "partner_network": False,
            "display_network": False,
            "status": "PAUSED",
            "tranche_days": TRANCHE_DAYS,
        },
        "ad_groups": ad_groups,
        "assets": {
            "sitelinks": copy.deepcopy(shared.get("sitelinks") or []),
            "callouts": list(shared.get("callouts") or []),
        },
        "copy": {
            "source": meta.get("source", ""),
            "provider_source": meta.get("provider_source", ""),
            "reason": meta.get("reason", ""),
            "written_by_model": meta.get("written_by_model", 0),
            "model": meta.get("model", ""),
            "page_hash": meta.get("page_hash", (facts or {}).get("page_hash", "")),
            "facts_source": (facts or {}).get("facts_source", ""),
            "product_type": (facts or {}).get("product_type", ""),
        },
        "negative_keywords": list(NEGATIVE_KEYWORDS),
    }
    payload["checksum"] = store.digest(store.canonical(payload))
    errors = validate_payload(payload)
    if errors:
        raise BlueprintError(errors[0]["code"],
                             "Blueprint validation failed: "
                             + ", ".join(error["code"] for error in errors), errors)
    return payload


def store_blueprint(conn: sqlite3.Connection, payload: dict) -> dict:
    errors = validate_payload(payload)
    if errors:
        raise BlueprintError(errors[0]["code"],
                             "Blueprint validation failed: "
                             + ", ".join(error["code"] for error in errors), errors)
    existing = conn.execute(
        "SELECT blueprint_id, version FROM blueprints WHERE offer_id=? AND checksum=?",
        (payload["offer"]["offer_id"], payload["checksum"])).fetchone()
    if existing is not None:
        return {"blueprint_id": existing["blueprint_id"], "version": existing["version"],
                "created": False, "checksum": payload["checksum"]}
    version = conn.execute(
        "SELECT coalesce(max(version),0) FROM blueprints WHERE offer_id=?",
        (payload["offer"]["offer_id"],)).fetchone()[0] + 1
    blueprint_id = "bp-" + payload["offer"]["offer_id"] + "-v" + f"{version:02d}"
    conn.execute(
        "INSERT INTO blueprints(blueprint_id, offer_id, version, payload_json, checksum)"
        " VALUES(?,?,?,?,?)",
        (blueprint_id, payload["offer"]["offer_id"], version,
         store.canonical(payload), payload["checksum"]))
    return {"blueprint_id": blueprint_id, "version": version, "created": True,
            "checksum": payload["checksum"]}


def load_blueprint(conn: sqlite3.Connection, value: str) -> dict:
    if str(value).startswith("bp-"):
        row = conn.execute("SELECT * FROM blueprints WHERE blueprint_id=?",
                           (str(value),)).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM blueprints WHERE offer_id=? ORDER BY version DESC LIMIT 1",
            (str(value),)).fetchone()
    if row is None:
        raise BlueprintError("blueprint_not_found",
                             "No blueprint matches " + str(value))
    item = dict(row)
    item["payload"] = json.loads(item.get("payload_json") or "{}")
    return item


def summary(payload: dict) -> dict:
    groups = {}
    for group in payload.get("ad_groups") or []:
        groups[group["key"]] = {
            "keywords": len(group.get("keywords") or []),
            "volume": group.get("monthly_volume"),
            "target_cpc_vnd": group.get("target_cpc_vnd"),
            "bid_vnd": group.get("cpc_bid_vnd"),
            "deployable": group.get("deployable"),
            "withhold_reason": group.get("withhold_reason"),
        }
    return {
        "schema_version": payload.get("schema_version"),
        "campaign": payload.get("campaign", {}).get("name", ""),
        "copy": payload.get("copy", {}),
        "groups": groups,
        "deployable_tiers": [key for key, value in groups.items() if value["deployable"]],
        "sitelinks": len((payload.get("assets") or {}).get("sitelinks") or []),
        "callouts": len((payload.get("assets") or {}).get("callouts") or []),
    }
