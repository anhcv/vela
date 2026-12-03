"""Paths, endpoints and shared constants for the brand application runtime."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / ".local"
CATALOG_DB = LOCAL / "vela.sqlite3"
IDENTITY_DB = LOCAL / "vela-identities.sqlite3"
IDENTITY_CSV = ROOT / "data" / "final_identity_list.csv"
SESSION_STORE = LOCAL / "collabs-sessions.json"
EVIDENCE_DIR = LOCAL / "evidence" / "ap"
LOGS_DIR = LOCAL / "logs" / "ap"
INCIDENTS_DIR = LOCAL / "incidents" / "ap"
# Keepalive observations get their own folder: one file per identity per stage,
# otherwise a sweep replaces an apply incident and clears it on success.
KEEPALIVE_INCIDENTS_DIR = LOCAL / "incidents" / "keepalive"
REPORTS_DIR = ROOT / "reports"

PING_URL = "https://api.collabs.shopify.com/ping"
GRAPHQL_URL = "https://api.collabs.shopify.com/creator/graphql"
COLLABS_HOME = "https://collabs.shopify.com/collabs"
COLLABS_ORIGIN = "THEME_EXTENSION"

# Collabs caps creator applications at 10 per rolling week (help.shopify.com
# "weekly application limit"). The API reports its own limit; the local count is
# a second, conservative gate.
DEFAULT_APPLICATION_LIMIT = 10
WEEK_SECONDS = 7 * 24 * 3600

STAGES = ("not_started", "session_ready", "surveyed", "drafted", "applied", "synced", "blocked")
NEXT_ACTION = {
    "auth_expired": "Refresh the Collabs session for this identity (ap_session.py), then rerun.",
    "denied": "Collabs refused the request (403). Check the account's access with its owner before any re-login.",
    "no_session": "No local session to test. Mint one with ap_session.py for this identity, then rerun.",
    "identity_mismatch": "The session belongs to a different account. Stop, compare with the identity mapping, and ask the owner.",
    "identity_missing": "The provider returned no identity. Do not write anything for this identity; verify it with the owner.",
    "unauthorized": "The brand is closed or not open to this creator. Leave it unavailable.",
    "quota": "The weekly application limit is spent. Wait for the window to reset.",
    "api_changed": "Capture the page network again (ap_probe.py) and update scripts/ap/api.py.",
    "graphql": "Read the GraphQL error in the incident file; fix the input, do not retry blindly.",
    "needs_human": "An application answer needs a human decision before submitting.",
    "gpm_unavailable": "Check GPM Local API and the assigned proxy, then rerun.",
    "network": "Transient network error. Rerun the same step.",
    "unexpected": "Read the incident, the evidence JSON and the run log for this identity.",
}
