"""Catalog enrichment and policy screening on top of the core store."""

import csv
import hashlib
import json
import re
from pathlib import Path

from . import policy as policy_module
from . import store

FULL_COLUMNS = (
    "brand_name", "application_url", "external_id", "agency_gid", "agency_id",
    "store_id", "shopify_store_id", "category_filter", "product_category",
    "categories_all", "name_status", "source_rows", "name_conflict", "gid_conflict",
)
AGENCY = re.compile(r"gid://dovetale-api/Agency/([0-9]+)")
NAME_STATUSES = {"verified", "recovered", "conflict", "missing", "unknown"}
METADATA = ("agency_gid", "agency_id", "store_id", "shopify_store_id",
            "category_filter", "product_category", "categories_all",
            "name_status", "source_rows", "name_conflict", "gid_conflict")


def _clean(value):
    return (value or "").strip()


def read_full_catalog(path):
    path = Path(path)
    with path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        missing = [column for column in FULL_COLUMNS if column not in (reader.fieldnames or [])]
        if missing:
            raise ValueError("Catalog CSV is missing column(s): " + ", ".join(missing))
        records = []
        for line, row in enumerate(reader, start=2):
            try:
                application_url = store.url(row["application_url"])
                external_id = _clean(row["external_id"]) or (
                    "brand-" + hashlib.sha256(application_url.encode("utf-8")).hexdigest()[:16])
                name = _clean(row["brand_name"]) or "Untitled brand"
                agency_gid = _clean(row["agency_gid"])
                if agency_gid and not AGENCY.fullmatch(agency_gid):
                    raise ValueError("agency_gid must be gid://dovetale-api/Agency/<number>.")
                agency_id = _clean(row["agency_id"]) or (
                    AGENCY.fullmatch(agency_gid).group(1) if agency_gid else "")
                if agency_id and not agency_id.isdigit():
                    raise ValueError("agency_id must be numeric.")
                categories = json.loads(_clean(row["categories_all"]) or "[]")
                if not isinstance(categories, list) or any(not isinstance(item, str) for item in categories):
                    raise ValueError("categories_all must be a JSON list of strings.")
                primary = (_clean(row["category_filter"]), _clean(row["product_category"]))
                if any(primary):
                    pair = f"{primary[0]}|{primary[1]}"
                    if pair not in categories:
                        categories = sorted({*categories, pair})
                status = _clean(row["name_status"]) or "unknown"
                if status not in NAME_STATUSES:
                    raise ValueError("Unexpected name_status.")
                source_rows = int(_clean(row["source_rows"]) or 0)
                if source_rows < 0:
                    raise ValueError("source_rows must be non-negative.")
            except (ValueError, TypeError, json.JSONDecodeError) as error:
                raise ValueError(f"Catalog row {line}: {error}") from None
            records.append({
                "brand_name": name,
                "application_url": application_url,
                "external_id": external_id,
                "agency_gid": agency_gid,
                "agency_id": int(agency_id) if agency_id else None,
                "store_id": _clean(row["store_id"]),
                "shopify_store_id": _clean(row["shopify_store_id"]),
                "category_filter": primary[0],
                "product_category": primary[1],
                "categories_all": json.dumps(categories, ensure_ascii=False),
                "name_status": status,
                "source_rows": source_rows,
                "name_conflict": 1 if _clean(row["name_conflict"]) == "1" else 0,
                "gid_conflict": 1 if _clean(row["gid_conflict"]) == "1" else 0,
            })
    return records


def enrich(db, path):
    """Upsert workbook metadata without touching offer terms or apply state."""
    inserted = updated = unchanged = 0
    for record in read_full_catalog(path):
        current = db.execute(
            "SELECT id, application_url FROM brands WHERE id=? OR application_url=?",
            (record["external_id"], record["application_url"]),
        ).fetchall()
        if current:
            if len(current) != 1 or tuple(current[0]) != (record["external_id"], record["application_url"]):
                raise ValueError("Brand ID or URL conflicts with an existing program.")
            row = db.execute(
                "SELECT " + ", ".join(METADATA) + " FROM brands WHERE id=?",
                (record["external_id"],),
            ).fetchone()
            incoming = {column: record[column] for column in METADATA}
            if all(row[column] == incoming[column] for column in METADATA):
                unchanged += 1
                continue
            assignments = ", ".join(f"{column}=?" for column in METADATA)
            values = [incoming[column] for column in METADATA]
            if record["name_status"] in {"verified", "recovered"}:
                assignments += ", name=?"
                values.append(record["brand_name"])
            elif row["name_status"] == "unknown":
                assignments += ", name=?"
                values.append(record["brand_name"])
            db.execute(f"UPDATE brands SET {assignments} WHERE id=?", (*values, record["external_id"]))
            updated += 1
        else:
            db.execute(
                "INSERT INTO brands(id,name,application_url," + ",".join(METADATA) + ")"
                " VALUES(?,?,?," + ",".join("?" for _ in METADATA) + ")",
                (record["external_id"], record["brand_name"], record["application_url"],
                 *(record[column] for column in METADATA)),
            )
            inserted += 1
    return {"inserted": inserted, "updated": updated, "unchanged": unchanged}


