#!/usr/bin/env python
"""Collect daily campaign cost with explicit coverage, or show coverage status.

collect  read a date window from Google Ads; --commit writes ads_cost_daily and
         report_coverage. Without --commit nothing is stored.
status   read stored coverage and cost rows.

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 collected/reported, 1 invalid input, 2 a person must act.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import api, config, metrics, report, store  # noqa: E402

TOOL = "ads_metrics"


def next_action(reason: str) -> str:
    return {
        "auth_expired": "refresh the Google Ads credentials",
        "permission_denied": "grant read access to customer 2600015713",
        "quota": "wait for the quota window and retry",
        "transient": "retry the read; coverage was not marked complete",
        "partial_result": "the page cap was reached; coverage is partial, do not claim zero",
        "not_bound": "stage a campaign and create the binding first",
        "campaign_invalid": "pass a numeric --campaign",
        "date_invalid": "use YYYY-MM-DD dates with start <= end",
        "config": "fix the .env credentials and the command arguments",
    }.get(reason, "read .local/incidents/ads/ and fix the configuration")


def build_client(args):
    settings = config.load(args.env, require=(
        "GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN"))
    return settings, api.GoogleAdsClient(settings)


def customer_id(args, settings) -> str:
    value = args.customer or settings.customer_id
    if not value:
        raise config.ConfigError("missing --customer or GOOGLE_ADS_CUSTOMER_ID")
    return config.clean_customer_id(value)


def active_campaign(conn, offer_id=None) -> str:
    query = ("SELECT campaign_id FROM campaign_bindings WHERE effective_to IS NULL")
    params = ()
    if offer_id:
        query += (" AND offer_version_id IN (SELECT id FROM offer_versions"
                  " WHERE offer_id=?)")
        params = (offer_id,)
    rows = conn.execute(query, params).fetchall()
    if not rows:
        raise metrics.MetricsError("not_bound", "No active campaign binding exists.",
                                   exit_code=2)
    if len(rows) > 1:
        raise metrics.MetricsError("not_bound",
                                   "More than one active campaign binding exists.",
                                   exit_code=2)
    return rows[0][0]


def command_collect(args):
    campaign_id = args.campaign or active_campaign(args.connection, args.offer)
    if args.from_date or args.to_date:
        if not (args.from_date and args.to_date):
            raise metrics.MetricsError("date_invalid",
                                       "pass both --from and --to")
        start, end = args.from_date, args.to_date
    else:
        start, end = metrics.last_complete_window(args.days)
    result = metrics.collect(args.client, args.connection, args.customer,
                             campaign_id, start, end,
                             login_customer_id=args.login_customer_id,
                             commit=args.commit)
    code = 0
    if result["state"] == "failed" and result["error"] in (
            "auth_expired", "permission_denied", "quota"):
        code = 2
    payload = report.envelope(
        TOOL, ok=1 if result["state"] == "complete" else 0,
        total=1, skipped=0,
        scope={"customer": args.customer, "campaign": str(campaign_id),
               "from": start, "to": end},
        results=[result],
        checkpoint={"state": result["state"], "dates": result["dates"],
                    "currency": result["currency"]})
    print("ads_metrics collect: " + result["state"] + " " + str(result["dates"])
          + " dates, " + str(result["spend_micros"]) + " micros, commit="
          + str(result["commit"]), file=sys.stderr)
    return payload, code


def command_status(args):
    state = metrics.status(args.connection, args.campaign)
    payload = report.envelope(
        TOOL, ok=state["cost_rows"], total=state["cost_rows"],
        scope={"campaign": args.campaign}, results=[state],
        checkpoint={"last_checked_at": state["last_checked_at"]})
    print("ads_metrics status: " + str(state["coverage"]), file=sys.stderr)
    return payload, 0


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["collect", "status"])
    parser.add_argument("--campaign", help="campaign id")
    parser.add_argument("--offer", help="offer id used to find the active binding")
    parser.add_argument("--from", dest="from_date", help="start date YYYY-MM-DD")
    parser.add_argument("--to", dest="to_date", help="end date YYYY-MM-DD")
    parser.add_argument("--days", type=int, default=7,
                        help="last complete account days when --from/--to are omitted")
    parser.add_argument("--customer", help="customer id (default: GOOGLE_ADS_CUSTOMER_ID)")
    parser.add_argument("--login-customer-id", help="MCC id used as login-customer-id")
    parser.add_argument("--commit", action="store_true",
                        help="write ads_cost_daily and report_coverage")
    parser.add_argument("--env", help="path to .env")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command == "collect" and not (args.campaign or args.offer):
        parser.error("collect needs --campaign or --offer")

    started = report.timestamp()
    scope = args.campaign or args.offer or args.command
    connection = None
    code = 1
    try:
        connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                   init=True)
        args.connection = connection
        if args.command == "status":
            payload, code = command_status(args)
        else:
            settings, client = build_client(args)
            args.client = client
            args.customer = customer_id(args, settings)
            args.login_customer_id = args.login_customer_id or settings.login_customer_id
            payload, code = command_collect(args)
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
    except metrics.MetricsError as exc:
        path = report.write_incident(TOOL, scope,
                                     {"reason": exc.code, "message": str(exc)[:400]},
                                     step=args.command,
                                     next_action=next_action(exc.code))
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
