#!/usr/bin/env python
"""Record the AOV a person decides to underwrite for one offer.

set   store an AOV with a note and a source
show  read the stored assumption
list  every stored assumption

The engine reads this before it falls back to a page median or to 1,000,000.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import assumptions, offer, report, store  # noqa: E402

TOOL = "ads_aov"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["set", "show", "list"])
    parser.add_argument("--offer", help="offer id or partnership id")
    parser.add_argument("--aov-vnd", type=int, help="average order value in VND")
    parser.add_argument("--note", default="", help="why this number")
    parser.add_argument("--source", default="operator")
    parser.add_argument("--db", help="Ads database path")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    started = report.timestamp()
    code = 0
    connection = None
    try:
        if args.command == "set":
            if not (args.offer and args.aov_vnd):
                parser.error("set needs --offer and --aov-vnd")
            connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                       init=True)
            item = offer.load_offer(connection, args.offer, require_commission=False)
            entry = assumptions.set_aov(
                item["offer_id"], args.aov_vnd, note=args.note, source=args.source,
                now=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
            results = [{"offer_id": item["offer_id"],
                        "brand": item.get("brand_name"), **entry}]
        elif args.command == "show":
            if not args.offer:
                parser.error("show needs --offer")
            results = [{"offer": args.offer,
                        "assumption": assumptions.get_aov(args.offer)}]
        else:
            results = [{"offer_id": key, **value}
                       for key, value in sorted(assumptions.load().items())]
        payload = report.envelope(TOOL, ok=1, total=len(results), results=results)
    except (assumptions.AssumptionError, offer.OfferError) as error:
        payload = report.envelope(
            TOOL, scope={"offer": args.offer or ""},
            incident={"reason": getattr(error, "code", "aov"), "message": str(error)[:300],
                      "next_action": "pass a positive AOV in VND", "attempts": 1})
        code = 1
    finally:
        if connection is not None:
            connection.close()
    payload["run"] = report.record_run(TOOL, args.offer or args.command, code,
                                       {"ok": payload.get("ok")}, started)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
