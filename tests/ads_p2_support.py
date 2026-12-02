"""Shared Ads P2 fixtures (not a test module)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _path in (ROOT / "src", ROOT / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from vela.ads import blueprint, creative, econ, keywords, offer, store  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "ads" / "jeans_us_keywords.csv"

FACTS = {
    "domain": "jeans4you.shop",
    "brand": "Jeans4you.shop",
    "product_type": "Denim",
    "products": [{"title": "The Straight Leg Jean", "type": "Denim"}],
    "headings": ["Denim for everyone"],
    "facts_source": "products_json",
    "page_hash": "hash-jeans",
}

GENERATED = {
    "headlines": ["Denim Made For Every Day", "Shop The New Season Denim",
                  "Straight Leg Styles Online", "Find Your Everyday Pair",
                  "Classic Denim, Modern Cut", "Shop Online Today",
                  "Premium Denim Essentials", "Everyday Denim Staples",
                  "New Denim Just Landed", "The Fit You Have Been After",
                  "Denim For Work And Weekend", "Soft Denim, Honest Quality",
                  "Browse The Full Denim Range", "Denim Cut For Real Life",
                  "Your Next Favourite Pair"],
    "descriptions": ["Shop the full denim range at Jeans4you.shop online today.",
                     "New denim styles land every week. Find your fit online.",
                     "Classic and modern denim for every day of the week.",
                     "Browse every style in one place and shop online."],
    "sitelinks": [{"text": "Shop Denim", "description1": "The full range",
                   "description2": "Every style online"}],
    "callouts": ["Shop Denim"],
}


def ads_db(path) -> "object":
    return store.connect(path, init=True)


def add_offer(conn, offer_id="offer-10553191", partnership_id="10553191",
              brand_name="Jeans4you.shop", link="https://jeans4you.shop/VATHUD6740",
              currency="USD", holding_days=30, status="open",
              commission='[{"type":"PERCENTAGE","value":10.0}]',
              checksum="sum-1", effective_from="2026-12-01T00:00:00Z"):
    conn.execute(
        "INSERT INTO offers(id, partnership_id, creator_id, brand_id, brand_name,"
        " store_id, status) VALUES(?,?,?,?,?,?,?)",
        (offer_id, partnership_id, "creator-0015", "brand-1", brand_name, "130878",
         status))
    conn.execute(
        "INSERT INTO offer_versions(id, offer_id, link, link_state, link_observed_at,"
        " currency, holding_days, commission_json, checksum, effective_from)"
        " VALUES(?,?,?,?,?,?,?,?,?,?)",
        (offer_id + "-v1", offer_id, link, "retained", None, currency, holding_days,
         commission, checksum, effective_from))
    return offer_id


def fixture_items():
    return keywords.parse_csv(FIXTURE.read_text(encoding="utf-8-sig"))


def cheap_items(price=400, volume=200, count=3):
    """A tier that can actually be bought at the pilot bid."""
    return [{"keyword": "art print " + str(index), "match_type": "EXACT",
             "ad_group": "core_brand", "search_volume": volume,
             "top_of_page_cpc_vnd": price} for index in range(count)]


def copy_by_group(item, items, facts=None):
    """Assemble the four tiers the way the CLI does, without a model call."""
    facts = facts or FACTS
    grouped = {}
    for entry in items:
        grouped.setdefault(entry["ad_group"], []).append(entry)
    copy = {}
    for key in blueprint.AD_GROUPS:
        copy[key] = creative.assemble(facts, GENERATED, grouped.get(key) or [],
                                      brand=item.get("brand_name", ""))
    copy["shared"] = creative.assemble(facts, GENERATED, items,
                                       brand=item.get("brand_name", ""))
    return copy


def keyword_set(conn, item, items=None, source="test:planner"):
    items = items if items is not None else fixture_items()
    keyword_payload = keywords.build_set(item["offer_id"], items, source=source,
                                         metric_type="search_volume",
                                         fetched_at="2026-12-03")
    return keywords.load_set(conn, keywords.store_set(conn, keyword_payload)["id"])


def make_blueprint(conn, *, items=None, aov_vnd=1_785_000, **kwargs):
    item = offer.load_offer(conn, "10553191")
    items = items if items is not None else fixture_items()
    stored = keyword_set(conn, item, items)
    economics = econ.evaluate(item, aov_vnd)
    copy = copy_by_group(item, items)
    facts = kwargs.pop("facts", FACTS)
    meta = kwargs.pop("copy_meta", {"source": "ai", "provider_source": "ai",
                                    "model": "test", "page_hash": "hash-jeans"})
    return blueprint.build(item, stored, economics, facts=facts,
                           copy_by_group=copy, copy_meta=meta, **kwargs)
