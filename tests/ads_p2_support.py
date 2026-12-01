"""Shared Ads P2 fixtures (not a test module)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _path in (ROOT / "src", ROOT / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from vela.ads import store  # noqa: E402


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
