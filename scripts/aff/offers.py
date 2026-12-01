"""Export catalog partnerships as offers with immutable term versions.

The catalog's stored affiliate link is history: ``save_partnership`` keeps the
old value when a later sync returns nothing. Therefore a stored link is
``retained``, never ``confirmed``. Confirmation needs a deliberate observation
whose source carries the fingerprint of the link that was actually observed,
made after the current version took effect and fresher than the TTL.

Offer versions are immutable in their terms. A transition away from a term set
and back reuses that term row and advances its ``effective_from`` to the new
transition, so the intervening version stays in history and the current period
starts at the right time.
"""

from __future__ import annotations

import json
import sqlite3

from . import config, db
from .errors import AffError

OPEN_STATUS = "open"
INACTIVE_STATUS = "inactive"

CATALOG_QUERY = """
SELECT p.id AS partnership_id, p.creator_id, p.brand_id,
       coalesce(b.name, '') AS brand_name, coalesce(b.store_id, '') AS store_id,
       p.status AS partnership_status,
       coalesce(p.affiliate_link, '') AS link,
       coalesce(p.currency, '') AS currency,
       p.holding_period AS holding_days,
       coalesce(p.commission_rules, '[]') AS commission_rules,
       p.synced_at,
       a.state AS application_state,
       a.link AS application_link
FROM partnerships p
LEFT JOIN brands b ON b.id = p.brand_id
LEFT JOIN applications a
       ON a.partnership_id = p.id AND a.creator_id = p.creator_id
      AND a.brand_id = p.brand_id
ORDER BY p.id
"""


def offer_id_for(partnership_id) -> str:
    return "offer-" + str(partnership_id)


def normalize_link(value) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if not text.lower().startswith(("http://", "https://")):
        text = "https://" + text.lstrip("/")
    return text


def link_fingerprint(link: str) -> str:
    return config.VERIFY_SOURCE_PREFIX + db.digest(link)[:16]


def commission_rules(value):
    try:
        parsed = json.loads(value or "[]")
    except ValueError:
        return []
    return parsed if isinstance(parsed, list) else []


def terms_for(row) -> dict:
    return {
        "link": normalize_link(row["link"]),
        "currency": str(row["currency"] or ""),
        "holding_days": row["holding_days"],
        "commission_rules": commission_rules(row["commission_rules"]),
    }


def checksum_for(terms: dict) -> str:
    return db.digest(db.canonical(terms))


def current_version(conn: sqlite3.Connection, oid: str):
    return conn.execute(
        "SELECT * FROM offer_versions WHERE offer_id=?"
        " ORDER BY effective_from DESC, id DESC LIMIT 1", (oid,)).fetchone()


def derive_link_state(conn: sqlite3.Connection, oid: str, link: str,
                      effective_from: str, now: str):
    """Return (state, observed_at) from observations of this exact link."""
    if not link:
        return "no_link", None
    row = conn.execute(
        "SELECT observed_at, state FROM link_observations"
        " WHERE offer_id=? AND deliberate=1 AND source=?"
        "   AND state IN ('confirmed','retained','stale','failed_sync')"
        "   AND observed_at>=?"
        " ORDER BY observed_at DESC, id DESC LIMIT 1",
        (oid, link_fingerprint(link), effective_from)).fetchone()
    if row is None:
        return "retained", None
    state = str(row["state"])
    observed = row["observed_at"]
    if state == "confirmed":
        age = db.seconds_between(now, observed)
        if age is None or age > config.CONFIRM_TTL_SECONDS:
            return "stale", observed
        return "confirmed", observed
    if state in ("stale", "failed_sync"):
        return state, observed
    return "retained", observed


