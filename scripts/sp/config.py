"""Paths and stage constants for the Shopify/Collabs runtime."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / ".local"
IDENTITY_DB = LOCAL / "vela-identities.sqlite3"
INCIDENTS_DIR = LOCAL / "incidents" / "sp"
LOGS_DIR = LOCAL / "logs" / "sp"
EVIDENCE_DIR = LOCAL / "evidence" / "sp"

SHOPIFY_STAGES = (
    "ready_to_fill", "prefilled", "trial_click_pending", "trial_opened",
    "account_click_pending", "submitted", "email_found", "email_verify_pending", "verified",
)
DONE_SHOPIFY = "verified"
DONE_COLLABS = "waiting_social"

NEXT_ACTION = {
    "gpm_unavailable": "Kiem tra GPM Local API va proxy trong dung profile, roi chay lai.",
    "tabs_ambiguous": "Mo profile, dong bot tab Shopify/Collabs trung lap, giu tab dang dung.",
    "account_form_missing": "Mo tab Accounts signup dung alias hoac doc lai tung buoc truoc khi retry.",
    "account_pending": "Doi soat form, Admin va thu; neu form dung alias con mo thi chay sp_account.py --retry.",
    "trial_unconfirmed": "Doi soat tab signup/Accounts trong dung profile; doc anh evidence roi moi chay lai.",
    "bot_check": "Giu tab foreground cho Shopify xac minh ket noi xong roi chay lai; khong bam lai lien tuc.",
    "email_state": "Mo hop thu va account profile de doi soat; khong mo lai link da dung.",
    "collabs_state": "Mo tab Collabs trong dung profile, doi chieu man hinh roi chay lai sp_collabs.py.",
    "unexpected": "Doc incident, xem anh evidence va log JSONL cua dung identity.",
    "needs_human": "Da dung 2 lan phuc hoi ma man hinh khong tien; mo profile, doc 1 anh, xu ly tay roi moi chay lai.",
    "unknown_screen": "Chup anh + body text da loc trong .local/evidence/sp/<id>; doi chieu giao dien roi sua detection.",
    "profile_locked": "Mot worker khac dang giu lease profile; doi worker do xong hoac kiem tra .local/locks.",
    "focus_unavailable": "Focus mutex khong lay duoc; dong bot browser khac roi chay lai.",
}
