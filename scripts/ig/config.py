"""Paths, stages and table shape shared by every Instagram tool."""

from pathlib import Path
import re


IDENTITY_DB = Path(".local/vela-identities.sqlite3")
TOKEN_STORE = Path(".local/instagram-tokens.json")
EVIDENCE_ROOT = Path(".local/evidence/ig")
LOGS_DIR = Path(".local/logs/ig")
INCIDENTS_DIR = Path(".local/incidents/ig")
INSTAGRAM = "https://www.instagram.com/"
COLLABS_HOST = "collabs.shopify.com"
COOKIE_LIFETIME = 31556926
USERNAME = re.compile(r"^[A-Za-z0-9._]{1,30}$")
COOKIE_NAME = re.compile(r"^[A-Za-z0-9_.\-]+$")
UA_MARKERS = {"useragent", "_uafec"}
STAGES = (
    "not_started", "token_pending", "token_purchased", "cookie_imported",
    "ig_logged_in", "connect_opened", "ig_professional", "oauth_allowed",
    "collabs_connected", "guidelines_done", "waitlist_ineligible",
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS instagram_run (
    identity_id INTEGER PRIMARY KEY REFERENCES identity(id),
    alias TEXT NOT NULL,
    profile_id TEXT NOT NULL,
    handle TEXT,
    token_ref TEXT,
    token_sha256 TEXT,
    purchase_trans_id TEXT,
    purchase_attempts INTEGER NOT NULL DEFAULT 0,
    stage TEXT NOT NULL DEFAULT 'not_started',
    reason TEXT,
    updated_at INTEGER NOT NULL
)
"""
RUN_FIELDS = {"handle", "token_ref", "token_sha256", "purchase_trans_id", "purchase_attempts", "stage", "reason"}
