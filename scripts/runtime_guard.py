"""Screen watchdog, tiered recovery and redacted evidence for live runs.

The live tools share one rule: a screen that stops moving must not burn the
300-second budget of the whole identity. This module keeps a per-screen clock,
a small recovery ladder with a hard cap, and an evidence writer that never
copies secrets into the local evidence folder.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

STALL_SECONDS = 60.0
UNKNOWN_SCREEN_SECONDS = 8.0
BLANK_SCREEN_SECONDS = 20.0
RECOVERY_LIMIT = 2
RECOVERY_RUNGS = ("dismiss", "reclick", "restart")

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_URL = re.compile(r"https?://\S+")
_LONG_SECRET = re.compile(r"\b[A-Za-z0-9_\-+/=]{32,}\b")
_PHONE = re.compile(r"\+?\d[\d ()-]{7,}\d")


def redact_text(text, limit=800):
    """Keep a screen sample useful without emails, URLs, tokens or phones."""
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    value = _EMAIL.sub("<email>", value)
    value = _URL.sub("<url>", value)
    value = _LONG_SECRET.sub("<redacted>", value)
    value = _PHONE.sub("<phone>", value)
    return value[:limit]


def body_text(page, timeout=4000):
    try:
        return page.locator("body").inner_text(timeout=timeout)
    except Exception:
        return ""


def headings(page):
    try:
        return [item.strip() for item in page.get_by_role("heading").all_inner_texts() if item.strip()]
    except Exception:
        return []


def buttons(page):
    try:
        return [item.strip() for item in page.get_by_role("button").all_inner_texts() if item.strip()]
    except Exception:
        return []


def capture_unknown(page, identity_id, root, label="unknown", text=None):
    """Write one screenshot and one redacted text sample at the failure moment."""
    folder = Path(root) / f"{identity_id:04d}"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S")
    screenshot = folder / f"{stamp}-{label}.png"
    try:
        page.screenshot(path=str(screenshot), full_page=False, timeout=12000)
    except Exception:
        screenshot = None
    sample = folder / f"{stamp}-{label}.txt"
    sample.write_text(redact_text(text if text is not None else body_text(page)), encoding="utf-8")
    return {"screenshot": str(screenshot) if screenshot else None, "text": str(sample)}


class ScreenWatch:
    """One clock per screen identity: screen + path + first heading."""

    def __init__(self, stall_seconds=STALL_SECONDS):
        self.stall_seconds = float(stall_seconds)
        self._key = None
        self._since = time.monotonic()
        self.changes = 0

    def observe(self, key, now=None):
        moment = time.monotonic() if now is None else now
        if key != self._key:
            self._key = key
            self._since = moment
            self.changes += 1
            return 0.0
        return moment - self._since

    @property
    def key(self):
        return self._key


class RecoveryLadder:
    """Hard cap on recovery actions for one identity.

    Each rung is used at most once. The caller chooses the rung that matches
    the symptom (dead tab -> restart, overlay -> dismiss), so the cap of two is
    spent on the two most useful actions instead of a fixed script.
    """

    def __init__(self, limit=RECOVERY_LIMIT):
        self.limit = int(limit)
        self.actions = []

    def take(self, rung):
        if rung not in RECOVERY_RUNGS:
            raise ValueError(f"Unknown recovery rung: {rung}")
        if rung in self.actions or len(self.actions) >= self.limit:
            return False
        self.actions.append(rung)
        return True

    @property
    def count(self):
        return len(self.actions)

    @property
    def exhausted(self):
        return len(self.actions) >= self.limit


def dismiss_overlay(page):
    """Rung (a): Escape and close a visible dialog; never click a primary CTA."""
    acted = False
    try:
        page.keyboard.press("Escape")
        acted = True
    except Exception:
        pass
    selectors = (
        '[role="dialog"] button[aria-label*="lose" i]',
        'button[aria-label*="lose" i]',
        '[role="dialog"] [aria-label="Close"]',
    )
    for selector in selectors:
        try:
            items = page.locator(selector).filter(visible=True)
            if items.count():
                items.first.evaluate("el => el.click()")
                acted = True
                break
        except Exception:
            continue
    return acted


def click_first(page, names):
    """Rung (b): one pointer-free click on the first visible matching button."""
    pattern = re.compile("^(?:" + "|".join(re.escape(name) for name in names) + ")$", re.I)
    try:
        items = page.get_by_role("button", name=pattern).filter(visible=True)
        if items.count():
            items.first.evaluate("el => el.click()")
            return True
    except Exception:
        pass
    return False


def add_recovery(events, identity_id, rung, screen=None, detail=None):
    event = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "identity_id": identity_id,
        "step": "recovery",
        "status": rung,
    }
    if screen:
        event["screen"] = screen
    if detail:
        event["detail"] = detail
    if events is not None:
        events.append(event)
    return event


def write_json_evidence(folder, label, payload):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{time.strftime('%Y%m%dT%H%M%S')}-{label}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
