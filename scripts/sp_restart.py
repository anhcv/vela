#!/usr/bin/env python
"""Restart onboarding for an identity whose Shopify account was never created.

The reset is deliberately narrow: it refuses when a verification message or a
Shopify store/trial tab already exists, because that means an account may be
live and a second signup would duplicate it. It keeps the GPM profile and the
assigned alias, clears only the signup checkpoint, and writes local evidence.
"""

import argparse
from contextlib import closing
import json
import time
from pathlib import Path

from check_connections import CheckFailed, load_config
from runtime_guard import write_json_evidence
from shopify_signup import gpm_browser, official_host, shopify_account_created, shopify_admin_onboarding
from urllib.parse import urlsplit

from sp.config import EVIDENCE_DIR
from sp.state import clear_incident, connect_db, parse_identities, status

RESTARTABLE = {"ready_to_fill", "prefilled", "trial_click_pending", "trial_opened", "account_click_pending"}


def restartable(stage, message_id, urls):
    """A restart is safe only when no account evidence exists."""
    if message_id:
        return False, "a verification message is already recorded"
    if any(shopify_account_created(url) or shopify_admin_onboarding(url) for url in urls):
        return False, "a Shopify store or trial checkout tab is already open"
    if stage not in RESTARTABLE:
        return False, f"stage {stage} cannot be restarted"
    return True, ""


def inspect_urls(browser):
    return [page.url for context in browser.contexts for page in context.pages]


def restart_identity(db, identity_id, dry_run=False):
    row = status(db, identity_id)
    run = db.execute(
        "SELECT stage, message_id, trial_retries FROM signup_run WHERE identity_id = ?", (identity_id,)
    ).fetchone()
    stage = run["stage"] if run else "ready_to_fill"
    message_id = run["message_id"] if run else None
    config = load_config()
    with gpm_browser(config, row["profile_id"]) as browser:
        urls = inspect_urls(browser)
        print(f"Identity {identity_id:04d}: {len(urls)} tab(s) in the assigned profile.", flush=True)
    ok, reason = restartable(stage, message_id, urls)
    if not ok:
        raise CheckFailed(f"Cannot restart: {reason}.")
    payload = {
        "identity_id": identity_id,
        "old_stage": stage,
        "old_trial_retries": run["trial_retries"] if run else 0,
        "profile_id": row["profile_id"],
        "reason": "manual restart after a state with no account evidence",
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    write_json_evidence(EVIDENCE_DIR / f"{identity_id:04d}", "shopify-restart", payload)
    if dry_run:
        return payload
    with db:
        db.execute(
            "UPDATE signup_run SET stage = 'ready_to_fill', trial_retries = 0, message_id = NULL, "
            "updated_at = ? WHERE identity_id = ?",
            (int(time.time()), identity_id),
        )
    clear_incident(identity_id)
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    results = {}
    try:
        with closing(connect_db()) as db:
            for identity_id in parse_identities(args.identities):
                try:
                    results[identity_id] = restart_identity(db, identity_id, dry_run=args.dry_run)
                except CheckFailed as error:
                    results[identity_id] = {"error": str(error)}
                    print(f"Identity {identity_id:04d}: {error}")
    except CheckFailed as error:
        print(f"sp_restart: {error}")
        return 1
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=1, default=str))
    return 0 if all("error" not in value for value in results.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
