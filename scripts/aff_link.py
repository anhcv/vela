#!/usr/bin/env python
"""Check an affiliate link without touching it, or verify its destination once.

check               URL syntax, DNS, TLS and the declared destination. It never
                    sends an HTTP request to the tracking URL.
verify-destination  one deliberate GET, reserved durably before it is sent and
                    limited to once per link per day.

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 checked or recorded (or skipped by the daily limit), 1 bad input,
2 a person has to act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import report  # noqa: E402

from aff import config, db, link  # noqa: E402
from aff.errors import AffError  # noqa: E402

TOOL = "aff_link"


def resolve_link(args):
    if args.url:
        return "", args.url
    offer = link.resolve_offer(args.connection, args.offer or args.partnership)
    if not offer["link"]:
        raise AffError("offer", "Offer " + offer["offer_id"] + " has no link",
                       exit_code=1)
    return offer["offer_id"], offer["link"]


def command_check(args):
    offer_id, url = resolve_link(args)
    result = link.check_url(url, destination=args.destination, timeout=args.timeout)
    result["offer_id"] = offer_id
    payload = report.envelope(
        TOOL, ok=1 if result["ok"] else 0, total=1,
        scope={"offer": offer_id, "url_host": result["host"]}, results=[result])
    print("aff_link check: " + ("ok" if result["ok"] else "attention")
          + " " + result["host"] + " (0 tracking requests)", file=sys.stderr)
    return payload, 0


def command_verify(args):
    result = link.verify_destination(
        args.connection, args.offer or args.partnership,
        destination=args.destination, now=args.now, timeout=args.timeout)
    if result.get("skipped"):
        payload = report.envelope(
            TOOL, ok=0, total=1, skipped=1,
            scope={"offer": result["offer_id"]},
            results=[result], checkpoint={"last_observed_at":
                                          result.get("last_observed_at")})
        print("aff_link verify-destination: skipped, daily attempt already used",
              file=sys.stderr)
        return payload, 0
    payload = report.envelope(
        TOOL, ok=1, total=1, scope={"offer": result["offer_id"]},
        results=[result], checkpoint={"state": result["state"],
                                      "observed_at": result["observed_at"]})
    print("aff_link verify-destination: " + result["state"] + " ("
          + str(result["http_status"]) + ")", file=sys.stderr)
    return payload, 0


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["check", "verify-destination"])
    parser.add_argument("--offer", help="offer id")
    parser.add_argument("--partnership", help="partnership id")
    parser.add_argument("--url", help="URL for check (no database lookup)")
    parser.add_argument("--destination", help="declared destination URL or host")
    parser.add_argument("--timeout", type=int, default=5)
    parser.add_argument("--now", help="override the UTC observation time (replay)")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command == "check" and not (args.url or args.offer or args.partnership):
        parser.error("check needs --url, --offer or --partnership")
    if args.command == "verify-destination" and not (args.offer or args.partnership):
        parser.error("verify-destination needs --offer or --partnership")

    started = report.timestamp()
    scope = args.offer or args.partnership or "url"
    args.connection = None
    code = 1
    try:
        args.connection = db.open_ads(args.db)
        if args.command == "check":
            payload, code = command_check(args)
        else:
            payload, code = command_verify(args)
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
