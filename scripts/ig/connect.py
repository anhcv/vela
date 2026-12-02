"""Drive the official Collabs/Instagram connect screens.

A screen that stops moving is recovered in up to two steps and then dropped as
`needs_human`. The Instagram tab is never reloaded during OAuth: the recovery
ladder parks it on about:blank and clicks Connect again from Collabs, because a
reload loses the OAuth continuation state.
"""

import random
import re
import time
from urllib.parse import urlsplit

from check_connections import CheckFailed, load_config
from collabs_onboarding import advance_setup, match_step
from corrected_identity_list import FINAL_IDENTITY_LIST, load_final_profile
from labels import ig_category_choices
from runtime_guard import (
    BLANK_SCREEN_SECONDS, RECOVERY_LIMIT, STALL_SECONDS, RecoveryLadder, ScreenWatch,
    add_recovery, body_text, buttons, capture_unknown, click_first, dismiss_overlay,
    headings, write_json_evidence,
)
from shopify_signup import official_host

from .browser import capture, collabs_page, instagram_page, profile_browser, single_context, wait_for_collabs
from .config import COLLABS_HOST, EVIDENCE_ROOT
from .state import Blocked, ensure_run, identity_categories, update_run
from .token import parse_token, totp


CATEGORY_BY_CONTENT = {
    "beauty": ("Health/beauty",),
    "fashion": ("Shopping & retail",),
    "food & drink": ("Food & Drink", "Grocery Store"),
    "technology": ("Science & Tech", "Tech", "Computers & Internet Website"),
    "home & living": ("Home decor", "Home & Garden Website", "Home & Garden Store"),
}
CATEGORY_FALLBACK = ("Personal blog", "Product/service", "Art")
CATEGORY_CHROME = {"back", "done", "messages", "cancel", "continue"}

SCREEN_STALL_SECONDS = STALL_SECONDS
UNKNOWN_SCREEN_SECONDS = 8.0
MAX_RECOVERIES = RECOVERY_LIMIT
CONSENT_WAIT_SECONDS = 20.0

PRIMARY_ACTIONS = {
    "consent": ("Allow",),
    "change": ("Change",),
    "switch": ("Continue", "Switch", "OK"),
    "choose_type": ("Next",),
    "creator_benefits": ("Next",),
    "category": ("Done",),
    "cookie_consent": ("Decline optional cookies", "Allow all cookies"),
    "facebook": ("Not now",),
    "ready": ("Done",),
    "profile_prompt": ("Next", "Skip", "Done"),
    "profile_switch": ("Continue",),
}


def category_choices(categories):
    for label in categories:
        hit = ig_category_choices([label])
        if hit:
            return hit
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


def action_pause(page):
    """Human-ish pause between clicks: not instant, not a minute of dead air."""
    try:
        page.wait_for_timeout(random.randint(900, 1800))
    except Exception:
        pass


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


