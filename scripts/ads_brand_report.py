#!/usr/bin/env python
"""Write one report file per brand: assumptions, plan, and what actually happened.

The file is what a person reads six weeks later. It answers four questions: what
did we assume, what did we plan, what did it cost, and what did we decide.
Sections 1-5 are regenerated from the database; the notes block at the end is
preserved between runs so decisions and context are never overwritten.

show   print the report for one offer
write  write or refresh docs/brands/<token>.md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import offer, report, store  # noqa: E402

TOOL = "ads_brand_report"
BRAND_DIR = ROOT / "docs" / "brands"
NOTES_START = "<!-- notes: giữ nguyên block này khi chạy lại -->"
NOTES_END = "<!-- /notes -->"


def token_for(brand: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", str(brand or "brand").casefold()).strip("-")
    return value[:40] or "brand"


def _money(value) -> str:
    try:
        return f"{int(value):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "—"


def _percent(value) -> str:
    try:
        return f"{round(float(value) * 100, 2)}%"
    except (TypeError, ValueError):
        return "—"


def collect(conn, offer_id: str) -> dict:
    item = offer.load_offer(conn, offer_id, require_commission=False)
    row = conn.execute(
        "SELECT * FROM blueprints WHERE offer_id=? ORDER BY version DESC LIMIT 1",
        (offer_id,)).fetchone()
    payload = json.loads(row["payload_json"]) if row else {}
    binding = conn.execute(
        "SELECT campaign_id FROM campaign_bindings WHERE effective_to IS NULL"
        " AND offer_version_id=?", (item["version_id"],)).fetchone()
    campaign_id = str(binding["campaign_id"]) if binding else ""
    state = None
    if campaign_id:
        state_row = conn.execute(
            "SELECT * FROM campaign_state WHERE campaign_id=?", (campaign_id,)).fetchone()
        state = dict(state_row) if state_row else None
    cost = [dict(row) for row in conn.execute(
        "SELECT date, cost_micros, clicks, impressions FROM ads_cost_daily"
        " WHERE campaign_id=? ORDER BY date", (campaign_id,))] if campaign_id else []
    perf = [dict(row) for row in conn.execute(
        "SELECT period_start, period_end, spend_vnd, clicks, orders, earned,"
        " coverage FROM offer_performance WHERE offer_id=? ORDER BY period_start",
        (offer_id,))]
    return {"offer": item,
            "blueprint": {"id": row["blueprint_id"], "version": row["version"]}
            if row else {},
            "payload": payload, "campaign_id": campaign_id,
            "state": state, "cost": cost, "performance": perf}


def render(data: dict, notes: str) -> str:
    item, payload = data["offer"], data["payload"]
    group = (payload.get("ad_groups") or [{}])[0]
    campaign = payload.get("campaign") or {}
    economics = payload.get("economics") or {}
    copy = payload.get("copy") or {}
    brand = item.get("brand_name", "")
    offer_id = item["offer_id"]
    rate = item.get("commission_rate")
    lines = ["# " + str(brand) + " — báo cáo ads", "",
             "File này do `python scripts/ads_brand_report.py write --offer "
             + offer_id + "` sinh lại; phần **Ghi chú** ở cuối được giữ nguyên.", "",
             "## 1. Offer và điều khoản", "",
             "| | |", "|---|---|",
             "| Offer | `" + offer_id + "` |",
             "| Partnership | " + str(item.get("partnership_id")) + " |",
             "| Trạng thái | " + str(item.get("status", "")) + " |",
             "| Link | " + str(item.get("link") or "—") + " |",
             "| Hoa hồng catalog | " + _percent(rate) + " |",
             "| Commission/đơn | " + _money(economics.get("commission_per_order_vnd"))
             + " VND |",
             "", "## 2. Giả định", "",
             "| Giả định | Giá trị | Nguồn |", "|---|---|---|",
             "| AOV | " + _money(economics.get("aov_vnd")) + " VND | "
             + str(economics.get("aov_basis", "assumed")) + " |",
             "| Hoa hồng dùng tính | " + str(economics.get("commission_percent", "—"))
             + "% | " + str(economics.get("commission_source", "—")) + " |",
             "| CVR sàn | " + str(economics.get("cvr_floor", "—")) + " | quy ước brand |",
             "| Trần kinh tế | " + _money(economics.get("max_deployable_cpc_vnd"))
             + " VND | AOV × R × CVR × 0,9 |",
             "| CVR cần tại bid | " + str(economics.get("required_cvr_at_bid_percent")
                                        or "—") + "% | bid ÷ commission mỗi đơn |",
             ""]
    if group:
        lines += ["## 3. Keyword brand", "",
                  "| Keyword | Match | Lượt/tháng | CPC tham chiếu |",
                  "|---|---|---:|---:|"]
        for keyword in group.get("keywords") or []:
            lines.append("| " + str(keyword["text"]) + " | " + str(keyword["match_type"])
                         + " | " + _money(keyword.get("search_volume")) + " | "
                         + _money(keyword.get("top_of_page_cpc_vnd")) + " |")
        lines += ["",
                  "- Tổng lượt/tháng: **" + _money(group.get("monthly_volume")) + "**",
                  "- Bid: **" + _money(group.get("cpc_bid_vnd")) + " VND** ("
                  + str(group.get("cpc_source")) + ")",
                  "- Deployable: **" + str(group.get("deployable")) + "**"
                  + (" — lý do: `" + str(group.get("withhold_reason")) + "`"
                     if group.get("withhold_reason") else ""),
                  ""]
    lines += ["## 4. Campaign", "",
              "| | |", "|---|---|",
              "| Blueprint | `" + str(data["blueprint"].get("id", "—")) + "` v"
              + str(data["blueprint"].get("version", "—")) + " |",
              "| Tên | " + str(campaign.get("name", "—")) + " |",
              "| Campaign id | `" + str(data["campaign_id"] or "—") + "` |",
              "| Ngân sách/ngày | " + _money(campaign.get("budget_amount_vnd")) + " VND |",
              "| Lứa | " + str(campaign.get("start_date", "—")) + " → "
              + str(campaign.get("end_date", "—")) + " |",
              "| Explore | " + str(campaign.get("explore", False)) + " |",
              "| Trạng thái hiện tại | " + str((data["state"] or {}).get("status", "—"))
              + " |",
              "| Copy | " + str(copy.get("source", "—")) + " · model "
              + str(copy.get("model", "—")) + " · facts "
              + str(copy.get("facts_source", "—")) + " |",
              ""]
    if group.get("rsas"):
        lines += ["Headline đang dùng:", ""] + [
            "- " + str(text) for text in (group["rsas"][0].get("headlines") or [])[:8]] + [""]
    lines += ["## 5. Hiệu suất", ""]
    if data["cost"] or data["performance"]:
        lines += ["| Ngày | Chi phí (VND) | Click | Impression | Đơn | Hoa hồng | ROAS |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        perf = {row["period_start"]: row for row in data["performance"]}
        for row in data["cost"]:
            day = str(row["date"])[:10]
            entry = perf.get(day, {})
            spend = entry.get("spend_vnd")
            roas = round((entry.get("earned") or 0) / spend, 3) if spend else "—"
            lines.append("| " + day + " | " + _money((row["cost_micros"] or 0) / 1000000)
                         + " | " + str(row.get("clicks", 0)) + " | "
                         + str(row.get("impressions", 0)) + " | "
                         + str(entry.get("orders", "—")) + " | "
                         + _money(entry.get("earned")) + " | " + str(roas) + " |")
    else:
        lines.append("Chưa có dữ liệu chi phí. Đọc lại sau 24 giờ chạy.")
    lines += ["", "## 6. Ghi chú", "", NOTES_START,
              notes or "- (thêm quyết định, thay đổi bid, lý do dừng/scale ở đây)",
              NOTES_END, ""]
    return "\n".join(lines)


def read_notes(path: Path) -> str:
    if not path.is_file():
        return ""
    text = path.read_text(encoding="utf-8")
    match = re.search(re.escape(NOTES_START) + r"(.*?)" + re.escape(NOTES_END),
                      text, re.DOTALL)
    return match.group(1).strip() if match else ""


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["show", "write"])
    parser.add_argument("--offer", required=True)
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    started = report.timestamp()
    connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                               init=True)
    code = 0
    try:
        data = collect(connection, args.offer)
        path = BRAND_DIR / (token_for(data["offer"].get("brand_name", "")) + ".md")
        text = render(data, read_notes(path))
        if args.command == "write":
            BRAND_DIR.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        relative = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
        payload = report.envelope(
            TOOL, ok=1, total=1, scope={"offer": args.offer},
            results=[{"offer_id": args.offer,
                      "brand": data["offer"].get("brand_name"),
                      "campaign_id": data["campaign_id"],
                      "path": relative,
                      "markdown": text if args.command == "show" else ""}],
            checkpoint={"path": relative})
    except Exception as error:  # noqa: BLE001 - one structured object on every path
        evidence = report.write_incident(TOOL, args.offer,
                                         {"reason": "unexpected",
                                          "message": type(error).__name__},
                                         step=args.command,
                                         next_action="read the incident and retry")
        payload = report.envelope(
            TOOL, scope={"offer": args.offer},
            incident={"reason": "unexpected", "message": type(error).__name__,
                      "next_action": "read the incident and retry",
                      "evidence_ref": evidence, "attempts": 1})
        code = 1
    finally:
        connection.close()
    payload["run"] = report.record_run(TOOL, args.offer, code, {"ok": payload.get("ok")},
                                       started)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
