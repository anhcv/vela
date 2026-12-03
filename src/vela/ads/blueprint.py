"""Immutable brand campaign blueprints with hard money, bid and copy invariants.

Version 3 is brand-only, because that is the only shape the economics survive: the
campaign bids on the domain, the short domain, the brand and the brand's product
words, and never on a generic query. One ad group, at most fifteen keywords, one
RSA whose headlines carry those keywords, four descriptions that all name the
brand, six sitelinks, four callouts, and whatever snippets and image the page
gave us.

The bid comes from the *low* end of the planner's top-of-page range, not the high
end: the high end is what a national retailer pays for the same string, and the
brand owner should not fight that auction. When the planner has no estimate at
all, the tier bids a floor and says so (`cpc_source: "assumed_floor"`).

Validation is a hard gate with stable codes. `deployable` is recomputed from the
numbers rather than trusted, so a hand-edited payload cannot claim a tier is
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

SCHEMA_VERSION = 3
MODE = "brand"
BUDGET_VND = 50_000
DAILY_CAP_VND = 1_000_000
TOTAL_CAP_VND = 20_000_000
BID_CAP_VND = 500
BRAND_BID_CAP_VND = 3_000
# An exploration campaign is bounded by its budget, not by a CPC ceiling: the
# worst case is the daily budget times the tranche. These two numbers are the
# only hard limits left.
EXPLORE_BID_CAP_VND = 20_000
EXPLORE_DAILY_CAP_VND = 100_000
# A campaign that buys fewer than this many clicks a day cannot be learned from.
MIN_EXPLORE_DAILY_CLICKS = 3
FLOOR_CPC_VND = 300
HARD_CEILING_VND = 1000
TRANCHE_DAYS = 7
MIN_KEYWORDS = 3
MAX_KEYWORDS = 15
MIN_BRAND_VOLUME = 10
REFERENCE_TOLERANCE = 2.0
BRAND_CVR_FLOOR = 0.03
AD_GROUP = "core_brand"
GROUP_TITLE = "Brand"
KNOWN_TOKENS = {"jeans4you": "J4Y", "zero waste mvmt": "ZWM", "cross & crown": "CC",
                "art-o-rama": "AOR", "art o rama": "AOR", "taylor mafia": "TMS"}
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
    initials = "".join(word[0] for word in words)
    if len(initials) >= 3:
        return initials[:3].upper()
    # A single-word brand would otherwise reduce to one letter and two campaigns
    # could collide; keep the initial and take the word's consonants.
    main = re.sub(r"[^A-Za-z]", "", words[0] if words else "").upper()
    extra = "".join(letter for letter in main[1:] if letter not in "AEIOU")
    return (initials + extra)[:3].upper() or "VLA"


def campaign_name(offer: dict) -> str:
    return "VL-" + campaign_token(offer.get("brand_name")) + "-US-SRCH-BRAND-V03"


def _iso_date(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def bid_for(market_low, econ_ceiling, cap, floor=300) -> tuple:
    """Return (bid, cpc_source, delivery_gap).

    The bid never exceeds what the economics allow, so the campaign can be beaten
    on price but never overpay: when the ceiling is below the market the bid sits
    at the ceiling and *delivery* is what suffers, which is a measured risk rather
    than an unbounded one.
    """
    floor = int(floor)
    if market_low is None:
        bid = min(int(cap), floor)
        return bid, "assumed_floor", None
    target = max(floor, int(market_low))
    limite = [int(cap)]
    if econ_ceiling:
        limite.append(int(econ_ceiling))
    bid = min([target] + limite)
    gap = round((int(market_low) - bid) / int(market_low), 3) if market_low else None
    return bid, "measured_low", gap


def tier_state(group: dict, campaign: dict, econ_ceiling) -> tuple:
    """Return (deployable, withhold_reason) from the tier's own numbers."""
    keywords = group.get("keywords") or []
    if len(keywords) < MIN_KEYWORDS:
        return False, "too_few_keywords"
    if len(keywords) > MAX_KEYWORDS:
        return False, "too_many_keywords"
    if int(group.get("monthly_volume") or 0) < MIN_BRAND_VOLUME:
        return False, "volume_too_low"
    bid = _number(group.get("cpc_bid_vnd"))
    if bid is None:
        return False, "cpc_unknown"
    if bid < FLOOR_CPC_VND:
        return False, "bid_below_floor"
    cap = _number((campaign or {}).get(
        "brand_bid_cap_vnd")) or EXPLORE_BID_CAP_VND
    if bid > (EXPLORE_BID_CAP_VND if (campaign or {}).get("explore") else cap):
        return False, "bid_above_cap"
    ceiling = _number(econ_ceiling)
    if ceiling is not None and bid > ceiling:
        return False, "cpc_above_econ_ceiling"
    budget = _number((campaign or {}).get("budget_amount_vnd")) or 0
    if bid > 0 and budget and budget / bid < MIN_EXPLORE_DAILY_CLICKS:
        return False, "budget_too_small_for_cpc"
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
    explore = bool(campaign.get("explore"))
    cap = _number(campaign.get("brand_bid_cap_vnd"))
    cap_limit = EXPLORE_BID_CAP_VND if explore else BRAND_BID_CAP_VND
    if cap is None or not 0 < cap <= cap_limit:
        add("brand_bid_cap_invalid",
            "brand_bid_cap_vnd must be between 1 and " + str(cap_limit) + " VND.")
    if explore and (budget is None or budget > EXPLORE_DAILY_CAP_VND):
        add("explore_budget_too_high",
            "An exploration campaign must stay at or below "
            + str(EXPLORE_DAILY_CAP_VND) + " VND per day.")
    if _number(campaign.get("max_cpc_bid_vnd")) is None:
        add("bid_missing", "max_cpc_bid_vnd is missing or not numeric.")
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
    if not isinstance(ad_groups, list) or len(ad_groups) != 1:
        return [{"code": "ad_group_count",
                 "message": "A brand campaign has exactly one ad group.",
                 "where": "ad_groups"}]
    group = ad_groups[0]
    if not isinstance(group, dict) or str(group.get("key")) != AD_GROUP:
        return [{"code": "ad_group_keys",
                 "message": "The ad group must be " + AD_GROUP + ".",
                 "where": "ad_groups"}]
    where = "ad_group:" + AD_GROUP
    keywords = group.get("keywords")
    if not isinstance(keywords, list):
        errors.append({"code": "ad_group_keywords_missing",
                       "message": "Ad group has no keyword list.", "where": where})
        keywords = []
    volume = 0
    seen = set()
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
        volume += int(item.get("search_volume") or 0)
        cpc = item.get("top_of_page_cpc_vnd")
        if cpc is not None and (not isinstance(cpc, int) or cpc < 0):
            errors.append({"code": "toppage_cpc_invalid",
                           "message": "top_of_page_cpc_vnd must be a non-negative"
                           " integer or null.", "where": where})
    if int(group.get("monthly_volume") or 0) != volume:
        errors.append({"code": "monthly_volume_mismatch",
                       "message": "monthly_volume must equal the keyword volumes.",
                       "where": where})

    bid = _number(group.get("cpc_bid_vnd"))
    expected, reason = tier_state(group, campaign, (economics or {}).get(
        "max_deployable_cpc_vnd"))
    if bool(group.get("deployable")) != expected or \
            str(group.get("withhold_reason") or "") != reason:
        errors.append({"code": "tier_deployable_mismatch",
                       "message": "deployable/withhold_reason do not follow from the"
                       " tier numbers.", "where": where})
        if reason:
            errors.append({"code": reason,
                           "message": "The tier numbers say: " + reason.replace("_", " ")
                           + ".", "where": where})
    source = str(group.get("cpc_source") or "")
    if source not in ("measured_low", "assumed_floor", "probe"):
        errors.append({"code": "cpc_source_invalid",
                       "message": "cpc_source must be measured_low or assumed_floor.",
                       "where": where})
    if bid is not None and bid < FLOOR_CPC_VND:
        errors.append({"code": "bid_below_floor",
                       "message": "A brand bid cannot be below the floor.",
                       "where": where})

    rsas = group.get("rsas")
    if not isinstance(rsas, list) or len(rsas) != 1:
        errors.append({"code": "rsa_count",
                       "message": "Exactly one RSA is required.", "where": where})
    else:
        for error in creative.validate_rsa(rsas[0]):
            errors.append({**error, "where": where + ":rsa0"})
    return errors


