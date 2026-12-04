#!/usr/bin/env python
"""Plan the bid ladder for campaigns that are still not serving.

A brand with no market estimate cannot be priced from data, only discovered: start
low, then raise one rung every two days until either impressions appear or the
economics ceiling is reached. Three rungs and roughly six days is enough to tell
"too expensive for us" from "nobody searches this".

plan   print the schedule (read only)
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import api, config, econ, report, store  # noqa: E402

TOOL = "ads_bid_ladder"
RUNG_DAYS = 2
MAX_RUNGS = 3


def rungs(bid: int, target: int, count: int = MAX_RUNGS) -> list:
    """Even steps in log space, so a wide gap still closes in three moves."""
    bid, target = int(bid), int(target)
    if target <= bid:
        return []
    ratio = (target / bid) ** (1.0 / max(1, count))
    steps = []
    for index in range(1, count + 1):
        value = int(round(bid * (ratio ** index) / 10.0) * 10)
        steps.append(min(target, value))
    if steps and steps[-1] != target:
        steps[-1] = target
    return steps


def live(settings):
    client = api.GoogleAdsClient(settings)
    campaigns = {}
    for row in client.search(
            settings.customer_id,
            "SELECT campaign.id, campaign.name, ad_group.cpc_bid_micros FROM ad_group"
            " WHERE campaign.status = 'ENABLED'",
            login_customer_id=settings.login_customer_id):
        camp = row.get("campaign") or {}
        campaigns[str(camp.get("id"))] = {
            "name": camp.get("name"),
            "bid": int((row.get("adGroup") or {}).get("cpcBidMicros") or 0) // 1_000_000}
    return client, campaigns


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--today", help="override today (YYYY-MM-DD)")
    parser.add_argument("--db", help="Ads database path")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    started = report.timestamp()
    today = (date.fromisoformat(args.today) if args.today else date.today())
    settings = config.load(None)
    client, campaigns = live(settings)
    conn = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH, init=True)

    rows = []
    for row in conn.execute(
            "SELECT DISTINCT o.id AS offer_id, o.brand_name, b.campaign_id,"
            " b.effective_from"
            " FROM campaign_bindings b JOIN offer_versions v ON v.id=b.offer_version_id"
            " JOIN offers o ON o.id=v.offer_id WHERE b.effective_to IS NULL"):
        live_row = campaigns.get(str(row["campaign_id"]))
        if not live_row:
            continue
        payload = conn.execute(
            "SELECT payload_json FROM blueprints WHERE offer_id=?"
            " ORDER BY version DESC LIMIT 1", (row["offer_id"],)).fetchone()
        payload = json.loads(payload["payload_json"]) if payload else {}
        market = ((payload.get("ad_groups") or [{}])[0]).get("reference_cpc_vnd")
        ceiling = (payload.get("economics") or {}).get("max_deployable_cpc_vnd") or 0
        target = min([value for value in (market, ceiling) if value] or [0]) or ceiling
        start = str(row["effective_from"] or "")[:10]
        try:
            start_date = date.fromisoformat(str(start))
        except (TypeError, ValueError):
            start_date = today
        steps = rungs(live_row["bid"], target) if target else []
        due = start_date + timedelta(days=RUNG_DAYS)
        rows.append({
            "brand": row["brand_name"], "campaign_id": str(row["campaign_id"]),
            "bid": live_row["bid"], "market": market, "ceiling": ceiling,
            "target": target, "rungs": steps,
            "next_bid": steps[0] if steps else None,
            "next_due": due.isoformat() if steps else None,
            "due_today": bool(steps) and today >= due,
        })

    if args.json:
        payload = report.envelope(TOOL, ok=1, total=len(rows), results=rows,
                                  checkpoint={"today": today.isoformat()})
        payload["run"] = report.record_run(TOOL, "plan", 0, {"ok": 1}, started)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"{'brand':22} {'bid':>7} {'next':>7} {'target':>7} {'due':>10}  rungs")
    for row in rows:
        due = ("ĐẾN HẠN" if row["due_today"] else row["next_due"]) or "-"
        print(f"{row['brand'][:22]:22} {row['bid']:7,} {row['next_bid'] or 0:7,}"
              f" {row['target']:7,} {due:>10}  {row['rungs']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
