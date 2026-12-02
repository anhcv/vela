#!/usr/bin/env python
"""Stop GPM browsers for finished identities so their proxy session is freed.

GPM/Evomi refused a new profile with `ProxyCheckFailed` once 21 hard sessions
were open, so a 50/day batch cannot keep every finished browser running. This
tool only stops profiles whose identity is finished end to end
(`collabs=waiting_social` and `instagram_run=waitlist_ineligible`), never
resets a profile, and never touches a profile another worker has leased.
"""

import argparse
from contextlib import closing
import json
import time
from pathlib import Path

from check_connections import CheckFailed, load_config, gpm_base_url
from runtime_pool import LOCKS_DIR, ProfileLease, LockBusy
from urllib.request import ProxyHandler, build_opener

from sp.state import connect_db, parse_identities, table_exists

LOGS_DIR = Path(".local/logs/sp")


def release_ready(shopify_stage, collabs_stage, instagram_stage):
    """Only a finished, connected identity may give its browser back."""
    return (
        collabs_stage == "waiting_social"
        and shopify_stage in {"verified", "email_verify_pending"}
        and instagram_stage == "waitlist_ineligible"
    )


def candidate_rows(db, identities):
    rows = []
    for identity_id in identities:
        row = db.execute("SELECT profile_id FROM identity WHERE id = ?", (identity_id,)).fetchone()
        if row is None or not row["profile_id"]:
            continue
        shopify = db.execute("SELECT stage FROM signup_run WHERE identity_id = ?", (identity_id,)).fetchone()
        collabs = db.execute("SELECT stage FROM collabs_run WHERE identity_id = ?", (identity_id,)).fetchone()
        instagram = None
        if table_exists(db, "instagram_run"):
            instagram = db.execute("SELECT stage FROM instagram_run WHERE identity_id = ?", (identity_id,)).fetchone()
        rows.append({
            "identity_id": identity_id,
            "profile_id": row["profile_id"],
            "ready": release_ready(
                shopify["stage"] if shopify else "ready_to_fill",
                collabs["stage"] if collabs else "not_started",
                instagram["stage"] if instagram else "not_started",
            ),
        })
    return rows


def release_one(db, limit=1, started=None):
    """Stop up to `limit` finished profiles and return their identity ids.

    Only profiles this runtime started (the slot ledger) are eligible. A browser
    a human opened from the GPM window has no lease and no ledger entry, so a
    background start must never reclaim it. A profile GPM reports as already
    stopped is removed from the ledger so its slot is not counted again.
    """
    if started is None:
        from profile_queue import active_profiles

        started = active_profiles()
    started = set(started)
    identities = [row[0] for row in db.execute("SELECT id FROM identity ORDER BY id")]
    released = []
    for row in candidate_rows(db, identities):
        if not row["ready"] or row["profile_id"] not in started:
            continue
        lease = None
        try:
            lease = ProfileLease(row["profile_id"], root=LOCKS_DIR).acquire(timeout=0)
        except LockBusy:
            continue
        try:
            if stop_profile(gpm_base_url(load_config()), row["profile_id"]):
                released.append(row["identity_id"])
            else:
                from profile_queue import note_stop

                try:
                    note_stop(row["profile_id"])
                except Exception:
                    pass
        finally:
            lease.release()
        if len(released) >= limit:
            break
    return released


def stop_profile(base, profile_id):
    """GPM answers `success:false, message:OK` when the browser is already stopped."""
    from profile_queue import note_stop

    opener = build_opener(ProxyHandler({}))
    with opener.open(f"{base}/profiles/stop/{profile_id}", timeout=60) as response:
        data = json.load(response)
    if not isinstance(data, dict):
        raise CheckFailed("GPM did not confirm the profile stop.")
    # Only success=true actually frees a proxy session. An already-stopped
    # profile answers success=false/message=OK and must not count as a release.
    if data.get("success"):
        try:
            note_stop(profile_id)
        except Exception:
            pass
        return True
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", default="", help="e.g. 1-10; omit with --all")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        with closing(connect_db()) as db:
            if args.identities:
                identities = parse_identities(args.identities)
            elif args.all:
                identities = [row[0] for row in db.execute("SELECT id FROM identity ORDER BY id")]
            else:
                raise CheckFailed("Pass --identities or --all.")
            rows = candidate_rows(db, identities)
            ready = [row for row in rows if row["ready"]]
            if args.limit:
                ready = ready[:args.limit]
            if not ready:
                print("No finished identity is eligible for profile release.")
                return 0
            if args.dry_run:
                print(json.dumps({"releasable": ready, "dry_run": True}, ensure_ascii=False, indent=2))
                return 0
            config = load_config()
            base = gpm_base_url(config)
            released = []
            for row in ready:
                lease = None
                try:
                    lease = ProfileLease(row["profile_id"], root=LOCKS_DIR).acquire(timeout=0)
                except LockBusy:
                    print(f"Identity {row['identity_id']:04d}: profile is leased; skipped.")
                    continue
                try:
                    stopped = stop_profile(base, row["profile_id"])
                finally:
                    lease.release()
                if stopped:
                    released.append(row["identity_id"])
                    print(f"Identity {row['identity_id']:04d}: profile browser stopped; data kept.")
                else:
                    print(f"Identity {row['identity_id']:04d}: browser was already stopped.")
            LOGS_DIR.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%dT%H%M%S")
            path = LOGS_DIR / f"release-{stamp}.jsonl"
            with path.open("w", encoding="utf-8") as output:
                for row in ready:
                    output.write(json.dumps({
                        "identity_id": row["identity_id"],
                        "profile_id": row["profile_id"],
                        "released": row["identity_id"] in released,
                    }) + "\n")
            if args.json:
                print(json.dumps({"released": released, "log": str(path)}, ensure_ascii=False, indent=2))
            return 0
    except CheckFailed as error:
        print(f"sp_release: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
