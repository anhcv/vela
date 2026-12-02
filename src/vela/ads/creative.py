"""Assemble one ad's copy from keywords, model material and a safe fallback.

Pure functions: no network, no database, no clock. The caller hands in the page
facts, whatever the model produced, and the ad group's keywords; the rules decide
what survives. That is what makes the ladder testable without a model and the
fallback trustworthy when the model is wrong.

Order is the mentor's, and it is the whole point:

1. verbatim keywords, highest search volume first, at most six, and only an
   exact duplicate is dropped (a real query is never quietly merged with a near
   one);
2. model sentences, in the order the model gave them;
3. the generic pool, so an ad is never short.

A sentence that is more than 60% the same words as one already accepted is a
waste of a slot and is dropped. Every slot is then de-duplicated once more and
pushed together, because Google rejects the whole ad for one duplicate pair.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

MAX_HEADLINES = 15
MIN_HEADLINES = 3
MAX_HEADLINE_CHARS = 30
MAX_DESCRIPTIONS = 4
MIN_DESCRIPTIONS = 2
MAX_DESCRIPTION_CHARS = 90
MAX_SITELINKS = 6
MIN_SITELINKS = 4
MAX_SITELINK_CHARS = 25
MAX_SITELINK_DESC_CHARS = 35
MAX_CALLOUTS = 4
MAX_CALLOUT_CHARS = 25
KEYWORD_HEADLINES = 6
SIMILARITY_MAX = 0.6
PATH1 = "shop"
MAX_PATH_CHARS = 15

BANNED_PATTERNS = (
    r"free\s*ship", r"free\s*deliver", r"freeship", r"money\s*back", r"refund",
    r"\b\d+\s*[- ]?\s*day\b", r"guarantee", r"warranty", r"promo\s*code",
    r"\bcoupon\b", r"\bdiscount\b", r"%\s*off", r"best\s*price",
    r"cheapest", r"lowest\s*price", r"24/7",
)
_BANNED = tuple(re.compile(pattern, re.IGNORECASE) for pattern in BANNED_PATTERNS)

HEADLINE_POOL = (
    "{B} Online Store", "Shop {T} Online", "{T} For Every Day",
    "Shop The {T} Collection", "New {T} Arrivals", "Official {B} Store",
    "Shop {B} {T}", "Explore {T} Styles", "{T} Made To Last", "Discover {B}",
    "Shop {B} Today", "Everyday {T} Essentials", "{T} You Will Love",
    "Shop The Collection", "Browse {T} Styles", "The {T} Collection",
    "See The Full Range", "Shop Online Today",
)
DESCRIPTION_POOL = (
    "Shop {T} at {B}. Explore the full collection online.",
    "New {T} styles are added regularly. Find your next favorite at {B}.",
    "{B} brings {T} for everyday wear. Shop the collection online.",
    "Browse the full {B} range and shop {T} online today.",
    "See every style in one place. Shop {T} at {B} online.",
)
SITELINK_POOL = (
    {"text": "Shop All", "description1": "The full range", "description2": "Browse every style"},
    {"text": "New Arrivals", "description1": "Fresh styles", "description2": "Just added"},
    {"text": "The Collection", "description1": "See all styles", "description2": "Shop the range"},
    {"text": "Shop Online", "description1": "Buy from the store", "description2": "Order online today"},
    {"text": "Browse Store", "description1": "Explore the shop", "description2": "Every category"},
    {"text": "View Products", "description1": "See what is new", "description2": "Shop the store"},
)
CALLOUT_POOL = ("Shop Online", "Full Collection", "New Arrivals", "Official Store")
BRAND_KEYWORD_HEADLINES = 10
SNIPPET_HEADER = "Types"
MIN_SNIPPET_VALUES = 3

BRAND_HEADLINE_POOL = (
    "{B}", "Shop {B}", "Buy {B}", "{B} Store", "{B} Online", "Discover {B}",
    "Explore {B}", "Shop {B} Today", "{B} Collection", "The {B} Shop",
    "{B} Official Site", "Shop The {B} Range", "{B} New Arrivals",
    "Browse {B} Online", "{B} Online Store", "See {B} Online",
    "Shop {B} Prints", "Find {B} Favourites", "{T} at {B}", "Shop {T} at {B}",
)
BRAND_DESCRIPTION_POOL = (
    "Shop {BRAND} online. Browse the full range and find your next favourite.",
    "The official {BRAND} store online. See every style in one place.",
    "Discover {BRAND} online today. New pieces are added to the store regularly.",
    "Browse the {BRAND} collection and shop online.",
)


class CreativeError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _text(value, limit) -> str:
    return " ".join(str(value or "").split())[:limit].strip()


def fit(value, limit: int) -> str:
    """Trim to a whole word inside the limit, never mid-word."""
    text = " ".join(str(value or "").split())
    if not text:
        return ""
    if len(text) <= limit:
        return text.strip(" ,;:-")
    kept, used = [], 0
    for word in text.split(" "):
        extra = len(word) + (1 if kept else 0)
        if used + extra > limit:
            break
        kept.append(word)
        used += extra
    if not kept:
        return text[:limit].strip(" ,;:-")
    return " ".join(kept).strip(" ,;:-")


def tokens(value) -> set:
    return {token for token in re.split(r"[^a-z0-9']+", str(value or "").casefold())
            if len(token) > 1}


def similarity(left, right) -> float:
    first, second = tokens(left), tokens(right)
    if not first or not second:
        return 0.0
    return len(first & second) / float(len(first | second))


def banned(value) -> str:
    """Return the pattern that forbids this text, or an empty string."""
    text = str(value or "")
    for pattern in _BANNED:
        if pattern.search(text):
            return pattern.pattern
    return ""


def _brand_parts(facts, brand) -> tuple:
    name = _text(brand or facts.get("brand") or "Shop", 30)
    short = _text(re.split(r"[.]", name)[0], 24) or name
    # "Art-O-Rama Shop" reads as "Art-O-Rama" in a headline; trailing generic
    # words only repeat what the template already says.
    trimmed = re.sub(r"\s+(shop|store|official|online)$", "", short, flags=re.IGNORECASE)
    short = trimmed or short
    product = _text(facts.get("product_type") or "Product", 24) or "Product"
    return name, short, product


def paths(brand) -> tuple:
    value = re.sub(r"[^A-Za-z0-9]", "", str(brand or ""))
    return PATH1, (value[:MAX_PATH_CHARS] or "store")


def _keyword_items(keywords) -> list:
    items = []
    for entry in keywords or []:
        text = entry.get("text") or entry.get("keyword") if isinstance(entry, dict) else entry
        value = _text(text, 80)
        if not value:
            continue
        volume = entry.get("search_volume") if isinstance(entry, dict) else 0
        try:
            volume = int(volume or 0)
        except (TypeError, ValueError):
            volume = 0
        items.append({"text": value, "volume": volume})
    # Highest volume first; never by bid, never by ad group.
    items.sort(key=lambda item: (-item["volume"], item["text"].casefold()))
    return items


def _push(headlines, text, limit, strict: bool) -> bool:
    """Append if it is new, allowed and (when strict) not too similar."""
    value = fit(text, limit)
    if not value or banned(value):
        return False
    folded = value.casefold()
    if any(item.casefold() == folded for item in headlines):
        return False
    if strict and any(similarity(value, item) > SIMILARITY_MAX for item in headlines):
        return False
    headlines.append(value)
    return True


def assemble(facts: dict, generated: dict | None, keywords, *, brand=None) -> dict:
    """Return the four copy lists plus how much of it was model-written."""
    name, short, product = _brand_parts(facts, brand)
    values = {
        "B": short,
        "T": product,
        "BRAND": name,
    }
    generated = generated if isinstance(generated, dict) else {}
    dropped = {"banned": 0, "similar": 0, "duplicate": 0, "empty": 0}
    ai_items = 0
    total_ai = sum(len(generated.get(key) or []) for key in
                   ("headlines", "descriptions", "sitelinks", "callouts")) or 0

    headlines = []
    for item in _keyword_items(keywords)[:KEYWORD_HEADLINES]:
        if not _push(headlines, item["text"], MAX_HEADLINE_CHARS, strict=False):
            dropped["duplicate"] += 1
    for text in generated.get("headlines") or []:
        if len(headlines) >= MAX_HEADLINES:
            break
        if _push(headlines, text, MAX_HEADLINE_CHARS, strict=True):
            ai_items += 1
        else:
            dropped["similar"] += 1
    for text in HEADLINE_POOL:
        if len(headlines) >= MAX_HEADLINES:
            break
        value = text.format(**values)
        if not _push(headlines, value, MAX_HEADLINE_CHARS, strict=True):
            if len(headlines) < MIN_HEADLINES:
                _push(headlines, value, MAX_HEADLINE_CHARS, strict=False)

    descriptions = []
    for text in generated.get("descriptions") or []:
        if len(descriptions) >= MAX_DESCRIPTIONS:
            break
        if _push(descriptions, text, MAX_DESCRIPTION_CHARS, strict=False):
            ai_items += 1
    for text in DESCRIPTION_POOL:
        if len(descriptions) >= MAX_DESCRIPTIONS:
            break
        _push(descriptions, text.format(**values), MAX_DESCRIPTION_CHARS, strict=False)

    sitelinks = []
    for entry in generated.get("sitelinks") or []:
        if len(sitelinks) >= MAX_SITELINKS:
            break
        if _push_sitelink(sitelinks, entry):
            ai_items += 1
    for entry in SITELINK_POOL:
        if len(sitelinks) >= MAX_SITELINKS:
            break
        _push_sitelink(sitelinks, entry)

    callouts = []
    for text in generated.get("callouts") or []:
        if len(callouts) >= MAX_CALLOUTS:
            break
        if _push(callouts, text, MAX_CALLOUT_CHARS, strict=False):
            ai_items += 1
    for text in CALLOUT_POOL:
        if len(callouts) >= MAX_CALLOUTS:
            break
        _push(callouts, text, MAX_CALLOUT_CHARS, strict=False)

    if total_ai and ai_items >= max(3, total_ai // 2):
        source = "ai"
    elif ai_items:
        source = "mixed"
    else:
        source = "fallback"
    return {
        "headlines": headlines[:MAX_HEADLINES],
        "descriptions": descriptions[:MAX_DESCRIPTIONS],
        "sitelinks": sitelinks[:MAX_SITELINKS],
        "callouts": callouts[:MAX_CALLOUTS],
        "source": source,
        "written_by_model": ai_items,
        "dropped": dropped,
    }


def brand_words(brand) -> set:
    return {word for word in re.split(r"[^a-z0-9]+", str(brand or "").casefold())
            if len(word) > 2}


def has_brand(text, brand) -> bool:
    lowered = str(text or "").casefold()
    return any(word in lowered for word in brand_words(brand))


SNIPPET_BLOCKED = {"shop", "store", "online", "official", "the", "com", "www",
                   "net", "org", "and", "for", "with", "your", "you"}


def _compact(value) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())


def snippet_values(facts: dict, keywords, brand, limit: int = 6) -> list:
    """Structured snippet values taken only from what the page or the planner said.

    A value must survive two filters: it may not be the brand spelled differently,
    and it must still say something after the brand words are removed.
    """
    blocked = brand_words(brand) | SNIPPET_BLOCKED
    compact_brand = _compact(brand)
    values = []
    product = _text((facts or {}).get("product_type"), 20)
    if product:
        values.append(product)
    for item in keywords or []:
        text = item.get("text") if isinstance(item, dict) else item
        words = [word for word in re.split(r"[^A-Za-z0-9]+", str(text or ""))
                 if len(word) > 1 and word.casefold() not in blocked]
        value = " ".join(words).strip()
        compact = _compact(value)
        if not compact or compact in compact_brand:
            continue
        if 3 <= len(value) <= 25 and value.casefold() not in {v.casefold() for v in values}:
            values.append(value)
    values = values[:limit]
    return values if len(values) >= MIN_SNIPPET_VALUES else []


def assemble_brand(facts: dict, keywords, brand, generated: dict | None = None) -> dict:
    """Brand-only copy: keywords fill the headlines, brand sentences fill the rest."""
    name, short, product = _brand_parts(facts, brand)
    values = {"B": short, "T": product, "BRAND": name}
    generated = generated if isinstance(generated, dict) else {}
    texts = [(item.get("text") or item.get("keyword")) if isinstance(item, dict)
             else item for item in keywords or []]

    headlines, written_by_model = [], 0
    for text in texts:
        if len(headlines) >= BRAND_KEYWORD_HEADLINES:
            break
        _push(headlines, text, MAX_HEADLINE_CHARS, strict=False)
    for text in generated.get("headlines") or []:
        if len(headlines) >= MAX_HEADLINES:
            break
        if _push(headlines, text, MAX_HEADLINE_CHARS, strict=True):
            written_by_model += 1
    for template in BRAND_HEADLINE_POOL:
        if len(headlines) >= MAX_HEADLINES:
            break
        _push(headlines, template.format(**values), MAX_HEADLINE_CHARS, strict=False)
    while len(headlines) < MIN_HEADLINES:
        headlines.append(fit(short, MAX_HEADLINE_CHARS))

    descriptions = []
    for text in generated.get("descriptions") or []:
        if len(descriptions) >= MAX_DESCRIPTIONS:
            break
        if has_brand(text, brand) and _push(descriptions, text, MAX_DESCRIPTION_CHARS,
                                            strict=False):
            written_by_model += 1
    for template in BRAND_DESCRIPTION_POOL:
        if len(descriptions) >= MAX_DESCRIPTIONS:
            break
        _push(descriptions, template.format(**values), MAX_DESCRIPTION_CHARS,
              strict=False)

    sitelinks, callouts = [], []
    for entry in generated.get("sitelinks") or []:
        if len(sitelinks) >= MAX_SITELINKS:
            break
        if _push_sitelink(sitelinks, entry):
            written_by_model += 1
    for entry in SITELINK_POOL:
        if len(sitelinks) >= MAX_SITELINKS:
            break
        _push_sitelink(sitelinks, entry)
    for text in generated.get("callouts") or []:
        if len(callouts) >= MAX_CALLOUTS:
            break
        if _push(callouts, text, MAX_CALLOUT_CHARS, strict=False):
            written_by_model += 1
    for text in CALLOUT_POOL:
        if len(callouts) >= MAX_CALLOUTS:
            break
        _push(callouts, text, MAX_CALLOUT_CHARS, strict=False)

    return {
        "headlines": headlines[:MAX_HEADLINES],
        "descriptions": descriptions[:MAX_DESCRIPTIONS],
        "sitelinks": sitelinks[:MAX_SITELINKS],
        "callouts": callouts[:MAX_CALLOUTS],
        "snippets": snippet_values(facts, keywords, brand),
        "source": "ai" if written_by_model >= 3 else ("mixed" if written_by_model
                                                      else "fallback"),
        "written_by_model": written_by_model,
        "dropped": {"banned": 0, "similar": 0, "duplicate": 0, "empty": 0},
    }


def _push_sitelink(items, entry) -> bool:
    if isinstance(entry, str):
        entry = {"text": entry}
    if not isinstance(entry, dict):
        return False
    text = fit(entry.get("text"), MAX_SITELINK_CHARS)
    if not text or banned(text):
        return False
    if any(item["text"].casefold() == text.casefold() for item in items):
        return False
    first = fit(entry.get("description1") or entry.get("d1"), MAX_SITELINK_DESC_CHARS)
    second = fit(entry.get("description2") or entry.get("d2"), MAX_SITELINK_DESC_CHARS)
    items.append({"text": text,
                  "description1": "" if banned(first) else first,
                  "description2": "" if banned(second) else second})
    return True


def build_rsa(facts: dict, copy: dict, final_url: str, *, brand=None) -> dict:
    name, short, _product = _brand_parts(facts, brand)
    path1, path2 = paths(short)
    return {
        "headlines": list(copy.get("headlines") or []),
        "descriptions": list(copy.get("descriptions") or []),
        "path1": path1,
        "path2": path2,
        "final_url": str(final_url or "").strip(),
    }


def validate_rsa(rsa, max_headlines: int = MAX_HEADLINES) -> list:
    errors = []
    headlines = rsa.get("headlines") if isinstance(rsa, dict) else None
    if not isinstance(headlines, list):
        errors.append({"code": "headlines_missing"})
        headlines = []
    if len(headlines) < MIN_HEADLINES:
        errors.append({"code": "too_few_headlines", "count": len(headlines)})
    if len(headlines) > max_headlines:
        errors.append({"code": "too_many_headlines", "count": len(headlines)})
    seen = set()
    for text in headlines:
        if not isinstance(text, str) or not text.strip():
            errors.append({"code": "headline_empty"})
            continue
        if len(text) > MAX_HEADLINE_CHARS:
            errors.append({"code": "headline_too_long", "text": text,
                           "length": len(text)})
        folded = text.casefold()
        if folded in seen:
            errors.append({"code": "duplicate_headline", "text": text})
        seen.add(folded)
        if banned(text):
            errors.append({"code": "headline_banned", "text": text})

    descriptions = rsa.get("descriptions") if isinstance(rsa, dict) else None
    if not isinstance(descriptions, list):
        errors.append({"code": "descriptions_missing"})
        descriptions = []
    if len(descriptions) < MIN_DESCRIPTIONS:
        errors.append({"code": "too_few_descriptions", "count": len(descriptions)})
    if len(descriptions) > MAX_DESCRIPTIONS:
        errors.append({"code": "too_many_descriptions", "count": len(descriptions)})
    seen_descriptions = set()
    for text in descriptions:
        if not isinstance(text, str) or not text.strip():
            errors.append({"code": "description_empty"})
            continue
        if len(text) > MAX_DESCRIPTION_CHARS:
            errors.append({"code": "description_too_long", "text": text,
                           "length": len(text)})
        folded = text.casefold()
        if folded in seen_descriptions:
            errors.append({"code": "duplicate_description", "text": text})
        seen_descriptions.add(folded)
        if banned(text):
            errors.append({"code": "description_banned", "text": text})

    for name, limit in (("path1", MAX_PATH_CHARS), ("path2", MAX_PATH_CHARS)):
        value = rsa.get(name) if isinstance(rsa, dict) else None
        if value in (None, ""):
            continue
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9]+", value):
            errors.append({"code": "path_invalid", "field": name})
        elif len(value) > limit:
            errors.append({"code": "path_too_long", "field": name,
                           "length": len(value)})

    final_url = str((rsa.get("final_url") if isinstance(rsa, dict) else "") or "").strip()
    if not final_url:
        errors.append({"code": "missing_url"})
    else:
        parts = urlsplit(final_url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            errors.append({"code": "invalid_url"})
    return errors


def review(rsas) -> dict:
    items = []
    for index, rsa in enumerate(rsas if isinstance(rsas, list) else []):
        errors = validate_rsa(rsa)
        items.append({"index": index, "valid": not errors, "errors": errors})
    return {"valid": all(item["valid"] for item in items) and bool(items),
            "count": len(items), "rsas": items}


def validate_assets(sitelinks, callouts) -> list:
    errors = []
    if not isinstance(sitelinks, list) or not MIN_SITELINKS <= len(sitelinks) <= MAX_SITELINKS:
        errors.append({"code": "sitelink_count",
                       "count": len(sitelinks) if isinstance(sitelinks, list) else 0})
    seen = set()
    for entry in sitelinks if isinstance(sitelinks, list) else []:
        if not isinstance(entry, dict):
            errors.append({"code": "sitelink_invalid"})
            continue
        text = str(entry.get("text") or "")
        if not text or len(text) > MAX_SITELINK_CHARS:
            errors.append({"code": "sitelink_text_invalid", "text": text})
        if text.casefold() in seen:
            errors.append({"code": "duplicate_sitelink", "text": text})
        seen.add(text.casefold())
        for field in ("description1", "description2"):
            value = str(entry.get(field) or "")
            if value and len(value) > MAX_SITELINK_DESC_CHARS:
                errors.append({"code": "sitelink_description_too_long", "field": field})
            if value and banned(value):
                errors.append({"code": "sitelink_banned", "field": field})
        if banned(text):
            errors.append({"code": "sitelink_banned", "field": "text"})
    if not isinstance(callouts, list) or not 2 <= len(callouts) <= MAX_CALLOUTS:
        errors.append({"code": "callout_count",
                       "count": len(callouts) if isinstance(callouts, list) else 0})
    seen_callouts = set()
    for text in callouts if isinstance(callouts, list) else []:
        value = str(text or "")
        if not value or len(value) > MAX_CALLOUT_CHARS:
            errors.append({"code": "callout_text_invalid", "text": value})
        if value.casefold() in seen_callouts:
            errors.append({"code": "duplicate_callout", "text": value})
        seen_callouts.add(value.casefold())
        if banned(value):
            errors.append({"code": "callout_banned", "text": value})
    return errors
