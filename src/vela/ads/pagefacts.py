"""Read a landing page into deterministic product facts.

The copy layer never asks a model to invent a product. It asks this module what
the store actually sells, then hands those facts to the model. Three sources are
tried in order and each one is cheap:

1. `/products.json` — every Shopify storefront serves it; titles and
   `product_type` are already structured.
2. JSON-LD `Product` blocks in the HTML.
3. `h1`/`h2` headings.

When all three are empty the product type is inferred from the campaign
keywords, which is the mentor's fallback. The module never raises for a page it
cannot read: it returns a fact set with `facts_source="none"` so the copy layer
can fall back instead of failing the run.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from html import unescape
from urllib.parse import urlsplit

MAX_PRODUCTS = 12
MAX_HEADINGS = 12
DEFAULT_TIMEOUT = 10.0
DEFAULT_MAX_BYTES = 1_000_000
USER_AGENT = "VelaAds/1.0 (+https://vela.local)"
STOPWORDS = {
    "a", "an", "and", "the", "for", "with", "of", "to", "in", "on", "best",
    "buy", "cheap", "online", "shop", "store", "sale", "official", "near",
    "me", "mens", "men", "womens", "women", "kids", "new", "top", "uk",
}
MODIFIERS = {"jeans", "denim", "shirt", "dress", "shoes", "bag", "jewelry"}


class PageFactsError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _text(value, limit=200) -> str:
    return " ".join(str(value or "").split())[:limit].strip()


def strip_tags(value: str) -> str:
    return _text(unescape(re.sub(r"<[^>]+>", " ", str(value or ""))))


def domain_of(link: str) -> str:
    parts = urlsplit(str(link or "").strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise PageFactsError("invalid_link", "The final URL is not an absolute http(s) URL.")
    return parts.hostname.lower()


def _http_fetch(url: str, timeout: float = DEFAULT_TIMEOUT,
                max_bytes: int = DEFAULT_MAX_BYTES):
    """Return (status, text). Any transport error is a status of 0."""
    import urllib.error
    import urllib.request

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                                   "Accept": "application/json,text/html"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                body = body[:max_bytes]
            return int(getattr(response, "status", 200) or 200), body.decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return int(exc.code or 0), ""
    except Exception:  # noqa: BLE001 - a page we cannot read is not a crash
        return 0, ""


def _json(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def og_image(html: str) -> str:
    for pattern in (r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
                    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']'):
        match = re.search(pattern, str(html or ""), re.IGNORECASE)
        if match:
            return unescape(match.group(1)).strip()
    return ""


def _http_bytes(url: str, timeout: float = DEFAULT_TIMEOUT,
                max_bytes: int = 2_000_000):
    import urllib.error
    import urllib.request

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                                   "Accept": "image/*"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(max_bytes + 1)[:max_bytes]
            return (int(getattr(response, "status", 200) or 200), body,
                    response.headers.get("Content-Type", ""))
    except Exception:  # noqa: BLE001 - an image we cannot read is optional
        return 0, b"", ""


IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


def fetch_image(link: str, dest_dir, *, fetch=None, fetch_bytes=None,
                timeout: float = DEFAULT_TIMEOUT,
                max_bytes: int = 2_000_000) -> dict | None:
    """Download the storefront's social image once and cache it on disk.

    Images are optional: every failure returns None and the campaign ships
    without them.
    """
    from pathlib import Path

    domain = domain_of(link)
    fetch = fetch or _http_fetch
    fetch_bytes = fetch_bytes or _http_bytes
    status, html = fetch("https://" + domain + "/", timeout, DEFAULT_MAX_BYTES)
    if status != 200 or not html:
        return None
    url = og_image(html)
    if not url:
        return None
    if url.startswith("//"):
        url = "https:" + url
    elif url.startswith("/"):
        url = "https://" + domain + url
    elif not url.lower().startswith("http"):
        return None
    status, data, content_type = fetch_bytes(url, timeout, max_bytes)
    if status != 200 or not data:
        return None
    mime = str(content_type or "").split(";")[0].strip().lower()
    suffix = IMAGE_TYPES.get(mime)
    if suffix is None:
        return None
    folder = Path(dest_dir)
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    path = folder / (digest[:16] + "." + suffix)
    path.write_bytes(data)
    return {"sha": digest, "mime": mime, "path": str(path), "bytes": len(data)}


def _products_from_json(text) -> list:
    data = _json(text)
    if not isinstance(data, dict):
        return []
    rows = data.get("products")
    if not isinstance(rows, list):
        return []
    items = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = _text(row.get("title"), 120)
        if not title:
            continue
        items.append({"title": title, "type": _text(row.get("product_type"), 40)})
        if len(items) >= MAX_PRODUCTS:
            break
    return items


def _jsonld_blocks(html: str) -> list:
    blocks = []
    for match in re.finditer(
            r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
            html, re.IGNORECASE | re.DOTALL):
        data = _json(match.group(1))
        if isinstance(data, (dict, list)):
            blocks.append(data)
    return blocks


def _walk_names(node, found):
    if isinstance(node, list):
        for item in node:
            _walk_names(item, found)
        return
    if not isinstance(node, dict):
        return
    kind = node.get("@type")
    kinds = kind if isinstance(kind, list) else [kind]
    if any(isinstance(value, str) and "Product" in value for value in kinds):
        name = _text(node.get("name"), 120)
        if name and name not in found:
            found.append(name)
    for value in node.values():
        if isinstance(value, (dict, list)):
            _walk_names(value, found)


def _products_from_jsonld(blocks) -> list:
    found = []
    for block in blocks:
        _walk_names(block, found)
    return [{"title": name, "type": ""} for name in found[:MAX_PRODUCTS]]


def _headings(html: str) -> list:
    found = []
    for match in re.finditer(r"<h[123][^>]*>(.*?)</h[123]>", html, re.IGNORECASE | re.DOTALL):
        value = strip_tags(match.group(1))
        if value and 2 <= len(value) <= 80 and value.casefold() not in {x.casefold() for x in found}:
            found.append(value)
        if len(found) >= MAX_HEADINGS:
            break
    return found


def brand_tokens(brand: str) -> set:
    return {token for token in re.split(r"[^a-z0-9]+", str(brand or "").casefold()) if token}


GENERIC_WORDS = {"shop", "store", "online", "official", "site", "brand", "inc",
                 "llc", "com", "www"}


def type_from_keywords(keywords, brand: str = "") -> str:
    """Most frequent meaningful token (the mentor's keyword fallback).

    Brand words are not excluded here: a brand may legitimately carry the
    product word ("Art-O-Rama" sells art), and frequency separates it from
    generic words like "shop" or "online".
    """
    blocked = STOPWORDS | GENERIC_WORDS
    compact_brand = re.sub(r"[^a-z0-9]+", "", str(brand or "").casefold())
    counts = {}
    for keyword in keywords or []:
        text = keyword.get("keyword") if isinstance(keyword, dict) else keyword
        for token in re.split(r"[^a-z0-9]+", str(text or "").casefold()):
            if not token or token in blocked or len(token) < 3:
                continue
            # A piece of the brand name ("rama" in "artoramashop") is not a
            # product word; a brand-only keyword set must not invent one.
            if compact_brand and token in compact_brand:
                continue
            counts[token] = counts.get(token, 0) + 1
    if not counts:
        return ""
    return max(counts.items(), key=lambda item: (item[1], item[0]))[0]


def _type_from_products(products, brand: str) -> str:
    blocked = brand_tokens(brand)
    counts = {}
    for item in products:
        value = _text(item.get("type"), 40)
        words = {token for token in re.split(r"[^a-z0-9]+", value.casefold()) if token}
        if not value or (words and words <= blocked):
            continue
        counts[value] = counts.get(value, 0) + 1
    if not counts:
        return ""
    return max(counts.items(), key=lambda item: (item[1], item[0]))[0]


def _title(value: str) -> str:
    words = [word for word in str(value or "").split() if word]
    if not words:
        return ""
    return " ".join(word[:1].upper() + word[1:] for word in words)[:40]


def page_hash(facts: dict) -> str:
    body = {key: facts.get(key) for key in ("domain", "product_type", "products", "headings")}
    blob = json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def read(link: str, *, brand: str = "", keywords=None, fetch=None,
         timeout: float = DEFAULT_TIMEOUT, max_bytes: int = DEFAULT_MAX_BYTES,
         now=None) -> dict:
    """Return one deterministic fact set for a landing page."""
    domain = domain_of(link)
    fetch = fetch or _http_fetch
    base = "https://" + domain

    products, source = [], "none"
    status, text = fetch(base + "/products.json?limit=20", timeout, max_bytes)
    if status == 200:
        products = _products_from_json(text)
        if products:
            source = "products_json"

    html = ""
    if source == "none":
        status, html = fetch(base + "/", timeout, max_bytes)
        if status == 200 and html:
            products = _products_from_jsonld(_jsonld_blocks(html))
            if products:
                source = "jsonld"

    headings = _headings(html) if html else []
    if source == "none" and headings:
        source = "headings"

    product_type = _type_from_products(products, brand)
    if not product_type:
        product_type = type_from_keywords(keywords, brand)
        if product_type and source == "none":
            source = "keywords"
    product_type = _title(product_type) or "Product"

    stamp = now or datetime.now(timezone.utc)
    facts = {
        "domain": domain,
        "brand": _text(brand, 60),
        "product_type": product_type,
        "products": products[:MAX_PRODUCTS],
        "headings": headings[:MAX_HEADINGS],
        "facts_source": source,
        "fetched_at": stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    facts["page_hash"] = page_hash(facts)
    return facts


PRICE = re.compile(r'"price"\s*:\s*"?([0-9]+(?:\.[0-9]+)?)"?', re.IGNORECASE)
PRICE_META = re.compile(r'(?:og:price:amount|itemprop="price")[^>]*content="([0-9.]+)"',
                        re.IGNORECASE)


def _prices_from_json(text) -> list:
    data = _json(text)
    rows = (data or {}).get("products") if isinstance(data, dict) else None
    prices = []
    for row in rows or []:
        for variant in (row or {}).get("variants") or []:
            try:
                prices.append(float(variant.get("price")))
            except (TypeError, ValueError):
                continue
    return prices


TAG_RE = re.compile(r"<[^>]+>")
MONEY = re.compile(r"[$£€]\s?(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)")
VND = re.compile(r"(\d{1,3}(?:\.\d{3})+)\s?(?:₫|đ|VND)", re.IGNORECASE)


def _text_prices(html: str, low: float = 5, high: float = 5_000) -> list:
    """Prices a theme renders as text, which survive the JSON endpoints being closed.

    A product card usually repeats its price (markup plus hover block), while a
    shipping threshold or an identifier appears once. Keeping values that repeat
    and dropping the implausible ones is what makes the median usable.
    """
    text = TAG_RE.sub(" ", str(html or ""))
    counts = {}
    for raw in MONEY.findall(text):
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            continue
        if low <= value <= high:
            counts[value] = counts.get(value, 0) + 1
    repeated = [value for value, count in counts.items() if count >= 2]
    chosen = repeated or list(counts)
    return sorted(chosen)[:200]


def read_aov(link: str, *, fetch=None, fetch_bytes=None, timeout: float = DEFAULT_TIMEOUT,
             max_bytes: int = DEFAULT_MAX_BYTES, now=None) -> dict:
    """Estimate the order value from the prices the storefront publishes.

    A brand store usually sells one thing, so the median product price is a
    defensible starting AOV; it is labelled as measured from the page, never as a
    real average order value, which only the first orders can tell.
    """
    domain = domain_of(link)
    fetch = fetch or _http_fetch
    prices, source = [], "none"
    status, text = fetch("https://" + domain + "/products.json?limit=50", timeout,
                         max_bytes)
    if status == 200:
        prices = _prices_from_json(text)
        if prices:
            source = "products_json"
    if not prices:
        status, html = fetch("https://" + domain + "/", timeout, max_bytes)
        if status == 200 and html:
            prices = [float(value) for value in PRICE.findall(html)]
            prices += [float(value) for value in PRICE_META.findall(html)]
            prices = [value for value in prices if value > 0]
            if prices:
                source = "page_meta"
            else:
                # Themes render prices as text on the home page; Shopify closes
                # the JSON endpoints to us long before it closes HTML.
                prices = _text_prices(html)
                if len(prices) >= 3:
                    source = "page_text"
    prices = sorted(value for value in prices if value > 0)[:200]
    if not prices:
        return {"aov": None, "prices": 0, "source": "none"}
    middle = len(prices) // 2
    median = (prices[middle] if len(prices) % 2
              else (prices[middle - 1] + prices[middle]) / 2)
    return {"aov": int(round(median)), "prices": len(prices), "source": source,
            "min": int(prices[0]), "max": int(prices[-1])}


def is_empty(facts) -> bool:
    return not facts or facts.get("facts_source") in (None, "", "keywords", "none")
