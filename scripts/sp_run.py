#!/usr/bin/env python
"""Run the deterministic Shopify/Collabs pipeline for a range of identities.

No model is called. Each identity advances as far as the step tools allow; a
failure writes one incident file and the runner continues with the next ID.
"""

import argparse
import json

from check_connections import CheckFailed
from sp.pipeline import run_batch
from sp.state import parse_identities


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", required=True, help="e.g. 6-10 or 6,8,10")
    parser.add_argument("--seconds", type=int, default=120, choices=range(1, 601), metavar="1..600")
    parser.add_argument("--retry-transient", type=int, default=1, choices=range(0, 3))
    parser.add_argument("--stop-on-error", action="store_true")
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 4), metavar="1..3",
                        help="identities in parallel; each worker owns one profile and one DB connection")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    try:
        summary = run_batch(
            parse_identities(args.identities),
            seconds=args.seconds,
            stop_on_error=args.stop_on_error,
            dry_run=args.dry_run,
            quiet=args.quiet or args.json,
            retry_transient=args.retry_transient,
            workers=args.workers,
        )
    except CheckFailed as error:
        print(f"sp_run: {error}")
        return 1
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"Shopify/Collabs batch: {summary['ok']}/{summary['total']} at waiting_social.")
        if summary["email_pending"]:
            print(f"Email still pending: {', '.join(f'{value:04d}' for value in summary['email_pending'])}")
        if summary["log"]:
            print(f"Log: {summary['log']}")
    return 0 if summary["ok"] == summary["total"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
