#!/usr/bin/env python
"""Capture Collabs analytics and payouts, import a report, or show status.

run     one account (--account) or every synced creator (--all)
import  a report file through the same capture contract
status  snapshots, payouts and watermarks from the Ads database

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 captured/stored, 1 contract or program error, 2 a person has to act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import report  # noqa: E402

from aff import config, db, harvest  # noqa: E402
from aff.errors import AffError  # noqa: E402

TOOL = "aff_harvest"


def build_client(creator):
    from ap import session as ap_session

    if creator.get("identity_id") is None or not creator.get("profile_id"):
        raise AffError("account", "Creator " + str(creator.get("id"))
                       + " has no identity or GPM profile", exit_code=2)
    try:
        return ap_session.client_for(int(creator["identity_id"]), creator["profile_id"])
    except Exception as exc:  # noqa: BLE001 - session failures need a person
        reason = getattr(exc, "reason", type(exc).__name__)
        message = "The Collabs session is unavailable: " + str(reason)[:120]
        raise AffError("auth_expired" if reason == "auth_expired" else "network",
                       message, step="session", exit_code=2) from None


def command_run(args):
    catalog = db.open_catalog(args.catalog)
    try:
        creators = (harvest.all_accounts(catalog) if args.all
                    else [harvest.resolve_account(catalog, args.account)])
    finally:
        catalog.close()
    if not creators:
        raise AffError("account", "No synced creators were found.", exit_code=2)

    results, failures, code = [], [], 0
    for creator in creators:
        try:
            client = build_client(creator)
            result = harvest.run_account(
                args.connection, creator, client, now=args.now,
                capture_id=args.capture_id, observed_at=args.observed_at,
                page_size=args.page_size,
                collection_start=args.collection_start,
                collection_end=args.collection_end)
            results.append(result)
            print("aff_harvest run: " + str(result["account"]) + " "
                  + result["observation_state"] + " " + str(result["partnerships"])
                  + " partnerships", file=sys.stderr)
        except AffError as exc:
            path = report.write_incident(
                TOOL, str(creator.get("id") or "account"),
                {"reason": exc.reason, "message": str(exc)[:400]},
                step=exc.step, next_action=exc.next_action, attempts=exc.attempts)
            failures.append({"account": creator.get("id"), "reason": exc.reason,
                             "message": str(exc)[:300],
                             "next_action": exc.next_action,
                             "evidence_ref": path})
            code = max(code, exc.exit_code)
            print("aff_harvest run: " + str(creator.get("id")) + " "
                  + exc.reason, file=sys.stderr)
    if failures and not results:
        raise AffError(failures[0]["reason"], failures[0]["message"],
                       step="run", exit_code=code)
    payload = report.envelope(
        TOOL, ok=sum(1 for item in results if item["observation_state"] == "complete"),
        total=len(creators), skipped=len(failures),
        scope={"accounts": [item["account"] for item in results],
               "source": "collabs_api"},
        results=results + failures,
        checkpoint={"watermarks": [item["watermark"] for item in results]})
    return payload, code


def command_import(args):
    catalog = db.open_catalog(args.catalog)
    try:
        result = harvest.import_file(args.connection, catalog, args.file, now=args.now)
    finally:
        catalog.close()
    payload = report.envelope(
        TOOL, ok=result["stored"], total=result["rows"], skipped=result["skipped"],
        scope={"account": result["account"], "source": result["source"]},
        results=[result], checkpoint={"watermark": result["watermark"]})
    print("aff_harvest import: " + str(result["stored"]) + " stored, "
          + str(result["skipped"]) + " already present", file=sys.stderr)
    return payload, 0


def command_status(args):
    state = harvest.status(args.connection)
    payload = report.envelope(
        TOOL, ok=state["snapshots"], total=state["snapshots"],
        scope={"accounts": [item["account_id"] for item in state["accounts"]]},
        results=[state], checkpoint={"watermarks": state["watermarks"]})
    print("aff_harvest status: " + str(state["snapshots"]) + " snapshots, "
          + str(state["payouts"]) + " payout rows", file=sys.stderr)
    return payload, 0


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["run", "import", "status"])
    parser.add_argument("--account", help="identity number, e.g. 15 or 0015")
    parser.add_argument("--all", action="store_true", help="every synced creator")
    parser.add_argument("--file", help="report file for import")
    parser.add_argument("--capture-id", help="reuse an existing capture id (replay)")
    parser.add_argument("--observed-at", help="reuse the original UTC observation time")
    parser.add_argument("--collection-start", help="reuse the original collection start")
    parser.add_argument("--collection-end", help="reuse the original collection end")
    parser.add_argument("--now", help="override the run clock (UTC)")
    parser.add_argument("--page-size", type=int, default=config.DEFAULT_PAGE_SIZE)
    parser.add_argument("--catalog", help="catalog database path (read-only)")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command == "run" and not (args.account or args.all):
        parser.error("run needs --account or --all")
    if args.command == "run" and args.account and args.all:
        parser.error("choose --account or --all, not both")
    if args.command == "import" and not args.file:
        parser.error("import needs --file")

    started = report.timestamp()
    scope = args.account or ("all" if args.all else args.command)
    args.connection = None
    code = 1
    try:
        args.connection = db.open_ads(args.db)
        handlers = {"run": command_run, "import": command_import,
                    "status": command_status}
        payload, code = handlers[args.command](args)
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
