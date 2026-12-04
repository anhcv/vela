#!/usr/bin/env python
"""Send the operator a readable summary of what the ads engine is doing.

send   compose and deliver the digest to Telegram (falls back to the outbox)
show   print the digest without sending
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import digest, guard, report, store  # noqa: E402

TOOL = "vela_digest"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["send", "show"])
    parser.add_argument("--db", help="Ads database path")
    parser.add_argument("--state", help="guard state path")
    parser.add_argument("--once-per-day", action="store_true",
                        help="send at most once per local day (for a frequent task)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    started = report.timestamp()
    state_path = ROOT / ".local" / "state" / "digest-sent.json"
    today = datetime.now().date().isoformat()
    if args.command == "send" and args.once_per_day:
        try:
            sent = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            sent = {}
        if sent.get("date") == today:
            print("vela_digest: already sent today", file=sys.stderr)
            payload = report.envelope(TOOL, ok=1, total=0, skipped=1,
                                      scope={"command": args.command},
                                      results=[{"sent": False, "reason": "already_sent"}])
            payload["run"] = report.record_run(TOOL, args.command, 0, {"ok": 1}, started)
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0
    connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH, init=True)
    try:
        composed = digest.compose(connection, guard.load_state(args.state))
    finally:
        connection.close()
    delivery = {"sent": False, "simulated": True, "reason": "show_only"}
    if args.command == "send":
        import vela_alert
        delivery = vela_alert.deliver(composed["text"])
        if delivery.get("sent") or delivery.get("simulated"):
            state_path.parent.mkdir(parents=True, exist_ok=True)
            state_path.write_text(json.dumps({"date": today, "at": started}),
                                  encoding="utf-8")
    payload = report.envelope(
        TOOL, ok=1, total=1, scope={"command": args.command},
        results=[{"text": composed["text"], "delivery": delivery,
                  "running": composed["running"],
                  "anomalies": len(composed["anomalies"])}],
        checkpoint={"anomalies": len(composed["anomalies"])})
    payload["run"] = report.record_run(TOOL, args.command, 0, {"ok": 1}, started)
    if args.command == "show":
        print(composed["text"], file=sys.stderr)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
