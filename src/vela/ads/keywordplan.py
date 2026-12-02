"""Turn measured keyword ideas into a keyword CSV.

Keyword Planner is the only honest source of two numbers the bid needs: how many
times a month the query is searched, and what the top of the page costs. This
module speaks to `KeywordPlanIdeaService`, maps each idea to one of the three
tiers and writes the CSV that `keywords.parse_csv` reads back.

Tiers are the mentor's: a query that carries the brand is Core Brand, a query of
three or more words is Long Tail, everything else is Product Terms.
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from urllib.parse import urlsplit

from . import keywords

GEO_US = "geoTargetConstants/2840"
LANGUAGE_EN = "languageConstants/1000"
NETWORK = "GOOGLE_SEARCH"
MICROS = 1_000_000
PER_GROUP = 6
STOPWORDS = {"for", "the", "and", "with", "of", "to", "in", "on", "a", "an"}
GENERIC_BRAND_WORDS = {"shop", "store", "online", "official", "co", "inc", "llc", "com",
                       "www", "site", "brand"}
BRAND_SUFFIXES = {"shop", "store", "official", "online", "boutique", "vn", "com", "net"}
MAX_BRAND_KEYWORDS = 15
CORE_BRAND_EXACT = 3
FLOOR_CPC_VND = 300


class PlanError(RuntimeError):
    def __init__(self, code, message, exit_code=1):
        super().__init__(message)
        self.code = code
        self.exit_code = int(exit_code)


def brand_tokens(brand: str) -> set:
    """Words that identify the brand, never a generic word like "shop".

    Hyphens and dots split a brand into the words people actually type, so
    "Art-O-Rama Shop" matches "art o rama" as well as "art-o-rama".
    """
    words = re.split(r"[^a-z0-9]+", str(brand or "").casefold())
    return {word for word in words if len(word) > 2 and word not in GENERIC_BRAND_WORDS}


def is_brand_query(tokens, brand: str) -> bool:
    """A query is branded when it names the brand, not just a shared word.

    A one-word brand is matched by that word. A multi-word brand needs two of
    its words, because one of them is often a category ("surf", "shop") that
    turns every generic query into a false brand query.
    """
    words = brand_tokens(brand)
    hits = words & set(tokens)
    if not hits:
        return False
    if len(words) == 1:
        return True
    return len(hits) >= 2


def word_tokens(text: str) -> list:
    """Split on anything that is not a letter or digit, then drop stopwords."""
    parts = re.split(r"[^a-z0-9]+", str(text or "").casefold())
    return [part for part in parts if part and part not in STOPWORDS]


def tier_of(keyword: str, brand: str) -> str:
    tokens = word_tokens(keyword)
    if is_brand_query(tokens, brand):
        return "core_brand"
    if len(tokens) >= 3:
        return "long_tail"
    return "product_terms"


def request_body(seeds, *, geo=GEO_US, language=LANGUAGE_EN) -> dict:
    words = [str(seed).strip() for seed in seeds if str(seed).strip()]
    if not words:
        raise PlanError("no_seeds", "At least one seed keyword is required.")
    return {
        "language": language,
        "geoTargetConstants": [geo],
        "keywordPlanNetwork": NETWORK,
        "keywordSeed": {"keywords": words[:20]},
    }


def _money(micros):
    try:
        return int(round(int(str(micros)) / float(MICROS)))
    except (TypeError, ValueError):
        return None


def parse_ideas(payload) -> list:
    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, list):
        raise PlanError("plan_response", "The planner response has no results.")
    items = []
    for row in results:
        if not isinstance(row, dict):
            continue
        text = " ".join(str(row.get("text") or "").split())
        metrics = row.get("keywordIdeaMetrics") or {}
        if not text:
            continue
        items.append({
            "keyword": text,
            "search_volume": _money_int(metrics.get("avgMonthlySearches")),
            "top_of_page_cpc_vnd": _money(metrics.get("highTopOfPageBidMicros")),
            "low_cpc_vnd": _money(metrics.get("lowTopOfPageBidMicros")),
            "competition": str(metrics.get("competition") or ""),
        })
    return items


def _money_int(value):
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return 0


def ideas(client, customer_id: str, seeds, *, login_customer_id=None,
          geo=GEO_US, language=LANGUAGE_EN) -> list:
    body = request_body(seeds, geo=geo, language=language)
    data = client.request("POST", "customers/" + str(customer_id)
                          + ":generateKeywordIdeas", body=body,
                          login_customer_id=login_customer_id)
    return parse_ideas(data)


def select(items, brand: str, *, per_group: int = PER_GROUP) -> dict:
    """Return {tier: rows} with the highest volume kept per tier."""
    buckets = {key: [] for key in keywords.GROUPS}
    seen = set()
    for item in items:
        text = item.get("keyword") or ""
        if not text or text.casefold() in seen:
            continue
        seen.add(text.casefold())
        buckets[tier_of(text, brand)].append(dict(item))
    selected = {}
    for key, rows in buckets.items():
        rows.sort(key=lambda item: (-(item.get("search_volume") or 0),
                                    item.get("keyword", "")))
        chosen = rows[:per_group]
        # A tier thinner than the minimum is not a tier: drop it here so the
        # importer never stores a set the blueprint would have to refuse.
        selected[key] = chosen if len(chosen) >= keywords.MIN_PER_GROUP else []
    return selected


def to_rows(selected: dict) -> list:
    """Flatten the selection into CSV rows with a valid match type mix."""
    rows = []
    for key in keywords.GROUPS:
        for item in selected.get(key) or []:
            rows.append({
                "keyword": item["keyword"],
                "match_type": "EXACT" if key == "core_brand" else "PHRASE",
                "ad_group": key,
                "search_volume": item.get("search_volume") or 0,
                "top_of_page_cpc": ("" if item.get("top_of_page_cpc_vnd") is None
                                    else item["top_of_page_cpc_vnd"]),
            })
    if rows and not any(row["match_type"] == "EXACT" for row in rows):
        rows[0]["match_type"] = "EXACT"
    return rows


def host_of(link: str) -> str:
    parts = urlsplit(str(link or "").strip())
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def brand_variants(brand: str, link: str) -> list:
    """The three keywords that must exist before anything is measured.

    Order is the contract: the full domain, the domain without its suffix, then
    the brand as a person would type it.
    """
    host = host_of(link)
    stem = host.split(".")[0] if host else ""
    words = [word for word in re.split(r"[^a-z0-9]+", str(brand or "").casefold())
             if word]
    trimmed = [word for word in words if word not in BRAND_SUFFIXES]
    clean = " ".join(trimmed or words)
    variants = []
    for value in (host, stem, clean):
        value = " ".join(str(value).split())
        if value and value not in variants:
            variants.append(value)
    if not variants:
        raise PlanError("no_brand_variants", "The brand and link give no keyword.")
    return variants


def brand_keywords(brand: str, link: str, ideas, *, limit: int = MAX_BRAND_KEYWORDS) -> list:
    """Build the ordered, capped keyword list: three core words, then the rest."""
    limit = max(CORE_BRAND_EXACT, min(int(limit), MAX_BRAND_KEYWORDS))
    known = {}
    for item in ideas or []:
        text = str(item.get("keyword") or "").strip()
        if text:
            known.setdefault(text.casefold(), item)
    rows, seen = [], set()

    def add(text, measured=None):
        folded = " ".join(str(text).casefold().split())
        if not folded or folded in seen or len(rows) >= limit:
            return
        seen.add(folded)
        source = measured if measured is not None else known.get(folded, {})
        rows.append({"keyword": " ".join(str(text).split()),
                     "search_volume": int(source.get("search_volume") or 0),
                     "top_of_page_cpc_vnd": source.get("top_of_page_cpc_vnd"),
                     "low_cpc_vnd": source.get("low_cpc_vnd")})

    for text in brand_variants(brand, link)[:CORE_BRAND_EXACT]:
        add(text)
    ranked = sorted((item for item in ideas or []
                     if str(item.get("keyword") or "").strip()),
                    key=lambda item: (-(int(item.get("search_volume") or 0)),
                                      str(item.get("keyword")).casefold()))
    for item in ranked:
        text = str(item.get("keyword")).strip()
        if not is_brand_query(word_tokens(text), brand):
            continue
        add(text)
    return rows


def brand_rows(brand: str, link: str, ideas, *, limit: int = MAX_BRAND_KEYWORDS) -> list:
    """Flatten brand keywords into CSV rows: first three EXACT, rest PHRASE.

    The price column carries the *low* end of the top-of-page range: the brand
    owner should not fight the national retailer that sets the high end. When the
    planner only reports a high value, that value is used.
    """
    rows = []
    for index, item in enumerate(brand_keywords(brand, link, ideas, limit=limit)):
        price = item.get("low_cpc_vnd")
        if price is None:
            price = item.get("top_of_page_cpc_vnd")
        rows.append({
            "keyword": item["keyword"],
            "match_type": "EXACT" if index < CORE_BRAND_EXACT else "PHRASE",
            "ad_group": "core_brand",
            "search_volume": item["search_volume"],
            "top_of_page_cpc": "" if price is None else price,
        })
    return rows


def write_csv(path, rows) -> int:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=("keyword", "match_type", "ad_group",
                                                "search_volume", "top_of_page_cpc"),
                            lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8-sig", newline="") as stream:
        stream.write(buffer.getvalue())
    return len(rows)


def seeds_from(facts: dict, brand: str, limit: int = 6) -> list:
    """Suggest seeds from the page facts when the caller gives none."""
    words = []
    product = str(facts.get("product_type") or "").strip()
    if product:
        words.append(product.casefold())
    for item in facts.get("products") or []:
        title = str(item.get("title") or "").strip()
        if title:
            words.append(title.casefold())
        if len(words) >= limit:
            break
    if not words:
        words.append(str(brand or "shop").casefold())
    return words[:limit]
