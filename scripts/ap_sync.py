"""Sync partnership status and affiliate links from Collabs into the catalog.

Reads the creator's partnership list, maps each partnership to a catalog brand by
Shopify store ID or exact name, then records submitted/approved/declined states.
Approved partnerships get the affiliate link and code when the offer exposes it.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import runner, state  # noqa: E402
from ap.api import ApiError  # noqa: E402
from ap.state import ApError  # noqa: E402
from vela import applystore  # noqa: E402


def sync_one(db, identity_id):
    identity = state.identity(identity_id)
    creator = state.creator_for(db, identity_id)
    client = runner.client_for(identity)
    return runner.sync_account(db, client, identity, creator, commit=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", default="", help="comma list or range, e.g. 2-5,11")
    parser.add_argument("--identity", type=int, action="append", default=[])
    parser.add_argument("--all", action="store_true", help="every synced creator")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    state.load_env()
    summary = {"accounts": {}, "blocked": []}
    try:
        with state.open_catalog() as db:
            if args.identity:
                identities = sorted(set(args.identity))
            elif args.identities:
                identities = state.parse_identities(args.identities)
            elif args.all:
                identities = state.identity_ids_only(db)
            else:
                identities = state.identity_ids_only(db)
        for identity_id in identities:
            try:
                with state.open_catalog() as db:
                    summary["accounts"][str(identity_id)] = sync_one(db, identity_id)
                state.clear_incident(identity_id)
            except (ApError, ApiError) as error:
                reason = getattr(error, "reason", "unexpected")
                summary["accounts"][str(identity_id)] = {"error": str(error), "reason": reason}
                summary["blocked"].append(identity_id)
                try:
                    with state.open_catalog() as db:
                        creator = state.creator_for(db, identity_id)
                        payload = {"creator": creator["id"], "handle": creator["handle"],
                                   "quota": applystore.quota(db, identity_id)}
                except Exception:
                    payload = {}
                state.write_incident(identity_id, "sync", reason, error, payload)
    except ApError as error:
        summary["error"] = str(error)
        if args.json:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            print(str(error), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        for identity_id, account in summary["accounts"].items():
            if "error" in account:
                print(f"{int(identity_id):04d} error {account['reason']}: {account['error']}")
                continue
            quota = account["quota"]
            print(f"{int(identity_id):04d} partnerships={account['partnerships']} "
                  f"matched={account['matched']} approved={account['approved']} "
                  f"inactive={account.get('inactive', 0)} links={account['links']} "
                  f"quota={quota['remaining']}/{quota['limit']}")
    return 2 if summary["blocked"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
