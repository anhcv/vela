"""Profile-slot queue for a proxy plan with a hard concurrent-session cap.

GPM/proxy rejects new hard sessions beyond roughly 8-11 simultaneous profiles.
This module keeps a small local ledger of started profiles, prunes stale
entries, releases one finished identity when full, and never resets a profile.
"""

from __future__ import annotations

import json
from pathlib import Path
import time

from runtime_pool import FileMutex, LOCKS_DIR

SLOTS = LOCKS_DIR.parent / "profile-slots.json"
SLOT_LOCK = LOCKS_DIR / "profile-slots.lock"
DEFAULT_MAX_ACTIVE = 8
STALE_AFTER = 2 * 3600


def _read():
    if not SLOTS.is_file():
        return {"active": {}}
    try:
        payload = json.loads(SLOTS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"active": {}}
    if not isinstance(payload, dict) or not isinstance(payload.get("active"), dict):
        return {"active": {}}
    return payload


def _write(payload):
    SLOTS.parent.mkdir(parents=True, exist_ok=True)
    temporary = SLOTS.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(SLOTS)


def prune(payload=None, now=None):
    now = time.time() if now is None else now
    payload = _read() if payload is None else payload
    active = {
        profile: started for profile, started in payload.get("active", {}).items()
        if now - float(started) <= STALE_AFTER
    }
    return {"active": active}


def note_start(profile_id):
    with FileMutex(SLOT_LOCK):
        payload = prune()
        payload["active"][str(profile_id)] = time.time()
        _write(payload)


def note_stop(profile_id):
    with FileMutex(SLOT_LOCK):
        payload = prune()
        payload["active"].pop(str(profile_id), None)
        _write(payload)


def active_count():
    return len(prune()["active"])


def ensure_capacity(max_active=DEFAULT_MAX_ACTIVE, attempts=3, wait_seconds=20):
    """Release one finished profile when the ledger is full; return slots freed."""
    freed = []
    for _ in range(attempts):
        if active_count() < max_active:
            return freed
        try:
            from contextlib import closing

            from sp.state import connect_db
            from sp_release import release_one

            with closing(connect_db()) as db:
                released = release_one(db)
        except Exception:
            released = []
        freed.extend(released)
        if not released:
            time.sleep(wait_seconds)
    return freed
