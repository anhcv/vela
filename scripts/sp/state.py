"""Checkpoint, incident and log helpers for the Shopify/Collabs runtime."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import time

from check_connections import CheckFailed

from .config import EVIDENCE_DIR, IDENTITY_DB, INCIDENTS_DIR, LOGS_DIR, NEXT_ACTION


class Blocked(CheckFailed):
    """Stop one identity with a short, non-secret reason code."""

    def __init__(self, reason, message, step="run"):
        super().__init__(message)
        self.reason = reason
        self.step = step


def connect_db():
    if not IDENTITY_DB.is_file():
        raise CheckFailed("The identity database is missing. Run prepare_shopify_pilot.py first.")
    db = sqlite3.connect(IDENTITY_DB)
    db.row_factory = sqlite3.Row
    return db


def table_exists(db, name):
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone() is not None


def parse_identities(text):
    values = []
    for chunk in str(text).split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            start, _, end = chunk.partition("-")
            values.extend(range(int(start), int(end) + 1))
        else:
            values.append(int(chunk))
    return sorted(set(values))


def status(db, identity_id):
    identity = db.execute(
        "SELECT id, profile_id, state FROM identity WHERE id = ?", (identity_id,)
    ).fetchone()
    if identity is None:
        raise CheckFailed(f"Identity {identity_id:04d} is missing from the local list.")
    run = None
    if table_exists(db, "signup_run"):
        run = db.execute("SELECT * FROM signup_run WHERE identity_id = ?", (identity_id,)).fetchone()
    collabs = None
    if table_exists(db, "collabs_run"):
        collabs = db.execute("SELECT * FROM collabs_run WHERE identity_id = ?", (identity_id,)).fetchone()
    return {
        "identity_id": identity_id,
        "profile_id": identity["profile_id"],
        "profile_ready": bool(identity["profile_id"]),
        "shopify": run["stage"] if run else "ready_to_fill",
        "collabs": collabs["stage"] if collabs else "not_started",
        "has_message": bool(run and run["message_id"]),
        "updated_at": run["updated_at"] if run else None,
    }


def list_identities(db, selected=None):
    if selected:
        return list(selected)
    if not table_exists(db, "identity"):
        return []
    return [row[0] for row in db.execute("SELECT id FROM identity ORDER BY id")]


def latest_evidence(identity_id):
    folder = EVIDENCE_DIR / f"{identity_id:04d}"
    if not folder.is_dir():
        return None
    files = sorted(folder.glob("*.png"), key=lambda path: path.stat().st_mtime)
    return files[-1] if files else None


def write_incident(identity_id, step, reason, message, payload=None):
    INCIDENTS_DIR.mkdir(parents=True, exist_ok=True)
    evidence = latest_evidence(identity_id)
    body = {
        "identity_id": identity_id,
        "step": step,
        "reason": reason,
        "message": str(message)[:300],
        "shopify": (payload or {}).get("shopify"),
        "collabs": (payload or {}).get("collabs"),
        "evidence": str(evidence) if evidence else None,
        "next_action": NEXT_ACTION.get(reason, NEXT_ACTION["unexpected"]),
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    path = INCIDENTS_DIR / f"{identity_id:04d}.json"
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def read_incident(identity_id):
    path = INCIDENTS_DIR / f"{identity_id:04d}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def clear_incident(identity_id):
    path = INCIDENTS_DIR / f"{identity_id:04d}.json"
    if path.exists():
        path.unlink()


def write_log(events, started_at):
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S", time.localtime(started_at))
    path = LOGS_DIR / f"run-{stamp}.jsonl"
    with path.open("w", encoding="utf-8") as output:
        for event in events:
            output.write(json.dumps(event, ensure_ascii=False) + "\n")
    return path
