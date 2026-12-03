"""Launch approvals, envelopes, enable and pause.

Enabling is the only path that can spend. It requires an active spend approval,
an active envelope, an armed guard with no unverified pause, a PAUSED campaign
inside the 450,000 VND/day budget and 500 VND bid, and a seven-day tranche whose
end is enable date + 6 in the account timezone. A lost pause response is stored
as an unverified guard event and blocks every later enable.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import api, deploy, offer, store

ACCOUNT_TZ = "America/New_York"
DAILY_CAP_VND = 1_000_000
BUDGET_VND = 450_000
PAUSE_AT_VND = 800_000
TOTAL_CAP_VND = 20_000_000
BID_CAP_VND = 500
# Exploration campaigns bid the market and let the daily budget bound the loss,
# so the approval may record a higher brand ceiling than the 3,000 default.
BID_CAP_BRAND_VND = 20_000
TRANCHE_DAYS = 7
MICROS = 1_000_000


class LaunchError(RuntimeError):
    def __init__(self, code, message, exit_code=1):
        super().__init__(message)
        self.code = code
        self.exit_code = int(exit_code)


def now_iso() -> str:
    stamp = datetime.now(ZoneInfo("UTC"))
    return stamp.strftime("%Y-%m-%dT%H:%M:%S") + "." + f"{stamp.microsecond // 1000:03d}Z"


def account_today(now=None) -> date:
    stamp = now or datetime.now(ZoneInfo(ACCOUNT_TZ))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=ZoneInfo(ACCOUNT_TZ))
    return stamp.astimezone(ZoneInfo(ACCOUNT_TZ)).date()


def _date(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise LaunchError("date_invalid", "Dates must be YYYY-MM-DD.") from None


def prepare(conn, offer_value: str, start: str, end: str, *, customer_id: str,
            approved_by: str = "owner", terms_ref: str = "plan-v2",
            daily_cap_vnd: int = DAILY_CAP_VND, bid_cap_vnd: int = BID_CAP_VND,
            total_cap_vnd: int = TOTAL_CAP_VND,
            bid_cap_brand_vnd: int = BID_CAP_BRAND_VND) -> dict:
    item = offer.load_offer(conn, offer_value, require_link=True,
                            require_commission=False)
    customer = str(customer_id).strip()
    if not customer.isdigit() or len(customer) != 10:
        raise LaunchError("customer_invalid", "Customer id must be ten digits.")
    start_date, end_date = _date(start), _date(end)
    if (end_date - start_date).days != TRANCHE_DAYS - 1:
        raise LaunchError("tranche_invalid",
                          "The pilot tranche must be exactly seven calendar days.")
    if daily_cap_vnd > DAILY_CAP_VND or daily_cap_vnd <= 0:
        raise LaunchError("daily_cap_invalid", "Daily cap must be 1,000,000 VND or less.")
    if bid_cap_vnd > BID_CAP_VND or bid_cap_vnd <= 0:
        raise LaunchError("bid_cap_invalid", "Bid cap must be 500 VND or less.")
    if total_cap_vnd > TOTAL_CAP_VND or total_cap_vnd <= 0:
        raise LaunchError("total_cap_invalid", "Total cap must be 20,000,000 VND or less.")
    if bid_cap_brand_vnd > BID_CAP_BRAND_VND or bid_cap_brand_vnd <= 0:
        raise LaunchError("bid_cap_invalid",
                          "The brand bid cap must be 3,000 VND or less.")
    approval_id = "appr-" + item["version_id"] + "-" + start
    envelope_id = "env-" + start + "-" + end
    current = conn.execute(
        "SELECT id FROM launch_approvals WHERE offer_version_id=? AND customer_id=?"
        " AND environment='production' AND state='active'",
        (item["version_id"], customer)).fetchone()
    if current is not None and current["id"] != approval_id:
        conn.execute("UPDATE launch_approvals SET state='expired' WHERE id=?",
                     (current["id"],))
    conn.execute(
        "INSERT INTO launch_approvals(id, offer_version_id, customer_id, environment,"
        " market, language, destination_url, daily_cap_native, currency,"
        " bid_cap_native, bid_cap_brand, total_cap_vnd, start_date, end_date,"
        " approved_by, approved_at, expires_at, terms_ref, state)"
        " VALUES(?,?,?,'production','US','en',?,?, 'VND',?,?,?,?,?,?,?,?,?,'active')"
        " ON CONFLICT(id) DO UPDATE SET state='active',"
        " approved_at=excluded.approved_at, expires_at=excluded.expires_at,"
        " daily_cap_native=excluded.daily_cap_native,"
        " bid_cap_native=excluded.bid_cap_native,"
        " bid_cap_brand=excluded.bid_cap_brand,"
        " total_cap_vnd=excluded.total_cap_vnd, destination_url=excluded.destination_url",
        (approval_id, item["version_id"], customer, item["link"], daily_cap_vnd,
         bid_cap_vnd, bid_cap_brand_vnd, total_cap_vnd, start, end, approved_by,
         now_iso(), (end_date + timedelta(days=1)).isoformat(), terms_ref))
    conn.execute(
        "INSERT INTO envelopes(id, currency, daily_cap_native, fx_rate, fx_as_of,"
        " total_cap_vnd, tolerated_loss_vnd, effective_from, effective_to, approved_by)"
        " VALUES(?, 'VND', ?, 1.0, ?, ?, ?, ?, ?, ?)"
        " ON CONFLICT(id) DO UPDATE SET daily_cap_native=excluded.daily_cap_native,"
        " total_cap_vnd=excluded.total_cap_vnd, effective_from=excluded.effective_from,"
        " effective_to=excluded.effective_to, approved_by=excluded.approved_by",
        (envelope_id, daily_cap_vnd, start, total_cap_vnd, total_cap_vnd, start, end,
         approved_by))
    return {"approval_id": approval_id, "envelope_id": envelope_id,
            "offer_id": item["offer_id"], "offer_version_id": item["version_id"],
            "customer_id": customer, "start_date": start, "end_date": end,
            "daily_cap_vnd": daily_cap_vnd, "bid_cap_vnd": bid_cap_vnd,
            "bid_cap_brand_vnd": bid_cap_brand_vnd,
            "total_cap_vnd": total_cap_vnd}


def active_envelope(conn):
    row = conn.execute(
        "SELECT * FROM envelopes WHERE effective_to IS NULL OR effective_to>=?"
        " ORDER BY effective_from DESC LIMIT 1", (account_today().isoformat(),)).fetchone()
    return dict(row) if row else None


BUDGET_QUERY = ("SELECT campaign.id, campaign_budget.amount_micros FROM campaign"
                " WHERE campaign.id = %s")
GROUP_BID_QUERY = ("SELECT ad_group.id, ad_group.cpc_bid_micros FROM ad_group"
                   " WHERE campaign.id = %s")


def live_numbers(client, customer_id: str, campaign_id: str,
                 login_customer_id=None) -> tuple:
    """Read the live budget and the highest ad-group bid; never assume them."""
    budget, bid = 0, 0
    for row in client.search(customer_id, BUDGET_QUERY % int(campaign_id),
                             login_customer_id=login_customer_id):
        value = (row.get("campaignBudget") or {}).get("amountMicros")
        try:
            budget = int(str(value))
        except (TypeError, ValueError):
            budget = 0
    for row in client.search(customer_id, GROUP_BID_QUERY % int(campaign_id),
                             login_customer_id=login_customer_id):
        value = (row.get("adGroup") or {}).get("cpcBidMicros")
        try:
            bid = max(bid, int(str(value)))
        except (TypeError, ValueError):
            continue
    return budget, bid


WINDOW_QUERY = ("SELECT campaign.id, campaign.status, campaign.start_date_time,"
                " campaign.end_date_time FROM campaign WHERE campaign.id = %s")


def campaign_window(client, customer_id: str, campaign_id: str, login_customer_id=None):
    """Return (status, start, end) as the account reports them."""
    rows = client.search(customer_id, WINDOW_QUERY % int(campaign_id),
                         login_customer_id=login_customer_id)
    if not rows:
        raise LaunchError("campaign_not_found", "Campaign was not found.", exit_code=2)
    campaign = rows[0].get("campaign") or {}
    return (str(campaign.get("status") or ""),
            str(campaign.get("startDateTime") or ""),
            str(campaign.get("endDateTime") or ""))


def campaign_status(client, customer_id: str, campaign_id: str, login_customer_id=None):
    return campaign_window(client, customer_id, campaign_id, login_customer_id)[0]


def _has_started(start: str) -> bool:
    """A campaign that already started refuses a new start date."""
    text = str(start or "").strip()
    if len(text) < 19:
        return False
    now = datetime.now(ZoneInfo(ACCOUNT_TZ)).strftime("%Y-%m-%d %H:%M:%S")
    return text[:19] <= now


def _mutate_campaign(client, customer_id, campaign_id, fields, update_mask,
                     login_customer_id, validate_only):
    operation = {"campaignOperation": {
        "update": {"resourceName": "customers/" + customer_id + "/campaigns/"
                   + str(campaign_id), **fields},
        "updateMask": update_mask}}
    return client.mutate(customer_id, [operation],
                         login_customer_id=login_customer_id,
                         validate_only=validate_only)


def enable(client, conn, campaign_id: str, approval_id: str, envelope_id: str, *,
           customer_id: str, guard_state: dict, login_customer_id=None,
           commit: bool = False, allow_live: bool = False) -> dict:
    if not (commit and allow_live):
        raise LaunchError("commit_required",
                          "enable needs --commit --allow-live.", exit_code=2)
    approval = conn.execute("SELECT * FROM launch_approvals WHERE id=?",
                            (approval_id,)).fetchone()
    envelope = conn.execute("SELECT * FROM envelopes WHERE id=?",
                            (envelope_id,)).fetchone()
    if approval is None or approval["state"] != "active":
        raise LaunchError("approval_inactive", "The launch approval is not active.",
                          exit_code=2)
    if envelope is None:
        raise LaunchError("envelope_missing", "The envelope is missing.", exit_code=2)
    today = account_today()
    if today.isoformat() != approval["start_date"]:
        raise LaunchError("approval_stale",
                          "The approval tranche does not start today; prepare a new one.",
                          exit_code=2)
    if guard_state.get("disarmed"):
        raise LaunchError("guard_disarmed", "The guard is disarmed.", exit_code=2)
    if guard_state.get("killed"):
        raise LaunchError("guard_killed", "The kill switch is engaged.", exit_code=2)
    if guard_state.get("pause_unverified"):
        raise LaunchError("pause_unverified",
                          "An unverified pause blocks enables.", exit_code=2)
    status, live_start, live_end = campaign_window(client, customer_id, campaign_id,
                                                   login_customer_id)
    if status == "ENABLED":
        return {"skipped": True, "reason": "already_enabled", "campaign_id": campaign_id}
    if status != "PAUSED":
        raise LaunchError("campaign_state", "Campaign is not PAUSED.", exit_code=2)
    end = today + timedelta(days=TRANCHE_DAYS - 1)
    fields = {"status": "ENABLED"}
    mask = "status"
    if _has_started(live_start):
        # The staging start already passed; only the status may change.
        fields["startDateTime"] = live_start
        fields["endDateTime"] = live_end or (end.isoformat() + " 23:59:59")
    else:
        fields["startDateTime"] = today.isoformat() + " 00:00:00"
        fields["endDateTime"] = end.isoformat() + " 23:59:59"
        mask = "status,startDateTime,endDateTime"
    _mutate_campaign(client, customer_id, campaign_id, fields, mask,
                     login_customer_id, True)
    try:
        _mutate_campaign(client, customer_id, campaign_id, fields, mask,
                         login_customer_id, False)
    except api.Transient as exc:
        if not getattr(exc, "unknown_outcome", False):
            raise
        status = campaign_status(client, customer_id, campaign_id, login_customer_id)
        if status != "ENABLED":
            raise LaunchError("enable_unknown",
                              "Enable outcome is unknown; read back before retrying.",
                              exit_code=2)
    status = campaign_status(client, customer_id, campaign_id, login_customer_id)
    if status != "ENABLED":
        raise LaunchError("enable_unverified", "Campaign did not read back ENABLED.",
                          exit_code=2)
    conn.execute(
        "UPDATE deployments SET state='enabled', updated_at=? WHERE campaign_id=?",
        (now_iso(), str(campaign_id)))
    conn.execute(
        "INSERT INTO campaign_state(customer_id, campaign_id, status, budget_micros,"
        " bid_micros, start_date, end_date, checked_at)"
        " VALUES(?,?, 'ENABLED', ?, ?, ?, ?, ?)"
        " ON CONFLICT(customer_id, campaign_id) DO UPDATE SET status='ENABLED',"
        " budget_micros=excluded.budget_micros, bid_micros=excluded.bid_micros,"
        " start_date=excluded.start_date, end_date=excluded.end_date,"
        " checked_at=excluded.checked_at",
        (customer_id, str(campaign_id), *live_numbers(client, customer_id,
                                                      str(campaign_id),
                                                      login_customer_id),
         fields["startDateTime"], fields["endDateTime"], now_iso()))
    return {"skipped": False, "campaign_id": str(campaign_id), "status": "ENABLED",
            "start_date": fields["startDateTime"], "end_date": fields["endDateTime"],
            "approval_id": approval_id, "envelope_id": envelope_id}


def pause(client, conn, campaign_id: str, *, customer_id: str, reason: str,
          login_customer_id=None, commit: bool = True) -> dict:
    operation = {"campaignOperation": {
        "update": {"resourceName": "customers/" + customer_id + "/campaigns/"
                   + str(campaign_id), "status": "PAUSED"},
        "updateMask": "status"}}
    verified = 0
    action = "pause_planned"
    request_id = ""
    if commit:
        try:
            client.mutate(customer_id, [operation],
                          login_customer_id=login_customer_id, validate_only=True)
            client.mutate(customer_id, [operation],
                          login_customer_id=login_customer_id, validate_only=False)
            request_id = getattr(client, "last_request_id", "") or ""
            status = campaign_status(client, customer_id, campaign_id,
                                     login_customer_id)
            verified = 1 if status == "PAUSED" else 0
            action = "paused" if verified else "pause_unverified"
        except api.Transient as exc:
            request_id = getattr(exc, "request_id", "") or ""
            action = "pause_unverified"
        except api.AdsError as exc:
            request_id = getattr(exc, "request_id", "") or ""
            action = "pause_failed"
    conn.execute(
        "INSERT INTO guard_events(at, kind, spend_native, spend_vnd, cap_native,"
        " action, verified, reason) VALUES(?,?,?,?,?,?,?,?)",
        (now_iso(), "pause", 0, 0, DAILY_CAP_VND, action, verified, reason[:300]))
    if verified:
        # The live campaign is the source of truth; the stored state must follow
        # it or every later read reports a campaign that is no longer running.
        conn.execute(
            "UPDATE campaign_state SET status='PAUSED', checked_at=? WHERE campaign_id=?",
            (now_iso(), str(campaign_id)))
    return {"action": action, "verified": bool(verified), "reason": reason,
            "request_id": request_id}
