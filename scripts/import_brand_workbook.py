"""Convert the first sheet of the Vela brand workbook to the local catalog CSV."""

import argparse
import base64
import binascii
import csv
import hashlib
import json
import os
import posixpath
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import unquote, urlsplit


S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
AGENCY = re.compile(r"gid://dovetale-api/Agency/[0-9]+")
CSV_COLUMNS = ("brand_name", "application_url", "external_id")
FULL_COLUMNS = CSV_COLUMNS + (
    "agency_gid", "agency_id", "store_id", "shopify_store_id",
    "category_filter", "product_category", "categories_all",
    "name_status", "source_rows", "name_conflict", "gid_conflict",
)


def decode_gid(token):
    try:
        value = base64.b64decode(token, validate=True).decode("ascii")
    except (ValueError, binascii.Error):
        return ""
    return value if AGENCY.fullmatch(value) else ""


def application_link(value):
    """Return the exact HTTPS URL and its Agency GID, if present."""
    url = value.strip()
    if not url or any(ch.isspace() or ord(ch) < 32 for ch in url):
        return "", ""
    try:
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or parts.username is not None:
            return "", ""
        _ = parts.port  # Reject malformed numeric ports.
    except ValueError:
        return "", ""
    gid = ""
    if parts.hostname == "collabs.shopify.com" and parts.path.startswith("/application/"):
        gid = decode_gid(unquote(parts.path.removeprefix("/application/")))
    return url, gid


def workbook_rows(path):
    with zipfile.ZipFile(path) as archive:
        sheet = ET.fromstring(archive.read("xl/workbook.xml")).find(f"{S}sheets/{S}sheet")
        if sheet is None:
            raise ValueError("Workbook has no worksheet")
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        target = next((r.get("Target") for r in rels if r.get("Id") == sheet.get(R + "id")), None)
        if not target:
            raise ValueError("First worksheet relationship is missing")
        member = posixpath.normpath(posixpath.join("xl", target)).lstrip("/")
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            items = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            strings = ["".join(t.text or "" for t in item.iter(S + "t")) for item in items]
        with archive.open(member) as stream:
            for _, row in ET.iterparse(stream, events=("end",)):
                if row.tag != S + "row":
                    continue
                cells = {}
                for cell in row.findall(S + "c"):
                    value = cell.findtext(S + "v", "")
                    if cell.get("t") == "s" and value:
                        value = strings[int(value)]
                    elif cell.get("t") == "inlineStr":
                        value = "".join(t.text or "" for t in cell.iter(S + "t"))
                    if value:
                        cells[cell.get("r").rstrip("0123456789")] = value.strip()
                yield cells
                row.clear()


def _pick(values):
    """Choose the most frequent non-empty value; ties break deterministically."""
    counts = Counter(value for value in values if value)
    if not counts:
        return ""
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0]


