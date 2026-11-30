#!/usr/bin/env python
"""Buy one Instagram token for an identity, persist it, then stop."""

import argparse
from contextlib import closing
import logging

from check_connections import CheckFailed, load_config
from ig.buy import buy_identity
from ig.report import print_status
from ig.state import connect_db, ensure_run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        with closing(connect_db()) as db:
            ensure_run(db, args.identity)
            buy_identity(db, args.identity, load_config())
            print_status(db, args.identity)
    except CheckFailed as error:
        print(f"ig_buy: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
