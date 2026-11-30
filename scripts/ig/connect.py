"""Drive the official Collabs/Instagram connect screens."""

import re
import time
from urllib.parse import urlsplit

from check_connections import CheckFailed, load_config
from collabs_onboarding import advance_setup, match_step
from corrected_identity_list import FINAL_IDENTITY_LIST, load_final_profile
from shopify_signup import official_host

from .browser import body_text, capture, collabs_page, profile_browser, single_context, wait_for_collabs
from .config import COLLABS_HOST
from .state import Blocked, ensure_run, identity_categories, update_run
from .token import parse_token


CATEGORY_BY_CONTENT = {
    "beauty": ("Health/beauty",),
    "fashion": ("Shopping & retail",),
    "food & drink": ("Food & Drink", "Grocery Store"),
    "technology": ("Science & Tech", "Tech", "Computers & Internet Website"),
    "home & living": ("Home decor", "Home & Garden Website", "Home & Garden Store"),
}
CATEGORY_FALLBACK = ("Personal blog", "Product/service", "Art")
CATEGORY_CHROME = {"back", "done", "messages", "cancel", "continue"}


def category_choices(categories):
    for label in categories:
        hit = CATEGORY_BY_CONTENT.get((label or "").strip().casefold())
        if hit:
            return hit
    return CATEGORY_FALLBACK


def js_click(locator, timeout=8000):
    """Instagram lays a transparent SVG over the page, so pointer clicks time out."""
    from playwright.sync_api import Error as PlaywrightError

    try:
        locator.wait_for(state="visible", timeout=timeout)
        locator.evaluate("el => el.click()")
        return True
    except PlaywrightError:
        return False


def click_button(page, name, exact=True, timeout=8000, js=False):
    from playwright.sync_api import Error as PlaywrightError

    pattern = re.compile(f"^{re.escape(name)}$", re.I) if exact else re.compile(re.escape(name), re.I)
    for role in ("button", "link"):
        matches = page.get_by_role(role, name=pattern).filter(visible=True)
        if matches.count():
            target = matches.first
            try:
                if not target.is_enabled():
                    continue
                if js:
                    target.evaluate("el => el.click()")
                else:
                    target.click(timeout=timeout)
                return True
            except PlaywrightError:
                continue
    return False


def social_ready(page):
    heading = page.get_by_role("heading", name=re.compile(r"^connect your social accounts\.?$", re.I))
    return heading.count() == 1 and heading.first.is_visible()


def wait_connected(page, handle, timeout=90):
    deadline = time.monotonic() + timeout
    wanted = "@" + handle.casefold()
    while time.monotonic() < deadline:
        text = body_text(page).casefold()
        if "connected" in text and wanted in text:
            return True
        page.wait_for_timeout(1500)
    return False


def instagram_connect_button(page):
    """The Collabs row label is visually hidden, so match the row container text."""
    candidates = page.get_by_role("button", name=re.compile(r"^connect$", re.I))
    for number in range(candidates.count()):
        button = candidates.nth(number)
        row = button.evaluate(
            "el => (el.closest('div')?.innerText || '').replace(/\\s+/g, ' ').trim().toLowerCase()"
        )
        if row.startswith("instagram"):
            return button
    return None


def pending_instagram_tab(context):
    """Resume a conversion tab left open by an interrupted run."""
    parked = []
    candidates = []
    for page in context.pages:
        parsed = urlsplit(page.url)
        host = parsed.hostname or ""
        if not host.endswith("instagram.com"):
            continue
        if "/accounts/suspended" in parsed.path:
            # A tab left over from a retired account cannot be advanced.
            parked.append(page)
            continue
        if "convert_to_professional" in parsed.path or "consent" in parsed.path:
            candidates.append(page)
    for page in parked:
        try:
            page.goto("about:blank", wait_until="domcontentloaded", timeout=15000)
        except Exception:
            pass
    for page in candidates:
        if body_text(page, timeout=2500).strip():
            return page
    return candidates[0] if candidates else None


