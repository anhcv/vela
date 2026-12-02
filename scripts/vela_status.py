#!/usr/bin/env python
"""One JSON status for the Ads pilot: campaign, approval, guard, spend and P&L.

status  read the local Ads database, guard state and incident directory.

Exit 0 reported, 1 database error.
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import guard, launch, report, store  # noqa: E402

TOOL = "vela_status"


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["status"], nargs="?", default="status")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    started = report.timestamp()
    code = 1
    connection = None
    try:
        connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                   init=True)
        campaign = connection.execute(
            "SELECT * FROM campaign_state ORDER BY checked_at DESC LIMIT 1").fetchone()
        binding = connection.execute(
            "SELECT * FROM campaign_bindings WHERE effective_to IS NULL"
            " ORDER BY id DESC LIMIT 1").fetchone()
        approval = connection.execute(
            "SELECT * FROM launch_approvals WHERE state='active'"
            " ORDER BY approved_at DESC LIMIT 1").fetchone()
        envelope = launch.active_envelope(connection)
        spend = connection.execute(
            "SELECT coalesce(sum(cost_micros),0), coalesce(sum(clicks),0)"
            " FROM ads_cost_daily").fetchone()
        coverage = {row[0]: row[1] for row in connection.execute(
            "SELECT state, count(*) FROM report_coverage GROUP BY state")}
        performance = [dict(row) for row in connection.execute(
            "SELECT * FROM offer_performance ORDER BY period_end DESC LIMIT 5")]
        incidents = sorted(
            str(path.relative_to(ROOT)).replace("\\", "/")
            for path in (ROOT / ".local" / "incidents" / "ads").glob("*.json"))
        backups = sorted(
            str(path.relative_to(ROOT)).replace("\\", "/")
            for path in (ROOT / ".local" / "backups").glob("vela-ads-*.sqlite3"))
        result = {
            "campaign": dict(campaign) if campaign else None,
            "binding": dict(binding) if binding else None,
            "approval": dict(approval) if approval else None,
            "envelope": envelope,
            "guard": guard.load_state(),
            "spend_vnd": int(spend[0]) // 1_000_000,
            "clicks": int(spend[1]),
            "coverage": coverage,
            "performance": performance,
            "incidents": incidents[-10:],
            "backups": backups[-5:],
            "account_date": launch.account_today().isoformat(),
        }
        payload = report.envelope(TOOL, ok=1, total=1, results=[result])
        code = 0
        print("vela_status: campaign " + str((result["campaign"] or {}).get("status"))
              + ", spend " + str(result["spend_vnd"]) + " VND", file=sys.stderr)
    except Exception as exc:  # noqa: BLE001
        path = report.write_incident(TOOL, "status",
                                     {"reason": "unexpected",
                                      "message": type(exc).__name__},
                                     step="status",
                                     next_action="check the Ads database")
        payload = report.envelope(
            TOOL, incident={"reason": "unexpected",
                            "message": type(exc).__name__,
                            "next_action": "check the Ads database",
                            "evidence_ref": path, "attempts": 1})
        code = 1
    finally:
        if connection is not None:
            connection.close()

    payload["run"] = report.record_run(TOOL, "status", code,
                                      {"ok": payload.get("ok")}, started)
    if payload["run"] is None:
        print("warning: run row was not recorded", file=sys.stderr)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
