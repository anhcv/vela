"""Refresh and verify one account's Collabs session (uses the browser once)."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import config, runner, state  # noqa: E402
from ap.api import ApiError  # noqa: E402
from ap.state import ApError  # noqa: E402
from vela import applystore  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    parser.add_argument("--force", action="store_true", help="ignore the cookie cache")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        with state.open_catalog() as db:
            identity = state.identity(args.identity)
            creator = state.creator_for(db, args.identity)
            client = runner.client_for(identity, force=args.force)
            user = client.user_data()
            applystore.set_quota(db, args.identity, user["limit"], user["submitted"],
                                 "API submittedApplications")
            profile = client.creator_profile()
            payload = {
                "identity_id": args.identity,
                "handle": identity["handle"],
                "creator": creator["id"],
                "email": user["email"],
                "creator_id": user["creator_id"],
                "waitlist": user["waitlist"],
                "submitted": user["submitted"],
                "limit": user["limit"],
                "partnerships": user["partnerships"],
                "profile_complete": bool(
                    (profile.get("profile") or {}).get("firstName")
                    and (profile.get("profile") or {}).get("lastName")),
                "profile_name": " ".join(filter(None, [
                    (profile.get("profile") or {}).get("firstName"),
                    (profile.get("profile") or {}).get("lastName")])),
                "social_accounts": [
                    {"platform": item.get("platform"), "username": item.get("username")}
                    for item in profile.get("social_accounts") or []
                ],
            }
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"{args.identity:04d} {payload['email']} @{payload['handle']} "
                  f"waitlist={payload['waitlist']} applications={payload['submitted']}/"
                  f"{payload['limit']} partnerships={payload['partnerships']} "
                  f"profile={'ok' if payload['profile_complete'] else 'incomplete'}")
        state.clear_incident(args.identity)
        return 0
    except (ApError, ApiError) as exc:
        reason = getattr(exc, "reason", "unexpected")
        try:
            with state.open_catalog() as db:
                creator = state.creator_for(db, args.identity)
                payload = {"creator": creator["id"], "handle": creator["handle"],
                           "quota": applystore.quota(db, args.identity)}
        except Exception:
            payload = {}
        if reason == "auth_expired":
            state.write_incident(args.identity, "session", reason, exc, payload)
        print(json.dumps({"error": str(exc), "reason": reason}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
