"""Reuse a GPM profile's Collabs cookies from plain HTTP.

The browser is only opened to mint or refresh a session. Normal API calls use
``requests`` with the same cookies, user agent and residential proxy, which is
about two orders of magnitude cheaper than driving a page per brand.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import ProxyHandler, build_opener

from . import config, outcome
from .state import ApError

import sys
sys.path.insert(0, str(config.ROOT / "scripts"))

from check_connections import CheckFailed, NoRedirect, gpm_base_url, load_config  # noqa: E402
from shopify_signup import gpm_browser, gpm_request  # noqa: E402

CACHE_MAX_AGE = 12 * 3600
LOGIN_WAIT_SECONDS = 90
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


def client_for(identity_id, profile_id, force=False, alias=""):
    """Build a Collabs HTTP client, refreshing the browser session when needed."""
    from .api import AuthError, CollabsClient

    cookies, user_agent, proxy = cookies_for(identity_id, profile_id, force=force, alias=alias)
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
        cookies, user_agent, proxy = cookies_for(identity_id, profile_id, force=True, alias=alias)
        client = CollabsClient(cookies, proxy=proxy, user_agent=user_agent)
        client.user_data()
        remember(identity_id, client)
        return client


def _creator_mapping(identity_id):
    """Read the trusted local mapping for this identity; {} when unknown."""
    try:
        with closing(sqlite3.connect(config.CATALOG_DB)) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("SELECT * FROM creators WHERE identity_id=?",
                             (identity_id,)).fetchone()
    except sqlite3.Error:
        return {}
    return dict(row) if row else {}


def verify_identity(user, mapping):
    """Match the provider's authenticated subject against the local mapping.

    Returns (state, detail). Anything except 'alive' means: write nothing. A
    session that works is not the same claim as a session that belongs to the
    identity we are about to attribute quota and partnerships to.
    """
    mapping = mapping or {}
    email = str((user or {}).get("email") or "").strip().casefold()
    creator_id = str((user or {}).get("creator_id") or "").strip()
    expected_email = str(mapping.get("alias") or "").strip().casefold()
    expected_id = str(mapping.get("collabs_creator_id") or "").strip()
    if not creator_id and not email:
        return outcome.UNVERIFIED, "The response carried no identity."
    if expected_id:
        if creator_id != expected_id:
            return outcome.MISMATCH, "The session belongs to a different creator id."
        return outcome.ALIVE, ""
    if not email:
        return outcome.UNVERIFIED, "The response carried no email."
    if not expected_email:
        return outcome.UNVERIFIED, "No local alias to compare the session with."
    if email != expected_email:
        return outcome.MISMATCH, "The session belongs to a different account."
    return outcome.ALIVE, ""


def probe(identity_id, profile_id="", remember_ok=True, attempts=3):
    """Check a cached session over HTTP; never starts a browser.

    The preflight before a fleet-wide run and the scheduled audit use this to
    learn how many sessions are already dead *before* anything opens a GPM
    profile. One dead cookie must not silently become a hundred browser logins:
    that is the proxy bill a global Shopify revoke would otherwise create.

    Only a definitive AuthError is reported as dead. Residential proxies fail
    transiently (measured 13% on a first pass, 4% after one retry), so a
    transport error is always 'unknown' and is retried first; calling it dead
    would abort a healthy run.
    """
    from .api import AuthError, CollabsClient, Denied, RateLimited, Transient

    record = cached(identity_id)
    if record is None:
        return {"identity_id": identity_id, "state": "no_session"}
    attempts = max(1, int(attempts or 1))
    last = {"identity_id": identity_id, "state": "unknown", "reason": "unexpected"}
    for attempt in range(attempts):
        try:
            proxy, _ = profile_proxy(record.get("profile_id") or profile_id)
            client = CollabsClient(record["cookies"], proxy=proxy,
                                   user_agent=record.get("user_agent", ""))
            user = client.user_data()
            state, detail = verify_identity(user, _creator_mapping(identity_id))
            if state != outcome.ALIVE:
                return {"identity_id": identity_id, "state": state,
                        "reason": outcome.reason(state), "detail": detail}
            if remember_ok:
                remember(identity_id, client)
            return {"identity_id": identity_id, "state": outcome.ALIVE}
        except AuthError as error:
            return {"identity_id": identity_id, "state": "dead",
                    "reason": "auth_expired", "detail": str(error)[:200]}
        except Denied as error:
            # 403 is a decision, not an expiry: retrying or re-logging in would
            # hide it. Report it once and let the owner look.
            return {"identity_id": identity_id, "state": "denied",
                    "reason": "denied", "detail": str(error)[:200]}
        except (RateLimited, Transient) as error:
            last = {"identity_id": identity_id, "state": "unknown",
                    "reason": getattr(error, "reason", "api"),
                    "detail": str(error)[:200]}
        except ApError as error:
            last = {"identity_id": identity_id, "state": "unknown",
                    "reason": error.reason, "detail": str(error)[:200]}
        except Exception as error:  # noqa: BLE001 - a probe must never raise
            last = {"identity_id": identity_id, "state": "unknown",
                    "reason": "unexpected", "detail": type(error).__name__}
        if attempt + 1 < attempts:
            time.sleep(0.8 * (attempt + 1))
    return last


def _alias_for(identity_id):
    """Read the verified alias from the identity DB without importing its state."""
    try:
        with closing(sqlite3.connect(config.IDENTITY_DB)) as db:
            row = db.execute("SELECT alias FROM identity WHERE id=?", (identity_id,)).fetchone()
        return str(row[0] or "") if row else ""
    except (sqlite3.Error, OSError):
        return ""


def _session_alive(context):
    now = time.time()
    for cookie in context.cookies():
        if cookie.get("name") != "signed_user_id":
            continue
        if "shopify.com" not in (cookie.get("domain") or ""):
            continue
        expires = cookie.get("expires")
        if not expires or float(expires) > now + 60:
            return True
    return False


def _click_alias(page, alias):
    """Click the exact verified account on Shopify's account chooser."""
    if not alias:
        return False
    links = page.locator("a", has_text=alias)
    visible = [item for item in links.all() if item.is_visible()]
    if len(visible) != 1:
        return False
    visible[0].evaluate("el => el.click()")
    return True


