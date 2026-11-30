"""Reuse a GPM profile's Collabs cookies from plain HTTP.

The browser is only opened to mint or refresh a session. Normal API calls use
``requests`` with the same cookies, user agent and residential proxy, which is
about two orders of magnitude cheaper than driving a page per brand.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import ProxyHandler, build_opener

from . import config
from .state import ApError

import sys
sys.path.insert(0, str(config.ROOT / "scripts"))

from check_connections import CheckFailed, NoRedirect, gpm_base_url, load_config  # noqa: E402
from shopify_signup import gpm_browser, gpm_request  # noqa: E402

CACHE_MAX_AGE = 12 * 3600
_CACHE_LOCK = threading.Lock()


def start_profile(config_values, profile_id, attempts=3):
    from shopify_signup import start_profile as start_with_recovery

    try:
        return start_with_recovery(config_values, profile_id, attempts=attempts)
    except CheckFailed:
        raise ApError("gpm_unavailable", "GPM did not start the assigned profile.") from None


def gpm_profile(profile_id):
    config_values = load_config()
    base = gpm_base_url(config_values)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        payload = gpm_request(opener, f"{base}/profiles/{profile_id}")
    except CheckFailed as error:
        raise ApError("gpm_unavailable", str(error)) from None
    return payload


def profile_proxy(profile_id):
    """Return (proxy_url, proxy_key) for the profile, or (None, '')."""
    payload = gpm_profile(profile_id)
    raw = str(payload.get("raw_proxy") or "").strip()
    if not raw:
        return None, ""
    parts = raw.split(":")
    if len(parts) < 4:
        raise ApError("gpm_unavailable", "The GPM profile proxy string is malformed.")
    host, port, user = parts[0], parts[1], parts[2]
    password = ":".join(parts[3:])
    if not host or not port.isdigit():
        raise ApError("gpm_unavailable", "The GPM profile proxy string is malformed.")
    url = f"http://{quote(user, safe='')}:{quote(password, safe='')}@{host}:{port}"
    return url, host


def _load_cache():
    if not config.SESSION_STORE.is_file():
        return {}
    try:
        payload = json.loads(config.SESSION_STORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _save_cache(cache):
    config.SESSION_STORE.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(5):
        try:
            with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=config.SESSION_STORE.parent,
                    prefix="collabs-sessions-", suffix=".tmp", delete=False) as stream:
                json.dump(cache, stream, ensure_ascii=False)
                temporary = Path(stream.name)
            os.replace(temporary, config.SESSION_STORE)
            return
        except PermissionError:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            if attempt == 4:
                raise
            time.sleep(0.05 * (attempt + 1))


def cached(identity_id, max_age=CACHE_MAX_AGE):
    record = _load_cache().get(str(identity_id))
    if not record or not isinstance(record.get("cookies"), list):
        return None
    if not any(cookie.get("name") == "signed_user_id" for cookie in record["cookies"]):
        return None
    signed = next(cookie for cookie in record["cookies"]
                  if cookie.get("name") == "signed_user_id")
    expiry = signed.get("expires")
    if expiry:
        # The server slides this cookie on every authenticated call. Reuse it
        # while it still has at least 30 minutes left.
        if float(expiry) - time.time() > 1800:
            return record
    if time.time() - float(record.get("saved_at", 0)) <= max_age:
        return record
    return None


def remember(identity_id, client):
    """Persist the cookies a request refreshed, so the next run needs no browser."""
    with _CACHE_LOCK:
        record = _load_cache().get(str(identity_id)) or {"profile_id": "", "user_agent": ""}
        merged = {(cookie["name"], cookie.get("domain")): cookie
                  for cookie in record.get("cookies", []) if isinstance(cookie, dict)}
        for cookie in client.session.cookies:
            merged[(cookie.name, cookie.domain)] = {
                "name": cookie.name,
                "value": cookie.value,
                "domain": cookie.domain,
                "path": cookie.path,
                "expires": cookie.expires,
                "secure": bool(cookie.secure),
                "httpOnly": bool((cookie._rest or {}).get("HttpOnly")),
            }
        record["cookies"] = list(merged.values())
        record["saved_at"] = time.time()
        cache = _load_cache()
        cache[str(identity_id)] = record
        _save_cache(cache)
        return record


def client_for(identity_id, profile_id, force=False):
    """Build a Collabs HTTP client, refreshing the browser session when needed."""
    from .api import AuthError, CollabsClient

    cookies, user_agent, proxy = cookies_for(identity_id, profile_id, force=force)
    client = CollabsClient(cookies, proxy=proxy, user_agent=user_agent)
    if force:
        client.user_data()
        remember(identity_id, client)
        return client
    try:
        client.user_data()
        remember(identity_id, client)
        return client
    except AuthError:
        cookies, user_agent, proxy = cookies_for(identity_id, profile_id, force=True)
        client = CollabsClient(cookies, proxy=proxy, user_agent=user_agent)
        client.user_data()
        remember(identity_id, client)
        return client


def _browser_cookies(profile_id):
    config_values = load_config()
    start_profile(config_values, profile_id)
    with gpm_browser(config_values, profile_id) as browser:
        context = browser.contexts[0]
        pages = [page for page in context.pages
                 if (urlsplit(page.url).hostname or "").endswith("collabs.shopify.com")]
        page = pages[0] if pages else context.new_page()
        if not pages:
            page.goto(config.COLLABS_HOME, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)
        try:
            user_agent = page.evaluate("() => navigator.userAgent")
        except Exception:
            user_agent = ""
        cookies = [cookie for cookie in context.cookies()
                   if "shopify.com" in (cookie.get("domain") or "")]
        if not any(cookie["name"] == "signed_user_id" for cookie in cookies):
            raise ApError("auth_expired",
                          "The Collabs session is missing. Open the profile and log in again.")
        return {"cookies": cookies, "user_agent": user_agent,
                "profile_id": profile_id, "saved_at": time.time()}


def refresh(identity_id, profile_id):
    if not profile_id:
        raise ApError("unexpected", "The identity has no GPM profile.")
    record = _browser_cookies(profile_id)
    cache = _load_cache()
    cache[str(identity_id)] = record
    _save_cache(cache)
    return record


def cookies_for(identity_id, profile_id, force=False):
    record = None if force else cached(identity_id)
    if record is None:
        record = refresh(identity_id, profile_id)
    proxy, _ = profile_proxy(profile_id)
    return record["cookies"], record.get("user_agent", ""), proxy


def browser_profile(identity_id, profile_id):
    """Open the assigned profile for a human without changing any page state."""
    config_values = load_config()
    start_profile(config_values, profile_id)
    return gpm_browser(config_values, profile_id)
