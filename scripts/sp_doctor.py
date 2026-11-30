#!/usr/bin/env python
"""Read-only tab/screen diagnosis with screenshots for evidence."""

import argparse
from contextlib import closing
import json

from check_connections import CheckFailed
from sp.inspect import inspect_identity
from sp.state import connect_db


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, action="append", required=True)
    parser.add_argument("--no-shots", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    rows = []
    try:
        with closing(connect_db()) as db:
            for identity_id in args.identity:
                rows.append(inspect_identity(db, identity_id, screenshots=not args.no_shots))
    except CheckFailed as error:
        print(f"sp_doctor: {error}")
        return 1
    if args.json:
        print(json.dumps({"identities": rows}, ensure_ascii=False, indent=2))
        return 0
    for row in rows:
        print(f"{row['identity_id']:04d}: shopify={row['shopify']} collabs={row['collabs']}")
        for tab in row["tabs"]:
            print(f"    tab {tab['tab']}: {tab['screen']} {tab['host']}{tab['path']} {tab['screenshot'] or ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
