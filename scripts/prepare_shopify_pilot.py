"""Allocate a Vela identity and open the official Shopify signup page."""

import argparse
from contextlib import closing
import json
import logging
from pathlib import Path
import re
import secrets
import sqlite3
from urllib.parse import quote, urlencode
from urllib.request import ProxyHandler, Request, build_opener

from check_connections import (
    CheckFailed, NoRedirect, format_gpm_proxy, gpm_base_url, load_config, parse_evomi,
)
from corrected_identity_list import FINAL_COLUMNS, FINAL_IDENTITY_LIST, read_rows


SIGNUP = "https://www.shopify.com/signup"
def initialize(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS identity (
            id INTEGER PRIMARY KEY,
            alias TEXT NOT NULL UNIQUE,
            session_id TEXT NOT NULL UNIQUE,
            profile_id TEXT UNIQUE,
            state TEXT NOT NULL DEFAULT 'available'
        )
    """)
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM identity LIMIT 1").fetchone():
            identities = read_rows(FINAL_IDENTITY_LIST, FINAL_COLUMNS)
            session_ids = set()
            while len(session_ids) < len(identities):
                session_ids.add(secrets.token_hex(5))
            db.executemany(
                "INSERT INTO identity (id, alias, session_id) VALUES (?, ?, ?)",
                (
                    (number, fields[1].strip(), session)
                    for (number, fields), session in zip(identities.items(), sorted(session_ids))
                ),
            )


def refresh_aliases(db):
    identities = read_rows(FINAL_IDENTITY_LIST, FINAL_COLUMNS)
    with db:
        db.execute("BEGIN IMMEDIATE")
        columns = {row[1] for row in db.execute("PRAGMA table_info(identity)")}
        if "previous_alias" not in columns:
            db.execute("ALTER TABLE identity ADD COLUMN previous_alias TEXT")
        db.execute("""
            CREATE TABLE IF NOT EXISTS retired_identity_alias (
                alias TEXT PRIMARY KEY,
                identity_id INTEGER NOT NULL REFERENCES identity(id)
            )
        """)
        changes = [
            (identities[number][1].strip(), alias, number)
            for number, alias in db.execute("SELECT id, alias FROM identity ORDER BY id")
            if number in identities and alias != identities[number][1].strip()
        ]
        has_signup = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'signup_run'"
        ).fetchone()
        if has_signup:
            for new_alias, old_alias, number in changes:
                attempt = db.execute(
                    "SELECT stage, alias FROM signup_run WHERE identity_id = ?", (number,)
                ).fetchone()
                if attempt is None:
                    continue
                if tuple(attempt) not in {("prefilled", old_alias), ("ready_to_fill", old_alias)}:
                    raise CheckFailed("An identity already progressed beyond prefill. Reconcile it before changing its email.")
                db.execute(
                    "UPDATE signup_run SET alias = ?, stage = 'ready_to_fill' WHERE identity_id = ?",
                    (new_alias, number),
                )
        db.execute("""
            INSERT OR IGNORE INTO retired_identity_alias
            SELECT previous_alias, id FROM identity WHERE previous_alias IS NOT NULL
        """)
        db.executemany(
            "INSERT INTO retired_identity_alias(alias, identity_id) VALUES (?, ?)",
            ((old_alias, number) for _, old_alias, number in changes),
        )
        db.executemany(
            "UPDATE identity SET alias = ?, previous_alias = ? WHERE id = ?",
            changes,
        )
    return len(changes)


def gpm_request(opener, url, payload=None):
    request = Request(url)
    if payload is not None:
        request = Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})
    with opener.open(request, timeout=60) as response:
        result = json.load(response)
    if result.get("success") is not True:
        message = result.get("message")
        if isinstance(message, str) and "proxy" in message.casefold():
            raise CheckFailed("GPM rejected the proxy. Review the pilot before retrying.")
        raise CheckFailed("GPM did not confirm the request. Review the pilot before retrying.")
    return result.get("data")


def ensure_profile(db, opener, base, proxy, identity_id=1):
    row = db.execute("SELECT session_id, profile_id, state FROM identity WHERE id = ?", (identity_id,)).fetchone()
    if row is None:
        raise CheckFailed("The requested identity is missing from the local list.")
    session_id, profile_id, state = row
    name = f"VELA-SHOPIFY-{identity_id:04d}"
    search = urlencode({"search": name, "page": 1, "page_size": 20})
    listing = gpm_request(opener, f"{base}/profiles?{search}")
    if not isinstance(listing, dict) or listing.get("last_page", 1) not in (0, 1):
        raise CheckFailed("Unexpected GPM listing. Check the named pilot before continuing.")
    matches = [profile for profile in listing["data"] if profile.get("name") == name]
    expected_proxy = format_gpm_proxy(*proxy[:-1], proxy[-1] + f"_hardsession-{session_id}")
    if len(matches) > 1:
        raise CheckFailed("More than one pilot matches the profile name.")
    if matches:
        found = matches[0]
        if state == "available" or found.get("raw_proxy") != expected_proxy:
            raise CheckFailed("A same-name profile has an unconfirmed identity or proxy.")
        if profile_id is not None and profile_id != found.get("id"):
            raise CheckFailed("The saved profile ID differs from the matching GPM profile.")
        profile_id = found.get("id")
    elif state == "available":
        with db:
            reserved = db.execute(
                "UPDATE identity SET state = 'creating' WHERE id = ? AND state = 'available'", (identity_id,)
            )
            if reserved.rowcount != 1:
                raise CheckFailed("Another process reserved the pilot. Check GPM before retrying.")
        created = gpm_request(opener, f"{base}/profiles/create", {"name": name, "raw_proxy": expected_proxy})
        profile_id = created.get("id") if isinstance(created, dict) else None
    else:
        raise CheckFailed("The reserved profile is missing. Reconcile the original create attempt first.")

    if not isinstance(profile_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", profile_id):
        raise CheckFailed("GPM did not return a usable profile ID.")
    with db:
        db.execute("UPDATE identity SET profile_id = ?, state = 'profile_ready' WHERE id = ?", (profile_id, identity_id))
    return profile_id


def open_signup(opener, base, profile_id):
    from shopify_signup import start_profile

    data = start_profile(load_config(), profile_id)
    if not isinstance(data, dict) or data.get("profile_id") != profile_id:
        raise CheckFailed("GPM did not confirm the browser identity.")
    port = data.get("remote_debugging_port")
    if type(port) is not int or not 1 <= port <= 65535:
        raise CheckFailed("The pilot is open. Open the Shopify signup page in a new tab.")
    debug = f"http://127.0.0.1:{port}"
    with opener.open(f"{debug}/json/list", timeout=8) as response:
        tabs = json.load(response)
    if any(tab.get("url", "").startswith((SIGNUP, "https://www.shopify.com/free-trial")) for tab in tabs):
        return
    request = Request(f"{debug}/json/new?{quote(SIGNUP, safe='')}", method="PUT")
    with opener.open(request, timeout=8) as response:
        tab = json.load(response)
    if tab.get("type") != "page":
        raise CheckFailed("The signup tab could not be confirmed. Check the pilot browser.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int, default=1)
    parser.add_argument("--refresh-aliases", action="store_true", help="match unused or prefilled aliases to the verified CSV")
    args = parser.parse_args()
    if args.identity < 1:
        parser.error("--identity must be a positive identity ID")
    logging.disable(logging.CRITICAL)
    try:
        target = Path(".local/vela-identities.sqlite3")
        target.parent.mkdir(exist_ok=True)
        with closing(sqlite3.connect(target)) as db:
            initialize(db)
            if args.refresh_aliases:
                changed = refresh_aliases(db)
                print(f"Updated {changed} aliases. Profile mappings and sessions retained.")
                return 0
            print("Identity list ready.", flush=True)
            config = load_config()
            base = gpm_base_url(config)
            if not base.endswith("/api/v1"):
                raise CheckFailed("The Shopify pilot requires the GPM v1 endpoints.")
            proxy = parse_evomi(config.get("VELA_PROXY_URL", ""))
            opener = build_opener(ProxyHandler({}), NoRedirect())
            profile_id = ensure_profile(db, opener, base, proxy, args.identity)
            print(f"Profile mapped to identity {args.identity:04d}: VELA-SHOPIFY-{args.identity:04d}.", flush=True)
            open_signup(opener, base, profile_id)
            print("Shopify signup tab is ready for the account owner.")
    except CheckFailed as exc:
        print(f"Pilot: {exc}")
    except (Exception, KeyboardInterrupt) as exc:
        print(f"Pilot stopped ({type(exc).__name__}). Inspect GPM before retrying.")
    else:
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
