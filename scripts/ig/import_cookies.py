"""Import a purchased token into its GPM profile and confirm the login."""

import re
from urllib.parse import urlsplit

from check_connections import CheckFailed, load_config

from runtime_pool import focus_page

from .browser import (
    body_text, capture, clear_instagram_cookies, instagram_page, profile_browser,
    single_context,
)
from .config import INSTAGRAM, USERNAME
from .state import Blocked, ensure_run, update_run
from .token import cookie_payload, parse_token, totp


CHALLENGE_MARKERS = (
    "confirm it's you", "confirm it is you", "suspicious", "unusual activity",
    "enter the code", "we've sent", "verify your account", "challenge_required",
)


def _metadata(page, selector, attribute):
    """Read one optional head tag; Instagram sometimes ships the profile without it."""
    try:
        item = page.locator(selector).first
        if not item.count():
            return ""
        return item.get_attribute(attribute, timeout=4000) or ""
    except Exception:
        return ""


def handle_from_page(page):
    """Read the logged-in handle from the profile metadata, not the SPA title."""
    og_title = _metadata(page, 'meta[property="og:title"]', "content")
    match = re.search(r"\(@([A-Za-z0-9._]{1,30})\)", og_title)
    if match:
        return match[1]
    canonical = _metadata(page, 'link[rel="canonical"]', "href")
    first = urlsplit(canonical).path.strip("/").split("/")[0]
    return first if USERNAME.fullmatch(first or "") else None


def _meta_login(page, password, twofa):
    """Fill the Meta-account password prompt with the token's own credentials."""
    low = body_text(page).casefold()
    if "log into your meta account" not in low and "log in to your meta account" not in low:
        return False
    field = page.locator('input[type="password"]:visible').first
    if field.count() != 1 or not password:
        return False
    field.fill(password, timeout=8000)
    button = page.get_by_role("button", name=re.compile(r"^log in$", re.I))
    if button.count():
        button.first.click(timeout=8000)
    page.wait_for_timeout(5000)
    code = page.locator(
        'input[name="verificationCode"]:visible, input[autocomplete="one-time-code"]:visible, '
        'input[name="approvals_code"]:visible, input[name="security_code"]:visible')
    if code.count() and twofa:
        try:
            code.first.fill(totp(twofa), timeout=8000)
            page.keyboard.press("Enter")
            page.wait_for_timeout(5000)
        except Exception:
            pass
    for label in ("Not now", "Not Now", "Save info", "Save Info"):
        item = page.get_by_role("button", name=re.compile(f"^{re.escape(label)}$", re.I))
        if item.count():
            try:
                item.first.click(timeout=4000)
                page.wait_for_timeout(1200)
            except Exception:
                pass
    return True


def _password_login(page, handle, password, twofa):
    """Log in with the token's UID/password and TOTP when cookies are rejected."""
    user = page.locator('input[name="email"]:visible, input[name="username"]:visible').first
    pwd = page.locator('input[name="pass"]:visible, input[name="password"]:visible').first
    if user.count() != 1 or pwd.count() != 1 or not password:
        return False
    try:
        user.fill(handle, timeout=8000)
        pwd.fill(password, timeout=8000)
        button = page.locator('button[type="submit"]:visible')
        if button.count():
            button.first.click(timeout=8000)
        else:
            pwd.press("Enter")
    except Exception:
        return False
    page.wait_for_timeout(7000)
    code = page.locator(
        'input[name="verificationCode"]:visible, input[autocomplete="one-time-code"]:visible, '
        'input[name="approvals_code"]:visible, input[name="security_code"]:visible')
    if code.count() and twofa:
        try:
            code.first.fill(totp(twofa), timeout=8000)
            page.keyboard.press("Enter")
            page.wait_for_timeout(7000)
        except Exception:
            pass
    for label in ("Not now", "Not Now", "Save info", "Save Info"):
        item = page.get_by_role("button", name=re.compile(f"^{re.escape(label)}$", re.I))
        if item.count():
            try:
                item.first.click(timeout=4000)
                page.wait_for_timeout(1200)
            except Exception:
                pass
    return True


