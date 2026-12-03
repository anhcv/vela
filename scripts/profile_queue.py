"""Profile-slot queue for a proxy plan with a hard concurrent-session cap.

GPM/proxy rejects new hard sessions beyond roughly 8-11 simultaneous profiles.
This module keeps a small local ledger of started profiles, prunes stale
entries, releases one finished identity when full, and never resets a profile.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import time

from runtime_pool import FileMutex, LOCKS_DIR

SLOTS = LOCKS_DIR.parent / "profile-slots.json"
SLOT_LOCK = LOCKS_DIR / "profile-slots.lock"
DEFAULT_MAX_ACTIVE = 8
STALE_AFTER = 2 * 3600


def configured_max_active():
    """Local slot cap; provider plan still decides how many sessions really open.

    Set ``VELA_MAX_PROFILES=20`` only after the Evomi/GPM plan confirms 20
    concurrent browsers or hard sessions.
    """
    try:
        value = int(os.environ.get("VELA_MAX_PROFILES", str(DEFAULT_MAX_ACTIVE)))
    except (TypeError, ValueError):
        return DEFAULT_MAX_ACTIVE
    return max(1, min(value, 50))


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


def active_profiles():
    """Profile ids this runtime started and has not confirmed stopped."""
    return set(prune()["active"])


def active_count():
    return len(prune()["active"])


def ensure_capacity(max_active=None, attempts=3, wait_seconds=20):
    """Release finished profiles when the ledger is full; return slots freed.

    ``release_one`` only stops an identity that is finished end to end, so a
    full ledger usually has nothing to release while a batch is still running.
    Waiting a minute per start then just idles every worker, so stop after the
    first fruitless pass instead of sleeping through all three.
    """
    max_active = configured_max_active() if max_active is None else max_active
    freed = []
    for attempt in range(attempts):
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
            # Nothing is finished yet: a second full pass cannot free a slot.
            break
        time.sleep(min(wait_seconds, 5))
    return freed
