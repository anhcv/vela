"""Compose the one message a day that a person can act on.

A digest that lists every campaign is unreadable once there are fifty. This module
sends three things instead: what the account did, the two or three decisions that
are actually due, and what is simply waiting. Anything else stays in the database.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta

BUDGET_ALERT_SHARE = 0.8
NO_DELIVERY_HOURS = 24
LADDER_DAYS = 2
GIVE_UP_DAYS = 6
MAX_ACTIONS = 3


def _money(value) -> str:
    try:
        return f"{int(value):,}".replace(",", ".") + "đ"
    except (TypeError, ValueError):
        return "—"


def _number(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _days_since(stamp, today: date) -> int | None:
    try:
        return (today - date.fromisoformat(str(stamp)[:10])).days
    except (TypeError, ValueError):
        return None


def campaigns(conn: sqlite3.Connection, today: date | None = None) -> list:
    """Every active binding with the numbers a decision needs, nothing more."""
    today = today or date.today()
    week = (today - timedelta(days=6)).isoformat()
    rows = conn.execute(
        "SELECT b.campaign_id, b.effective_from, o.id AS offer_id, o.brand_name,"
        "  s.status, s.ad_strength"
        " FROM campaign_bindings b"
        " LEFT JOIN offer_versions v ON v.id = b.offer_version_id"
        " LEFT JOIN offers o ON o.id = v.offer_id"
        " LEFT JOIN campaign_state s ON s.campaign_id = b.campaign_id"
        " WHERE b.effective_to IS NULL ORDER BY b.id").fetchall()
    items = []
    for row in rows:
        item = dict(row)
        blueprint = conn.execute(
            "SELECT payload_json FROM blueprints WHERE offer_id=?"
            " ORDER BY version DESC LIMIT 1", (item["offer_id"],)).fetchone()
        payload = json.loads(blueprint["payload_json"]) if blueprint else {}
        group = (payload.get("ad_groups") or [{}])[0]
        economics = payload.get("economics") or {}
        item["economics"] = economics
        item["bid"] = _number(group.get("cpc_bid_vnd"))
        item["market"] = group.get("reference_cpc_vnd")
        item["ceiling"] = _number(economics.get("max_deployable_cpc_vnd"))
        caps = [value for value in (item["market"], item["ceiling"]) if value]
        item["target"] = min(caps) if caps else item["ceiling"]
        item["budget"] = _number((payload.get("campaign") or {})
                                 .get("budget_amount_vnd"))
        item["age_days"] = _days_since(item["effective_from"], today)
        total = conn.execute(
            "SELECT coalesce(sum(cost_micros),0) AS micros,"
            " coalesce(sum(clicks),0) AS clicks,"
            " coalesce(sum(impressions),0) AS impressions"
            " FROM ads_cost_daily WHERE campaign_id=? AND date >= ?",
            (item["campaign_id"], week)).fetchone()
        today_row = conn.execute(
            "SELECT coalesce(sum(cost_micros),0) AS micros"
            " FROM ads_cost_daily WHERE campaign_id=? AND date = ?",
            (item["campaign_id"], today.isoformat())).fetchone()
        item["spend"] = {"vnd": _number(total["micros"]) / 1_000_000,
                         "clicks": _number(total["clicks"]),
                         "impressions": _number(total["impressions"]),
                         "today": _number(today_row["micros"]) / 1_000_000}
        perf = conn.execute(
            "SELECT coalesce(sum(orders),0) AS orders, coalesce(sum(earned),0) AS earned"
            " FROM offer_performance WHERE offer_id=? AND period_start >= ?",
            (item["offer_id"], week)).fetchone()
        item["orders"] = _number(perf["orders"])
        item["earned"] = _number(perf["earned"])
        items.append(item)
    return items


def pending_offers(conn: sqlite3.Connection) -> dict:
    """Offers that are approved, have a link, and have no campaign yet."""
    rows = conn.execute(
        "SELECT o.id, o.brand_name FROM offers o"
        " WHERE o.status='open' AND NOT EXISTS ("
        "  SELECT 1 FROM campaign_bindings b JOIN offer_versions v ON v.id=b.offer_version_id"
        "  WHERE v.offer_id=o.id AND b.effective_to IS NULL)").fetchall()
    ready, blocked = [], []
    for row in rows:
        link = conn.execute(
            "SELECT link FROM offer_versions WHERE offer_id=?"
            " ORDER BY effective_from DESC, id DESC LIMIT 1", (row["id"],)).fetchone()
        if not (link and link["link"]):
            continue
        blueprint = conn.execute(
            "SELECT payload_json FROM blueprints WHERE offer_id=?"
            " ORDER BY version DESC LIMIT 1", (row["id"],)).fetchone()
        reason = ""
        if blueprint:
            payload = json.loads(blueprint["payload_json"])
            reason = str(((payload.get("ad_groups") or [{}])[0])
                         .get("withhold_reason") or "")
        entry = {"offer_id": row["id"], "brand": row["brand_name"], "reason": reason}
        # An offer that failed a gate is not waiting to be published; it is
        # waiting for a different decision, so it must not appear as work.
        (blocked if reason else ready).append(entry)
    return {"ready": ready, "blocked": blocked,
            "without_link": len(rows) - len(ready) - len(blocked)}


def anomalies(items: list, guard_state: dict, today) -> list:
    """The old verbose check, kept because callers and tests rely on it."""
    findings = []
    for item in items:
        name = item.get("brand_name") or item.get("offer_id")
        status = str(item.get("status") or "")
        spend = item.get("spend") or {}
        if status == "ENABLED" and spend.get("impressions", 0) == 0:
            findings.append({
                "level": "warn", "brand": name,
                "what": "Campaign đang BẬT nhưng chưa có impression nào.",
                "why": "Bid có thể vẫn dưới giá thị trường, hoặc ad đang chờ duyệt.",
                "action": "Đọc báo cáo brand và cân nhắc tăng bid trong giới hạn"
                          " trần kinh tế (" + _money((item.get("economics") or {})
                                                     .get("max_deployable_cpc_vnd")) + ")."})
        daily = (item.get("campaign") or {}).get("budget_amount_vnd") or item.get("budget")
        if status == "ENABLED" and daily and spend.get("vnd", 0) >= BUDGET_ALERT_SHARE * daily:
            findings.append({
                "level": "alert", "brand": name,
                "what": "Đã tiêu " + _money(spend.get("vnd")) + " trên ngân sách "
                        + _money(daily) + ".",
                "why": "Vượt 80% ngân sách ngày; guard sẽ pause khi chạm ngưỡng.",
                "action": "Xem lại CVR thật trước khi tăng ngân sách."})
        strength = str(item.get("ad_strength") or "")
        if status == "ENABLED" and strength and strength not in ("EXCELLENT", "GOOD",
                                                                 "PENDING", ""):
            findings.append({
                "level": "warn", "brand": name,
                "what": "Ad Strength đang " + strength + ".",
                "why": "Mẫu quảng cáo yếu làm giảm CTR và Quality Score.",
                "action": "Chạy ads_brand_report.py và thêm asset/headline."})
    if guard_state.get("killed"):
        findings.append({"level": "alert", "brand": "toàn bộ",
                         "what": "Kill switch đang bật.",
                         "why": "Mọi campaign sẽ không được enable.",
                         "action": "Điều tra rồi ads_guard.py arm."})
    if guard_state.get("pause_unverified"):
        findings.append({"level": "alert", "brand": "toàn bộ",
                         "what": "Có lần pause chưa xác minh.",
                         "why": "Guard không chắc campaign đã dừng.",
                         "action": "ads_guard.py verify --campaign <id>"})
    return findings


def signals(items: list, pending: dict, guard_state: dict) -> list:
    """Only the decisions that are due now, ranked by how much they cost."""
    found = []

    def add(rank, code, brands, what, action):
        found.append({"rank": rank, "code": code, "brands": brands,
                      "what": what, "action": action})

    stalled = [item for item in items if item["age_days"] is not None
               and item["age_days"] >= LADDER_DAYS
               and item["spend"]["impressions"] == 0
               and item["bid"] < item["target"]]
    if stalled:
        add(2, "ladder_due", [item["brand_name"] for item in stalled],
            str(len(stalled)) + " brand chưa có impression, bid còn dưới đích",
            "python scripts/ads_bid_ladder.py")

    exhausted = [item for item in items if item["age_days"] is not None
                 and item["age_days"] >= GIVE_UP_DAYS
                 and item["spend"]["impressions"] == 0
                 and item["bid"] >= item["target"] > 0]
    if exhausted:
        add(2, "give_up", [item["brand_name"] for item in exhausted],
            str(len(exhausted)) + " brand đã ở trần " + str(GIVE_UP_DAYS)
            + " ngày mà không có impression",
            "dừng các brand này: python scripts/ads_launch.py pause --campaign <id>")

    burning = [item for item in items if item["budget"]
               and item["spend"]["today"] >= BUDGET_ALERT_SHARE * item["budget"]]
    if burning:
        add(3, "budget", [item["brand_name"] for item in burning],
            "đã tiêu trên 80% ngân sách hôm nay",
            "kiểm tra CVR trước khi tăng ngân sách")

    losing = [item for item in items
              if item["spend"]["clicks"] >= 200 and item["orders"] == 0]
    if losing:
        add(3, "stop_loss", [item["brand_name"] for item in losing],
            "200 click không có đơn",
            "python scripts/ads_decide.py evaluate --offer <id>")

    weak = [item for item in items if str(item.get("ad_strength") or "")
            not in ("EXCELLENT", "GOOD", "PENDING", "")]
    if weak:
        add(1, "ad_strength",
            [str(item["brand_name"]) + " (" + str(item.get("ad_strength")) + ")"
             for item in weak],
            str(len(weak)) + " campaign có Ad Strength dưới GOOD",
            "chạy ads_brand_report.py để xem headline")

    if pending.get("ready"):
        add(2, "publish", [item["brand"] for item in pending["ready"]],
            str(len(pending["ready"])) + " offer đã có link nhưng chưa lên campaign",
            "python scripts/ads_brand_report.py write --offer <id> rồi stage")

    if guard_state.get("killed"):
        add(3, "kill_switch", ["toàn bộ"], "kill switch đang bật",
            "điều tra rồi: python scripts/ads_guard.py arm")
    if guard_state.get("pause_unverified"):
        add(3, "unverified", ["toàn bộ"], "có lần pause chưa xác minh",
            "python scripts/ads_guard.py verify --campaign <id>")
    return sorted(found, key=lambda item: -item["rank"])


def compose(conn: sqlite3.Connection, guard_state: dict | None = None,
            today: date | None = None) -> dict:
    today = today or date.today()
    guard_state = guard_state or {}
    items = campaigns(conn, today)
    pending = pending_offers(conn)
    active = [item for item in items if str(item.get("status")) == "ENABLED"]
    found = signals(items, pending, guard_state)

    impressions = sum(item["spend"]["impressions"] for item in items)
    clicks = sum(item["spend"]["clicks"] for item in items)
    orders = sum(item["orders"] for item in items)
    spend = sum(item["spend"]["vnd"] for item in items)
    cap = sum(item["budget"] for item in active)

    lines = ["Vela ads — " + today.strftime("%d/%m") + " " + datetime.now().strftime("%H:%M")]
    if spend or clicks or orders:
        lines.append("7 ngày: " + _money(spend) + " · " + str(impressions) + " impression · "
                     + str(clicks) + " click · " + str(orders) + " đơn")
    else:
        lines.append("Chưa tiêu đồng nào · " + str(len(active)) + " campaign bật · 0 impression")
    lines.append("Trần chi hôm nay: " + _money(cap))

    if found:
        lines.append("")
        lines.append("CẦN LÀM")
        for index, item in enumerate(found[:MAX_ACTIONS], start=1):
            names = ", ".join(str(name) for name in item["brands"][:3])
            more = "" if len(item["brands"]) <= 3 else " +" + str(len(item["brands"]) - 3)
            lines.append(str(index) + ". " + item["what"])
            lines.append("   " + names + more)
            lines.append("   → " + item["action"])
        if len(found) > MAX_ACTIONS:
            lines.append("+" + str(len(found) - MAX_ACTIONS) + " việc nhỏ hơn trong log")
    else:
        lines.append("")
        lines.append("Không có việc cần làm. " + str(len(active))
                     + " campaign đang chờ dữ liệu.")

    waiting = []
    upcoming = [item for item in items if item["age_days"] is not None
                and item["spend"]["impressions"] == 0
                and item["bid"] < item["target"]]
    if upcoming and not any(item["code"] == "ladder_due" for item in found):
        due = min(LADDER_DAYS - item["age_days"] for item in upcoming)
        waiting.append("nấc bid tiếp theo sau " + str(max(0, due)) + " ngày")
    if pending.get("without_link"):
        waiting.append(str(pending["without_link"]) + " offer chờ merchant phát link")
    if pending.get("blocked"):
        waiting.append(str(len(pending["blocked"])) + " offer bị cổng chặn: "
                       + ", ".join(str(item["reason"]) for item in pending["blocked"][:2]))
    if waiting:
        lines.append("")
        lines.append("Chờ: " + " · ".join(waiting))

    return {"text": "\n".join(lines), "campaigns": len(items),
            "running": len(active), "anomalies": found}