def confirm_login(context, page, expected, password="", twofa=""):
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    try:
        if not (page.url or "").startswith(INSTAGRAM):
            # Stay on the Instagram home tab the extension would use. Navigating
            # to /<handle>/ immediately after cookie import is an extra request
            # that often makes Instagram invalidate the fresh session.
            page.goto(INSTAGRAM, wait_until="domcontentloaded", timeout=90000)
    except PlaywrightTimeout:
        raise Blocked("network_timeout", "Instagram did not load in time.") from None
    except PlaywrightError as error:
        text = str(error)
        if any(marker in text for marker in
               ("ERR_TUNNEL", "ERR_PROXY", "ERR_NETWORK_CHANGED",
                "ERR_CONNECTION_CLOSED", "ERR_CONNECTION_RESET")):
            raise Blocked("network_timeout", "Instagram did not load through a stable proxy connection.") from None
        raise
    page.wait_for_timeout(2500)
    for _ in range(3):
        if _meta_login(page, password, twofa):
            page.wait_for_timeout(2500)
            continue
        text = body_text(page)
        lowered = text.casefold()
        if "use another profile" in lowered and "continue" in lowered:
            button = page.get_by_role("button", name=re.compile(r"^continue$", re.I))
            try:
                if button.count() and button.first.is_visible():
                    button.first.click(timeout=8000)
                    page.wait_for_timeout(3000)
                    continue
            except PlaywrightTimeout:
                pass
        if page.locator('input[name="email"]:visible').count():
            if _password_login(page, expected, password, twofa):
                page.wait_for_timeout(3000)
                continue
        break
    login_field = page.locator('input[name="username"]:visible')
    if "/accounts/login" in page.url or login_field.count():
        raise Blocked("token_invalid", "Instagram redirected the imported session back to the login form.")
    names = {cookie["name"] for cookie in context.cookies(INSTAGRAM)}
    if not {"sessionid", "ds_user_id"} <= names:
        raise Blocked("token_invalid", "Instagram did not keep a login session after the token import.")
    text = body_text(page)
    lowered = text.casefold()
    if "/accounts/suspended" in page.url or "confirm you're human" in lowered or "confirm you are human" in lowered:
        raise Blocked("account_suspended", "Instagram suspended this account and asks for a human check.")
    if any(marker in lowered for marker in CHALLENGE_MARKERS):
        raise Blocked("login_challenge", "Instagram asked for a login challenge instead of accepting the session.")
    if "isn't available" in lowered or "page not found" in lowered:
        raise Blocked("account_missing", "Instagram did not show the purchased handle's profile.")
    handle = handle_from_page(page)
    if handle and handle.casefold() != expected.casefold():
        raise Blocked("handle_mismatch", "Instagram is logged in as a different handle than the purchased token.")
    return handle or expected


def check_session_health(context, page, expected):
    """Fast liveness gate before the long Collabs flow.

    A purchased Instagram session can die between import and connect. Checking
    here turns a late failure into one retirement and a replacement token.
    """
    names = {cookie["name"] for cookie in context.cookies(INSTAGRAM)}
    if not {"sessionid", "ds_user_id"} <= names:
        raise Blocked("token_invalid", "Instagram did not keep the imported session cookies.")
    if not (page.url or "").startswith("http"):
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        try:
            page.goto(INSTAGRAM, wait_until="domcontentloaded", timeout=90000)
        except PlaywrightTimeout:
            raise Blocked("network_timeout", "Instagram did not load in time through this profile.") from None
        except PlaywrightError as error:
            text = str(error)
            if any(marker in text for marker in
                   ("ERR_TUNNEL", "ERR_PROXY", "ERR_NETWORK_CHANGED",
                    "ERR_CONNECTION_CLOSED", "ERR_CONNECTION_RESET")):
                raise Blocked("network_timeout", "Instagram did not load through a stable proxy connection.") from None
            raise
        page.wait_for_timeout(1500)
    path = urlsplit(page.url).path.casefold()
    lowered = body_text(page).casefold()
    challenge = (
        "/accounts/suspended" in path or "confirm you're human" in lowered
        or "confirm you are human" in lowered
        or "login_challenge" in path or "challenge" in path or "checkpoint" in path
        or any(marker in lowered for marker in CHALLENGE_MARKERS)
    )
    if challenge and hasattr(page, "bring_to_front"):
        # Only a challenge may take the shared focus mutex.
        try:
            focus_page(page)
        except Exception:
            pass
    if "/accounts/suspended" in path:
        raise Blocked("account_suspended", "Instagram suspended this account and asks for a human check.")
    if "/accounts/login" in path:
        raise Blocked("token_invalid", "Instagram sent the saved session back to the login form.")
    if "challenge" in path or "checkpoint" in path:
        raise Blocked("login_challenge", "Instagram requires a login challenge before this session continues.")
    if "confirm you're human" in lowered or "confirm you are human" in lowered:
        raise Blocked("account_suspended", "Instagram suspended this account and asks for a human check.")
    if any(marker in lowered for marker in CHALLENGE_MARKERS):
        raise Blocked("login_challenge", "Instagram asked for a login challenge instead of accepting the session.")
    return True


def import_identity(db, identity_id, account):
    run = ensure_run(db, identity_id)
    info = parse_token(account["token"])
    expected = info.handle or account.get("handle")
    if not expected:
        raise Blocked("token_format", "The token has no handle field; cannot verify the login.")
    config = load_config()
    with profile_browser(config, run["profile_id"]) as browser:
        context = single_context(browser)
        page = instagram_page(context)
        clear_instagram_cookies(context, page)
        context.add_cookies(cookie_payload(info.cookies))
        update_run(db, identity_id, stage="cookie_imported", reason=None)
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        try:
            page.goto(INSTAGRAM, wait_until="domcontentloaded", timeout=90000)
        except PlaywrightTimeout:
            raise Blocked("network_timeout", "Instagram did not load in time through this profile.") from None
        handle = confirm_login(context, page, expected, password=info.password, twofa=info.twofa)
        capture(page, identity_id, "ig-logged-in")
        update_run(db, identity_id, stage="ig_logged_in", handle=handle, reason=None)
        print(f"Identity {identity_id:04d}: Instagram session confirmed as @{handle}.", flush=True)
        return handle