def _password_login(page, alias, password):
    """Fallback for a profile that no longer remembers the Shopify account."""
    if not password:
        return False
    email = page.locator('input[type="email"]:visible')
    if email.count() == 1 and email.first.is_visible():
        try:
            if not email.first.input_value(timeout=2000):
                email.first.fill(alias, timeout=5000)
                button = page.get_by_role("button", name=re.compile(r"^(continue|next)$", re.I))
                if button.count():
                    button.first.click(timeout=5000)
                return True
        except Exception:
            return False
    field = page.locator('input[type="password"]:visible')
    if field.count() == 1 and field.first.is_visible():
        try:
            field.first.fill(password, timeout=5000)
            button = page.get_by_role(
                "button", name=re.compile(r"^(log[ -]?in|sign[ -]?in|continue)$", re.I))
            if button.count():
                button.first.click(timeout=5000)
            return True
        except Exception:
            return False
    return False


def _establish_session(page, context, alias, timeout=LOGIN_WAIT_SECONDS):
    """Finish Shopify SSO: chosen account, skipped passkey, or a password form."""
    from shopify_signup import dismiss_passkey

    deadline = time.monotonic() + timeout
    password = str(load_config().get("SHOPIFY_SHOP_PW") or "")
    attempts = 0
    while time.monotonic() < deadline:
        if _session_alive(context) and "collabs.shopify.com" in (urlsplit(page.url).hostname or ""):
            return True
        host = (urlsplit(page.url).hostname or "").lower()
        path = urlsplit(page.url).path.rstrip("/")
        if host == "accounts.shopify.com":
            if path == "/select" and _click_alias(page, alias):
                page.wait_for_timeout(1800)
                continue
            if path == "/enroll-passkeys":
                dismiss_passkey(page)
                page.wait_for_timeout(1200)
                continue
            if attempts < 2 and _password_login(page, alias, password):
                attempts += 1
                page.wait_for_timeout(1800)
                continue
        page.wait_for_timeout(1000)
    return _session_alive(context)


