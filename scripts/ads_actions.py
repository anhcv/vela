#!/usr/bin/env python
"""List, show or apply proposed Ads actions with mandatory re-checks.

apply  --commit --allow-live only. Re-checks expiry, guard, approval, envelope
       and live campaign state, then performs one committed mutate and a read-back.

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 done/skip, 1 invalid input, 2 a person must act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import actions, api, config, guard, launch, report, store  # noqa: E402

TOOL = "ads_actions"


def next_action(reason: str) -> str:
    return {
        "action_expired": "propose a fresh action",
        "state_changed": "re-read the campaign and rebuild the proposal",
        "guard_blocked": "arm the guard after reconciling the live state",
        "pause_unverified": "run ads_guard verify before applying actions",
        "approval_inactive": "prepare a current approval and envelope",
        "bid_above_pilot_max": "keep the bid at or below 500 VND",
        "commit_required": "apply needs --commit --allow-live",
        "unknown_outcome": "read the campaign back before retrying",
    }.get(reason, "read .local/incidents/ads/ and fix the action")


def build_client(args):
    settings = config.load(args.env, require=(
        "GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN"))
    return settings, api.GoogleAdsClient(settings)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["list", "show", "apply"])
    parser.add_argument("--action", type=int, help="action id")
    parser.add_argument("--status", help="list filter")
    parser.add_argument("--customer", help="customer id")
    parser.add_argument("--login-customer-id", help="MCC login-customer-id")
    parser.add_argument("--commit", action="store_true")
    parser.add_argument("--allow-live", action="store_true")
    parser.add_argument("--state", help="guard state path")
    parser.add_argument("--env", help="path to .env")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command in ("show", "apply") and not args.action:
        parser.error(args.command + " needs --action")

    started = report.timestamp()
    code = 1
    connection = None
    try:
        connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                   init=True)
        if args.command == "list":
            result = actions.list_actions(connection, args.status)
            payload = report.envelope(TOOL, ok=len(result), total=len(result),
                                      scope={"status": args.status}, results=result)
            code = 0
        elif args.command == "show":
            result = actions.load(connection, args.action)
            payload = report.envelope(TOOL, ok=1, total=1, results=[result])
            code = 0
        else:
            settings, client = build_client(args)
            customer = config.clean_customer_id(args.customer or settings.customer_id)
            approval = connection.execute(
                "SELECT * FROM launch_approvals WHERE state='active'"
                " ORDER BY approved_at DESC LIMIT 1").fetchone()
            result = actions.apply(
                connection, client, args.action, customer_id=customer,
                guard_state=guard.load_state(args.state),
                envelope=launch.active_envelope(connection),
                approval=dict(approval) if approval else None,
                login_customer_id=args.login_customer_id or settings.login_customer_id,
                commit=args.commit, allow_live=args.allow_live)
            payload = report.envelope(TOOL, ok=1, total=1, results=[result])
            code = 0
        print("ads_actions " + args.command + ": ok", file=sys.stderr)
    except actions.ActionError as exc:
        path = report.write_incident(TOOL, str(args.action or "list"),
                                     {"reason": exc.code, "message": str(exc)[:400]},
                                     step=args.command,
                                     next_action=next_action(exc.code))
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": exc.code, "message": str(exc)[:400],
                      "next_action": next_action(exc.code), "evidence_ref": path,
                      "attempts": 1})
        code = exc.exit_code
    except Exception as exc:  # noqa: BLE001
        path = report.write_incident(
            TOOL, str(args.action or "list"),
            {"reason": "unexpected", "message": type(exc).__name__},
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
        TOOL, str(args.action or args.command), code,
        {"ok": payload.get("ok"),
         "incident": (payload.get("incident") or {}).get("reason")}, started)
    if payload["run"] is None:
        print("warning: run row was not recorded", file=sys.stderr)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