def policy_scan(db, apply_changes=True, limit=None, only=None):
    query = "SELECT id, name, categories_all, policy_status FROM brands"
    params = ()
    if only:
        query += " WHERE policy_status=?"
        params = (only,)
    query += " ORDER BY id"
    if limit:
        query += " LIMIT ?"
        params += (int(limit),)
    counts = {policy_module.ALLOWED: 0, policy_module.RESTRICTED: 0,
              policy_module.PROHIBITED: 0, policy_module.UNKNOWN: 0}
    changed = 0
    matched_counts = {}
    samples = []
    for row in db.execute(query, params).fetchall():
        status, reason, matched = policy_module.classify(row["categories_all"], row["name"])
        counts[status] = counts.get(status, 0) + 1
        for rule in matched:
            matched_counts[rule] = matched_counts.get(rule, 0) + 1
        if apply_changes:
            if row["policy_status"] != status:
                changed += 1
            db.execute(
                "UPDATE brands SET policy_status=?, policy_reason=?, policy_checked_at="
                "strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
                (status, reason, row["id"]),
            )
        if status != policy_module.ALLOWED and len(samples) < 20:
            samples.append({"brand_id": row["id"], "name": row["name"],
                            "status": status, "reason": reason, "rules": matched})
    return {"applied": bool(apply_changes), "policy_version": policy_module.POLICY_VERSION,
            "scanned": sum(counts.values()), "by_status": counts, "changed": changed,
            "top_rules": sorted(matched_counts.items(), key=lambda item: -item[1])[:20],
            "samples": samples}


def policy_description_scan(db, apply_changes=True, limit=None):
    """Catch adult/tobacco/etc. brands whose workbook category is wrong."""
    query = "SELECT id, name, categories_all, survey_json, policy_status FROM brands WHERE survey_json<>'' ORDER BY id"
    if limit:
        query += " LIMIT ?"
        params = (int(limit),)
    else:
        params = ()
    changed = 0
    counts = {}
    samples = []
    for row in db.execute(query, params).fetchall():
        try:
            payload = json.loads(row["survey_json"])
        except (TypeError, ValueError):
            continue
        description = (payload.get("brand") or {}).get("description") or ""
        if not description:
            continue
        status, reason, matched = policy_module.classify(row["categories_all"], row["name"], description)
        counts[status] = counts.get(status, 0) + 1
        if apply_changes and status != row["policy_status"]:
            db.execute("""UPDATE brands SET policy_status=?, policy_reason=?,
                          policy_checked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?""",
                       (status, reason, row["id"]))
            changed += 1
        if status != policy_module.ALLOWED and len(samples) < 30:
            samples.append({"brand_id": row["id"], "name": row["name"],
                            "status": status, "reason": reason, "rules": matched})
    return {"applied": bool(apply_changes), "scanned": sum(counts.values()),
            "by_status": counts, "changed": changed, "samples": samples}


def audit(db):
    def scalar(sql, *params):
        return db.execute(sql, params).fetchone()[0]

    by_status = {status: 0 for status in
                 (policy_module.ALLOWED, policy_module.RESTRICTED,
                  policy_module.PROHIBITED, policy_module.UNKNOWN)}
    for row in db.execute("SELECT policy_status, count(*) FROM brands GROUP BY policy_status"):
        by_status[row[0]] = row[1]
    by_name = {row[0]: row[1] for row in db.execute(
        "SELECT name_status, count(*) FROM brands GROUP BY name_status")}
    categories = [row[0] for row in db.execute(
        "SELECT product_category FROM brands WHERE product_category<>''")]
    distribution = {}
    for category in categories:
        distribution[category] = distribution.get(category, 0) + 1
    return {
        "brands": scalar("SELECT count(*) FROM brands"),
        "with_category": len(categories),
        "without_category": scalar("SELECT count(*) FROM brands WHERE product_category=''"),
        "name_status": by_name,
        "policy_status": by_status,
        "applications": scalar("SELECT count(*) FROM applications"),
        "submitted": scalar("SELECT count(*) FROM applications WHERE state='submitted'"),
        "approved": scalar("SELECT count(*) FROM applications WHERE state='approved'"),
        "approved_with_link": scalar(
            "SELECT count(*) FROM applications WHERE state='approved' AND link<>''"),
        "creators": scalar("SELECT count(*) FROM creators"),
        "surveyed": scalar("SELECT count(*) FROM brands WHERE survey_state='surveyed'"),
        "product_categories": dict(sorted(distribution.items(), key=lambda item: -item[1])),
    }
