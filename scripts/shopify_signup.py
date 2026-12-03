"""Resume one human-assisted Shopify trial signup in its assigned GPM profile."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
import csv
from email.utils import getaddresses
from html import unescape
from importlib.util import find_spec
import json
import logging
import os
from pathlib import Path
import random
import re
import sqlite3
import sys
import threading
import time
from types import SimpleNamespace
from urllib.parse import urlsplit
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from check_connections import (
    CheckFailed, GMAIL_MESSAGES, NoRedirect, RECIPIENT_HEADERS, gmail_session,
    gpm_base_url, load_config,
)
from prepare_shopify_pilot import SIGNUP, gpm_request
from collabs_onboarding import (
    ScreenStalled, advance_setup, load_profile, match_step, step_data_ready, validate_profile,
)
from runtime_guard import (
    RECOVERY_LIMIT, STALL_SECONDS, RecoveryLadder, ScreenWatch, click_first, dismiss_overlay,
    headings as screen_headings,
)
from runtime_pool import focus_page, retry_locked
from corrected_identity_list import FINAL_COLUMNS, FINAL_IDENTITY_LIST, load_final_profile, read_rows


IDENTITY_DB = Path(".local/vela-identities.sqlite3")
IDENTITY_EXPORT = FINAL_IDENTITY_LIST.with_name("identity-export.csv")
SIGNUP_PATHS = {"/signup", "/free-trial"}
COLLABS_URL = "https://collabs.shopify.com/"
MAIL_STAGES = {"prefilled", "trial_click_pending", "trial_opened", "account_click_pending", "submitted"}
COLLABS_STAGES = {"trial_opened", "account_click_pending", "submitted", "email_found", "email_verify_pending", "verified"}
SHOPIFY_SENDER = "mailer@shopify.com"
COLLABS_RECOVERIES = 0
_RECOVERY_LOCK = threading.Lock()


def collabs_recoveries():
    with _RECOVERY_LOCK:
        return COLLABS_RECOVERIES


def reset_collabs_recoveries():
    global COLLABS_RECOVERIES
    with _RECOVERY_LOCK:
        COLLABS_RECOVERIES = 0


def _count_collabs_recovery():
    global COLLABS_RECOVERIES
    with _RECOVERY_LOCK:
        COLLABS_RECOVERIES += 1
VERIFICATION_SUBJECT = re.compile(r"\b(confirm|verify|verification)\b.{0,48}\b(e-?mail|address)\b|\bemail verification\b", re.I)

def export_identities(db, path):
    identities = read_rows(FINAL_IDENTITY_LIST, FINAL_COLUMNS)
    for fields in identities.values():
        fields[4] = "no"
    for row in db.execute("SELECT id, alias, profile_id FROM identity"):
        fields = identities.get(row["id"])
        if fields is None:
            continue
        if fields[1].strip() != row["alias"]:
            raise CheckFailed(f"Identity {row['id']:04d} has different aliases in the CSV and SQLite.")
        if row["profile_id"]:
            fields[4] = "yes"
    with path.open("x", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(FINAL_COLUMNS)
        writer.writerows(identities.values())


def signup_url(url):
    parsed = urlsplit(url)
    return (
        parsed.scheme == "https" and parsed.netloc == "www.shopify.com"
        and parsed.path.rstrip("/") in SIGNUP_PATHS
    )


def fill_alias(page, alias, allow_url=signup_url, timeout_ms=30000, previous_alias=None):
    if not allow_url(page.url):
        raise CheckFailed("The selected page is outside the allowed signup entry.")
    fields = page.locator("input[type=email]:visible")
    fields.first.wait_for(state="visible", timeout=timeout_ms)
    # Shopify's entry page can render a primary and a footer signup form.
    primary = page.locator("input[type=email]#ctaemail[name=ctaemail]:visible")
    field = primary if primary.count() else fields
    if not allow_url(page.url) or field.count() != 1:
        raise CheckFailed("Signup page changed or has multiple email fields. Review the browser.")
    if field.get_attribute("name", timeout=timeout_ms) == "ctaemail_btf":
        raise CheckFailed("Only the secondary signup field is available. Wait for the primary form and retry.")
    current = field.input_value(timeout=timeout_ms)
    if current and current not in {alias, previous_alias}:
        raise CheckFailed("The form already contains another address. Review it before continuing.")
    if current != alias:
        human_pause(page, 0.4, 0.9)
        field.click(timeout=timeout_ms)
        field.fill("", timeout=timeout_ms)
        # Typing with a small human delay avoids submitting while the entry
        # form's handlers are still being attached; instant fill was followed
        # by a bare 405 page in recent runs.
        field.type(alias, delay=random.randint(35, 85), timeout=timeout_ms)
        human_pause(page, 0.5, 1.1)
    if not allow_url(page.url) or field.input_value(timeout=timeout_ms) != alias:
        raise CheckFailed("The browser did not retain the assigned alias.")
    return field


def decline_marketing(page):
    label = re.compile(
        r"(?:receive|get|send me|subscribe to).{0,55}(?:marketing|promotional|offers)"
        r"|^(?:marketing|promotional) emails?$",
        re.I,
    )
    controls = page.get_by_role("checkbox", name=label)
    mandatory = False
    for control in controls.all():
        if not control.is_visible():
            continue
        if control.get_attribute("required") is not None or control.get_attribute("aria-required") == "true":
            mandatory = True
        elif control.is_checked():
            control.uncheck(timeout=5000)
    bundled = page.get_by_text(
        re.compile(r"you agree to receive (?:Shopify )?marketing emails", re.I)
    )
    return mandatory or any(not item.evaluate("(element) => !!element.closest('label')") for item in bundled.all() if item.is_visible())


def bring_entry_front(page):
    """Make the entry tab the active one.

    Chrome reports a background tab as ``document.visibilityState=hidden`` and
    never runs requestAnimationFrame there, so Playwright's "element is stable"
    check waits forever and a simple click times out. A profile reused after the
    Instagram stage keeps Instagram in front, which turned every retry into
    ``email_state``/click timeout on 0103-0107.
    """
    try:
        page.bring_to_front()
        page.wait_for_timeout(400)
    except Exception:  # noqa: BLE001 - a closed tab surfaces as the usual error
        pass


def get_signup_page(browser):
    pages = [page for context in browser.contexts for page in context.pages]
    tabs = [page for page in pages if signup_url(page.url)]
    if len(tabs) == 1:
        settle_entry_page(tabs[0])
        bring_entry_front(tabs[0])
        return tabs[0]
    if len(tabs) > 1:
        raise CheckFailed("Several Shopify signup tabs are open. Leave one entry tab for this attempt.")
    for page in pages:
        host = urlsplit(page.url).hostname or ""
        if host == "shopify.com" or host.endswith((".shopify.com", ".myshopify.com")):
            raise CheckFailed("A Shopify session is already open on a different page. Reconcile it before reopening signup.")
    if len(browser.contexts) != 1:
        raise CheckFailed("Cannot uniquely identify the Shopify browser context.")
    page = browser.contexts[0].new_page()
    page.goto(SIGNUP, wait_until="domcontentloaded", timeout=25000)
    settle_entry_page(page)
    return page


def start_profile(config, profile_id, attempts=3):
    """Start a GPM profile, releasing one finished browser on ProxyCheckFailed.

    Starts are serialized: a burst of new hard sessions is what the proxy
    rejects, not the individual profile.
    """
    from profile_queue import ensure_capacity, note_start
    from runtime_pool import profile_start_mutex

    ensure_capacity()
    base = gpm_base_url(config)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    mutex = profile_start_mutex()
    try:
        # Several chains can queue on this lock at once; one start plus a stop
        # from profile_queue can take a minute, so wait long enough for the
        # whole queue instead of failing the identity on contention.
        mutex.acquire(timeout=900)
    except Exception:
        raise CheckFailed("Another worker is starting a GPM profile; retry this identity shortly.") from None
    try:
        for attempt in range(attempts):
            try:
                # GPM's pre-open proxy check is a false negative on burst starts:
                # it reports ProxyCheckFailed while Evomi itself allows the
                # session (Evomi: no session/concurrency limits). The browser
                # still loads through the proxy, so a dead proxy surfaces as a
                # page/tunnel error and is handled there.
                start_url = f"{base}/profiles/start/{profile_id}"
                if os.environ.get("VELA_SKIP_PROXY_CHECK", "1") != "0":
                    start_url += "?skip_proxy_check=true"
                data = gpm_request(opener, start_url)
                try:
                    note_start(profile_id)
                except Exception:
                    pass
                return data
            except CheckFailed as error:
                if "rejected the proxy" not in str(error) or attempt == attempts - 1:
                    raise
                released = []
                try:
                    from contextlib import closing

                    from sp.state import connect_db
                    from sp_release import release_one

                    with closing(connect_db()) as db:
                        released = release_one(db)
                except Exception:
                    released = []
                time.sleep(25 if released else 40)
    finally:
        mutex.release()


@contextmanager
def gpm_browser(config, profile_id):
    if find_spec("playwright") is None:
        local_packages = Path(__file__).resolve().parent.parent / ".local" / "playwright-python"
        if (local_packages / "playwright").is_dir():
            sys.path.append(str(local_packages))
    try:
        from playwright.sync_api import Error, sync_playwright
    except ModuleNotFoundError:
        raise CheckFailed("Playwright is unavailable. Follow the installation command in docs/operations.md.") from None

    if not re.fullmatch(r"[A-Za-z0-9_-]+", profile_id):
        raise CheckFailed("Invalid assigned GPM profile ID.")
    base = gpm_base_url(config)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        data = start_profile(config, profile_id)
    except URLError as error:
        code = getattr(error.reason, "winerror", None) or getattr(error.reason, "errno", None)
        if code == 10013:
            raise CheckFailed("Local socket access denied (10013). Run the read-only troubleshooting preflight in the intended execution environment; do not retry signup yet.") from None
        raise CheckFailed(f"GPM Local API transport failed (code {code}). Check the service and execution environment before retrying.") from None
    if not isinstance(data, dict) or data.get("profile_id") != profile_id:
        raise CheckFailed("GPM could not confirm the assigned browser.")
    port = data.get("remote_debugging_port")
    if type(port) is not int or not 1 <= port <= 65535:
        raise CheckFailed("GPM did not provide a local browser debugging port.")
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.connect_over_cdp(
                f"http://127.0.0.1:{port}", timeout=12000, is_local=True, no_defaults=True,
            )
        except Error:
            raise CheckFailed("GPM reported a browser start, but Playwright could not attach over local CDP.") from None
        yield browser


def fill_in_gpm(config, profile_id, alias, previous_alias=None):
    with gpm_browser(config, profile_id) as browser:
        from playwright.sync_api import Error, TimeoutError

        try:
            page = trial_entry_page(browser, fresh=True)
            fill_alias(page, alias, previous_alias=previous_alias)
            return decline_marketing(page)
        except TimeoutError:
            # A cold entry page on a busy proxy can take longer than one wait.
            # Retry once from a fresh navigation before calling it a state issue.
            try:
                page.goto(SIGNUP, wait_until="domcontentloaded", timeout=40000)
                settle_entry_page(page)
                fill_alias(page, alias, previous_alias=previous_alias, timeout_ms=30000)
                return decline_marketing(page)
            except (TimeoutError, Error):
                raise CheckFailed("Shopify signup or its email field did not become ready in time. No signup was submitted.") from None
        except Error:
            raise CheckFailed("Playwright attached, but the signup page closed, changed or could not load.") from None


def official_host(url, hostname):
    parsed = urlsplit(url)
    return parsed.scheme == "https" and parsed.netloc == hostname


def shopify_admin_onboarding(url):
    return official_host(url, "admin.shopify.com") and urlsplit(url).path.startswith("/store/")


def shopify_account_created(url):
    """Account creation lands on store onboarding or its trial checkout, sometimes behind a check."""
    if not official_host(url, "admin.shopify.com"):
        return False
    path = urlsplit(url).path.rstrip("/")
    return path.startswith("/store/") or re.fullmatch(
        r"/signup/[0-9a-fA-F-]{8,}(?:/.*)?", path,
    ) is not None


ACCOUNT_PROFILE_PATH = re.compile(r"/accounts/\d+/personal")


def verified_account_profile(page, alias):
    """Shopify lands a valid verification link on the account profile page."""
    parsed = urlsplit(page.url)
    if parsed.scheme != "https" or parsed.netloc != "accounts.shopify.com" or not ACCOUNT_PROFILE_PATH.fullmatch(parsed.path):
        return False
    try:
        from playwright.sync_api import Error
    except ModuleNotFoundError:
        return False
    try:
        email = page.get_by_text(alias, exact=True)
        badge = page.get_by_text(re.compile(r"^verified$", re.I))
        return email.count() >= 1 and any(item.is_visible() for item in badge.all())
    except Error:
        return False


BOT_CHECK_MARKERS = (
    "your connection needs to be verified",
    "verifying your connection",
    "verify you are human",
    "checking your browser",
    "just a moment",
    "unusual traffic",
    "enable javascript and cookies to continue",
)


def is_bot_check_text(text):
    """Shopify's edge sometimes answers with a connection check instead of the page."""
    low = str(text or "").casefold()
    return any(marker in low for marker in BOT_CHECK_MARKERS)


