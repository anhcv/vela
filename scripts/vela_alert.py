#!/usr/bin/env python
"""Send a Vela alert to Telegram, or record it locally when credentials are absent.

send      send one --text
incident  send the public fields of an incident JSON file
test      send a labelled test message

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 delivered or recorded, 1 invalid input, 2 delivery failed.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import config, report  # noqa: E402

TOOL = "vela_alert"
OUTBOX = ROOT / ".local" / "alerts" / "outbox.jsonl"


def credentials():
    merged = config.effective()
    return (str(merged.get("TELEGRAM_BOT_TOKEN", "")).strip(),
            str(merged.get("VELA_TELEGRAM_USER_ID", "")).strip())


def record(text, reason):
    OUTBOX.parent.mkdir(parents=True, exist_ok=True)
    with OUTBOX.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(),
                                 "text": text[:2000], "reason": reason},
                                ensure_ascii=False) + "\n")
    try:
        outbox = str(OUTBOX.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        outbox = str(OUTBOX)
    return {"sent": False, "simulated": True, "reason": reason,
            "outbox": outbox}


def deliver(text):
    token, owner = credentials()
    if not token or not owner:
        return record(text, "telegram_not_configured")
    try:
        from telegram_console import telegram
        result = telegram(token, "sendMessage",
                          {"chat_id": owner, "text": text[:3900]})
    except (SystemExit, URLError, OSError, ValueError) as exc:
        return record(text, "telegram_failed:" + type(exc).__name__)
    except Exception as exc:  # noqa: BLE001 - never publish the token-bearing error
        return record(text, "telegram_failed:" + type(exc).__name__)
    message_id = (result or {}).get("message_id") if isinstance(result, dict) else None
    return {"sent": True, "simulated": False, "reason": "",
            "message_id": message_id}


def flush_outbox(deliver_fn=None) -> dict:
    """Send every queued outbox line; keep the ones that still fail."""
    deliver_fn = deliver_fn or deliver
    if not OUTBOX.is_file():
        return {"sent": 0, "remaining": 0, "failed": []}
    remaining, sent, failed = [], 0, []
    for line in OUTBOX.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            text = json.loads(line).get("text", "")
        except ValueError:
            continue
        result = deliver_fn(text)
        if result.get("sent"):
            sent += 1
        else:
            remaining.append(line)
            failed.append(result.get("reason", "unknown"))
    if remaining:
        OUTBOX.write_text("\n".join(remaining) + "\n", encoding="utf-8")
    else:
        OUTBOX.unlink(missing_ok=True)
    return {"sent": sent, "remaining": len(remaining),
            "failed": sorted(set(failed))}


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["send", "incident", "test", "flush"])
    parser.add_argument("--text", default="")
    parser.add_argument("--file", default="")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()

    started = report.timestamp()
    code = 1
    text = args.text
    try:
        if args.command == "flush":
            result = flush_outbox()
            payload = report.envelope(
                TOOL, ok=1 if result["remaining"] == 0 else 0, total=1,
                scope={"command": "flush"}, results=[result],
                checkpoint={"remaining": result["remaining"]})
            code = 0 if result["remaining"] == 0 else 2
            print("vela_alert flush: sent=" + str(result["sent"]) + " remaining="
                  + str(result["remaining"]), file=sys.stderr)
        else:
            if args.command == "incident":
                with open(args.file, encoding="utf-8-sig") as stream:
                    incident = json.load(stream)
                text = ("Vela incident\nkind: " + str(incident.get("kind", ""))
                        + "\nreason: " + str(incident.get("reason", ""))
                        + "\nstep: " + str(incident.get("step", ""))
                        + "\nnext: " + str(incident.get("next_action", "")))
            elif args.command == "test":
                text = "Vela alert test " + datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ")
            if not text.strip():
                parser.error("a non-empty --text or --file is required")
            result = deliver(text)
            payload = report.envelope(
                TOOL, ok=1 if result["sent"] else 0, total=1,
                scope={"command": args.command}, results=[result])
            code = 0
            print("vela_alert " + args.command + ": sent=" + str(result["sent"])
                  + " " + result.get("reason", ""), file=sys.stderr)
    except (OSError, ValueError) as exc:
        path = report.write_incident(TOOL, "alert",
                                     {"reason": "config", "message": type(exc).__name__},
                                     step=args.command,
                                     next_action="fix the alert input")
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": "config", "message": type(exc).__name__,
                      "next_action": "fix the alert input", "evidence_ref": path,
                      "attempts": 1})
        code = 1
    except Exception as exc:  # noqa: BLE001
        path = report.write_incident(
            TOOL, "alert", {"reason": "unexpected", "message": type(exc).__name__},
            step=args.command, next_action="check the alert path and credentials")
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": "unexpected", "message": type(exc).__name__,
                      "next_action": "check the alert path and credentials",
                      "evidence_ref": path, "attempts": 1})
        code = 2

    payload["run"] = report.record_run(
        TOOL, args.command, code,
        {"ok": payload.get("ok"),
         "incident": (payload.get("incident") or {}).get("reason")}, started)
    if payload["run"] is None:
        print("warning: run row was not recorded", file=sys.stderr)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
