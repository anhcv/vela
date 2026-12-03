#!/usr/bin/env python
"""Turn "New collab" mail into catalog rows, and optionally into campaigns.

Collabs tells the mailbox before the API is convenient to poll: every approval
arrives as one message that names the brand, the affiliate link and the rate. The
mail is the index; the platform stays the evidence. This tool reads the new
messages, works out which identity the message was addressed to, syncs only that
identity, exports the catalog and — with --ads — builds and starts whatever
campaign the engine finds deployable.

list    show the newest "New collab" messages and what they resolve to
run     process unseen messages; --commit syncs and exports, --ads builds campaigns
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from check_connections import GMAIL_MESSAGES, gmail_session, load_config  # noqa: E402
from ap import state  # noqa: E402

STATE_PATH = ROOT / ".local" / "state" / "collab-mail.json"
QUERY = 'from:no-reply@shopify.com subject:"New collab" newer_than:30d'
SUBJECT = re.compile(r"New collab(?: alert!?)?\s*(?:with\s+)?(?:.+?\+\s*)?(?P<brand>[^-]+?)\s*(?:-|$)",
                     re.IGNORECASE)
HREF = re.compile(r'href=["\']([^"\']+)["\']', re.IGNORECASE)
LINK = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
PERCENT = re.compile(r"(?:you earn|earn|commission)[^0-9]{0,40}(\d+(?:\.\d+)?)\s*%",
                     re.IGNORECASE)
TAG = re.compile(r"<[^>]+>")
SKIP_HOSTS = ("w3.org", "shopify.com", "google.com", "gstatic.com", "googleusercontent",
              "schema.org", "list-manage", "mailchimp", "fonts.googleapis",
              "fonts.gstatic", "facebook", "instagram.com", "twitter", "youtube")
STORE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,}(?:[/?][^\s<>\"']*)?")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def load_state() -> dict:
    if STATE_PATH.is_file():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except ValueError:
            return {"processed": {}}
    return {"processed": {}}


def save_state(data: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _text_part(part) -> str:
    if part.get("body", {}).get("data"):
        try:
            return base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", "replace")
        except (ValueError, KeyError):
            return ""
    for child in part.get("parts") or []:
        if child.get("mimeType") == "text/plain":
            found = _text_part(child)
            if found:
                return found
    for child in part.get("parts") or []:
        found = _text_part(child)
        if found:
            return found
    return ""


def parse_message(detail: dict) -> dict:
    payload = detail.get("payload") or {}
    headers = {header.get("name", "").lower(): header.get("value", "")
               for header in payload.get("headers") or []}
    subject = headers.get("subject", "")
    body = _text_part(payload)
    recipients = " ".join(headers.get(name, "") for name in
                          ("to", "delivered-to", "x-original-to"))
    brand = ""
    text = " ".join(TAG.sub(" ", body).split())
    if "new collab alert" in subject.casefold():
        brand = subject.split("+")[-1].strip(" -")
    elif "new collab with" in subject.casefold():
        brand = re.split(r"new collab with", subject, flags=re.IGNORECASE)[-1].strip(" -")
    if not brand:
        brand = subject.strip()[:60]
    links = []
    for value in STORE.findall(text):
        value = value.rstrip(".,);")
        lowered = value.lower()
        if any(host in lowered for host in SKIP_HOSTS) or lowered.endswith(".png"):
            continue
        if lowered not in [item.lower().removeprefix("https://") for item in links]:
            # Keep the code's case: the platform's link is the truth, but the
            # message must not be misread either.
            links.append(value if lowered.startswith("http") else "https://" + value)
    if not links:
        for value in HREF.findall(body):
            value = value.rstrip(".,);")
            if not value.lower().startswith("http"):
                continue
            if any(host in value.lower() for host in SKIP_HOSTS):
                continue
            if value not in links:
                links.append(value)
    compact = re.sub(r"[^a-z0-9]+", "", brand.casefold())
    links.sort(key=lambda url: 0 if compact and compact in re.sub(
        r"[^a-z0-9]+", "", url.casefold())[:40] else 1)
    percent = None
    found = PERCENT.search(text)
    if found:
        try:
            percent = float(found.group(1))
        except ValueError:
            percent = None
    return {
        "message_id": detail.get("id", ""),
        "subject": subject,
        "brand": brand,
        "link": links[0] if links else "",
        "percent": percent,
        "recipients": sorted({address for address in EMAIL.findall(recipients)}),
        "received": str(detail.get("internalDate") or ""),
    }


def alias_map() -> dict:
    mapping = {}
    with state.open_catalog() as db:
        for identity_id in state.identity_ids_only(db):
            try:
                row = state.identity(identity_id)
            except Exception:  # noqa: BLE001 - one bad row must not stop the map
                continue
            alias = str(row["alias"] or "").strip().casefold()
            if alias:
                mapping[alias.split("@")[0]] = identity_id
                mapping[alias] = identity_id
    return mapping


def identity_for(message: dict, aliases: dict):
    for address in message["recipients"]:
        local = address.split("@")[0].casefold()
        if local in aliases:
            return aliases[local]
        if address.casefold() in aliases:
            return aliases[address.casefold()]
    return None


def fetch_messages(session, limit: int) -> list:
    response = session.get(GMAIL_MESSAGES, params={"q": QUERY, "maxResults": limit},
                           timeout=20, allow_redirects=False)
    if response.status_code != 200:
        raise RuntimeError("Gmail returned HTTP " + str(response.status_code))
    items = response.json().get("messages") or []
    messages = []
    for item in items:
        detail = session.get(GMAIL_MESSAGES + "/" + item["id"], params={"format": "full"},
                             timeout=20, allow_redirects=False)
        if detail.status_code != 200:
            continue
        messages.append(parse_message(detail.json()))
    return messages


def run(cmd, timeout=300):
    result = subprocess.run([sys.executable, *cmd], cwd=str(ROOT),
                            capture_output=True, text=True, timeout=timeout)
    return result.returncode, (result.stdout or "").strip(), (result.stderr or "").strip()


def process(args) -> dict:
    aliases = alias_map()
    state_data = load_state()
    processed = state_data.setdefault("processed", {})
    report = {"new": [], "skipped": 0, "unmatched": [], "synced": {}, "offers": [],
              "campaigns": []}
    with gmail_session(load_config()) as session:
        messages = fetch_messages(session, args.limit)
    pending = [message for message in messages
               if message["message_id"] not in processed]
    report["skipped"] = len(messages) - len(pending)
    for message in reversed(pending):
        identity_id = identity_for(message, aliases)
        entry = {**message, "identity_id": identity_id}
        report["new"].append(entry)
        if identity_id is None:
            report["unmatched"].append(message["message_id"])
            processed[message["message_id"]] = {
                "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "identity_id": None, "brand": message["brand"], "state": "unmatched"}
            continue
        if not args.commit:
            continue
        code, out, err = run(["scripts/ap_sync.py", "--identity", str(identity_id),
                              "--timeout-seconds", "150"], timeout=240)
        report["synced"][str(identity_id)] = {"code": code, "tail": (out or err)[-400:]}
        processed[message["message_id"]] = {
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "identity_id": identity_id, "brand": message["brand"],
            "state": "synced" if code == 0 else "sync_failed"}
    if args.commit and pending:
        run(["scripts/aff_offers.py", "export"], timeout=180)
        report["offers"] = offers_ready()
        if args.ads:
            report["campaigns"] = campaign(args)
    save_state(state_data)
    return report


def offers_ready() -> list:
    """Offers with a link and no active binding: the ones the engine can run."""
    import sqlite3
    path = ROOT / ".local" / "vela-ads.sqlite3"
    if not path.is_file():
        return []
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    rows = db.execute(
        "SELECT o.id, o.brand_name, v.link FROM offers o"
        " JOIN offer_versions v ON v.id = (SELECT id FROM offer_versions"
        "   WHERE offer_id=o.id ORDER BY effective_from DESC, id DESC LIMIT 1)"
        " WHERE o.status='open' AND v.link<>''").fetchall()
    bound = {row[0] for row in db.execute(
        "SELECT offer_version_id FROM campaign_bindings WHERE effective_to IS NULL")}
    versions = {row["offer_id"]: row["id"] for row in db.execute(
        "SELECT id, offer_id FROM offer_versions")}
    ready = []
    for row in rows:
        if versions.get(row["id"]) in bound:
            continue
        ready.append({"offer_id": row["id"], "brand": row["brand_name"],
                      "link": row["link"]})
    db.close()
    return ready


def campaign(args) -> list:
    """Build every ready offer and start the ones the engine calls deployable."""
    results = []
    for offer in offers_ready():
        slug = re.sub(r"[^a-z0-9]+", "-", offer["brand"].casefold()).strip("-")[:30]
        csv_path = ".local/ads-keywords/brand-" + slug + ".csv"
        steps = []
        code, out, err = run(["scripts/ads_keywords.py", "research", "--offer",
                              offer["offer_id"], "--mode", "brand", "--out", csv_path],
                             timeout=240)
        steps.append({"research": code})
        if code != 0:
            results.append({"offer": offer, "steps": steps, "built": False,
                            "error": (err or out)[-300:]})
            continue
        code, out, err = run(["scripts/ads_keywords.py", "import", "--offer",
                              offer["offer_id"], "--file", csv_path,
                              "--source", "keyword_planner", "--metric-type",
                              "search_volume"], timeout=120)
        steps.append({"import": code})
        if code != 0:
            results.append({"offer": offer, "steps": steps, "built": False,
                            "error": (err or out)[-300:]})
            continue
        code, out, err = run(["scripts/ads_blueprint.py", "build", "--offer",
                              offer["offer_id"], "--aov-vnd", "1000000"], timeout=240)
        steps.append({"build": code})
        deployable = '"core_brand"' in out and '"deployable_tiers": [\n' in out
        results.append({"offer": offer, "steps": steps, "built": code == 0,
                        "deployable": deployable})
        if code == 0:
            # Every offer gets a report file, whether or not it can run: the
            # assumptions and the reason it was withheld are the record.
            run(["scripts/ads_brand_report.py", "write", "--offer", offer["offer_id"]],
                timeout=120)
        if code != 0 or not deployable or not args.commit:
            continue
        blueprint_id = ""
        found = re.search(r'"blueprint_id": "([^"]+)"', out)
        if found:
            blueprint_id = found.group(1)
        results[-1]["blueprint_id"] = blueprint_id
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["list", "run"])
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--commit", action="store_true",
                        help="really sync the identity and export the catalog")
    parser.add_argument("--ads", action="store_true",
                        help="also build campaigns for the offers that became ready")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    state.load_env()
    if args.command == "list":
        aliases = alias_map()
        with gmail_session(load_config()) as session:
            messages = fetch_messages(session, args.limit)
        processed = set(load_state().get("processed", {}))
        rows = [{**message, "identity_id": identity_for(message, aliases),
                 "seen": message["message_id"] in processed} for message in messages]
        print(json.dumps({"messages": rows}, ensure_ascii=False, indent=2))
        return 0
    report = process(args)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
