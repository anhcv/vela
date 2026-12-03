#!/usr/bin/env python
"""Run independent identity chains with a hard per-identity timeout.

One `chain_run` child owns one identity: onboard -> Instagram -> profile -> 10
applications. A child that hangs is killed and logged as skipped so the batch
keeps moving; a child that fails is retried once, then skipped. Every outcome is
written under `.local/logs/auto/` with the incident path when one exists.
"""

import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from check_connections import CheckFailed  # noqa: E402
from sp.state import parse_identities  # noqa: E402

LOG_DIR = ROOT / ".local" / "logs" / "auto"


def _tail(text, limit=4000):
    return (text or "")[-limit:]


def identity_ready(identity_id):
    """The chain is done only when the live checkpoints and quota agree."""
    try:
        idb = sqlite3.connect(ROOT / ".local" / "vela-identities.sqlite3")
        row = idb.execute("select stage from instagram_run where identity_id=?", (identity_id,)).fetchone()
        ig_ok = bool(row and row[0] in {"waitlist_ineligible", "collabs_connected"})
        cdb = sqlite3.connect(ROOT / ".local" / "vela.sqlite3")
        sent = cdb.execute(
            "select count(*) from applications a join creators c on c.id=a.creator_id"
            " where c.identity_id=? and a.state in ('submitted','approved')", (identity_id,)
        ).fetchone()[0]
        return ig_ok and sent >= 10
    except sqlite3.Error:
        return False


def run_one(identity_id, timeout, log_dir, dry_run=False, attempts=2):
    record = None
    for attempt in range(attempts):
        record = _run_once(identity_id, timeout, dry_run)
        # A timeout is a stuck profile: skip it and keep the batch moving. A
        # plain failure is worth one retry after the queue drains.
        if record["outcome"] == "done" or record["reason"] == "timeout":
            break
        if attempt + 1 < attempts:
            time.sleep(45)
    record["attempts"] = attempt + 1
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S")
    (log_dir / f"{stamp}-{identity_id:04d}.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return record


def _run_once(identity_id, timeout, dry_run=False):
    started = time.monotonic()
    command = [
        sys.executable, str(ROOT / "scripts" / "chain_run.py"),
        "--identities", str(identity_id), "--workers", "1",
        "--commit", "--json", "--continue-on-error",
    ]
    if dry_run:
        command = [part for part in command if part != "--commit"]
    environment = {
        **os.environ,
        "PYTHONPATH": str(ROOT / "src") + ";" + str(ROOT / "scripts"),
        "PYTHONUTF8": "1",
        "VELA_SKIP_PROXY_CHECK": "1",
    }
    process = subprocess.Popen(
        command, cwd=str(ROOT), env=environment,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace",
    )
    timed_out = False
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                       capture_output=True, text=True, timeout=60)
        stdout, stderr = process.communicate()
    seconds = round(time.monotonic() - started, 1)
    payload = None
    try:
        payload = json.loads(stdout or "")
    except (TypeError, ValueError):
        payload = None
    if timed_out:
        outcome, reason = "skipped", "timeout"
    elif identity_ready(identity_id):
        outcome, reason = "done", ""
    elif process.returncode == 0:
        outcome, reason = "failed", "incomplete"
    else:
        outcome, reason = "failed", f"exit_{process.returncode}"
    return {
        "identity_id": identity_id,
        "outcome": outcome,
        "reason": reason,
        "exit": process.returncode,
        "seconds": seconds,
        "stdout_tail": _tail(stdout),
        "stderr_tail": _tail(stderr),
        "chain": payload,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", required=True, help="e.g. 51-100")
    parser.add_argument("--concurrency", type=int, default=6)
    parser.add_argument("--timeout", type=int, default=1800, help="seconds per identity")
    parser.add_argument("--log-dir", default=str(LOG_DIR))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        identities = parse_identities(args.identities)
    except CheckFailed as error:
        print(f"auto_run: {error}")
        return 1
    started = time.time()
    records = []
    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        futures = {
            pool.submit(run_one, identity_id, args.timeout, Path(args.log_dir), args.dry_run): identity_id
            for identity_id in identities
        }
        for future in as_completed(futures):
            record = future.result()
            records.append(record)
            print(f"{record['identity_id']:04d} {record['outcome']} "
                  f"{record['reason']} {record['seconds']}s", flush=True)
    summary = {
        "total": len(records),
        "done": sum(1 for row in records if row["outcome"] == "done"),
        "failed": sum(1 for row in records if row["outcome"] == "failed"),
        "skipped": sum(1 for row in records if row["outcome"] == "skipped"),
        "seconds": round(time.time() - started, 1),
        "log_dir": str(Path(args.log_dir).resolve()),
        "results": sorted(records, key=lambda row: row["identity_id"]),
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if summary["done"] == summary["total"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
