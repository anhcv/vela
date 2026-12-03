"""Checkpoint, incident, log and database helpers for the apply runtime."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

from . import config

for path in (config.ROOT / "src", config.ROOT / "scripts"):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

try:  # Windows consoles default to cp1252; brand names are UTF-8.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

from vela import applystore, store  # noqa: E402


class ApError(RuntimeError):
    """One deterministic failure with a short reason code."""

    def __init__(self, reason, message, step="run", brand_id=None, evidence=None):
        super().__init__(message)
        self.reason = reason
        self.step = step
        self.brand_id = brand_id
        self.evidence = evidence


class Blocked(ApError):
    pass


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


def load_env(path=None):
    """Export keys from .env without printing or overriding the environment."""
    path = Path(path or config.ROOT / ".env")
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.strip().partition("=")
        key = key.strip()
        if not separator or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key) or key in os.environ:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] in "\"'" and value[0] == value[-1]:
            value = value[1:-1]
        os.environ[key] = value


def open_catalog(init=True):
    if not config.CATALOG_DB.is_file():
        raise ApError("unexpected", "The catalog database is missing. Run vela init and import first.")
    db = store.connect(config.CATALOG_DB, init=init)
    db.row_factory = sqlite3.Row
    return db


def identity(identity_id):
    if not config.IDENTITY_DB.is_file():
        raise ApError("unexpected", "The identity database is missing.")
    with closing(sqlite3.connect(config.IDENTITY_DB)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("""
            SELECT i.id, i.alias, i.profile_id,
                   coalesce(ir.handle,'') AS handle,
                   coalesce(ir.stage,'') AS ig_stage,
                   coalesce(ir.reason,'') AS ig_reason,
                   coalesce(cr.stage,'') AS collabs_stage
            FROM identity i
            LEFT JOIN instagram_run ir ON ir.identity_id=i.id
            LEFT JOIN collabs_run cr ON cr.identity_id=i.id
            WHERE i.id=?""", (identity_id,)).fetchone()
    if row is None:
        raise ApError("unexpected", f"Identity {identity_id:04d} is missing from the local list.")
    return dict(row)


def identity_ids_only(db):
    return [row["identity_id"] for row in db.execute(
        "SELECT identity_id FROM creators WHERE identity_id IS NOT NULL ORDER BY identity_id")]


def creator_for(db, identity_id):
    row = db.execute("SELECT * FROM creators WHERE identity_id=?", (identity_id,)).fetchone()
    if row is None:
        raise ApError("unexpected", f"Identity {identity_id:04d} has no creator row. Run sync-creators.")
    item = dict(row)
    item["facts"] = applystore.creator_facts(db, item)
    return item


def incident_dir(directory=None):
    """Incidents are one file per identity, so each stage needs its own folder.

    A keepalive sweep that wrote into the apply folder would replace an apply
    incident with a network note and later clear it on success.
    """
    return Path(directory) if directory else config.INCIDENTS_DIR


def write_incident(identity_id, step, reason, message, payload=None, brand_id=None,
                   evidence=None, directory=None):
    target = incident_dir(directory)
    target.mkdir(parents=True, exist_ok=True)
    body = {
        "identity_id": identity_id,
        "brand_id": brand_id,
        "step": step,
        "reason": reason,
        "message": str(message)[:400],
        "creator": (payload or {}).get("creator"),
        "handle": (payload or {}).get("handle"),
        "stage": (payload or {}).get("stage"),
        "quota": (payload or {}).get("quota"),
        "evidence": str(evidence) if evidence else None,
        "next_action": config.NEXT_ACTION.get(reason, config.NEXT_ACTION["unexpected"]),
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    path = target / f"{identity_id:04d}.json"
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def read_incident(identity_id, directory=None):
    path = incident_dir(directory) / f"{identity_id:04d}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def clear_incident(identity_id, directory=None):
    path = incident_dir(directory) / f"{identity_id:04d}.json"
    if path.exists():
        path.unlink()


def write_log(events, started_at, label="run"):
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S", time.localtime(started_at))
    path = config.LOGS_DIR / f"{label}-{stamp}.jsonl"
    with path.open("w", encoding="utf-8") as output:
        for event in events:
            output.write(json.dumps(event, ensure_ascii=False) + "\n")
    return path


def emit(events, identity_id, step, status, detail=None, brand_id=None, quiet=False):
    event = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "identity_id": identity_id,
        "step": step,
        "status": status,
    }
    if brand_id:
        event["brand_id"] = brand_id
    if detail:
        event["detail"] = str(detail)[:400]
    if events is not None:
        events.append(event)
    if not quiet:
        suffix = f" {detail}" if detail else ""
        print(f"{identity_id:04d} {step}: {status}{suffix}", flush=True)
    return event


def save_evidence(identity_id, name, payload):
    folder = config.EVIDENCE_DIR / f"{identity_id:04d}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{time.strftime('%Y%m%dT%H%M%S')}-{name}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def brand_ref(db, value):
    """Resolve a brand ID or a unique name substring to one brand row."""
    row = db.execute("SELECT * FROM brands WHERE id=?", (value,)).fetchone()
    if row is not None:
        return dict(row)
    rows = db.execute("SELECT * FROM brands WHERE instr(lower(name), lower(?))>0"
                      " ORDER BY length(name), name LIMIT 5", (value,)).fetchall()
    if len(rows) == 1:
        return dict(rows[0])
    if not rows:
        raise ApError("unexpected", f"No brand matches {value!r}.")
    raise ApError("unexpected", f"Brand name {value!r} is ambiguous: " +
                  ", ".join(row["name"] for row in rows))


def quota_payload(db, identity_id):
    try:
        return applystore.quota(db, identity_id)
    except (ValueError, sqlite3.Error):
        return None
