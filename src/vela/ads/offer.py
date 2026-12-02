"""Load one offer and its current immutable term version from the Ads database.

P2 tools never read the catalog directly: P1's `aff_offers export` is the
adapter, so the Ads database is the single source for terms, currency and link.
"""

from __future__ import annotations

import json
import sqlite3

SUPPORTED_COMMISSION = ("PERCENTAGE",)


class OfferError(RuntimeError):
    def __init__(self, code, message, exit_code=1):
        super().__init__(message)
        self.code = code
        self.exit_code = int(exit_code)


def commission_rate(rules) -> float:
    percentages = []
    for rule in rules or []:
        if not isinstance(rule, dict):
            continue
        if str(rule.get("type") or "").upper() != "PERCENTAGE":
            continue
        try:
            value = float(rule.get("value"))
        except (TypeError, ValueError):
            continue
        percentages.append(value)
    if len(percentages) != 1:
        raise OfferError(
            "commission_unsupported",
            "Exactly one PERCENTAGE commission rule is required for P2 economics; found "
            + str(len(percentages)), exit_code=1)
    if percentages[0] <= 0 or percentages[0] > 100:
        raise OfferError("commission_invalid", "Commission percentage is out of range.",
                         exit_code=1)
    return percentages[0] / 100.0


def load_offer(conn: sqlite3.Connection, value: str, require_link: bool = False,
               require_open: bool = False, require_commission: bool = True) -> dict:
    row = conn.execute(
        "SELECT o.id AS offer_id, o.partnership_id, o.creator_id, o.brand_id,"
        " o.brand_name, o.store_id, o.status,"
        " v.id AS version_id, v.link, v.link_state, v.currency, v.holding_days,"
        " v.commission_json, v.checksum, v.effective_from"
        " FROM offers o JOIN offer_versions v ON v.id = ("
        "   SELECT id FROM offer_versions WHERE offer_id=o.id"
        "   ORDER BY effective_from DESC, id DESC LIMIT 1)"
        " WHERE o.id=? OR o.partnership_id=?", (str(value), str(value))).fetchone()
    if row is None:
        raise OfferError("offer_not_found",
                         "No offer matches " + str(value)
                         + "; run: python scripts/aff_offers.py export", exit_code=2)
    item = dict(row)
    try:
        rules = json.loads(item.get("commission_json") or "[]")
    except ValueError:
        raise OfferError("commission_invalid", "Stored commission rules are not JSON.",
                         exit_code=1) from None
    item["commission_rules"] = rules if isinstance(rules, list) else []
    item["commission_rate"] = (commission_rate(item["commission_rules"])
                               if require_commission else None)
    if require_link and not str(item.get("link") or "").strip():
        raise OfferError("offer_no_link",
                         "Offer " + item["offer_id"] + " has no affiliate link.",
                         exit_code=2)
    if require_open and str(item.get("status")) != "open":
        raise OfferError("offer_not_open",
                         "Offer " + item["offer_id"] + " is not open.", exit_code=2)
    return item
