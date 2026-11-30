"""Review normalized Google Ads daily totals and authorized commission statements offline.

Ads CSV header:
date,timezone,currency,customer_id,campaign_id,partnership_id,paid_search,clicks,cost_vnd
One campaign/customer/date total. paid_search is allowed, denied, or unknown
for that campaign's actual traffic, including keyword and destination restrictions.

Commission CSV header:
date,timezone,currency,event_id,partnership_id,kind,amount_vnd
One immutable event. Prefix IDs with their source if needed. Use valid_order or
void_order once per order/status transition (amount=0). commission is a recognized
commission, reversal reverses it, payout is cash received. Provide positive integral
amounts for financial events. Keep pending estimates out of the statement.

Both sources must be normalized to VND and the same civil reporting time zone
before import. Leave partnership_id empty for unknown attribution or use a
pipe-delimited candidate list for an ambiguous match. All results go to stdout.
"""
import argparse
import csv
import datetime as dt
import json
import sys
from collections import defaultdict
from pathlib import Path


ADS_FIELDS = "date timezone currency customer_id campaign_id partnership_id paid_search clicks cost_vnd".split()
LEDGER_FIELDS = "date timezone currency event_id partnership_id kind amount_vnd".split()
KINDS = {"valid_order", "void_order", "commission", "reversal", "payout"}
TEST_BUDGET_VND = 20_000_000


def parse_day(value):
    day = dt.date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("expected date YYYY-MM-DD")
    return day


def integer(value):
    if not value.isascii() or not value.isdecimal():
        raise ValueError("expected a nonnegative whole number")
    return int(value)


def read_rows(path, fields, natural_key, timezone, start, end):
    seen = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError(f"{path}: missing or duplicated headers")
        missing = set(fields) - set(reader.fieldnames)
        if missing:
            raise ValueError(f"{path}: missing fields {', '.join(sorted(missing))}")
        for row in reader:
            try:
                if None in row or any(row[k] is None for k in fields):
                    raise ValueError("mismatched number of columns")
                record = {k: row[k].strip() for k in fields}
                if record["currency"] != "VND" or record["timezone"] != timezone:
                    raise ValueError("currency or reporting timezone differs; normalize the source first")
                day = parse_day(record["date"])
                key = tuple(record[k] for k in natural_key)
                if not all(key):
                    raise ValueError("empty source identifier")
                if key in seen:
                    if seen[key] != record:
                        raise ValueError("conflicting rows for the same source identifier; reconcile upstream")
                    continue
                seen[key] = record
                if start <= day <= end:
                    yield record
            except ValueError as exc:
                raise ValueError(f"{path}:{reader.line_num}: {exc}") from exc


def group_key(raw):
    ids = {value.strip() for value in raw.split("|") if value.strip()}
    if not ids:
        return "unknown", ""
    if len(ids) > 1:
        return "ambiguous", "|".join(sorted(ids))
    return "matched", ids.pop()


def totals():
    return dict.fromkeys(("clicks", "cost_vnd", "valid_orders", "void_orders",
                          "commission_vnd", "reversal_vnd", "payout_vnd"), 0)


def computed(raw):
    earned = raw["commission_vnd"] - raw["reversal_vnd"]
    return {**raw, "net_orders": raw["valid_orders"] - raw["void_orders"],
            "recognized_net_commission_vnd": earned,
            "commission_less_ads_vnd": earned - raw["cost_vnd"]}


def review(ads, commissions, start, end, timezone="Asia/Ho_Chi_Minh"):
    start_day, end_day = parse_day(start), parse_day(end)
    if start_day > end_day:
        raise ValueError("start must be on or before end")
    if not timezone.strip():
        raise ValueError("reporting timezone is required")
    portfolio = totals()
    by_day_group = defaultdict(totals)
    by_group = defaultdict(totals)
    rights = defaultdict(set)

    def add(row, changes):
        group = group_key(row["partnership_id"])
        for table in (portfolio, by_group[group], by_day_group[(row["date"], group)]):
            for field, value in changes.items():
                table[field] += value
        return group

    for row in read_rows(ads, ADS_FIELDS, ("customer_id", "campaign_id", "date"), timezone, start_day, end_day):
        if row["paid_search"] not in {"allowed", "denied", "unknown"}:
            raise ValueError("paid_search must be allowed, denied or unknown")
        group = add(row, {"clicks": integer(row["clicks"]), "cost_vnd": integer(row["cost_vnd"])})
        rights[group].add(row["paid_search"])

    for row in read_rows(commissions, LEDGER_FIELDS, ("event_id",), timezone, start_day, end_day):
        kind, amount = row["kind"], integer(row["amount_vnd"])
        if kind not in KINDS:
            raise ValueError(f"unrecognized commission event kind {kind!r}")
        if kind in {"valid_order", "void_order"}:
            if amount:
                raise ValueError("order events must have amount_vnd=0")
            changes = {"valid_orders" if kind == "valid_order" else "void_orders": 1}
        else:
            if amount == 0:
                raise ValueError("financial events must have positive amount_vnd")
            changes = {kind + "_vnd": amount}
        add(row, changes)

    partnerships = []
    for group, raw in sorted(by_group.items()):
        row = computed(raw)
        permissions = rights[group]
        if "denied" in permissions:
            proposal = "review_stop_paid_search"
        elif group[0] != "matched":
            proposal = "resolve_attribution"
        elif "unknown" in permissions:
            proposal = "verify_paid_search_rights"
        elif not permissions or row["recognized_net_commission_vnd"] <= 0:
            proposal = "wait_for_verified_data"
        elif row["commission_less_ads_vnd"] <= 0:
            proposal = "review_spend_and_settlement_lag"
        else:
            proposal = "review_profitable_partnership"
        partnerships.append({"attribution": group[0], "partnership_id": group[1],
                             **row, "paid_search_values": sorted(permissions), "proposal": proposal})
    return {
        "period": {"start_inclusive": start, "end_inclusive": end, "timezone": timezone, "currency": "VND"},
        "pilot": {"total_budget_vnd": TEST_BUDGET_VND, "proposed_bid_range_vnd": [500, 800],
                  "daily_loss_limit_vnd": None},
        "measurement": "Statement dates; commission less Ads excludes overhead, tax and creator share. "
                       "Payout is a cash movement. Missing or immature commission data can depress results. "
                       "Budget is pilot-wide; compare window spend to budget only with complete pilot coverage.",
        "portfolio": computed(portfolio), "partnerships": partnerships,
        "by_date_and_partnership": [
            {"date": day, "attribution": group[0], "partnership_id": group[1], **computed(raw)}
            for (day, group), raw in sorted(by_day_group.items())
        ],
    }


def main():
    parser = argparse.ArgumentParser(description="Offline Google Ads and commission report",
                                     epilog=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ads", required=True)
    parser.add_argument("--commissions", required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--timezone", default="Asia/Ho_Chi_Minh")
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.ads, args.commissions, args.start, args.end, args.timezone), indent=2))
    except (OSError, csv.Error, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
