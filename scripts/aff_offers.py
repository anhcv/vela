#!/usr/bin/env python
"""Export, list or show affiliate offers from the read-only catalog.

export  upsert one offer and its immutable term version per partnership
list    read offers from the Ads database, optionally filtered
show    read one offer with its versions and link observations

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 done, 1 configuration or program error, 2 a person has to act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import report  # noqa: E402

from aff import config, db, offers  # noqa: E402
from aff.errors import AffError  # noqa: E402

TOOL = "aff_offers"


def command_export(args):
    catalog = db.open_catalog()
    try:
        summary = offers.export_offers(args.connection, catalog)
    finally:
        catalog.close()
    payload = report.envelope(
        TOOL, ok=summary["offers"], total=summary["offers"],
        scope={"catalog": str(config.CATALOG_DB), "ads_db": str(args.db or config.ADS_DB)},
        results=[summary],
        checkpoint={"offers": summary["offers"], "link_states": summary["link_states"]},
    )
    print(f"aff_offers export: {summary['offers']} offers, {summary['open']} open, "
          f"{summary['offers_with_link']} with link, {summary['awaiting_link']} awaiting",
          file=sys.stderr)
    return payload, 0


def command_list(args):
    rows = offers.list_offers(args.connection, status=args.status,
                              link_state=args.link_state)
    payload = report.envelope(TOOL, ok=len(rows), total=len(rows),
                              scope={"status": args.status, "link_state": args.link_state},
                              results=rows)
    print(f"aff_offers list: {len(rows)} offers", file=sys.stderr)
    return payload, 0


def command_show(args):
    value = args.offer or args.partnership
    item = offers.show_offer(args.connection, value)
    payload = report.envelope(TOOL, ok=1, total=1, scope={"offer": item["id"]},
                              results=[item])
    print(f"aff_offers show: {item['id']} ({item['brand_name']})", file=sys.stderr)
    return payload, 0


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["export", "list", "show"])
    parser.add_argument("--offer", help="offer id for show")
    parser.add_argument("--partnership", help="partnership id for show")
    parser.add_argument("--status", choices=["open", "inactive"], help="list filter")
    parser.add_argument("--link-state", choices=list(config.LINK_STATES),
                        help="list filter")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command == "show" and not (args.offer or args.partnership):
        parser.error("show needs --offer or --partnership")

    started = report.timestamp()
    scope = args.offer or args.partnership or args.command
    args.connection = None
    code = 1
    try:
        args.connection = db.open_ads(args.db)
        handlers = {"export": command_export, "list": command_list, "show": command_show}
        payload, code = handlers[args.command](args)
    except AffError as exc:
        path = report.write_incident(
            TOOL, scope, {"reason": exc.reason, "message": str(exc)[:400]},
            step=args.command, next_action=exc.next_action, attempts=exc.attempts)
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
