"""Proposal-only decisions from stored offer performance."""

from __future__ import annotations

import sqlite3

from . import actions

# The stop rule waits for enough clicks to mean something: at a 2% conversion
# rate, one order in a hundred clicks is still luck rather than proof.
STOP_AFTER_CLICKS = 200


def evaluate(conn: sqlite3.Connection, offer_id: str, start: str, end: str) -> dict:
    binding = conn.execute(
        "SELECT campaign_id FROM campaign_bindings WHERE effective_to IS NULL"
        " AND offer_version_id IN (SELECT id FROM offer_versions WHERE offer_id=?)"
        " ORDER BY id DESC LIMIT 1", (offer_id,)).fetchone()
    campaign_id = str(binding["campaign_id"]) if binding else ""
    row = conn.execute(
        "SELECT * FROM offer_performance WHERE offer_id=? AND period_start=?"
        " AND period_end=?", (offer_id, start, end)).fetchone()
    if row is None:
        return {"offer_id": offer_id, "campaign_id": campaign_id,
                "period": {"from": start, "to": end},
                "proposal": "hold", "reason": "no_performance_row",
                "spend_vnd": None, "earned": None, "roas": None}
    item = dict(row)
    spend = int(item.get("spend_vnd") or 0)
    earned = int(item.get("earned") or 0)
    orders = int(item.get("orders") or 0)
    if item.get("coverage") != "complete":
        proposal, reason = "hold", "coverage_" + str(item.get("coverage") or "unknown")
    elif spend <= 0:
        proposal, reason = "hold", "no_spend"
    else:
        roas = round(earned / spend, 4)
        clicks = int(item.get("clicks") or 0)
        if clicks >= STOP_AFTER_CLICKS and orders == 0:
            proposal, reason = "pause", "no_orders_after_" + str(STOP_AFTER_CLICKS) + "_clicks"
        elif clicks >= STOP_AFTER_CLICKS and roas < 1:
            proposal, reason = "pause", "roas_below_1_after_" + str(STOP_AFTER_CLICKS) + "_clicks"
        elif roas >= 2 and orders >= 5:
            proposal, reason = "scale", "roas_at_least_2_and_orders_at_least_5"
        elif clicks < STOP_AFTER_CLICKS:
            proposal, reason = "hold", "learning"
        else:
            proposal, reason = "hold", "within_band"
    roas = round(earned / spend, 4) if spend > 0 else None
    return {"offer_id": offer_id, "campaign_id": campaign_id,
            "period": {"from": start, "to": end},
            "proposal": proposal, "reason": reason,
            "spend_vnd": item.get("spend_vnd"), "earned": earned,
            "orders": orders, "clicks": item.get("clicks"), "roas": roas,
            "coverage": item.get("coverage"),
            "traffic_scope": item.get("traffic_scope")}


def propose(conn, offer_id: str, start: str, end: str) -> dict:
    result = evaluate(conn, offer_id, start, end)
    if result["proposal"] == "pause" and result.get("campaign_id"):
        created = actions.create(
            conn, "pause", result["campaign_id"], {"status": "ENABLED"},
            {"status": "PAUSED"}, expires_at=None)
        result["action_id"] = created["action"]["id"]
        result["action_created"] = created["created"]
    return result
