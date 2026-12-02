"""Spend guard with a durable kill switch, stale-spend buffer and pause proof.

State lives in ``.local/ads-guard-state.json`` so a kill switch and an unverified
pause survive a process restart. The guard never enables a campaign; it only
reduces risk by pausing. A pause is not considered successful until the campaign
reads back PAUSED; a lost response is recorded as unverified and blocks enables.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import launch

ROOT = Path(__file__).resolve().parents[3]
STATE_PATH = ROOT / ".local" / "ads-guard-state.json"
CACHE_SECONDS = 60
STALE_SECONDS = 15 * 60
STALE_BUFFER = 1.10
PAUSE_FRACTION = 0.8
DEFAULT_STATE = {
    "killed": False, "disarmed": False, "pause_unverified": False,
    "account_date": "", "last_spend_vnd": None, "last_spend_at": "",
    "last_check_at": "", "last_reason": "",
}


def load_state(path=None) -> dict:
    target = Path(path) if path else STATE_PATH
    state = dict(DEFAULT_STATE)
    try:
        state.update(json.loads(target.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return state


def save_state(state: dict, path=None) -> None:
    target = Path(path) if path else STATE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=target.parent,
                                     prefix="guard-", suffix=".tmp",
                                     delete=False) as stream:
        json.dump(state, stream, ensure_ascii=False, indent=2)
        temporary = Path(stream.name)
    os.replace(temporary, target)


def kill(path=None) -> dict:
    state = load_state(path)
    state["killed"] = True
    state["last_reason"] = "kill_switch"
    save_state(state, path)
    return state


def arm(path=None) -> dict:
    state = load_state(path)
    state["killed"] = False
    state["disarmed"] = False
    save_state(state, path)
    return state


def disarm(path=None, reason="restore_unreconciled") -> dict:
    state = load_state(path)
    state["disarmed"] = True
    state["last_reason"] = reason
    save_state(state, path)
    return state


def _parse(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _spend_vnd(client, customer_id, campaign_id, day, login_customer_id) -> int:
    query = ("SELECT campaign.id, segments.date, metrics.cost_micros FROM campaign"
             " WHERE campaign.id = " + str(campaign_id)
             + " AND segments.date = '" + day + "'")
    rows = client.search(customer_id, query, login_customer_id=login_customer_id)
    total = 0
    for row in rows:
        metrics = row.get("metrics") if isinstance(row, dict) else None
        if isinstance(metrics, dict):
            try:
                total += int(str(metrics.get("costMicros") or 0))
            except ValueError:
                pass
    return total // 1_000_000


def _stored_total(conn, campaign_id) -> int:
    value = conn.execute(
        "SELECT coalesce(sum(cost_micros),0) FROM ads_cost_daily WHERE campaign_id=?",
        (str(campaign_id),)).fetchone()[0]
    return int(value or 0) // 1_000_000


def _event(conn, kind, spend_vnd, cap, action, verified, reason):
    conn.execute(
        "INSERT INTO guard_events(at, kind, spend_native, spend_vnd, cap_native,"
        " action, verified, reason) VALUES(?,?,?,?,?,?,?,?)",
        (launch.now_iso(), kind, spend_vnd, spend_vnd, cap, action,
         1 if verified else 0, str(reason)[:300]))


def check(conn, client, customer_id: str, campaign_id: str, *,
          login_customer_id=None, now=None, commit: bool = False,
          state_path=None, envelope=None) -> dict:
    stamp = now or datetime.now(timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    today = launch.account_today(stamp).isoformat()
    state = load_state(state_path)
    cap = int((envelope or {}).get("daily_cap_native") or launch.DAILY_CAP_VND)
    pause_at = int(cap * PAUSE_FRACTION)
    total_cap = int((envelope or {}).get("total_cap_vnd") or launch.TOTAL_CAP_VND)

    if state.get("disarmed"):
        state["last_check_at"] = launch.now_iso()
        state["last_reason"] = "disarmed"
        if commit:
            save_state(state, state_path)
        return {"action": "none", "reason": "disarmed", "disarmed": True,
                "spend_vnd": state.get("last_spend_vnd"), "cap_vnd": cap,
                "blocks_enable": True}

    if state.get("pause_unverified"):
        state["last_check_at"] = launch.now_iso()
        state["last_reason"] = "pause_unverified"
        if commit:
            save_state(state, state_path)
        return {"action": "blocked", "reason": "pause_unverified",
                "blocks_enable": True, "spend_vnd": state.get("last_spend_vnd"),
                "cap_vnd": cap}

    if state.get("account_date") != today:
        state["account_date"] = today
        state["last_spend_vnd"] = None
        state["last_spend_at"] = ""

    spend = None
    stale = False
    cached = False
    last_at = _parse(state.get("last_spend_at"))
    if (last_at is not None
            and (stamp - last_at).total_seconds() < CACHE_SECONDS
            and state.get("last_spend_vnd") is not None):
        spend = int(state["last_spend_vnd"])
        cached = True
    else:
        try:
            spend = _spend_vnd(client, customer_id, campaign_id, today,
                               login_customer_id)
            state["last_spend_vnd"] = spend
            state["last_spend_at"] = stamp.isoformat()
        except Exception:  # noqa: BLE001 - unknown spend must pause, not zero
            stale = True
            if state.get("last_spend_vnd") is not None:
                spend = int(int(state["last_spend_vnd"]) * STALE_BUFFER)
            last_at = _parse(state.get("last_spend_at"))
            if last_at is not None and (stamp - last_at).total_seconds() > STALE_SECONDS:
                stale = True

    total = _stored_total(conn, campaign_id)
    if spend is not None:
        total = max(total, spend)
    reason = ""
    if state.get("killed"):
        reason = "kill_switch"
    elif spend is None:
        reason = "spend_unknown"
    elif stale and spend >= pause_at:
        reason = "stale_spend"
    elif spend >= cap:
        reason = "daily_cap"
    elif spend >= pause_at:
        reason = "pause_threshold"
    elif total >= total_cap:
        reason = "total_cap"

    action = "none"
    verified = False
    if reason:
        action = "would_pause"
        if commit:
            result = launch.pause(client, conn, campaign_id, customer_id=customer_id,
                                  reason=reason, login_customer_id=login_customer_id)
            verified = bool(result.get("verified"))
            action = result.get("action", "pause_failed")
            if not verified:
                state["pause_unverified"] = True
            _event(conn, reason, spend or 0, cap, action, verified, reason)
    state["last_check_at"] = launch.now_iso()
    state["last_reason"] = reason or "ok"
    if commit:
        save_state(state, state_path)
    return {"action": action, "reason": reason or "ok", "spend_vnd": spend,
            "total_vnd": total, "cap_vnd": cap, "pause_at_vnd": pause_at,
            "total_cap_vnd": total_cap, "stale": stale, "cached": cached,
            "verified": verified, "blocks_enable": bool(state.get("pause_unverified")),
            "kill_switch": bool(state.get("killed")),
            "account_date": today}


def verify_pause(conn, client, customer_id: str, campaign_id: str, *,
                 login_customer_id=None, state_path=None) -> dict:
    """Clear the unverified-pause block only after a PAUSED read-back."""
    status = launch.campaign_status(client, customer_id, campaign_id,
                                    login_customer_id)
    state = load_state(state_path)
    cleared = False
    if status == "PAUSED" and state.get("pause_unverified"):
        state["pause_unverified"] = False
        state["last_reason"] = "pause_verified"
        save_state(state, state_path)
        cleared = True
    return {"campaign_id": str(campaign_id), "status": status,
            "cleared": cleared, "blocks_enable": bool(state.get("pause_unverified"))}
