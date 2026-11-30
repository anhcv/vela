"""Rehearse the five-profile pilot with in-memory data and no network access."""

from contextlib import closing
from hashlib import sha256
import json
import sqlite3


def seed_batch(db):
    start = db.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM identity").fetchone()[0]
    db.executemany(
        "INSERT INTO identity(id, alias, session_id) VALUES (?, ?, ?)",
        (
            (
                number,
                f"fixture-{number:04d}@vela.invalid",
                sha256(f"vela-fixture:{number}".encode()).hexdigest()[:10],
            )
            for number in range(start, start + 1000)
        ),
    )


def reserve_identity(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id FROM identity WHERE state = 'available' ORDER BY id LIMIT 1").fetchone()
        if row is None:
            seed_batch(db)
            row = db.execute("SELECT id FROM identity WHERE state = 'available' ORDER BY id LIMIT 1").fetchone()
        identity_id = row[0]
        db.execute("UPDATE identity SET state = 'creating' WHERE id = ?", (identity_id,))
    return identity_id


def confirm_profile(db, identity_id, candidates):
    if len(candidates) != 1:
        return False
    with db:
        updated = db.execute(
            "UPDATE identity SET profile_id = ?, state = 'waiting_email' WHERE id = ? AND state = 'creating'",
            (candidates[0], identity_id),
        )
        return updated.rowcount == 1


def confirm_mail(db, identity_id, messages):
    alias, state = db.execute("SELECT alias, state FROM identity WHERE id = ?", (identity_id,)).fetchone()
    matches = {message_id for message_id, recipient in messages if recipient == alias}
    if state != "waiting_email" or len(matches) != 1:
        return False
    with db:
        updated = db.execute(
            "UPDATE identity SET message_id = ?, state = 'email_confirmed' WHERE id = ? AND state = 'waiting_email'",
            (matches.pop(), identity_id),
        )
        return updated.rowcount == 1


def require(condition, scenario):
    if not condition:
        raise RuntimeError(f"Rehearsal failed: {scenario}")


def rehearse(db):
    db.executescript("""
        CREATE TABLE identity (
            id INTEGER PRIMARY KEY,
            alias TEXT NOT NULL UNIQUE,
            session_id TEXT NOT NULL UNIQUE,
            profile_id TEXT UNIQUE,
            message_id TEXT UNIQUE,
            state TEXT NOT NULL DEFAULT 'available'
        );
    """)
    fake_gpm = {}
    results = []
    for size in (1, 2, 5):
        while len(fake_gpm) < size:
            identity_id = reserve_identity(db)
            fixture_profile = f"fixture-profile-{identity_id}"
            fake_gpm[identity_id] = fixture_profile
            if size == 2:
                require(not confirm_profile(db, identity_id, []), "lost create response")
                require(
                    not confirm_profile(db, identity_id, [fixture_profile, "ambiguous-fixture"]),
                    "ambiguous create reconciliation",
                )
            require(confirm_profile(db, identity_id, [fake_gpm[identity_id]]), "profile reconciliation")
            require(not confirm_profile(db, identity_id, [fixture_profile]), "profile replay")

            alias = db.execute("SELECT alias FROM identity WHERE id = ?", (identity_id,)).fetchone()[0]
            message = (f"fixture-message-{identity_id}", alias)
            require(not confirm_mail(db, identity_id, []), "missing mail")
            require(not confirm_mail(db, identity_id, [(message[0], "other@vela.invalid")]), "wrong recipient")
            require(not confirm_mail(db, identity_id, [message, ("another-message", alias)]), "ambiguous mail")
            require(confirm_mail(db, identity_id, [message, message]), "same message ID delivered twice")
            require(not confirm_mail(db, identity_id, [message]), "mail replay")

            # This transition represents the operator observing a local simulated form.
            with db:
                updated = db.execute(
                    "UPDATE identity SET state = 'waiting_social' WHERE id = ? AND state = 'email_confirmed'",
                    (identity_id,),
                )
                require(updated.rowcount == 1, "stop at social checkpoint")

        confirmed = db.execute("SELECT COUNT(*) FROM identity WHERE state = 'waiting_social'").fetchone()[0]
        require(confirmed == size, "checkpoint count")
        results.append({"profiles": size, "waiting_social": confirmed})

    require(db.execute("SELECT COUNT(*) FROM identity").fetchone()[0] == 1000, "initial batch")
    with db:
        db.execute("UPDATE identity SET state = 'creating' WHERE state = 'available'")
    require(reserve_identity(db) == 1001, "automatic refill")
    require(db.execute("SELECT COUNT(*) FROM identity").fetchone()[0] == 2000, "refill batch size")
    return {"mode": "offline_fixture", "runs": results, "identity_batch_size": 1000, "refill": "pass"}


if __name__ == "__main__":
    with closing(sqlite3.connect(":memory:")) as db:
        print(json.dumps(rehearse(db), indent=2))
