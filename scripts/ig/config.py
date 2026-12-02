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

# Every blocked identity gets one machine-readable next action so a later agent
# does not have to rediscover the recovery path from a transcript.
NEXT_ACTION = {
    "token_invalid": "Thu lai cung token mot lan, roi de runner mua token thay (toi da 3).",
    "account_suspended": "Chay scripts/ig_recover.py --identity N --reason account_suspended roi chay lai; token treo khong dung lai.",
    "login_challenge": "Dung ID, ghi needs_human; khong tu vuot challenge.",
    "handle_mismatch": "Doi chieu handle trong token voi profile; retire token neu lech.",
    "account_missing": "Tai khoan khong ton tai hoac da bi xoa; retire va mua token thay.",
    "token_format": "Token khong dung dinh dang; doc lai token store truoc khi lam gi them.",
    "network_timeout": "Chay lai mot lan; neu lap lai thi kiem tra proxy cua profile.",
    "collabs_state": "Mo tab Collabs trong dung profile, dua ve /onboarding/socials roi chay lai.",
    "collabs_onboarding_required": "Collabs con buoc onboarding; chay sp_collabs/sp_run cho identity nay roi moi connect IG.",
    "switch_error": "Instagram bao 'something went wrong' khi switch professional; doi 15-30s roi chay lai, khong reload/bam lien tuc.",
    "collabs_return_missing": "Tab Instagram khong quay ve Collabs; bam Connect lai tu Collabs.",
    "connect_button_missing": "Collabs khong co nut Connect; chay ig_connect --inspect de xem tab.",
    "connect_not_opened": "Bam Connect khong roi khoi man social; chay ig_connect --inspect, kiem tra tab IG roi chay lai.",
    "not_connected": "Collabs chua hien handle; doi 30s roi chay lai, khong bam Allow lan hai khi chua ro.",
    "ui_changed": "Doc anh evidence, doi chieu playbook muc Instagram; sua detection roi chay lai dung ID.",
    "unexpected_final_screen": "Man cuoi khong phai waitlist; chup anh va doi chieu voi muc tieu giai doan 1.",
    "purchase_ambiguous": "Dung, doi soat .local/clonefbig/orders truoc khi mua tiep.",
    "unexpected": "Doc incident + mot anh, doi chieu playbook; khong brute force.",
    "needs_human": "Da dung 2 lan phuc hoi ma man hinh khong tien; mo profile, doc 1 anh, xu ly tay roi moi chay lai.",
    "unknown_screen": "Chup anh + body text da loc trong .local/evidence/ig/<id>; doi chieu giao dien roi sua detection.",
    "purchase_failed": "Doc order file da luu; sua loi cau hinh/so du roi chay lai dung ID.",
    "profile_locked": "Mot worker khac dang giu lease profile; doi worker do xong hoac kiem tra .local/locks.",
    "focus_unavailable": "Focus mutex khong lay duoc; dong bot browser khac roi chay lai.",
}
