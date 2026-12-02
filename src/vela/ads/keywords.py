"""Keyword sets: import a CSV, record its provenance, persist a checksum.

The input contract is the mentor's: every row carries the search volume and the
top-of-page CPC that were measured for it. A set without a measured CPC cannot
say which bid buys a click, so the column is required even when a row's value is
empty. Sets whose source is a fixture are refused outright: a number invented for
a test must never reach a live campaign.
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
from datetime import datetime, timezone

from . import store

MATCH_TYPES = ("EXACT", "PHRASE")
GROUPS = ("core_brand", "product_terms", "long_tail")
GROUP_ALIASES = {
    "core_brand": "core_brand",
    "core brand": "core_brand",
    "core": "core_brand",
    "brand": "core_brand",
    "product_terms": "product_terms",
    "product terms": "product_terms",
    "product": "product_terms",
    "category": "product_terms",
    "long_tail": "long_tail",
    "long-tail": "long_tail",
    "long tail": "long_tail",
    "longtail": "long_tail",
}
MIN_PER_GROUP = 3
MAX_PER_GROUP = 8
MAX_BRAND_PER_GROUP = 15
MIN_KEYWORDS = 3
MAX_KEYWORDS = 24
REQUIRED_COLUMNS = ("keyword", "match_type", "ad_group", "search_volume",
                    "top_of_page_cpc")
CPC_ALIASES = ("top_of_page_cpc", "toppage_cpc", "top_of_page_cpc_vnd",
               "topofpagecpc")


class KeywordError(ValueError):
    def __init__(self, code, message, exit_code=1):
        super().__init__(message)
        self.code = code
        self.exit_code = int(exit_code)


def _integer(value, field, index, *, allow_none=False):
    if value is None or str(value).strip() == "":
        if allow_none:
            return None
        raise KeywordError("search_volume_invalid",
                           "Row " + str(index) + ": " + field + " is empty.")
    try:
        number = int(float(str(value).strip().replace(",", "")))
    except ValueError:
        raise KeywordError("search_volume_invalid",
                           "Row " + str(index) + ": " + field + " is not an integer."
                           ) from None
    if number < 0:
        raise KeywordError("search_volume_invalid",
                           "Row " + str(index) + ": " + field + " is negative.")
    return number


def _header(name) -> str:
    return str(name or "").strip().lower().replace(" ", "_").replace("-", "_")


def _fieldnames(names) -> dict:
    """Map the file's headers onto the canonical column names."""
    mapping = {}
    for name in names or []:
        key = _header(name)
        if key in CPC_ALIASES:
            mapping[name] = "top_of_page_cpc"
        else:
            mapping[name] = key
    return mapping


def _group(value):
    key = str(value or "").strip().lower()
    return GROUP_ALIASES.get(key, GROUP_ALIASES.get(key.replace("_", " ")))


def parse_csv(text: str) -> list:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise KeywordError("csv_header", "The keyword CSV has no header row.")
    mapping = _fieldnames(reader.fieldnames)
    fields = set(mapping.values())
    missing = [name for name in REQUIRED_COLUMNS if name not in fields]
    if missing:
        raise KeywordError("csv_header",
                           "The keyword CSV is missing columns: " + ", ".join(missing))
    items, seen = [], set()
    for index, raw in enumerate(reader, start=2):
        row = {mapping[key]: value for key, value in raw.items() if key in mapping}
        keyword = " ".join(str(row.get("keyword") or "").split())
        if not keyword:
            continue
        if len(keyword) > 80:
            raise KeywordError("keyword_too_long",
                               "Row " + str(index) + ": keyword is longer than 80 characters.")
        folded = keyword.casefold()
        if folded in seen:
            raise KeywordError("duplicate_keyword",
                               "Row " + str(index) + ": duplicate keyword " + keyword)
        seen.add(folded)
        match_type = str(row.get("match_type") or "").strip().upper()
        if match_type == "BROAD":
            raise KeywordError("broad_match_not_allowed",
                               "Row " + str(index) + ": broad match is not allowed in the pilot.")
        if match_type not in MATCH_TYPES:
            raise KeywordError("match_type_invalid",
                               "Row " + str(index) + ": match_type must be EXACT or PHRASE.")
        group = _group(row.get("ad_group"))
        if group is None:
            raise KeywordError("ad_group_invalid",
                               "Row " + str(index) + ": ad_group must be core_brand,"
                               " product_terms or long_tail.")
        items.append({
            "keyword": keyword,
            "match_type": match_type,
            "ad_group": group,
            "search_volume": _integer(row.get("search_volume"), "search_volume", index,
                                      allow_none=True),
            "top_of_page_cpc_vnd": _integer(row.get("top_of_page_cpc"),
                                            "top_of_page_cpc", index, allow_none=True),
            "competition": str(row.get("competition") or "").strip().upper()[:20],
        })
    counts = _counts(items, "ad_group")
    for group, count in counts.items():
        ceiling = MAX_BRAND_PER_GROUP if group == "core_brand" else MAX_PER_GROUP
        if not MIN_PER_GROUP <= count <= ceiling:
            raise KeywordError("keyword_group_size",
                               "Ad group " + group + " has " + str(count)
                               + " keywords; keep " + str(MIN_PER_GROUP) + "-"
                               + str(ceiling) + ".")
    if not MIN_KEYWORDS <= len(items) <= MAX_KEYWORDS:
        raise KeywordError("keyword_count_out_of_range",
                           "The set needs " + str(MIN_KEYWORDS) + "-"
                           + str(MAX_KEYWORDS) + " keywords; found " + str(len(items)) + ".")
    match_types = {item["match_type"] for item in items}
    if "EXACT" not in match_types:
        raise KeywordError("match_type_missing",
                           "The set needs at least one EXACT keyword.")
    items.sort(key=lambda item: (GROUPS.index(item["ad_group"]), item["keyword"].casefold(),
                                 item["match_type"]))
    return items


