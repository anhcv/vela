"""Buy Instagram account tokens from clonefbig and keep them out of logs.

The API returns credentials in its response body. This module writes the raw
answer to the local order directory before it returns anything to the caller,
so a crash after the purchase cannot lose a paid token. Only fixed, sanitized
messages leave the module.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from check_connections import CheckFailed, NoRedirect


BUY_URL = "https://clonefbig.com/api/buy_product"
# Product 16 has 2FA; 3591 is the no-2FA variant. Override per run with
# CLONEFBIG_PRODUCT_ID when testing a batch.
PRODUCT_ID = int(os.environ.get("CLONEFBIG_PRODUCT_ID", "16"))
ORDERS_DIR = Path(".local/clonefbig/orders")
MAX_REPURCHASE = 3


class PurchaseFailed(CheckFailed):
    """A purchase did not yield a token.

    `ambiguous` means the remote side may have created an order anyway, so a
    blind retry could charge twice. `retryable` is for transport answers that
    prove no order was created (server error, rejected request).
    """

    def __init__(self, message, ambiguous=False, retryable=False):
        super().__init__(message)
        self.ambiguous = ambiguous
        self.retryable = retryable


def _multipart(fields):
    boundary = "----vela" + uuid.uuid4().hex
    body = "".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
        for name, value in fields.items()
    )
    return boundary, (body + f"--{boundary}--\r\n").encode("utf-8")


def _sanitize(message, secret):
    text = str(message or "")[:300]
    return text.replace(secret, "***") if secret else text


def _error_message(raw, secret):
    try:
        payload = json.loads(raw.decode("utf-8", "replace"))
    except (ValueError, AttributeError):
        return None
    if isinstance(payload, dict) and isinstance(payload.get("msg"), str):
        return _sanitize(payload["msg"], secret)
    return None


def save_order(payload):
    """Persist the raw API answer before the token is used anywhere else."""
    ORDERS_DIR.mkdir(parents=True, exist_ok=True)
    name = payload.get("trans_id") if isinstance(payload.get("trans_id"), str) else None
    safe = re.sub(r"[^A-Za-z0-9_-]", "", name or "")[:64] or time.strftime("%Y%m%dT%H%M%S")
    path = ORDERS_DIR / f"{safe}.json"
    if path.exists():
        path = ORDERS_DIR / f"{safe}-{uuid.uuid4().hex[:8]}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path


def buy_token(api_key, product_id=PRODUCT_ID, amount=1, opener=None, timeout=60):
    """Buy `amount` tokens and return (trans_id, items, raw_order_path).

    Raises PurchaseFailed with a sanitized message. Never prints the token.
    """
    if not isinstance(api_key, str) or not api_key.strip():
        raise PurchaseFailed("CLONEFBIG_API_KEY is missing from .env.")
    if type(amount) is not int or not 1 <= amount <= 5:
        raise PurchaseFailed("Quantity must be an integer from 1 to 5.")
    api_key = api_key.strip()
    fields = {
        "action": "buyProduct",
        "id": str(product_id),
        "amount": str(amount),
        "coupon": "",
        "api_key": api_key,
    }
    boundary, body = _multipart(fields)
    request = Request(
        BUY_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Vela/1.0",
        },
    )
    opener = opener or build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(2000000)
    except HTTPError as error:
        message = _error_message(error.read(20000), api_key)
        detail = f": {message}" if message else ""
        raise PurchaseFailed(
            f"Clonefbig rejected the purchase (HTTP {error.code}){detail}.",
            # Any explicit HTTP status proves the API answered and no token was
            # issued: 402 (no balance), 429 (pacing) and 5xx are all retryable
            # later. Only a transport failure leaves the order state unknown.
            retryable=error.code >= 400,
        ) from None
    except (URLError, OSError, TimeoutError) as error:
        code = getattr(getattr(error, "reason", None), "winerror", None) or getattr(error, "errno", None)
        suffix = f" (code {code})" if code else ""
        raise PurchaseFailed(
            f"Clonefbig did not answer{suffix}; the order state is unknown.",
            ambiguous=True,
        ) from None

    try:
        payload = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        raise PurchaseFailed("Clonefbig answered with a non-JSON body; reconcile the order first.", ambiguous=True) from None
    if not isinstance(payload, dict):
        raise PurchaseFailed("Clonefbig answered with an unexpected shape; reconcile the order first.", ambiguous=True)
    if payload.get("status") != "success":
        message = _sanitize(payload.get("msg"), api_key) or "no message"
        raise PurchaseFailed(f"Clonefbig reported an error: {message}.", retryable=True)

    data = payload.get("data")
    if not isinstance(data, list) or not data or any(not isinstance(item, str) or not item.strip() for item in data):
        raise PurchaseFailed("Clonefbig reported success without usable token data; reconcile the order first.", ambiguous=True)

    path = save_order(payload)
    trans_id = payload.get("trans_id") if isinstance(payload.get("trans_id"), str) else None
    return trans_id, [item.strip() for item in data], path

