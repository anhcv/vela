#!/usr/bin/env python
"""Allocate the GPM profile for one identity and open its signup tab."""

import argparse
from contextlib import closing
import json

from check_connections import CheckFailed
from sp.state import connect_db
from sp.steps import prepare_identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        with closing(connect_db()) as db:
            profile_id = prepare_identity(db, args.identity)
    except CheckFailed as error:
        print(f"sp_prepare: {error}")
        return 1
    if args.json:
        print(json.dumps({"identity_id": args.identity, "profile_ready": True}, ensure_ascii=False))
    else:
        print(f"{args.identity:04d}: profile ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