def _reset_browser(profile_id):
    """Stop a stale GPM browser before a refresh; no profile data is removed."""
    try:
        from sp_release import stop_profile
        stop_profile(gpm_base_url(load_config()), profile_id)
    except Exception:  # noqa: BLE001 - an already-stopped profile is fine
        pass
    time.sleep(3)


def _browser_cookies(profile_id, alias="", force_login=False):
    """Hold the profile lease so a concurrent release cannot close the browser."""
    from runtime_pool import ProfileLease

    lease = ProfileLease(profile_id).acquire(timeout=180)
    try:
        return _browser_cookies_inner(profile_id, alias=alias, force_login=force_login)
    finally:
        lease.release()


def _browser_cookies_inner(profile_id, alias="", force_login=False):
    config_values = load_config()
    try:
        with gpm_browser(config_values, profile_id) as browser:
            context = browser.contexts[0]
            page = context.pages[0] if context.pages else context.new_page()
            if force_login:
                context.clear_cookies(name="signed_user_id")
                page.goto("https://accounts.shopify.com",
                          wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(2000)
                link = page.locator(
                    'a:has-text("Shopify Collabs"), button:has-text("Shopify Collabs")')
                if link.count():
                    link.first.click()
                    page.wait_for_timeout(5000)
            pages = [item for item in context.pages
                     if (urlsplit(item.url).hostname or "").endswith("collabs.shopify.com")]
            page = pages[0] if pages else page
            if not pages:
                page.goto(config.COLLABS_HOME, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(2000)
            if not _session_alive(context):
                _establish_session(page, context, alias)
            if not _session_alive(context):
                # A remembered account chooser can land on a blank Collabs shell;
                # reload once and let the OAuth redirect finish.
                try:
                    page.goto(config.COLLABS_HOME, wait_until="domcontentloaded", timeout=60000)
                except Exception:
                    pass
                _establish_session(page, context, alias, timeout=45)
            if not _session_alive(context):
                raise ApError("auth_expired",
                              "The Collabs session is missing after account selection; "
                              "check the Shopify login in this profile.")
            try:
                user_agent = page.evaluate("() => navigator.userAgent")
            except Exception:
                user_agent = ""
            cookies = [cookie for cookie in context.cookies()
                       if "shopify.com" in (cookie.get("domain") or "")]
            if not any(cookie["name"] == "signed_user_id" for cookie in cookies):
                raise ApError("auth_expired",
                              "The Collabs session cookie is missing after login.")
            return {"cookies": cookies, "user_agent": user_agent,
                    "profile_id": profile_id, "saved_at": time.time()}
    except ApError:
        raise
    except Exception as error:  # noqa: BLE001 - one browser failure must be retryable
        raise ApError("browser_closed",
                      "The GPM browser closed during session refresh: "
                      + type(error).__name__) from None


def refresh(identity_id, profile_id, alias="", attempts=2, force_login=False):
    if not profile_id:
        raise ApError("unexpected", "The identity has no GPM profile.")
    _reset_browser(profile_id)
    last = None
    for attempt in range(attempts):
        try:
            record = _browser_cookies(profile_id, alias or _alias_for(identity_id),
                                      force_login=force_login)
            break
        except ApError as error:
            last = error
            if error.reason != "browser_closed" or attempt == attempts - 1:
                raise
            _reset_browser(profile_id)
            time.sleep(2)
    else:
        raise last
    cache = _load_cache()
    cache[str(identity_id)] = record
    _save_cache(cache)
    return record


def cookies_for(identity_id, profile_id, force=False, alias=""):
    record = None if force else cached(identity_id)
    if record is None:
        record = refresh(identity_id, profile_id, alias=alias)
    proxy, _ = profile_proxy(profile_id)
    return record["cookies"], record.get("user_agent", ""), proxy


def browser_profile(identity_id, profile_id):
    """Open the assigned profile for a human without changing any page state."""
    return gpm_browser(load_config(), profile_id)
