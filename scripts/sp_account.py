#!/usr/bin/env python
"""Inspect, reconcile or retry the Shopify account form for one identity."""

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
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--inspect", action="store_true")
    group.add_argument("--create", action="store_true")
    group.add_argument("--reconcile", action="store_true")
    group.add_argument("--retry", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    action = (
        "retry" if args.retry else "reconcile" if args.reconcile
        else "create" if args.create else "inspect"
    )
    try:
        with closing(connect_db()) as db:
            if action == "inspect":
                payload = inspect_identity(db, args.identity)
                output = ""
            else:
                output = (
                    steps.retry_account(db, args.identity) if action == "retry"
                    else steps.create_account(db, args.identity) if action == "create"
                    else steps.reconcile_account(db, args.identity)
                )
                payload = status(db, args.identity)
    except CheckFailed as error:
        print(f"sp_account: {error}")
        return 1
    if args.json:
        print(json.dumps({"identity_id": args.identity, "action": action, "output": output, "status": payload}, ensure_ascii=False, indent=2))
    else:
        if output:
            print(output)
        print(f"{args.identity:04d}: shopify={payload['shopify']}")
        for tab in payload.get("tabs", []):
            print(f"    tab {tab['tab']}: {tab['screen']} {tab['host']}{tab['path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