def bot_check_page(page):
    """Challenge markup first; the phrase is only a secondary signal."""
    try:
        markers = page.locator(
            '#challenge-form, #cf-challenge-running, iframe[src*="challenges.cloudflare.com"]'
        ).count()
        if isinstance(markers, int) and markers:
            return True
    except Exception:
        pass
    try:
        return is_bot_check_text(page.locator("body").inner_text(timeout=2500))
    except Exception:
        return False


def settle_bot_check(page, timeout=60):
    """Wait out Shopify's connection check.

    The tab is focused once, never in a loop: a background tab throttles the
    challenge timers, and repeated foreground switches make several open
    profiles fight for focus.
    """
    if not bot_check_page(page):
        return True
    try:
        focus_page(page)
    except Exception:
        # A focus mutex timeout must not hide the challenge itself.
        pass
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        page.wait_for_timeout(2000)
        if not bot_check_page(page):
            return True
    return False


def _count(locator):
    try:
        value = locator.count()
        return value if isinstance(value, int) else None
    except Exception:
        return None


def _has_email_field(page):
    return _count(page.locator('input[type="email"]:visible'))


def human_pause(page, low=0.8, high=2.0):
    """A short randomized pause so the next action reads a hydrated page."""
    try:
        page.wait_for_timeout(int(random.uniform(low, high) * 1000))
    except Exception:
        pass


def settle_entry_page(page):
    """Let Shopify's entry form attach its handlers before typing or clicking.

    Clicking straight after ``domcontentloaded`` has produced a bare
    ``admin.shopify.com/signup`` "Method Not Allowed" page: the raw form was
    submitted before the page's own submit handler was ready. A short settle and
    network-idle wait (bounded, because analytics calls can stay open) removes
    that race without changing the form or endpoint.
    """
    human_pause(page, 1.2, 2.2)
    try:
        page.wait_for_load_state("networkidle", timeout=10000)
    except Exception:
        pass
    human_pause(page, 0.8, 1.6)


