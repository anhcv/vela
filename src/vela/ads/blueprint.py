"""Immutable campaign blueprints with hard money and copy invariants.

A blueprint is the only object P3 may deploy. It is PAUSED by construction, uses
the 500 VND pilot bid, the 450,000 VND/day budget inside the 1,000,000 VND daily
cap, a seven-calendar-day tranche, three ad groups, 40-60 exact/phrase keywords
and two valid RSAs per group. Validation is a hard gate with stable codes; the
1,000 VND ceiling and the 500 VND pilot maximum are separate refusals.
"""

from __future__ import annotations

import copy
import json
import re
import sqlite3
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import creative, econ, store

BUDGET_VND = 450_000
DAILY_CAP_VND = 1_000_000
TOTAL_CAP_VND = 20_000_000
MAX_CPC_VND = 500
HARD_CEILING_VND = 1000
TRANCHE_DAYS = 7
MIN_KEYWORDS = 40
MAX_KEYWORDS = 60
AD_GROUPS = ("product", "category", "long_tail")
GROUP_TITLES = {"product": "Product", "category": "Category",
                "long_tail": "Long Tail"}
KNOWN_TOKENS = {"jeans4you": "J4Y", "zero waste mvmt": "ZWM", "cross & crown": "CC"}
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
    return "VL-" + campaign_token(offer.get("brand_name")) + "-US-SRCH-PROD-V01"


def _iso_date(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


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
    for field, expected, code in (
            ("budget_amount_vnd", BUDGET_VND, "budget_mismatch"),
            ("daily_cap_vnd", DAILY_CAP_VND, "daily_cap_mismatch"),
            ("total_cap_vnd", TOTAL_CAP_VND, "total_cap_mismatch")):
        value = _number(campaign.get(field))
        if value is None:
            add(field + "_missing", field + " is missing or not numeric.")
        elif value != expected:
            add(code, field + " must be " + str(expected) + " VND.")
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


def _keyword_errors(ad_groups) -> list:
    errors = []
    if not isinstance(ad_groups, list) or len(ad_groups) != len(AD_GROUPS):
        return [{"code": "ad_group_count",
                 "message": "Exactly three ad groups are required.",
                 "where": "ad_groups"}]
    keys = {str(group.get("key")) for group in ad_groups if isinstance(group, dict)}
    if keys != set(AD_GROUPS):
        return [{"code": "ad_group_keys",
                 "message": "Ad groups must be product, category and long_tail.",
                 "where": "ad_groups"}]
    seen = set()
    total = 0
    for group in ad_groups:
        where = "ad_group:" + str(group.get("key") if isinstance(group, dict) else "?")
        if not isinstance(group, dict):
            errors.append({"code": "ad_group_invalid", "message": "Ad group is not an object.",
                           "where": where})
            continue
        keywords = group.get("keywords")
        if not isinstance(keywords, list) or not keywords:
            errors.append({"code": "ad_group_keywords_missing",
                           "message": "Ad group has no keywords.", "where": where})
            continue
        total += len(keywords)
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
    if total < MIN_KEYWORDS or total > MAX_KEYWORDS:
        errors.append({"code": "keyword_count_out_of_range",
                       "message": "The blueprint needs 40-60 keywords; found "
                       + str(total) + ".", "where": "ad_groups"})
    return errors


def _creative_errors(ad_groups) -> list:
    errors = []
    for group in ad_groups if isinstance(ad_groups, list) else []:
        if not isinstance(group, dict):
            continue
        where = "ad_group:" + str(group.get("key") or "?")
        rsas = group.get("rsas")
        if not isinstance(rsas, list) or len(rsas) != 2:
            errors.append({"code": "rsa_count",
                           "message": "Exactly two RSAs are required per ad group.",
                           "where": where})
            continue
        for index, rsa in enumerate(rsas):
            for error in creative.validate_rsa(rsa):
                errors.append({**error, "where": where + ":rsa" + str(index)})
    return errors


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
    errors = []
    errors.extend(_campaign_errors(payload.get("campaign")))
    ad_groups = payload.get("ad_groups")
    errors.extend(_keyword_errors(ad_groups))
    errors.extend(_creative_errors(ad_groups))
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


def build(offer: dict, keyword_set: dict, economics: dict, *,
          campaign_name_value: str | None = None, start_date: str | None = None,
          end_date: str | None = None, category: str = "Denim") -> dict:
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
    rsas = creative.build_rsas(offer, category=category)
    grouped = {key: [] for key in AD_GROUPS}
    for item in items:
        grouped.setdefault(item["ad_group"], []).append({
            "text": item["keyword"],
            "match_type": item["match_type"],
            "search_volume": item.get("search_volume"),
        })
    ad_groups = []
    for key in AD_GROUPS:
        ad_groups.append({
            "key": key,
            "name": GROUP_TITLES[key],
            "keywords": grouped.get(key, []),
            "negative_keywords": list(NEGATIVE_KEYWORDS),
            "rsas": [copy.deepcopy(rsa) for rsa in rsas],
        })
    payload = {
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
            "scenarios": economics.get("scenarios", []),
        },
        "campaign": {
            "name": campaign_name_value or campaign_name(offer),
            "budget_amount_vnd": BUDGET_VND,
            "daily_cap_vnd": DAILY_CAP_VND,
            "total_cap_vnd": TOTAL_CAP_VND,
            "max_cpc_bid_vnd": MAX_CPC_VND,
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
