#!/usr/bin/env python
"""Inspect the Google Ads account tree through the MCC.

list        accessible customer ids for the current credentials
inspect     query one client account through the login customer and report
            currency, time zone, status, account type and proven access
capability  inspect plus a read/mutate capability statement

Exit 0 when the account answered, 1 on configuration or request errors (a bad
query is a programming error), 2 when a person has to act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import api, config, report  # noqa: E402

TOOL = "ads_account"


def next_action(reason: str, customer: str) -> str:
    return {
        "auth_expired": "run: python scripts/ads_auth.py login",
        "access_level_test_only": "apply for Explorer access: the project is still on Test access",
        "permission_denied": "grant the Google account access to customer " + customer + " under the MCC",
        "customer_not_found": "check GOOGLE_ADS_CUSTOMER_ID and that it sits under the login customer",
        "customer_not_enabled": "finish setup for customer " + customer + " in the Google Ads UI",
        "manager_account": "pass a client account id, not the manager account",
        "quota": "wait for the quota window and retry",
        "transient": "retry; if it repeats, read .local/incidents/ads/",
        "invalid_request": "fix the query or the request: this is a code error, not an account error",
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


def inspect_node(client, cid, login):
    try:
        node = client.customer(cid, login_customer_id=login)
    except api.AdsError as exc:
        exc.customer = cid
        raise
    returned = str(node.get("id", "") or "")
    if returned != cid:
        raise api.InvalidResponse("customer query returned a different id")
    if node.get("manager"):
        raise api.NotAClientAccount("customer " + cid + " is a manager account")
    account_type = "test" if node.get("testAccount") else "production"
    return {
        "customer_id": returned or cid,
        "descriptive_name": node.get("descriptiveName", ""),
        "currency_code": node.get("currencyCode", ""),
        "time_zone": node.get("timeZone", ""),
        "status": node.get("status", ""),
        "account_type": account_type,
        "production_access": "proven" if account_type == "production" else "not_proven",
        "login_customer_id": login,
        "request_id": client.last_request_id,
    }


def cmd_list(args):
    settings, client = build_client(args)
    customers = client.list_accessible_customers()
    return report.envelope(TOOL, ok=1, total=len(customers),
                           scope={"login_customer_id": settings.login_customer_id},
                           results=[{"customers": customers}]), 0


def cmd_inspect(args):
    settings, client = build_client(args)
    cid = customer_id(args, settings)
    login = args.login_customer_id or settings.login_customer_id
    return report.envelope(TOOL, ok=1, total=1, scope={"customer": cid},
                           results=[inspect_node(client, cid, login)]), 0


def cmd_capability(args):
    settings, client = build_client(args)
    cid = customer_id(args, settings)
    login = args.login_customer_id or settings.login_customer_id
    result = inspect_node(client, cid, login)
    result.update({
        "read": True,
        "mutate": "not_probed",
        "note": "mutate is probed with validate_only on a test account during P3",
    })
    return report.envelope(TOOL, ok=1, total=1, scope={"customer": cid},
                           results=[result]), 0


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["list", "inspect", "capability"])
    parser.add_argument("--customer", help="customer id, dashes allowed")
    parser.add_argument("--login-customer-id", help="MCC id used as login-customer-id header")
    parser.add_argument("--env", help="path to .env")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    started = report.timestamp()

    handlers = {"list": cmd_list, "inspect": cmd_inspect, "capability": cmd_capability}
    try:
        payload, code = handlers[args.command](args)
    except config.ConfigError as exc:
        payload = report.envelope(TOOL, incident={"reason": "config", "message": str(exc),
                                                  "next_action": "fill the missing .env values"})
        payload["run"] = report.record_run(TOOL, args.command, 1, {"incident": "config"}, started)
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else str(exc),
              file=sys.stdout if args.json else sys.stderr)
        return 1
    except api.AdsError as exc:
        summary = api.error_summary(exc)
        cid = str(getattr(exc, "customer", "") or args.customer or "unknown")
        path = report.write_incident(args.command, cid, summary, step=args.command,
                                     next_action=next_action(summary["reason"], cid))
        payload = report.envelope(
            TOOL,
            scope={"customer": cid},
            incident={"reason": summary["reason"], "message": summary["message"],
                      "request_id": summary["request_id"],
                      "next_action": next_action(summary["reason"], cid),
                      "evidence_ref": path},
        )
        code = 1 if summary["reason"] in {"invalid_request", "invalid_response",
                                          "partial_result", "ads_error"} else 2
        payload["run"] = report.record_run(TOOL, args.command, code,
                                           {"incident": summary["reason"]}, started)
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else summary["message"],
              file=sys.stdout if args.json else sys.stderr)
        return code
    payload["run"] = report.record_run(TOOL, args.command, code,
                                       {"ok": payload.get("ok")}, started)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
