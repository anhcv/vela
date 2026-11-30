import csv
import hashlib
import sqlite3
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit


SCHEMA = (
    "CREATE TABLE settings (id INTEGER PRIMARY KEY CHECK(id=1), paused INTEGER NOT NULL DEFAULT 0)",
    "INSERT INTO settings(id) VALUES(1)",
    "CREATE TABLE creators (id TEXT PRIMARY KEY, consent_ref TEXT NOT NULL)",
    """CREATE TABLE brands (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, application_url TEXT UNIQUE NOT NULL,
        paid_media TEXT NOT NULL DEFAULT 'unknown', evidence_ref TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE applications (
        creator_id TEXT NOT NULL REFERENCES creators, brand_id TEXT NOT NULL REFERENCES brands,
        state TEXT NOT NULL, link TEXT NOT NULL DEFAULT '', PRIMARY KEY(creator_id,brand_id))""",
    """CREATE TABLE ledger (
        id TEXT PRIMARY KEY, creator_id TEXT NOT NULL, brand_id TEXT NOT NULL,
        kind TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0), day TEXT NOT NULL,
        sale_id TEXT REFERENCES ledger(id), FOREIGN KEY(creator_id,brand_id)
        REFERENCES applications(creator_id,brand_id))""",
    "CREATE INDEX ledger_day ON ledger(day)",
    "CREATE INDEX ledger_sale ON ledger(sale_id)",
)
STATES = {"draft", "submitted", "approved", "declined", "ended"}
TRANSITIONS = {
    None: {"draft", "submitted", "approved", "declined"},
    "draft": {"submitted", "approved", "declined"},
    "submitted": {"approved", "declined"},
    "declined": {"submitted", "approved"},
    "approved": {"ended"},
    "ended": set(),
}
MEDIA = ("unknown", "allowed", "forbidden")
KINDS = ("commission", "refund", "ad_cost", "payout")


def connect(path, init=False):
    path = Path(path)
    if not init and not path.is_file():
        raise ValueError("Database unavailable. Run init first.")
    if init:
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=15, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        if init:
            db.execute("PRAGMA journal_mode=WAL")
            with db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                    for statement in SCHEMA:
                        db.execute(statement)
                    db.execute("PRAGMA user_version=1")
                if db.execute("PRAGMA user_version").fetchone()[0] == 1:
                    db.execute("""CREATE TABLE application_history (
                        id INTEGER PRIMARY KEY, creator_id TEXT NOT NULL, brand_id TEXT NOT NULL,
                        state TEXT NOT NULL, has_link INTEGER NOT NULL, recorded_at TEXT NOT NULL
                        DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                        FOREIGN KEY(creator_id,brand_id) REFERENCES applications(creator_id,brand_id))""")
                    db.execute("CREATE INDEX history_pair ON application_history(creator_id,brand_id,id)")
                    db.execute("PRAGMA user_version=2")
        if db.execute("PRAGMA user_version").fetchone()[0] != 2:
            raise ValueError("Run init to upgrade a Vela v1 database, or check for a newer client.")
    except Exception:
        db.close()
        raise
    return db