def signup_page_issue(page):
    """Recognize errors without recording URLs, page contents, or credentials.

    Host and path decide which screen this is; the heading and the absence of an
    email form confirm 405. The body phrase is only the final fallback.
    """
    if trial_tunnel_failed(page):
        return "proxy_tunnel_failed"
    if bot_check_page(page):
        return "connection_check"
    if not official_host(page.url, "admin.shopify.com"):
        return None
    if urlsplit(page.url).path.rstrip("/") != "/signup":
        return None
    heads = screen_headings(page)
    if any(re.search(r"method not allowed|^405\b", item, re.I) for item in heads):
        return "shopify_method_not_allowed"
    try:
        body = page.locator("body").inner_text(timeout=4000).strip().casefold()
    except Exception:
        body = ""
    if body == "method not allowed" and _has_email_field(page) in (None, 0):
        return "shopify_method_not_allowed"
    return None


def account_form_matches(page, alias):
    if not official_host(page.url, "accounts.shopify.com"):
        return False
    email = page.locator('input[type="email"]:visible')
    password = page.locator('input[type="password"][autocomplete="new-password"]:visible')
    return email.count() == 1 and password.count() == 1 and email.input_value(timeout=4000).casefold() == alias.casefold()


def wait_for_account_form(page, alias, timeout=8):
    """The Accounts tab can render before its fields; a mismatch is not final."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if account_form_matches(page, alias):
            return True
        try:
            page.wait_for_timeout(500)
        except Exception:
            break
    return account_form_matches(page, alias)


def trial_tunnel_failed(page):
    if urlsplit(page.url).scheme != "chrome-error":
        return False
    return page.locator("#main-frame-error").evaluate_all(
        "elements => elements.some(el => el.outerHTML.includes('ERR_TUNNEL_CONNECTION_FAILED'))"
    )


MAX_TRIAL_RETRIES = 2


def trial_retry_count(db, run):
    row = db.execute(
        "SELECT trial_retries FROM signup_run WHERE identity_id = ?", (run["identity_id"],)
    ).fetchone()
    return int(row["trial_retries"] or 0) if row is not None else 0


def unused_accounts_entry(page):
    """An empty email field with no password is Shopify's unused email entry, not an account."""
    if not official_host(page.url, "accounts.shopify.com"):
        return False
    if urlsplit(page.url).path.rstrip("/") != "/signup":
        return False
    email = page.locator('input[type="email"]:visible')
    password = page.locator('input[type="password"]:visible')
    if email.count() != 1 or password.count():
        return False
    try:
        return not email.input_value(timeout=3000).strip()
    except Exception:
        return False


def trial_entry_page(browser, fresh=False):
    """Reuse the entry tab; refresh a dead Shopify tab instead of opening another one."""
    pages = [page for context in browser.contexts for page in context.pages]
    entries = [page for page in pages if signup_url(page.url)]
    if len(entries) == 1 and not fresh:
        settle_entry_page(entries[0])
        bring_entry_front(entries[0])
        return entries[0]
    if len(entries) > 1:
        raise CheckFailed("Several Shopify signup tabs are open. Leave one entry tab for this attempt.")
    page = entries[0] if entries else None
    if page is None:
        for candidate in pages:
            host = urlsplit(candidate.url).hostname or ""
            if host == "shopify.com" or host.endswith(".shopify.com"):
                page = candidate
                break
    if page is None:
        page = browser.contexts[0].new_page()
    if fresh or not signup_url(page.url):
        # The old tab may be a 405/check page or hold a consumed form token;
        # a retry starts from a fresh entry form rather than reusing it.
        page.goto(SIGNUP, wait_until="domcontentloaded", timeout=40000)
        settle_entry_page(page)
    else:
        settle_entry_page(page)
    bring_entry_front(page)
    return page


def retry_trial(db, identity, run):
    """Resubmit the trial click only when the earlier attempt created nothing."""
    if run["stage"] != "trial_click_pending":
        raise CheckFailed("A trial retry only follows an unconfirmed trial click.")
    with gpm_browser(load_config(), identity["profile_id"]) as browser:
        pages = [page for context in browser.contexts for page in context.pages]
        challenged = [page for page in pages if bot_check_page(page)]
        if challenged:
            if not settle_bot_check(challenged[0]):
                raise CheckFailed("Shopify is still checking the connection. Rerun when the tab is clear.")
            pages = [page for context in browser.contexts for page in context.pages]
        if any(shopify_admin_onboarding(page.url) for page in pages):
            transition(db, run, "submitted")
            print("Shopify store onboarding is open; the account already exists. The button was not clicked again.")
            return
        accounts = [page for page in pages if official_host(page.url, "accounts.shopify.com")]
        if accounts:
            if len(accounts) == 1 and wait_for_account_form(accounts[0], run["alias"]):
                transition(db, run, "trial_opened")
                print("Shopify account form confirmed for the assigned email.")
                return
            if not (len(accounts) == 1 and unused_accounts_entry(accounts[0])):
                raise CheckFailed("A Shopify Accounts tab is open but does not match this identity. Reconcile before retrying.")
            print("The Accounts tab is an unused email entry; reopening the signup entry in the same tab.")
        if trial_retry_count(db, run) >= MAX_TRIAL_RETRIES:
            raise CheckFailed("The trial click stayed unconfirmed after the allowed retries. Reconcile this profile by hand.")
        # A 405 clears on its own. Waiting before a fresh form keeps the retry
        # out of the same rate window and avoids a burst of submits.
        time.sleep(random.uniform(25, 40))
        page = trial_entry_page(browser, fresh=True)
        with db:
            db.execute(
                "UPDATE signup_run SET trial_retries = trial_retries + 1, stage = 'prefilled', updated_at = ? "
                "WHERE identity_id = ?",
                (int(time.time()), run["identity_id"]),
            )
        run = current_run(db, run["identity_id"])[1]
        submit_trial_click(db, run, page, True)


def start_shopify_trial(db, identity, run, accept_bundled_marketing):
    with gpm_browser(load_config(), identity["profile_id"]) as browser:
        # A previous attempt may have left a 405/Admin tab open. Starting a
        # fresh entry form in that same tab is the recovery path; refusing on
        # any Shopify tab would strand every 405 retry.
        page = trial_entry_page(browser, fresh=True)
        submit_trial_click(db, run, page, accept_bundled_marketing)


def submit_trial_click(db, run, page, accept_bundled_marketing):
    """Fill the entry form, click Start for free once, and confirm the next screen."""
    from playwright.sync_api import Error, TimeoutError

    email = fill_alias(page, run["alias"])
    if decline_marketing(page) and not accept_bundled_marketing:
        raise CheckFailed("This trial button includes marketing opt-in.")
    agreement = re.compile(r"by (?:clicking|continuing|creating).{0,120}agree to.{0,100}(?:terms|agreement)", re.I)
    if page.get_by_text(agreement).count():
        raise CheckFailed("This screen asks to accept an agreement. Leave it for the account owner.")
    form = email.locator("xpath=ancestor::form[1]")
    button = form.get_by_role("button", name=re.compile(r"^start (?:for free|free trial)$", re.I)).filter(visible=True)
    if button.count() != 1 or not button.is_visible() or not signup_url(page.url):
        raise CheckFailed("Could not uniquely identify the Start for free button.")
    human_pause(page, 1.0, 2.0)
    try:
        button.hover(timeout=4000)
    except Error:
        pass
    human_pause(page, 0.3, 0.8)
    button.click(trial=True, timeout=8000)
    transition(db, run, "trial_click_pending")
    try:
        button.click(timeout=8000)
        page.wait_for_url(
            lambda url: any(official_host(url, host) for host in ("accounts.shopify.com", "admin.shopify.com"))
            or (official_host(url, "www.shopify.com") and not signup_url(url)),
            wait_until="domcontentloaded", timeout=20000,
        )
    except Error as error:
        if "net::ERR_TUNNEL_CONNECTION_FAILED" in str(error) or trial_tunnel_failed(page):
            raise CheckFailed("Chromium could not establish the proxy tunnel after the trial click (ERR_TUNNEL_CONNECTION_FAILED).") from None
        if isinstance(error, TimeoutError):
            print("Trial click pending. The next screen was not confirmed.")
            return
        raise
    if bot_check_page(page):
        if not settle_bot_check(page):
            print("Shopify is still checking the connection. The trial stays pending; rerun when the tab is clear.")
            return
        try:
            page.wait_for_url(shopify_account_created, timeout=15000, wait_until="domcontentloaded")
        except Error:
            pass
    issue = signup_page_issue(page)
    if issue:
        raise CheckFailed(f"Signup diagnostic: {issue}. Trial outcome is unconfirmed; reconcile the tab before retrying.")
    try:
        page.locator('input[type="password"][autocomplete="new-password"]:visible').first.wait_for(state="visible", timeout=15000)
    except TimeoutError:
        print("Trial click pending. Account form not confirmed; inspect the existing tab before retrying.")
        return
    if not account_form_matches(page, run["alias"]):
        raise CheckFailed("Account form does not match the assigned identity. Trial outcome remains pending.")
    transition(db, current_run(db, run["identity_id"])[1], "trial_opened")
    print("Shopify account form confirmed for the assigned email.")