def _upsert_offer(conn: sqlite3.Connection, oid: str, row):
    """Return 'created', 'updated' or None when the row is already current."""
    existing = conn.execute("SELECT * FROM offers WHERE id=?", (oid,)).fetchone()
    values = {
        "partnership_id": str(row["partnership_id"]),
        "creator_id": str(row["creator_id"]),
        "brand_id": str(row["brand_id"] or ""),
        "brand_name": str(row["brand_name"] or ""),
        "store_id": str(row["store_id"] or ""),
        "status": OPEN_STATUS if str(row["partnership_status"]) == "JOINED"
        else INACTIVE_STATUS,
    }
    if existing is None:
        conn.execute(
            "INSERT INTO offers(id, partnership_id, creator_id, brand_id, brand_name,"
            " store_id, status) VALUES(?,?,?,?,?,?,?)",
            (oid, values["partnership_id"], values["creator_id"], values["brand_id"],
             values["brand_name"], values["store_id"], values["status"]))
        return "created"
    changes = {column: value for column, value in values.items()
               if str(existing[column] or "") != str(value or "")}
    if not changes:
        return None
    assignments = ", ".join(column + "=?" for column in changes)
    conn.execute("UPDATE offers SET " + assignments + " WHERE id=?",
                 (*changes.values(), oid))
    return "updated"


def _insert_version(conn: sqlite3.Connection, oid: str, terms: dict, checksum: str,
                    link_state: str, observed_at, effective_from: str) -> str:
    version_id = oid + "-v" + checksum[:16]
    conn.execute(
        "INSERT INTO offer_versions(id, offer_id, link, link_state, link_observed_at,"
        " currency, holding_days, commission_json, checksum, effective_from)"
        " VALUES(?,?,?,?,?,?,?,?,?,?)",
        (version_id, oid, terms["link"], link_state, observed_at, terms["currency"],
         terms["holding_days"], db.canonical(terms["commission_rules"]), checksum,
         effective_from))
    return version_id


def _set_version_state(conn: sqlite3.Connection, version, link_state: str,
                       observed_at) -> bool:
    if version["link_state"] == link_state and version["link_observed_at"] == observed_at:
        return False
    conn.execute("UPDATE offer_versions SET link_state=?, link_observed_at=? WHERE id=?",
                 (link_state, observed_at, version["id"]))
    return True


