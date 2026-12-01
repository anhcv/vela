"""Paths and fixed rules for the affiliate input tools.

The catalog is an external, read-only source of truth. The Ads database is the
only writable store. Every enumerated state is listed here so a typo cannot
silently become a different meaning downstream.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / ".local"
CATALOG_DB = LOCAL / "vela.sqlite3"
ADS_DB = LOCAL / "vela-ads.sqlite3"
INCIDENT_ROOT = LOCAL / "incidents" / "ads"
LOG_ROOT = LOCAL / "logs" / "ads"

LINK_STATES = ("confirmed", "retained", "stale", "failed_sync", "no_link")
CAPTURE_STATES = ("complete", "partial", "failed")
CONFIRM_TTL_SECONDS = 24 * 3600
VERIFY_INTERVAL_SECONDS = 24 * 3600
MAX_PAGES = 100
DEFAULT_PAGE_SIZE = 100
DEFAULT_WINDOW_DAYS = 7

VERIFY_SOURCE_PREFIX = "verify:"
ATTEMPTED_STATE = "attempted"
OBSERVED_STATES = ("confirmed", "retained", "stale", "failed_sync")

NEXT_ACTION = {
    "catalog": "check .local/vela.sqlite3 and rerun with the catalog in place",
    "ads_db": "check .local/vela-ads.sqlite3 permissions and rerun",
    "config": "fix the command arguments or the local paths",
    "contract": "fix the report file so every capture has its required fields",
    "capture_conflict": "a capture_id was reused with different data; use a new capture_id",
    "page_shape": "the source returned an ambiguous page; retry and keep the capture partial",
    "auth_expired": "refresh the Collabs session for this identity (ap_session.py), then rerun",
    "network": "retry the same step; if it repeats, read the incident file",
    "rate_limited": "wait for the source window and retry",
    "graphql": "capture the Collabs network again and update the analytics query",
    "account": "sync creators first (ap_sync.py) and confirm the identity id",
    "offer_missing": "run: python scripts/aff_offers.py export",
    "offer": "check the offer or partnership id and rerun",
    "no_partnerships": "the catalog has no partnerships; check the catalog import",
    "unexpected": "read the incident, the evidence and the run log",
}
