#!/usr/bin/env python
"""Build the Ads P&L dashboard as HTML and JSON.

build  write one HTML page and a JSON sidecar for an exact period.

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 built, 1 configuration or database error.
"""

import argparse
import html
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import pnl, report, store  # noqa: E402

TOOL = "vela_dashboard"
COLUMNS = ("spend_vnd", "clicks", "orders", "earned", "pending", "settled",
           "cash", "net_vnd")


def coverage_summary(conn, start, end):
    rows = conn.execute(
        "SELECT state, count(*) FROM report_coverage WHERE date BETWEEN ? AND ?"
        " GROUP BY state", (start, end)).fetchall()
    return {row[0]: row[1] for row in rows}


def build_html(rows, totals, start, end, coverage):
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
                          for key in COLUMNS)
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


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["build"])
    parser.add_argument("--from", dest="from_date", required=True)
    parser.add_argument("--to", dest="to_date", required=True)
    parser.add_argument("--out", default=str(ROOT / "reports" / "ads-dashboard.html"))
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()

    started = report.timestamp()
    code = 1
    connection = None
    try:
        connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                   init=True)
        rows = pnl.load_rows(connection, args.from_date, args.to_date)
        totals = pnl.totals(rows)
        coverage = coverage_summary(connection, args.from_date, args.to_date)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(build_html(rows, totals, args.from_date, args.to_date,
                                  coverage), encoding="utf-8")
        sidecar = out.with_suffix(".json")
        sidecar.write_text(json.dumps(
            {"period": {"from": args.from_date, "to": args.to_date},
             "rows": rows, "totals": totals, "coverage": coverage},
            ensure_ascii=False, indent=2), encoding="utf-8")
        payload = report.envelope(
            TOOL, ok=len(rows), total=len(rows),
            scope={"from": args.from_date, "to": args.to_date},
            results=[{"html": str(out), "json": str(sidecar),
                      "rows": len(rows), "totals": totals}],
            checkpoint={"columns": list(COLUMNS), "coverage": coverage})
        code = 0
        print("vela_dashboard build: " + str(out) + " (" + str(len(rows))
              + " rows)", file=sys.stderr)
    except Exception as exc:  # noqa: BLE001
        path = report.write_incident(
            TOOL, args.from_date + ":" + args.to_date,
            {"reason": "unexpected", "message": type(exc).__name__},
            step="build", next_action="check the Ads database and the output path")
        payload = report.envelope(
            TOOL, scope={"from": args.from_date, "to": args.to_date},
            incident={"reason": "unexpected", "message": type(exc).__name__,
                      "next_action": "check the Ads database and the output path",
                      "evidence_ref": path, "attempts": 1})
        code = 1
    finally:
        if connection is not None:
            connection.close()

    payload["run"] = report.record_run(
        TOOL, args.from_date + ":" + args.to_date, code,
        {"ok": payload.get("ok"),
         "incident": (payload.get("incident") or {}).get("reason")}, started)
    if payload["run"] is None:
        print("warning: run row was not recorded", file=sys.stderr)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
