"""Shared Ads P2 fixtures (not a test module)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _path in (ROOT / "src", ROOT / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from vela.ads import blueprint, creative, econ, keywords, offer, store  # noqa: E402

FACTS = {
    "domain": "artoramashop.com",
    "brand": "Art-O-Rama Shop",
    "product_type": "Art",
    "products": [{"title": "Wave Print", "type": "Art"}],
    "headings": ["Art for every wall"],
    "facts_source": "headings",
    "page_hash": "hash-art",
}

GENERATED = {
    "headlines": ["Art Prints From Art-O-Rama", "Shop Art-O-Rama Online",
                  "Framed Art for Your Wall", "Art-O-Rama New Prints",
                  "Wall Art From Art-O-Rama", "Find Art You Love",
                  "Art-O-Rama Canvas Prints", "Shop the Art-O-Rama Range",
                  "Art for Small Spaces", "Art-O-Rama Print Studio"],
    "descriptions": ["Shop Art-O-Rama prints online. Browse the full range today.",
                     "Art-O-Rama adds new prints to the store every week.",
                     "Framed and unframed art from Art-O-Rama, online.",
                     "Browse every Art-O-Rama print in one place."],
    "sitelinks": [{"text": "Shop Prints", "description1": "The full range",
                   "description2": "Every print online"}],
    "callouts": ["Shop Prints", "New Prints"],
}


def ads_db(path) -> "object":
    return store.connect(path, init=True)


def _insert_offer(conn, offer_id, partnership_id, brand_name, link, store_id,
                  commission, currency="USD", holding_days=30, status="open",
                  checksum="sum-1", effective_from="2026-12-01T00:00:00Z"):
    conn.execute(
        "INSERT INTO offers(id, partnership_id, creator_id, brand_id, brand_name,"
        " store_id, status) VALUES(?,?,?,?,?,?,?)",
        (offer_id, partnership_id, "creator-0015", "brand-1", brand_name, store_id,
         status))
    conn.execute(
        "INSERT INTO offer_versions(id, offer_id, link, link_state, link_observed_at,"
        " currency, holding_days, commission_json, checksum, effective_from)"
        " VALUES(?,?,?,?,?,?,?,?,?,?)",
        (offer_id + "-v1", offer_id, link, "retained", None, currency, holding_days,
         commission, checksum, effective_from))
    return offer_id


def add_offer(conn, offer_id="offer-10553191", partnership_id="10553191",
              brand_name="Jeans4you.shop", link="https://jeans4you.shop/VATHUD6740",
              currency="USD", holding_days=30, status="open",
              commission='[{"type":"PERCENTAGE","value":10.0}]',
              checksum="sum-1", effective_from="2026-12-01T00:00:00Z"):
    """The generic fixture offer used by the money, guard and reconcile tests."""
    return _insert_offer(conn, offer_id, partnership_id, brand_name, link, "130878",
                         commission, currency, holding_days, status, checksum,
                         effective_from)


def add_brand_offer(conn, offer_id="offer-10552801", partnership_id="10552801",
                    brand_name="Art-O-Rama Shop",
                    link="https://artoramashop.com?dt_id=3808987",
                    commission='[{"type":"PERCENTAGE","value":15.0}]'):
    """The brand fixture offer used by the brand blueprint and deploy tests."""
    return _insert_offer(conn, offer_id, partnership_id, brand_name, link, "105871",
                         commission)


def brand_items(price=400, volume=60):
    """A brand set of four keywords with one measured price."""
    return [
        {"keyword": "artoramashop.com", "match_type": "EXACT",
         "ad_group": "core_brand", "search_volume": 0, "top_of_page_cpc_vnd": None},
        {"keyword": "artoramashop", "match_type": "EXACT",
         "ad_group": "core_brand", "search_volume": 0, "top_of_page_cpc_vnd": None},
        {"keyword": "art o rama", "match_type": "EXACT",
         "ad_group": "core_brand", "search_volume": volume,
         "top_of_page_cpc_vnd": price},
        {"keyword": "art o rama t shirts", "match_type": "PHRASE",
         "ad_group": "core_brand", "search_volume": max(0, volume // 6),
         "top_of_page_cpc_vnd": None},
    ]


def copy_for(item, items, facts=None):
    facts = facts or FACTS
    return creative.assemble_brand(facts, items, item.get("brand_name", ""), GENERATED)


def keyword_set(conn, item, items=None, source="test:planner"):
    items = items if items is not None else brand_items()
    keyword_payload = keywords.build_set(item["offer_id"], items, source=source,
                                         metric_type="search_volume",
                                         fetched_at="2026-12-03")
    return keywords.load_set(conn, keywords.store_set(conn, keyword_payload)["id"])


def make_blueprint(conn, *, items=None, aov_vnd=1_000_000, commission_percent=15.0,
                   **kwargs):
    if conn.execute("SELECT count(*) FROM offers WHERE id='offer-10552801'"
                    ).fetchone()[0] == 0:
        add_brand_offer(conn)
    item = offer.load_offer(conn, "10552801")
    items = items if items is not None else brand_items()
    stored = keyword_set(conn, item, items)
    economics = econ.evaluate(item, aov_vnd, commission_percent=commission_percent,
                              cvr_floor=blueprint.BRAND_CVR_FLOOR)
    copy = copy_for(item, items)
    facts = kwargs.pop("facts", FACTS)
    meta = kwargs.pop("copy_meta", {"source": "ai", "provider_source": "ai",
                                    "model": "test", "page_hash": "hash-art"})
    return blueprint.build(item, stored, economics, facts=facts, copy=copy,
                           copy_meta=meta, images=kwargs.pop("images", None), **kwargs)
