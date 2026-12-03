"""Operational state for the brand application pipeline.

The business tables live in ``vela.sqlite3`` (see :mod:`vela.store`). This module
joins them to the identity database through ``creators.identity_id`` and keeps
the survey cache, generated answers, quota snapshot and attempt log.
"""

import csv
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

READY_IG_STAGES = ("waitlist_ineligible", "collabs_connected", "guidelines_done")
TERMINAL_SURVEY_STATES = ("dead", "invalid", "closed", "mismatch")
CATALOG_COLUMNS = ("id", "name", "application_url", "agency_gid", "product_category",
                   "category_filter", "categories_all", "policy_status", "policy_reason",
                   "survey_state", "survey_questions", "approved_creator", "approved_at")
CONTENT_MAP = {
    "beauty": {"BEAUTY"},
    "fashion": {"CLOTHING_AND_ACCESSORIES", "WOMENS_CLOTHING", "MENS_CLOTHING"},
    "lifestyle": {"HOME_GOODS_AND_DECOR", "BEAUTY", "FOOD_AND_DRINK", "CLOTHING_AND_ACCESSORIES"},
    "fitness": {"SPORTS_GOODS", "HEALTH_AND_WELLNESS"},
    "health": {"HEALTH_AND_WELLNESS"},
    "food": {"FOOD_AND_DRINK"},
    "home": {"HOME_GOODS_AND_DECOR"},
    "tech": {"TECH", "ELECTRONICS"},
    "parenting": {"BABY_AND_TODDLER"},
    "baby": {"BABY_AND_TODDLER"},
    "pets": {"PET_SUPPLIES_AND_ACCESSORIES"},
    "travel": {"CLOTHING_AND_ACCESSORIES", "HOME_GOODS_AND_DECOR"},
    "art": {"ARTS_AND_CRAFTS", "DIY"},
    "diy": {"DIY"},
    "gaming": {"TECH", "ELECTRONICS"},
}


def creator_id(identity_id):
    return f"creator-{int(identity_id):04d}"


def _default_facts(identity_id, birthday=""):
    identity_id = int(identity_id or 0)
    height_cm = 160 + (identity_id * 7) % 16
    total_inches = round(height_cm / 2.54)
    feet, inches = divmod(total_inches, 12)
    sizes = ("S", "M", "L")
    age = 28
    if birthday and len(birthday) >= 4 and birthday[:4].isdigit():
        age = max(18, 2026 - int(birthday[:4]))
    return {
        "height_cm": str(height_cm),
        "height_ft": f"{feet}'{inches}\"",
        "pant_size": sizes[identity_id % 3],
        "shirt_size": sizes[(identity_id + 1) % 3],
        "dress_size": str(4 + (identity_id % 5) * 2),
        "shoe_size": str(7 + identity_id % 3),
        "comfort_camera": str(8 + identity_id % 2),
        "parent_teen": "No",
        "followers": str(2500 + (identity_id * 137) % 3000),
        "follower_range": "1,000-5,000",
        "engagement": "Weekly",
        "engagement_ratio": "3%",
        "content_style": "Both",
        "region": "USA",
        "country": "United States",
        "age": str(age),
        "email": "",
        "phone": "Prefer email contact",
        "address": "Happy to share my shipping address once approved.",
    }


def creator_facts(db, creator):
    row = db.execute("SELECT * FROM creators WHERE id=?", (creator["id"],)).fetchone()
    if row is None:
        return _default_facts(creator.get("identity_id") or 0, creator.get("birthday") or "")
    try:
        saved = json.loads(row["facts_json"] or "{}")
    except (TypeError, ValueError):
        saved = {}
    facts = _default_facts(row["identity_id"] or 0, row["birthday"] or "")
    facts["email"] = row["alias"] or ""
    facts.update({key: str(value) for key, value in saved.items()
                  if value not in (None, "")})
    return facts


def persona_key(content_categories, product_types):
    def slug(value):
        parts = []
        for chunk in str(value).replace("|", ",").split(","):
            text = "".join(ch.lower() if ch.isalnum() else "-" for ch in chunk.strip())
            while "--" in text:
                text = text.replace("--", "-")
            text = text.strip("-")
            if text:
                parts.append(text)
        return "-".join(parts)

    content, products = slug(content_categories), slug(product_types)
    if not content:
        return "general"
    return f"{content}__{products}" if products else content


