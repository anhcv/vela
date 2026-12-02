"""Buy one Instagram token from clonefbig and persist it before returning.

Every purchase is serialized through `.local/locks/token.lock`, so two workers
can never buy for two identities at the same moment. The checkpoint is written
before the network call and the raw order is saved before the token is used.
"""

import os
from pathlib import Path
import time

from check_connections import CheckFailed
from clonefbig_client import MAX_REPURCHASE, PRODUCT_ID, PurchaseFailed, buy_token
from runtime_pool import token_purchase_mutex

PRODUCT_PRICES = {16: 2050, 3591: 1850}
RATE_FILE = Path(".local/locks/token-rate")
PURCHASE_GAP_SECONDS = 22


def _pace_purchase():
    """Clonefbig returns HTTP 429 when purchases arrive back-to-back."""
    RATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        last = float(RATE_FILE.read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        last = 0.0
    wait = PURCHASE_GAP_SECONDS - (time.time() - last)
    if wait > 0:
        time.sleep(wait)
    RATE_FILE.write_text(str(time.time()), encoding="utf-8")

from .state import (
    ensure_run, load_store, save_store, token_fingerprint, token_ref,
    update_identity_csv, update_run,
)
from .token import parse_token


def buy_identity(db, identity_id, config, limit=MAX_REPURCHASE):
    mutex = token_purchase_mutex()
    mutex.acquire(timeout=300)
    try:
        return _buy_locked(db, identity_id, config, limit)
    finally:
        mutex.release()


def _buy_locked(db, identity_id, config, limit):
    if os.environ.get("VELA_IG_PURCHASE_HOLD", "0") == "1":
        raise CheckFailed("Instagram purchases are on hold for the current experiment.")
    run = ensure_run(db, identity_id)
    store = load_store()
    key = str(identity_id)
    saved = store["accounts"].get(key)
    if isinstance(saved, dict) and saved.get("token"):
        return saved
    if run["stage"] == "token_pending":
        raise CheckFailed("A previous purchase has no confirmed result. Reconcile the order before buying again.")
    attempts = run["purchase_attempts"] or 0
    if attempts >= limit + 1:
        raise CheckFailed("Reached the repurchase limit. Review the token source before continuing.")
    update_run(db, identity_id, stage="token_pending", purchase_attempts=attempts + 1, reason=None)
    _pace_purchase()
    try:
        trans_id, items, order_path = buy_token(
            config.get("CLONEFBIG_API_KEY", ""), product_id=PRODUCT_ID, amount=1)
    except PurchaseFailed as error:
        if getattr(error, "retryable", False):
            # 429/5xx proves no order was created; release the purchase guard so
            # the next run can retry instead of freezing this identity forever.
            update_run(db, identity_id, stage="not_started", reason=None)
        raise
    token = items[0]
    account = {
        "token": token,
        "handle": None,
        "trans_id": trans_id,
        "order_file": str(order_path),
        "purchased_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "product_id": PRODUCT_ID,
        "price_vnd": PRODUCT_PRICES.get(PRODUCT_ID),
    }
    try:
        account["handle"] = parse_token(token).handle
    except CheckFailed:
        pass
    store["accounts"][key] = account
    for extra in items[1:]:
        store["retired"].append({"identity_id": identity_id, "token": extra, "trans_id": trans_id,
                                 "reason": "spare_from_single_purchase"})
    save_store(store)
    update_identity_csv(identity_id, account["handle"], token_ref(identity_id))
    update_run(
        db, identity_id, stage="token_purchased", handle=account["handle"], token_ref=token_ref(identity_id),
        token_sha256=token_fingerprint(token), purchase_trans_id=trans_id, reason=None,
    )
    print(f"Identity {identity_id:04d}: token purchased and stored locally.", flush=True)
    return account
