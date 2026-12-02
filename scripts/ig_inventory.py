#!/usr/bin/env python
"""Read-only inventory of purchased Instagram tokens and where they stand.

Token values never leave ``.local/instagram-tokens.json``; this tool prints only
identity, handle, purchase time, checkpoint stage and whether the token is
already connected to a Collab account. Use it before buying another token or
reassigning one.
"""

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ig.config import IDENTITY_DB  # noqa: E402
from ig.state import load_store  # noqa: E402


def rows():
    store = load_store()
    accounts = store.get("accounts") or {}
    retired = store.get("retired") or []
    db = sqlite3.connect(IDENTITY_DB)
    db.row_factory = sqlite3.Row
    output = []
    for key, account in sorted(accounts.items(), key=lambda item: int(item[0])):
        identity = int(key)
        run = db.execute(
            "SELECT stage, handle, reason, purchase_attempts FROM instagram_run"
            " WHERE identity_id=?", (identity,)).fetchone()
        collabs = db.execute(
            "SELECT stage FROM collabs_run WHERE identity_id=?", (identity,)).fetchone()
        purchased = account.get("purchased_at") or ""
        age_days = None
        try:
            age_days = round((time.time() - time.mktime(
                time.strptime(purchased[:19], "%Y-%m-%dT%H:%M:%S"))) / 86400, 1)
        except (TypeError, ValueError, OverflowError):
            pass
        output.append({
            "identity_id": identity,
            "handle": account.get("handle") or "",
            "purchased_at": purchased,
            "age_days": age_days,
            "trans_id": account.get("trans_id") or "",
            "ig_stage": run["stage"] if run else "",
            "ig_reason": run["reason"] if run else "",
            "purchase_attempts": run["purchase_attempts"] if run else 0,
            "collabs_stage": collabs["stage"] if collabs else "",
            "connected": bool(run and run["stage"] in {"waitlist_ineligible", "collabs_connected", "guidelines_done"}),
        })
    db.close()
    return output, retired


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    accounts, retired = rows()
    connected = [item for item in accounts if item["connected"]]
    unassigned = [item for item in accounts if not item["connected"]]
    payload = {
        "connected": len(connected),
        "unassigned": len(unassigned),
        "retired": len(retired),
        "accounts": accounts,
        "retired_items": [
            {key: item.get(key) for key in ("identity_id", "handle", "reason", "trans_id")}
            for item in retired
        ],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=1))
        return 0
    print(f"connected={len(connected)} unassigned={len(unassigned)} retired={len(retired)}")
    for item in accounts:
        print(f"{item['identity_id']:04d} @{item['handle']:<24} "
              f"ig={item['ig_stage'] or '-':<20} collabs={item['collabs_stage'] or '-':<14} "
              f"age={item['age_days']}d attempts={item['purchase_attempts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