def scan_workbook(path):
    """Return (records in first-seen URL order, summary counts).

    URL identity comes from the application link. Names, categories and store
    identifiers come from rows whose independent GID fields agree, which keeps
    a shifted URL cell from attaching another brand's metadata.
    """
    rows = workbook_rows(path)
    header = next(rows, {})
    columns = {value: col for col, value in header.items()}
    required = {"AgentId", "StoreName", "GID", "GID_Base64", "CollabsApplicationLink"}
    if missing := required - columns.keys():
        raise ValueError("Missing workbook column(s): " + ", ".join(sorted(missing)))

    listed_urls = {}
    gid_names = defaultdict(set)
    direct_matches = set()
    mismatch_gids = defaultdict(set)
    gid_meta = defaultdict(list)
    url_rows = Counter()
    counts = Counter()
    for row in rows:
        counts["data_rows"] += 1
        if not row:
            counts["blank_rows"] += 1
            continue
        source_url = row.get(columns["CollabsApplicationLink"], "")
        url, target_gid = application_link(source_url)
        if not url:
            counts["missing_or_invalid_url_rows"] += 1
            continue
        counts["valid_url_rows"] += 1
        url_rows[url] += 1
        listed_urls.setdefault(url, target_gid)
        name = row.get(columns["StoreName"], "")
        if not name:
            counts["url_rows_without_name"] += 1
            continue
        gid = row.get(columns["GID"], "")
        agency_id = row.get(columns["AgentId"], "")
        encoded_gid = row.get(columns["GID_Base64"], "")
        if not AGENCY.fullmatch(gid) or decode_gid(encoded_gid) != gid or gid.rsplit("/", 1)[-1] != agency_id:
            counts["invalid_identity_rows"] += 1
            continue
        # The URL column can be shifted while all three independent ID fields
        # still agree. Join names by that identity across all rows.
        gid_names[gid].add(name)
        gid_meta[gid].append(row)
        if target_gid == gid:
            direct_matches.add(url)
        else:
            counts["url_gid_mismatch_rows"] += 1
            mismatch_gids[url].add(gid)

    records = []
    for url, target_gid in listed_urls.items():
        names = gid_names.get(target_gid, set())
        if len(names) > 1:
            counts["conflicting_names"] += 1
        if len(names) == 1:
            name = next(iter(names))
            name_status = "verified" if url in direct_matches else "recovered"
            if url not in direct_matches:
                counts["names_recovered_by_gid"] += 1
        else:
            label = f"Collabs Agency {target_gid.rsplit('/', 1)[-1]}" if target_gid else urlsplit(url).hostname
            name = f"{label} (unverified)"
            name_status = "conflict" if len(names) > 1 else "missing"
            counts["unverified_names"] += 1
        meta_rows = gid_meta.get(target_gid, [])
        category_pairs = Counter()
        store_ids = Counter()
        shopify_store_ids = Counter()
        for meta in meta_rows:
            category = meta.get(columns.get("CategoryFilter", ""), "")
            product = meta.get(columns.get("ProductCategory", ""), "")
            if category or product:
                category_pairs[(category, product)] += 1
            if meta.get(columns.get("StoreId", "")):
                store_ids[meta[columns["StoreId"]]] += 1
            if meta.get(columns.get("ShopifyStoreId", "")):
                shopify_store_ids[meta[columns["ShopifyStoreId"]]] += 1
        primary = sorted(category_pairs.items(), key=lambda item: (-item[1], item[0]))[0][0] if category_pairs else ("", "")
        all_pairs = sorted({f"{category}|{product}" for category, product in category_pairs})
        name_conflict = int(len(names) > 1)
        gid_conflict = int(bool(mismatch_gids.get(url)))
        records.append({
            "brand_name": name,
            "application_url": url,
            "external_id": "brand-" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:16],
            "agency_gid": target_gid,
            "agency_id": target_gid.rsplit("/", 1)[-1] if target_gid else "",
            "store_id": _pick(store_ids.elements()),
            "shopify_store_id": _pick(shopify_store_ids.elements()),
            "category_filter": primary[0],
            "product_category": primary[1],
            "categories_all": json.dumps(all_pairs, ensure_ascii=False),
            "name_status": name_status,
            "source_rows": url_rows[url],
            "name_conflict": name_conflict,
            "gid_conflict": gid_conflict,
        })
    counts["unique_urls"] = len(records)
    counts["duplicate_url_rows"] = counts["valid_url_rows"] - len(records)
    counts["urls_without_metadata"] = sum(1 for record in records if not record["categories_all"] or record["categories_all"] == "[]")
    counts["urls_with_category_conflict"] = sum(
        1 for record in records if len(json.loads(record["categories_all"])) > 1
    )
    return records, dict(sorted(counts.items()))


def read_catalog(path):
    records, counts = scan_workbook(path)
    return [(r["brand_name"], r["application_url"], r["external_id"]) for r in records], counts


def save_catalog(path, records):
    """Publish only a complete CSV, including when refreshing a previous export."""
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
    ) as stream:
        temp_path = Path(stream.name)
        try:
            writer = csv.writer(stream)
            writer.writerow(CSV_COLUMNS)
            writer.writerows(records)
        except BaseException:
            stream.close()
            temp_path.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def save_full_catalog(path, records):
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
    ) as stream:
        temp_path = Path(stream.name)
        try:
            writer = csv.DictWriter(stream, fieldnames=FULL_COLUMNS)
            writer.writeheader()
            for record in records:
                writer.writerow({column: record.get(column, "") for column in FULL_COLUMNS})
        except BaseException:
            stream.close()
            temp_path.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--output", type=Path, help="CSV destination; omit for a summary only")
    parser.add_argument("--full", action="store_true", help="write every catalog field, not only three columns")
    parser.add_argument("--dry-run", action="store_true", help="show the summary without writing")
    args = parser.parse_args()
    if args.output and args.output.resolve() == args.workbook.resolve():
        parser.error("Input workbook and CSV output must be different files")
    try:
        if args.full:
            records, counts = scan_workbook(args.workbook)
            if args.output and not args.dry_run:
                save_full_catalog(args.output, records)
        else:
            legacy, counts = read_catalog(args.workbook)
            if args.output and not args.dry_run:
                save_catalog(args.output, legacy)
        print(json.dumps(counts, sort_keys=True))
    except (OSError, ValueError, KeyError, IndexError, zipfile.BadZipFile, ET.ParseError) as exc:
        parser.exit(1, f"Workbook import failed: {exc}\n")


if __name__ == "__main__":
    main()
