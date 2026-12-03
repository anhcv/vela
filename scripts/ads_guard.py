#!/usr/bin/env python
"""Spend guard: check spend, pause on a breach, and keep a durable kill switch.

check   one read; with --commit it may pause and records guard_events
run     repeated checks with an interval (the scheduler entry point)
stop    engage the durable kill switch
arm     clear the kill switch and the disarmed flag
disarm  mark the guard disarmed (after a restore)
verify  clear an unverified pause only after a PAUSED read-back
status  show the state file and recent guard events

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 checked/acted, 1 invalid input, 2 a person must act.
"""

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import api, config, guard, launch, report, store  # noqa: E402

TOOL = "ads_guard"


def next_action(reason: str) -> str:
    return {
        "auth_expired": "refresh the Google Ads credentials",
        "permission_denied": "grant read/write access to customer 2600015713",
        "pause_unverified": "read the campaign back; run ads_guard verify --campaign ...",
        "guard_disarmed": "arm the guard after reconciling the live state",
        "kill_switch": "the kill switch is engaged; investigate before arming",
        "config": "fix the command arguments and .env",
    }.get(reason, "read .local/incidents/ads/ and the guard state")


def build_client(args):
    settings = config.load(args.env, require=(
        "GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN"))
    return settings, api.GoogleAdsClient(settings)


def customer_id(args, settings) -> str:
    value = args.customer or settings.customer_id
    if not value:
        raise config.ConfigError("missing --customer or GOOGLE_ADS_CUSTOMER_ID")
    return config.clean_customer_id(value)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["check", "run", "stop", "status",
                                            "arm", "disarm", "verify"])
    parser.add_argument("--campaign", help="campaign id")
    parser.add_argument("--all-bindings", action="store_true",
                        help="check every campaign that has an active binding")
    parser.add_argument("--customer", help="customer id")
    parser.add_argument("--login-customer-id", help="MCC login-customer-id")
    parser.add_argument("--interval", type=int, default=300)
    parser.add_argument("--max-seconds", type=int, default=0)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--commit", action="store_true")
    parser.add_argument("--state", help="guard state path (default: .local)")
    parser.add_argument("--env", help="path to .env")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command in ("check", "run", "verify") and not (
            args.campaign or (args.all_bindings and args.command != "verify")):
        parser.error(args.command + " needs --campaign or --all-bindings")

    started = report.timestamp()
    scope = args.campaign or args.command
    connection = None
    code = 1
    try:
        if args.command == "status":
            state = guard.load_state(args.state)
            events = []
            try:
                connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                           init=True)
                events = [dict(row) for row in connection.execute(
                    "SELECT * FROM guard_events ORDER BY id DESC LIMIT 20")]
            except Exception:  # noqa: BLE001 - status still reports the state file
                connection = None
            payload = report.envelope(TOOL, ok=1, total=1, results=[
                {"state": state, "recent_events": events}])
            print("ads_guard status: " + state.get("last_reason", ""), file=sys.stderr)
            code = 0
        elif args.command in ("stop", "arm", "disarm"):
            if args.command == "stop":
                state = guard.kill(args.state)
            elif args.command == "arm":
                state = guard.arm(args.state)
            else:
                state = guard.disarm(args.state)
            payload = report.envelope(TOOL, ok=1, total=1, results=[state])
            print("ads_guard " + args.command + ": " + state.get("last_reason", ""),
                  file=sys.stderr)
            code = 0
        else:
            settings, client = build_client(args)
            customer = customer_id(args, settings)
            login = args.login_customer_id or settings.login_customer_id
            connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                       init=True)
            if args.command == "verify":
                result = guard.verify_pause(connection, client, customer,
                                            args.campaign, login_customer_id=login,
                                            state_path=args.state)
                payload = report.envelope(TOOL, ok=1 if result["status"] == "PAUSED" else 0,
                                          total=1, results=[result])
                code = 0 if result["status"] == "PAUSED" else 2
            else:
                envelope = launch.active_envelope(connection)
                campaigns = [args.campaign] if args.campaign else [
                    str(row[0]) for row in connection.execute(
                        "SELECT campaign_id FROM campaign_bindings"
                        " WHERE effective_to IS NULL ORDER BY id")]
                if not campaigns:
                    raise config.ConfigError("no active campaign binding to guard")
                results = []
                deadline = time.time() + (args.max_seconds or 0)
                while True:
                    for campaign in campaigns:
                        result = guard.check(connection, client, customer, campaign,
                                             login_customer_id=login,
                                             commit=args.commit or args.command == "run",
                                             state_path=args.state, envelope=envelope)
                        result["campaign_id"] = campaign
                        results.append(result)
                        if result.get("action") in ("paused", "pause_failed",
                                                    "pause_unverified", "blocked"):
                            code = 0 if result.get("action") == "paused" else 2
                        else:
                            code = 0
                    if args.command == "check" or args.once:
                        break
                    if args.max_seconds and time.time() >= deadline:
                        break
                    time.sleep(max(1, args.interval))
                payload = report.envelope(
                    TOOL, ok=1, total=len(results), results=results,
                    checkpoint={"last": results[-1] if results else None})
            print("ads_guard " + args.command + ": "
                  + str(payload.get("checkpoint", {}).get("last", {})), file=sys.stderr)
    except config.ConfigError as exc:
        path = report.write_incident(TOOL, scope,
                                     {"reason": "config", "message": str(exc)[:400]},
                                     step=args.command, next_action=next_action("config"))
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": "config", "message": str(exc)[:400],
                      "next_action": next_action("config"), "evidence_ref": path,
                      "attempts": 1})
        code = 1
    except api.AdsError as exc:
        summary = api.error_summary(exc)
        path = report.write_incident(TOOL, scope, summary, step=args.command,
                                     next_action=next_action(summary["reason"]))
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": summary["reason"], "message": summary["message"],
                      "request_id": summary["request_id"],
                      "next_action": next_action(summary["reason"]),
                      "evidence_ref": path, "attempts": 1})
        code = 2
    except Exception as exc:  # noqa: BLE001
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
