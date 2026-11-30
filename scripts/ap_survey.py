"""Survey brand application forms through the Collabs API (no browser per brand).

For each candidate brand this stores the real questions, available profile
questions, description and application state. Brands that answer ``UNAUTHORIZED``
are marked ``closed``; bad GIDs are ``invalid``; a store/name mismatch is
``mismatch``. Those states are terminal for automated apply until a person resets
the brand with ``applystore.reset_survey``.
"""

import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import config, runner, state  # noqa: E402
from ap.api import ApiError, AuthError, RateLimited, Transient  # noqa: E402
from ap.state import ApError  # noqa: E402
from vela import applystore  # noqa: E402


def survey_with_retry(db, client, identity, creator, brand, commit=True):
    try:
        return runner.survey_brand(db, client, identity, creator, brand, commit=commit)
    except Transient:
        return runner.survey_brand(db, client, identity, creator, brand, commit=commit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    parser.add_argument("--brand", help="brand id or name to survey directly")
    parser.add_argument("--reset", action="store_true",
                        help="clear a dead/closed/mismatch marker before re-checking")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--refresh", action="store_true", help="re-survey already surveyed brands")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--include-restricted", action="store_true",
                        help="also survey brands that need policy review")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    summary = {"identity_id": args.identity, "candidates": 0, "surveyed": 0,
               "closed": 0, "invalid": 0, "mismatch": 0, "already_applied": 0,
               "errors": 0, "brands": []}
    try:
        with state.open_catalog() as db:
            identity = state.identity(args.identity)
            creator = state.creator_for(db, args.identity)
            if args.brand:
                brand = state.brand_ref(db, args.brand)
                if args.reset:
                    applystore.reset_survey(db, brand["id"])
                candidates = [brand]
            else:
                candidates = applystore.candidate_rows(
                    db, creator["id"], include_restricted=args.include_restricted,
                    purpose="refresh" if args.refresh else "survey", limit=args.limit)
            summary["candidates"] = len(candidates)
            if not args.dry_run and candidates:
                client = runner.client_for(identity)
                user = client.user_data()
                applystore.set_quota(db, args.identity, user["limit"], user["submitted"],
                                     "API submittedApplications")
                summary["quota"] = applystore.quota(db, args.identity)
            for brand in candidates:
                row = {"brand_id": brand["id"], "name": brand["name"],
                       "category": brand["product_category"],
                       "policy": brand["policy_status"]}
                if args.dry_run:
                    row["state"] = "planned"
                    summary["brands"].append(row)
                    continue
                try:
                    result = survey_with_retry(db, client, identity, creator, brand,
                                               commit=True)
                except AuthError:
                    raise
                except RateLimited:
                    raise
                except Transient as error:
                    summary["errors"] += 1
                    row.update({"state": "error", "reason": "network", "message": str(error)})
                    summary["brands"].append(row)
                    continue
                except ApiError as error:
                    summary["errors"] += 1
                    row.update({"state": "error", "reason": error.reason,
                                "message": str(error)[:200]})
                    summary["brands"].append(row)
                    continue
                row.update(result)
                if result["state"] == "surveyed":
                    summary["surveyed"] += 1
                elif result["state"] in {"closed", "invalid", "mismatch"}:
                    summary[result["state"]] += 1
                elif result["state"] == "already_applied":
                    summary["already_applied"] += 1
                summary["brands"].append(row)
                print(f"{brand['name'][:44]:<44} {result['state']} "
                      f"questions={result.get('questions', 0)}", flush=True)
                time.sleep(random.uniform(0.8, 1.8))
        state.clear_incident(args.identity)
        code = 0
    except (ApError, ApiError) as error:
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
        state.write_incident(args.identity, "survey", reason, error, payload)
        code = 2
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"survey {summary.get('surveyed', 0)}/{summary.get('candidates', 0)} "
              f"closed={summary.get('closed', 0)} invalid={summary.get('invalid', 0)} "
              f"mismatch={summary.get('mismatch', 0)} errors={summary.get('errors', 0)}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