def export_offers(conn: sqlite3.Connection, catalog: sqlite3.Connection,
                  now: str | None = None) -> dict:
    """Upsert every partnership as one offer; unchanged input writes nothing."""
    now = now or db.now_iso()
    fetched = catalog.execute(CATALOG_QUERY).fetchall()
    # One offer per partnership even if a catalog join ever produces two rows.
    unique = {}
    for row in fetched:
        unique.setdefault(str(row["partnership_id"]), row)
    rows = list(unique.values())
    if not rows:
        raise AffError("no_partnerships", "The catalog returned no partnerships.",
                       exit_code=2)

    counters = {"offers_created": 0, "offers_updated": 0, "versions_created": 0,
                "versions_reused": 0, "versions_updated": 0, "versions_unchanged": 0}
    link_states = {state: 0 for state in config.LINK_STATES}
    partnership_status = {}
    missing_application = 0
    joined_without_link = 0

    with db.transaction(conn):
        for row in rows:
            partnership_id = str(row["partnership_id"])
            oid = offer_id_for(partnership_id)
            terms = terms_for(row)
            checksum = checksum_for(terms)
            status = str(row["partnership_status"] or "")
            partnership_status[status] = partnership_status.get(status, 0) + 1
            if row["application_state"] is None:
                missing_application += 1
            if status == "JOINED" and not terms["link"]:
                joined_without_link += 1

            changed = _upsert_offer(conn, oid, row)
            if changed == "created":
                counters["offers_created"] += 1
            elif changed == "updated":
                counters["offers_updated"] += 1

            version = current_version(conn, oid)
            if version is None:
                link_state, observed = derive_link_state(
                    conn, oid, terms["link"], now, now)
                _insert_version(conn, oid, terms, checksum, link_state, observed, now)
                counters["versions_created"] += 1
                link_states[link_state] += 1
                continue

            if version["checksum"] == checksum:
                link_state, observed = derive_link_state(
                    conn, oid, terms["link"], version["effective_from"], now)
                if _set_version_state(conn, version, link_state, observed):
                    counters["versions_updated"] += 1
                else:
                    counters["versions_unchanged"] += 1
                link_states[link_state] += 1
                continue

            existing = conn.execute(
                "SELECT * FROM offer_versions WHERE offer_id=? AND checksum=?",
                (oid, checksum)).fetchone()
            if existing is not None:
                # A -> B -> A: reuse the immutable term row and start a new period.
                conn.execute("UPDATE offer_versions SET effective_from=? WHERE id=?",
                             (now, existing["id"]))
                link_state, observed = derive_link_state(
                    conn, oid, terms["link"], now, now)
                _set_version_state(conn, existing, link_state, observed)
                counters["versions_reused"] += 1
                link_states[link_state] += 1
                continue

            link_state, observed = derive_link_state(conn, oid, terms["link"], now, now)
            _insert_version(conn, oid, terms, checksum, link_state, observed, now)
            counters["versions_created"] += 1
            link_states[link_state] += 1

    applications_total = catalog.execute("SELECT count(*) FROM applications").fetchone()[0]
    approved = catalog.execute(
        "SELECT count(*) FROM applications WHERE state='approved'").fetchone()[0]
    orphan_applications = catalog.execute(
        "SELECT count(*) FROM applications a WHERE a.partnership_id IS NOT NULL"
        " AND a.partnership_id<>'' AND NOT EXISTS"
        " (SELECT 1 FROM partnerships p WHERE p.id=a.partnership_id)").fetchone()[0]
    draft_partnerships = partnership_status.get("DRAFT", 0)
    draft_without_application = catalog.execute(
        "SELECT count(*) FROM partnerships p WHERE p.status='DRAFT'"
        " AND NOT EXISTS (SELECT 1 FROM applications a WHERE a.partnership_id=p.id)"
    ).fetchone()[0]

    offers_with_link = sum(link_states[state] for state in
                           ("confirmed", "retained", "stale", "failed_sync"))
    return {
        "offers": len(rows),
        "open": sum(1 for row in rows if str(row["partnership_status"]) == "JOINED"),
        "inactive": sum(1 for row in rows if str(row["partnership_status"]) != "JOINED"),
        "partnership_status": partnership_status,
        "applications": applications_total,
        "applications_approved": approved,
        "applications_missing_partnership": orphan_applications,
        "draft_partnerships": draft_partnerships,
        "draft_without_application": draft_without_application,
        "partnerships_without_application": missing_application,
        "joined_without_link": joined_without_link,
        "awaiting_link": joined_without_link,
        "offers_with_link": offers_with_link,
        "link_states": link_states,
        **counters,
    }


def list_offers(conn: sqlite3.Connection, status: str | None = None,
                link_state: str | None = None) -> list:
    query = """
    SELECT o.id AS offer_id, o.partnership_id, o.creator_id, o.brand_id,
           o.brand_name, o.store_id, o.status, o.created_at,
           v.link, v.link_state, v.link_observed_at, v.currency, v.holding_days,
           v.checksum, v.effective_from
    FROM offers o
    LEFT JOIN offer_versions v ON v.id = (
        SELECT id FROM offer_versions WHERE offer_id=o.id
        ORDER BY effective_from DESC, id DESC LIMIT 1)
    """
    clauses, params = [], []
    if status:
        clauses.append("o.status=?")
        params.append(status)
    if link_state:
        clauses.append("coalesce(v.link_state,'no_link')=?")
        params.append(link_state)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY o.brand_name, o.id"
    return [dict(row) for row in conn.execute(query, params).fetchall()]


def show_offer(conn: sqlite3.Connection, value: str) -> dict:
    offer = conn.execute(
        "SELECT * FROM offers WHERE id=? OR partnership_id=?",
        (value, value)).fetchone()
    if offer is None:
        raise AffError("offer", "No offer matches " + str(value), exit_code=1)
    versions = [dict(row) for row in conn.execute(
        "SELECT * FROM offer_versions WHERE offer_id=?"
        " ORDER BY effective_from, id", (offer["id"],)).fetchall()]
    observations = [dict(row) for row in conn.execute(
        "SELECT * FROM link_observations WHERE offer_id=?"
        " ORDER BY observed_at, id", (offer["id"],)).fetchall()]
    result = dict(offer)
    result["versions"] = versions
    result["observations"] = observations
    result["current_version"] = versions[-1] if versions else None
    return result
