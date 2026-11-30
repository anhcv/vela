#!/usr/bin/env python
"""Run the deterministic Instagram pipeline for a range of identities.

No model is called. Each identity advances as far as the step tools allow; a
failure writes one incident file and the runner continues with the next ID.
"""

import argparse
import json

from ig.pipeline import parse_identities, run_batch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", required=True, help="e.g. 2-5 or 6,8,10")
    parser.add_argument("--max-repurchase", type=int, default=3, choices=range(0, 4))
    parser.add_argument("--retry-transient", type=int, default=1, choices=range(0, 3),
                        help="retry network timeouts before writing an incident")
    parser.add_argument("--stop-on-error", action="store_true")
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 4), metavar="1..3",
                        help="identities in parallel; token purchases stay serial")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    summary = run_batch(
        parse_identities(args.identities),
        max_repurchase=args.max_repurchase,
        stop_on_error=args.stop_on_error,
        dry_run=args.dry_run,
        quiet=args.quiet or args.json,
        retry_transient=args.retry_transient,
        workers=args.workers,
    )
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(
            f"Instagram batch: {summary['ok']}/{summary['total']} at waitlist_ineligible."
            + (f" Log: {summary['log']}" if summary["log"] else "")
        )
    return 0 if summary["ok"] == summary["total"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