def ensure_social(page, identity_id, alias):
    if social_ready(page):
        return True
    deadline = time.monotonic() + 20
    step = None
    while time.monotonic() < deadline:
        if social_ready(page):
            return True
        step, _ = match_step(page)
        if step is not None:
            break
        page.wait_for_timeout(1000)
    if step is None:
        return False
    data = load_final_profile(FINAL_IDENTITY_LIST, identity_id, alias)
    print(f"Identity {identity_id:04d}: resuming Collabs onboarding at {step}.", flush=True)
    for attempt in range(2):
        try:
            if advance_setup(page, data):
                return True
        except CheckFailed:
            if attempt:
                raise
            page.wait_for_timeout(1500)
    return social_ready(page)


def start_connect(context, page, handle):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    deadline = time.monotonic() + 15
    button = None
    while time.monotonic() < deadline:
        text = body_text(page).casefold()
        if "connected" in text and ("@" + handle.casefold()) in text:
            return None
        button = instagram_connect_button(page)
        if button is not None:
            break
        page.wait_for_timeout(1000)
    if button is None:
        raise Blocked("connect_button_missing", "The Instagram row has no Connect button.")
    try:
        with context.expect_page(timeout=8000) as popup:
            button.click(timeout=10000)
        ig = popup.value
    except PlaywrightTimeout:
        ig = page
    ig.bring_to_front()
    try:
        ig.wait_for_load_state("domcontentloaded", timeout=30000)
    except PlaywrightTimeout:
        pass
    return ig


def detect_instagram_screen(low):
    if "is requesting access to" in low:
        return "consent"
    # The professional-profile dialog floats above the category screen, so it wins.
    if "switch to a professional profile" in low or "switch to a professional account" in low:
        return "switch"
    if "change to professional profile" in low or "change to professional account" in low:
        return "change"
    if "which best describes you" in low:
        return "choose_type"
    if "flexible profile controls" in low or "simplified messaging" in low:
        return "creator_benefits"
    if "allow the use of cookies by instagram" in low or "we use cookies and similar technologies" in low:
        return "cookie_consent"
    if "select a category" in low:
        return "category"
    if "connect to facebook" in low:
        return "facebook"
    if "creator profile is ready" in low or "creator account is ready" in low:
        return "ready"
    if "add profile photo" in low or "complete your profile" in low:
        return "profile_prompt"
    return None