def required(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {field}.")
    return value.strip()


def url(value):
    value = required(value, "URL")
    parsed = urlsplit(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or any(c.isspace() for c in value)):
        raise ValueError("Expected an absolute HTTP(S) URL without embedded credentials.")
    return value


def day(value):
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError("Expected YYYY-MM-DD.")
    return value


def catalog(db, path):
    added = existing = 0
    with open(path, newline="", encoding="utf-8-sig") as source:
        rows = csv.DictReader(source)
        if not {"brand_name", "application_url", "external_id"} <= set(rows.fieldnames or []):
            raise ValueError("Expected brand_name,application_url,external_id headers.")
        for row in rows:
            try:
                application_url = url(row["application_url"])
                brand_id = (row["external_id"] or "").strip() or "brand-" + hashlib.sha256(
                    application_url.encode("utf-8")).hexdigest()[:16]
                name = (row["brand_name"] or "").strip() or urlsplit(application_url).hostname
                current = db.execute("SELECT id, application_url FROM brands WHERE id=? OR application_url=?",
                                     (brand_id, application_url)).fetchall()
                if current:
                    if len(current) != 1 or tuple(current[0]) != (brand_id, application_url):
                        raise ValueError("Brand ID or URL conflicts with an existing program.")
                    existing += 1
                    continue
                db.execute("INSERT INTO brands(id,name,application_url) VALUES(?,?,?)",
                           (brand_id, name, application_url))
                added += 1
            except ValueError as exc:
                raise ValueError(f"Catalog row {rows.line_num}: {exc}") from exc
    return {"inserted": added, "existing": existing}


def register(db, creator, consent):
    creator, consent = required(creator, "creator"), required(consent, "consent reference")
    current = db.execute("SELECT consent_ref FROM creators WHERE id=?", (creator,)).fetchone()
    if current and current[0] != consent:
        raise ValueError("Creator already registered with a different consent reference.")
    db.execute("INSERT OR IGNORE INTO creators VALUES(?,?)", (creator, consent))
    return {"creator": creator, "inserted": current is None}


def require_pair(db, creator, brand):
    if not db.execute("SELECT 1 FROM creators WHERE id=?", (creator,)).fetchone():
        raise ValueError("Register the creator and consent reference first.")
    if not db.execute("SELECT 1 FROM brands WHERE id=?", (brand,)).fetchone():
        raise ValueError("Unknown brand ID.")


def application(db, creator, brand, state, link):
    require_pair(db, creator, brand)
    current = db.execute("SELECT state, link FROM applications WHERE creator_id=? AND brand_id=?",
                         (creator, brand)).fetchone()
    previous = current["state"] if current else None
    if state != previous and state not in TRANSITIONS[previous]:
        raise ValueError(f"Unsupported application transition {previous} -> {state}.")
    if link and state != "approved":
        raise ValueError("Only approved applications accept an affiliate link.")
    current_link = url(link) if link else current["link"] if current else ""
    db.execute("""INSERT INTO applications VALUES(?,?,?,?)
                  ON CONFLICT(creator_id,brand_id) DO UPDATE SET state=excluded.state, link=excluded.link""",
               (creator, brand, state, current_link))
    if not current or previous != state or current_link != current["link"]:
        db.execute("INSERT INTO application_history(creator_id,brand_id,state,has_link) VALUES(?,?,?,?)",
                   (creator, brand, state, bool(current_link)))
    return {"creator": creator, "brand": brand, "state": state, "has_link": bool(current_link)}


def ledger(db, event, creator, brand, kind, amount, event_day, sale):
    event = required(event, "source event ID")
    if not 0 < amount <= 10**15:
        raise ValueError("Amount must be a positive integer in VND, up to 10^15.")
    data = (event, creator, brand, kind, amount, day(event_day), sale)
    current = db.execute("SELECT * FROM ledger WHERE id=?", (event,)).fetchone()
    if current:
        if tuple(current) != data:
            raise ValueError("Event ID already exists with different data.")
        return {"event": event, "inserted": False}
    pair = db.execute("SELECT state FROM applications WHERE creator_id=? AND brand_id=?",
                      (creator, brand)).fetchone()
    if not pair or pair[0] not in {"approved", "ended"}:
        raise ValueError("Record an approved partnership before posting ledger events.")
    if kind == "refund":
        original = db.execute("""SELECT amount, day FROM ledger
                                 WHERE id=? AND creator_id=? AND brand_id=? AND kind='commission'""",
                              (sale, creator, brand)).fetchone()
        if not original or event_day < original["day"]:
            raise ValueError("Refund requires an earlier or same-day commission for this partnership.")
        prior = db.execute("SELECT coalesce(sum(amount),0) FROM ledger WHERE sale_id=?", (sale,)).fetchone()[0]
        if amount + prior > original["amount"]:
            raise ValueError("Refund exceeds the remaining confirmed commission.")
    elif sale is not None:
        raise ValueError("--sale applies only to refunds.")
    db.execute("INSERT INTO ledger VALUES(?,?,?,?,?,?,?)", data)
    return {"event": event, "inserted": True}


def report(db, since, until, details=False):
    since = day(since) if since else "0001-01-01"
    until = day(until) if until else "9999-12-31"
    if since > until:
        raise ValueError("since must be on or before until.")
    values = dict.fromkeys(KINDS, 0)
    for row in db.execute("SELECT kind,sum(amount) FROM ledger WHERE day BETWEEN ? AND ? GROUP BY kind",
                          (since, until)):
        values[row[0]] = row[1]
    pairs = {}
    for row in db.execute("""SELECT e.creator_id, e.brand_id, a.state,
        sum(CASE WHEN e.kind='commission' THEN e.amount
                 WHEN e.kind IN ('refund','ad_cost') THEN -e.amount ELSE 0 END) AS contribution,
        sum(CASE WHEN e.kind='commission' AND e.amount > (
            SELECT coalesce(sum(r.amount),0) FROM ledger r WHERE r.sale_id=e.id AND r.day<=?)
            THEN 1 ELSE 0 END) AS valid_sales
        FROM ledger e JOIN applications a USING(creator_id,brand_id)
        WHERE e.day BETWEEN ? AND ? GROUP BY e.creator_id,e.brand_id,a.state""", (until, since, until)):
        pairs[(row["creator_id"], row["brand_id"])] = dict(row)
    success_by_creator = {}
    for row in pairs.values():
        if row["state"] == "approved" and row["valid_sales"] > 0 and row["contribution"] > 0:
            creator = row["creator_id"]
            success_by_creator[creator] = success_by_creator.get(creator, 0) + 1
    funnel = dict(db.execute("SELECT state,count(*) FROM applications GROUP BY state"))
    approved_by_creator = [row[0] for row in db.execute(
        "SELECT count(*) FROM applications WHERE state='approved' AND link<>'' GROUP BY creator_id")]
    approved = sum(approved_by_creator)
    result = {"currency": "VND", "since": None if since == "0001-01-01" else since,
            "until": None if until == "9999-12-31" else until,
            "approved_with_link_current": approved,
            "approved_waiting_link_current": funnel.get("approved", 0) - approved,
            "creators_with_10_approved_links_current": sum(n >= 10 for n in approved_by_creator),
            "application_states_current": funnel,
            "valid_sales_in_period_as_of_end": sum(p["valid_sales"] for p in pairs.values()),
            "active_profitable_pairs_with_valid_sale": sum(success_by_creator.values()),
            "creators_with_10_profitable_pairs": sum(v >= 10 for v in success_by_creator.values()),
            "commission_vnd": values["commission"], "refund_vnd": values["refund"],
            "ad_cost_vnd": values["ad_cost"], "payout_received_vnd": values["payout"],
            "contribution_after_ads_vnd": values["commission"] - values["refund"] - values["ad_cost"]}
    if details:
        result["partnerships_with_events"] = list(pairs.values())
    return result