def read_identity_csv(path):
    values = {}
    path = Path(path)
    if not path.is_file():
        return values
    with path.open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            try:
                identity = int((row.get("identity_id") or "").strip())
            except ValueError:
                continue
            values[identity] = {
                "given_name": (row.get("given_name") or "").strip(),
                "family_name": (row.get("family_name") or "").strip(),
                "birthday": (row.get("date_of_birth") or "").strip(),
                "country": (row.get("country") or "").strip() or "United States",
                "content_categories": (row.get("content_categories") or "").strip(),
                "product_types": (row.get("product_types") or "").strip(),
                "handle": (row.get("instagram_handle") or "").strip(),
            }
    return values


def sync_creators(db, identity_db, csv_path, only_ready=True, identity_ids=None):
    """Mirror eligible identities into ``creators`` and their apply facts."""
    facts = read_identity_csv(csv_path)
    identity_db = Path(identity_db)
    if not identity_db.is_file():
        raise ValueError("The identity database is missing.")
    rows = []
    with closing(sqlite3.connect(identity_db)) as source:
        source.row_factory = sqlite3.Row
        query = """
            SELECT i.id, i.alias, i.profile_id,
                   coalesce(ir.handle,'') AS handle,
                   coalesce(ir.stage,'') AS ig_stage,
                   coalesce(ir.reason,'') AS ig_reason,
                   coalesce(cr.stage,'') AS collabs_stage
            FROM identity i
            LEFT JOIN instagram_run ir ON ir.identity_id = i.id
            LEFT JOIN collabs_run cr ON cr.identity_id = i.id
            WHERE i.profile_id IS NOT NULL
            ORDER BY i.id
        """
        for row in source.execute(query):
            rows.append(dict(row))
    changed = inserted = skipped = 0
    for row in rows:
        identity = row["id"]
        if identity_ids and identity not in identity_ids:
            continue
        fact = facts.get(identity, {})
        handle = row["handle"] or fact.get("handle", "")
        if only_ready and row["ig_stage"] not in READY_IG_STAGES:
            skipped += 1
            continue
        if not handle:
            skipped += 1
            continue
        key = persona_key(fact.get("content_categories", ""), fact.get("product_types", ""))
        record = {
            "id": creator_id(identity),
            "identity_id": identity,
            "alias": row["alias"],
            "handle": handle,
            "profile_id": row["profile_id"],
            "persona_key": key,
            "given_name": fact.get("given_name", ""),
            "family_name": fact.get("family_name", ""),
            "birthday": fact.get("birthday", ""),
            "country": fact.get("country", "United States"),
            "content_categories": fact.get("content_categories", ""),
            "product_types": fact.get("product_types", ""),
            "ig_stage": row["ig_stage"],
        }
        consent = f"identity-list:{identity:04d};instagram:{handle}"
        current = db.execute("SELECT * FROM creators WHERE id=?", (record["id"],)).fetchone()
        if current is None:
            db.execute("INSERT INTO creators(id,consent_ref) VALUES(?,?)", (record["id"], consent))
            inserted += 1
        else:
            if current["consent_ref"] != consent:
                db.execute("UPDATE creators SET consent_ref=? WHERE id=?", (consent, record["id"]))
            changed += 1
        db.execute("""UPDATE creators SET identity_id=?, alias=?, handle=?, profile_id=?,
                      persona_key=?, given_name=?, family_name=?, birthday=?, country=?,
                      content_categories=?, product_types=?, ig_stage=? WHERE id=?""",
                   (record["identity_id"], record["alias"], record["handle"], record["profile_id"],
                    record["persona_key"], record["given_name"], record["family_name"],
                    record["birthday"], record["country"], record["content_categories"],
                    record["product_types"], record["ig_stage"], record["id"]))
    return {"inserted": inserted, "updated": changed, "skipped": skipped, "read": len(rows)}


def creators(db, only_ready=False):
    query = """SELECT c.*,
        (SELECT count(*) FROM applications a WHERE a.creator_id=c.id) AS applications,
        (SELECT count(*) FROM applications a WHERE a.creator_id=c.id AND a.state='approved') AS approved,
        (SELECT count(*) FROM applications a WHERE a.creator_id=c.id AND a.state='approved' AND a.link<>'') AS with_link,
        (SELECT count(*) FROM applications a WHERE a.creator_id=c.id
            AND a.submitted_at >= strftime('%Y-%m-%dT%H:%M:%fZ','now','-7 days')) AS submitted_7d
        FROM creators c"""
    params = ()
    if only_ready:
        query += " WHERE c.identity_id IS NOT NULL AND c.handle<>''"
    query += " ORDER BY c.identity_id, c.id"
    result = []
    for row in db.execute(query, params).fetchall():
        item = dict(row)
        quota = db.execute("SELECT * FROM apply_quota WHERE identity_id=?", (row["identity_id"],)).fetchone()
        item["quota_limit"] = quota["limit_value"] if quota else None
        item["quota_used_api"] = quota["used_value"] if quota else None
        item["quota_checked_at"] = quota["checked_at"] if quota else None
        result.append(item)
    return result


