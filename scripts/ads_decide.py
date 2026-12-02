#!/usr/bin/env python
"""Proposal-only decisions from stored offer performance.

evaluate  spend, earned, ROAS and a hold/pause/scale proposal. --commit writes a
          proposed action row for a pause; it never calls Google Ads.

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 evaluated, 1 invalid input/configuration.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import decide, report, store  # noqa: E402

TOOL = "ads_decide"


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["evaluate"])
    parser.add_argument("--offer", required=True)
    parser.add_argument("--from", dest="from_date", required=True)
    parser.add_argument("--to", dest="to_date", required=True)
    parser.add_argument("--commit", action="store_true",
                        help="write a proposed action row (no Google Ads call)")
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
        result = (decide.propose(connection, args.offer, args.from_date, args.to_date)
                  if args.commit else
                  decide.evaluate(connection, args.offer, args.from_date, args.to_date))
        payload = report.envelope(
            TOOL, ok=1, total=1,
            scope={"offer": args.offer, "from": args.from_date, "to": args.to_date},
            results=[result],
            checkpoint={"proposal": result["proposal"], "reason": result["reason"]})
        code = 0
        print("ads_decide: " + result["proposal"] + " (" + result["reason"] + ")",
              file=sys.stderr)
    except Exception as exc:  # noqa: BLE001
        path = report.write_incident(
            TOOL, args.offer, {"reason": "unexpected", "message": type(exc).__name__},
            step="evaluate", next_action="check the offer performance row")
        payload = report.envelope(
            TOOL, scope={"offer": args.offer},
            incident={"reason": "unexpected", "message": type(exc).__name__,
                      "next_action": "check the offer performance row",
                      "evidence_ref": path, "attempts": 1})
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
