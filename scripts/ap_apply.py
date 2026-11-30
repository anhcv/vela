"""Plan or submit one brand application for one account.

Default is a plan: it surveys the brand, drafts answers and prints exactly what
would be sent. Add ``--commit`` to submit. A lost response is reconciled on the
next run because the live ``applicationSent`` flag is read before submitting.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import runner, state  # noqa: E402
from ap.api import ApiError  # noqa: E402
from ap.state import ApError, Blocked  # noqa: E402
from vela import applystore  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    parser.add_argument("--brand", required=True, help="brand id or a unique name substring")
    parser.add_argument("--commit", action="store_true", help="actually submit the application")
    parser.add_argument("--provider", choices=["deepseek", "gemini", "offline"], default="deepseek")
    parser.add_argument("--force-answers", action="store_true")
    parser.add_argument("--allow-restricted", action="store_true",
                        help="allow a brand that needs policy review")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    state.load_env()
    result = None
    code = 0
    try:
        with state.open_catalog() as db:
            identity = state.identity(args.identity)
            creator = state.creator_for(db, args.identity)
            brand = state.brand_ref(db, args.brand)
            client = runner.client_for(identity)
            user = client.user_data()
            applystore.set_quota(db, args.identity, user["limit"], user["submitted"],
                                 "API submittedApplications")
            result = runner.apply_brand(db, client, identity, creator, brand,
                                        commit=args.commit, provider=args.provider,
                                        force_answers=args.force_answers,
                                        allow_restricted=args.allow_restricted)
            result["quota"] = applystore.quota(db, args.identity)
            result["committed"] = bool(args.commit)
        state.clear_incident(args.identity)
    except (ApError, ApiError, Blocked) as error:
        reason = getattr(error, "reason", "unexpected")
        result = {"error": str(error), "reason": reason, "committed": bool(args.commit)}
        try:
            with state.open_catalog() as db:
                creator = state.creator_for(db, args.identity)
                payload = {"creator": creator["id"], "handle": creator["handle"],
                           "quota": applystore.quota(db, args.identity)}
        except Exception:
            payload = {}
        path = state.write_incident(args.identity, "apply", reason, error, payload,
                                    brand_id=getattr(error, "brand_id", None))
        result["incident"] = str(path)
        code = 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
