"""Collabs profile data and guarded Playwright onboarding steps."""

from datetime import date
import json
import re
import time
from urllib.parse import urlsplit

from check_connections import CheckFailed
from labels import matched_preferences, normalize, rank_controls
from runtime_guard import RECOVERY_LIMIT


class ScreenStalled(CheckFailed):
    """Two recoveries did not move the Collabs screen; a human must look."""

    def __init__(self, screen, detail=None):
        suffix = f" Last error: {detail}" if detail else ""
        super().__init__(
            f"Collabs screen '{screen or 'unknown'}' did not advance after "
            f"{RECOVERY_LIMIT} recoveries.{suffix}"
        )
        self.reason = "needs_human"
        self.screen = screen


STEPS = {
    "date_of_birth": r"^(?:(?:what is|what's) your )?(?:date of birth|birthday)[?]?$",
    "country": r"^(?:location|country|where are you (?:based|located))[?]?$",
    "content_categories": r"^(?:content categories|choose (?:your )?content categories|what type of content do you create)[?]?$",
    "product_types": r"^(?:product types|choose (?:your )?product types|what type of products do you like to promote)[?]?$",
    "values": r"^(?:values|what matters to you|what values are important to you)[?]?$",
}
SOCIAL_HEADING = r"^connect your social accounts\.?$"
SETUP_HEADING = re.compile("|".join((*STEPS.values(), SOCIAL_HEADING)), re.I)
PRODUCT_TYPE_LABELS = {"skin care": "Beauty", "makeup": "Beauty"}
MAX_CHOICES = 5
VIEW_MORE = re.compile(r"^view more(?: (?:content categories|categories|product types|products|options))?$", re.I)


def validate_profile(data, alias):
    expected = {"alias", "date_of_birth", "country", "content_categories", "product_types", "skip_values"}
    if not isinstance(data, dict) or set(data) != expected or data["alias"] != alias:
        raise CheckFailed("Provide the Collabs profile fields for the exact assigned email alias.")
    try:
        birthday = date.fromisoformat(data["date_of_birth"])
    except (TypeError, ValueError):
        raise CheckFailed("Use YYYY-MM-DD for the Collabs date of birth.") from None
    if birthday.isoformat() != data["date_of_birth"]:
        raise CheckFailed("Use YYYY-MM-DD for the Collabs date of birth.")
    if birthday >= date.today():
        raise CheckFailed("The date of birth must be in the past.")
    if not isinstance(data["skip_values"], bool) or not isinstance(data["country"], str) or not data["country"].strip():
        raise CheckFailed("Supply the country as displayed on Collabs and a true or false skip_values setting.")
    for key in ("content_categories", "product_types"):
        labels = data[key]
        if (
            not isinstance(labels, list) or not 1 <= len(labels) <= 5
            or any(not isinstance(label, str) or not label or label != label.strip() for label in labels)
            or len(set(labels)) != len(labels)
        ):
            raise CheckFailed(f"Supply one to five different exact Collabs labels for {key}.")
    return data


def load_profile(path, alias):
    return validate_profile(json.loads(path.read_text(encoding="utf-8-sig")), alias)


def match_step(page):
    for key, pattern in STEPS.items():
        heading = page.get_by_role("heading", name=re.compile(pattern, re.I))
        if heading.count() == 1 and heading.is_visible():
            return key, heading
    return None, None


def step_data_ready(step, data):
    key = "skip_values" if step == "values" else step
    return bool(data and data.get(key))


def is_social_step(page):
    parsed = urlsplit(page.url)
    if parsed.scheme != "https" or parsed.netloc != "collabs.shopify.com":
        return False
    heading = page.get_by_role("heading", name=re.compile(SOCIAL_HEADING, re.I))
    return heading.count() == 1 and heading.is_visible()


def check_option(checkbox, timeout):
    if checkbox.is_checked(timeout=timeout):
        return
    # The Collabs tab is often in the background while another worker owns the
    # foreground. In-page clicks use the element's own handler and do not wait
    # for animation frames that a hidden tab never produces.
    checkbox.evaluate("el => el.click()")
    if checkbox.is_checked(timeout=min(timeout, 4000)):
        return
    label = checkbox.locator("xpath=ancestor::label[1]").filter(visible=True)
    if label.count() == 1:
        label.evaluate("el => el.click()")
        if checkbox.is_checked(timeout=min(timeout, 4000)):
            return
    raise CheckFailed("Collabs did not retain the selected checkbox option.")


def choice_controls(page):
    checkboxes = page.get_by_role("checkbox")
    toggles = page.get_by_role("button").and_(page.locator('[aria-pressed="true"], [aria-pressed="false"]'))
    options = checkboxes.or_(toggles).evaluate_all("""elements => elements.map(el => {
        const labelledBy = (el.getAttribute('aria-labelledby') || '').split(/\\s+/)
            .map(id => document.getElementById(id)?.textContent || '').join(' ').trim();
        const label = labelledBy || el.getAttribute('aria-label') ||
            Array.from(el.labels || [], label => label.innerText).join(' ') || el.innerText || '';
        const toggle = el.hasAttribute('aria-pressed');
        return [label.trim().replace(/\\s+/g, ' '), toggle,
            toggle ? el.getAttribute('aria-pressed') === 'true' : !!el.checked || el.getAttribute('aria-checked') === 'true'];
    })""")
    controls = {}
    for label, toggle, selected in options:
        if not label:
            continue
        key = label.casefold()
        if key in controls:
            raise CheckFailed("The Collabs screen has ambiguous choice labels.")
        role = "button" if toggle else "checkbox"
        control = page.get_by_role(role, name=label, exact=True)
        if toggle:
            control = control.and_(toggles)
        if selected or control.is_enabled(timeout=5000):
            controls[key] = (control, toggle, selected, label)
    return controls


