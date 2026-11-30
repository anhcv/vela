"""Draft answers for surveyed brands and cache them per brand and persona.

The rule layer answers common questions without a model. Only free-text,
brand-specific questions go to DeepSeek; every answer is checked for shape and
for AI-sounding phrasing before it is stored.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import config, draft, runner, state  # noqa: E402
from ap.api import ApiError  # noqa: E402
from ap.state import ApError, Blocked  # noqa: E402
from vela import applystore  # noqa: E402


def resolve_brands(db, names):
    brands = []
    for name in names:
        brands.append(state.brand_ref(db, name))
    return brands


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    parser.add_argument("--brand", action="append", default=[],
                        help="brand id or name; repeatable")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--provider", choices=["deepseek", "gemini", "offline"], default="deepseek")
    parser.add_argument("--force", action="store_true", help="regenerate even when cached")
    parser.add_argument("--dry-run", action="store_true", help="do not write the cache")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    state.load_env()
    summary = {"identity_id": args.identity, "brands": [], "drafted": 0, "needs_human": 0,
               "errors": 0}
    try:
        with state.open_catalog() as db:
            identity = state.identity(args.identity)
            creator = state.creator_for(db, args.identity)
            if args.brand:
                brands = resolve_brands(db, args.brand)
            else:
                brands = applystore.candidate_rows(
                    db, creator["id"], purpose="apply", limit=args.limit)
            client = None
            for brand in brands:
                survey = applystore.brand_survey(db, brand["id"])
                row = {"brand_id": brand["id"], "name": brand["name"]}
                if survey is None or survey.get("state") != "surveyed":
                    if client is None:
                        client = runner.client_for(identity)
                    if args.dry_run:
                        app = client.application(brand["agency_gid"])
                        if app is None:
                            row["state"] = "closed"
                            summary["brands"].append(row)
                            continue
                        survey = {"brand": app["brand"], "survey": app["survey"] or {},
                                  "state": "surveyed"}
                    else:
                        result = runner.survey_brand(db, client, identity, creator, brand,
                                                     commit=True)
                        row["survey"] = result["state"]
                        if result["state"] != "surveyed":
                            row["state"] = result["state"]
                            summary["brands"].append(row)
                            continue
                        survey = applystore.brand_survey(db, brand["id"])
                if args.dry_run:
                    bundle = draft.draft_answers(creator, brand, survey, provider=args.provider)
                else:
                    bundle = runner.ensure_answers(
                        db, client, identity, creator, brand, survey,
                        provider=args.provider, force=args.force)
                row.update({
                    "state": "drafted",
                    "answers": len(bundle.get("answers") or {}),
                    "sources": bundle.get("sources"),
                    "needs_human": bundle.get("needs_human") or [],
                    "model": bundle.get("model"),
                    "preview": {key: value for key, value in
                                (bundle.get("answers") or {}).items()
                                if bundle.get("sources", {}).get(key) == "ai"},
                })
                summary["drafted"] += 1
                if row["needs_human"]:
                    summary["needs_human"] += 1
                summary["brands"].append(row)
            state.clear_incident(args.identity)
        code = 0
    except (ApError, ApiError, Blocked) as error:
        reason = getattr(error, "reason", "unexpected")
        summary["error"] = str(error)
        summary["reason"] = reason
        try:
            with state.open_catalog() as db:
                creator = state.creator_for(db, args.identity)
                payload = {"creator": creator["id"], "handle": creator["handle"],
                           "quota": applystore.quota(db, args.identity)}
        except Exception:
            payload = {}
        state.write_incident(args.identity, "draft", reason, error, payload)
        summary["errors"] += 1
        code = 2
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        for item in summary["brands"]:
            print(f"{item['name'][:40]:<40} {item.get('state')} "
                  f"answers={item.get('answers', 0)} "
                  f"needs_human={len(item.get('needs_human') or [])}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
