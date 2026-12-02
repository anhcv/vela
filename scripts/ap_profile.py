#!/usr/bin/env python
"""Fill the one-time Collabs profile for accounts that already applied.

This is a standalone step in the apply chain: it reads the creator profile over
the Collabs API, fills only the fields onboarding left empty, verifies the
result and stores one checkpoint in ``creator_profiles``. It never touches
brands, quota or applications. The browser opens only when the saved Collabs
session has expired.

See docs/brand-apply.md ("Edit profile") for the chain order.
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import config, profile, session, state  # noqa: E402
from ap.api import ApiError, AuthError  # noqa: E402
from ap.profile import ProfileError  # noqa: E402
from ap.state import ApError  # noqa: E402
from vela import applystore  # noqa: E402


def select_identities(db, args):
    if args.identity:
        return [args.identity]
    if args.identities:
        return state.parse_identities(args.identities)
    return state.identity_ids_only(db)


def clear_profile_incident(identity_id):
    incident = state.read_incident(identity_id)
    if incident and incident.get("step") == "profile":
        state.clear_incident(identity_id)


def run_one(db, identity_id, args, events, quiet):
    result = {"identity_id": identity_id, "state": "ok", "changed": []}
    try:
        identity = state.identity(identity_id)
        creator = state.creator_for(db, identity_id)
    except ApError as error:
        result.update(state="skipped", reason=error.reason, message=str(error)[:200])
        return result
    record = applystore.profile_record(db, identity_id)
    if record["state"] == "ready" and not args.force:
        result.update(state="already", changed=[])
        if not quiet:
            state.emit(events, identity_id, "profile", "already", record["display_name"])
        return result
    try:
        client = session.client_for(identity_id, identity["profile_id"],
                                    alias=identity.get("alias", ""))
        outcome = profile.ensure_profile(db, client, identity, creator,
                                         commit=args.commit, force=args.force)
        result.update(outcome)
        if not quiet:
            state.emit(events, identity_id, "profile", outcome.get("state", "ok"),
                       ",".join(outcome.get("changed") or []) or None)
        if outcome.get("state") in {"ready", "updated", "already"}:
            clear_profile_incident(identity_id)
    except ProfileError as error:
        result.update(state="blocked", reason=error.reason, message=str(error)[:300])
        state.write_incident(identity_id, "profile", error.reason, error,
                             {"creator": creator["id"], "handle": creator.get("handle")})
        if not quiet:
            state.emit(events, identity_id, "profile", "blocked", error.reason)
    except AuthError as error:
        result.update(state="blocked", reason="auth_expired", message=str(error)[:300])
        state.write_incident(identity_id, "profile", "auth_expired", error,
                             {"creator": creator["id"], "handle": creator.get("handle")})
    except ApiError as error:
        result.update(state="blocked", reason=getattr(error, "reason", "api"),
                      message=str(error)[:300])
        state.write_incident(identity_id, "profile", getattr(error, "reason", "api"), error,
                             {"creator": creator["id"], "handle": creator.get("handle")})
    except ApError as error:
        result.update(state="blocked", reason=error.reason, message=str(error)[:300])
        state.write_incident(identity_id, "profile", error.reason, error,
                             {"creator": creator["id"], "handle": creator.get("handle")})
    except Exception as error:  # noqa: BLE001 - one identity must not stop the batch
        result.update(state="blocked", reason="unexpected",
                      message=f"{type(error).__name__}: {error}"[:300])
        state.write_incident(identity_id, "profile", "unexpected", error,
                             {"creator": creator["id"], "handle": creator.get("handle")})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int)
    parser.add_argument("--identities", default="", help="comma list or range, e.g. 31-50")
    parser.add_argument("--all", action="store_true", help="every synced creator")
    parser.add_argument("--limit", type=int, default=0, help="stop after N identities")
    parser.add_argument("--commit", action="store_true", help="write the profile; default is a plan")
    parser.add_argument("--force", action="store_true", help="re-check even when marked ready")
    parser.add_argument("--stop-on-error", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    if not (args.identity or args.identities or args.all):
        parser.error("pass --identity, --identities or --all")
    state.load_env()
    events = []
    started_at = time.time()
    with state.open_catalog() as db:
        identities = select_identities(db, args)
        if args.limit:
            identities = identities[:args.limit]
        results = []
        for identity_id in identities:
            result = run_one(db, identity_id, args, events, args.quiet or args.json)
            results.append(result)
            if args.stop_on_error and result["state"] == "blocked":
                break
    counts = {}
    for item in results:
        counts[item["state"]] = counts.get(item["state"], 0) + 1
    summary = {
        "commit": args.commit,
        "identities": len(results),
        "counts": counts,
        "blocked": [item["identity_id"] for item in results if item["state"] == "blocked"],
        "results": results,
        "log": str(state.write_log(events, started_at, "profile")) if events else None,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        for item in results:
            detail = ",".join(item.get("changed") or []) or item.get("reason", "")
            print(f"{item['identity_id']:04d} {item['state']:<10} {detail}")
        print(json.dumps({key: summary[key] for key in
                          ("commit", "identities", "counts", "blocked", "log")},
                         ensure_ascii=False))
    return 2 if summary["blocked"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