def _asset_errors(payload) -> list:
    assets = payload.get("assets")
    if not isinstance(assets, dict):
        return [{"code": "assets_missing", "message": "Campaign assets are missing.",
                 "where": "assets"}]
    errors = [{**error, "where": "assets"} for error in creative.validate_assets(
        assets.get("sitelinks"), assets.get("callouts"))]
    snippets = assets.get("snippets")
    if snippets:
        if not isinstance(snippets, list) or not 3 <= len(snippets) <= 10:
            errors.append({"code": "snippet_count", "where": "assets"})
        for value in snippets if isinstance(snippets, list) else []:
            text = " ".join(str(value).split())
            if not text or len(text) > 25:
                errors.append({"code": "snippet_value_invalid", "text": text,
                               "where": "assets"})
            if creative.banned(text):
                errors.append({"code": "snippet_banned", "text": text,
                               "where": "assets"})
    images = assets.get("images")
    if images is not None and not isinstance(images, list):
        errors.append({"code": "image_invalid", "where": "assets"})
    for entry in images if isinstance(images, list) else []:
        if not isinstance(entry, dict) or not entry.get("sha") or not entry.get("mime"):
            errors.append({"code": "image_invalid", "where": "assets"})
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
    if payload.get("schema_version") != SCHEMA_VERSION:
        return [{"code": "schema_version",
                 "message": "Only blueprint schema " + str(SCHEMA_VERSION)
                 + " can be deployed.", "where": "schema_version"}]
    if payload.get("mode") != MODE:
        return [{"code": "mode_unsupported", "message": "Only brand campaigns build.",
                 "where": "mode"}]
    errors = []
    campaign = payload.get("campaign")
    errors.extend(_campaign_errors(campaign))
    errors.extend(_group_errors(payload.get("ad_groups"), campaign,
                                payload.get("economics")))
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


