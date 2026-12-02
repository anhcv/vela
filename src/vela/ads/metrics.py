"""Collect daily cost for one campaign with explicit coverage.

A missing report row is not zero unless a completed query covered that date and
campaign. Coverage is therefore written for every date in the requested window:
``complete`` only after a terminal search, ``partial`` when the client stopped at
the page cap, ``failed`` on a transport or API failure. Zero is derived later
from a complete coverage row, never from an empty result set alone.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import api, store

ACCOUNT_TZ = "America/New_York"
COST_QUERY = """
SELECT campaign.id, campaign.name, segments.date,
       metrics.impressions, metrics.clicks, metrics.cost_micros
FROM campaign
WHERE campaign.id = {campaign_id}
  AND segments.date BETWEEN '{start}' AND '{end}'
"""


class MetricsError(RuntimeError):
    def __init__(self, code, message, exit_code=1):
        super().__init__(message)
        self.code = code
        self.exit_code = int(exit_code)


def account_today(now=None) -> date:
    stamp = now or datetime.now(ZoneInfo(ACCOUNT_TZ))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=ZoneInfo(ACCOUNT_TZ))
    return stamp.astimezone(ZoneInfo(ACCOUNT_TZ)).date()


def now_iso() -> str:
    stamp = datetime.now(ZoneInfo("UTC"))
    return stamp.strftime("%Y-%m-%dT%H:%M:%S") + "." + f"{stamp.microsecond // 1000:03d}Z"


def last_complete_window(days: int = 7, now=None):
    end = account_today(now) - timedelta(days=1)
    start = end - timedelta(days=max(1, days) - 1)
    return start.isoformat(), end.isoformat()


def _date_range(start: str, end: str) -> list:
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        raise MetricsError("date_invalid", "Dates must be YYYY-MM-DD.") from None
    if last < first:
        raise MetricsError("date_invalid", "The end date precedes the start date.")
    if (last - first).days > 366:
        raise MetricsError("date_invalid", "The window is longer than 366 days.")
    return [(first + timedelta(days=offset)).isoformat()
            for offset in range((last - first).days + 1)]


def _int(value):
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return 0


def account_currency(client, customer_id: str, login_customer_id=None) -> dict:
    node = client.customer(customer_id, login_customer_id=login_customer_id)
    return {"currency": str(node.get("currencyCode") or ""),
            "time_zone": str(node.get("timeZone") or ""),
            "customer_id": str(node.get("id") or customer_id)}


def _write_coverage(conn, customer_id, campaign_id, dates, state, query_id):
    at = now_iso()
    for day in dates:
        conn.execute(
            "INSERT INTO report_coverage(customer_id, campaign_id, date, state,"
            " query_id, checked_at) VALUES(?,?,?,?,?,?)"
            " ON CONFLICT(customer_id, campaign_id, date) DO UPDATE SET"
            " state=excluded.state, query_id=excluded.query_id,"
            " checked_at=excluded.checked_at",
            (customer_id, campaign_id, day, state, query_id, at))


def _write_cost(conn, customer_id, campaign_id, currency, rows):
    written = 0
    for row in rows:
        campaign = row.get("campaign") if isinstance(row, dict) else None
        metrics = row.get("metrics") if isinstance(row, dict) else None
        segments = row.get("segments") if isinstance(row, dict) else None
        if not isinstance(campaign, dict) or not isinstance(metrics, dict):
            continue
        day = str((segments or {}).get("date") or "")
        if not day:
            continue
        row_currency = str(currency or "")
        conn.execute(
            "INSERT INTO ads_cost_daily(customer_id, campaign_id, date, currency,"
            " impressions, clicks, cost_micros) VALUES(?,?,?,?,?,?,?)"
            " ON CONFLICT(customer_id, campaign_id, date) DO UPDATE SET"
            " currency=excluded.currency, impressions=excluded.impressions,"
            " clicks=excluded.clicks, cost_micros=excluded.cost_micros",
            (customer_id, str(campaign.get("id") or campaign_id), day, row_currency,
             _int(metrics.get("impressions")), _int(metrics.get("clicks")),
             _int(metrics.get("costMicros"))))
        written += 1
    return written


def collect(client, conn, customer_id: str, campaign_id: str, start: str, end: str,
            *, login_customer_id=None, commit: bool = False) -> dict:
    if not str(campaign_id).isdigit():
        raise MetricsError("campaign_invalid", "Campaign id must be digits.")
    dates = _date_range(start, end)
    query = COST_QUERY.format(campaign_id=str(campaign_id), start=start, end=end)
    state = "complete"
    rows = []
    error = ""
    try:
        rows = client.search(customer_id, query,
                             login_customer_id=login_customer_id)
    except api.PartialResult:
        state = "partial"
        error = "partial_result"
    except api.AdsError as exc:
        state = "failed"
        error = getattr(exc, "reason", "ads_error")
    currency = ""
    if state == "complete":
        account = account_currency(client, customer_id,
                                   login_customer_id=login_customer_id)
        currency = account["currency"]
    written = 0
    if commit:
        conn.execute("BEGIN IMMEDIATE")
        try:
            _write_coverage(conn, customer_id, campaign_id, dates, state,
                            getattr(client, "last_request_id", ""))
            if state == "complete":
                written = _write_cost(conn, customer_id, campaign_id, currency, rows)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    spend_micros = sum(
        _int((row.get("metrics") or {}).get("costMicros")) for row in rows
        if isinstance(row.get("metrics"), dict))
    clicks = sum(
        _int((row.get("metrics") or {}).get("clicks")) for row in rows
        if isinstance(row.get("metrics"), dict))
    return {"customer_id": customer_id, "campaign_id": str(campaign_id),
            "from": start, "to": end, "dates": len(dates), "state": state,
            "error": error, "rows": len(rows), "written": written,
            "currency": currency, "spend_micros": spend_micros, "clicks": clicks,
            "request_id": getattr(client, "last_request_id", ""),
            "commit": bool(commit)}


def status(conn, campaign_id=None) -> dict:
    clauses, params = [], []
    if campaign_id:
        clauses.append("campaign_id=?")
        params.append(str(campaign_id))
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    coverage = {row["state"]: row[1] for row in conn.execute(
        "SELECT state, count(*) FROM report_coverage" + where + " GROUP BY state",
        params)}
    cost = conn.execute(
        "SELECT coalesce(sum(cost_micros),0), coalesce(sum(clicks),0), count(*)"
        " FROM ads_cost_daily" + where, params).fetchone()
    latest = conn.execute(
        "SELECT max(checked_at) FROM report_coverage" + where, params).fetchone()[0]
    return {"campaign_id": campaign_id, "coverage": coverage,
            "cost_micros": int(cost[0]), "clicks": int(cost[1]),
            "cost_rows": int(cost[2]), "last_checked_at": latest}


def cost_for(conn, campaign_id: str, start: str, end: str) -> dict:
    """Sum stored cost and require complete coverage to claim a zero."""
    dates = _date_range(start, end)
    coverage = {row["date"]: row["state"] for row in conn.execute(
        "SELECT date, state FROM report_coverage WHERE campaign_id=?"
        " AND date BETWEEN ? AND ?", (str(campaign_id), start, end))}
    complete = all(coverage.get(day) == "complete" for day in dates)
    row = conn.execute(
        "SELECT coalesce(sum(cost_micros),0), coalesce(sum(clicks),0),"
        " coalesce(sum(impressions),0), count(*)"
        " FROM ads_cost_daily WHERE campaign_id=? AND date BETWEEN ? AND ?",
        (str(campaign_id), start, end)).fetchone()
    missing = [day for day in dates if coverage.get(day) != "complete"]
    return {"complete": complete, "unknown_dates": missing,
            "cost_micros": int(row[0]), "clicks": int(row[1]),
            "impressions": int(row[2]), "rows": int(row[3]),
            "coverage": coverage}