PROFILE_STATES = ("none", "ready", "skipped", "failed")


def profile_record(db, identity_id):
    """Return the one-time Collabs profile state for an identity."""
    row = db.execute("SELECT * FROM creator_profiles WHERE identity_id=?",
                     (identity_id,)).fetchone()
    if row is None:
        return {"identity_id": identity_id, "state": "none", "display_name": "",
                "about": "", "changed_fields": [], "payload": {}, "user_errors": "",
                "evidence_ref": "", "attempts": 0, "checked_at": None, "updated_at": None}
    item = dict(row)
    try:
        item["changed_fields"] = json.loads(item.pop("changed_fields") or "[]")
    except (TypeError, ValueError):
        item["changed_fields"] = []
    try:
        item["payload"] = json.loads(item.pop("payload_json") or "{}")
    except (TypeError, ValueError):
        item["payload"] = {}
    return item


def profile_ready(db, identity_id):
    row = db.execute("SELECT state FROM creator_profiles WHERE identity_id=?",
                     (identity_id,)).fetchone()
    return bool(row and row["state"] == "ready")


def save_profile(db, identity_id, state, *, display_name="", about="", changed_fields=None,
                 payload=None, user_errors="", evidence_ref=""):
    """Upsert the profile checkpoint; never raises for an unknown identity."""
    if state not in PROFILE_STATES:
        raise ValueError(f"Unknown profile state {state!r}.")
    db.execute("""INSERT INTO creator_profiles
                  (identity_id,state,display_name,about,changed_fields,payload_json,
                   user_errors,evidence_ref,attempts,checked_at,updated_at)
                  VALUES(?,?,?,?,?,?,?,?,1,strftime('%Y-%m-%dT%H:%M:%fZ','now'),
                         strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                  ON CONFLICT(identity_id) DO UPDATE SET
                    state=excluded.state, display_name=excluded.display_name,
                    about=excluded.about, changed_fields=excluded.changed_fields,
                    payload_json=excluded.payload_json, user_errors=excluded.user_errors,
                    evidence_ref=excluded.evidence_ref,
                    attempts=creator_profiles.attempts+1,
                    checked_at=excluded.checked_at, updated_at=excluded.updated_at""",
               (identity_id, state, str(display_name)[:120], str(about)[:400],
                json.dumps(list(changed_fields or []), ensure_ascii=False),
                json.dumps(payload or {}, ensure_ascii=False), str(user_errors)[:500],
                str(evidence_ref)))
    db.execute("""INSERT INTO apply_attempts(identity_id,brand_id,action,outcome,reason,detail)
                  VALUES(?,NULL,'profile',?,?,?)""",
               (identity_id, state, str(user_errors)[:120], ",".join(changed_fields or [])))
    return profile_record(db, identity_id)



def record_attempt(db, identity_id, brand_id, action, outcome, reason="", detail="", ms=0):
    if len(str(detail)) > 1000:
        detail = str(detail)[:1000]
    db.execute("""INSERT INTO apply_attempts(identity_id,brand_id,action,outcome,reason,detail,ms)
                  VALUES(?,?,?,?,?,?,?)""",
               (identity_id, brand_id, action, outcome, str(reason)[:120], str(detail), int(ms)))
    return {"identity_id": identity_id, "brand_id": brand_id, "action": action,
            "outcome": outcome, "reason": reason}


def set_collabs_creator_id(db, identity_id, creator_id):
    """Remember the provider's creator id once the account has been verified.

    Only a value that matched the local alias is written, so later runs can
    compare an exact id instead of trusting whatever the session happens to be.
    """
    value = str(creator_id or "").strip()
    if not value:
        return False
    cursor = db.execute("UPDATE creators SET collabs_creator_id=? WHERE identity_id=? AND "
                        "(collabs_creator_id IS NULL OR collabs_creator_id='')",
                        (value, identity_id))
    return bool(cursor.rowcount)


def collabs_creator_id(db, identity_id):
    row = db.execute("SELECT collabs_creator_id FROM creators WHERE identity_id=?",
                     (identity_id,)).fetchone()
    return str(row[0] or "") if row else ""


def set_quota(db, identity_id, limit_value, used_value, note="rolling 7 days"):
    db.execute("""INSERT INTO apply_quota(identity_id,limit_value,used_value,window_note,checked_at)
                  VALUES(?,?,?,?,strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                  ON CONFLICT(identity_id) DO UPDATE SET limit_value=excluded.limit_value,
                    used_value=excluded.used_value, window_note=excluded.window_note,
                    checked_at=excluded.checked_at""",
               (identity_id, limit_value, used_value, note))


