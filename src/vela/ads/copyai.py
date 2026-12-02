"""Ask a model for copy shaped by the page facts, and cache the answer.

This module owns the network call and the cache, nothing else. It never decides
what copy is acceptable: it returns the model's raw material or `None`, and
`creative` applies the rules. That split is why an unavailable model is a
downgrade and not an outage.

The key and the model come from the environment; no key, identifier or endpoint
is ever written into the code or the database.
"""

from __future__ import annotations

import json
import os
import sqlite3
import urllib.error
import urllib.request
from datetime import datetime, timezone

from . import config, store

PROVIDERS = ("deepseek", "offline")
DEFAULT_PROVIDER = "deepseek"
DEFAULT_MODEL = "deepseek-chat"
DEFAULT_BASE_URL = "https://api.deepseek.com"
KEY_ENV = "DEEPSEEK_API_KEY"
MODEL_ENV = "VELA_COPY_MODEL"
BASE_ENV = "VELA_COPY_BASE_URL"
CACHE_TTL_DAYS = 30
MAX_HEADLINES = 15
MAX_DESCRIPTIONS = 4
MAX_SITELINKS = 6
MAX_CALLOUTS = 4

SYSTEM = (
    "You write Google Ads copy for a Shopify storefront. Use only the facts you "
    "are given. Never promise shipping terms, refunds, returns, discounts, "
    "coupons or guarantees. Never name a product that is not in the facts. "
    "Return one JSON object and nothing else."
)

INSTRUCTIONS = (
    "Write exactly 15 headlines (max 30 characters each), 4 descriptions "
    "(max 90 characters each), 6 sitelinks with text (max 25) plus "
    "description1 and description2 (max 35 each), and 4 callouts "
    "(max 25 characters each). Speak to a shopper, keep it concrete, and "
    "repeat the brand where it reads naturally. JSON shape: "
    '{"headlines": [str], "descriptions": [str], '
    '"sitelinks": [{"text": str, "description1": str, "description2": str}], '
    '"callouts": [str]}'
)


class CopyError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def settings_from_env(environ=None) -> dict:
    """Process environment first, then the repository .env file."""
    if environ is None:
        environ = {**config.read_env(), **os.environ}
    provider = str(environ.get("VELA_COPY_PROVIDER") or DEFAULT_PROVIDER).strip().lower()
    if provider not in PROVIDERS:
        provider = DEFAULT_PROVIDER
    return {
        "provider": provider,
        "model": str(environ.get(MODEL_ENV) or DEFAULT_MODEL).strip(),
        "base_url": str(environ.get(BASE_ENV) or DEFAULT_BASE_URL).strip().rstrip("/"),
        "key": str(environ.get(KEY_ENV) or "").strip(),
    }


def _text(value, limit=400) -> str:
    return " ".join(str(value or "").split())[:limit].strip()


def _strings(value, limit):
    if not isinstance(value, list):
        return []
    items = []
    for entry in value:
        if not isinstance(entry, str):
            continue
        text = _text(entry, limit)
        if text:
            items.append(text)
    return items


def _sitelinks(value):
    if not isinstance(value, list):
        return []
    items = []
    for entry in value:
        if isinstance(entry, str):
            entry = {"text": entry}
        if not isinstance(entry, dict):
            continue
        text = _text(entry.get("text") or entry.get("sitelink_text"), 25)
        if not text:
            continue
        items.append({
            "text": text,
            "description1": _text(entry.get("description1")
                                  or entry.get("d1") or entry.get("description"), 35),
            "description2": _text(entry.get("description2")
                                  or entry.get("d2"), 35),
        })
    return items


def normalize(payload) -> dict:
    """Coerce the model answer into the four lists, or refuse it."""
    if not isinstance(payload, dict):
        raise CopyError("bad_shape", "The model answer is not an object.")
    result = {
        "headlines": _strings(payload.get("headlines"), 200)[:MAX_HEADLINES],
        "descriptions": _strings(payload.get("descriptions"), 400)[:MAX_DESCRIPTIONS],
        "sitelinks": _sitelinks(payload.get("sitelinks"))[:MAX_SITELINKS],
        "callouts": _strings(payload.get("callouts"), 200)[:MAX_CALLOUTS],
    }
    if len(result["headlines"]) < 3:
        raise CopyError("bad_shape", "The model answer has fewer than three headlines.")
    return result