def reconcile_trial(db, identity, run):
    with gpm_browser(load_config(), identity["profile_id"]) as browser:
        pages = [page for context in browser.contexts for page in context.pages]
        accounts = [page for page in pages if official_host(page.url, "accounts.shopify.com")]
        if len(accounts) == 1 and account_form_matches(accounts[0], run["alias"]):
            transition(db, run, "trial_opened")
            print("Shopify account form confirmed for the assigned email.")
            return
        issues = sorted({issue for page in pages if (issue := signup_page_issue(page))})
        if issues:
            print(f"Browser diagnostic: {', '.join(issues)}. No account form is open, so the retry path stays available.")
        if any(trial_tunnel_failed(page) for page in pages):
            raise CheckFailed("The browser is still on ERR_TUNNEL_CONNECTION_FAILED. Resume when Shopify's account form loads in this profile.")


def shopify_account_form(browser, alias, password):
    pages = [
        page for context in browser.contexts for page in context.pages
        if official_host(page.url, "accounts.shopify.com")
    ]
    if not pages:
        return None
    if len(pages) != 1:
        raise CheckFailed("Several Shopify account tabs are open. Cannot choose the account form safely.")
    page = pages[0]
    create = page.get_by_role("button", name=re.compile(r"^create (?:a |your |my |Shopify )?account$", re.I))
    field = page.locator('input[type="password"][autocomplete="new-password"]:visible')
    email = page.locator('input[type="email"]:visible')
    if create.count() != 1 or not create.is_visible() or field.count() != 1 or email.count() != 1:
        return None
    if email.input_value(timeout=4000).casefold() != alias.casefold():
        raise CheckFailed("The Shopify account form shows a different email.")
    if not password:
        raise CheckFailed("SHOPIFY_SHOP_PW is missing from .env.")
    existing = field.input_value(timeout=4000)
    if existing and existing != password:
        raise CheckFailed("The password field already contains a different value.")
    if not existing:
        # `fill()` sets the value without input events; Shopify's captcha-bound
        # submit button stays disabled. Typing fires the validation that enables
        # Create account, so use it on every path, including after a reload.
        field.click(timeout=5000)
        field.type(password, delay=random.randint(35, 65), timeout=20000)
    if field.input_value(timeout=4000) != password:
        raise CheckFailed("Shopify did not retain the configured password.")
    return page, create


def account_form_ready(page, create, browser, identity, config, notice):
    """Wait for Create account to enable; recover once by blurring or reloading the form."""
    from playwright.sync_api import TimeoutError, expect

    def enabled(timeout_ms):
        try:
            expect(create).to_be_enabled(timeout=timeout_ms)
            return True
        except AssertionError:
            return False

    if enabled(15000):
        return page, create
    field = page.locator('input[type="password"][autocomplete="new-password"]:visible')
    if field.count() == 1:
        try:
            field.click(timeout=4000)
            page.keyboard.press("Tab")
        except TimeoutError:
            pass
        page.wait_for_timeout(1500)
    if enabled(20000):
        return page, create
    # Shopify can keep Create account disabled until the password field sees real
    # typing; fill() alone leaves the button inert on some profiles.
    password = config.get("SHOPIFY_SHOP_PW")
    if password and field.count() == 1:
        try:
            field.first.click(timeout=4000)
            field.first.fill("", timeout=4000)
            field.first.type(password, delay=30, timeout=15000)
            page.keyboard.press("Tab")
        except TimeoutError:
            pass
        page.wait_for_timeout(1500)
        if enabled(15000):
            return page, create
    page.reload(wait_until="domcontentloaded", timeout=25000)
    form = shopify_account_form(browser, identity["alias"], config.get("SHOPIFY_SHOP_PW"))
    if form is None:
        raise CheckFailed("Shopify kept Create account disabled and the form did not survive a reload. Reconcile this profile.")
    page, create = form
    if not any(item.is_visible() for item in page.get_by_text(notice).all()):
        raise CheckFailed("The Shopify account notice no longer matches the approved screen after a reload.")
    if not enabled(20000):
        raise CheckFailed("Shopify has not enabled Create account after a reload. Check for a pending verification or form error.")
    return page, create


def create_shopify_account(db, identity, run, config):
    with gpm_browser(config, identity["profile_id"]) as browser:
        from playwright.sync_api import TimeoutError, expect

        form = shopify_account_form(browser, identity["alias"], config.get("SHOPIFY_SHOP_PW"))
        if form is None:
            for context in browser.contexts:
                for page in context.pages:
                    issue = signup_page_issue(page)
                    if issue:
                        raise CheckFailed(f"Signup diagnostic: {issue}. Saved trial checkpoint is not proof of a valid account form; inspect before retrying.")
            raise CheckFailed("No matching new Shopify account form is ready.")
        page, create = form
        notice = re.compile(
            r"By clicking create account, you agree to the Terms and Privacy Policy, "
            r"and to receive marketing emails from Shopify\. Unsubscribe anytime\.",
            re.I,
        )
        if not any(item.is_visible() for item in page.get_by_text(notice).all()):
            raise CheckFailed("The Shopify account notice no longer matches the approved screen.")
        page, create = account_form_ready(page, create, browser, identity, config, notice)
        # Shopify can place its own signup control over the accessible
        # button to run the normal challenge flow. Click the visible control.
        interactive_signup = page.locator("form.signup-form signup-button.captcha__submit:visible")
        point = create.evaluate("""(button) => {
            const rect = button.getBoundingClientRect();
            const x = rect.x + rect.width / 2, y = rect.y + rect.height / 2;
            const hit = document.elementFromPoint(x, y);
            return hit?.closest('form.signup-form signup-button.captcha__submit') ? {x, y} : null;
        }""") if interactive_signup.count() == 1 else None
        if point is None:
            try:
                create.click(trial=True, timeout=8000)
            except TimeoutError:
                raise CheckFailed("Shopify's Create account control is not ready for an ordinary click.") from None
        elif not create.is_enabled():
            raise CheckFailed("The Shopify Create account button is disabled.")
        transition(db, run, "account_click_pending")
        clicked = True
        try:
            if point is None:
                create.click(timeout=8000)
            else:
                # The web component is the actual pointer target; its own
                # handlers and any resulting challenge remain in the flow.
                if not interactive_signup.evaluate("""(element, point) => {
                    const hit = document.elementFromPoint(point.x, point.y);
                    return hit === element || element.contains(hit);
                }""", point):
                    raise CheckFailed("Shopify's Create account control moved before the click.")
                page.mouse.click(point["x"], point["y"])
        except TimeoutError:
            # A click that navigates the page surfaces as a timeout. Read the page
            # Shopify opened before deciding anything; never submit twice.
            clicked = False
        try:
            page.wait_for_url(
                shopify_account_created,
                timeout=18000, wait_until="domcontentloaded",
            )
        except TimeoutError:
            if not shopify_account_created(page.url):
                print("Create account was attempted. Inspect the browser or mailbox before retrying.")
                return
        if not clicked:
            print("Create account navigated while the click was still settling; the result was read from the page.")
        # The first admin response can be a Cloudflare check. It clears on its
        # own and then continues to the trial checkout or the store.
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            if shopify_admin_onboarding(page.url) or "/subscribe/" in urlsplit(page.url).path:
                break
            if not bot_check_page(page) and page.title() not in {"Just a moment...", "Verifying your connection..."}:
                break
            page.wait_for_timeout(2000)
        if not (shopify_admin_onboarding(page.url) or "/subscribe/" in urlsplit(page.url).path):
            print("Create account reached Shopify, but the admin page is unconfirmed. Inspect the browser before retrying.")
            return
        transition(db, current_run(db, run["identity_id"])[1], "submitted")
        print("Shopify opened store onboarding after account creation.")


