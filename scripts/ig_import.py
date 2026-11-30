#!/usr/bin/env python
"""Import the stored token into the identity GPM profile and confirm login."""

import argparse
from contextlib import closing
import logging

from check_connections import CheckFailed
from ig.import_cookies import import_identity
from ig.pipeline import record_step_failure
from ig.report import print_status
from ig.state import connect_db, ensure_run, load_store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        with closing(connect_db()) as db:
            ensure_run(db, args.identity)
            account = load_store()["accounts"].get(str(args.identity))
            if not isinstance(account, dict) or not account.get("token"):
                print("ig_import: buy a token for this identity first.")
                return 1
            try:
                import_identity(db, args.identity, account)
            except CheckFailed as error:
                record_step_failure(db, args.identity, "import", error)
                raise
            print_status(db, args.identity)
    except CheckFailed as error:
        print(f"ig_import: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
