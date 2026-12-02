"""Keep Collabs sessions alive with a cheap authenticated ping.

Every authenticated GraphQL call makes the server slide the 24-hour session
cookie. A small ``UserDataQuery`` every few hours is enough for accounts that
already have a cached session; the browser is only opened when the session is
already dead. Run it from Task Scheduler every 3 hours with ``--due``.
"""

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import api, session, state  # noqa: E402
from ap.api import ApiError, AuthError, RateLimited, Transient  # noqa: E402
from ap.state import ApError  # noqa: E402
from vela import applystore  # noqa: E402


def iso_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def ping_one(row, args):
    identity_id = row["identity_id"]
    result = {"identity_id": identity_id, "handle": row["handle"], "state": "ok"}
    record = session.cached(identity_id)
    if record is None and not args.refresh_missing:
        result.update({"state": "no_session",
                       "detail": "First ap_session/ap_run will mint the session."})
        return result
    identity = state.identity(identity_id)
    try:
        if record is None:
            record = session.refresh(identity_id, identity["profile_id"],
                                     force_login=True)
        proxy, _ = session.profile_proxy(identity["profile_id"])
        client = api.CollabsClient(record["cookies"], proxy=proxy,
                                   user_agent=record.get("user_agent", ""))
        try:
            user = client.user_data()
        except AuthError:
            if not args.refresh:
                raise
            record = session.refresh(identity_id, identity["profile_id"],
                                     force_login=True)
            proxy, _ = session.profile_proxy(identity["profile_id"])
            client = api.CollabsClient(record["cookies"], proxy=proxy,
                                       user_agent=record.get("user_agent", ""))
            user = client.user_data()
            result["refreshed"] = True
        session.remember(identity_id, client)
        result.update({"submitted": user["submitted"], "limit": user["limit"]})
        return result
    except AuthError as error:
        result.update({"state": "auth_expired", "detail": str(error)[:200]})
        return result
    except (Transient, RateLimited, ApiError) as error:
        result.update({"state": "error", "detail": str(error)[:200],
                       "reason": getattr(error, "reason", "api")})
        return result
    except ApError as error:
        result.update({"state": "error", "detail": str(error)[:200], "reason": error.reason})
        return result
    except Exception as error:  # noqa: BLE001 - one account must not crash the sweep
        result.update({"state": "error", "detail": type(error).__name__,
                       "reason": "unexpected"})
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", default="", help="comma list or range")
    parser.add_argument("--all", action="store_true",
                        help="ping every synced creator, not only those due")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--interval-hours", type=float, default=6)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--refresh", action="store_true",
                        help="open the browser once when the cookie is already dead")
    parser.add_argument("--refresh-missing", action="store_true",
                        help="also mint sessions for accounts that never had one")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    interval = int(args.interval_hours * 3600)
    state.load_env()
    summary = {"checked": 0, "ok": 0, "refreshed": 0, "no_session": 0,
               "auth_expired": 0, "errors": 0, "accounts": []}
    with state.open_catalog() as db:
        if args.identities:
            selected = state.parse_identities(args.identities)
        else:
            selected = None
        if args.all:
            rows = [dict(item) for item in applystore.creators(db, only_ready=True)
                    if item["identity_id"] is not None]
            if selected:
                rows = [item for item in rows if item["identity_id"] in selected]
        else:
            rows = applystore.keepalive_due(db, interval, selected)
        if args.limit:
            rows = rows[:args.limit]
    def work(row):
        result = ping_one(row, args)
        try:
            with state.open_catalog() as db:
                applystore.save_keepalive(
                    db, result["identity_id"], result["state"] == "ok",
                    result.get("detail", ""), interval, result.get("refreshed", False))
                if result["state"] not in {"ok", "no_session"}:
                    state.write_incident(result["identity_id"], "keepalive",
                                         "auth_expired" if result["state"] == "auth_expired"
                                         else "network", result.get("detail", ""), result)
        except Exception as error:  # noqa: BLE001 - one account must not stop the sweep
            result["state"] = "error"
            result["detail"] = f"state write failed: {type(error).__name__}"
        return result
    if args.workers > 1 and len(rows) > 1:
        with ThreadPoolExecutor(max_workers=min(args.workers, 4)) as pool:
            results = list(pool.map(work, rows))
    else:
        results = [work(row) for row in rows]
    for item in results:
        summary["checked"] += 1
        key = item["state"]
        summary[key] = summary.get(key, 0) + 1
        if key not in {"ok", "no_session"}:
            summary["errors"] += 1
        summary["accounts"].append(item)
        print(f"{item['identity_id']:04d} @{item['handle']:<24} {item['state']} "
              f"{item.get('detail', '')}",
              file=sys.stderr if args.json else sys.stdout, flush=True)
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 2 if summary["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
