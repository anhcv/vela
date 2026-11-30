#!/usr/bin/env python
"""Compatibility CLI for the Instagram tools.

The implementation lives in scripts/ig/; each step also has its own entry
point (ig_buy.py, ig_import.py, ig_connect.py) and the runner is ig_run.py.
This file keeps the older `instagram_connect.py <command>` interface working.
"""

import argparse
from contextlib import closing
import logging

from check_connections import CheckFailed, load_config
from ig.buy import buy_identity
from ig.connect import category_choices, connect_identity
from ig.config import (  # noqa: F401 - re-exported for older callers
    COOKIE_LIFETIME, EVIDENCE_ROOT, IDENTITY_DB, INSTAGRAM, STAGES, TOKEN_STORE,
)
from ig.import_cookies import import_identity
from ig.pipeline import parse_identities, record_step_failure, run_identity
from ig.report import print_status
from ig.state import (  # noqa: F401 - re-exported for older callers
    Blocked, connect_db, ensure_run, load_store, stage_rank, update_run,
)
from ig.token import parse_token


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("buy", "import", "connect", "run", "status"):
        command = actions.add_parser(name)
        command.add_argument("--identity", type=int, required=True)
        if name == "run":
            command.add_argument("--max-repurchase", type=int, default=2, choices=range(0, 3))
    batch = actions.add_parser("batch")
    batch.add_argument("--identities", default="2-5")
    batch.add_argument("--max-repurchase", type=int, default=2, choices=range(0, 3))
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)

    try:
        if args.action == "batch":
            results = {}
            for identity_id in parse_identities(args.identities):
                try:
                    results[identity_id] = run_identity(identity_id, args.max_repurchase)
                except CheckFailed as error:
                    results[identity_id] = f"stopped: {error}"
                    print(f"Identity {identity_id:04d}: {error}", flush=True)
            print("\nBatch summary:", flush=True)
            for identity_id, result in results.items():
                print(f"  {identity_id:04d}: {result}", flush=True)
            return 0 if all(value == "waitlist_ineligible" for value in results.values()) else 1

        with closing(connect_db()) as db:
            ensure_run(db, args.identity)
            if args.action == "status":
                print_status(db, args.identity)
                return 0
            if args.action == "run":
                run_identity(args.identity, args.max_repurchase)
                print_status(db, args.identity)
                return 0
            account = load_store()["accounts"].get(str(args.identity))
            if args.action == "buy":
                buy_identity(db, args.identity, load_config(), args.max_repurchase if hasattr(args, "max_repurchase") else 2)
                print_status(db, args.identity)
                return 0
            if not isinstance(account, dict) or not account.get("token"):
                raise CheckFailed("Buy a token for this identity first.")
            if args.action == "import":
                try:
                    import_identity(db, args.identity, account)
                except Blocked as error:
                    record_step_failure(db, args.identity, "import", error)
                    raise
                print_status(db, args.identity)
                return 0
            if args.action == "connect":
                try:
                    connect_identity(db, args.identity, account)
                except Blocked as error:
                    record_step_failure(db, args.identity, "connect", error)
                    raise
                print_status(db, args.identity)
                return 0
    except CheckFailed as error:
        print(f"Instagram: {error}")
    except (Exception, KeyboardInterrupt) as error:
        print(f"Instagram paused ({type(error).__name__}). Review the browser and status before retrying.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
