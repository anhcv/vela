#!/usr/bin/env python
"""Drive the Collabs/Instagram connect screens for an identity that is logged in."""

import argparse
from contextlib import closing
import logging

from check_connections import CheckFailed
from ig.connect import connect_identity, inspect_identity
from ig.pipeline import record_step_failure
from ig.report import print_status
from ig.state import connect_db, ensure_run, load_store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    parser.add_argument("--inspect", action="store_true", help="list open tabs and screens without clicking")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        with closing(connect_db()) as db:
            ensure_run(db, args.identity)
            if args.inspect:
                inspect_identity(db, args.identity)
                return 0
            account = load_store()["accounts"].get(str(args.identity))
            if not isinstance(account, dict) or not account.get("token"):
                print("ig_connect: no stored token for this identity.")
                return 1
            try:
                connect_identity(db, args.identity, account)
            except CheckFailed as error:
                record_step_failure(db, args.identity, "connect", error)
                raise
            print_status(db, args.identity)
    except CheckFailed as error:
        print(f"ig_connect: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