PASSKEY_PATH = "/enroll-passkeys"


def passkey_prompt(page):
    return official_host(page.url, "accounts.shopify.com") and urlsplit(page.url).path.rstrip("/") == PASSKEY_PATH


def dismiss_passkey(page):
    """Shopify offers a passkey after signup and after account selection; skip it."""
    if not passkey_prompt(page):
        return False
    from playwright.sync_api import TimeoutError

    not_now = page.get_by_role("button", name=re.compile(r"^not now$", re.I))
    try:
        if not_now.count() == 1 and not_now.is_visible() and not_now.is_enabled():
            not_now.evaluate("el => el.click()")
            return True
    except TimeoutError:
        return False
    return False


def collabs_shell_blank(page):
    """A white Collabs shell has no content beyond its skip link."""
    if not official_host(page.url, "collabs.shopify.com"):
        return False
    if urlsplit(page.url).path.rstrip("/") not in ("", "/"):
        return False
    try:
        from playwright.sync_api import Error
    except ModuleNotFoundError:
        return False
    try:
        text = re.sub(r"\s+", " ", page.locator("body").inner_text(timeout=2000)).strip().casefold()
    except Error:
        return False
    return text in {"", "skip to content"}


def collabs_login(browser, alias, profile_data=None, account_pending=False, recorder=None):
    from playwright.sync_api import TimeoutError

    if len(browser.contexts) != 1:
        raise CheckFailed("Cannot uniquely identify the browser context for Collabs.")
    context = browser.contexts[0]
    entries = [page for page in context.pages if official_host(page.url, "collabs.shopify.com")]
    if len(entries) > 1:
        raise CheckFailed("Several Collabs tabs are open. Reuse the intended session before retrying.")
    accounts = [page for page in context.pages if official_host(page.url, "accounts.shopify.com")]
    choosers = [
        page for page in accounts if page.get_by_text("to continue to Shopify Collabs", exact=True).first.is_visible()
    ]
    if len(choosers) > 1:
        raise CheckFailed("Several Shopify Collabs account choosers are open.")
    # A passkey prompt or profile tab left over from account creation is not a
    # Collabs session, and must not stop this attempt from opening its own tab.
    if account_pending and not entries and not choosers and not any(
        shopify_admin_onboarding(page.url) for page in context.pages
    ):
        return False
    page = choosers[0] if choosers else entries[0] if entries else context.new_page()
    if not entries and not choosers:
        from playwright.sync_api import Error as PlaywrightError

        try:
            page.goto(COLLABS_URL, wait_until="domcontentloaded", timeout=25000)
        except PlaywrightError as error:
            if "ERR_TUNNEL" in str(error) or "ERR_PROXY" in str(error):
                raise CheckFailed(
                    "Collabs did not load through the proxy tunnel (ERR_TUNNEL_CONNECTION_FAILED)."
                ) from None
            raise CheckFailed("The Collabs tab could not load; reuse the existing tab before retrying.") from None
    try:
        if advance_setup(page, profile_data, recorder):
            return True
    except CheckFailed:
        pass
    if official_host(page.url, "collabs.shopify.com"):
        step, _ = match_step(page)
        if step is not None and not step_data_ready(step, profile_data):
            return False
        sign_in = page.get_by_role(
            "button", name=re.compile(r"^(log[ -]?in|sign[ -]?in|continue) with shopify$", re.I),
        ).or_(page.get_by_role(
            "link", name=re.compile(r"^(log[ -]?in|sign[ -]?in|continue) with shopify$", re.I),
        ))
        try:
            sign_in.first.wait_for(state="visible", timeout=8000)
        except TimeoutError:
            pass
        options = [item for item in sign_in.all() if item.is_visible()]
        if len(options) == 1 and official_host(page.url, "collabs.shopify.com"):
            options[0].evaluate("el => el.click()")

    # Use only an account choice tied to this tab and the exact verified alias.
    watch = ScreenWatch(STALL_SECONDS)
    ladder = RecoveryLadder(RECOVERY_LIMIT)
    last_error = None
    choice_clicked = False
    reload_after = time.monotonic() + 8
    reloaded = False
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        try:
            if advance_setup(page, profile_data, recorder):
                return True
        except CheckFailed as error:
            last_error = error
        if dismiss_passkey(page):
            page.wait_for_timeout(500)
            continue
        if not reloaded and time.monotonic() > reload_after and collabs_shell_blank(page):
            # A white Collabs shell usually finishes loading after one reload.
            page.reload(wait_until="domcontentloaded", timeout=30000)
            reloaded = True
            watch.observe(("reloaded", time.monotonic()))
            continue
        step, _ = match_step(page)
        if step is not None and not step_data_ready(step, profile_data):
            return False
        parsed = urlsplit(page.url)
        key = (step or "auth", parsed.netloc, parsed.path)
        stalled = watch.observe(key)
        if stalled >= STALL_SECONDS:
            if ladder.take("dismiss"):
                _count_collabs_recovery()
                print(f"Collabs recovery: dismissing the overlay on {key[0]}.", flush=True)
                dismiss_overlay(page)
                last_error = None
                continue
            if ladder.take("reclick"):
                _count_collabs_recovery()
                print(f"Collabs recovery: clicking the primary action on {key[0]}.", flush=True)
                click_first(page, (
                    "Next", "Continue", "Log in with Shopify", "Continue with Shopify",
                    "Sign in with Shopify", "Sounds good",
                ))
                last_error = None
                continue
            raise ScreenStalled(key[0], last_error)
        auth_pages = [
            candidate for candidate in context.pages
            if official_host(candidate.url, "accounts.shopify.com")
            and (candidate == page or candidate.opener() == page)
        ]
        if len(auth_pages) == 1 and not choice_clicked:
            account = auth_pages[0]
            option = account.get_by_role("button", name=alias, exact=True).or_(
                account.get_by_role("link", name=alias, exact=True)
            )
            if not option.count() and account.get_by_text("to continue to Shopify Collabs", exact=True).first.is_visible():
                label = account.get_by_text(alias, exact=True)
                if label.count() == 1 and label.is_visible():
                    option = label.locator(
                        "xpath=ancestor-or-self::*[self::a or self::button or @role='button'][1]",
                    )
            if option.count() == 1 and option.is_visible():
                option.evaluate("el => el.click()")
                choice_clicked = True
                page.wait_for_timeout(500)
                continue
        # Account selection, if available, is rendered after redirection.
        try:
            page.get_by_role("heading", name=re.compile("connect your social accounts", re.I)).first.wait_for(
                state="visible", timeout=1000,
            )
        except TimeoutError:
            continue
    try:
        page.get_by_role("heading", name=re.compile("connect your social accounts", re.I)).first.wait_for(
            state="visible", timeout=8000,
        )
    except TimeoutError:
        pass
    return advance_setup(page, profile_data, recorder)