def advance_instagram(ig, identity_id, categories, on_stage=None):
    deadline = time.monotonic() + 300
    taken = set()
    attempts = {}
    announced = None
    blank_since = None
    reloads = 0
    while time.monotonic() < deadline:
        if ig.is_closed():
            return
        host = urlsplit(ig.url).hostname or ""
        if host.endswith(COLLABS_HOST):
            return
        text = body_text(ig)
        low = text.casefold()
        if not text.strip():
            if blank_since is None:
                blank_since = time.monotonic()
            elif time.monotonic() - blank_since > 20 and reloads < 3:
                reloads += 1
                blank_since = None
                url = ig.url
                print(f"Identity {identity_id:04d}: reloading a blank Instagram tab.", flush=True)
                try:
                    if reloads < 2:
                        ig.reload(wait_until="domcontentloaded", timeout=60000)
                    else:
                        # A fresh tab renders pages this tab gave up on.
                        ig = ig.context.new_page()
                        ig.goto(url, wait_until="domcontentloaded", timeout=60000)
                except Exception:
                    pass
            ig.wait_for_timeout(1000)
            continue
        blank_since = None
        screen = detect_instagram_screen(low)
        if screen is None:
            ig.wait_for_timeout(1200)
            continue
        if screen != announced:
            print(f"Identity {identity_id:04d}: Instagram screen {screen}.", flush=True)
            announced = screen
        attempts[screen] = attempts.get(screen, 0) + 1
        if attempts[screen] == 3 and reloads < 2 and screen in {"switch", "change", "category"}:
            # The conversion page sometimes keeps a stale dialog in the DOM.
            # One reload replays the flow from a clean page, including the
            # cookie prompt that follows it.
            reloads += 1
            attempts[screen] = 0
            print(f"Identity {identity_id:04d}: reloading the Instagram conversion page.", flush=True)
            try:
                ig.reload(wait_until="domcontentloaded", timeout=60000)
            except Exception:
                pass
        if attempts[screen] > 4:
            raise Blocked("ui_changed", f"The Instagram screen '{screen}' did not advance.")
        if screen == "consent":
            if "consent" not in taken:
                capture(ig, identity_id, "ig-consent")
                taken.add("consent")
                if on_stage:
                    on_stage("ig_professional")
            if "granted" not in taken:
                grant_access(ig)
                taken.add("granted")
                if on_stage:
                    on_stage("oauth_allowed")
            elif attempts[screen] == 3:
                # A first Allow that did not take is retried once, not in a loop.
                grant_access(ig)
        elif screen == "change":
            if "change" not in taken:
                capture(ig, identity_id, "ig-change-professional")
                taken.add("change")
            click_button(ig, "Change", js=True) or _retry_click(ig, "Change", js=True)
        elif screen == "choose_type":
            choose_creator(ig)
        elif screen == "creator_benefits":
            if "benefits" not in taken:
                capture(ig, identity_id, "ig-creator-benefits")
                taken.add("benefits")
            click_button(ig, "Next", js=True) or _retry_click(ig, "Next", js=True)
        elif screen == "cookie_consent":
            if "cookies" not in taken:
                taken.add("cookies")
            for name in ("Decline optional cookies", "Allow all cookies"):
                if click_button(ig, name, exact=False, js=True):
                    break
        elif screen == "category":
            choose_category(ig, categories, identity_id)
            taken.add("category")
        elif screen == "switch":
            action = next((name for name in ("Continue", "Switch", "OK") if visible_button(ig, name)), None)
            if action is None:
                # The dialog copy came from the category screen underneath it, so
                # finish that step instead of clicking a control that is not there.
                choose_category(ig, categories, identity_id)
                taken.add("category")
            else:
                click_button(ig, action, js=True) or _retry_click(ig, action, js=True)
        elif screen == "facebook":
            if "facebook" not in taken:
                capture(ig, identity_id, "ig-connect-facebook")
                taken.add("facebook")
            click_button(ig, "Not now", js=True) or _retry_click(ig, "Not now", js=True)
        elif screen == "ready":
            capture(ig, identity_id, "ig-professional-ready")
            click_button(ig, "Done", js=True) or _retry_click(ig, "Done", js=True)
        elif screen == "profile_prompt":
            capture(ig, identity_id, "ig-profile-prompt")
            click_button(ig, "Next", js=True) or click_button(ig, "Skip", js=True) or click_button(ig, "Done", js=True)
        ig.wait_for_timeout(2500)
    raise Blocked("ui_changed", "The Instagram onboarding did not reach the consent screen.")


def visible_button(page, name):
    button = page.get_by_role("button", name=re.compile(f"^{re.escape(name)}$", re.I)).filter(visible=True)
    return button.count() > 0


def _retry_click(page, name, js=False):
    pattern = re.compile(f"^{re.escape(name)}$", re.I)
    for _ in range(3):
        if click_button(page, name, js=js):
            return True
        # The first click may have navigated already; a missing button is success.
        if not page.get_by_role("button", name=pattern).filter(visible=True).count():
            return True
        page.wait_for_timeout(1500)
    raise Blocked("ui_changed", f"The Instagram screen has no usable {name} button.")


def choose_creator(page):
    card = page.get_by_text("Creator", exact=True)
    if card.count():
        js_click(card.first)
    click_button(page, "Next", js=True) or _retry_click(page, "Next", js=True)


def category_option(page, label):
    # String matching keeps labels like "Science/tech" out of the regex parser.
    option = page.get_by_role("button", name=label, exact=True)
    if not option.count():
        option = page.get_by_text(label, exact=True)
    return option


CATEGORY_CHROME = {"back", "done", "messages", "cancel", "continue"}


