#!/usr/bin/env python
"""Validate, stage or read back one PAUSED campaign.

validate  run a Google Ads validate-only mutate from the blueprint
stage     no --commit: validate-only plan; --commit: intent -> one mutate ->
          read-back -> binding
readback  compare the live campaign with its blueprint

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 done/skip, 1 invalid input or program error, 2 a person must act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import api, blueprint, config, deploy, report, store  # noqa: E402

TOOL = "ads_deploy"


def next_action(reason: str) -> str:
    return {
        "auth_expired": "refresh the Google Ads credentials; never run ads_auth login unattended",
        "permission_denied": "grant the Google account mutate access to customer 2600015713",
        "access_level_test_only": "the Cloud project needs Basic access to mutate",
        "customer_not_found": "check GOOGLE_ADS_CUSTOMER_ID and the MCC",
        "quota": "wait for the quota window and retry",
        "transient": "read the campaign back by name; do not repeat the mutate",
        "unknown_outcome": "read the campaign back by name before any retry",
        "invalid_request": "fix the mutate payload from the validation error",
        "invalid_response": "inspect the read-back; do not create a second campaign",
        "blueprint_invalid": "fix the blueprint and rebuild it",
        "blueprint_not_found": "run: python scripts/ads_blueprint.py build",
        "campaign_not_found": "check the campaign id and the account",
        "campaign_name_exists": "a campaign with this name already exists; inspect it before retrying",
        "already_bound": "an active campaign is already bound to this offer version",
        "not_bound": "stage the campaign first",
        "readback_mismatch": "inspect the differences; the campaign stays PAUSED",
        "campaign_id_invalid": "pass a numeric campaign id",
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


def command_validate(args):
    stored = blueprint.load_blueprint(args.connection, args.blueprint)
    operations = deploy.build_operations(stored["payload"], args.customer)
    result = deploy.validate_only(args.client, args.customer, operations,
                                  login_customer_id=args.login_customer_id)
    result.update({"blueprint_id": stored["blueprint_id"],
                   "campaign": stored["payload"]["campaign"]})
    payload = report.envelope(TOOL, ok=1, total=1,
                              scope={"blueprint": stored["blueprint_id"],
                                     "customer": args.customer},
                              results=[result],
                              checkpoint={"operations": result["operations"]})
    print("ads_deploy validate: " + str(result["operations"]) + " operations accepted",
          file=sys.stderr)
    return payload, 0


def command_release(args):
    result = deploy.release(args.connection, args.client, customer_id=args.customer,
                            campaign_id=args.campaign, reason=args.reason or "manual",
                            login_customer_id=args.login_customer_id,
                            commit=args.commit)
    payload = report.envelope(
        TOOL, ok=1, total=1, skipped=0,
        scope={"campaign": args.campaign, "customer": args.customer},
        results=[result], checkpoint={"released": result["released"]})
    print("ads_deploy release: " + ("released" if result["released"] else "planned")
          + " binding " + str(result["binding_id"]), file=sys.stderr)
    return payload, 0


def command_adopt(args):
    stored = blueprint.load_blueprint(args.connection, args.blueprint)
    result = deploy.adopt(args.connection, args.client, stored,
                          customer_id=args.customer, campaign_id=args.campaign,
                          login_customer_id=args.login_customer_id,
                          commit=args.commit)
    code = 0 if (result.get("bound") or result.get("planned")
                 and result.get("matches")) else 1
    if result.get("needs_human"):
        code = 2
    payload = report.envelope(
        TOOL, ok=1 if code == 0 else 0, total=1,
        skipped=1 if result.get("bound") else 0,
        scope={"blueprint": stored["blueprint_id"], "campaign": args.campaign},
        results=[result],
        checkpoint={"campaign_id": args.campaign, "matches": result.get("matches")})
    print("ads_deploy adopt: matches=" + str(result.get("matches"))
          + (" bound" if result.get("bound") else ""), file=sys.stderr)
    return payload, code


def command_stage(args):
    stored = blueprint.load_blueprint(args.connection, args.blueprint)
    result = deploy.stage(
        args.connection, args.client, stored, customer_id=args.customer,
        login_customer_id=args.login_customer_id, commit=args.commit)
    if result.get("planned"):
        payload = report.envelope(
            TOOL, ok=1, total=1, scope={"blueprint": stored["blueprint_id"],
                                        "customer": args.customer},
            results=[result], checkpoint={"operations": result["operations"],
                                          "commit": False})
        print("ads_deploy stage: plan only, " + str(result["operations"])
              + " operations; pass --commit to write", file=sys.stderr)
        return payload, 0
    if result.get("skipped"):
        payload = report.envelope(
            TOOL, ok=0, total=1, skipped=1,
            scope={"blueprint": stored["blueprint_id"], "customer": args.customer},
            results=[result], checkpoint={"campaign_id": result.get("campaign_id")})
        print("ads_deploy stage: skipped (" + result.get("reason", "") + ")",
              file=sys.stderr)
        return payload, 0
    if result.get("needs_human"):
        reason = result.get("reason", "needs_human")
        path = report.write_incident(
            TOOL, args.blueprint, {"reason": reason, "result": result},
            step="stage", next_action=next_action(reason),
            attempts=1)
        result["evidence_ref"] = path
        payload = report.envelope(
            TOOL, ok=0, total=1, scope={"blueprint": stored["blueprint_id"],
                                        "customer": args.customer},
            results=[result],
            incident={"reason": reason, "message": next_action(reason),
                      "next_action": next_action(reason), "evidence_ref": path,
                      "attempts": 1})
        print("ads_deploy stage: needs a human (" + reason + ")", file=sys.stderr)
        return payload, 2
    payload = report.envelope(
        TOOL, ok=1, total=1, scope={"blueprint": stored["blueprint_id"],
                                    "customer": args.customer},
        results=[result], checkpoint={"campaign_id": result.get("campaign_id"),
                                      "binding_id": result.get("binding_id")})
    print("ads_deploy stage: campaign " + str(result.get("campaign_id"))
          + " PAUSED and " + ("bound" if result.get("bound") else "unbound"),
          file=sys.stderr)
    return payload, 0


def command_readback(args):
    stored = (blueprint.load_blueprint(args.connection, args.blueprint)
              if args.blueprint else None)
    if args.campaign:
        campaign_id = args.campaign
    elif stored is not None:
        campaign_id = deploy.find_campaign_id_for_blueprint(args.connection, stored)
    else:
        raise deploy.DeployError("blueprint_not_found",
                                 "readback needs --blueprint or --campaign")
    if stored is None:
        raise deploy.DeployError("blueprint_not_found",
                                 "readback needs the blueprint to compare against")
    result = deploy.readback(args.client, args.customer, campaign_id,
                             stored["payload"],
                             login_customer_id=args.login_customer_id)
    code = 0 if result["matches"] else 2
    if code:
        path = report.write_incident(
            TOOL, campaign_id, {"reason": "readback_mismatch", "result": result},
            step="readback", next_action=next_action("readback_mismatch"))
        result["evidence_ref"] = path
    payload = report.envelope(TOOL, ok=1 if result["matches"] else 0, total=1,
                              scope={"campaign": campaign_id,
                                     "customer": args.customer},
                              results=[result],
                              checkpoint={"matches": result["matches"]})
    print("ads_deploy readback: " + ("matches" if result["matches"] else "MISMATCH"),
          file=sys.stderr)
    return payload, code


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["validate", "stage", "adopt", "release",
                                            "readback"])
    parser.add_argument("--blueprint", help="blueprint id or offer id")
    parser.add_argument("--campaign", help="campaign id for readback")
    parser.add_argument("--customer", help="customer id (default: GOOGLE_ADS_CUSTOMER_ID)")
    parser.add_argument("--login-customer-id", help="MCC id used as login-customer-id")
    parser.add_argument("--commit", action="store_true",
                        help="stage really mutates; without it stage is validate-only")
    parser.add_argument("--reason", default="manual",
                        help="why the binding is being retired")
    parser.add_argument("--env", help="path to .env")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command in ("validate", "stage") and not args.blueprint:
        parser.error(args.command + " needs --blueprint")
    if args.command == "readback" and not (args.blueprint or args.campaign):
        parser.error("readback needs --blueprint or --campaign")
    if args.command == "adopt" and not (args.blueprint and args.campaign):
        parser.error("adopt needs --blueprint and --campaign")
    if args.command == "release" and not args.campaign:
        parser.error("release needs --campaign")

    started = report.timestamp()
    scope = args.blueprint or args.campaign or args.command
    connection = None
    code = 1
    try:
        settings, client = build_client(args)
        args.client = client
        args.customer = customer_id(args, settings)
        args.login_customer_id = args.login_customer_id or settings.login_customer_id
        connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                   init=True)
        args.connection = connection
        args.blueprint_payload = None
        handlers = {"validate": command_validate, "stage": command_stage,
                    "adopt": command_adopt, "release": command_release,
                    "readback": command_readback}
        payload, code = handlers[args.command](args)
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
    except deploy.DeployError as exc:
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
        code = 1 if summary["reason"] in {"invalid_request", "invalid_response",
                                          "ads_error"} else 2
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
