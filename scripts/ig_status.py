#!/usr/bin/env python
"""Print Instagram checkpoints, or the last incident, as text or JSON."""

import argparse
from contextlib import closing
import json

from check_connections import CheckFailed
from ig.pipeline import read_incident
from ig.report import list_identities, status_payload
from ig.state import connect_db


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--incidents", action="store_true")
    args = parser.parse_args()
    try:
        with closing(connect_db()) as db:
            identities = [args.identity] if args.identity else list_identities(db)
            rows = [status_payload(db, identity_id) for identity_id in identities]
            for row in rows:
                row["incident"] = read_incident(row["identity_id"]) if args.incidents else None
    except CheckFailed as error:
        print(f"ig_status: {error}")
        return 1
    if args.json:
        print(json.dumps({"identities": rows}, ensure_ascii=False, indent=2))
        return 0
    for row in rows:
        print(
            f"{row['identity_id']:04d}: stage={row['stage']} handle=@{row['handle'] or '?'} "
            f"token={'yes' if row['has_token'] else 'no'} attempts={row['attempts']}"
            f"{(' reason=' + row['reason']) if row['reason'] else ''}"
        )
        if row["incident"]:
            print(
                f"    incident {row['incident']['step']}: {row['incident']['reason']} "
                f"({row['incident']['message'][:80]}) evidence={row['incident']['evidence']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