def probe_session(context, identity_id, label, page=None):
    """Record cookie presence only; no cookie values, URLs with query, or tokens."""
    try:
        cookies = context.cookies("https://www.instagram.com")
    except Exception:
        cookies = []
    names = {cookie.get("name") for cookie in cookies}
    payload = {
        "label": label,
        "sessionid": "sessionid" in names,
        "ds_user_id": "ds_user_id" in names,
        "url_host": (urlsplit(page.url).hostname or "") if page is not None else "",
        "url_path": (urlsplit(page.url).path or "") if page is not None else "",
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    write_json_evidence(EVIDENCE_ROOT / f"{identity_id:04d}", f"ig-session-{label}", payload)


def instagram_row(page):
    """Return the smallest visible row that contains the Instagram account."""
    try:
        return page.evaluate("""() => {
          const nodes = [...document.querySelectorAll('div,li,tr,section')];
          let best = null;
          for (const el of nodes) {
            const text = (el.innerText || '').trim();
            if (!/instagram/i.test(text) || text.length > 320) continue;
            if (!/@/.test(text)) continue;
            const rect = el.getBoundingClientRect();
            if (rect.width <= 0 || rect.height <= 0) continue;
            const hasStatus = /connected|connect|disconnected/i.test(text);
            const score = (hasStatus ? 0 : 1000) + text.length;
            if (!best || score < best.score) {
              best = {text, tag: el.tagName, score};
            }
          }
          return best;
        }""")
    except Exception:
        return None


def read_instagram_row(page, expected):
    """Exact positive signal from the Instagram row, never whole-page text.

    Returns one of connected_match / connected_other_handle / disconnected /
    unavailable. `expected` must be the confirmed handle for this identity.
    """
    row = instagram_row(page)
    if not row or not row.get("text"):
        return "unavailable", None
    text = str(row["text"])
    low = text.casefold()
    match = re.search(r"@([A-Za-z0-9._]{1,30})", text)
    handle = match.group(1) if match else None
    disconnected = "disconnected" in low
    connected = re.search(r"\bconnected\b", low) is not None and not disconnected
    if connected and handle:
        if handle.casefold() == str(expected or "").casefold():
            return "connected_match", handle
        return "connected_other_handle", handle
    return "disconnected", handle


def wait_connected(page, handle, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status, _ = read_instagram_row(page, handle)
        if status == "connected_match":
            return True
        page.wait_for_timeout(1200)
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
        status, _ = read_instagram_row(page, handle)
        if status == "connected_match":
            return None
        button = instagram_connect_button(page)
        if button is not None:
            break
        page.wait_for_timeout(1000)
    if button is None:
        raise Blocked("connect_button_missing", "The Instagram row has no Connect button.")
    before = list(context.pages)
    if not js_click(button):
        # A hidden Collabs tab never completes Playwright's pointer
        # actionability checks; the in-page click is the same gesture the UI
        # uses and navigates the tab without stealing focus from another worker.
        raise Blocked("connect_button_missing", "The Instagram Connect button could not be clicked.")
    deadline = time.monotonic() + 25
    ig = page
    while time.monotonic() < deadline:
        if ig.is_closed():
            break
        candidates = [
            item for item in context.pages
            if item not in before and "instagram.com" in (urlsplit(item.url).hostname or "")
        ]
        if candidates:
            ig = candidates[-1]
            break
        if not official_host(ig.url, COLLABS_HOST):
            break
        ig.wait_for_timeout(500)
    if official_host(ig.url, COLLABS_HOST):
        raise Blocked("connect_not_opened", "Connect did not leave the Collabs social screen.")
    try:
        ig.wait_for_load_state("domcontentloaded", timeout=30000)
    except PlaywrightTimeout:
        pass
    return ig


def _text_screen(low):
    """Text-only classifier kept for a page that has no readable role tree."""
    if "is requesting access to" in low:
        return "consent"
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
    if "use another profile" in low and "continue" in low:
        return "profile_switch"
    if "add profile photo" in low:
        return "profile_prompt"
    if low.strip() == "messages":
        return "messages"
    return None


def classify_instagram_screen(url, headings_list, buttons_list, text):
    """Structural first: host + path + heading + button role; text is the backup."""
    path = urlsplit(url).path.casefold() if url else ""
    host = (urlsplit(url).hostname or "").casefold() if url else ""
    if host and not host.endswith("instagram.com"):
        return None
    heads = [str(item).casefold() for item in (headings_list or [])]
    controls = [str(item).casefold() for item in (buttons_list or [])]
    low = str(text or "").casefold()
    if path.startswith("/oauth/") or path.startswith("/accounts/oauth"):
        if "allow" in controls or "is requesting access to" in low:
            return "consent"
    if path.startswith("/consent") and ("allow" in controls or "allow" in low):
        # Re-consent after an earlier partial connect: "You previously connected
        # Shopify Collabs-IG... Would you like to continue sharing...".
        return "consent"
    if any("is requesting access to" in item for item in heads):
        return "consent"
    if "previously connected" in low and "allow" in low:
        return "consent"
    # The professional dialog floats above the category screen, so it wins.
    if any(re.search(r"^switch to (a )?professional (profile|account)", item) for item in heads):
        return "switch"
    if any(re.search(r"^change to (a )?professional (profile|account)", item) for item in heads):
        return "change"
    if any("select a category" in item for item in heads):
        return "category"
    if any("which best describes you" in item for item in heads):
        return "choose_type"
    if any("connect to facebook" in item for item in heads):
        return "facebook"
    if any(re.search(r"creator (profile|account) is ready", item) for item in heads):
        return "ready"
    if any("use of cookies" in item for item in heads):
        return "cookie_consent"
    if any("flexible profile controls" in item or "simplified messaging" in item for item in heads):
        return "creator_benefits"
    if any("add profile photo" in item for item in heads):
        return "profile_prompt"
    if any("complete your profile" in item for item in heads) and (
        "onboarding" in path or "convert_to_professional" in path
    ):
        return "profile_prompt"
    if "oauth" in path and "allow" in controls:
        return "consent"
    if path.startswith("/direct"):
        return "messages"
    return _text_screen(low)


def detect_instagram_screen(source, text=None, headings_list=None, buttons_list=None):
    """Accept a page (structural read) or a plain string (legacy text path)."""
    if isinstance(source, str):
        return classify_instagram_screen(None, headings_list, buttons_list, source)
    page = source
    sample = body_text(page) if text is None else text
    heads = headings(page) if headings_list is None else headings_list
    controls = buttons(page) if buttons_list is None else buttons_list
    return classify_instagram_screen(page.url, heads, controls, sample)


def _recover(ig, identity_id, symptom, screen, ladder, reconnect, events):
    """Use the rung that matches the symptom; the hard cap is two actions."""
    if symptom == "blank" and reconnect is not None and "restart" not in ladder.actions:
        rung = "restart"
    elif symptom == "blank":
        rung = "dismiss" if "dismiss" not in ladder.actions else "reclick"
    elif "dismiss" not in ladder.actions:
        rung = "dismiss"
    elif "reclick" not in ladder.actions:
        rung = "reclick"
    elif reconnect is not None and "restart" not in ladder.actions:
        rung = "restart"
    else:
        rung = None
    if rung is None or not ladder.take(rung):
        raise Blocked(
            "needs_human",
            f"The Instagram screen '{screen or 'blank'}' did not advance after {ladder.count} recoveries.",
        )
    add_recovery(events, identity_id, rung, screen)
    print(f"Identity {identity_id:04d}: recovery {rung} on {screen or 'blank'} screen.", flush=True)
    if rung == "dismiss":
        dismiss_overlay(ig)
        return ig
    if rung == "reclick":
        names = PRIMARY_ACTIONS.get(screen) or ("Continue", "Next", "Done", "Allow", "Change")
        click_first(ig, names)
        return ig
    if rung == "restart":
        try:
            ig.goto("about:blank", wait_until="domcontentloaded", timeout=15000)
        except Exception:
            pass
        return reconnect()
    return ig


def meta_login(page, password, twofa):
    """Complete Instagram's Meta-account password prompt without a human.

    A purchased token carries UID | Pass | 2FA. Instagram sometimes drops the
    imported cookie session and shows "Log into your Meta Account"; retrying the
    Connect button cannot pass that dialog, so fill it once with the token's own
    credentials and the current TOTP.
    """
    low = body_text(page).casefold()
    if "log into your meta account" not in low and "log in to your meta account" not in low:
        return False
    field = page.locator('input[type="password"]:visible').first
    if field.count() != 1 or not password:
        return False
    field.fill(password, timeout=8000)
    if not click_button(page, "Log in", js=True):
        _retry_click(page, "Log in", js=True)
    page.wait_for_timeout(5000)
    code = page.locator(
        'input[name="verificationCode"]:visible, input[autocomplete="one-time-code"]:visible, '
        'input[name="approvals_code"]:visible, input[name="security_code"]:visible')
    if code.count() and twofa:
        try:
            code.first.fill(totp(twofa), timeout=8000)
            click_button(page, "Continue", js=True) or page.keyboard.press("Enter")
            page.wait_for_timeout(5000)
        except Exception:
            pass
    for label in ("Not now", "Not Now", "Save info", "Save Info"):
        button = page.get_by_role("button", name=re.compile(f"^{re.escape(label)}$", re.I))
        if button.count():
            try:
                button.first.click(timeout=4000)
                page.wait_for_timeout(1200)
            except Exception:
                pass
    return True


def advance_instagram(ig, identity_id, categories, on_stage=None, reconnect=None, events=None,
                      meta_password="", meta_twofa=""):
    """Walk the conversion flow without a fixed overall screen timeout."""
    ladder = RecoveryLadder(MAX_RECOVERIES)
    watch = ScreenWatch(SCREEN_STALL_SECONDS)
    taken = set()
    announced = None
    unknown_since = None
    while True:
        if ig is None or ig.is_closed():
            raise Blocked("needs_human", "The Instagram tab closed in the middle of the OAuth flow.")
        parsed = urlsplit(ig.url)
        host = parsed.hostname or ""
        if host.endswith(COLLABS_HOST):
            return
        text = body_text(ig)
        low = text.casefold()
        if "something went wrong" in low or "try again later" in low:
            # Instagram returns this on the professional switch screen when the
            # click is repeated. Do not hammer it: one pause, then hand over.
            ig.wait_for_timeout(8000)
            if "something went wrong" in body_text(ig).casefold():
                raise Blocked("switch_error",
                              "Instagram reported 'something went wrong' on the professional switch.")
        if meta_login(ig, meta_password, meta_twofa):
            ig.wait_for_timeout(2500)
            continue
        if (ig.url or "").startswith("chrome-error") or any(
            marker in text.casefold()
            for marker in ("err_tunnel_connection_failed", "err_proxy_connection_failed", "err_connection_reset")
        ):
            # A proxy tunnel drop is transport, not an unknown UI. The runner
            # retries network_timeout once instead of writing needs_human.
            raise Blocked("network_timeout", "Instagram navigation failed at the proxy tunnel.")
        heads = headings(ig)
        controls = buttons(ig) if hasattr(ig, "get_by_role") else []
        screen = classify_instagram_screen(ig.url, heads, controls, text)
        key = (screen or "unknown", parsed.path, heads[0] if heads else "")
        stalled = watch.observe(key)
        if not text.strip():
            if stalled >= BLANK_SCREEN_SECONDS:
                if reconnect is None:
                    raise Blocked("needs_human", "The Instagram tab stayed blank and cannot be restarted.")
                ig = _recover(ig, identity_id, "blank", None, ladder, reconnect, events)
                watch.observe(("restarted", time.monotonic()))
            else:
                ig.wait_for_timeout(1000)
            continue
        if screen is None:
            if unknown_since is None:
                unknown_since = time.monotonic()
                paths = capture_unknown(ig, identity_id, EVIDENCE_ROOT, label="unknown-screen", text=text)
                print(f"Identity {identity_id:04d}: unrecognized Instagram screen; evidence {paths['text']}.", flush=True)
            if time.monotonic() - unknown_since >= UNKNOWN_SCREEN_SECONDS:
                raise Blocked("unknown_screen", "Instagram showed a screen the runtime does not recognize.")
            ig.wait_for_timeout(1000)
            continue
        unknown_since = None
        if screen != announced:
            print(f"Identity {identity_id:04d}: Instagram screen {screen}.", flush=True)
            context = getattr(ig, "context", None)
            if context is not None:
                probe_session(context, identity_id, f"screen-{screen}", ig)
            announced = screen
        if stalled >= SCREEN_STALL_SECONDS:
            ig = _recover(ig, identity_id, screen, screen, ladder, reconnect, events)
            watch.observe(("recovered", screen, time.monotonic()))
            continue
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
            chosen = choose_category(ig, categories, identity_id)
            if chosen and "category" not in taken and on_stage:
                on_stage("category_selected")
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
        elif screen == "messages":
            # A stray Messages tab can open instead of the conversion dialog.
            # Close the overlay and return to the home surface once.
            capture(ig, identity_id, "ig-messages")
            try:
                ig.keyboard.press("Escape")
            except Exception:
                pass
            if "/direct/" in ig.url:
                try:
                    ig.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=30000)
                except Exception:
                    pass
        elif screen == "profile_switch":
            capture(ig, identity_id, "ig-profile-switch")
            click_button(ig, "Continue", js=True) or _retry_click(ig, "Continue", js=True)
        # Manual flow moves to the next dialog in about a second; a long fixed
        # pause is the main reason automation looks frozen between clicks.
        action_pause(ig)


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


def choose_category(page, categories, identity_id):
    """Pick the best match, then any reasonable category, then anything shown."""
    from playwright.sync_api import Error as PlaywrightError

    field = page.get_by_placeholder(re.compile("search", re.I))
    evidence = {"csv_categories": list(categories), "step": "instagram_category"}

    def record(chosen, fallback=False, available=None):
        evidence.update({
            "chosen": chosen,
            "fallback": fallback,
            "available_sample": sorted(available or [])[:60],
        })
        write_json_evidence(EVIDENCE_ROOT / f"{identity_id:04d}", "ig-category-choice", evidence)

    def search(value):
        if not field.count():
            return
        try:
            field.first.fill(value, timeout=5000)
            page.wait_for_timeout(500)
        except PlaywrightError:
            pass

    def select(label):
        option = category_option(page, label)
        if not option.count() or not js_click(option.first):
            return False
        page.wait_for_timeout(500)
        capture(page, identity_id, "ig-category")
        print(f"Identity {identity_id:04d}: Instagram category {label}.", flush=True)
        if classify_instagram_screen(page.url, headings(page), buttons(page), body_text(page)) == "switch":
            record(label)
            return True
        click_button(page, "Done", js=True)
        record(label)
        return True

    for label in (*categories, *CATEGORY_FALLBACK):
        search("")
        if select(label):
            return label
        search(re.split(r"[\s&/]+", label)[0])
        if select(label):
            return label

    search("")
    labels = []
    # Instagram renders the category list with radio/checkbox/listitem roles in
    # different builds; the manual flow just taps the first row and Done.
    for role in ("radio", "checkbox", "option", "listitem"):
        for item in page.get_by_role(role).filter(visible=True).all():
            try:
                name = item.inner_text().strip()
            except PlaywrightError:
                continue
            if not name or name.casefold() in CATEGORY_CHROME:
                continue
            labels.append(name)
            if js_click(item):
                page.wait_for_timeout(500)
                capture(page, identity_id, "ig-category")
                print(f"Identity {identity_id:04d}: Instagram category {name} (fallback).", flush=True)
                if classify_instagram_screen(page.url, headings(page), buttons(page), body_text(page)) != "switch":
                    click_button(page, "Done", js=True)
                record(name, fallback=True, available=labels)
                return name
    for number in range(page.get_by_role("button").count()):
        button = page.get_by_role("button").nth(number)
        try:
            name = button.inner_text().strip()
        except PlaywrightError:
            continue
        if name:
            labels.append(name)
        if not name or name.casefold() in CATEGORY_CHROME:
            continue
        if js_click(button):
            page.wait_for_timeout(800)
            capture(page, identity_id, "ig-category")
            print(f"Identity {identity_id:04d}: Instagram category {name} (fallback).", flush=True)
            if classify_instagram_screen(page.url, headings(page), buttons(page), body_text(page)) != "switch":
                click_button(page, "Done", js=True)
            record(name, fallback=True, available=labels)
            return name
    click_button(page, "Done", js=True)
    record(None, fallback=True, available=labels)
    print(f"Identity {identity_id:04d}: no Instagram category matched; skipping.", flush=True)
    return None


def _enable_required(page):
    """Turn on the required consent toggle without depending on a visible tab."""
    changed = False
    for switch in page.get_by_role("switch").all():
        try:
            if (switch.get_attribute("aria-checked") or "true").casefold() != "false":
                continue
            # force=True skips Playwright's animation-frame wait, which never
            # completes in a background Collabs tab.
            try:
                switch.click(force=True, timeout=3000)
            except Exception:
                switch.evaluate("el => el.click()")
            page.wait_for_timeout(700)
            if (switch.get_attribute("aria-checked") or "").casefold() != "true":
                box = switch.bounding_box()
                if box:
                    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                    page.wait_for_timeout(500)
            changed = True
        except Exception:
            continue
    boxes = page.get_by_role("checkbox")
    for number in range(min(boxes.count(), 4)):
        box = boxes.nth(number)
        try:
            label = box.evaluate(
                "el => (el.labels?.[0]?.innerText || el.getAttribute('aria-label') || '')"
            ).casefold()
            if "required" in label and not box.is_checked():
                box.click(force=True, timeout=3000)
                page.wait_for_timeout(400)
                changed = True
        except Exception:
            continue
    return changed


def grant_access(page):
    # Enabling the required switch can lag behind the click and the Allow button
    # stays disabled until Instagram accepts it. Wait for the enabled control
    # instead of raising on the first look.
    deadline = time.monotonic() + CONSENT_WAIT_SECONDS
    allow = page.get_by_role("button", name=re.compile("^allow$", re.I)).filter(visible=True)
    while time.monotonic() < deadline:
        _enable_required(page)
        allow = page.get_by_role("button", name=re.compile("^allow$", re.I)).filter(visible=True)
        if allow.count() and allow.first.is_enabled():
            break
        page.wait_for_timeout(1000)
    if not allow.count() or not allow.first.is_enabled():
        raise Blocked("ui_changed", "The Instagram consent screen has no enabled Allow button.")
    allow.first.evaluate("el => el.click()")
    page.wait_for_timeout(2500)
    if classify_instagram_screen(page.url, headings(page), buttons(page), body_text(page)) == "consent":
        # One pointer retry at the same coordinates; never reload the OAuth tab.
        try:
            box = allow.first.bounding_box()
            if box:
                page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        except Exception:
            pass


def finish_onboarding(page, identity_id, db=None):
    # The connected row and its Next button render a moment after the OAuth
    # callback. Click when it is ready instead of failing on the first look.
    clicked = False
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if "community guidelines" in body_text(page).casefold():
            clicked = True
            break
        if click_button(page, "Next", js=True):
            clicked = True
            break
        page.wait_for_timeout(1000)
    if not clicked:
        capture(page, identity_id, "collabs-no-next")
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
    if not click_button(page, "Sounds good", js=True):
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


def connect_identity(db, identity_id, account, events=None):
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
        probe_session(context, identity_id, "before-connect", page)
        if ig is None:
            page = _open_collabs(context, page, identity_id)
            if page is not None and social_ready(page):
                # Manual flow goes straight from the imported session to the
                # Collabs Connect button. Do not load Instagram again first:
                # every extra navigation is a chance for IG to invalidate the
                # imported session.
                complete = True
            else:
                complete = complete_collabs_login(page, run["alias"])
            if not complete:
                raise Blocked("collabs_state",
                              "Collabs login did not complete after the account chooser.")
        if ig is not None:
            screen = detect_instagram_screen(ig)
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
        if page is not None:
            if not wait_for_collabs(page):
                # Do not reload the tab: a reload is one of the observed ways
                # Instagram drops the freshly imported session.
                wait_for_collabs(page)
        if ig is not None:
            print(f"Identity {identity_id:04d}: resuming the Instagram conversion tab.", flush=True)
            update_run(db, identity_id, stage="connect_opened", reason=None)
        else:
            if page is None:
                raise Blocked("collabs_state", "Collabs tab is missing.")
            if not social_ready(page) and not ensure_social(page, identity_id, run["alias"]):
                raise Blocked("collabs_onboarding_required",
                              "Collabs is not at Connect your social accounts; finish onboarding first.")
            ig = start_connect(context, page, handle)
            probe_session(context, identity_id, "connect-click", page)
        current = {"ig": ig}

        def reconnect():
            target = collabs_page(context)
            if target is None:
                target = current.get("ig")
            if target is None and page is not None:
                target = page
            if target is None:
                raise Blocked("collabs_state", "The Collabs tab disappeared during recovery.")
            if not social_ready(target):
                raise Blocked("collabs_state", "Collabs left the social screen during recovery.")
            fresh = start_connect(context, target, handle)
            if fresh is None:
                raise Blocked("not_connected", "Collabs reported the account connected during recovery.")
            current["ig"] = fresh
            return fresh

        if ig is None:
            update_run(db, identity_id, stage="collabs_connected", handle=handle, reason=None)
        else:
            update_run(db, identity_id, stage="connect_opened", reason=None)
            advance_instagram(
                current["ig"], identity_id, categories,
                on_stage=lambda stage: update_run(db, identity_id, stage=stage, reason=None),
                reconnect=reconnect,
                events=events,
                meta_password=info.password,
                meta_twofa=info.twofa,
            )
            ig = current["ig"]
            page = collabs_page(context)
            if page is None and not ig.is_closed() and official_host(ig.url, COLLABS_HOST):
                page = ig
            if page is None:
                raise Blocked("collabs_return_missing", "The Instagram tab did not return to Collabs.")
            if not wait_connected(page, handle):
                capture(page, identity_id, "collabs-not-connected")
                raise Blocked("not_connected", "Collabs did not show the Instagram handle as connected.")
            probe_session(context, identity_id, "connected", page)
            capture(page, identity_id, "collabs-connected")
            update_run(db, identity_id, stage="collabs_connected", handle=handle, reason=None)
            if "/settings/social-accounts" in page.url:
                # Settings is a terminal connection surface; onboarding is a
                # separate step and must not be inferred from this page.
                print(f"Identity {identity_id:04d}: Settings shows Instagram @{handle} connected.", flush=True)
                return handle
        finish_onboarding(page, identity_id, db)
        capture(page, identity_id, "collabs-waitlist")
        update_run(db, identity_id, stage="waitlist_ineligible", handle=handle, reason=None)
        print(f"Identity {identity_id:04d}: Collabs onboarding finished; Instagram @{handle} connected.", flush=True)
        return handle


def complete_collabs_login(page, alias):
    """Finish Shopify SSO when Collabs opens the account chooser.

    A fresh GPM profile has no Collabs session yet: the app redirects to
    accounts.shopify.com/select (and sometimes the passkey prompt). Without this
    step the Connect button never appears and the identity stalls at
    ``collabs_state``.
    """
    from shopify_signup import dismiss_passkey

    deadline = time.monotonic() + 75
    while time.monotonic() < deadline:
        host = (urlsplit(page.url).hostname or "").lower()
        path = urlsplit(page.url).path.rstrip("/")
        if host.endswith(COLLABS_HOST):
            # Collabs may still redirect to accounts.shopify.com a moment after
            # the first paint; do not treat the first URL as final.
            page.wait_for_timeout(1200)
            if (urlsplit(page.url).hostname or "").lower().endswith(COLLABS_HOST):
                return True
            continue
        if host == "accounts.shopify.com":
            if path == "/select":
                links = page.locator("a", has_text=alias)
                visible = [item for item in links.all() if item.is_visible()]
                if len(visible) == 1:
                    visible[0].evaluate("el => el.click()")
                    page.wait_for_timeout(1800)
                    continue
            if path == "/enroll-passkeys":
                dismiss_passkey(page)
                page.wait_for_timeout(1200)
                continue
        page.wait_for_timeout(1000)
    return "collabs.shopify.com" in page.url


def _open_collabs(context, page, identity_id):
    from playwright.sync_api import Error as PlaywrightError

    def open_page(target):
        try:
            target.goto("https://collabs.shopify.com/", wait_until="domcontentloaded", timeout=45000)
        except PlaywrightError as error:
            if any(marker in str(error) for marker in
                   ("ERR_CONNECTION_CLOSED", "ERR_TUNNEL", "ERR_PROXY",
                    "ERR_CONNECTION_RESET", "ERR_NETWORK_CHANGED")):
                raise Blocked("network_timeout", "Collabs did not load through the proxy tunnel.") from None
            raise
        target.wait_for_timeout(2500)
        return target

    if page is None:
        return open_page(context.new_page())
    if "/not-found" in urlsplit(page.url).path:
        print(f"Identity {identity_id:04d}: the Collabs tab lost its page; reopening the app.", flush=True)
        return open_page(page)
    return page