def select_choices(page, step, preferences, recorder=None):
    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
    except ModuleNotFoundError:
        class PlaywrightTimeout(Exception):
            pass

    csv_labels = list(dict.fromkeys(label for label in preferences))
    controls = choice_controls(page)
    more = page.get_by_role("button", name=VIEW_MORE).or_(page.get_by_role("link", name=VIEW_MORE)).filter(visible=True)
    while len(controls) < MAX_CHOICES and more.count():
        if more.count() != 1:
            raise CheckFailed("The Collabs View more control is ambiguous.")
        previous = set(controls)
        more.evaluate("el => el.click()")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            controls = choice_controls(page)
            if controls.keys() - previous:
                break
            page.wait_for_timeout(150)
        else:
            raise CheckFailed("Collabs View more did not reveal additional selectable options.")

    preferred = rank_controls(csv_labels, controls.keys(), step)
    matched = matched_preferences(csv_labels, controls.keys(), step)
    selected = {key for key, (_, _, checked, _) in controls.items() if checked}
    if len(selected) > MAX_CHOICES or len(controls) < MAX_CHOICES:
        raise CheckFailed(f"Could not select exactly {MAX_CHOICES} options at Collabs {step}.")
    ordered = dict.fromkeys(key for key in (*preferred, *controls) if key in controls)
    for key in ordered:
        if len(selected) == MAX_CHOICES:
            break
        if key in selected:
            continue
        control, toggle, _, _ = controls[key]
        try:
            if toggle:
                control.evaluate("el => el.click()")
            else:
                check_option(control, timeout=5000)
        except PlaywrightTimeout:
            raise CheckFailed(f"Could not select an option at Collabs {step}.") from None
        selected.add(key)
    current = choice_controls(page)
    checked = {key for key, (_, _, value, _) in current.items() if value}
    if checked != selected or len(checked) != MAX_CHOICES:
        raise CheckFailed(f"Collabs did not retain all {MAX_CHOICES} selected options at {step}.")
    available = {key: current[key][3] for key in current}
    if recorder is not None:
        recorder({
            "step": step,
            "csv_labels": csv_labels,
            "available": [available[key] for key in available],
            "ranked": [available[key] for key in preferred if key in available],
            "matched_csv": matched,
            "selected": [available[key] for key in checked if key in available],
        })
    print(f"Collabs {step}: {len(checked)} selected ({len(matched)} matched CSV preferences).", flush=True)


def apply_step(page, step, data, recorder=None):
    if step == "date_of_birth":
        field = page.locator('input[type="date"]:visible')
        if field.count() != 1:
            raise CheckFailed("The Collabs date input differs from the tested control.")
        current = field.input_value(timeout=5000)
        if current and current != data[step]:
            raise CheckFailed("Collabs already shows a different date of birth.")
        if not current:
            field.fill(data[step], timeout=5000)
            # Date inputs commit their value on blur in some Polaris builds.
            field.press("Tab", timeout=3000)
    elif step == "country":
        select = page.locator("select:visible")
        radio = page.get_by_role("radio", name=data[step], exact=True)
        if select.count() == 1:
            select.select_option(label=data[step], timeout=5000)
        elif radio.count() == 1 and radio.is_visible():
            radio.evaluate("el => el.click()")
        else:
            raise CheckFailed("The Collabs country control is unavailable or ambiguous.")
    else:
        select_choices(page, step, data[step], recorder)


def advance_setup(page, data, recorder=None):
    for _ in STEPS:
        if is_social_step(page):
            return True
        origin = urlsplit(page.url)
        if origin.scheme != "https" or origin.netloc != "collabs.shopify.com":
            return False
        step, heading = match_step(page)
        if step is None or not step_data_ready(step, data):
            return False
        label = r"^skip step$" if step == "values" else r"^(next|continue)$"
        button = page.get_by_role("button", name=re.compile(label, re.I))
        if button.count() != 1 or not button.is_visible():
            raise CheckFailed("The Collabs step does not expose exactly one expected navigation button.")
        if step != "values":
            apply_step(page, step, data, recorder)
        if not button.is_enabled(timeout=3000):
            page.keyboard.press("Tab")
            page.wait_for_timeout(800)
        button.evaluate("el => el.click()")
        try:
            heading.wait_for(state="hidden", timeout=15000)
        except Exception:
            # A background tab may swallow an in-page click; one forced pointer
            # click at the button box moves Polaris without a reload.
            try:
                box = button.bounding_box()
                if box:
                    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            except Exception:
                pass
            heading.wait_for(state="hidden", timeout=10000)
        page.get_by_role("heading", name=SETUP_HEADING).filter(visible=True).first.wait_for(timeout=10000)
    return is_social_step(page)
