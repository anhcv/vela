"""Inspect the live Collabs API for one account (read-only diagnostics).

Use this when a request starts failing after a Collabs change: it verifies the
session, quota, profile and an application query, and prints the operation
names and shapes the pipeline depends on.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import api, runner, state  # noqa: E402
from ap.api import ApiError  # noqa: E402
from ap.state import ApError  # noqa: E402
from vela import applystore  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    parser.add_argument("--brand", help="brand id or name to inspect an application form")
    parser.add_argument("--gid", help="raw Agency GID to query")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    state.load_env()
    payload = {"identity_id": args.identity}
    try:
        with state.open_catalog() as db:
            identity = state.identity(args.identity)
            creator = state.creator_for(db, args.identity)
            client = runner.client_for(identity)
            user = client.user_data()
            applystore.set_quota(db, args.identity, user["limit"], user["submitted"],
                                 "API submittedApplications")
            payload.update({
                "session": "ok",
                "email": user["email"],
                "creator_id": user["creator_id"],
                "waitlist": user["waitlist"],
                "quota": applystore.quota(db, args.identity),
                "social_accounts": [
                    {"platform": item.get("platform"), "username": item.get("username")}
                    for item in client.creator_profile().get("social_accounts") or []
                ],
            })
            gid = args.gid
            if args.brand:
                brand = state.brand_ref(db, args.brand)
                gid = gid or brand["agency_gid"]
            if gid:
                app = client.application(api.brand_gid(gid))
                payload["application_query"] = {
                    "gid": api.brand_gid(gid),
                    "available": app is not None,
                    "questions": [{"id": q.get("id"), "type": q.get("questionType"),
                                   "required": q.get("required"), "question": q.get("question"),
                                   "options": q.get("answerOptions")}
                                  for q in ((app or {}).get("survey") or {}).get("questions") or []],
                    "application_sent": bool(((app or {}).get("brand") or {}).get("applicationSent")),
                    "profile_questions": ((app or {}).get("survey") or {}).get(
                        "availableProfileQuestions") or [],
                    "brand": ((app or {}).get("brand") or {}).get("name"),
                }
        code = 0
    except (ApError, ApiError) as error:
        payload.update({"session": "error", "reason": getattr(error, "reason", "unexpected"),
                        "error": str(error)})
        code = 2
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
