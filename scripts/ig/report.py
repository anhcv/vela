"""Human and machine readable status for the Instagram tools."""

from .state import ensure_run, load_store


def print_status(db, identity_id):
    run = ensure_run(db, identity_id)
    store = load_store()
    has_token = bool((store["accounts"].get(str(identity_id)) or {}).get("token"))
    print(f"Identity {identity_id:04d}: stage={run['stage']} handle=@{run['handle'] or '?'} "
          f"token={'yes' if has_token else 'no'} attempts={run['purchase_attempts']}"
          f"{(' reason=' + run['reason']) if run['reason'] else ''}")


def status_payload(db, identity_id):
    run = ensure_run(db, identity_id)
    store = load_store()
    account = store["accounts"].get(str(identity_id)) or {}
    return {
        "identity_id": identity_id,
        "stage": run["stage"],
        "handle": run["handle"],
        "has_token": bool(account.get("token")),
        "token_ref": run["token_ref"],
        "attempts": run["purchase_attempts"],
        "reason": run["reason"],
        "alias": run["alias"],
        "profile_id": run["profile_id"],
    }


def list_identities(db):
    exists = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'instagram_run'"
    ).fetchone()
    if not exists:
        return []
    return [row[0] for row in db.execute("SELECT identity_id FROM instagram_run ORDER BY identity_id")]
