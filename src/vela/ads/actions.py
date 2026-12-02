"""Proposal-only decisions and idempotent, re-checked actions.

The idempotency key includes the action sequence, so A -> B after a legitimate
B -> A gets a new key instead of being suppressed by the old A -> B hash. A
caller that wants an exact retry can supply the key explicitly.

Every apply re-checks the action expiry, the active envelope and approval, the
guard state and the live campaign state before the one committed mutate. The
pilot keeps optimization proposal-only: nothing here is applied automatically.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone

from . import api, launch, store

ACTIONS = ("pause", "bid", "negative")
EXPIRY_HOURS = 24
MAX_BID_MICROS = 500_000_000
CRITERION = re.compile(r"^customers/[0-9]{10}/adGroupCriteria/[0-9]+~[0-9]+$")
CAMPAIGN_ID = re.compile(r"^[0-9]{1,20}$")


class ActionError(RuntimeError):
    def __init__(self, code, message, exit_code=1):
        super().__init__(message)
        self.code = code
        self.exit_code = int(exit_code)


def _now():
    stamp = datetime.now(timezone.utc)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S") + "." + f"{stamp.microsecond // 1000:03d}Z"


def _parse(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def create(conn, kind: str, target: str, before: dict, after: dict, *,
           idempotency_key: str | None = None, expires_at: str | None = None) -> dict:
    if kind not in ACTIONS:
        raise ActionError("action_invalid", "Unknown action kind " + str(kind))
    if idempotency_key:
        existing = conn.execute(
            "SELECT * FROM actions WHERE idempotency_key=?",
            (idempotency_key,)).fetchone()
        if existing is not None:
            return {"action": dict(existing), "created": False}
        key = idempotency_key
    else:
        sequence = conn.execute("SELECT coalesce(max(id),0)+1 FROM actions").fetchone()[0]
        key = store.digest(store.canonical({
            "kind": kind, "target": str(target), "before": before,
            "after": after, "sequence": int(sequence)}))
    expires = expires_at or (_parse(_now()) + timedelta(hours=EXPIRY_HOURS)).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    cursor = conn.execute(
        "INSERT INTO actions(idempotency_key, kind, target, input_ref, before_json,"
        " after_json, status, expires_at) VALUES(?,?,?,?,?,?, 'proposed', ?)",
        (key, kind, str(target), "", store.canonical(before), store.canonical(after),
         expires))
    row = conn.execute("SELECT * FROM actions WHERE id=?",
                       (cursor.lastrowid,)).fetchone()
    return {"action": dict(row), "created": True}


def load(conn, action_id: int) -> dict:
    row = conn.execute("SELECT * FROM actions WHERE id=?", (int(action_id),)).fetchone()
    if row is None:
        raise ActionError("action_not_found", "Action was not found.", exit_code=2)
    return dict(row)


def list_actions(conn, status=None) -> list:
    query = "SELECT * FROM actions"
    params = ()
    if status:
        query += " WHERE status=?"
        params = (status,)
    query += " ORDER BY id DESC"
    return [dict(row) for row in conn.execute(query, params)]


def _operations(kind, target, after, customer_id):
    campaign = "customers/" + customer_id + "/campaigns/" + str(target)
    if kind == "pause":
        return [{"campaignOperation": {
            "update": {"resourceName": campaign, "status": "PAUSED"},
            "updateMask": "status"}}]
    if kind == "bid":
        resource = str(after.get("criterion_resource") or "")
        bid = int(after.get("bid_micros") or 0)
        if not CRITERION.fullmatch(resource):
            raise ActionError("criterion_invalid", "Bid action needs a criterion resource.")
        if bid <= 0 or bid > MAX_BID_MICROS:
            raise ActionError("bid_above_pilot_max", "Bid exceeds 500 VND.")
        return [{"adGroupCriterionOperation": {
            "update": {"resourceName": resource, "cpcBidMicros": str(bid)},
            "updateMask": "cpcBidMicros"}}]
    keyword = str(after.get("keyword") or "").strip()
    if not keyword:
        raise ActionError("keyword_invalid", "Negative action needs a keyword.")
    match_type = str(after.get("match_type") or "PHRASE").upper()
    if match_type not in ("EXACT", "PHRASE"):
        raise ActionError("keyword_invalid", "Negative match type must be EXACT or PHRASE.")
    return [{"campaignCriterionOperation": {"create": {
        "campaign": campaign, "negative": True,
        "keyword": {"text": keyword, "matchType": match_type}}}}]


def _criterion_bid(client, customer_id, resource, login_customer_id):
    if not CRITERION.fullmatch(resource):
        raise ActionError("criterion_invalid", "Criterion resource is malformed.")
    rows = client.search(
        customer_id,
        "SELECT ad_group_criterion.cpc_bid_micros FROM ad_group_criterion"
        " WHERE ad_group_criterion.resource_name = '" + resource + "'",
        login_customer_id=login_customer_id)
    for row in rows:
        criterion = row.get("adGroupCriterion") if isinstance(row, dict) else None
        if isinstance(criterion, dict) and criterion.get("cpcBidMicros") is not None:
            return int(str(criterion["cpcBidMicros"]))
    return None


def _negatives(client, customer_id, campaign_id, login_customer_id):
    if not CAMPAIGN_ID.fullmatch(str(campaign_id)):
        raise ActionError("campaign_invalid", "Campaign id is malformed.")
    rows = client.search(
        customer_id,
        "SELECT campaign_criterion.keyword.text FROM campaign_criterion"
        " WHERE campaign.id = " + str(campaign_id)
        + " AND campaign_criterion.negative = TRUE",
        login_customer_id=login_customer_id)
    texts = []
    for row in rows:
        criterion = row.get("campaignCriterion") if isinstance(row, dict) else None
        keyword = (criterion or {}).get("keyword") if isinstance(criterion, dict) else None
        if isinstance(keyword, dict) and keyword.get("text"):
            texts.append(str(keyword["text"]))
    return texts


def _verify(client, customer_id, action, after, login_customer_id):
    kind = action["kind"]
    if kind == "pause":
        return launch.campaign_status(client, customer_id, action["target"],
                                      login_customer_id) == "PAUSED"
    if kind == "bid":
        return _criterion_bid(client, customer_id,
                              str(after.get("criterion_resource") or ""),
                              login_customer_id) == int(after.get("bid_micros") or 0)
    keyword = str(after.get("keyword") or "")
    return any(text.casefold() == keyword.casefold()
               for text in _negatives(client, customer_id, action["target"],
                                      login_customer_id))


def apply(conn, client, action_id: int, *, customer_id: str, guard_state: dict,
          envelope: dict | None, approval: dict | None,
          login_customer_id=None, commit: bool = False,
          allow_live: bool = False) -> dict:
    if not (commit and allow_live):
        raise ActionError("commit_required",
                          "apply needs --commit --allow-live.", exit_code=2)
    action = load(conn, action_id)
    if action["status"] != "proposed":
        return {"skipped": True, "reason": "status_" + str(action["status"]),
                "action_id": action_id}
    expires = _parse(action["expires_at"])
    if expires is not None and expires <= datetime.now(timezone.utc):
        conn.execute("UPDATE actions SET status='expired' WHERE id=?", (action_id,))
        raise ActionError("action_expired", "The action has expired.", exit_code=2)
    if envelope is None or not approval or approval.get("state") != "active":
        raise ActionError("approval_inactive",
                          "An active approval and envelope are required.", exit_code=2)
    if guard_state.get("disarmed") or guard_state.get("killed"):
        raise ActionError("guard_blocked", "The guard is disarmed or killed.", exit_code=2)
    if guard_state.get("pause_unverified"):
        raise ActionError("pause_unverified",
                          "An unverified pause blocks actions.", exit_code=2)
    before = store.canonical(json_loads(action["before_json"]))
    before_data = json_loads(action["before_json"])
    live = launch.campaign_status(client, customer_id, action["target"],
                                  login_customer_id)
    before_status = before_data.get("status")
    if before_status is not None and live != before_status:
        raise ActionError("state_changed",
                          "Live campaign state no longer matches the action's before state.",
                          exit_code=2)
    if action["kind"] == "bid" and before_data.get("criterion_bid_micros") is not None:
        live_bid = _criterion_bid(client, customer_id,
                                  str(before_data.get("criterion_resource") or ""),
                                  login_customer_id)
        if live_bid != int(before_data["criterion_bid_micros"]):
            raise ActionError("state_changed",
                              "Live criterion bid no longer matches the before state.",
                              exit_code=2)
    after = json_loads(action["after_json"])
    operations = _operations(action["kind"], action["target"], after, customer_id)
    client.mutate(customer_id, operations, login_customer_id=login_customer_id,
                  validate_only=True)
    try:
        client.mutate(customer_id, operations, login_customer_id=login_customer_id,
                      validate_only=False)
    except api.Transient as exc:
        conn.execute("UPDATE actions SET status='failed', applied_at=? WHERE id=?",
                     (_now(), action_id))
        raise ActionError("unknown_outcome",
                          "Action outcome is unknown; read back before retrying.",
                          exit_code=2) from None
    verified = 1 if _verify(client, customer_id, action, after,
                            login_customer_id) else 0
    conn.execute(
        "UPDATE actions SET status=?, applied_at=?, verified_at=? WHERE id=?",
        ("verified" if verified else "failed", _now(), _now(), action_id))
    return {"skipped": False, "action_id": action_id, "kind": action["kind"],
            "status": "verified" if verified else "failed",
            "verified": bool(verified), "before": before,
            "after": store.canonical(after)}


def json_loads(text):
    try:
        value = json.loads(text or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}
