"""Deltas between consecutive complete captures of one source definition.

A decrease is a signed correction (refund or reversal) and keeps the counter as
the baseline. A source reset or a scope/currency change starts a new baseline
with unknown deltas; it is never treated as a correction. Partial captures are
stored for diagnosis and excluded before pairing, so they cannot manufacture a
gain or a reversal. Cash is account level only and never appears here.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

from . import config, db

SNAPSHOT_QUERY = """
SELECT s.*, o.id AS offer_id
FROM aff_snapshots s
JOIN offers o ON o.partnership_id = s.partnership_id
WHERE s.observation_state = 'complete'
ORDER BY s.account_id, s.partnership_id, s.source, s.observed_at, s.id
"""

EPOCH = datetime.min.replace(tzinfo=timezone.utc)


def _when(value):
    return db.parse_iso(value) or EPOCH


def _parsed(raw_json):
    try:
        value = json.loads(raw_json or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _scope(raw_json):
    scope = _parsed(raw_json).get("scope")
    return scope if isinstance(scope, dict) else {}


def _reset_requested(raw_json) -> bool:
    return _parsed(raw_json).get("reset") is True


def _delta(previous, current, key):
    left, right = previous[key], current[key]
    if left is None or right is None:
        return None
    return int(right) - int(left)


def _period(previous, current):
    reset_reason = ""
    if _scope(current["raw_json"]) != _scope(previous["raw_json"]):
        reset_reason = "reset_scope_changed"
    elif (previous["commission_currency"] or "") != (current["commission_currency"] or ""):
        reset_reason = "reset_currency_changed"
    elif _reset_requested(current["raw_json"]):
        reset_reason = "reset_requested"
    if reset_reason:
        return {"orders_delta": None, "commission_delta": None, "corrections": 0,
                "resets": 1, "coverage": "partial", "method": reset_reason}

    orders_delta = _delta(previous, current, "orders")
    commission_delta = _delta(previous, current, "commission_amount")
    if orders_delta is None or commission_delta is None:
        return {"orders_delta": None, "commission_delta": None, "corrections": 0,
                "resets": 0, "coverage": "partial", "method": "missing_values"}
    if orders_delta < 0 or commission_delta < 0:
        return {"orders_delta": orders_delta, "commission_delta": commission_delta,
                "corrections": 1, "resets": 0, "coverage": "complete",
                "method": "delta_correction"}
    return {"orders_delta": orders_delta, "commission_delta": commission_delta,
            "corrections": 0, "resets": 0, "coverage": "complete", "method": "delta"}


def run(conn: sqlite3.Connection, window_days: int = config.DEFAULT_WINDOW_DAYS,
        now: str | None = None) -> dict:
    now = now or db.now_iso()
    cutoff = None
    if window_days and window_days > 0:
        stamp = db.parse_iso(now)
        if stamp is not None:
            cutoff = stamp - timedelta(days=window_days)

    snapshots = [dict(row) for row in conn.execute(SNAPSHOT_QUERY).fetchall()]
    partials = conn.execute(
        "SELECT count(*) FROM aff_snapshots WHERE observation_state<>'complete'"
    ).fetchone()[0]
    groups = {}
    for row in snapshots:
        key = (row["account_id"], row["partnership_id"], row["source"], row["offer_id"])
        groups.setdefault(key, []).append(row)

    results = []
    written = 0
    skipped = 0
    with db.transaction(conn):
        for (account_id, partnership_id, source, offer_id), rows in groups.items():
            rows.sort(key=lambda row: (_when(row["observed_at"]), row["id"]))
            periods = []
            for previous, current in zip(rows, rows[1:]):
                previous_stamp = db.parse_iso(previous["observed_at"])
                current_stamp = db.parse_iso(current["observed_at"])
                if previous_stamp is None or current_stamp is None:
                    skipped += 1
                    continue
                if cutoff is not None and current_stamp < cutoff:
                    skipped += 1
                    continue
                if current_stamp <= previous_stamp:
                    skipped += 1
                    continue
                period = _period(previous, current)
                conn.execute(
                    "INSERT INTO offer_periods(offer_id, start_at, end_at, orders_delta,"
                    " commission_delta, corrections, resets, coverage, method)"
                    " VALUES(?,?,?,?,?,?,?,?,?)"
                    " ON CONFLICT(offer_id, start_at, end_at) DO UPDATE SET"
                    " orders_delta=excluded.orders_delta,"
                    " commission_delta=excluded.commission_delta,"
                    " corrections=excluded.corrections, resets=excluded.resets,"
                    " coverage=excluded.coverage, method=excluded.method",
                    (offer_id, previous["observed_at"], current["observed_at"],
                     period["orders_delta"], period["commission_delta"],
                     period["corrections"], period["resets"], period["coverage"],
                     period["method"]))
                item = {"start_at": previous["observed_at"],
                        "end_at": current["observed_at"], **period}
                periods.append(item)
                written += 1
            if periods:
                results.append({"offer_id": offer_id, "account_id": account_id,
                                "partnership_id": partnership_id, "source": source,
                                "periods": periods})
    return {"window_days": window_days,
            "from": (cutoff.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
                     if cutoff else None),
            "to": now,
            "pairs": written, "periods": written, "skipped": skipped,
            "partial_snapshots": partials, "offers": len(results),
            "results": results}