def _messages(facts) -> list:
    body = {
        "brand": facts.get("brand", ""),
        "domain": facts.get("domain", ""),
        "product_type": facts.get("product_type", ""),
        "products": [item.get("title", "") for item in facts.get("products") or []][:12],
        "headings": (facts.get("headings") or [])[:8],
    }
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": INSTRUCTIONS + "\n\nFacts:\n"
         + json.dumps(body, ensure_ascii=False)},
    ]


def _http_post(url, headers, body, timeout):
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return int(getattr(response, "status", 200) or 200), response.read().decode(
                "utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return int(exc.code or 0), ""
    except Exception:  # noqa: BLE001 - a failed call is a downgrade
        return 0, ""


def ask(facts, *, provider: str = DEFAULT_PROVIDER, model: str = DEFAULT_MODEL,
        key: str = "", base_url: str = DEFAULT_BASE_URL, post=None,
        timeout: float = 40.0) -> dict:
    """Return normalised model copy, or raise CopyError."""
    if provider == "offline":
        raise CopyError("offline", "The offline provider makes no model call.")
    if not key:
        raise CopyError("no_key", "No model key is configured.")
    post = post or _http_post
    body = json.dumps({
        "model": model,
        "messages": _messages(facts),
        "temperature": 0.7,
        "response_format": {"type": "json_object"},
    }, ensure_ascii=False).encode("utf-8")
    status, text = post(base_url + "/chat/completions",
                        {"Content-Type": "application/json",
                         "Authorization": "Bearer " + key}, body, timeout)
    if status != 200:
        raise CopyError("ai_error", "The model call returned status " + str(status) + ".")
    try:
        data = json.loads(text)
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise CopyError("ai_error", "The model answer is not a chat completion.") from None
    try:
        return normalize(json.loads(content))
    except ValueError:
        raise CopyError("bad_shape", "The model content is not JSON.") from None


def _age_days(stamp: str) -> float | None:
    try:
        then = datetime.strptime(str(stamp)[:19], "%Y-%m-%dT%H:%M:%S")
    except (TypeError, ValueError):
        return None
    return (datetime.now(timezone.utc).replace(tzinfo=None) - then).total_seconds() / 86400.0


def generate(db: sqlite3.Connection, facts: dict, *, provider: str = DEFAULT_PROVIDER,
             model: str = DEFAULT_MODEL, key: str = "", base_url: str = DEFAULT_BASE_URL,
             refresh: bool = False, post=None, now=None, ttl_days: int = CACHE_TTL_DAYS,
             timeout: float = 40.0) -> dict:
    """Return {payload, source, reason} and never raise for a model problem."""
    brand_key = str(facts.get("domain") or facts.get("brand") or "")
    page_hash = str(facts.get("page_hash") or "")
    stamp = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    base = {"provider": provider, "model": model, "brand_key": brand_key,
            "page_hash": page_hash}
    if not refresh and provider != "offline" and brand_key and page_hash:
        row = store.read_copy_cache(db, brand_key, page_hash, provider)
        if row is not None:
            age = _age_days(row.get("created_at"))
            if age is not None and age <= ttl_days:
                return {**base, "payload": row["payload"], "source": "cache",
                        "reason": "", "model": row.get("model") or model}
    try:
        payload = ask(facts, provider=provider, model=model, key=key,
                      base_url=base_url, post=post, timeout=timeout)
    except CopyError as exc:
        return {**base, "payload": None, "source": "unavailable",
                "reason": exc.code}
    if brand_key and page_hash:
        store.write_copy_cache(db, brand_key, page_hash, provider, model, payload, stamp)
    return {**base, "payload": payload, "source": "ai", "reason": ""}
