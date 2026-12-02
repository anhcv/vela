"""Profile leases, a focus mutex and lock-safe SQLite connections.

Two workers must never open the same GPM profile, and they must never fight for
the desktop at the same time. SQLite is shared by every worker, so every
connection uses WAL and a five-second busy timeout, and write helpers retry a
locked database instead of failing the identity.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import random
import re
import sqlite3
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
LOCKS_DIR = ROOT / ".local" / "locks"
IDENTITY_DB = ROOT / ".local" / "vela-identities.sqlite3"
TOKEN_LOCK = LOCKS_DIR / "token.lock"
FOCUS_LOCK = LOCKS_DIR / "focus.lock"
PROFILE_START_LOCK = LOCKS_DIR / "profile-start.lock"
DEFAULT_STALE_AFTER = 6 * 3600

_focus_lock = threading.Lock()
_focus_waits = 0
_focus_last_wait = 0.0


class LockBusy(RuntimeError):
    """The requested lease or mutex stayed held by another process."""


def _safe_name(value):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(value))[:120]


class FileMutex:
    """A cross-process exclusive lock backed by one file."""

    def __init__(self, path, stale_after=DEFAULT_STALE_AFTER, poll=0.5):
        self.path = Path(path)
        self.stale_after = float(stale_after)
        self.poll = float(poll)
        self._held = False

    def _stale(self):
        # Age wins over PID liveness: a process can be alive but wedged inside a
        # start call, and its lock would otherwise block every later identity.
        try:
            if time.time() - self.path.stat().st_mtime > self.stale_after:
                return True
        except OSError:
            return False
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            payload = {}
        pid = payload.get("pid") if isinstance(payload, dict) else None
        if isinstance(pid, int) and pid > 0:
            # Never call os.kill on Windows: signal 0 terminates the process.
            if os.name == "nt":
                import ctypes

                handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
                if not handle:
                    return True
                ctypes.windll.kernel32.CloseHandle(handle)
                return False
            try:
                os.kill(pid, 0)
                return False
            except PermissionError:
                return False
            except OSError:
                # The process that wrote the lease is gone (e.g. a killed run).
                return True
        try:
            return time.time() - self.path.stat().st_mtime > self.stale_after
        except OSError:
            return False

    def acquire(self, timeout=0.0, on_wait=None):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + max(0.0, float(timeout))
        while True:
            try:
                handle = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._stale():
                    try:
                        self.path.unlink()
                    except OSError:
                        pass
                    continue
                if on_wait is not None:
                    on_wait()
                if time.monotonic() >= deadline:
                    raise LockBusy(f"The lock {self.path.name} is held by another process.")
                time.sleep(self.poll)
                continue
            with os.fdopen(handle, "w", encoding="utf-8") as output:
                output.write(json.dumps({"pid": os.getpid(), "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}))
            self._held = True
            return self

    def release(self):
        if not self._held:
            return
        try:
            self.path.unlink()
        except OSError:
            pass
        self._held = False

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *args):
        self.release()
        return False


class ProfileLease(FileMutex):
    """One lease per GPM profile so two workers cannot share a browser."""

    def __init__(self, profile_id, root=LOCKS_DIR, stale_after=DEFAULT_STALE_AFTER):
        super().__init__(Path(root) / f"{_safe_name(profile_id)}.lock", stale_after=stale_after)
        self.profile_id = profile_id


def _note_focus_wait():
    global _focus_waits, _focus_last_wait
    with _focus_lock:
        _focus_waits += 1
        _focus_last_wait = time.time()


def focus_waits():
    with _focus_lock:
        return _focus_waits


def reset_focus_waits():
    global _focus_waits
    with _focus_lock:
        _focus_waits = 0


def focus_page(page, timeout=90):
    """Bring one profile window forward through the shared focus mutex.

    Only challenge screens may use this. Normal loops never move the window, so
    several workers can run without stealing each other's foreground.
    """
    mutex = FileMutex(FOCUS_LOCK, stale_after=600)
    mutex.acquire(timeout=timeout, on_wait=_note_focus_wait)
    try:
        page.bring_to_front()
    finally:
        mutex.release()
    return True


def token_purchase_mutex(timeout=180):
    """Token purchases are serial across every worker."""
    return FileMutex(TOKEN_LOCK, stale_after=1800)


def profile_start_mutex():
    """Only one worker creates/starts a GPM profile at a time.

    The proxy plan rejects a burst of new hard sessions with ProxyCheckFailed,
    so starts are serialized and the caller may release a finished profile.
    """
    return FileMutex(PROFILE_START_LOCK, stale_after=300)


def connect(path=None, timeout=5.0):
    """Open the identity database with WAL and a five-second busy timeout."""
    target = Path(path) if path is not None else IDENTITY_DB
    connection = sqlite3.connect(str(target), timeout=timeout)
    connection.row_factory = sqlite3.Row
    connection.execute(f"PRAGMA busy_timeout = {int(timeout * 1000)}")
    try:
        connection.execute("PRAGMA journal_mode = WAL")
    except sqlite3.OperationalError:
        pass
    return connection


def retry_locked(operation, attempts=5, delay=0.4):
    """Run one write again when SQLite reports a transient lock."""
    for attempt in range(attempts):
        try:
            return operation()
        except sqlite3.OperationalError as error:
            message = str(error).casefold()
            if ("database is locked" not in message and "database is busy" not in message) or attempt == attempts - 1:
                raise
            time.sleep(delay * (attempt + 1))
    return None


def start_offset(worker_index, rng=None):
    """Seconds to wait before a worker starts; worker 0 starts immediately."""
    rng = rng or random
    total = 0.0
    for _ in range(max(0, int(worker_index))):
        total += rng.uniform(15, 30)
    return total


def between_identities(rng=None):
    """Jittered gap between two identities handled by the same worker."""
    return (rng or random).uniform(3, 10)
