"""Parse a purchased Instagram token into a handle and cookie pairs."""

import re
import time
from types import SimpleNamespace

from check_connections import CheckFailed

from .config import COOKIE_LIFETIME, COOKIE_NAME, INSTAGRAM, UA_MARKERS, USERNAME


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
    return SimpleNamespace(handle=handle, cookies=cookies)


def cookie_payload(cookies, now=None):
    """Match how Chrome stores Instagram cookies: domain-wide, secure, path /."""
    expires = (time.time() if now is None else now) + COOKIE_LIFETIME
    return [
        {"name": name, "value": value, "domain": ".instagram.com", "path": "/", "secure": True, "expires": expires}
        for name, value in cookies
    ]
