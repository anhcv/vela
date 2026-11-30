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
from .token import cookie_payload, parse_token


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


def confirm_login(context, page, expected):
    names = {cookie["name"] for cookie in context.cookies(INSTAGRAM)}
    if not {"sessionid", "ds_user_id"} <= names:
        raise Blocked("token_invalid", "Instagram did not keep the imported session cookies.")
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    try:
        page.goto(f"{INSTAGRAM}{expected}/", wait_until="domcontentloaded", timeout=90000)
    except PlaywrightTimeout:
        raise Blocked("network_timeout", "Instagram did not load the profile in time.") from None
    page.wait_for_timeout(3000)
    login_field = page.locator('input[name="username"]:visible')
    if "/accounts/login" in page.url or login_field.count():
        raise Blocked("token_invalid", "Instagram redirected the imported session back to the login form.")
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
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        try:
            page.goto(INSTAGRAM, wait_until="domcontentloaded", timeout=90000)
        except PlaywrightTimeout:
            raise Blocked("network_timeout", "Instagram did not load in time through this profile.") from None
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
        handle = confirm_login(context, page, expected)
        capture(page, identity_id, "ig-logged-in")
        update_run(db, identity_id, stage="ig_logged_in", handle=handle, reason=None)
        print(f"Identity {identity_id:04d}: Instagram session confirmed as @{handle}.", flush=True)
        return handle
