#!/usr/bin/env python
"""Retire a blocked Instagram account so the runner buys and imports a new one.

Only retires the token when the failure is about the account itself
(\u0060account_suspended\u0060 or \u0060token_invalid\u0060). The runner then buys a
replacement within \u0060--max-repurchase\u0060 and re-imports it.
"""

import argparse
from contextlib import closing

from check_connections import CheckFailed
from ig.state import connect_db, ensure_run, retire_account, update_run


RETIRABLE = {"account_suspended", "token_invalid", "handle_mismatch", "account_missing"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    parser.add_argument("--reason", default="account_suspended", choices=sorted(RETIRABLE))
    args = parser.parse_args()
    try:
        with closing(connect_db()) as db:
            run = ensure_run(db, args.identity)
            if run["stage"] == "waitlist_ineligible":
                raise CheckFailed("This identity already reached waitlist_ineligible.")
            if not retire_account(db, args.identity, args.reason):
                raise CheckFailed("This identity has no stored token to retire.")
            update_run(
                db, args.identity,
                stage="not_started", handle=None, token_sha256=None, token_ref=None, reason=None,
            )
            print(f"Retired the stored Instagram token for {args.identity:04d} ({args.reason}).")
            print("Run ig_run for this identity; the runner buys a replacement within the limit.")
    except CheckFailed as error:
        print(f"ig_recover: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
