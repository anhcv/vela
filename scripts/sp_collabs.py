#!/usr/bin/env python
"""Advance, or inspect, the Collabs onboarding for one identity."""

import argparse
from contextlib import closing
import json

from check_connections import CheckFailed
from sp import steps
from sp.inspect import inspect_identity
from sp.state import connect_db, status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    parser.add_argument("--inspect", action="store_true", help="only list tabs and screens")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    output = ""
    try:
        with closing(connect_db()) as db:
            if args.inspect:
                payload = inspect_identity(db, args.identity)
            else:
                output = steps.run_collabs(db, args.identity)
                payload = status(db, args.identity)
    except CheckFailed as error:
        print(f"sp_collabs: {error}")
        return 1
    if args.json:
        print(json.dumps({"identity_id": args.identity, "output": output, "status": payload}, ensure_ascii=False, indent=2))
    else:
        if output:
            print(output)
        print(f"{args.identity:04d}: collabs={payload['collabs']}")
        for tab in payload.get("tabs", []):
            print(f"    tab {tab['tab']}: {tab['screen']} {tab['host']}{tab['path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
