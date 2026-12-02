"""Parse a purchased Instagram token into a handle and cookie pairs."""

import base64
import hashlib
import hmac
import re
import struct
import time
from types import SimpleNamespace

from check_connections import CheckFailed

from .config import COOKIE_LIFETIME, COOKIE_NAME, INSTAGRAM, UA_MARKERS, USERNAME


def totp(secret, at=None, digits=6, period=30):
    """RFC 6238 code from the base32 2FA seed in a clonefbig token."""
    text = (secret or "").strip().replace(" ", "").upper()
    if not text:
        raise CheckFailed("The token has no 2FA seed.")
    text += "=" * ((8 - len(text) % 8) % 8)
    try:
        key = base64.b32decode(text)
    except Exception:
        raise CheckFailed("The token 2FA seed is not base32.") from None
    counter = int((time.time() if at is None else at) // period)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10 ** digits)).zfill(digits)


def parse_token(token):
    """Split `handle|password|2fa|cookies...` into a handle and cookie pairs."""
    text = (token or "").strip()
    if not text:
        raise CheckFailed("The purchased token is empty.")
    parts = [part.strip() for part in text.split("|")]
    index = max((number for number, part in enumerate(parts) if "=" in part), default=0)
    cookie_text = parts[index]
    handle = parts[0] if index > 0 and parts[0] else None
    if handle is not None and not USERNAME.fullmatch(handle):
        raise CheckFailed("The purchased token starts with an unexpected handle.")
    cookies, seen = [], set()
    for chunk in cookie_text.split(";"):
        chunk = chunk.strip()
        if not chunk or "=" not in chunk:
            continue
        name, _, value = chunk.partition("=")
        name, value = name.strip(), value.strip()
        if not name or not value or name in seen:
            continue
        if name.casefold() in UA_MARKERS or not COOKIE_NAME.fullmatch(name):
            continue
        seen.add(name)
        cookies.append((name, value))
    if not cookies:
        raise CheckFailed("The purchased token does not contain a cookie pair.")
    password = parts[1].strip() if len(parts) > 1 else ""
    twofa = parts[2].strip() if len(parts) > 2 else ""
    return SimpleNamespace(handle=handle, cookies=cookies, password=password, twofa=twofa)


def cookie_payload(cookies, now=None):
    """Match how Chrome stores Instagram cookies: domain-wide, secure, path /."""
    expires = (time.time() if now is None else now) + COOKIE_LIFETIME
    return [
        {"name": name, "value": value, "domain": ".instagram.com", "path": "/", "secure": True, "expires": expires}
        for name, value in cookies
    ]
