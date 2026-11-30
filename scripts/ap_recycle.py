"""Release old brand slots for a later round.

Approved brands are never recycled. A declined application is retried after a
cooldown; a still-pending one only when ``--pending-after-days`` is set. The old
answer cache and survey are cleared so the next account writes a fresh
application against the current form.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import state  # noqa: E402
from vela import applystore  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--declined-after-days", type=int, default=30)
    parser.add_argument("--pending-after-days", type=int, default=60,
                        help="0 keeps pending applications untouched")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    with state.open_catalog() as db:
        result = applystore.recycle_brands(
            db, declined_days=args.declined_after_days,
            pending_days=args.pending_after_days, limit=args.limit,
            dry_run=args.dry_run)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"{'would recycle' if args.dry_run else 'recycled'} "
              f"{result['recycled']} brand(s)")
        for item in result["brands"][:20]:
            print(f"  {item['name'][:50]:<50} {item['reason']} "
                  f"(was {item['previous_creator']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
