#!/usr/bin/env python
"""Wait for, open or confirm the Shopify verification email for one identity."""

import argparse
from contextlib import closing
import json

from check_connections import CheckFailed
from sp import steps
from sp.state import connect_db, status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    parser.add_argument("--wait", type=int, metavar="SECONDS", help="watch the mailbox before acting")
    parser.add_argument("--verify", action="store_true", help="open the matched verification link once")
    parser.add_argument("--reopen", action="store_true", help="allow retrying a link already opened once")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    output = ""
    try:
        with closing(connect_db()) as db:
            if args.wait:
                output = steps.wait_email(db, args.identity, args.wait)
            if args.verify:
                output = (output + "\n" + steps.verify_email(db, args.identity, args.reopen)).strip()
            payload = status(db, args.identity)
    except CheckFailed as error:
        print(f"sp_email: {error}")
        return 1
    if args.json:
        print(json.dumps({"identity_id": args.identity, "output": output, "status": payload}, ensure_ascii=False, indent=2))
    else:
        if output:
            print(output)
        print(f"{args.identity:04d}: shopify={payload['shopify']} message={'yes' if payload['has_message'] else 'no'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
