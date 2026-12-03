#!/usr/bin/env python
"""Build, preview, show or validate one brand campaign blueprint.

draft     read the page, ask for copy, assemble and print it without storing
build     do the same, then validate and persist the blueprint
show      print the stored blueprint and its summary
validate  validate a blueprint JSON file without writing

The copy comes from three independent pieces: pagefacts reads the products,
copyai asks the model (and caches it), creative applies the brand rules. This tool
only decides the order and records what happened.

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 done/valid, 1 invalid input or blueprint, 2 a person must act.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import (assumptions, blueprint, copyai, creative, econ,  # noqa: E402
                      keywords, offer, pagefacts, report, store)

TOOL = "ads_blueprint"
IMAGE_DIR = ROOT / ".local" / "ads-images"


def next_action(reason: str) -> str:
    return {
        "offer_not_found": "run: python scripts/aff_offers.py export",
        "offer_no_link": "run: python scripts/aff_offers.py export",
        "offer_not_open": "pick an open offer",
        "commission_unsupported": "pass --commission-percent from the approval email",
        "commission_invalid": "use a percentage between 1 and 100",
        "keyword_set_not_found": "run: python scripts/ads_keywords.py research --offer <id> --out <csv>",
        "keyword_set_empty": "import a keyword set with 3-15 brand keywords",
        "keyword_set_offer_mismatch": "use a keyword set for this offer",
        "keyword_set_not_brand": "build the set with --mode brand",
        "keyword_source_is_fixture": "run: python scripts/ads_keywords.py research --offer <id> --out <csv>",
        "keyword_group_size": "keep 3-15 keywords in the brand set",
        "keyword_count_out_of_range": "keep 3-15 brand keywords",
        "broad_match_not_allowed": "use EXACT or PHRASE only",
        "duplicate_keyword": "remove duplicate keywords",
        "brand_bid_cap_invalid": "keep the brand bid cap at or below 3,000 VND (20,000 with --explore)",
        "bid_above_explore_cap": "an exploration bid cannot exceed 20,000 VND",
        "explore_budget_too_high": "exploration is capped at 100,000 VND per day",
        "budget_too_small_for_cpc": "raise the daily budget or skip this brand: too few clicks to learn",
        "bid_below_floor": "a brand bid must stay above the floor",
        "budget_above_cap": "keep the budget at or below the approved daily cap",
        "too_many_keywords": "a brand set holds at most 15 keywords",
        "volume_too_low": "this brand has no measurable demand; consider not running",
        "cpc_above_cap": "raise the brand bid cap or pick another offer",
        "too_many_headlines": "keep at most 15 headlines per RSA",
        "headline_too_long": "shorten headlines to 30 characters",
        "duplicate_headline": "remove duplicate headlines",
        "headline_banned": "remove promises the shop cannot keep",
        "missing_url": "give the RSA a final URL",
        "sitelink_count": "the campaign needs 4-6 sitelinks",
        "callout_count": "the campaign needs 2-4 callouts",
        "assets_missing": "assemble the campaign assets before building",
        "no_deployable_tier": "see groups; nothing is affordable at this cap",
        "tier_deployable_mismatch": "rebuild the blueprint instead of editing it",
        "schema_version": "rebuild with this tool; only schema 3 deploys",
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
    """Return (facts, copy, meta, images) without touching the database."""
    items = (keyword_set.get("payload") or {}).get("items") or []
    brand = item.get("brand_name", "")
    facts = pagefacts.read(item["link"], brand=brand, keywords=items)
    settings = copyai.settings_from_env()
    provider = args.provider or settings["provider"]
    generated = copyai.generate(
        args.connection, facts, provider=provider,
        model=args.model or settings["model"],
        key=settings["key"], base_url=settings["base_url"],
        refresh=args.refresh_copy)
    copy = creative.assemble_brand(facts, items, brand, generated.get("payload"))
    images = []
    if not args.skip_images:
        image = pagefacts.fetch_image(item["link"], IMAGE_DIR)
        images = [image] if image else []
    meta = {
        "source": copy.get("source", ""),
        "provider_source": generated.get("source", ""),
        "reason": generated.get("reason", ""),
        "written_by_model": copy.get("written_by_model", 0),
        "model": generated.get("model", ""),
        "page_hash": facts.get("page_hash", ""),
    }
    return facts, copy, meta, images


def command_draft(args):
    item = offer.load_offer(args.connection, args.offer, require_link=True,
                            require_open=True, require_commission=False)
    keyword_set = keywords.load_set(args.connection, args.keyword_set or args.offer)
    facts, copy, meta, images = prepare(args, item, keyword_set)
    result = {
        "offer_id": item["offer_id"], "brand_name": item.get("brand_name", ""),
        "facts": {"domain": facts["domain"], "product_type": facts["product_type"],
                  "facts_source": facts["facts_source"],
                  "products": [row["title"] for row in facts["products"]],
                  "page_hash": facts["page_hash"]},
        "meta": meta,
        "copy": {"headlines": copy["headlines"],
                 "descriptions": copy["descriptions"],
                 "sitelinks": copy["sitelinks"],
                 "callouts": copy["callouts"],
                 "snippets": copy.get("snippets") or []},
        "images": [{"sha": entry["sha"], "mime": entry["mime"],
                    "bytes": entry["bytes"]} for entry in images],
        "audit": {
            "headlines": len(copy["headlines"]),
            "descriptions": len(copy["descriptions"]),
            "descriptions_with_brand": sum(
                1 for text in copy["descriptions"] if creative.has_brand(
                    text, item.get("brand_name", ""))),
            "sitelinks": len(copy["sitelinks"]),
            "callouts": len(copy["callouts"]),
            "snippets": len(copy.get("snippets") or []),
            "images": len(images),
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
    item = offer.load_offer(
        args.connection, args.offer, require_link=True, require_open=True,
        require_commission=args.commission_percent is None)
    keyword_set = keywords.load_set(args.connection, args.keyword_set or args.offer)
    facts, copy, meta, images = prepare(args, item, keyword_set)
    measured = pagefacts.read_aov(item["link"]) if args.aov_auto else None
    choice = assumptions.aov_for(item["offer_id"], explicit=args.aov_vnd,
                                 measured=measured)
    if choice["basis"] == "assumed_default":
        print("ads_blueprint: WARNING no operator AOV and no measured price;"
              " using 1,000,000 VND. Record one with ads_aov.py set.",
              file=sys.stderr)
    economics = econ.evaluate(item, choice["aov_vnd"],
                              commission_percent=args.commission_percent,
                              cvr_floor=args.cvr_floor,
                              aov_basis=choice["basis"])
    payload = blueprint.build(
        item, keyword_set, economics, facts=facts, copy=copy, copy_meta=meta,
        images=images, campaign_name_value=args.campaign_name,
        start_date=args.start_date, end_date=args.end_date,
        budget_vnd=args.budget_vnd, brand_bid_cap_vnd=args.bid_cap,
        floor_cpc_vnd=args.floor_cpc, explore=args.explore,
        forced_bid_vnd=args.bid_vnd)
    stored = blueprint.store_blueprint(args.connection, payload)
    summary = blueprint.summary(payload)
    result = {
        "blueprint_id": stored["blueprint_id"], "version": stored["version"],
        "created": stored["created"], "checksum": stored["checksum"],
        "summary": summary, "campaign": payload["campaign"],
        "economics": payload["economics"], "valid": True,
    }
    envelope = report.envelope(
        TOOL, ok=1, total=1, scope={"offer": item["offer_id"],
                                    "blueprint": stored["blueprint_id"]},
        results=[result], checkpoint={"version": stored["version"],
                                      "checksum": stored["checksum"]})
    print("ads_blueprint build: " + stored["blueprint_id"] + " v"
          + str(stored["version"]) + " " + payload["campaign"]["name"]
          + " deployable=" + (",".join(summary["deployable_tiers"]) or "none"),
          file=sys.stderr)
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
    parser.add_argument("--aov-vnd", type=int, default=None,
                        help="AOV in VND; falls back to the operator assumption, then a"
                             " page median, then 1,000,000")
    parser.add_argument("--aov-auto", action="store_true",
                        help="derive the AOV from the prices the storefront publishes")
    parser.add_argument("--commission-percent", type=float, default=None,
                        help="operator-supplied commission percent when terms are unclear")
    parser.add_argument("--start-date", help="YYYY-MM-DD (default: today, account timezone)")
    parser.add_argument("--end-date", help="YYYY-MM-DD (default: start + 6)")
    parser.add_argument("--campaign-name", help="override the VL- campaign name")
    parser.add_argument("--budget-vnd", type=int, default=blueprint.BUDGET_VND)
    parser.add_argument("--bid-cap", type=int, default=blueprint.BRAND_BID_CAP_VND,
                        help="brand bid cap in VND (approved: 3,000)")
    parser.add_argument("--floor-cpc", type=int, default=blueprint.FLOOR_CPC_VND,
                        help="bid used when the planner has no estimate")
    parser.add_argument("--bid-vnd", type=int, default=None,
                        help="pin the bid (a floor probe), bypassing the market clamp")
    parser.add_argument("--explore", action="store_true",
                        help="learning campaign: bid the market, bound the loss with the budget")
    parser.add_argument("--cvr-floor", type=float, default=blueprint.BRAND_CVR_FLOOR,
                        help="conversion rate the brand tier is underwritten at")
    parser.add_argument("--provider", choices=list(copyai.PROVIDERS))
    parser.add_argument("--model", help="model id (default: VELA_COPY_MODEL or deepseek-chat)")
    parser.add_argument("--refresh-copy", action="store_true",
                        help="ignore the copy cache and call the model again")
    parser.add_argument("--skip-images", action="store_true",
                        help="do not fetch the storefront image")
    parser.add_argument("--blueprint", help="blueprint id or offer id for show")
    parser.add_argument("--file", help="blueprint JSON for validate")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command in ("draft", "build") and not args.offer:
        parser.error(args.command + " needs --offer")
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
