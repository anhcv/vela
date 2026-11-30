"""Read-only screen classification and evidence capture for one profile."""

from datetime import datetime
import re
from urllib.parse import urlsplit

from check_connections import CheckFailed
from collabs_onboarding import is_social_step, match_step
import shopify_signup as engine

from .config import EVIDENCE_DIR
from .state import status


def safe_path(path):
    path = re.sub(r"/\d+/", "/<id>/", path)
    path = re.sub(r"/email-verifications/[^/]+", "/email-verifications/<token>", path)
    return path


def _screen(page, alias):
    issue = engine.signup_page_issue(page)
    if issue:
        return issue
    parsed = urlsplit(page.url)
    if engine.passkey_prompt(page):
        return "passkey_prompt"
    if engine.shopify_admin_onboarding(page.url):
        return "store_onboarding"
    if engine.verified_account_profile(page, alias):
        return "email_verified_profile"
    if engine.account_form_matches(page, alias):
        return "account_form"
    if parsed.netloc == "accounts.shopify.com":
        return "accounts_page"
    if parsed.netloc == "collabs.shopify.com":
        if is_social_step(page):
            return "collabs_social"
        step, _ = match_step(page)
        return f"collabs_{step}" if step else "collabs_page"
    if parsed.netloc == "admin.shopify.com" and "/subscribe/" in parsed.path:
        return "trial_checkout"
    return "other"


def inspect_identity(db, identity_id, screenshots=True):
    row = db.execute("SELECT alias, profile_id FROM identity WHERE id = ?", (identity_id,)).fetchone()
    if row is None or not row["profile_id"]:
        raise CheckFailed("This identity has no assigned GPM profile.")
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    folder = EVIDENCE_DIR / f"{identity_id:04d}"
    tabs = []
    with engine.gpm_browser(engine.load_config(), row["profile_id"]) as browser:
        pages = [page for context in browser.contexts for page in context.pages]
        for index, page in enumerate(pages, start=1):
            parsed = urlsplit(page.url)
            screens = []
            try:
                screens.append(_screen(page, row["alias"]))
            except Exception:
                screens.append("unreadable")
            shot = None
            if screenshots:
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / f"{stamp}-tab{index}.png"
                try:
                    page.screenshot(path=str(path), timeout=8000)
                    shot = str(path)
                except Exception:
                    shot = None
            tabs.append({
                "tab": index,
                "host": parsed.netloc,
                "path": safe_path(parsed.path),
                "screen": screens[0],
                "screenshot": shot,
            })
        body = status(db, identity_id)
    return {"identity_id": identity_id, "tabs": tabs, **body}
