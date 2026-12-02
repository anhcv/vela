"""Read stored offer performance as a P&L with separate money columns."""

from __future__ import annotations

PNL_KEYS = ("spend_vnd", "clicks", "orders", "earned", "pending", "settled",
            "cash", "net_vnd")


def load_rows(conn, start: str, end: str) -> list:
    rows = []
    for row in conn.execute(
            "SELECT p.*, o.brand_name, o.partnership_id"
            " FROM offer_performance p JOIN offers o ON o.id=p.offer_id"
            " WHERE p.period_start=? AND p.period_end=?"
            " ORDER BY o.brand_name", (start, end)).fetchall():
        item = dict(row)
        item["net_vnd"] = int(item.get("earned") or 0) - int(item.get("spend_vnd") or 0)
        rows.append(item)
    return rows


def totals(rows) -> dict:
    return {key: sum(int(row.get(key) or 0) for row in rows) for key in PNL_KEYS}
