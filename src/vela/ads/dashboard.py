"""Build the Ads P&L dashboard from stored performance rows."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path

from . import pnl


def coverage_summary(conn, start: str, end: str) -> dict:
    return {row[0]: row[1] for row in conn.execute(
        "SELECT state, count(*) FROM report_coverage WHERE date BETWEEN ? AND ?"
        " GROUP BY state", (start, end)).fetchall()}


def build_html(rows, totals, start, end, coverage) -> str:
    head = "".join("<th>" + html.escape(name) + "</th>" for name in
                   ("Brand", "Spend VND", "Clicks", "Orders", "Earned", "Pending",
                    "Settled", "Cash", "Net VND", "Coverage", "Traffic scope"))
    body = []
    for row in rows:
        cells = [
            html.escape(str(row.get("brand_name", ""))),
            str(row.get("spend_vnd", 0)), str(row.get("clicks", 0)),
            str(row.get("orders", 0)), str(row.get("earned", 0)),
            str(row.get("pending", 0)), str(row.get("settled", 0)),
            str(row.get("cash", 0)), str(row.get("net_vnd", 0)),
            html.escape(str(row.get("coverage", ""))),
            html.escape(str(row.get("traffic_scope", ""))),
        ]
        body.append("<tr>" + "".join("<td>" + cell + "</td>" for cell in cells)
                    + "</tr>")
    total_cells = "".join("<td>" + str(totals.get(key, 0)) + "</td>"
                          for key in pnl.PNL_KEYS)
    return ("<!doctype html><html><head><meta charset='utf-8'>"
            "<title>Vela Ads P&amp;L</title>"
            "<style>body{font-family:system-ui,sans-serif;margin:24px}"
            "table{border-collapse:collapse}td,th{border:1px solid #ccc;"
            "padding:6px 10px;text-align:right}th{background:#f3f3f3}</style>"
            "</head><body><h1>Vela Ads P&amp;L</h1>"
            "<p>Period " + html.escape(start) + " → " + html.escape(end)
            + " · generated " + datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            + " · coverage " + html.escape(json.dumps(coverage, sort_keys=True))
            + "</p><table><thead><tr>" + head + "</tr></thead><tbody>"
            + "".join(body) + "<tr><th>Total</th>" + total_cells
            + "</tr></tbody></table>"
            "<p>Earned, pending, settled and cash are separate columns. "
            "Spend and earned are VND with an explicit FX assumption.</p>"
            "</body></html>")


def write(conn, start: str, end: str, out) -> dict:
    rows = pnl.load_rows(conn, start, end)
    totals = pnl.totals(rows)
    coverage = coverage_summary(conn, start, end)
    target = Path(out)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(build_html(rows, totals, start, end, coverage),
                      encoding="utf-8")
    sidecar = target.with_suffix(".json")
    sidecar.write_text(json.dumps(
        {"period": {"from": start, "to": end}, "rows": rows,
         "totals": totals, "coverage": coverage},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return {"html": str(target), "json": str(sidecar), "rows": len(rows),
            "totals": totals, "coverage": coverage}