def _counts(items, key):
    counts = {}
    for item in items:
        counts[item[key]] = counts.get(item[key], 0) + 1
    return counts


def build_set(offer_id: str, items: list, *, source: str, metric_type: str,
              fetched_at: str, market: str = "US", language: str = "en") -> dict:
    if not source:
        raise KeywordError("source_missing", "A keyword set needs an explicit source.")
    if str(source).strip().lower().startswith("fixture"):
        raise KeywordError("keyword_source_is_fixture",
                           "A fixture keyword set cannot be used for a live campaign.",
                           exit_code=2)
    if not metric_type:
        raise KeywordError("metric_type_missing",
                           "A keyword set needs an explicit metric type.")
    if not fetched_at:
        raise KeywordError("fetched_at_missing",
                           "A keyword set needs an explicit fetch date.")
    payload = {
        "offer_id": offer_id,
        "market": market.upper(),
        "language": language.lower(),
        "source": source,
        "metric_type": metric_type,
        "fetched_at": fetched_at,
        "count": len(items),
        "groups": _counts(items, "ad_group"),
        "match_types": _counts(items, "match_type"),
        "items": items,
    }
    payload["checksum"] = store.digest(store.canonical(payload))
    return payload


def today_iso() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def store_set(conn: sqlite3.Connection, payload: dict) -> dict:
    existing = conn.execute(
        "SELECT id FROM keyword_sets WHERE offer_id=? AND checksum=?",
        (payload["offer_id"], payload["checksum"])).fetchone()
    if existing is not None:
        return {"id": existing["id"], "created": False, "checksum": payload["checksum"]}
    set_id = "ks-" + payload["offer_id"] + "-" + payload["checksum"][:12]
    conn.execute(
        "INSERT INTO keyword_sets(id, offer_id, market, language, source, metric_type,"
        " payload_json, checksum, fetched_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (set_id, payload["offer_id"], payload["market"], payload["language"],
         payload["source"], payload["metric_type"], store.canonical(payload),
         payload["checksum"], payload["fetched_at"]))
    return {"id": set_id, "created": True, "checksum": payload["checksum"]}


def load_set(conn: sqlite3.Connection, value: str):
    if str(value).startswith("ks-"):
        row = conn.execute("SELECT * FROM keyword_sets WHERE id=?", (str(value),)).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM keyword_sets WHERE offer_id=?"
            " ORDER BY fetched_at DESC, rowid DESC LIMIT 1", (str(value),)).fetchone()
    if row is None:
        raise KeywordError("keyword_set_not_found",
                           "No keyword set matches " + str(value), exit_code=2)
    item = dict(row)
    try:
        item["payload"] = json.loads(item.get("payload_json") or "{}")
    except ValueError:
        raise KeywordError("keyword_set_invalid",
                           "Stored keyword set payload is not JSON.") from None
    return item


def score(payload: dict) -> dict:
    items = payload.get("items") or []
    count = len(items)
    groups = _counts(items, "ad_group")
    match_types = _counts(items, "match_type")
    priced = [item for item in items if item.get("top_of_page_cpc_vnd")]
    cpcs = sorted(item["top_of_page_cpc_vnd"] for item in priced)
    return {
        "count": count,
        "groups": groups,
        "match_types": match_types,
        "exact_share": round(match_types.get("EXACT", 0) / count, 4) if count else 0,
        "long_tail_share": round(groups.get("long_tail", 0) / count, 4) if count else 0,
        "priced": len(priced),
        "cpc_vnd": {"min": cpcs[0] if cpcs else None,
                    "median": cpcs[len(cpcs) // 2] if cpcs else None,
                    "max": cpcs[-1] if cpcs else None},
        "source": payload.get("source", ""),
        "metric_type": payload.get("metric_type", ""),
        "fetched_at": payload.get("fetched_at", ""),
    }