def _tier_keywords(items):
    keywords = []
    for item in items:
        keywords.append({
            "text": item["keyword"],
            "match_type": item["match_type"],
            "search_volume": int(item.get("search_volume") or 0),
            "top_of_page_cpc_vnd": item.get("top_of_page_cpc_vnd"),
        })
    return keywords


def build(offer: dict, keyword_set: dict, economics: dict, *, facts: dict,
          copy: dict, copy_meta: dict | None = None, images=None,
          campaign_name_value: str | None = None, start_date: str | None = None,
          end_date: str | None = None, budget_vnd: int = BUDGET_VND,
          brand_bid_cap_vnd: int = BRAND_BID_CAP_VND,
          floor_cpc_vnd: int = FLOOR_CPC_VND, explore: bool = False,
          forced_bid_vnd: int | None = None) -> dict:
    keyword_payload = keyword_set.get("payload") or {}
    items = keyword_payload.get("items") or []
    if not items:
        raise BlueprintError("keyword_set_empty", "The keyword set has no keywords.")
    if keyword_payload.get("offer_id") != offer["offer_id"]:
        raise BlueprintError("keyword_set_offer_mismatch",
                             "The keyword set belongs to a different offer.")
    if any(item.get("ad_group") != AD_GROUP for item in items):
        raise BlueprintError("keyword_set_not_brand",
                             "Only brand keywords build a schema 3 campaign.")
    start, end = default_dates()
    start = start_date or start
    end = end_date or end
    ceiling = economics.get("max_deployable_cpc_vnd")
    if ceiling is None:
        ceiling = econ.tier_ceiling_vnd(economics.get("commission_per_order_vnd") or 0)

    keywords = _tier_keywords(items)
    prices = [item["top_of_page_cpc_vnd"] for item in keywords
              if item["top_of_page_cpc_vnd"] is not None]
    reference = max(prices) if prices else None
    cap = EXPLORE_BID_CAP_VND if explore else int(brand_bid_cap_vnd)
    if forced_bid_vnd:
        # A probe pins the bid on purpose: it answers "does a top-of-page
        # estimate reflect real competition, or can the floor serve?" without
        # letting the engine's own clamp choose the number.
        bid = max(FLOOR_CPC_VND, int(forced_bid_vnd))
        source = "probe"
        gap = (round((int(reference) - bid) / int(reference), 3)
               if reference else None)
    else:
        bid, source, gap = bid_for(reference, ceiling, cap, floor=floor_cpc_vnd)
    group = {
        "key": AD_GROUP,
        "name": GROUP_TITLE,
        "monthly_volume": sum(item["search_volume"] for item in keywords),
        "reference_cpc_vnd": reference,
        "cpc_bid_vnd": bid,
        "cpc_source": source,
        "delivery_gap": gap,
        "keywords": keywords,
        "rsas": [creative.build_rsa(facts, copy or {}, offer["link"],
                                    brand=offer.get("brand_name", ""))],
    }
    campaign = {
        "name": campaign_name_value or campaign_name(offer),
        "budget_amount_vnd": int(budget_vnd),
        "daily_cap_vnd": DAILY_CAP_VND,
        "total_cap_vnd": TOTAL_CAP_VND,
        "max_cpc_bid_vnd": int(brand_bid_cap_vnd),
        "brand_bid_cap_vnd": int(brand_bid_cap_vnd),
        "start_date": start,
        "end_date": end,
        "geo": "US",
        "language": "en",
        "network": "SEARCH",
        "partner_network": False,
        "display_network": False,
        "status": "PAUSED",
        "tranche_days": TRANCHE_DAYS,
        "explore": bool(explore),
    }
    group["deployable"], group["withhold_reason"] = tier_state(group, campaign, ceiling)
    commission = economics.get("commission_per_order_vnd")
    if commission and bid:
        # The bid is now known, so the economics can state the conversion rate it
        # needs. Everything downstream - report, digest, decide - reads this.
        payload_required = econ.required_cvr(bid, commission)
        economics = dict(economics)
        economics["bid_vnd"] = int(bid)
        economics["required_cvr_at_bid"] = payload_required
        economics["required_cvr_at_bid_percent"] = (
            round(payload_required * 100, 3) if payload_required is not None else None)
    meta = copy_meta or {}
    payload = {
        "schema_version": SCHEMA_VERSION,
        "mode": MODE,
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
            "commission_percent": economics.get("commission_rate") and round(
                economics["commission_rate"] * 100, 2),
            "commission_source": economics.get("commission_source", ""),
            "aov_vnd": (economics.get("aov") or {}).get("vnd"),
            "aov_basis": (economics.get("aov") or {}).get("basis", ""),
            "break_even_cvr_percent": economics.get("break_even_cvr_percent"),
            "bid_vnd": economics.get("bid_vnd", bid),
            "required_cvr_at_bid_percent": economics.get(
                "required_cvr_at_bid_percent"),
            "max_deployable_cpc_vnd": ceiling,
            "cvr_floor": economics.get("cvr_floor"),
        },
        "campaign": campaign,
        "ad_groups": [group],
        "assets": {
            "sitelinks": [dict(entry) for entry in (copy or {}).get("sitelinks") or []],
            "callouts": list((copy or {}).get("callouts") or []),
            "snippets": list((copy or {}).get("snippets") or []),
            "images": list(images or []),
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
            "reference_cpc_vnd": group.get("reference_cpc_vnd"),
            "bid_vnd": group.get("cpc_bid_vnd"),
            "cpc_source": group.get("cpc_source"),
            "delivery_gap": group.get("delivery_gap"),
            "deployable": group.get("deployable"),
            "withhold_reason": group.get("withhold_reason"),
        }
    assets = payload.get("assets") or {}
    return {
        "schema_version": payload.get("schema_version"),
        "mode": payload.get("mode"),
        "campaign": payload.get("campaign", {}).get("name", ""),
        "budget_vnd": payload.get("campaign", {}).get("budget_amount_vnd"),
        "brand_bid_cap_vnd": payload.get("campaign", {}).get("brand_bid_cap_vnd"),
        "copy": payload.get("copy", {}),
        "economics": payload.get("economics", {}),
        "groups": groups,
        "deployable_tiers": [key for key, value in groups.items() if value["deployable"]],
        "sitelinks": len(assets.get("sitelinks") or []),
        "callouts": len(assets.get("callouts") or []),
        "snippets": len(assets.get("snippets") or []),
        "images": len(assets.get("images") or []),
    }
