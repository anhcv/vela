"""Show apply-pipeline state per account without touching Collabs (read-only)."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import config, state  # noqa: E402
from ap.state import ApError  # noqa: E402
from vela import applystore  # noqa: E402


def account_payload(db, identity_id):
    identity = state.identity(identity_id)
    creator = state.creator_for(db, identity_id)
    quota = applystore.quota(db, identity_id)
    counts = dict(db.execute(
        "SELECT count(*) AS total,"
        " sum(state='approved') AS approved,"
        " sum(state='approved' AND link<>'') AS with_link"
        " FROM applications WHERE creator_id=?", (creator["id"],)).fetchone())
    attempts = [dict(row) for row in db.execute(
        "SELECT brand_id, action, outcome, reason, detail, ms, at FROM apply_attempts"
        " WHERE identity_id=? ORDER BY id DESC LIMIT 8", (identity_id,))]
    profile = applystore.profile_record(db, identity_id)
    return {
        "identity_id": identity_id,
        "handle": identity["handle"],
        "ig_stage": identity["ig_stage"],
        "creator_id": creator["id"],
        "persona_key": creator["persona_key"],
        "applications": counts["total"] or 0,
        "submitted": counts["total"] or 0,
        "approved": counts["approved"] or 0,
        "with_link": counts["with_link"] or 0,
        "quota": quota,
        "profile": {"state": profile["state"],
                    "changed": profile.get("changed_fields") or [],
                    "updated_at": profile.get("updated_at")},
        "recent": attempts,
        "incident": state.read_incident(identity_id),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        with state.open_catalog() as db:
            identities = ([args.identity] if args.identity
                          else state.identity_ids_only(db))
            payload = [account_payload(db, identity) for identity in identities]
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            for item in payload:
                quota = item["quota"]
                limit = quota["limit"] if quota else "?"
                remaining = quota["remaining"] if quota else "?"
                print(f"{item['identity_id']:04d} @{item['handle']:<24} "
                      f"sent={item['submitted']:<3} approved={item['approved']:<3} "
                      f"links={item['with_link']:<3} quota={remaining}/{limit} "
                      f"profile={item['profile']['state']:<7} "
                      f"ig={item['ig_stage'] or '-'}")
                if item["incident"]:
                    print(f"     incident: {item['incident']['reason']} "
                          f"({item['incident']['step']})")
    except ApError as exc:
        print(json.dumps({"error": str(exc), "reason": exc.reason}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
