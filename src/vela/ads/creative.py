"""Offline RSA templates and validation.

Creative generation is deterministic and template-based: no model calls in the
pilot. The template produces two RSAs of eight headlines and three descriptions
from facts already present in the offer, and the validator enforces Google's
limits plus the plan's stricter review rules.
"""

from __future__ import annotations

from urllib.parse import urlsplit

MAX_HEADLINES = 15
MIN_HEADLINES = 3
MAX_HEADLINE_CHARS = 30
MAX_DESCRIPTIONS = 4
MIN_DESCRIPTIONS = 2
MAX_DESCRIPTION_CHARS = 90


class CreativeError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _text(value, limit) -> str:
    return " ".join(str(value or "").split())[:limit].strip()


def _brand(offer) -> tuple:
    brand = _text(offer.get("brand_name") or "Shop", 30) or "Shop"
    short = _text(brand.split(".")[0], 24) or brand
    return brand, short


def _rsa(headlines, descriptions, final_url) -> dict:
    return {"headlines": headlines, "descriptions": descriptions,
            "final_url": final_url}


def build_rsas(offer: dict, category: str = "Denim") -> list:
    """Two valid RSAs built only from offer facts and a category label."""
    brand, short = _brand(offer)
    category = _text(category or "Denim", 18) or "Denim"
    link = str(offer.get("link") or "").strip()
    if not link:
        raise CreativeError("missing_url", "The offer has no final URL for the RSA.")
    first = _rsa(
        headlines=[
            brand,
            _text("Shop " + category + " Online", 30),
            _text("Premium " + category + " Styles", 30),
            "Find Your Perfect Fit",
            _text("New " + category + " Arrivals", 30),
            _text(category + " For Every Day", 30),
            "Explore The Collection",
            _text("Shop " + short + " Today", 30),
        ],
        descriptions=[
            _text("Shop premium " + category.lower() + " at " + brand
                  + ". Find your perfect fit today.", 90),
            _text("Explore new " + category.lower() + " arrivals and everyday styles at "
                  + brand + ".", 90),
            _text("Quality " + category.lower()
                  + " for every occasion. Shop the collection online.", 90),
        ],
        final_url=link,
    )
    second = _rsa(
        headlines=[
            brand,
            _text("Classic " + category + " Style", 30),
            "Upgrade Your Wardrobe",
            "Everyday " + category + " Looks",
            "Shop The New Collection",
            "Made For Everyday Wear",
            _text("Discover " + short, 30),
            _text("Shop " + category + " Now", 30),
        ],
        descriptions=[
            _text("Discover premium " + category.lower() + " at " + brand
                  + ". Shop classic and modern styles.", 90),
            _text("New " + category.lower() + " arrivals for every day. Find your fit at "
                  + brand + ".", 90),
            _text("Quality " + category.lower()
                  + " for every occasion. Shop the collection online.", 90),
        ],
        final_url=link,
    )
    result = [first, second]
    for index, rsa in enumerate(result):
        errors = validate_rsa(rsa)
        if errors:
            raise CreativeError("template_invalid",
                                "Generated RSA " + str(index) + " is invalid: "
                                + "; ".join(error["code"] for error in errors))
    return result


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

    descriptions = rsa.get("descriptions") if isinstance(rsa, dict) else None
    if not isinstance(descriptions, list):
        errors.append({"code": "descriptions_missing"})
        descriptions = []
    if len(descriptions) < MIN_DESCRIPTIONS:
        errors.append({"code": "too_few_descriptions", "count": len(descriptions)})
    if len(descriptions) > MAX_DESCRIPTIONS:
        errors.append({"code": "too_many_descriptions", "count": len(descriptions)})
    for text in descriptions:
        if not isinstance(text, str) or not text.strip():
            errors.append({"code": "description_empty"})
            continue
        if len(text) > MAX_DESCRIPTION_CHARS:
            errors.append({"code": "description_too_long", "text": text,
                           "length": len(text)})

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
