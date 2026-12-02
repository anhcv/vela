#!/usr/bin/env python
"""Back up, verify, restore and prune the Ads database.

create   VACUUM INTO a timestamped copy plus the guard state (never .env)
verify   integrity_check, schema version and key row counts
restore  copy a backup to a target; the live path requires --allow-live
prune    keep the newest N backups

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 done, 1 invalid input or failed verification, 2 needs a person.
"""

import argparse
import json
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import guard, report, store  # noqa: E402

TOOL = "vela_backup"
BACKUP_DIR = ROOT / ".local" / "backups"
LIVE = store.DEFAULT_PATH


def _stamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _db_counts(path):
    db = sqlite3.connect("file:" + Path(path).as_posix() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        counts = {}
        for table in ("offers", "offer_versions", "campaign_bindings",
                      "deployment_intents", "ads_cost_daily", "offer_performance"):
            try:
                counts[table] = db.execute("SELECT count(*) FROM " + table).fetchone()[0]
            except sqlite3.Error:
                counts[table] = None
        return {"schema_version": version, "integrity": integrity, "counts": counts}
    finally:
        db.close()


def create(out=None):
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    target = Path(out) if out else BACKUP_DIR / ("vela-ads-" + _stamp() + ".sqlite3")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise ValueError("backup target already exists: " + str(target))
    source = store.connect(LIVE, init=False)
    try:
        source.execute("VACUUM INTO '" + target.as_posix().replace("'", "''") + "'")
    finally:
        source.close()
    state = guard.STATE_PATH
    guard_copy = ""
    if state.is_file():
        guard_copy = str(target.with_suffix(".guard.json"))
        shutil.copy2(state, guard_copy)
    return {"backup": str(target), "guard_state": guard_copy,
            "bytes": target.stat().st_size, **_db_counts(target)}


def verify(path):
    target = Path(path)
    if not target.is_file():
        raise ValueError("backup is missing: " + str(target))
    return {"backup": str(target), "bytes": target.stat().st_size,
            **_db_counts(target)}


def restore(path, target, allow_live=False):
    source = Path(path)
    destination = Path(target)
    if not source.is_file():
        raise ValueError("backup is missing: " + str(source))
    if destination.resolve() == LIVE.resolve() and not allow_live:
        raise ValueError("refusing to overwrite the live database without --allow-live")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    result = verify(destination)
    result["restored_to"] = str(destination)
    result["live"] = destination.resolve() == LIVE.resolve()
    return result


def prune(keep=10):
    if not BACKUP_DIR.is_dir():
        return {"removed": [], "kept": []}
    files = sorted(BACKUP_DIR.glob("vela-ads-*.sqlite3"),
                   key=lambda item: item.stat().st_mtime, reverse=True)
    removed = []
    for item in files[max(1, int(keep)):]:
        item.unlink()
        removed.append(str(item))
    return {"removed": removed, "kept": [str(item) for item in files[:max(1, int(keep))]]}


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["create", "verify", "restore", "prune"])
    parser.add_argument("--out", help="backup path for create")
    parser.add_argument("--backup", help="backup path for verify/restore")
    parser.add_argument("--target", help="restore target (default: .local/restore-test.sqlite3)")
    parser.add_argument("--allow-live", action="store_true")
    parser.add_argument("--keep", type=int, default=10)
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()
    if args.command in ("verify", "restore") and not args.backup:
        parser.error(args.command + " needs --backup")

    started = report.timestamp()
    code = 1
    try:
        if args.command == "create":
            result = create(args.out)
        elif args.command == "verify":
            result = verify(args.backup)
        elif args.command == "restore":
            target = args.target or str(ROOT / ".local" / "restore-test.sqlite3")
            result = restore(args.backup, target, allow_live=args.allow_live)
        else:
            result = prune(args.keep)
        ok = result.get("integrity") in (None, "ok")
        payload = report.envelope(TOOL, ok=1 if ok else 0, total=1,
                                  scope={"command": args.command}, results=[result])
        code = 0 if ok else 1
        print("vela_backup " + args.command + ": " + json.dumps(result)[:300],
              file=sys.stderr)
    except Exception as exc:  # noqa: BLE001
        path = report.write_incident(
            TOOL, args.command, {"reason": "config", "message": type(exc).__name__},
            step=args.command, next_action="fix the backup path and retry")
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": "config", "message": type(exc).__name__,
                      "next_action": "fix the backup path and retry",
                      "evidence_ref": path, "attempts": 1})
        code = 1

    payload["run"] = report.record_run(
        TOOL, args.command, code,
        {"ok": payload.get("ok"),
         "incident": (payload.get("incident") or {}).get("reason")}, started)
    if payload["run"] is None:
        print("warning: run row was not recorded", file=sys.stderr)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
