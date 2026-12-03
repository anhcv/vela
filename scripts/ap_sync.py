"""Sync partnership status and affiliate links from Collabs into the catalog.

Reads the creator's partnership list, maps each partnership to a catalog brand by
Shopify store ID or exact name, then records submitted/approved/declined states.
Approved partnerships get the affiliate link and code when the offer exposes it.

One identity can block the whole run: minting a session opens a browser and waits
for a login that may never come. So each identity runs under its own timeout, the
run stops starting new work when its time budget is spent, and `--due-hours`
keeps a pass short by syncing only the accounts whose catalog rows are stale. A
run that stops early therefore loses nothing: the next one resumes where it
stopped.
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import runner, state  # noqa: E402
from ap.api import ApiError  # noqa: E402
from ap.state import ApError  # noqa: E402
from vela import applystore  # noqa: E402


def sync_one(db, identity_id):
    identity = state.identity(identity_id)
    creator = state.creator_for(db, identity_id)
    client = runner.client_for(identity)
    return runner.sync_account(db, client, identity, creator, commit=True)


def _parse_stamp(value):
    try:
        return datetime.strptime(str(value)[:19], "%Y-%m-%dT%H:%M:%S").replace(
            tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def due_identities(db, hours):
    """Identities whose catalog rows are older than the window, stalest first."""
    rows = db.execute(
        "SELECT c.identity_id AS identity_id, max(p.synced_at) AS last_sync"
        " FROM creators c LEFT JOIN partnerships p ON p.creator_id = c.id"
        " GROUP BY c.identity_id").fetchall()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    due, fresh, unknown = [], [], []
    for row in rows:
        identity_id = int(row["identity_id"])
        stamp = _parse_stamp(row["last_sync"])
        if stamp is None:
            unknown.append(identity_id)
        elif stamp < cutoff:
            due.append((stamp, identity_id))
        else:
            fresh.append(identity_id)
    due.sort()
    return [identity_id for _stamp, identity_id in due] + sorted(unknown), sorted(fresh)


QUARANTINE_PATH = Path(__file__).resolve().parents[1] / ".local" / "state" / "sync-quarantine.json"
QUARANTINE_AFTER = 3
QUARANTINE_HOURS = 24


def load_quarantine() -> dict:
    if QUARANTINE_PATH.is_file():
        try:
            return json.loads(QUARANTINE_PATH.read_text(encoding="utf-8"))
        except ValueError:
            return {}
    return {}


def save_quarantine(data: dict) -> None:
    QUARANTINE_PATH.parent.mkdir(parents=True, exist_ok=True)
    QUARANTINE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                               encoding="utf-8")


def quarantined(identity_id, data) -> bool:
    entry = data.get(str(identity_id)) or {}
    if int(entry.get("failures") or 0) < QUARANTINE_AFTER:
        return False
    stamp = _parse_stamp(entry.get("last"))
    if stamp is None:
        return False
    return (datetime.now(timezone.utc) - stamp) < timedelta(hours=QUARANTINE_HOURS)


def sync_direct(identity_id):
    """Sync one identity in this process (the --single worker)."""
    with state.open_catalog() as db:
        return sync_one(db, identity_id)


def sync_with_timeout(identity_id, timeout_seconds):
    """Run one identity as a child process so the timeout can actually kill it.

    A thread cannot be killed: a browser login that never completes keeps the
    worker alive and the pool waits for it, so the sweep drifts to minutes per
    stuck account. A child process can be terminated.
    """
    command = [sys.executable, str(Path(__file__).resolve()), "--identity",
               str(identity_id), "--single"]
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                timeout=timeout_seconds, cwd=str(Path(__file__).resolve().parents[1]))
    except subprocess.TimeoutExpired:
        return None, "timeout"
    if result.returncode == 0:
        try:
            payload = json.loads(result.stdout or "{}")
        except ValueError:
            return None, "invalid_output"
        account = (payload.get("accounts") or {}).get(str(identity_id))
        if account is None:
            return None, "invalid_output"
        return account, ""
    reason = "unexpected"
    for line in reversed((result.stderr or "").splitlines()):
        if line.startswith("ads_sync_reason:"):
            reason = line.split(":", 1)[1].strip()
            break
    return None, reason


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", default="", help="comma list or range, e.g. 2-5,11")
    parser.add_argument("--identity", type=int, action="append", default=[])
    parser.add_argument("--all", action="store_true",
                        help="every synced creator, ignoring --due-hours")
    parser.add_argument("--due-hours", type=float, default=3.0,
                        help="only sync accounts whose catalog rows are older than this")
    parser.add_argument("--budget-seconds", type=float, default=900.0,
                        help="stop starting new identities after this long")
    parser.add_argument("--timeout-seconds", type=float, default=120.0,
                        help="give up on one identity after this long")
    parser.add_argument("--batch", type=int, default=0,
                        help="sync only the N stalest due identities, skipping quarantined ones")
    parser.add_argument("--single", action="store_true",
                        help="sync one identity in this process (used by the sweep)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    state.load_env()
    if args.single:
        identity_id = (args.identity or [None])[0]
        if identity_id is None:
            print("ads_sync_reason: missing_identity", file=sys.stderr)
            return 1
        try:
            account = sync_direct(identity_id)
        except (ApError, ApiError) as error:
            print("ads_sync_reason: " + str(getattr(error, "reason", "unexpected")),
                  file=sys.stderr)
            return 2
        print(json.dumps({"accounts": {str(identity_id): account}}, ensure_ascii=False))
        return 0
    summary = {"accounts": {}, "blocked": [], "timed_out": [], "not_attempted": [],
               "fresh": 0, "seconds": 0.0}
    started = time.monotonic()
    try:
        with state.open_catalog() as db:
            if args.identity:
                identities = sorted(set(args.identity))
            elif args.identities:
                identities = state.parse_identities(args.identities)
            else:
                identities = state.identity_ids_only(db)
                if not args.all:
                    due, fresh = due_identities(db, args.due_hours)
                    identities = [item for item in identities if item in set(due)]
                    summary["fresh"] = len(fresh)
        quarantine = load_quarantine()
        if args.batch:
            allowed = [item for item in identities if not quarantined(item, quarantine)]
            summary["quarantined"] = len(identities) - len(allowed)
            identities = allowed[:args.batch]
        for identity_id in identities:
            if time.monotonic() - started > args.budget_seconds:
                summary["not_attempted"] = [
                    item for item in identities[identities.index(identity_id):]]
                break
            account, reason = sync_with_timeout(identity_id, args.timeout_seconds)
            if reason:
                record = quarantine.get(str(identity_id)) or {}
                quarantine[str(identity_id)] = {
                    "failures": int(record.get("failures") or 0) + 1,
                    "last": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "reason": reason}
                summary["accounts"][str(identity_id)] = {"error": reason, "reason": reason}
                summary["blocked"].append(identity_id)
                if reason == "timeout":
                    summary["timed_out"].append(identity_id)
                try:
                    with state.open_catalog() as db:
                        creator = state.creator_for(db, identity_id)
                        payload = {"creator": creator["id"], "handle": creator["handle"],
                                   "quota": applystore.quota(db, identity_id)}
                except Exception:
                    payload = {}
                state.write_incident(identity_id, "sync", reason,
                                     RuntimeError(reason), payload)
                continue
            summary["accounts"][str(identity_id)] = account
            quarantine.pop(str(identity_id), None)
            state.clear_incident(identity_id)
    except ApError as error:
        summary["error"] = str(error)
        if args.json:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            print(str(error), file=sys.stderr)
        return 1
    save_quarantine(quarantine)
    summary["seconds"] = round(time.monotonic() - started, 1)
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        for identity_id, account in summary["accounts"].items():
            if "error" in account:
                print(f"{int(identity_id):04d} error {account['reason']}: {account['error']}")
                continue
            quota = account["quota"]
            print(f"{int(identity_id):04d} partnerships={account['partnerships']} "
                  f"matched={account['matched']} approved={account['approved']} "
                  f"inactive={account.get('inactive', 0)} links={account['links']} "
                  f"quota={quota['remaining']}/{quota['limit']}")
    print(f"ads_sync: {len(summary['accounts']) - len(summary['blocked'])} synced, "
          f"{len(summary['blocked'])} blocked, {len(summary['not_attempted'])} not"
          f" attempted, {summary['fresh']} fresh in {summary['seconds']}s",
          file=sys.stderr)
    return 2 if summary["blocked"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
