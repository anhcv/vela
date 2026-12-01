#!/usr/bin/env python
"""Evaluate pilot economics for one offer.

evaluate  commission per order, break-even CPC per CVR, and ROAS at the 500 VND
          pilot bid. AOV is an explicit, labelled assumption until the first
          real order.

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 evaluated, 1 invalid input or missing configuration, 2 a person must act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import econ, offer, report, store  # noqa: E402

TOOL = "ads_econ"


def next_action(reason: str) -> str:
    return {
        "offer_not_found": "run: python scripts/aff_offers.py export",
        "offer_no_link": "run: python scripts/aff_offers.py export",
        "offer_not_open": "pick an open offer; check the catalog partnership status",
        "commission_unsupported": "record one PERCENTAGE commission rule for this offer",
        "commission_invalid": "fix the stored commission rules in the catalog",
        "aov_invalid": "pass a positive --aov-vnd",
        "cvr_invalid": "pass CVR values between 0 and 1, e.g. --cvr 0.002,0.0028",
        "bid_above_pilot_max": "use the 500 VND pilot bid; never raise it in code",
        "bid_at_or_above_hard_ceiling": "the 1,000 VND ceiling is absolute; stop and report",
        "bid_invalid": "pass a non-negative integer bid in VND",
        "ads_db": "check .local/vela-ads.sqlite3 and rerun",
        "config": "fix the command arguments",
    }.get(reason, "read .local/incidents/ads/ and fix the input")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["evaluate"])
    parser.add_argument("--offer", required=True, help="offer id or partnership id")
    parser.add_argument("--aov-vnd", required=True, type=int,
                        help="estimated average order value in VND")
    parser.add_argument("--cvr", default="",
                        help="comma list of CVRs, e.g. 0.002,0.0028,0.004")
    parser.add_argument("--cpc", type=int, default=econ.PILOT_MAX_CPC_VND,
                        help="pilot CPC to test (default 500)")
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
        item = offer.load_offer(connection, args.offer)
        cvrs = [value.strip() for value in args.cvr.split(",") if value.strip()] or None
        result = econ.evaluate(item, args.aov_vnd, cvrs, pilot_cpc_vnd=args.cpc)
        payload = report.envelope(
            TOOL, ok=1, total=1,
            scope={"offer": item["offer_id"], "aov_vnd": args.aov_vnd,
                   "pilot_cpc_vnd": args.cpc},
            results=[result],
            checkpoint={"break_even_cvr_percent": result["break_even_cvr_percent"]})
        code = 0
        print("ads_econ evaluate: " + item["offer_id"] + " commission/order "
              + str(result["commission_per_order_vnd"]) + " VND, break-even CVR "
              + str(result["break_even_cvr_percent"]) + "%", file=sys.stderr)
    except offer.OfferError as exc:
        path = report.write_incident(TOOL, args.offer,
                                     {"reason": exc.code, "message": str(exc)[:400]},
                                     step="evaluate", next_action=next_action(exc.code))
        payload = report.envelope(
            TOOL, scope={"offer": args.offer},
            incident={"reason": exc.code, "message": str(exc)[:400],
                      "next_action": next_action(exc.code), "evidence_ref": path,
                      "attempts": 1})
        code = exc.exit_code
    except econ.BidRejected as exc:
        path = report.write_incident(TOOL, args.offer,
                                     {"reason": exc.code, "message": str(exc)[:400]},
                                     step="evaluate", next_action=next_action(exc.code))
        payload = report.envelope(
            TOOL, scope={"offer": args.offer},
            incident={"reason": exc.code, "message": str(exc)[:400],
                      "next_action": next_action(exc.code), "evidence_ref": path,
                      "attempts": 1})
        code = 1
    except Exception as exc:  # noqa: BLE001 - one structured object on every path
        path = report.write_incident(
            TOOL, args.offer, {"reason": "unexpected", "message": type(exc).__name__},
            step="evaluate", next_action=next_action("unexpected"))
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
