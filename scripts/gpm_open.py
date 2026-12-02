#!/usr/bin/env python
"""Open one assigned GPM profile for manual use, without GPM's proxy pre-check.

GPM's desktop "Open" runs a pre-start proxy check. On Evomi hard sessions that
check intermittently returns ProxyCheckFailed while the proxy itself works, so
the browser window flashes and closes (or never appears at all). The Local API
accepts skip_proxy_check=true; this helper uses it and removes the profile from
the automatic slot ledger so a later start cannot stop the browser. It never
stops, resets or edits a profile.
"""

import argparse
import json
from contextlib import closing
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from check_connections import CheckFailed, gpm_base_url, load_config
from sp.state import connect_db


def resolve(db, identity_id, profile_id):
    if (identity_id is None) == (profile_id is None):
        raise CheckFailed("Pass exactly one of --identity or --profile-id.")
    if identity_id is not None:
        row = db.execute("SELECT profile_id FROM identity WHERE id = ?", (identity_id,)).fetchone()
        if row is None or not row["profile_id"]:
            raise CheckFailed("This identity has no assigned GPM profile.")
        return identity_id, row["profile_id"]
    row = db.execute("SELECT id FROM identity WHERE profile_id = ?", (profile_id,)).fetchone()
    if row is None:
        raise CheckFailed("No identity uses that GPM profile.")
    return row["id"], profile_id


def start(base, profile_id, opener):
    url = f"{base}/profiles/start/{profile_id}?skip_proxy_check=true"
    with opener.open(url, timeout=120) as response:
        payload = json.load(response)
    if not isinstance(payload, dict):
        raise CheckFailed("GPM did not return a start response.")
    if payload.get("success") is not True:
        message = payload.get("message") or "no reason given"
        raise CheckFailed(f"GPM did not open the profile ({message}).")
    data = payload.get("data") or {}
    if data.get("profile_id") != profile_id:
        raise CheckFailed("GPM confirmed a different profile.")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=int)
    parser.add_argument("--profile-id")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        with closing(connect_db()) as db:
            identity_id, profile_id = resolve(db, args.identity, args.profile_id)
        opener = build_opener(ProxyHandler({}))
        data = start(gpm_base_url(load_config()), profile_id, opener)
        from profile_queue import note_stop

        # A human owns this browser now: keep it out of the auto-release ledger.
        note_stop(profile_id)
        result = {
            "identity_id": identity_id,
            "profile_id": profile_id,
            "remote_debugging_port": data.get("remote_debugging_port"),
        }
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(
                f"Identity {identity_id:04d}: profile {profile_id} opened "
                f"(CDP {result['remote_debugging_port']}). Close the browser when done."
            )
        return 0
    except CheckFailed as error:
        print(f"gpm_open: {error}")
        return 1
    except URLError as error:
        code = getattr(error.reason, "winerror", None) or getattr(error.reason, "errno", None)
        print(f"gpm_open: GPM Local API transport failed (code {code}).")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
