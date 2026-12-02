#!/usr/bin/env python
"""Read the stored P&L with earned, pending, settled and cash as separate columns.

report  one row per offer for an exact period, plus totals.

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 reported, 1 configuration or database error.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import pnl, report, store  # noqa: E402

TOOL = "vela_pnl"


def load_rows(conn, start, end):
    return pnl.load_rows(conn, start, end)


def totals(rows):
    return pnl.totals(rows)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["report"])
    parser.add_argument("--from", dest="from_date", required=True)
    parser.add_argument("--to", dest="to_date", required=True)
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
        rows = load_rows(connection, args.from_date, args.to_date)
        payload = report.envelope(
            TOOL, ok=len(rows), total=len(rows),
            scope={"from": args.from_date, "to": args.to_date},
            results=rows,
            checkpoint={"totals": totals(rows),
                        "columns": ["earned", "pending", "settled", "cash"]})
        code = 0
        print("vela_pnl report: " + str(len(rows)) + " offers, spend "
              + str(totals(rows)["spend_vnd"]) + " VND, earned "
              + str(totals(rows)["earned"]) + " VND", file=sys.stderr)
    except Exception as exc:  # noqa: BLE001
        path = report.write_incident(
            TOOL, args.from_date + ":" + args.to_date,
            {"reason": "unexpected", "message": type(exc).__name__},
            step="report", next_action="check the Ads database and rerun")
        payload = report.envelope(
            TOOL, scope={"from": args.from_date, "to": args.to_date},
            incident={"reason": "unexpected", "message": type(exc).__name__,
                      "next_action": "check the Ads database and rerun",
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
