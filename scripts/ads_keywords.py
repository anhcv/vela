#!/usr/bin/env python
"""Import, plan, score or show an Ads keyword set.

import  read a CSV and persist it with explicit source, fetch date and metric type
plan    import a seed CSV with a template source and metric_type=none
score   summarise one stored set
show    print one stored set with its payload

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 done, 1 invalid input or configuration, 2 a person must act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import api, config, keywordplan, keywords, offer, pagefacts, report, store  # noqa: E402

TOOL = "ads_keywords"


def next_action(reason: str) -> str:
    return {
        "csv_header": "add keyword, match_type and ad_group columns",
        "duplicate_keyword": "remove duplicate keywords from the CSV",
        "broad_match_not_allowed": "use EXACT or PHRASE; broad match is out of pilot scope",
        "match_type_invalid": "use EXACT or PHRASE",
        "match_type_missing": "include at least one EXACT and one PHRASE keyword",
        "keyword_count_out_of_range": "keep 3-24 keywords in the set",
        "keyword_group_size": "keep 3-8 keywords in each ad group",
        "keyword_source_is_fixture": "run: python scripts/ads_keywords.py research --out <csv> --offer <id>",
        "toppage_cpc_invalid": "use the measured top-of-page CPC in VND, or leave it empty",
        "no_seeds": "pass --seeds or give the offer a landing page",
        "plan_response": "read the Keyword Planner response and retry",
        "invalid_link": "run: python scripts/aff_offers.py export",
        "ad_group_invalid": "label each keyword core_brand, product_terms or long_tail",
        "keyword_too_long": "shorten the keyword to 80 characters or fewer",
        "search_volume_invalid": "use an integer search volume or leave it empty",
        "source_missing": "pass --source",
        "metric_type_missing": "pass --metric-type (for example search_volume)",
        "fetched_at_missing": "pass --fetched-at",
        "keyword_set_not_found": "check the set id or run import first",
        "offer_not_found": "run: python scripts/aff_offers.py export",
        "offer_no_link": "run: python scripts/aff_offers.py export",
        "offer_not_open": "pick an open offer",
        "file": "check the CSV path and encoding",
    }.get(reason, "read .local/incidents/ads/ and fix the input")


def demand_offer(connection, value, require_commission=True):
    return offer.load_offer(connection, value, require_open=True,
                            require_commission=require_commission)


def read_csv(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise keywords.KeywordError("file", "Cannot read " + str(path) + ": "
                                    + type(exc).__name__) from None


def store_from_file(args):
    item = demand_offer(args.connection, args.offer, require_commission=False)
    items = keywords.parse_csv(read_csv(args.file))
    source = args.source or ("seed:" + Path(args.file).name)
    metric_type = args.metric_type or "none"
    fetched_at = args.fetched_at or keywords.today_iso()
    payload = keywords.build_set(item["offer_id"], items, source=source,
                                 metric_type=metric_type, fetched_at=fetched_at,
                                 market=args.market, language=args.language)
    stored = keywords.store_set(args.connection, payload)
    return {
        "id": stored["id"], "created": stored["created"],
        "offer_id": item["offer_id"], "count": payload["count"],
        "groups": payload["groups"], "match_types": payload["match_types"],
        "source": payload["source"], "metric_type": payload["metric_type"],
        "fetched_at": payload["fetched_at"], "market": payload["market"],
        "language": payload["language"], "checksum": payload["checksum"],
    }


def command_import(args):
    result = store_from_file(args)
    payload = report.envelope(TOOL, ok=1, total=1,
                              scope={"offer": result["offer_id"],
                                     "source": result["source"]},
                              results=[result],
                              checkpoint={"keyword_set": result["id"]})
    print("ads_keywords " + args.command + ": " + str(result["count"]) + " keywords, "
          + ("created " if result["created"] else "reused ") + result["id"],
          file=sys.stderr)
    return payload, 0


def build_client(args):
    settings = config.load(args.env, require=(
        "GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN"))
    return settings, api.GoogleAdsClient(settings)


def command_research(args):
    item = demand_offer(args.connection, args.offer, require_commission=False)
    brand = item.get("brand_name", "")
    if args.seeds:
        seeds = [part.strip() for part in args.seeds.split(",") if part.strip()]
    elif args.mode == "brand":
        seeds = keywordplan.brand_variants(brand, item["link"])
    else:
        facts = pagefacts.read(item["link"], brand=brand)
        seeds = keywordplan.seeds_from(facts, brand)
    settings, client = build_client(args)
    ideas = keywordplan.ideas(client, settings.customer_id, seeds,
                              login_customer_id=settings.login_customer_id,
                              geo=args.geo)
    if args.mode == "brand":
        rows = keywordplan.brand_rows(brand, item["link"], ideas, limit=args.limit)
    else:
        selected = keywordplan.select(ideas, brand, per_group=args.per_group)
        rows = keywordplan.to_rows(selected)
    written = keywordplan.write_csv(args.out, rows)
    groups = {}
    for row in rows:
        groups[row["ad_group"]] = groups.get(row["ad_group"], 0) + 1
    prices = sorted(row["top_of_page_cpc"] for row in rows
                    if row["top_of_page_cpc"] != "")
    result = {
        "offer_id": item["offer_id"], "brand_name": brand, "mode": args.mode,
        "seeds": seeds, "ideas": len(ideas), "rows": written, "groups": groups,
        "keywords": [row["keyword"] for row in rows],
        "cpc_vnd": {"min": prices[0] if prices else None,
                    "max": prices[-1] if prices else None},
        "out": str(args.out),
        "next": "python scripts/ads_keywords.py import --offer " + item["offer_id"]
                + " --file " + str(args.out)
                + " --source keyword_planner --metric-type search_volume",
    }
    payload = report.envelope(TOOL, ok=1, total=1,
                              scope={"offer": item["offer_id"], "seeds": len(seeds)},
                              results=[result],
                              checkpoint={"rows": written, "out": str(args.out)})
    print("ads_keywords research: " + str(written) + " rows from " + str(len(ideas))
          + " ideas -> " + str(args.out), file=sys.stderr)
    return payload, 0


def command_show(args):
    stored = keywords.load_set(args.connection, args.set)
    payload = report.envelope(
        TOOL, ok=1, total=1, scope={"keyword_set": stored["id"]},
        results=[{"id": stored["id"], "offer_id": stored["offer_id"],
                  "source": stored["source"], "metric_type": stored["metric_type"],
                  "fetched_at": stored["fetched_at"], "market": stored["market"],
                  "language": stored["language"], "checksum": stored["checksum"],
                  "score": keywords.score(stored["payload"]),
                  "payload": stored["payload"]}])
    print("ads_keywords show: " + stored["id"], file=sys.stderr)
    return payload, 0


def command_score(args):
    stored = keywords.load_set(args.connection, args.set)
    result = {"id": stored["id"], "offer_id": stored["offer_id"],
              "score": keywords.score(stored["payload"])}
    payload = report.envelope(TOOL, ok=1, total=1,
                              scope={"keyword_set": stored["id"]}, results=[result])
    print("ads_keywords score: " + stored["id"] + " "
          + str(result["score"]["count"]) + " keywords", file=sys.stderr)
    return payload, 0


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["import", "plan", "research", "score", "show"])
    parser.add_argument("--offer", help="offer id or partnership id")
    parser.add_argument("--file", help="keyword CSV path")
    parser.add_argument("--source", help="provenance label for the set")
    parser.add_argument("--metric-type", help="what the numbers mean, e.g. search_volume")
    parser.add_argument("--fetched-at", help="fetch date, YYYY-MM-DD (default: today UTC)")
    parser.add_argument("--market", default="US")
    parser.add_argument("--language", default="en")
    parser.add_argument("--set", help="keyword set id (or offer id for the latest set)")
    parser.add_argument("--mode", choices=["brand", "generic"], default="brand",
                        help="brand builds the domain/stem/brand trio (default)")
    parser.add_argument("--limit", type=int, default=keywordplan.MAX_BRAND_KEYWORDS)
    parser.add_argument("--seeds", help="comma-separated seed keywords")
    parser.add_argument("--out", help="CSV path for research")
    parser.add_argument("--per-group", type=int, default=keywordplan.PER_GROUP,
                        help="generic mode only")
    parser.add_argument("--geo", default=keywordplan.GEO_US)
    parser.add_argument("--env", help="path to an env file with the Ads credentials")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command in ("import", "plan") and not (args.offer and args.file):
        parser.error(args.command + " needs --offer and --file")
    if args.command == "import" and not (args.source and args.metric_type):
        parser.error("import needs --source and --metric-type")
    if args.command in ("score", "show") and not args.set:
        parser.error(args.command + " needs --set")
    if args.command == "research" and not (args.offer and args.out):
        parser.error("research needs --offer and --out")

    started = report.timestamp()
    scope = args.offer or args.set or args.command
    connection = None
    code = 1
    try:
        connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                   init=True)
        args.connection = connection
        handlers = {"import": command_import, "plan": command_import,
                    "research": command_research,
                    "score": command_score, "show": command_show}
        payload, code = handlers[args.command](args)
    except (keywords.KeywordError, keywordplan.PlanError, offer.OfferError,
            pagefacts.PageFactsError, api.AdsError) as exc:
        reason = getattr(exc, "code", None) or getattr(exc, "reason", "keywords")
        path = report.write_incident(TOOL, scope,
                                     {"reason": reason, "message": str(exc)[:400]},
                                     step=args.command, next_action=next_action(reason))
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": reason, "message": str(exc)[:400],
                      "next_action": next_action(reason), "evidence_ref": path,
                      "attempts": 1})
        code = getattr(exc, "exit_code", 1)
    except Exception as exc:  # noqa: BLE001 - one structured object on every path
        path = report.write_incident(
            TOOL, scope, {"reason": "unexpected", "message": type(exc).__name__},
            step=args.command, next_action=next_action("unexpected"))
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": "unexpected", "message": type(exc).__name__,
                      "next_action": next_action("unexpected"), "evidence_ref": path,
                      "attempts": 1})
        code = 1
    finally:
        if connection is not None:
            connection.close()

    payload["run"] = report.record_run(
        TOOL, scope, code,
        {"ok": payload.get("ok"),
         "incident": (payload.get("incident") or {}).get("reason")}, started)
    if payload["run"] is None:
        print("warning: run row was not recorded", file=sys.stderr)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
