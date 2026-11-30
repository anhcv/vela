#!/usr/bin/env python
"""Print Shopify/Collabs checkpoints, as text or JSON."""

import argparse
from contextlib import closing
import json

from check_connections import CheckFailed
from sp.state import connect_db, list_identities, parse_identities, read_incident, status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, action="append")
    parser.add_argument("--identities", help="e.g. 6-10 or 6,8,10")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--incidents", action="store_true")
    args = parser.parse_args()
    selected = args.identity or (parse_identities(args.identities) if args.identities else None)
    try:
        with closing(connect_db()) as db:
            rows = [status(db, identity_id) for identity_id in list_identities(db, selected)]
            for row in rows:
                row["incident"] = read_incident(row["identity_id"]) if args.incidents else None
    except CheckFailed as error:
        print(f"sp_status: {error}")
        return 1
    if args.json:
        print(json.dumps({"identities": rows}, ensure_ascii=False, indent=2))
        return 0
    for row in rows:
        print(
            f"{row['identity_id']:04d}: shopify={row['shopify']} collabs={row['collabs']} "
            f"profile={'yes' if row['profile_ready'] else 'no'}"
        )
        if row.get("incident"):
            incident = row["incident"]
            print(f"    incident {incident['step']}: {incident['reason']} - {incident['next_action']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