def quota(db, creator):
    if isinstance(creator, str):
        row = db.execute("SELECT identity_id FROM creators WHERE id=?", (creator,)).fetchone()
        if row is None or row["identity_id"] is None:
            raise ValueError("Creator has no linked identity; run sync-creators.")
        creator = row["identity_id"]
    used_local = db.execute("""SELECT count(*) FROM applications a JOIN creators c ON c.id=a.creator_id
                               WHERE c.identity_id=? AND a.submitted_at >=
                                 strftime('%Y-%m-%dT%H:%M:%fZ','now','-7 days')""",
                            (creator,)).fetchone()[0]
    snapshot = db.execute("SELECT * FROM apply_quota WHERE identity_id=?", (creator,)).fetchone()
    limit_value = snapshot["limit_value"] if snapshot else None
    used_api = snapshot["used_value"] if snapshot else None
    used = max(used_local, used_api or 0)
    remaining = None if limit_value is None else max(0, limit_value - used)
    return {"identity_id": creator, "used_local_7d": used_local, "used_api": used_api,
            "limit": limit_value, "remaining": remaining,
            "window": snapshot["window_note"] if snapshot else "rolling 7 days",
            "checked_at": snapshot["checked_at"] if snapshot else None}


def save_survey(db, brand_id, payload):
    questions = payload.get("questions") or []
    db.execute("""UPDATE brands SET survey_state=?, survey_questions=?, survey_json=?,
                  survey_reason=?, survey_attempts=survey_attempts+1,
                  survey_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'), survey_by=? WHERE id=?""",
               (payload.get("state", "surveyed"), len(questions),
                json.dumps(payload, ensure_ascii=False), payload.get("reason", ""),
                payload.get("by", ""), brand_id))


def reset_survey(db, brand_id):
    """Allow a person to re-check a brand marked dead/closed/mismatch."""
    db.execute("""UPDATE brands SET survey_state='none', survey_reason='',
                  survey_json='', survey_questions=0, survey_by=NULL WHERE id=?""",
               (brand_id,))


def brand_survey(db, brand_id):
    row = db.execute("SELECT survey_json, survey_state, survey_at FROM brands WHERE id=?",
                     (brand_id,)).fetchone()
    if row is None or not row["survey_json"]:
        return None
    try:
        payload = json.loads(row["survey_json"])
    except ValueError:
        return None
    payload["state"] = row["survey_state"]
    payload["surveyed_at"] = row["survey_at"]
    return payload


def save_answers(db, brand_id, key, answers, model, prompt_tokens=0, output_tokens=0):
    db.execute("""INSERT INTO apply_answers(brand_id,persona_key,answers_json,model,
                  prompt_tokens,output_tokens,created_at)
                  VALUES(?,?,?,?,?,?,strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                  ON CONFLICT(brand_id,persona_key) DO UPDATE SET
                    answers_json=excluded.answers_json, model=excluded.model,
                    prompt_tokens=excluded.prompt_tokens, output_tokens=excluded.output_tokens,
                    created_at=excluded.created_at""",
               (brand_id, key, json.dumps(answers, ensure_ascii=False), model,
                int(prompt_tokens), int(output_tokens)))


def get_answers(db, brand_id, key):
    row = db.execute("SELECT answers_json, model, created_at FROM apply_answers"
                     " WHERE brand_id=? AND persona_key=?", (brand_id, key)).fetchone()
    if row is None:
        return None
    payload = json.loads(row["answers_json"])
    payload["model"] = row["model"]
    payload["created_at"] = row["created_at"]
    return payload


def clear_answers(db, brand_id):
    """Drop a cached answer set so a recycled brand is written fresh."""
    db.execute("DELETE FROM apply_answers WHERE brand_id=?", (brand_id,))


