#!/usr/bin/env python
"""VelaDaily: collect today's cost and run the daily reconcile once.

--due   run the 30-minute task: collect today's coverage and, once per account
        day, reconcile the offer performance.

No Google Ads mutation. One JSON object is always printed to stdout.
Exit 0 done, 1 invalid input, 2 a person must act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import (api, config, dashboard, metrics, offer, reconcile,  # noqa: E402
                      report, store)

TOOL = "vela_daily"


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--due", action="store_true")
    parser.add_argument("--customer", help="customer id")
    parser.add_argument("--campaign", help="campaign id (default: active binding)")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--env", help="path to .env")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()

    started = report.timestamp()
    code = 1
    connection = None
    try:
        settings = config.load(args.env, require=(
            "GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_CLIENT_SECRET",
            "GOOGLE_ADS_REFRESH_TOKEN"))
        customer = config.clean_customer_id(args.customer or settings.customer_id)
        client = api.GoogleAdsClient(settings)
        connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                   init=True)
        if args.campaign:
            targets = [(args.campaign, "")]
        else:
            rows = connection.execute(
                "SELECT * FROM campaign_bindings WHERE effective_to IS NULL"
                " ORDER BY id").fetchall()
            if not rows:
                raise reconcile.ReconcileError("not_bound",
                                               "No active campaign binding.",
                                               exit_code=2)
            targets = [(str(row["campaign_id"]), str(row["offer_version_id"]))
                       for row in rows]
        today = metrics.account_today().isoformat()
        results, code = [], 0
        for campaign_id, version_id in targets:
            offer_row = (connection.execute(
                "SELECT offer_id FROM offer_versions WHERE id=?", (version_id,)
            ).fetchone() if version_id else connection.execute(
                "SELECT offer_id FROM offer_versions WHERE id IN"
                " (SELECT offer_version_id FROM campaign_bindings"
                "  WHERE campaign_id=? AND effective_to IS NULL)", (campaign_id,)
            ).fetchone())
            offer_id = offer_row["offer_id"] if offer_row else ""
            collected = metrics.collect(client, connection, customer, campaign_id,
                                        today, today,
                                        login_customer_id=settings.login_customer_id,
                                        commit=True)
            reconciled = None
            # One watermark per campaign: a shared one would let the first
            # campaign hide the others for the whole day.
            watermark = connection.execute(
                "SELECT * FROM report_watermarks WHERE tool='vela_daily'"
                " AND scope=? AND report_type='daily'", (campaign_id,)).fetchone()
            if offer_id and (watermark is None
                             or watermark["last_complete_date"] != today):
                try:
                    reconciled = reconcile.run(connection, offer_id, today, today,
                                               commit=True)
                except reconcile.ReconcileError as error:
                    # A binding released between the query and the reconcile must
                    # not stop the other campaigns for the rest of the day.
                    reconciled = {"error": getattr(error, "reason", "reconcile_error"),
                                  "message": str(error)[:200]}
                    print("vela_daily: reconcile skipped for " + offer_id + ": "
                          + str(getattr(error, "reason", "reconcile_error")),
                          file=sys.stderr)
                except offer.OfferError as error:
                    # An offer whose terms cannot be priced must not stop the
                    # metrics for every other campaign.
                    reconciled = {"error": getattr(error, "code", "offer_error"),
                                  "message": str(error)[:200]}
                    print("vela_daily: reconcile skipped for " + offer_id + ": "
                          + getattr(error, "code", "offer_error"), file=sys.stderr)
                connection.execute(
                    "INSERT INTO report_watermarks(tool, scope, report_type,"
                    " last_complete_date, last_attempt_at, state)"
                    " VALUES('vela_daily',?,'daily',?,?, 'complete')"
                    " ON CONFLICT(tool, scope, report_type) DO UPDATE SET"
                    " last_complete_date=excluded.last_complete_date,"
                    " last_attempt_at=excluded.last_attempt_at, state='complete'",
                    (campaign_id, today, report.timestamp()))
            strength = ""
            try:
                rows = client.search(
                    customer, "SELECT ad_group_ad.ad_strength FROM ad_group_ad"
                              " WHERE campaign.id = " + str(campaign_id),
                    login_customer_id=settings.login_customer_id)
                values = [str((row.get("adGroupAd") or {}).get("adStrength") or "")
                          for row in rows]
                strength = next((value for value in values if value), "")
                if strength:
                    connection.execute(
                        "UPDATE campaign_state SET ad_strength=?, checked_at=?"
                        " WHERE campaign_id=?", (strength, report.timestamp(),
                                                 campaign_id))
            except api.AdsError:
                strength = ""
            results.append({"campaign_id": campaign_id, "offer_id": offer_id,
                            "collected": collected, "reconciled": reconciled,
                            "ad_strength": strength})
        payload = report.envelope(
            TOOL, ok=1, total=len(results), scope={"customer": customer},
            results=[{"campaigns": results,
                      "dashboard": dashboard.write(
                          connection, today, today,
                          ROOT / "reports" / "ads-dashboard.html")}],
            checkpoint={"date": today, "campaigns": len(results)})
        print("vela_daily: " + today + " " + str(len(results)) + " campaign(s), cost "
              + str(sum(int(item["collected"]["spend_micros"] or 0)
                        for item in results)) + " micros", file=sys.stderr)
    except (config.ConfigError, api.AdsError, reconcile.ReconcileError) as exc:
        reason = getattr(exc, "reason", getattr(exc, "code", "config"))
        path = report.write_incident(TOOL, "daily",
                                     {"reason": reason, "message": str(exc)[:400]},
                                     step="due", next_action="read the incident and retry")
        payload = report.envelope(
            TOOL, incident={"reason": reason, "message": str(exc)[:400],
                            "next_action": "read the incident and retry",
                            "evidence_ref": path, "attempts": 1})
        code = 2 if reason in ("auth_expired", "permission_denied", "quota",
                               "not_bound") else 1
    except Exception as exc:  # noqa: BLE001
        path = report.write_incident(
            TOOL, "daily", {"reason": "unexpected", "message": type(exc).__name__},
            step="due", next_action="read the incident and retry")
        payload = report.envelope(
            TOOL, incident={"reason": "unexpected", "message": type(exc).__name__,
                            "next_action": "read the incident and retry",
                            "evidence_ref": path, "attempts": 1})
        code = 1
    finally:
        if connection is not None:
            connection.close()

    payload["run"] = report.record_run(TOOL, "daily", code,
                                      {"ok": payload.get("ok")}, started)
    if payload["run"] is None:
        print("warning: run row was not recorded", file=sys.stderr)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