def choose_category(page, categories, identity_id):
    """Pick the best match, then any reasonable category, then anything shown."""
    from playwright.sync_api import Error as PlaywrightError

    field = page.get_by_placeholder(re.compile("search", re.I))

    def search(value):
        if not field.count():
            return
        try:
            field.first.fill(value, timeout=5000)
            page.wait_for_timeout(1500)
        except PlaywrightError:
            pass

    def select(label):
        option = category_option(page, label)
        if not option.count() or not js_click(option.first):
            return False
        page.wait_for_timeout(900)
        capture(page, identity_id, "ig-category")
        print(f"Identity {identity_id:04d}: Instagram category {label}.", flush=True)
        if detect_instagram_screen(body_text(page).casefold()) == "switch":
            return True
        click_button(page, "Done", js=True)
        return True

    for label in (*categories, *CATEGORY_FALLBACK):
        search("")
        if select(label):
            return label
        search(re.split(r"[\s&/]+", label)[0])
        if select(label):
            return label

    search("")
    for number in range(page.get_by_role("button").count()):
        button = page.get_by_role("button").nth(number)
        try:
            name = button.inner_text().strip()
        except PlaywrightError:
            continue
        if not name or name.casefold() in CATEGORY_CHROME:
            continue
        if js_click(button):
            page.wait_for_timeout(800)
            capture(page, identity_id, "ig-category")
            print(f"Identity {identity_id:04d}: Instagram category {name} (fallback).", flush=True)
            if detect_instagram_screen(body_text(page).casefold()) != "switch":
                click_button(page, "Done", js=True)
            return name
    click_button(page, "Done", js=True)
    print(f"Identity {identity_id:04d}: no Instagram category matched; skipping.", flush=True)
    return None


def grant_access(page):
    from playwright.sync_api import Error as PlaywrightError

    # The consent page has two variants: a styled switch and a plain checkbox.
    boxes = page.get_by_role("checkbox")
    for number in range(min(boxes.count(), 4)):
        box = boxes.nth(number)
        try:
            label = box.evaluate(
                "el => (el.labels?.[0]?.innerText || el.getAttribute('aria-label') || '')"
            ).casefold()
            if "required" in label and not box.is_checked():
                box.evaluate("el => el.click()")
                page.wait_for_timeout(400)
        except PlaywrightError:
            continue
    switches = page.get_by_role("switch")
    for number in range(min(switches.count(), 4)):
        switch = switches.nth(number)
        try:
            if (switch.get_attribute("aria-checked") or "").casefold() == "false":
                switch.evaluate("el => el.click()")
                page.wait_for_timeout(600)
        except PlaywrightError:
            continue
    if not click_button(page, "Allow", js=True):
        raise Blocked("ui_changed", "The Instagram consent screen has no Allow button.")
    page.wait_for_timeout(2500)
    if detect_instagram_screen(body_text(page).casefold()) == "consent":
        # The first click did not leave the screen; nudge the required toggle and
        # click Allow once more through the pointer.
        for toggle in page.locator('[role="switch"]').all():
            try:
                if (toggle.get_attribute("aria-checked") or "").casefold() == "false":
                    toggle.evaluate("el => el.click()")
                    page.wait_for_timeout(400)
            except Exception:
                continue
        allow = page.get_by_role("button", name=re.compile("^allow$", re.I)).filter(visible=True)
        if allow.count():
            try:
                box = allow.first.bounding_box()
                if box:
                    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            except Exception:
                pass


def finish_onboarding(page, identity_id, db=None):
    if not click_button(page, "Next"):
        raise Blocked("ui_changed", "The connected social screen has no Next button.")
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        text = body_text(page).casefold()
        if "community guidelines" in text:
            break
        page.wait_for_timeout(1200)
    else:
        raise Blocked("ui_changed", "The community guidelines screen did not appear.")
    capture(page, identity_id, "collabs-guidelines")
    if not click_button(page, "Sounds good"):
        raise Blocked("ui_changed", "The community guidelines screen has no Sounds good button.")
    if db is not None:
        update_run(db, identity_id, stage="guidelines_done", reason=None)
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        text = body_text(page).casefold()
        if "meet the requirements" in text:
            return
        if "waitlist" in (urlsplit(page.url).path or "").casefold():
            return
        page.wait_for_timeout(1500)
    raise Blocked("unexpected_final_screen", "Collabs did not show the expected waitlist screen.")


def inspect_identity(db, identity_id):
    """Attach read-only: list tabs and the screen each one is showing."""
    run = ensure_run(db, identity_id)
    config = load_config()
    with profile_browser(config, run["profile_id"]) as browser:
        context = single_context(browser)
        for page in context.pages:
            parsed = urlsplit(page.url)
            host = parsed.hostname or ""
            label = ""
            text = body_text(page, timeout=2500).casefold()
            if host.endswith(COLLABS_HOST):
                if social_ready(page):
                    label = "collabs-social"
                elif "meet the requirements" in text:
                    label = "collabs-waitlist"
                else:
                    step, _ = match_step(page)
                    label = f"collabs-{step}" if step else "collabs"
            elif host.endswith("instagram.com"):
                label = detect_instagram_screen(text) or "instagram"
            print(f"{host}{parsed.path[:50]} [{label}]", flush=True)


