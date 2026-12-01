#!/usr/bin/env python
"""Reconcile consecutive complete captures into offer period deltas.

A decrease is a signed correction; a source reset or scope/currency change is a
new baseline with unknown deltas. Identical totals at a later capture are kept
as a zero-delta period. Cash is never written here.

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 reconciled or skipped, 1 configuration or program error.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import report  # noqa: E402

from aff import config, db, reconcile  # noqa: E402
from aff.errors import AffError  # noqa: E402

TOOL = "aff_reconcile"


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["run"])
    parser.add_argument("--window", type=int, default=config.DEFAULT_WINDOW_DAYS,
                        help="lookback days for the later capture (0 = all)")
    parser.add_argument("--now", help="override the run clock (UTC)")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()

    started = report.timestamp()
    scope = "window:" + str(args.window)
    args.connection = None
    code = 1
    try:
        args.connection = db.open_ads(args.db)
        result = reconcile.run(args.connection, window_days=args.window, now=args.now)
        payload = report.envelope(
            TOOL, ok=result["periods"], total=result["offers"],
            skipped=result["skipped"],
            scope={"window_days": result["window_days"], "from": result["from"],
                   "to": result["to"]},
            results=result["results"],
            checkpoint={"pairs": result["pairs"],
                        "partial_snapshots": result["partial_snapshots"]})
        code = 0
        print("aff_reconcile run: " + str(result["periods"]) + " periods, "
              + str(result["partial_snapshots"]) + " partial snapshots ignored",
              file=sys.stderr)
    except AffError as exc:
        path = report.write_incident(
            TOOL, scope, {"reason": exc.reason, "message": str(exc)[:400]},
            step=exc.step, next_action=exc.next_action, attempts=exc.attempts)
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": exc.reason, "message": str(exc)[:400],
                      "next_action": exc.next_action, "evidence_ref": path,
                      "attempts": exc.attempts})
        code = exc.exit_code
    except Exception as exc:  # noqa: BLE001 - one structured object on every path
        path = report.write_incident(
            TOOL, scope, {"reason": "unexpected", "message": type(exc).__name__},
            step=args.command, next_action=config.NEXT_ACTION["unexpected"], attempts=1)
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": "unexpected", "message": type(exc).__name__,
                      "next_action": config.NEXT_ACTION["unexpected"],
                      "evidence_ref": path, "attempts": 1})
        code = 1
    finally:
        if args.connection is not None:
            args.connection.close()

    payload["run"] = report.record_run(
        TOOL, scope, code,
        {"ok": payload.get("ok"),
         "incident": (payload.get("incident") or {}).get("reason")}, started)
    if payload["run"] is None:
        print("warning: run row was not recorded", file=sys.stderr)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
