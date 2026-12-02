"""GPM profile start, CDP attach and small page helpers."""

from contextlib import contextmanager
import time
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

from check_connections import CheckFailed, NoRedirect, gpm_base_url, load_config
from prepare_shopify_pilot import gpm_request
from shopify_signup import gpm_browser, official_host, start_profile as start_gpm_profile

from .config import COLLABS_HOST, EVIDENCE_ROOT


def start_profile(config, profile_id, attempts=3):
    """Reuse the engine start path so proxy failures release a finished profile."""
    return start_gpm_profile(config, profile_id, attempts=attempts)


@contextmanager


def profile_browser(config, profile_id):
    start_profile(config, profile_id)
    with gpm_browser(config, profile_id) as browser:
        yield browser


def single_context(browser):
    if len(browser.contexts) != 1:
        raise CheckFailed("Cannot uniquely identify the browser context for Instagram.")
    return browser.contexts[0]


def instagram_page(context):
    pages = [page for page in context.pages if (urlsplit(page.url).hostname or "").endswith("instagram.com")]
    if pages:
        return pages[-1]
    return context.new_page()


def collabs_page(context):
    """Prefer the furthest Collabs tab; stale onboarding tabs are common.

    Background tabs may not render text, so the URL path decides first.
    """
    pages = [page for page in context.pages if official_host(page.url, COLLABS_HOST)]
    if not pages:
        return None
    for page in pages:
        if "waitlist" in urlsplit(page.url).path.casefold():
            return page
    for page in pages:
        if urlsplit(page.url).path.casefold().rstrip("/").endswith("/socials"):
            return page
    for page in pages:
        if "connect your social accounts" in body_text(page, timeout=2500).casefold():
            return page
    return pages[-1]


def body_text(page, timeout=4000):
    try:
        return page.locator("body").inner_text(timeout=timeout)
    except Exception:
        return ""


def capture(page, identity_id, label):
    folder = EVIDENCE_ROOT / f"{identity_id:04d}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{time.strftime('%Y%m%dT%H%M%S')}-{label}.png"
    try:
        page.screenshot(path=str(path), full_page=False, timeout=15000)
    except Exception:
        return None
    return path


def clear_instagram_cookies(context, page):
    """Delete every Instagram cookie before a new token import.

    Playwright's filtered clear_cookies is fast and does not need CDP calls that
    can hang on a half-closed page. Cover host-only and domain-wide variants.
    """
    for domain in (".instagram.com", "instagram.com", "www.instagram.com"):
        try:
            context.clear_cookies(domain=domain)
        except Exception:
            continue
    remaining = [cookie for cookie in context.cookies("https://www.instagram.com")
                 if "instagram.com" in (cookie.get("domain") or "").casefold()]
    if remaining:
        # A host-only cookie can survive a domain filter; delete by exact name.
        for cookie in remaining:
            try:
                context.clear_cookies(name=cookie["name"], domain=cookie["domain"],
                                      path=cookie.get("path") or "/")
            except Exception:
                continue


def wait_for_collabs(page, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        text = body_text(page).strip()
        low = text.casefold()
        if text and ("set up collabs" in low or "connect your social" in low
                     or "meet the requirements" in low or "log in" in low or "sign in" in low):
            return True
        page.wait_for_timeout(1000)
    return False
