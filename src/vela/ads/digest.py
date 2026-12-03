"""Compose the message a person can act on.

Every alert Vela sends should answer four questions in plain language: what ran,
what happened, why it matters, and what to do next. This module builds that text
from the database so the scheduler sends context instead of a status code.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta

BUDGET_ALERT_SHARE = 0.8
NO_DELIVERY_HOURS = 24


def _money(value) -> str:
    try:
        return f"{int(value):,}".replace(",", ".") + " đ"
    except (TypeError, ValueError):
        return "—"


def _number(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def campaigns(conn: sqlite3.Connection) -> list:
    """Every active binding joined to its campaign state, blueprint and spend."""
    rows = conn.execute(
        "SELECT b.campaign_id, b.offer_version_id, b.effective_from,"
        "  o.id AS offer_id, o.brand_name, s.status, s.budget_micros, s.bid_micros,"
        "  s.ad_strength, s.checked_at"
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
        economics = {}
        campaign = {}
        group = {}
        if blueprint:
            import json
            payload = json.loads(blueprint["payload_json"])
            economics = payload.get("economics") or {}
            campaign = payload.get("campaign") or {}
            groups = payload.get("ad_groups") or [{}]
            group = groups[0] if groups else {}
        item["economics"] = economics
        item["campaign"] = campaign
        item["group"] = group
        item["spend"] = conn.execute(
            "SELECT coalesce(sum(cost_micros),0) AS micros, coalesce(sum(clicks),0) AS clicks,"
            "  coalesce(sum(impressions),0) AS impressions"
            " FROM ads_cost_daily WHERE campaign_id=?",
            (item["campaign_id"],)).fetchone()["micros"] and {
                key: row[key] for key in row.keys()} or {
                key: row[key] for key in row.keys()}
        row2 = conn.execute(
            "SELECT coalesce(sum(cost_micros),0) AS micros, coalesce(sum(clicks),0) AS clicks,"
            "  coalesce(sum(impressions),0) AS impressions"
            " FROM ads_cost_daily WHERE campaign_id=?",
            (item["campaign_id"],)).fetchone()
        item["spend"] = {"vnd": _number(row2["micros"]) / 1_000_000,
                         "clicks": _number(row2["clicks"]),
                         "impressions": _number(row2["impressions"])}
        perf = conn.execute(
            "SELECT coalesce(sum(orders),0) AS orders, coalesce(sum(earned),0) AS earned"
            " FROM offer_performance WHERE offer_id=?", (item["offer_id"],)).fetchone()
        item["orders"] = _number(perf["orders"])
        item["earned"] = _number(perf["earned"])
        items.append(item)
    return items


def anomalies(items: list, guard_state: dict, today: date) -> list:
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
        daily = (item.get("campaign") or {}).get("budget_amount_vnd")
        if status == "ENABLED" and daily and spend.get("vnd", 0) >= BUDGET_ALERT_SHARE * daily:
            findings.append({
                "level": "alert", "brand": name,
                "what": "Đã tiêu " + _money(spend.get("vnd")) + " trên ngân sách "
                        + _money(daily) + " hôm nay.",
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


def compose(conn: sqlite3.Connection, guard_state: dict | None = None,
            today: date | None = None) -> dict:
    today = today or date.today()
    guard_state = guard_state or {}
    items = campaigns(conn)
    findings = anomalies(items, guard_state, today)
    running = [item for item in items if str(item.get("status")) == "ENABLED"]
    lines = ["Vela ads — " + today.isoformat(), ""]

    if running:
        lines.append("ĐANG CHẠY (" + str(len(running)) + " campaign)")
        for item in running:
            spend = item.get("spend") or {}
            economics = item.get("economics") or {}
            lines.append(
                "• " + str(item.get("brand_name") or item.get("offer_id"))
                + " — " + str(item.get("ad_strength") or "chưa chấm")
                + " · bid " + _money((item.get("group") or {}).get("cpc_bid_vnd")))
            lines.append(
                "   " + str(spend.get("impressions", 0)) + " impression · "
                + str(spend.get("clicks", 0)) + " click · "
                + str(item.get("orders", 0)) + " đơn · chi "
                + _money(spend.get("vnd")))
            required = economics.get("required_cvr_at_bid_percent")
            if required is None:
                commission = economics.get("commission_per_order_vnd")
                bid = (item.get("group") or {}).get("cpc_bid_vnd") or (
                    (item.get("state") or {}).get("bid_micros") or 0) / 1_000_000
                if commission and bid:
                    required = round(float(bid) / float(commission) * 100, 2)
            if required is not None:
                lines.append("   CVR cần để hoà: " + str(required) + "%"
                             + (" — trên mức 3% của brand" if required > 3 else ""))
            if economics.get("aov_basis") == "assumed_default":
                lines.append("   AOV đang là giả định 1.000.000 đ — ghi số thật bằng"
                             " ads_aov.py để trần kinh tế có cơ sở.")
        lines.append("")
    if findings:
        lines.append("CẦN CHÚ Ý")
        for finding in findings:
            lines.append("• " + str(finding["brand"]) + ": " + finding["what"])
            lines.append("   Vì sao: " + finding["why"])
            lines.append("   Việc làm: " + finding["action"])
        lines.append("")
    if not running and not findings:
        lines.append("Không campaign nào đang chạy. Chạy ads_brand_report.py để xem"
                     " offer nào đạt cổng và vì sao đang dừng.")
        lines.append("")
    lines.append("Lệnh: python scripts/vela_daily.py --due · ads_brand_report.py write"
                 " --offer <id>")
    return {"text": "\n".join(lines), "campaigns": len(items),
            "running": len(running), "anomalies": findings}