def recycle_brands(db, declined_days=30, pending_days=0, limit=None, dry_run=False):
    """Release old brand slots so another account can apply in a later round.

    Approved brands are never recycled. A declined application can be re-tried
    after ``declined_days`` days; a pending one only when ``pending_days`` is set
    (0 keeps pending brands untouched). The old answer set is dropped so the
    next application is written for the new account and the current questions.
    """
    now = datetime.now(timezone.utc)
    cutoff_declined = (now - timedelta(days=declined_days)).strftime(
        "%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z" if declined_days else None
    cutoff_pending = (now - timedelta(days=pending_days)).strftime(
        "%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z" if pending_days else None
    query = """SELECT b.id, b.name, b.applied_creator, b.applied_at, b.recycle_count,
                      a.state, a.submitted_at, a.cohort_week
               FROM brands b JOIN applications a
                 ON a.brand_id=b.id AND a.creator_id=b.applied_creator
               WHERE b.applied_creator IS NOT NULL AND b.approved_creator IS NULL
               ORDER BY b.applied_at, b.id"""
    rows = [dict(row) for row in db.execute(query).fetchall()]
    candidates = []
    for row in rows:
        state = row["state"]
        applied_at = row["applied_at"] or row["submitted_at"] or ""
        if state == "declined" and cutoff_declined and applied_at and applied_at < cutoff_declined:
            reason = "declined_cooldown"
        elif state == "submitted" and cutoff_pending and applied_at and applied_at < cutoff_pending:
            reason = "pending_cooldown"
        else:
            continue
        row["reason"] = reason
        candidates.append(row)
        if limit and len(candidates) >= int(limit):
            break
    recycled = []
    for row in candidates:
        if dry_run:
            recycled.append({"brand_id": row["id"], "name": row["name"],
                             "previous_creator": row["applied_creator"],
                             "reason": row["reason"], "dry_run": True})
            continue
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        db.execute("""UPDATE brands SET applied_creator=NULL, applied_at=NULL,
                      claim_creator=NULL, claim_at=NULL, recycle_count=recycle_count+1,
                      recycled_at=?, survey_state='none', survey_json='',
                      survey_questions=0, survey_by=NULL
                      WHERE id=? AND approved_creator IS NULL""", (now_iso, row["id"]))
        db.execute("DELETE FROM apply_answers WHERE brand_id=?", (row["id"],))
        db.execute("""INSERT INTO brand_recycles(brand_id,previous_creator,reason,cohort_week,recycled_at)
                      VALUES(?,?,?,?,?)""",
                   (row["id"], row["applied_creator"], row["reason"],
                    row["cohort_week"] or "", now_iso))
        recycled.append({"brand_id": row["id"], "name": row["name"],
                         "previous_creator": row["applied_creator"],
                         "reason": row["reason"], "dry_run": False})
    return {"candidates": len(candidates), "recycled": len(recycled), "brands": recycled}


def claim_brand(db, brand_id, creator, ttl_minutes=90):
    """Claim one brand for one account; an expired claim can be taken over."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=ttl_minutes)).strftime(
        "%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    cursor = db.execute(
        "UPDATE brands SET claim_creator=?, claim_at=? WHERE id=?"
        " AND applied_creator IS NULL AND (claim_creator IS NULL OR claim_at < ?)",
        (creator, now, brand_id, cutoff))
    return cursor.rowcount == 1


def release_brand(db, brand_id, creator):
    db.execute("UPDATE brands SET claim_creator=NULL, claim_at=NULL"
               " WHERE id=? AND claim_creator=?", (brand_id, creator))


def candidate_rows(db, creator, include_restricted=False, purpose="apply", limit=None,
                   survey_retry_days=30, claim_ttl_minutes=90):
    """Return brand rows the creator may survey or apply to, best first.

    A brand has one application slot across the whole account pool: once any
    account has submitted, ``applied_creator`` is set and every other account
    skips it. An active claim hides a brand while one worker is submitting.
    """
    policies = ["allowed"] + (["restricted"] if include_restricted else [])
    row = db.execute("SELECT * FROM creators WHERE id=?", (creator,)).fetchone()
    if row is None:
        raise ValueError("Register the creator first with sync-creators.")
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=claim_ttl_minutes)).strftime(
        "%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    sql = """SELECT b.* FROM brands b
             WHERE b.policy_status IN ({})
               AND b.approved_creator IS NULL
               AND b.applied_creator IS NULL
               AND (b.claim_creator IS NULL OR b.claim_at < ?)
               AND b.survey_state NOT IN ('dead','invalid','closed','mismatch')
               AND NOT EXISTS (SELECT 1 FROM applications a
                               WHERE a.brand_id=b.id AND a.creator_id=?)
               AND NOT (b.survey_state='unavailable' AND b.survey_at >=
                        strftime('%Y-%m-%dT%H:%M:%fZ','now','-{} days'))""".format(
        ",".join("?" for _ in policies), int(survey_retry_days))
    params = [*policies, cutoff, creator]
    if purpose in {"apply", "refresh"}:
        sql += " AND b.survey_state='surveyed'"
    sql += " ORDER BY b.id"
    rows = [dict(item) for item in db.execute(sql, params).fetchall()]
    tokens = {token.strip().lower() for token in
              (row["content_categories"] + "," + row["product_types"]).replace("|", ",").split(",")}
    wanted = set()
    for token in tokens:
        wanted |= CONTENT_MAP.get(token, set())
        wanted.add(token.upper())
    week = datetime.now(timezone.utc).strftime("%Y-%W")
    for item in rows:
        categories = {item["product_category"], item["category_filter"]} - {""}
        score = 0
        if categories & wanted:
            score += 3
        if item["survey_state"] == "surveyed":
            score += 1 if purpose == "apply" else -2
        item["_score"] = score
        item["_order"] = hashlib.sha1(
            f"{creator}|{item['id']}|{week}".encode("utf-8")).hexdigest()
    rows.sort(key=lambda item: (-item["_score"], item["_order"]))
    if limit:
        rows = rows[:int(limit)]
    for item in rows:
        item.pop("_order", None)
        item.pop("survey_json", None)
    return rows


def mark_brand_approved(db, brand_id, creator):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    db.execute("UPDATE brands SET approved_creator=coalesce(approved_creator,?),"
               " approved_at=coalesce(approved_at,?) WHERE id=?", (creator, now, brand_id))


def mark_brand_closed(db, brand_id, reason):
    """A brand that left Collabs must not be selected for another application."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    db.execute("""UPDATE brands SET survey_state='closed', survey_reason=?,
                  survey_at=coalesce(survey_at,?) WHERE id=?""", (reason, now, brand_id))


def set_policy(db, brand_id, status, reason):
    db.execute("""UPDATE brands SET policy_status=?, policy_reason=?,
                  policy_checked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?""",
               (status, str(reason)[:500], brand_id))


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _after(seconds):
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).strftime(
        "%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def save_partnership(db, creator_id, brand_id, node, profile=None):
    """Upsert one partnership and its affiliate link/terms."""
    partnership = profile or node or {}
    offer = partnership.get("affiliateOffer") or {}
    brand = partnership.get("partnershipBrand") or {}
    payment = brand.get("currency") or {}
    link = str(offer.get("affiliateLink") or "").strip()
    if link and not link.lower().startswith(("http://", "https://")):
        link = "https://" + link.lstrip("/")
    code = str(offer.get("affiliateCode") or "").strip()
    values = {
        "id": str(partnership.get("id") or node.get("id") or ""),
        "creator_id": creator_id,
        "brand_id": brand_id,
        "status": str(partnership.get("status") or node.get("status") or ""),
        "partnership_state": str(partnership.get("partnershipState")
                                 or node.get("partnershipState") or ""),
        "applied_on": str(partnership.get("appliedOn") or node.get("appliedOn") or ""),
        "affiliate_code": code,
        "affiliate_link": link,
        "commission_rules": json.dumps(offer.get("commissionRules") or [], ensure_ascii=False),
        "discount_rules": json.dumps(offer.get("discountRules") or [], ensure_ascii=False),
        "currency": str(payment.get("isoCode") or ""),
        "holding_period": brand.get("holdingPeriod"),
        "raw_json": json.dumps(partnership or node, ensure_ascii=False)[:20000],
    }
    if not values["id"]:
        return None
    db.execute("""INSERT INTO partnerships
                  (id,creator_id,brand_id,status,partnership_state,applied_on,
                   affiliate_code,affiliate_link,commission_rules,discount_rules,
                   currency,holding_period,raw_json,synced_at)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                  ON CONFLICT(id) DO UPDATE SET
                    brand_id=coalesce(excluded.brand_id, partnerships.brand_id),
                    status=excluded.status, partnership_state=excluded.partnership_state,
                    applied_on=coalesce(excluded.applied_on, partnerships.applied_on),
                    affiliate_code=CASE WHEN excluded.affiliate_code<>'' THEN excluded.affiliate_code
                                        ELSE partnerships.affiliate_code END,
                    affiliate_link=CASE WHEN excluded.affiliate_link<>'' THEN excluded.affiliate_link
                                        ELSE partnerships.affiliate_link END,
                    commission_rules=CASE WHEN excluded.commission_rules<>'[]'
                                          THEN excluded.commission_rules ELSE partnerships.commission_rules END,
                    discount_rules=CASE WHEN excluded.discount_rules<>'[]'
                                        THEN excluded.discount_rules ELSE partnerships.discount_rules END,
                    currency=coalesce(nullif(excluded.currency,''), partnerships.currency),
                    holding_period=coalesce(excluded.holding_period, partnerships.holding_period),
                    raw_json=excluded.raw_json,
                    synced_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')""",
               (values["id"], values["creator_id"], values["brand_id"], values["status"],
                values["partnership_state"], values["applied_on"], values["affiliate_code"],
                values["affiliate_link"], values["commission_rules"], values["discount_rules"],
                values["currency"], values["holding_period"], values["raw_json"]))
    return values


def links(db, creator=None):
    """Affiliate links ready for the Ads module."""
    query = """SELECT p.id AS partnership_id, p.creator_id, c.identity_id, c.handle,
                      b.id AS brand_id, b.name AS brand_name, b.product_category,
                      p.status, p.affiliate_code, p.affiliate_link, p.commission_rules,
                      p.currency, p.synced_at
               FROM partnerships p JOIN creators c ON c.id=p.creator_id
               JOIN brands b ON b.id=p.brand_id
               WHERE p.affiliate_link<>''"""
    params = ()
    if creator:
        query += " AND p.creator_id=?"
        params = (creator,)
    query += " ORDER BY b.name"
    return [dict(row) for row in db.execute(query, params).fetchall()]


def keepalive_state(db, identity_id):
    row = db.execute("SELECT * FROM session_keepalive WHERE identity_id=?",
                     (identity_id,)).fetchone()
    return dict(row) if row else None


def keepalive_due(db, interval_seconds, identity_ids=None):
    """Accounts whose session should be pinged now (or that were never pinged)."""
    now = _now()
    query = """SELECT c.identity_id, c.handle, c.profile_id, k.last_ok_at, k.last_checked_at,
                      k.next_due_at, k.last_error, k.refreshes
               FROM creators c LEFT JOIN session_keepalive k ON k.identity_id=c.identity_id
               WHERE c.identity_id IS NOT NULL AND c.handle<>''"""
    params = []
    if identity_ids:
        query += " AND c.identity_id IN (" + ",".join("?" for _ in identity_ids) + ")"
        params.extend(identity_ids)
    query += " ORDER BY c.identity_id"
    due = []
    for row in db.execute(query, params).fetchall():
        item = dict(row)
        if not item["next_due_at"] or item["next_due_at"] <= now:
            due.append(item)
    return due


def save_keepalive(db, identity_id, ok, error="", interval_seconds=21600, refreshed=False,
                   advance_due=True):
    """Record one session observation.

    An audit is an observation, not maintenance: with advance_due=False it
    records the result while leaving next_due_at alone, so the operator's
    follow-up refresh still finds the very identities the audit just flagged.
    """
    now = _now()
    next_due = _after(interval_seconds) if advance_due else None
    db.execute("""INSERT INTO session_keepalive
                  (identity_id,last_ok_at,last_checked_at,next_due_at,last_error,refreshes)
                  VALUES(?,?,?,?,?,?)
                  ON CONFLICT(identity_id) DO UPDATE SET
                    last_ok_at=CASE WHEN ? THEN excluded.last_ok_at ELSE session_keepalive.last_ok_at END,
                    last_checked_at=excluded.last_checked_at,
                    next_due_at=CASE WHEN ? THEN excluded.next_due_at
                                     ELSE session_keepalive.next_due_at END,
                    last_error=excluded.last_error,
                    refreshes=session_keepalive.refreshes + ?""",
               (identity_id, now if ok else None, now, next_due, str(error)[:200], int(refreshed),
                int(ok), int(advance_due), int(refreshed)))
    return {"identity_id": identity_id, "ok": bool(ok), "next_due_at": next_due,
            "error": str(error)[:200], "refreshed": bool(refreshed),
            "advance_due": bool(advance_due)}


def application_list(db, creator=None, states=None):
    query = """SELECT a.creator_id, c.identity_id, c.handle, a.brand_id, b.name AS brand_name,
                      b.product_category, a.state, a.link, a.submitted_at, a.updated_at,
                      a.provider_status, a.partnership_id
               FROM applications a JOIN creators c ON c.id=a.creator_id
               JOIN brands b ON b.id=a.brand_id"""
    clauses, params = [], []
    if creator:
        clauses.append("a.creator_id=?")
        params.append(creator)
    if states:
        clauses.append("a.state IN (" + ",".join("?" for _ in states) + ")")
        params.extend(states)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY a.updated_at DESC, b.name LIMIT 5000"
    return [dict(row) for row in db.execute(query, params).fetchall()]


def dashboard(db):
    def scalar(sql, *params):
        return db.execute(sql, params).fetchone()[0]

    policy_counts = {row[0]: row[1] for row in db.execute(
        "SELECT policy_status, count(*) FROM brands GROUP BY policy_status")}
    survey_counts = {row[0]: row[1] for row in db.execute(
        "SELECT survey_state, count(*) FROM brands GROUP BY survey_state")}
    state_counts = {row[0]: row[1] for row in db.execute(
        "SELECT state, count(*) FROM applications GROUP BY state")}
    accounts = []
    for row in creators(db, only_ready=True):
        entry = dict(row)
        quota_row = quota(db, row["identity_id"])
        entry["quota"] = quota_row
        entry["submitted_brands"] = [dict(item) for item in db.execute("""
            SELECT b.id, b.name, b.product_category, a.state, a.link, a.submitted_at
            FROM applications a JOIN brands b ON b.id=a.brand_id
            WHERE a.creator_id=? AND a.state IN ('submitted','approved','declined')
            ORDER BY a.submitted_at DESC, b.name""", (row["id"],))]
        entry["approved_brands"] = [dict(item) for item in db.execute("""
            SELECT b.id, b.name, b.product_category, a.link, a.updated_at
            FROM applications a JOIN brands b ON b.id=a.brand_id
            WHERE a.creator_id=? AND a.state='approved'
            ORDER BY a.updated_at DESC, b.name""", (row["id"],))]
        accounts.append(entry)
    catalog_rows = [dict(row) for row in db.execute("""
        SELECT id, name, product_category, policy_status, survey_state,
               (approved_creator IS NOT NULL) AS approved,
               (applied_creator IS NOT NULL) AS applied,
               recycle_count, claim_creator
        FROM brands ORDER BY name""")]
    cohorts = [dict(row) for row in db.execute("""
        SELECT a.cohort_week, count(*) AS sent, count(DISTINCT a.brand_id) AS brands,
               sum(a.state='approved') AS approved, sum(a.state='declined') AS declined
        FROM applications a WHERE a.cohort_week<>''
        GROUP BY a.cohort_week ORDER BY a.cohort_week DESC""")]
    applied_brands = [dict(row) for row in db.execute("""
        SELECT b.id, b.name, b.product_category, b.policy_status,
               count(a.creator_id) AS accounts, sum(a.state='approved') AS approved_accounts,
               max(a.updated_at) AS updated_at, b.applied_at,
               coalesce(max(CASE WHEN a.state='approved' THEN a.link END),
                        (SELECT max(p.affiliate_link) FROM partnerships p WHERE p.brand_id=b.id),
                        '') AS link
        FROM brands b JOIN applications a ON a.brand_id=b.id
        GROUP BY b.id ORDER BY approved_accounts DESC, updated_at DESC, b.name""")]
    surveyed_brands = [dict(row) for row in db.execute("""
        SELECT id, name, product_category, policy_status, survey_questions, survey_at
        FROM brands WHERE survey_state='surveyed' ORDER BY survey_at DESC, name LIMIT 1000""")]
    categories = [dict(row) for row in db.execute("""
        SELECT product_category AS category, policy_status, count(*) AS brands
        FROM brands WHERE product_category<>'' GROUP BY product_category, policy_status
        ORDER BY brands DESC""")]
    return {
        "generated_at": datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M:%S%z"),
        "currency": "VND",
        "summary": {
            "brands": scalar("SELECT count(*) FROM brands"),
            "eligible": policy_counts.get("allowed", 0),
            "allowed": policy_counts.get("allowed", 0),
            "restricted": policy_counts.get("restricted", 0),
            "prohibited": policy_counts.get("prohibited", 0),
            "unknown": policy_counts.get("unknown", 0),
            "surveyed": survey_counts.get("surveyed", 0),
            "closed": survey_counts.get("closed", 0),
            "invalid": survey_counts.get("invalid", 0),
            "mismatch": survey_counts.get("mismatch", 0),
            "unavailable": survey_counts.get("unavailable", 0),
            "creators": len(accounts),
            "applications": sum(state_counts.values()),
            "sent": sum(state_counts.get(state, 0) for state in ("submitted", "approved", "declined")),
            "submitted": state_counts.get("submitted", 0),
            "approved": state_counts.get("approved", 0),
            "declined": state_counts.get("declined", 0),
            "with_link": scalar("SELECT count(*) FROM applications WHERE state='approved' AND link<>''"),
            "partnerships": scalar("SELECT count(*) FROM partnerships"),
            "partnership_links": scalar("SELECT count(*) FROM partnerships WHERE affiliate_link<>''"),
            "applied_brands": scalar("SELECT count(*) FROM brands WHERE applied_creator IS NOT NULL"),
            "recycled_brands": scalar("SELECT count(*) FROM brands WHERE recycle_count>0"),
            "recycles": scalar("SELECT count(*) FROM brand_recycles"),
            "approved_brands": scalar("SELECT count(*) FROM brands WHERE approved_creator IS NOT NULL"),
            "quota_remaining": sum((item["quota"] or {}).get("remaining") or 0 for item in accounts),
        },
        "categories": categories,
        "cohorts": cohorts,
        "accounts": accounts,
        "applied_brands": applied_brands,
        "surveyed_brands": surveyed_brands,
        "catalog": catalog_rows,
        "attempts": [dict(row) for row in db.execute("""
            SELECT a.*, coalesce(b.name, a.brand_id) AS brand_name
            FROM apply_attempts a LEFT JOIN brands b ON b.id=a.brand_id
            ORDER BY a.id DESC LIMIT 100""")],
    }
