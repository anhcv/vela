#!/usr/bin/env python
"""Draft or review RSA copy offline.

draft   build two deterministic RSAs from the offer's facts
review  validate a JSON file containing RSAs

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 done/valid, 1 invalid input or creative, 2 a person must act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import creative, offer, report, store  # noqa: E402

TOOL = "ads_creative"


def next_action(reason: str) -> str:
    return {
        "missing_url": "run: python scripts/aff_offers.py export",
        "offer_not_found": "run: python scripts/aff_offers.py export",
        "offer_no_link": "run: python scripts/aff_offers.py export",
        "offer_not_open": "pick an open offer",
        "too_many_headlines": "keep at most 15 headlines per RSA",
        "too_few_headlines": "use at least 3 headlines per RSA",
        "headline_too_long": "shorten every headline to 30 characters",
        "duplicate_headline": "remove duplicate headlines",
        "description_too_long": "shorten every description to 90 characters",
        "missing_file": "pass a readable --file",
        "creative_invalid": "fix the RSA errors listed in the result",
        "file": "check the JSON path",
    }.get(reason, "read .local/incidents/ads/ and fix the input")


def load_json(path):
    try:
        with open(path, encoding="utf-8-sig") as stream:
            return json.load(stream)
    except (OSError, ValueError) as exc:
        raise creative.CreativeError("missing_file",
                                     "Cannot read the creative file: "
                                     + type(exc).__name__) from None


def command_draft(args):
    item = offer.load_offer(args.connection, args.offer, require_link=True,
                            require_open=False)
    rsas = creative.build_rsas(item, category=args.category)
    review = creative.review(rsas)
    payload = report.envelope(
        TOOL, ok=1, total=1, scope={"offer": item["offer_id"],
                                    "category": args.category},
        results=[{"offer_id": item["offer_id"], "category": args.category,
                  "rsas": rsas, "review": review}],
        checkpoint={"rsas": len(rsas), "valid": review["valid"]})
    print("ads_creative draft: " + item["offer_id"] + " " + str(len(rsas))
          + " RSAs, valid=" + str(review["valid"]), file=sys.stderr)
    return payload, 0


def command_review(args):
    data = load_json(args.file)
    rsas = data.get("rsas") if isinstance(data, dict) else data
    review = creative.review(rsas)
    payload = report.envelope(
        TOOL, ok=1 if review["valid"] else 0, total=review["count"],
        scope={"file": str(args.file)}, results=[review],
        checkpoint={"valid": review["valid"]})
    print("ads_creative review: " + str(review["count"]) + " RSAs, valid="
          + str(review["valid"]), file=sys.stderr)
    return payload, (0 if review["valid"] else 1)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["draft", "review"])
    parser.add_argument("--offer", help="offer id or partnership id for draft")
    parser.add_argument("--file", help="RSA JSON file for review")
    parser.add_argument("--category", default="Denim")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command == "draft" and not args.offer:
        parser.error("draft needs --offer")
    if args.command == "review" and not args.file:
        parser.error("review needs --file")

    started = report.timestamp()
    scope = args.offer or args.file or args.command
    connection = None
    code = 1
    try:
        connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                   init=True)
        args.connection = connection
        if args.command == "draft":
            payload, code = command_draft(args)
        else:
            payload, code = command_review(args)
    except (creative.CreativeError, offer.OfferError) as exc:
        reason = getattr(exc, "code", "creative_invalid")
        path = report.write_incident(TOOL, scope,
                                     {"reason": reason, "message": str(exc)[:400]},
                                     step=args.command, next_action=next_action(reason))
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": reason, "message": str(exc)[:400],
                      "next_action": next_action(reason), "evidence_ref": path,
                      "attempts": 1})
        code = getattr(exc, "exit_code", 1)
    except Exception as exc:  # noqa: BLE001 - one structured object on every path
        path = report.write_incident(
            TOOL, scope, {"reason": "unexpected", "message": type(exc).__name__},
            step=args.command, next_action=next_action("unexpected"))
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": "unexpected", "message": type(exc).__name__,
                      "next_action": next_action("unexpected"), "evidence_ref": path,
                      "attempts": 1})
        code = 1
    finally:
        if connection is not None:
            connection.close()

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
