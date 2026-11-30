#!/usr/bin/env python
"""Report the exit IP each identity's hard session actually uses.

Each GPM profile stores its own \u0060_hardsession-<id>\u0060 suffix, so two profiles
should never share an exit IP. Run this before a large batch: duplicate /24s or
a failed probe mean the proxy layer needs attention before signups start.
"""

import argparse
from contextlib import closing
import hashlib
import ipaddress
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import shopify_signup as engine
from check_connections import CheckFailed
from sp.state import connect_db, parse_identities


PROBE_URL = "https://ip.evomi.com/s"


def probe(profile_id):
    with engine.gpm_browser(engine.load_config(), profile_id) as browser:
        pages = [page for context in browser.contexts for page in context.pages]
        page = next(
            (item for item in pages if item.url.startswith("about:") or "new-tab-page" in item.url),
            pages[0],
        )
        page.goto(PROBE_URL, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(1500)
        text = page.locator("body").inner_text(timeout=8000).strip()
    match = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", text)
    if not match:
        raise CheckFailed("The proxy probe did not return an IP address.")
    address = ipaddress.ip_address(match.group(1))
    return address, ipaddress.ip_network(f"{address}/24", strict=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", required=True, help="range or list, e.g. 6-20")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    rows = []
    try:
        with closing(connect_db()) as db:
            for identity_id in parse_identities(args.identities):
                identity = db.execute(
                    "SELECT profile_id, session_id FROM identity WHERE id = ?", (identity_id,)
                ).fetchone()
                row = {
                    "identity_id": identity_id,
                    "session": hashlib.sha256(identity["session_id"].encode()).hexdigest()[:8],
                    "ip": None,
                    "prefix24": None,
                    "error": None,
                }
                try:
                    address, network = probe(identity["profile_id"])
                    row["ip"] = str(address)
                    row["prefix24"] = str(network)
                except CheckFailed as error:
                    row["error"] = str(error)[:120]
                rows.append(row)
    except CheckFailed as error:
        print(f"sp_ipcheck: {error}")
        return 1
    if args.json:
        print(json.dumps({"identities": rows}, ensure_ascii=False, indent=1))
        return 0
    for row in rows:
        shown = ".".join(row["ip"].split(".")[:2]) + ".x.x" if row["ip"] else "-"
        suffix = row["error"] or row["prefix24"]
        print(f"{row['identity_id']:04d}: {shown:16s} session={row['session']} {suffix}")
    measured = [row for row in rows if row["prefix24"]]
    duplicates = len(measured) - len({row["prefix24"] for row in measured})
    print(
        f"measured={len(measured)}/{len(rows)} distinct_/24={len({row['prefix24'] for row in measured})} "
        f"shared_subnets={duplicates}"
    )
    for row in rows:
        if row["error"]:
            print(f"warning: {row['identity_id']:04d} could not be measured")
    return 0 if duplicates == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
