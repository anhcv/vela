"""Record signup navigation metadata without submitting the Shopify form."""

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import logging
import re
import sqlite3
from urllib.parse import urljoin, urlsplit

from shopify_signup import (
    IDENTITY_DB, SIGNUP, CheckFailed, account_form_matches, collabs_progress,
    current_run, gpm_browser, load_config, shopify_admin_onboarding, signup_url,
    trial_tunnel_failed,
)


ROUTES = {
    "www.shopify.com": {"/signup", "/free-trial"},
    "admin.shopify.com": {"/signup"},
    "accounts.shopify.com": {"/signup", "/select", "/oauth/authorize", "/login"},
}
METHODS = {"GET", "HEAD", "POST", "PUT", "DELETE", "CONNECT", "OPTIONS", "TRACE", "PATCH"}
VIETNAM_TIME = timezone(timedelta(hours=7))


def shopify_route(url, base=None):
    try:
        parts = urlsplit(urljoin(base, url) if base else url)
    except ValueError:
        return None
    if parts.scheme != "https" or parts.netloc not in ROUTES:
        return None
    path = parts.path.rstrip("/") or "/"
    if parts.netloc == "admin.shopify.com" and path.startswith("/store/"):
        path = "/store/{store}"
    elif path not in ROUTES[parts.netloc]:
        path = "/{other}"
    return parts.netloc + path


def emit(identity, event, **fields):
    print(json.dumps({
        "time": datetime.now(VIETNAM_TIME).isoformat(timespec="seconds"),
        "identity": f"{identity:04d}",
        "event": event,
        **fields,
    }), flush=True)


def navigation_response(identity, response):
    request = response.request
    route = shopify_route(request.url)
    if not request.is_navigation_request() or route is None:
        return
    location = response.header_value("location")
    ray = response.header_value("cf-ray") or ""
    emit(
        identity, "navigation_response", route=route, status=response.status,
        method=request.method if request.method in METHODS else "other",
        redirected_from=shopify_route(request.redirected_from.url) if request.redirected_from else None,
        location=shopify_route(location, base=request.url) if location else None,
        allow=[method for field in (response.header_value("allow") or "").split(",")
               if (method := field.strip()) in METHODS],
        cloudflare_challenge=response.header_value("cf-mitigated") == "challenge",
        cf_ray=ray if re.fullmatch(r"[0-9a-fA-F]{16}-[A-Z]{3}", ray) else None,
    )


def navigation_failure(identity, request):
    route = shopify_route(request.url)
    if not request.is_navigation_request() or route is None:
        return
    error = request.failure or ""
    emit(identity, "navigation_failure", route=route,
         method=request.method if request.method in METHODS else "other",
         error=error if re.fullmatch(r"net::ERR_[A-Z0-9_]+", error) else "other")


def page_snapshot(identity, page, alias, phase):
    route = shopify_route(page.url)
    if route is None:
        if trial_tunnel_failed(page):
            emit(identity, "screen", phase=phase, screen="proxy_tunnel_failed")
            return False
        emit(identity, "screen", phase=phase, screen="other_tab")
        return False
    nav = page.evaluate("""() => {
        const entry = performance.getEntriesByType('navigation')[0];
        return {status: Number.isInteger(entry?.responseStatus) && entry.responseStatus > 0
                        ? entry.responseStatus : null,
                type: ['navigate', 'reload', 'back_forward', 'prerender'].includes(entry?.type)
                      ? entry.type : null,
                redirects: Number.isInteger(entry?.redirectCount) ? entry.redirectCount : null};
    }""")
    screen = "shopify_page"
    blocks_open_entry = False
    if route == "admin.shopify.com/signup":
        body = page.locator("body").inner_text(timeout=5000).strip().casefold()
        if body == "your connection needs to be verified before you can proceed":
            screen = "connection_verification_required"
            blocks_open_entry = True
        elif body == "method not allowed":
            screen = "shopify_method_not_allowed"
    elif shopify_admin_onboarding(page.url):
        screen = "store_onboarding"
        blocks_open_entry = True
    elif route.startswith("accounts.shopify.com/"):
        screen = "matching_account_form" if account_form_matches(page, alias) else "accounts_page"
        blocks_open_entry = True
    elif signup_url(page.url):
        screen = "public_signup"
    emit(identity, "screen", phase=phase, route=route, screen=screen,
         status=nav["status"], navigation_type=nav["type"], redirect_count=nav["redirects"])
    return blocks_open_entry


def observe(db, config, identity_id, seconds, open_entry):
    identity, run = current_run(db, identity_id)
    collabs = collabs_progress(db, identity_id)
    emit(identity_id, "checkpoint", shopify=run["stage"] if run else "ready_to_fill",
         collabs=collabs["stage"] if collabs else "not_started")
    with gpm_browser(config, identity["profile_id"]) as browser:
        for context in browser.contexts:
            context.on("response", lambda response: navigation_response(identity_id, response))
            context.on("requestfailed", lambda request: navigation_failure(identity_id, request))
        pages = [page for context in browser.contexts for page in context.pages]
        blocks_open_entry = [page_snapshot(identity_id, page, identity["alias"], "before") for page in pages]
        if open_entry and not any(blocks_open_entry) and not any(signup_url(page.url) for page in pages):
            if len(browser.contexts) != 1:
                raise CheckFailed("Cannot uniquely identify the browser context.")
            page = browser.contexts[0].new_page()
            page.goto(SIGNUP, wait_until="domcontentloaded", timeout=25000)
            pages.append(page)
        if seconds:
            if not pages:
                raise CheckFailed("No existing tab is available to observe.")
            pages[-1].wait_for_timeout(seconds * 1000)
        if open_entry or seconds:
            for context in browser.contexts:
                for page in context.pages:
                    page_snapshot(identity_id, page, identity["alias"], "after")
    emit(identity_id, "finished")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, action="append", required=True)
    parser.add_argument("--open-entry", action="store_true", help="open the public signup page when appropriate")
    parser.add_argument("--seconds", type=int, choices=range(601), default=0, metavar="0..600")
    args = parser.parse_args()
    if any(identity < 1 for identity in args.identity):
        parser.error("--identity must be a positive integer")
    logging.disable(logging.CRITICAL)
    result = 0
    with closing(sqlite3.connect(IDENTITY_DB.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        config = load_config()
        for identity in args.identity:
            try:
                observe(db, config, identity, args.seconds, args.open_entry)
            except Exception as error:
                emit(identity, "observation_error", error_type=type(error).__name__)
                result = 1
    return result


if __name__ == "__main__":
    raise SystemExit(main())
