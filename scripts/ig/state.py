"""Checkpoints, token store and identity CSV for the Instagram tools."""

import csv
import hashlib
import json
from pathlib import Path
import sqlite3
import time

from check_connections import CheckFailed
from corrected_identity_list import FINAL_COLUMNS, FINAL_IDENTITY_LIST, read_rows

from .config import IDENTITY_DB, RUN_FIELDS, SCHEMA, STAGES, TOKEN_STORE


class Blocked(CheckFailed):
    """Stop one identity with a short, non-secret reason code."""

    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


def load_store(path=None):
    path = path or TOKEN_STORE
    if not path.exists():
        return {"version": 1, "accounts": {}, "retired": []}
    try:
        store = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise CheckFailed("The local Instagram token store is unreadable.") from None
    store.setdefault("accounts", {})
    store.setdefault("retired", [])
    return store


def save_store(store, path=None):
    path = path or TOKEN_STORE
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        temp.chmod(0o600)
    except OSError:
        pass
    temp.replace(path)


def token_fingerprint(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_ref(identity_id):
    return f"local:instagram-tokens.json#{identity_id:04d}"


def connect_db(path=None):
    from runtime_pool import connect

    return connect(path or IDENTITY_DB)


def ensure_run(db, identity_id):
    identity = db.execute("SELECT alias, profile_id FROM identity WHERE id = ?", (identity_id,)).fetchone()
    if identity is None or not identity["profile_id"]:
        raise CheckFailed("This identity has no assigned GPM profile.")
    db.execute(SCHEMA)
    row = db.execute("SELECT * FROM instagram_run WHERE identity_id = ?", (identity_id,)).fetchone()
    if row is None:
        with db:
            db.execute(
                "INSERT INTO instagram_run (identity_id, alias, profile_id, stage, updated_at) VALUES (?, ?, ?, 'not_started', ?)",
                (identity_id, identity["alias"], identity["profile_id"], int(time.time())),
            )
        row = db.execute("SELECT * FROM instagram_run WHERE identity_id = ?", (identity_id,)).fetchone()
    if (row["alias"], row["profile_id"]) != (identity["alias"], identity["profile_id"]):
        raise CheckFailed("The Instagram record belongs to a different alias or profile.")
    return row


def update_run(db, identity_id, **fields):
    from runtime_pool import retry_locked

    unknown = set(fields) - RUN_FIELDS
    if unknown:
        raise CheckFailed("Unexpected Instagram checkpoint field.")
    fields["updated_at"] = int(time.time())
    columns = ", ".join(f"{name} = ?" for name in fields)

    def write():
        with db:
            db.execute(
                f"UPDATE instagram_run SET {columns} WHERE identity_id = ?",
                (*fields.values(), identity_id),
            )

    retry_locked(write)


def stage_rank(stage):
    return STAGES.index(stage) if stage in STAGES else 0


def identity_categories(identity_id):
    rows = read_rows(FINAL_IDENTITY_LIST, FINAL_COLUMNS)
    fields = rows.get(identity_id)
    if fields is None:
        raise CheckFailed("The identity is missing from final_identity_list.csv.")
    row = dict(zip(FINAL_COLUMNS, fields))
    return [label.strip() for label in row["content_categories"].split("|") if label.strip()]


def update_identity_csv(identity_id, handle, reference):
    rows = read_rows(FINAL_IDENTITY_LIST, FINAL_COLUMNS)
    fields = rows.get(identity_id)
    if fields is None:
        raise CheckFailed("The identity is missing from final_identity_list.csv.")
    index = {name: number for number, name in enumerate(FINAL_COLUMNS)}
    fields[index["instagram_handle"]] = handle or ""
    fields[index["instagram_token_ref"]] = reference or ""
    temp = FINAL_IDENTITY_LIST.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(FINAL_COLUMNS)
        writer.writerows(rows.values())
    temp.replace(FINAL_IDENTITY_LIST)


def retire_account(db, identity_id, reason):
    store = load_store()
    account = store["accounts"].pop(str(identity_id), None)
    if account:
        store["retired"].append({**account, "identity_id": identity_id, "reason": reason})
        save_store(store)
    return bool(account)
