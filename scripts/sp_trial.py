#!/usr/bin/env python
"""Prefill the public signup form or start the Shopify trial for one identity."""

import argparse
from contextlib import closing
import json

from check_connections import CheckFailed
from sp import steps
from sp.state import connect_db, status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prefill", action="store_true")
    group.add_argument("--start", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        with closing(connect_db()) as db:
            output = (
                steps.prefill_identity(db, args.identity) if args.prefill
                else steps.start_trial(db, args.identity)
            )
            payload = status(db, args.identity)
    except CheckFailed as error:
        print(f"sp_trial: {error}")
        return 1
    if args.json:
        print(json.dumps({"identity_id": args.identity, "output": output, "status": payload}, ensure_ascii=False, indent=2))
    else:
        if output:
            print(output)
        print(f"{args.identity:04d}: shopify={payload['shopify']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
