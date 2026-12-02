#!/usr/bin/env python
"""Join Ads cost with affiliate periods into one offer performance row.

run  compute and (with --commit) store the period in offer_performance.

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 done, 1 invalid input, 2 a person must act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import reconcile, report, store  # noqa: E402

TOOL = "ads_reconcile"


def next_action(reason: str) -> str:
    return {
        "not_bound": "stage the campaign first",
        "offer_not_found": "run: python scripts/aff_offers.py export",
        "date_invalid": "use YYYY-MM-DD dates with start <= end",
        "config": "fix the command arguments",
    }.get(reason, "read .local/incidents/ads/ and fix the input")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["run"])
    parser.add_argument("--offer", required=True)
    parser.add_argument("--from", dest="from_date", required=True)
    parser.add_argument("--to", dest="to_date", required=True)
    parser.add_argument("--fx-usd-vnd", type=int, default=25_500)
    parser.add_argument("--commit", action="store_true")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()

    started = report.timestamp()
    connection = None
    code = 1
    try:
        connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                   init=True)
        result = reconcile.run(connection, args.offer, args.from_date, args.to_date,
                               fx_usd_vnd=args.fx_usd_vnd, commit=args.commit)
        payload = report.envelope(
            TOOL, ok=1, total=1,
            scope={"offer": args.offer, "from": args.from_date, "to": args.to_date},
            results=[result],
            checkpoint={"coverage": result["coverage"],
                        "spend_vnd": result["spend_vnd"]})
        code = 0
        print("ads_reconcile run: " + result["offer_id"] + " spend "
              + str(result["spend_vnd"]) + " VND, earned " + str(result["earned"])
              + " VND, coverage " + result["coverage"], file=sys.stderr)
    except reconcile.ReconcileError as exc:
        path = report.write_incident(TOOL, args.offer,
                                     {"reason": exc.code, "message": str(exc)[:400]},
                                     step="run", next_action=next_action(exc.code))
        payload = report.envelope(
            TOOL, scope={"offer": args.offer},
            incident={"reason": exc.code, "message": str(exc)[:400],
                      "next_action": next_action(exc.code), "evidence_ref": path,
                      "attempts": 1})
        code = exc.exit_code
    except Exception as exc:  # noqa: BLE001
        path = report.write_incident(
            TOOL, args.offer, {"reason": "unexpected", "message": type(exc).__name__},
            step="run", next_action=next_action("unexpected"))
        payload = report.envelope(
            TOOL, scope={"offer": args.offer},
            incident={"reason": "unexpected", "message": type(exc).__name__,
                      "next_action": next_action("unexpected"), "evidence_ref": path,
                      "attempts": 1})
        code = 1
    finally:
        if connection is not None:
            connection.close()

    payload["run"] = report.record_run(
        TOOL, args.offer, code,
        {"ok": payload.get("ok"),
         "incident": (payload.get("incident") or {}).get("reason")}, started)
    if payload["run"] is None:
        print("warning: run row was not recorded", file=sys.stderr)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