def connect_identity(db, identity_id, account):
    run = ensure_run(db, identity_id)
    info = parse_token(account["token"])
    handle = account.get("handle") or info.handle
    if not handle:
        raise Blocked("token_format", "The token has no handle field.")
    categories = category_choices(identity_categories(identity_id))
    config = load_config()
    with profile_browser(config, run["profile_id"]) as browser:
        context = single_context(browser)
        page = collabs_page(context)
        ig = pending_instagram_tab(context)
        if page is None and ig is None:
            page = context.new_page()
            page.goto("https://collabs.shopify.com/", wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(3000)
        if page is None:
            page = context.new_page()
            page.goto("https://collabs.shopify.com/", wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(3000)
        elif "/not-found" in urlsplit(page.url).path:
            print(f"Identity {identity_id:04d}: the Collabs tab lost its page; reopening the app.", flush=True)
            page.goto("https://collabs.shopify.com/", wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(3000)
        if page is not None:
            page.bring_to_front()
            if not wait_for_collabs(page):
                from playwright.sync_api import TimeoutError as PlaywrightTimeout

                try:
                    page.reload(wait_until="domcontentloaded", timeout=60000)
                except PlaywrightTimeout:
                    pass
                wait_for_collabs(page)
            if "meet the requirements" in body_text(page).casefold():
                update_run(db, identity_id, stage="waitlist_ineligible", handle=handle, reason=None)
                print(f"Identity {identity_id:04d}: Collabs already shows the waitlist screen.", flush=True)
                return handle
        if ig is not None:
            screen = detect_instagram_screen(body_text(ig, timeout=3000).casefold())
            if screen is None or screen == "switch":
                # A tab parked on the Instagram profile, or one whose switch dialog
                # no longer responds, cannot be advanced. Park it and start a
                # fresh Connect click from Collabs instead of reloading mid-OAuth.
                print(
                    f"Identity {identity_id:04d}: the Instagram tab is not usable ({screen}); starting a fresh Connect.",
                    flush=True,
                )
                try:
                    ig.goto("about:blank", wait_until="domcontentloaded", timeout=15000)
                except Exception:
                    pass
                ig = None
        if ig is not None:
            print(f"Identity {identity_id:04d}: resuming the Instagram conversion tab.", flush=True)
            update_run(db, identity_id, stage="connect_opened", reason=None)
        else:
            if page is None or (not social_ready(page) and not ensure_social(page, identity_id, run["alias"])):
                raise Blocked("collabs_state", "Collabs is not at Connect your social accounts and cannot be advanced.")
            ig = start_connect(context, page, handle)
        if ig is None:
            update_run(db, identity_id, stage="collabs_connected", handle=handle, reason=None)
        else:
            update_run(db, identity_id, stage="connect_opened", reason=None)
            advance_instagram(
                ig, identity_id, categories,
                on_stage=lambda stage: update_run(db, identity_id, stage=stage, reason=None),
            )
            page = collabs_page(context)
            if page is None and not ig.is_closed() and official_host(ig.url, COLLABS_HOST):
                page = ig
            if page is None:
                raise Blocked("collabs_return_missing", "The Instagram tab did not return to Collabs.")
            page.bring_to_front()
            if not wait_connected(page, handle):
                capture(page, identity_id, "collabs-not-connected")
                raise Blocked("not_connected", "Collabs did not show the Instagram handle as connected.")
            capture(page, identity_id, "collabs-connected")
            update_run(db, identity_id, stage="collabs_connected", handle=handle, reason=None)
        finish_onboarding(page, identity_id, db)
        capture(page, identity_id, "collabs-waitlist")
        update_run(db, identity_id, stage="waitlist_ineligible", handle=handle, reason=None)
        print(f"Identity {identity_id:04d}: Collabs onboarding finished; Instagram @{handle} connected.", flush=True)
        return handle
