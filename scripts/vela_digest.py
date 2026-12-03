#!/usr/bin/env python
"""Send the operator a readable summary of what the ads engine is doing.

send   compose and deliver the digest to Telegram (falls back to the outbox)
show   print the digest without sending
"""

import argparse
import json
import sys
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
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    started = report.timestamp()
    connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH, init=True)
    try:
        composed = digest.compose(connection, guard.load_state(args.state))
    finally:
        connection.close()
    delivery = {"sent": False, "simulated": True, "reason": "show_only"}
    if args.command == "send":
        import vela_alert
        delivery = vela_alert.deliver(composed["text"])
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
