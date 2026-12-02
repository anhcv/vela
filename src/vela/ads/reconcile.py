"""Join Ads cost with affiliate periods into one offer performance row.

Cost is zero only when every day in the window has complete coverage. Affiliate
commission is converted from the offer currency's minor units to VND with an
explicit, recorded FX assumption, because the fx_rates table has no live rate
yet. Traffic scope reports Ads clicks and Collabs link visits side by side; it
never pretends that Ads caused every visit.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from . import metrics, offer, store

FX_USD_VND = 25_500


class ReconcileError(RuntimeError):
    def __init__(self, code, message, exit_code=1):
        super().__init__(message)
        self.code = code
        self.exit_code = int(exit_code)


def _parse(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _day_bounds(start: str, end: str):
    return (datetime.fromisoformat(start + "T00:00:00+00:00"),
            datetime.fromisoformat(end + "T23:59:59+00:00"))


def _active_campaign(conn, offer_version_id: str) -> str:
    row = conn.execute(
        "SELECT campaign_id FROM campaign_bindings WHERE offer_version_id=?"
        " AND effective_to IS NULL", (offer_version_id,)).fetchone()
    if row is None:
        raise ReconcileError("not_bound",
                             "No active campaign binding for this offer version.",
                             exit_code=2)
    return str(row["campaign_id"])


def _snapshots(conn, account_id, partnership_id, start_at, end_at):
    before = conn.execute(
        "SELECT observed_at, orders, link_visits, commission_amount,"
        " commission_currency, observation_state"
        " FROM aff_snapshots WHERE account_id=? AND partnership_id=?"
        " AND observation_state='complete' AND observed_at<?"
        " AND source NOT LIKE 'fixture:%'"
        " ORDER BY observed_at DESC, id DESC LIMIT 1",
        (account_id, partnership_id, start_at.isoformat())).fetchone()
    within = [dict(row) for row in conn.execute(
        "SELECT observed_at, orders, link_visits, commission_amount,"
        " commission_currency, observation_state"
        " FROM aff_snapshots WHERE account_id=? AND partnership_id=?"
        " AND observation_state='complete' AND observed_at>=? AND observed_at<=?"
        " AND source NOT LIKE 'fixture:%'"
        " ORDER BY observed_at, id",
        (account_id, partnership_id, start_at.isoformat(),
         end_at.isoformat())).fetchall()]
    return ([dict(before)] if before is not None else []) + within


def _periods(conn, offer_id, start_at, end_at):
    return [dict(row) for row in conn.execute(
        "SELECT * FROM offer_periods WHERE offer_id=? AND end_at>=? AND end_at<=?"
        " ORDER BY end_at, id",
        (offer_id, start_at.isoformat(), end_at.isoformat())).fetchall()]


def run(conn: sqlite3.Connection, offer_value: str, start: str, end: str, *,
        fx_usd_vnd: int = FX_USD_VND, commit: bool = True) -> dict:
    item = offer.load_offer(conn, offer_value)
    campaign_id = _active_campaign(conn, item["version_id"])
    cost = metrics.cost_for(conn, campaign_id, start, end)
    start_at, end_at = _day_bounds(start, end)

    snapshots = _snapshots(conn, item["creator_id"], item["partnership_id"],
                           start_at, end_at)
    periods = _periods(conn, item["offer_id"], start_at, end_at)
    coverage_reasons = []
    if not cost["complete"]:
        coverage_reasons.append("cost_coverage_incomplete")
    if len(snapshots) < 2:
        coverage_reasons.append("affiliate_captures_insufficient")

    orders = 0
    commission_minor = 0
    corrections = resets = 0
    for period in periods:
        if period.get("coverage") != "complete":
            coverage_reasons.append("affiliate_period_incomplete")
        orders += int(period.get("orders_delta") or 0)
        commission_minor += int(period.get("commission_delta") or 0)
        corrections += int(period.get("corrections") or 0)
        resets += int(period.get("resets") or 0)
    fallback = not periods and len(snapshots) >= 2
    if fallback:
        orders = int(snapshots[-1]["orders"] or 0) - int(snapshots[0]["orders"] or 0)
        commission_minor = (int(snapshots[-1]["commission_amount"] or 0)
                            - int(snapshots[0]["commission_amount"] or 0))
    link_visits = None
    if len(snapshots) >= 2:
        link_visits = (int(snapshots[-1]["link_visits"] or 0)
                       - int(snapshots[0]["link_visits"] or 0))
    elif len(snapshots) == 1:
        link_visits = int(snapshots[0]["link_visits"] or 0)

    coverage = ("complete" if not coverage_reasons and cost["complete"] and snapshots
                else "unknown")
    earned_vnd = round(commission_minor * fx_usd_vnd / 100)
    holding = item.get("holding_days")
    maturity = "unknown"
    if holding and snapshots:
        held_until = _parse(snapshots[-1]["observed_at"]) + timedelta(days=int(holding))
        maturity = "pending" if held_until > datetime.now(timezone.utc) else "matured"
    if coverage != "complete":
        traffic = "unknown"
    elif not link_visits:
        traffic = "ads_clicks=" + str(cost["clicks"]) + "; link_visits=0; organic_only"
    else:
        share = round(cost["clicks"] / (cost["clicks"] + link_visits), 4)
        traffic = ("ads_clicks=" + str(cost["clicks"]) + "; link_visits="
                   + str(link_visits) + "; ads_share=" + str(share))
    pending = earned_vnd if maturity == "pending" else 0
    settled = 0
    cash = 0
    row = {
        "offer_id": item["offer_id"], "campaign_id": campaign_id,
        "period_start": start, "period_end": end,
        "spend_vnd": (round(cost["cost_micros"] / 1_000_000)
                      if cost["complete"] else None),
        "clicks": cost["clicks"] if cost["complete"] else None,
        "orders": orders,
        "earned": earned_vnd, "pending": pending, "settled": settled, "cash": cash,
        "coverage": coverage, "maturity": maturity, "traffic_scope": traffic,
        "fx_usd_vnd": int(fx_usd_vnd),
        "commission_minor": commission_minor,
        "commission_currency": (snapshots[0]["commission_currency"] if snapshots else ""),
        "corrections": corrections, "resets": resets,
        "coverage_reasons": sorted(set(coverage_reasons)),
        "link_visits": link_visits,
    }
    if commit:
        conn.execute(
            "INSERT INTO offer_performance(offer_id, period_start, period_end,"
            " spend_vnd, clicks, orders, earned, pending, settled, cash, coverage,"
            " maturity, traffic_scope) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(offer_id, period_start, period_end) DO UPDATE SET"
            " spend_vnd=excluded.spend_vnd, clicks=excluded.clicks,"
            " orders=excluded.orders, earned=excluded.earned,"
            " pending=excluded.pending, settled=excluded.settled,"
            " cash=excluded.cash, coverage=excluded.coverage,"
            " maturity=excluded.maturity, traffic_scope=excluded.traffic_scope",
            (row["offer_id"], start, end, row["spend_vnd"], row["clicks"],
             row["orders"], row["earned"], row["pending"], row["settled"],
             row["cash"], row["coverage"], row["maturity"], row["traffic_scope"]))
    return row
