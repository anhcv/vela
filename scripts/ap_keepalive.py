"""Keep Collabs sessions alive with a cheap authenticated ping.

Every authenticated GraphQL call makes the server slide the 24-hour session
cookie. A small ``UserDataQuery`` every few hours is enough for accounts that
already have a cached session; the browser is only opened when the session is
already dead. Run it from Task Scheduler every 3 hours with ``--due``.
"""

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import api, config, outcome, session, state  # noqa: E402
from ap.api import ApiError, AuthError, Denied, RateLimited, Transient  # noqa: E402
from ap.state import ApError  # noqa: E402
from vela import applystore  # noqa: E402


def iso_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class RefreshBudget:
    """Cap browser logins per sweep.

    A global revoke makes every cached cookie dead at once. Without a cap the
    sweep answers it by opening one GPM profile per account, which is the exact
    proxy bill the audit exists to avoid.
    """

    def __init__(self, maximum):
        self.maximum = int(maximum or 0)
        self.used = 0
        self.lock = threading.Lock()

    def take(self):
        with self.lock:
            if self.maximum and self.used >= self.maximum:
                return False
            self.used += 1
            return True


def _user_data(client, attempts=3):
    """One authenticated ping, retried on transport noise only.

    A residential proxy fails a few percent of first requests (measured 8-13%).
    Retrying keeps that noise out of the alert without ever retrying a real
    auth failure, which is the signal we actually care about.
    """
    last = None
    for attempt in range(max(1, attempts)):
        try:
            return client.user_data()
        except AuthError:
            raise
        except (Transient, RateLimited) as error:
            last = error
            if attempt + 1 < attempts:
                time.sleep(0.8 * (attempt + 1))
    raise last


def ping_one(row, args, budget=None):
    identity_id = row["identity_id"]
    if getattr(args, "audit", False):
        result = session.probe(identity_id, row.get("profile_id", ""))
        result["handle"] = row["handle"]
        return result
    result = {"identity_id": identity_id, "handle": row["handle"], "state": outcome.ALIVE}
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
            user = _user_data(client)
        except AuthError:
            if not args.refresh:
                raise
            if budget is not None and not budget.take():
                result.update({"state": "deferred",
                               "detail": "Refresh budget spent; rerun with a higher --max-refresh."})
                return result
            record = session.refresh(identity_id, identity["profile_id"],
                                     force_login=True)
            proxy, _ = session.profile_proxy(identity["profile_id"])
            client = api.CollabsClient(record["cookies"], proxy=proxy,
                                       user_agent=record.get("user_agent", ""))
            user = _user_data(client)
            result["refreshed"] = True
        session.remember(identity_id, client)
        result.update({"submitted": user["submitted"], "limit": user["limit"]})
        return result
    except AuthError as error:
        result.update({"state": outcome.DEAD, "detail": str(error)[:200]})
        return result
    except Denied as error:
        result.update({"state": outcome.DENIED, "detail": str(error)[:200]})
        return result
    except (Transient, RateLimited, ApiError) as error:
        result.update({"state": outcome.UNKNOWN, "detail": str(error)[:200],
                       "reason": getattr(error, "reason", "api")})
        return result
    except ApError as error:
        result.update({"state": outcome.UNKNOWN, "detail": str(error)[:200],
                       "reason": error.reason})
        return result
    except Exception as error:  # noqa: BLE001 - one account must not crash the sweep
        result.update({"state": outcome.UNKNOWN, "detail": type(error).__name__,
                       "reason": "unexpected"})
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", default="", help="comma list or range")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--due", action="store_true",
                       help="ping accounts whose next_due_at has passed (the default)")
    scope.add_argument("--all", action="store_true",
                       help="ping every synced creator, not only those due")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--interval-hours", type=float, default=6)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--refresh", action="store_true",
                        help="open the browser once when the cookie is already dead")
    parser.add_argument("--refresh-missing", action="store_true",
                        help="also mint sessions for accounts that never had one")
    parser.add_argument("--max-refresh", type=int, default=5,
                        help="browser logins allowed in one sweep (0 = unlimited)")
    parser.add_argument("--audit", action="store_true",
                        help="probe every account over HTTP only; never opens a browser")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    interval = int(args.interval_hours * 3600)
    state.load_env()
    if args.audit:
        # An audit must describe the whole fleet, not only accounts that are due.
        args.all = True
        args.refresh = False
        args.refresh_missing = False
    budget = RefreshBudget(args.max_refresh)
    summary = {"checked": 0, "verified": 0, "held": 0, "states": {},
               "dead": 0, "denied": 0, "no_session": 0, "unknown": 0,
               "deferred": 0, "refresh_attempted": 0, "refreshed": 0, "accounts": []}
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
        result = ping_one(row, args, budget)
        try:
            with state.open_catalog() as db:
                applystore.save_keepalive(
                    db, result["identity_id"], outcome.verified(result["state"]),
                    result.get("detail", ""), interval, result.get("refreshed", False),
                    advance_due=not args.audit)
                if outcome.fatal(result["state"]):
                    state.write_incident(
                        result["identity_id"], "keepalive", outcome.reason(result["state"]),
                        result.get("detail", ""), result,
                        directory=config.KEEPALIVE_INCIDENTS_DIR)
                elif outcome.verified(result["state"]):
                    state.clear_incident(result["identity_id"],
                                         directory=config.KEEPALIVE_INCIDENTS_DIR)
        except Exception as error:  # noqa: BLE001 - one account must not stop the sweep
            result["state"] = outcome.UNKNOWN
            result["detail"] = f"state write failed: {type(error).__name__}"
        return result
    if args.workers > 1 and len(rows) > 1:
        with ThreadPoolExecutor(max_workers=min(args.workers, 4)) as pool:
            results = list(pool.map(work, rows))
    else:
        results = [work(row) for row in rows]
    for item in results:
        summary["checked"] += 1
        key = outcome.normalise(item["state"])
        summary["states"][key] = summary["states"].get(key, 0) + 1
        summary["accounts"].append(item)
        print(f"{item['identity_id']:04d} @{item['handle']:<24} {item['state']} "
              f"{item.get('detail', '')}",
              file=sys.stderr if args.json else sys.stdout, flush=True)
    states = [item["state"] for item in summary["accounts"]]
    summary["verified"] = sum(1 for state in states if outcome.verified(state))
    summary["held"] = summary["checked"] - summary["verified"]
    summary["dead"] = sum(1 for state in states if outcome.normalise(state) == outcome.DEAD)
    summary["denied"] = sum(1 for state in states if outcome.normalise(state) == outcome.DENIED)
    summary["no_session"] = sum(
        1 for state in states if outcome.normalise(state) == outcome.NO_SESSION)
    summary["unknown"] = sum(1 for state in states if outcome.normalise(state) == outcome.UNKNOWN)
    summary["deferred"] = sum(1 for state in states if outcome.normalise(state) == "deferred")
    summary["refresh_attempted"] = budget.used
    summary["refreshed"] = sum(1 for item in summary["accounts"] if item.get("refreshed"))
    summary["dead_identities"] = [item["identity_id"] for item in summary["accounts"]
                                  if outcome.normalise(item["state"]) == outcome.DEAD]
    summary["held_identities"] = [item["identity_id"] for item in summary["accounts"]
                                  if not outcome.verified(item["state"])]
    code = outcome.fleet_exit(states)
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
