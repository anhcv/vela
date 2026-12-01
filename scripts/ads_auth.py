#!/usr/bin/env python
"""Get or check the Google Ads OAuth refresh token.

login   open the browser, run the loopback flow and write the refresh token to
        .env. The token is never printed.
check   refresh the token and list the Google Ads customers it can reach.
status  print which environment variables are set and which look like examples.

Under --json every prompt and library message goes to stderr, so stdout carries
exactly one JSON document. Provider text is never copied into output: the
exception type and an allowlisted reason are all that survive.
"""

import argparse
import contextlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import api, auth, config, report  # noqa: E402

TOOL = "ads_auth"
HINTS = ("redirect_uri_mismatch", "invalid_grant", "invalid_client", "access_denied",
         "unauthorized_client", "consent_required")


class LoginError(RuntimeError):
    reason = "oauth_flow"


def safe_hint(exc: BaseException) -> str:
    lowered = str(exc).lower()
    for hint in HINTS:
        if hint in lowered:
            return hint
    return ""


def cmd_status(args):
    present = config.present(args.env)
    placeholders = config.placeholder_map(args.env)
    missing = [key for key, value in present.items() if not value]
    flagged = [key for key, value in placeholders.items() if value]
    rows = [{"variable": key, "set": present[key], "placeholder": placeholders[key]}
            for key in present]
    clean = not missing and not flagged
    return report.envelope(
        "ads_auth", ok=1 if clean else 0, total=len(rows),
        scope={"env": str(args.env or config.DEFAULT_ENV)},
        results=rows,
        checkpoint={"missing": missing, "placeholders": flagged},
        incident=None if clean else {
            "reason": "config",
            "message": "missing or placeholder values",
            "next_action": "run: python scripts/ads_auth.py login"},
    ), (0 if clean else 2)


def cmd_login(args):
    settings = config.load(args.env, require=("GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_CLIENT_SECRET"))
    stderr = lambda message="": print(message, file=sys.stderr, flush=True)
    try:
        with contextlib.redirect_stdout(sys.stderr):
            if args.manual:
                token = auth.run_manual_flow(
                    settings.client_id, settings.client_secret,
                    redirect_uri=args.redirect_uri or auth.PLAYGROUND_REDIRECT,
                    printer=stderr,
                )
            else:
                token = auth.run_local_flow(
                    settings.client_id, settings.client_secret,
                    port=args.port, open_browser=not args.no_browser,
                    timeout_seconds=args.timeout,
                )
    except Exception as exc:  # noqa: BLE001 - only the type and a reason survive
        hint = safe_hint(exc)
        message = "oauth flow failed: " + type(exc).__name__
        if hint:
            message = message + " (" + hint + ")"
        raise LoginError(message) from None
    env_path = Path(args.env) if args.env else config.DEFAULT_ENV
    try:
        written = auth.write_env_value(env_path, auth.ENV_KEY, token)
    except OSError as exc:
        raise LoginError("credential write failed: " + type(exc).__name__) from None
    return report.envelope(
        "ads_auth", ok=1, total=1,
        scope={"env": str(env_path), "key": auth.ENV_KEY},
        results=[{"written": True, "updated": written["updated"],
                  "inserted": written["inserted"], "length": written["length"]}],
        checkpoint={"next": "run: python scripts/ads_auth.py check"},
    ), 0


def cmd_check(args):
    settings = config.load(args.env, require=(
        "GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN"))
    client = api.GoogleAdsClient(settings)
    customers = client.list_accessible_customers()
    return report.envelope(
        "ads_auth", ok=1, total=len(customers),
        scope={"env": str(args.env or config.DEFAULT_ENV)},
        results=[{"customers": customers}],
        checkpoint={"login_customer_id": settings.login_customer_id,
                    "customer_id": settings.customer_id},
    ), 0


def next_action(reason: str) -> str:
    return {
        "auth_expired": "run: python scripts/ads_auth.py login",
        "access_level_test_only": "apply for Explorer access in the Google Ads API overview page",
        "permission_denied": "grant the Google account access to the Ads account under the MCC",
        "oauth_flow": ("use a Desktop OAuth client for the loopback flow, or rerun with "
                       "--manual --redirect-uri " + auth.PLAYGROUND_REDIRECT),
        "config": "fill the missing .env values",
    }.get(reason, "read .local/incidents/ads/ and fix the configuration")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["login", "check", "status"], nargs="?", default="status")
    parser.add_argument("--env", help="path to .env (default: repository root)")
    parser.add_argument("--port", type=int, default=0, help="loopback port; 0 picks a free one")
    parser.add_argument("--timeout", type=int, default=180, help="seconds to wait for consent")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser")
    parser.add_argument("--manual", action="store_true",
                        help="print the URL and paste the code back (web-application clients)")
    parser.add_argument("--redirect-uri", help="redirect URI for --manual (default: OAuth Playground)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    started = report.timestamp()

    def publish(payload, code, error_text=""):
        if args.command == "status":
            payload["run"] = None          # status stays read-only
        else:
            payload["run"] = report.record_run(
                TOOL, args.command, code,
                {"ok": payload.get("ok"),
                 "incident": (payload.get("incident") or {}).get("reason")},
                started)
            if payload["run"] is None:
                print("warning: run row was not recorded", file=sys.stderr)
        if args.json or not error_text:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(error_text, file=sys.stderr)
        return code

    handlers = {"status": cmd_status, "login": cmd_login, "check": cmd_check}
    try:
        payload, code = handlers[args.command](args)
    except (LoginError, config.ConfigError) as exc:
        reason = getattr(exc, "reason", "config")
        message = str(exc)
        path = report.write_incident("auth", args.command,
                                     {"reason": reason, "message": message},
                                     step="login" if args.command == "login" else args.command,
                                     next_action=next_action(reason), attempts=1)
        payload = report.envelope("ads_auth", incident={
            "reason": reason, "message": message,
            "next_action": next_action(reason), "evidence_ref": path})
        return publish(payload, 1 if reason == "config" else 2, error_text=message)
    except api.AdsError as exc:
        summary = api.error_summary(exc)
        path = report.write_incident("auth", args.command, summary,
                                     step=args.command,
                                     next_action=next_action(summary["reason"]))
        payload = report.envelope("ads_auth", incident={
            "reason": summary["reason"], "message": summary["message"],
            "request_id": summary["request_id"],
            "next_action": next_action(summary["reason"]), "evidence_ref": path})
        return publish(payload, 2, error_text=summary["message"])
    return publish(payload, code)


if __name__ == "__main__":
    raise SystemExit(main())