def current_run(db, identity_id):
    identity = db.execute("SELECT alias, profile_id FROM identity WHERE id = ?", (identity_id,)).fetchone()
    if identity is None or not identity["profile_id"]:
        raise CheckFailed("This identity has no assigned GPM profile.")
    db.execute("""
        CREATE TABLE IF NOT EXISTS signup_run (
            identity_id INTEGER PRIMARY KEY REFERENCES identity(id),
            alias TEXT NOT NULL,
            profile_id TEXT NOT NULL UNIQUE,
            stage TEXT NOT NULL,
            started_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            message_id TEXT UNIQUE,
            trial_retries INTEGER NOT NULL DEFAULT 0
        )
    """)
    columns = {column[1] for column in db.execute("PRAGMA table_info(signup_run)")}
    if "trial_retries" not in columns:
        with db:
            db.execute("ALTER TABLE signup_run ADD COLUMN trial_retries INTEGER NOT NULL DEFAULT 0")
    row = db.execute("SELECT * FROM signup_run WHERE identity_id = ?", (identity_id,)).fetchone()
    if row is not None and (row["alias"], row["profile_id"]) != (identity["alias"], identity["profile_id"]):
        raise CheckFailed("The assigned alias or profile changed. Reconcile this signup before continuing.")
    return identity, row


def transition(db, run, stage, message_id=None):
    def write():
        with db:
            updated = db.execute(
                """UPDATE signup_run
                   SET stage = ?, updated_at = ?, message_id = COALESCE(?, message_id)
                   WHERE identity_id = ? AND stage = ?""",
                (stage, int(time.time()), message_id, run["identity_id"], run["stage"]),
            )
        return updated.rowcount

    if retry_locked(write) != 1:
        raise CheckFailed("Signup changed in another process. Read its status before continuing.")


def collabs_progress(db, identity_id):
    db.execute("""
        CREATE TABLE IF NOT EXISTS collabs_run (
            identity_id INTEGER PRIMARY KEY REFERENCES identity(id),
            alias TEXT NOT NULL,
            profile_id TEXT NOT NULL UNIQUE,
            profile_data TEXT,
            stage TEXT NOT NULL DEFAULT 'not_started'
        )
    """)
    return db.execute("SELECT * FROM collabs_run WHERE identity_id = ?", (identity_id,)).fetchone()


def ensure_collabs_progress(db, identity_id, identity):
    row = collabs_progress(db, identity_id)
    if row is None:
        with db:
            db.execute(
                "INSERT OR IGNORE INTO collabs_run (identity_id, alias, profile_id) VALUES (?, ?, ?)",
                (identity_id, identity["alias"], identity["profile_id"]),
            )
        row = collabs_progress(db, identity_id)
    if (row["alias"], row["profile_id"]) != (identity["alias"], identity["profile_id"]):
        raise CheckFailed("The Collabs data belongs to a different alias or browser profile.")
    return row


def collabs_profile_data(identity_id, identity, setup):
    alias = identity["alias"]
    if FINAL_IDENTITY_LIST.is_file():
        return load_final_profile(FINAL_IDENTITY_LIST, identity_id, alias)
    if setup["profile_data"]:
        return validate_profile(json.loads(setup["profile_data"]), alias)
    raise CheckFailed("Provide data/final_identity_list.csv with the verified identity fields.")


class GmailRetry(Exception):
    def __init__(self, seconds):
        self.seconds = seconds


def gmail_get(session, deadline, url, **params):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise GmailRetry(0)
    response = session.get(url, params=params, timeout=min(8, remaining), allow_redirects=False)
    if response.status_code in {429, 500, 502, 503, 504}:
        delay = response.headers.get("Retry-After", "")
        raise GmailRetry(int(delay) if delay.isascii() and delay.isdigit() and len(delay) <= 9 else 0)
    if response.status_code != 200:
        raise CheckFailed(f"Gmail search returned HTTP {response.status_code}. Review the connection.")
    return response.json()


def verification_candidates(session, deadline, alias, started_at):
    listing = gmail_get(
        session, deadline, GMAIL_MESSAGES,
        q=f"after:{started_at - 1} from:{SHOPIFY_SENDER}", maxResults=50,
    )
    if listing.get("nextPageToken"):
        raise CheckFailed("Too many recent Shopify messages. Reconcile this attempt in Gmail.")
    matches = set()
    for item in listing.get("messages", []):
        message_id = item["id"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", message_id):
            raise CheckFailed("Gmail returned an unexpected message identifier.")
        message = gmail_get(
            session, deadline, f"{GMAIL_MESSAGES}/{message_id}",
            format="metadata", metadataHeaders=["From", "Subject", *RECIPIENT_HEADERS],
        )
        if int(message["internalDate"]) < started_at * 1000:
            continue
        headers = {}
        for header in message.get("payload", {}).get("headers", []):
            headers.setdefault(header["name"].casefold(), []).append(header["value"])
        senders = getaddresses(headers.get("from", []))
        recipients = getaddresses([
            value for name in RECIPIENT_HEADERS for value in headers.get(name.casefold(), [])
        ])
        subjects = headers.get("subject", [])
        if (
            len(senders) == 1 and senders[0][1].casefold() == SHOPIFY_SENDER
            and any(address.casefold() == alias.casefold() for _, address in recipients)
            and len(subjects) == 1 and VERIFICATION_SUBJECT.search(subjects[0])
        ):
            matches.add(message_id)
    return matches


def wait_for_email(session, alias, started_at, seconds):
    from requests.exceptions import ConnectionError, Timeout

    deadline = time.monotonic() + seconds
    pause = 2
    while time.monotonic() < deadline:
        retry_after = 0
        try:
            matches = verification_candidates(session, deadline, alias, started_at)
        except GmailRetry as error:
            retry_after = error.seconds
        except (ConnectionError, Timeout):
            pass
        else:
            if len(matches) > 1:
                raise CheckFailed("Several verification emails match. Review them in Gmail before proceeding.")
            if matches:
                return matches.pop()
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(remaining, max(pause, retry_after)))
        pause = min(pause * 2, 20)
    return None


def find_verification_email(config, alias, started_at, seconds):
    with gmail_session(config) as session:
        return wait_for_email(session, alias, started_at, seconds)


def message_text(payload):
    if payload.get("mimeType") in {"text/plain", "text/html"}:
        content = payload.get("body", {}).get("data")
        if content:
            yield base64.urlsafe_b64decode(content + "=" * (-len(content) % 4)).decode("utf-8", errors="replace")
    for part in payload.get("parts", []):
        yield from message_text(part)


def verification_link(message, alias, started_at):
    payload = message.get("payload", {})
    headers = {}
    for header in payload.get("headers", []):
        headers.setdefault(header["name"].casefold(), []).append(header["value"])
    mx_results = [
        value for value in headers.get("authentication-results", [])
        if re.match(r"^\s*mx\.google\.com\s*;", value, re.I)
    ]
    authenticated = len(mx_results) == 1 and re.search(
        r"\bdmarc=pass\b[^;]*\bheader\.from=shopify\.com\b", mx_results[0], re.I,
    )
    senders = getaddresses(headers.get("from", []))
    recipients = getaddresses([
        value for name in RECIPIENT_HEADERS for value in headers.get(name.casefold(), [])
    ])
    if (
        not authenticated or len(senders) != 1 or senders[0][1].casefold() != SHOPIFY_SENDER
        or not any(address.casefold() == alias.casefold() for _, address in recipients)
        or int(message["internalDate"]) < started_at * 1000
    ):
        raise CheckFailed("The verification message did not pass the sender, recipient and time checks.")
    urls = set()
    for body in message_text(payload):
        for link in re.findall(r"https://[^\s\"'<>]+", unescape(body)):
            url = urlsplit(link)
            if (
                official_host(link, "accounts.shopify.com")
                and re.fullmatch(r"/email-verifications/[A-Za-z0-9._~%/-]+", url.path)
                and not url.fragment and not url.query
            ):
                urls.add(link)
    if len(urls) != 1:
        raise CheckFailed("Could not identify one direct Shopify email verification link.")
    return urls.pop()


