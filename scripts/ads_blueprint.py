#!/usr/bin/env python
"""Build, preview, show or validate one immutable campaign blueprint.

draft     read the page, ask for copy, assemble and print it without storing
build     do the same, then validate and persist the blueprint
show      print the full stored blueprint and its tier summary
validate  validate a blueprint JSON file without writing

The copy comes from three independent pieces: pagefacts reads the products,
copyai asks the model (and caches it), creative applies the rules. This tool only
decides the order and records what happened.

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 done/valid, 1 invalid input or blueprint, 2 a person must act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import (blueprint, copyai, econ, keywords, offer, pagefacts,  # noqa: E402
                      creative, report, store)

TOOL = "ads_blueprint"


def next_action(reason: str) -> str:
    return {
        "offer_not_found": "run: python scripts/aff_offers.py export",
        "offer_no_link": "run: python scripts/aff_offers.py export",
        "offer_not_open": "pick an open offer",
        "keyword_set_not_found": "run: python scripts/ads_keywords.py research ... then import",
        "keyword_set_empty": "import a keyword set with 3-24 keywords",
        "keyword_set_offer_mismatch": "use a keyword set for this offer",
        "keyword_source_is_fixture": "run: python scripts/ads_keywords.py research --offer <id> --out <csv>",
        "keyword_group_size": "keep 3-8 keywords in each tier",
        "keyword_count_out_of_range": "keep 3-24 keywords in the set",
        "broad_match_not_allowed": "use EXACT or PHRASE only",
        "duplicate_keyword": "remove duplicate keywords",
        "bid_above_pilot_max": "lower --bid-cap; 500 VND is the approved pilot maximum",
        "bid_at_or_above_hard_ceiling": "1,000 VND is an absolute ceiling; stop and report",
        "budget_above_cap": "keep the budget at or below the approved daily cap",
        "too_many_headlines": "keep at most 15 headlines per RSA",
        "headline_too_long": "shorten headlines to 30 characters",
        "duplicate_headline": "remove duplicate headlines",
        "headline_banned": "remove promises the shop cannot keep (shipping, refunds, promos)",
        "missing_url": "give every RSA a final URL",
        "sitelink_count": "the campaign needs 4-6 sitelinks",
        "callout_count": "the campaign needs 2-4 callouts",
        "assets_missing": "assemble the campaign assets before building",
        "no_deployable_tier": "raise the bid cap or pick a cheaper tier; see groups",
        "tier_deployable_mismatch": "rebuild the blueprint instead of editing it",
        "schema_version": "rebuild with this tool; only schema 2 deploys",
        "blueprint_not_found": "build the blueprint first",
        "invalid_link": "run: python scripts/aff_offers.py export",
        "file": "check the JSON path",
        "campaign_name_invalid": "use a VL- campaign name",
        "campaign_name_exists": "the live campaign already uses this name",
        "tranche_not_seven_days": "the pilot tranche is seven calendar days",
        "geo_not_us": "the pilot geo is US",
        "language_not_english": "the pilot language is English",
        "network_not_search": "the pilot network is Search only",
    }.get(reason, "read .local/incidents/ads/ and fix the input")


def load_json(path):
    try:
        with open(path, encoding="utf-8-sig") as stream:
            return json.load(stream)
    except (OSError, ValueError) as exc:
        raise blueprint.BlueprintError("file", "Cannot read the blueprint file: "
                                       + type(exc).__name__) from None


def prepare(args, item, keyword_set):
    """Return (facts, copy_by_group, meta) without touching the database."""
    items = (keyword_set.get("payload") or {}).get("items") or []
    facts = pagefacts.read(item["link"], brand=item.get("brand_name", ""),
                           keywords=items)
    settings = copyai.settings_from_env()
    provider = args.provider or settings["provider"]
    generated = copyai.generate(
        args.connection, facts, provider=provider,
        model=args.model or settings["model"],
        key=settings["key"], base_url=settings["base_url"],
        refresh=args.refresh_copy)
    grouped = {}
    for entry in items:
        grouped.setdefault(entry["ad_group"], []).append(entry)
    copy_by_group = {}
    model_items = 0
    sources = []
    for key in blueprint.AD_GROUPS:
        copy = creative.assemble(facts, generated.get("payload"), grouped.get(key) or [],
                                 brand=item.get("brand_name", ""))
        copy_by_group[key] = copy
        model_items += copy["written_by_model"]
        sources.append(copy["source"])
    copy_by_group["shared"] = creative.assemble(facts, generated.get("payload"), items,
                                                brand=item.get("brand_name", ""))
    meta = {
        "source": "ai" if "ai" in sources else ("mixed" if "mixed" in sources
                                                else "fallback"),
        "provider_source": generated.get("source", ""),
        "reason": generated.get("reason", ""),
        "written_by_model": model_items,
        "model": generated.get("model", ""),
        "page_hash": facts.get("page_hash", ""),
    }
    return facts, copy_by_group, meta


def command_draft(args):
    item = offer.load_offer(args.connection, args.offer, require_link=True,
                            require_open=True, require_commission=False)
    keyword_set = keywords.load_set(args.connection, args.keyword_set or args.offer)
    facts, copy_by_group, meta = prepare(args, item, keyword_set)
    shared = copy_by_group.pop("shared")
    result = {
        "offer_id": item["offer_id"], "brand_name": item.get("brand_name", ""),
        "facts": {"domain": facts["domain"], "product_type": facts["product_type"],
                  "facts_source": facts["facts_source"],
                  "products": [row["title"] for row in facts["products"]],
                  "page_hash": facts["page_hash"]},
        "meta": meta,
        "groups": {key: {"source": value["source"],
                         "written_by_model": value["written_by_model"],
                         "headlines": value["headlines"],
                         "descriptions": value["descriptions"]}
                   for key, value in copy_by_group.items()},
        "sitelinks": shared["sitelinks"],
        "callouts": shared["callouts"],
        "audit": {
            "headlines": len(shared["headlines"]),
            "descriptions": len(shared["descriptions"]),
            "sitelinks": len(shared["sitelinks"]),
            "callouts": len(shared["callouts"]),
            "dropped": shared["dropped"],
            "distinct_by_tier": len({tuple(value["headlines"][:6])
                                     for value in copy_by_group.values()}),
        },
    }
    payload = report.envelope(TOOL, ok=1, total=1,
                              scope={"offer": item["offer_id"]},
                              results=[result],
                              checkpoint={"copy_source": meta["source"],
                                          "page_hash": facts["page_hash"]})
    print("ads_blueprint draft: " + item["offer_id"] + " copy=" + meta["source"]
          + " (" + (meta["reason"] or "ok") + ")", file=sys.stderr)
    return payload, 0


def command_build(args):
    item = offer.load_offer(args.connection, args.offer, require_link=True,
                            require_open=True)
    keyword_set = keywords.load_set(args.connection, args.keyword_set or args.offer)
    facts, copy_by_group, meta = prepare(args, item, keyword_set)
    economics = econ.evaluate(item, args.aov_vnd)
    payload = blueprint.build(
        item, keyword_set, economics, facts=facts, copy_by_group=copy_by_group,
        copy_meta=meta, campaign_name_value=args.campaign_name,
        start_date=args.start_date, end_date=args.end_date,
        budget_vnd=args.budget_vnd, max_cpc_bid_vnd=args.bid_cap,
        assumed_cpc_vnd=args.assume_cpc)
    stored = blueprint.store_blueprint(args.connection, payload)
    result = {
        "blueprint_id": stored["blueprint_id"], "version": stored["version"],
        "created": stored["created"], "checksum": stored["checksum"],
        "summary": blueprint.summary(payload),
        "campaign": payload["campaign"], "economics": payload["economics"],
        "valid": True,
    }
    envelope = report.envelope(
        TOOL, ok=1, total=1, scope={"offer": item["offer_id"],
                                    "blueprint": stored["blueprint_id"]},
        results=[result], checkpoint={"version": stored["version"],
                                      "checksum": stored["checksum"]})
    deployable = blueprint.summary(payload)["deployable_tiers"]
    print("ads_blueprint build: " + stored["blueprint_id"] + " v"
          + str(stored["version"]) + " " + payload["campaign"]["name"]
          + " deployable=" + (",".join(deployable) or "none"), file=sys.stderr)
    return envelope, 0


def command_show(args):
    stored = blueprint.load_blueprint(args.connection, args.blueprint)
    payload = report.envelope(
        TOOL, ok=1, total=1, scope={"blueprint": stored["blueprint_id"]},
        results=[{**stored, "summary": blueprint.summary(stored["payload"])}])
    print("ads_blueprint show: " + stored["blueprint_id"], file=sys.stderr)
    return payload, 0


def command_validate(args):
    data = load_json(args.file)
    payload = data.get("payload") if isinstance(data, dict) and "payload" in data else data
    errors = blueprint.validate_payload(payload)
    result = {"valid": not errors, "errors": errors,
              "summary": blueprint.summary(payload) if isinstance(payload, dict) else {},
              "checksum": (payload or {}).get("checksum", "") if isinstance(payload, dict) else ""}
    envelope = report.envelope(TOOL, ok=1 if not errors else 0, total=1,
                               scope={"file": str(args.file)}, results=[result])
    print("ads_blueprint validate: valid=" + str(not errors), file=sys.stderr)
    return envelope, (0 if not errors else 1)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["draft", "build", "show", "validate"])
    parser.add_argument("--offer", help="offer id or partnership id")
    parser.add_argument("--keyword-set", help="keyword set id (default: latest for offer)")
    parser.add_argument("--aov-vnd", type=int, help="estimated AOV in VND")
    parser.add_argument("--start-date", help="YYYY-MM-DD (default: today, account timezone)")
    parser.add_argument("--end-date", help="YYYY-MM-DD (default: start + 6)")
    parser.add_argument("--campaign-name", help="override the VL- campaign name")
    parser.add_argument("--budget-vnd", type=int, default=blueprint.BUDGET_VND)
    parser.add_argument("--bid-cap", type=int, default=blueprint.MAX_CPC_VND,
                        help="per-tier bid cap; must stay inside the approval")
    parser.add_argument("--assume-cpc", type=int, default=None,
                        help="VND to use when the planner has no top-of-page bid")
    parser.add_argument("--provider", choices=list(copyai.PROVIDERS))
    parser.add_argument("--model", help="model id (default: VELA_COPY_MODEL or deepseek-chat)")
    parser.add_argument("--refresh-copy", action="store_true",
                        help="ignore the copy cache and call the model again")
    parser.add_argument("--blueprint", help="blueprint id or offer id for show")
    parser.add_argument("--file", help="blueprint JSON for validate")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command in ("draft", "build") and not args.offer:
        parser.error(args.command + " needs --offer")
    if args.command == "build" and not args.aov_vnd:
        parser.error("build needs --aov-vnd")
    if args.command == "show" and not args.blueprint:
        parser.error("show needs --blueprint")
    if args.command == "validate" and not args.file:
        parser.error("validate needs --file")

    started = report.timestamp()
    scope = args.offer or args.blueprint or args.file or args.command
    connection = None
    code = 1
    try:
        connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                   init=True)
        args.connection = connection
        handlers = {"draft": command_draft, "build": command_build,
                    "show": command_show, "validate": command_validate}
        payload, code = handlers[args.command](args)
    except (blueprint.BlueprintError, keywords.KeywordError, offer.OfferError,
            econ.BidRejected, pagefacts.PageFactsError, copyai.CopyError) as exc:
        reason = getattr(exc, "code", None) or getattr(exc, "reason", "blueprint_invalid")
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
