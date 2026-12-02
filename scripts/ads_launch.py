#!/usr/bin/env python
"""Prepare spend approvals/envelopes, enable the pilot, or pause it.

prepare  create the active 7-day approval and envelope (no Google Ads call)
enable   --commit --allow-live only: re-check guard, approval and envelope, then
         enable the PAUSED campaign for enable_date + 6
pause    update the campaign to PAUSED and read it back
status   show approvals, envelopes and campaign state

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 done/skip, 1 invalid input, 2 a person must act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import api, config, guard, launch, report, store  # noqa: E402

TOOL = "ads_launch"


def next_action(reason: str) -> str:
    return {
        "approval_inactive": "run ads_launch prepare for today's tranche",
        "approval_stale": "prepare a new approval that starts today",
        "envelope_missing": "run ads_launch prepare",
        "guard_disarmed": "arm the guard only after reconciling the live state",
        "guard_killed": "investigate the kill switch before enabling",
        "pause_unverified": "run ads_guard verify --campaign ... before enabling",
        "commit_required": "enable needs --commit --allow-live",
        "campaign_state": "read the campaign back; it is not PAUSED",
        "campaign_not_found": "check the campaign id",
        "tranche_invalid": "use exactly seven calendar days",
        "daily_cap_invalid": "daily cap must be <= 1,000,000 VND",
        "bid_cap_invalid": "bid cap must be <= 500 VND",
        "total_cap_invalid": "total cap must be <= 20,000,000 VND",
        "config": "fix the .env credentials and the command arguments",
    }.get(reason, "read .local/incidents/ads/ and fix the input")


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
    parser.add_argument("command", choices=["prepare", "enable", "pause", "status"])
    parser.add_argument("--offer", help="offer id for prepare")
    parser.add_argument("--customer", help="customer id")
    parser.add_argument("--login-customer-id", help="MCC login-customer-id")
    parser.add_argument("--start", help="tranche start YYYY-MM-DD")
    parser.add_argument("--end", help="tranche end YYYY-MM-DD")
    parser.add_argument("--approved-by", default="owner")
    parser.add_argument("--daily-cap", type=int, default=launch.DAILY_CAP_VND)
    parser.add_argument("--bid-cap", type=int, default=launch.BID_CAP_VND)
    parser.add_argument("--bid-cap-brand", type=int, default=launch.BID_CAP_BRAND_VND,
                        help="brand bid cap in VND (approved: 3,000)")
    parser.add_argument("--total-cap", type=int, default=launch.TOTAL_CAP_VND)
    parser.add_argument("--campaign", help="campaign id")
    parser.add_argument("--approval", help="approval id for enable")
    parser.add_argument("--envelope", help="envelope id for enable")
    parser.add_argument("--reason", default="manual")
    parser.add_argument("--state", help="guard state path")
    parser.add_argument("--commit", action="store_true")
    parser.add_argument("--allow-live", action="store_true")
    parser.add_argument("--env", help="path to .env")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command == "prepare" and not (args.offer and args.start and args.end):
        parser.error("prepare needs --offer --start --end")
    if args.command in ("enable", "pause") and not args.campaign:
        parser.error(args.command + " needs --campaign")
    if args.command == "enable" and not (args.approval and args.envelope):
        parser.error("enable needs --approval and --envelope")

    started = report.timestamp()
    scope = args.campaign or args.offer or args.command
    connection = None
    code = 1
    try:
        connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                   init=True)
        if args.command == "prepare":
            settings, client = None, None
            customer = args.customer
            if not customer:
                settings = config.load(args.env)
                customer = settings.customer_id
            if not customer:
                raise config.ConfigError("prepare needs --customer")
            result = launch.prepare(
                connection, args.offer, args.start, args.end,
                customer_id=config.clean_customer_id(customer),
                approved_by=args.approved_by, daily_cap_vnd=args.daily_cap,
                bid_cap_vnd=args.bid_cap, total_cap_vnd=args.total_cap,
                bid_cap_brand_vnd=args.bid_cap_brand)
            payload = report.envelope(TOOL, ok=1, total=1,
                                      scope={"offer": args.offer},
                                      results=[result],
                                      checkpoint={"approval_id": result["approval_id"],
                                                  "envelope_id": result["envelope_id"]})
            code = 0
            print("ads_launch prepare: " + result["approval_id"] + " / "
                  + result["envelope_id"], file=sys.stderr)
        elif args.command == "status":
            approvals = [dict(row) for row in connection.execute(
                "SELECT * FROM launch_approvals ORDER BY approved_at DESC LIMIT 10")]
            envelopes = [dict(row) for row in connection.execute(
                "SELECT * FROM envelopes ORDER BY effective_from DESC LIMIT 10")]
            states = [dict(row) for row in connection.execute(
                "SELECT * FROM campaign_state ORDER BY checked_at DESC LIMIT 10")]
            payload = report.envelope(TOOL, ok=1, total=1, results=[
                {"approvals": approvals, "envelopes": envelopes,
                 "campaign_state": states}])
            code = 0
        else:
            settings, client = build_client(args)
            customer = customer_id(args, settings)
            login = args.login_customer_id or settings.login_customer_id
            if args.command == "enable":
                result = launch.enable(
                    client, connection, args.campaign, args.approval, args.envelope,
                    customer_id=customer, guard_state=guard.load_state(args.state),
                    login_customer_id=login, commit=args.commit,
                    allow_live=args.allow_live)
            else:
                result = launch.pause(client, connection, args.campaign,
                                      customer_id=customer, reason=args.reason,
                                      login_customer_id=login, commit=args.commit)
            payload = report.envelope(TOOL, ok=1, total=1,
                                      scope={"campaign": args.campaign},
                                      results=[result])
            code = 0 if not result.get("skipped") else 0
            print("ads_launch " + args.command + ": " + str(result), file=sys.stderr)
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
    except launch.LaunchError as exc:
        path = report.write_incident(TOOL, scope,
                                     {"reason": exc.code, "message": str(exc)[:400]},
                                     step=args.command, next_action=next_action(exc.code))
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": exc.code, "message": str(exc)[:400],
                      "next_action": next_action(exc.code), "evidence_ref": path,
                      "attempts": 1})
        code = exc.exit_code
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
        code = 1 if summary["reason"] in {"invalid_request", "invalid_response"} else 2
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