def verify_shopify_email(db, identity, run):
    config = load_config()
    message_id = run["message_id"]
    if not isinstance(message_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", message_id):
        raise CheckFailed("An assigned verification message is required.")
    with gmail_session(config) as session:
        message = gmail_get(session, time.monotonic() + 12, f"{GMAIL_MESSAGES}/{message_id}", format="full")
    url = verification_link(message, run["alias"], run["started_at"])
    with gpm_browser(config, identity["profile_id"]) as browser:
        from playwright.sync_api import Error

        if len(browser.contexts) != 1:
            raise CheckFailed("Cannot uniquely identify the browser context for email verification.")
        tab = browser.contexts[0].new_page()
        transition(db, run, "email_verify_pending")
        verified = False
        try:
            tab.goto(url, wait_until="domcontentloaded", timeout=15000)
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                if verified_account_profile(tab, run["alias"]):
                    verified = True
                    break
                success = tab.get_by_text(
                    re.compile(r"^(?:your )?email(?: address)? (?:has been |is now )?verified[.!]?$", re.I),
                )
                if success.count() and success.first.is_visible():
                    verified = True
                    break
                if not official_host(tab.url, "accounts.shopify.com"):
                    break
                tab.wait_for_timeout(500)
            if verified and not official_host(tab.url, "accounts.shopify.com"):
                raise CheckFailed("Email verification did not end on the expected Shopify origin.")
        except Error:
            verified = False
        if not verified:
            print("Opened Shopify verification once; the result needs reconciliation.")
            return
        transition(db, current_run(db, run["identity_id"])[1], "verified")
        print("Shopify confirmed email verification.")


def save_mail_result(db, run, message_id):
    if message_id is None:
        print(f"No matching email yet. Shopify stays {run['stage']}; rerun to resume the mailbox wait.")
        return
    current = current_run(db, run["identity_id"])[1]
    if current["stage"] in MAIL_STAGES and current["started_at"] == run["started_at"]:
        transition(db, current, "email_found", message_id)
        print("One verification candidate matched. Verify it in the assigned profile.")


def collabs_recorder(identity_id):
    """Write the labels actually chosen to local evidence, never to the DB."""
    from runtime_guard import write_json_evidence
    from sp.config import EVIDENCE_DIR

    folder = EVIDENCE_DIR / f"{identity_id:04d}"

    def record(payload):
        write_json_evidence(folder, f"collabs-{payload.get('step', 'selection')}", payload)

    return record


def run_action(db, args):
    identity, run = current_run(db, args.identity)
    stage = run["stage"] if run else "ready_to_fill"
    if args.action == "status":
        print(f"Signup stage: {stage}.")
        setup = collabs_progress(db, args.identity)
        print(f"Collabs stage: {setup['stage'] if setup else 'not_started'}.")
        return
    if args.action == "diagnose":
        print(f"Signup stage: {stage}.")
        setup = collabs_progress(db, args.identity)
        print(f"Collabs stage: {setup['stage'] if setup else 'not_started'}.")
        with gpm_browser(load_config(), identity["profile_id"]) as browser:
            pages = [page for context in browser.contexts for page in context.pages]
            issues = {issue for page in pages if (issue := signup_page_issue(page))}
            matched = sum(account_form_matches(page, identity["alias"]) for page in pages)
            if issues:
                for issue in sorted(issues):
                    print(f"Browser diagnostic: {issue}.")
                print("Keep the current profile and reconcile the outcome before another signup submission.")
            elif matched == 1:
                print("Browser diagnostic: matching Shopify account form is visible.")
            else:
                print("Browser diagnostic: no unique matching account form or recognized error.")
        return
    if args.action == "set-collabs-profile":
        data = load_profile(args.file, identity["alias"])
        ensure_collabs_progress(db, args.identity, identity)
        with db:
            db.execute(
                "UPDATE collabs_run SET profile_data = ? WHERE identity_id = ?",
                (json.dumps(data, ensure_ascii=False), args.identity),
            )
        print("Collabs onboarding data saved for the assigned identity, alias and profile.")
        return
    if args.action == "prefill":
        if stage not in {"ready_to_fill", "prefilled"}:
            raise CheckFailed("Signup has progressed beyond prefill. Use status to resume.")
        now = int(time.time())
        prior = None
        if run is not None and stage == "ready_to_fill":
            prior = db.execute("SELECT previous_alias FROM identity WHERE id = ?", (args.identity,)).fetchone()[0]
        bundled_marketing = fill_in_gpm(load_config(), identity["profile_id"], identity["alias"], prior)
        if run is None:
            with db:
                db.execute(
                    "INSERT INTO signup_run (identity_id, alias, profile_id, stage, started_at, updated_at, message_id) "
                    "VALUES (?, ?, ?, 'prefilled', ?, ?, NULL)",
                    (args.identity, identity["alias"], identity["profile_id"], now, int(time.time())),
                )
        elif stage == "ready_to_fill":
            with db:
                db.execute(
                    """UPDATE signup_run SET stage = 'prefilled', started_at = ?, updated_at = ?
                       WHERE identity_id = ? AND stage = 'ready_to_fill' AND alias = ?""",
                    (now, int(time.time()), args.identity, identity["alias"]),
                )
        if bundled_marketing:
            print("Email filled. This signup button also opts in to marketing; left unsubmitted.")
        else:
            print("Email filled. Optional marketing left off.")
        return
    if args.action == "wait-email":
        if stage == "email_found":
            print("A candidate was already recorded. Review and verify it in the same profile.")
            return
        if stage not in MAIL_STAGES:
            raise CheckFailed("Prepare the assigned signup tab before waiting for email.")
        message_id = find_verification_email(load_config(), run["alias"], run["started_at"], args.seconds)
        save_mail_result(db, run, message_id)
        return
    if args.action == "start-trial":
        if stage != "prefilled":
            raise CheckFailed("Start the trial only from prefilled. Use status to resume an existing attempt.")
        start_shopify_trial(db, identity, run, args.accept_bundled_marketing)
        return
    if args.action == "retry-trial":
        retry_trial(db, identity, run)
        return
    if args.action == "prefill-account":
        if stage != "trial_opened":
            raise CheckFailed("Open the trial before preparing the Shopify account form.")
        config = load_config()
        with gpm_browser(config, identity["profile_id"]) as browser:
            if shopify_account_form(browser, identity["alias"], config.get("SHOPIFY_SHOP_PW")):
                print("Shopify account form is ready; the password was filled without logging it.")
            else:
                print("No matching new Shopify account form is ready.")
        return
    if args.action == "create-account":
        if stage != "trial_opened":
            raise CheckFailed("Account creation is only available from trial_opened. Reconcile an existing attempt first.")
        create_shopify_account(db, identity, run, load_config())
        return
    if args.action == "reconcile-account":
        # `trial_opened` is included because a click can navigate to the trial
        # checkout and the process can die before the checkpoint is advanced.
        if stage not in {"account_click_pending", "trial_opened"}:
            return
        with gpm_browser(load_config(), identity["profile_id"]) as browser:
            reached = any(
                shopify_account_created(page.url)
                for context in browser.contexts for page in context.pages
            )
            form_ready = shopify_account_form(
                browser, identity["alias"], load_config().get("SHOPIFY_SHOP_PW"),
            ) is not None
        if reached:
            transition(db, run, "submitted")
            print("Shopify store onboarding confirmed. The account creation button was not clicked again.")
        elif form_ready:
            print("Create account is still pending and the matching form is open. Rerun with retry-account.")
        else:
            print("Create account is still pending. Inspect the browser and mailbox before retrying.")
        return
    if args.action == "retry-account":
        if stage != "account_click_pending":
            raise CheckFailed("A retry only follows an unconfirmed Create account attempt.")
        with gpm_browser(load_config(), identity["profile_id"]) as browser:
            if any(
                shopify_account_created(page.url)
                for context in browser.contexts for page in context.pages
            ):
                transition(db, run, "submitted")
                print("The Shopify account already exists; the trial checkout or store onboarding is open.")
                return
            if shopify_account_form(browser, identity["alias"], load_config().get("SHOPIFY_SHOP_PW")) is None:
                raise CheckFailed("The matching Shopify account form is no longer open. Reconcile the tab before retrying.")
        transition(db, run, "trial_opened")
        identity, run = current_run(db, args.identity)
        create_shopify_account(db, identity, run, load_config())
        return
    if args.action == "verify-email":
        if stage == "email_verify_pending" and getattr(args, "reopen", False):
            pass
        elif stage != "email_found":
            raise CheckFailed("Email verification requires a matched message; use --reopen to retry a link opened once.")
        verify_shopify_email(db, identity, run)
        return
    if args.action == "collabs":
        setup = ensure_collabs_progress(db, args.identity, identity)
        if stage == "waiting_social" or setup["stage"] == "waiting_social":
            print("Collabs stage: waiting_social.")
            return
        if stage not in COLLABS_STAGES:
            raise CheckFailed("Open the Shopify trial before continuing to Collabs.")
        profile_data = collabs_profile_data(args.identity, identity, setup)
        with gpm_browser(load_config(), identity["profile_id"]) as browser:
            reached = collabs_login(
                browser, identity["alias"], profile_data,
                account_pending=stage in {"trial_opened", "account_click_pending"},
                recorder=collabs_recorder(args.identity),
            )
            if not reached:
                steps = [
                    match_step(page)[0] for context in browser.contexts for page in context.pages
                    if official_host(page.url, "collabs.shopify.com")
                ]
                observed = [step for step in steps if step is not None]
                if len(observed) == 1:
                    with db:
                        db.execute(
                            "UPDATE collabs_run SET stage = ? WHERE identity_id = ?",
                            (f"onboarding_{observed[0]}", args.identity),
                        )
                    print(f"Collabs is at {observed[0]}.")
                    if observed[0] in {"date_of_birth", "country"} and not step_data_ready(observed[0], profile_data):
                        print("Update the assigned row in final_identity_list.csv with the creator's date of birth and country.")
                    if observed[0] == "values" and not profile_data["skip_values"]:
                        print("Values is waiting for a selection because skip_values is set to no.")
                else:
                    print("Collabs social screen not reached. The browser may still need Shopify account or onboarding information.")
                return
        with db:
            db.execute("UPDATE collabs_run SET stage = 'waiting_social' WHERE identity_id = ?", (args.identity,))
        print("Collabs stage: waiting_social.")
        return
    if args.action == "social":
        if stage not in COLLABS_STAGES and stage != "waiting_social":
            raise CheckFailed("Open the Shopify trial before recording the social screen.")
        ensure_collabs_progress(db, args.identity, identity)
        with db:
            db.execute("UPDATE collabs_run SET stage = 'waiting_social' WHERE identity_id = ?", (args.identity,))
        print("Collabs stage: waiting_social.")
        return
    checkpoints = {
        "submitted": ({"prefilled", "trial_opened", "account_click_pending"}, "submitted"),
        "verified": ({"email_found", "email_verify_pending"}, "verified"),
    }
    before, after = checkpoints[args.action]
    if stage == after:
        print(f"Signup stage: {after}.")
        return
    if stage not in before:
        raise CheckFailed("That checkpoint does not follow the saved signup stage.")
    transition(db, run, after)
    print(f"Signup stage: {after}.")


def resume_signup(db, identity_id, seconds, accept_bundled_marketing=False, create_account=False):
    _, run = current_run(db, identity_id)
    stage = run["stage"] if run else "ready_to_fill"
    if stage == "ready_to_fill":
        run_action(db, SimpleNamespace(action="prefill", identity=identity_id))
    _, run = current_run(db, identity_id)
    if run["stage"] == "trial_click_pending":
        identity, _ = current_run(db, identity_id)
        reconcile_trial(db, identity, run)
        _, run = current_run(db, identity_id)
    if run["stage"] == "prefilled" and accept_bundled_marketing:
        run_action(db, SimpleNamespace(action="start-trial", identity=identity_id, accept_bundled_marketing=True))
        _, run = current_run(db, identity_id)
    if run["stage"] == "trial_click_pending":
        print("Trial click outcome is still unconfirmed. The runner reconciles it with retry-trial before any new submission.")
        return
    stage = run["stage"]
    if stage == "trial_opened":
        action = "create-account" if create_account else "prefill-account"
        run_action(db, SimpleNamespace(action=action, identity=identity_id))
        _, run = current_run(db, identity_id)
        stage = run["stage"]
    if stage == "account_click_pending":
        run_action(db, SimpleNamespace(action="reconcile-account", identity=identity_id))
        _, run = current_run(db, identity_id)
        stage = run["stage"]
        if stage == "account_click_pending":
            print("Create account is still pending. Review the form and mailbox, then use retry-account.")
            return
    already_opened = stage == "email_verify_pending" and bool(run["message_id"])
    if stage in MAIL_STAGES and not already_opened:
        print("Watching for Shopify verification mail for the assigned alias.", flush=True)
        with ThreadPoolExecutor(max_workers=1) as pool:
            mail = pool.submit(find_verification_email, load_config(), run["alias"], run["started_at"], seconds)
            try:
                if stage in COLLABS_STAGES:
                    run_action(db, SimpleNamespace(action="collabs", identity=identity_id))
            finally:
                save_mail_result(db, run, mail.result())
    else:
        if already_opened:
            print("Verification was already opened once. Confirm the account profile before reopening the link.", flush=True)
        if stage in COLLABS_STAGES:
            run_action(db, SimpleNamespace(action="collabs", identity=identity_id))
        elif not already_opened:
            print(f"Signup stage: {stage}.")
    if current_run(db, identity_id)[1]["stage"] == "email_found":
        run_action(db, SimpleNamespace(action="verify-email", identity=identity_id))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    output = actions.add_parser("export")
    output.add_argument("file", type=Path, nargs="?", default=IDENTITY_EXPORT)
    for action in ("run", "prefill", "start-trial", "retry-trial", "prefill-account", "create-account", "retry-account", "submitted", "wait-email", "verify-email", "verified", "collabs", "diagnose",
                   "social", "status", "set-collabs-profile"):
        command = actions.add_parser(action)
        command.add_argument("--identity", type=int, default=1)
        if action in {"run", "wait-email"}:
            command.add_argument("--seconds", type=int, choices=range(1, 601), default=120, metavar="1..600")
        if action in {"start-trial", "run"}:
            command.add_argument("--accept-bundled-marketing", action="store_true")
        if action == "verify-email":
            command.add_argument("--reopen", action="store_true", help="retry a link that was already opened once")
        if action == "run":
            command.add_argument("--create-account", action="store_true")
        if action == "set-collabs-profile":
            command.add_argument("file", type=Path)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        mode = "ro" if args.action == "export" else "rw"
        with closing(sqlite3.connect(f"{IDENTITY_DB.resolve().as_uri()}?mode={mode}", uri=True)) as db:
            db.row_factory = sqlite3.Row
            if args.action == "export":
                try:
                    export_identities(db, args.file)
                except FileExistsError:
                    raise CheckFailed(f"{args.file.name} already exists. Use a new export path.") from None
                print(f"Identity CSV exported to {args.file.name}.")
            elif args.action == "run":
                resume_signup(db, args.identity, args.seconds, args.accept_bundled_marketing, args.create_account)
            else:
                run_action(db, args)
    except CheckFailed as error:
        print(f"Signup: {error}")
    except (Exception, KeyboardInterrupt) as error:
        print(f"Signup paused ({type(error).__name__}). Review the browser and status before retrying.")
    else:
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
