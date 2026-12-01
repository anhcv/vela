"""Database, clock and hashing helpers shared by the affiliate tools.

The catalog is opened read-only with ``PRAGMA query_only`` so a bug cannot write
to the apply pipeline's source of truth. The Ads database is the only writable
store and is opened through the existing schema helper.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _path in (ROOT / "src", ROOT / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from ap import state as ap_state  # noqa: E402
from vela.ads import store  # noqa: E402

from . import config  # noqa: E402
from .errors import AffError  # noqa: E402


def open_ads(path=None) -> sqlite3.Connection:
    target = Path(path) if path else config.ADS_DB
    try:
        return store.connect(target, init=True)
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise AffError("ads_db", "Ads database unavailable: " + str(exc)[:200]) from None


def open_catalog(path=None) -> sqlite3.Connection:
    target = Path(path) if path else config.CATALOG_DB
    if not target.is_file():
        raise AffError("catalog", "The catalog database is missing.")
    try:
        if path is None:
            db = ap_state.open_catalog(init=False)
        else:
            db = sqlite3.connect("file:" + target.as_posix() + "?mode=ro", uri=True)
            db.row_factory = sqlite3.Row
    except Exception as exc:  # noqa: BLE001 - the catalog is an external file
        raise AffError("catalog", "Cannot open the catalog read-only: "
                       + str(exc)[:200]) from None
    db.execute("PRAGMA query_only=ON")
    return db


@contextmanager
def transaction(db: sqlite3.Connection):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
    except Exception:
        db.execute("ROLLBACK")
        raise
    else:
        db.execute("COMMIT")


def now_iso() -> str:
    stamp = datetime.now(timezone.utc)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S") + f".{stamp.microsecond // 1000:03d}Z"


def parse_iso(value):
    """Parse an ISO date or timestamp into an aware UTC datetime, or None."""
    if not value:
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc)


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def seconds_between(later, earlier) -> float | None:
    left, right = parse_iso(later), parse_iso(earlier)
    if left is None or right is None:
        return None
    return (left - right).total_seconds()
