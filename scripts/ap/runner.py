"""Deterministic steps for the brand application pipeline.

One account is one session. Each step is idempotent enough to rerun: the next
run reads the live application state before sending anything, so a lost response
turns into a reconcile, not a duplicate submission.
"""

from __future__ import annotations

import difflib
import json
import random
import re
import time
import unicodedata

from vela import applystore, policy as policy_module, store

from . import api, config, draft, outcome, session
from .state import ApError, Blocked

STATE_MAP = {
    "PENDING": "submitted",
    "APPROVED": "approved",
    "JOINED": "approved",
    "REJECTED": "declined",
    "SKIPPED": "declined",
}
POLICY_APPLY = ("allowed", "restricted")


def _pause(low=0.6, high=1.2):
    time.sleep(random.uniform(low, high))


def client_for(identity_row, force=False):
    return session.client_for(identity_row["id"], identity_row["profile_id"], force=force,
                              alias=identity_row.get("alias", ""))


def _brand_id_for_partnership(db, node):
    brand = node.get("partnershipBrand") or {}
    store_data = brand.get("shopifyStore") or {}
    shopify_store_id = str(store_data.get("shopifyStoreId") or "").strip()
    if shopify_store_id:
        rows = db.execute("SELECT id FROM brands WHERE shopify_store_id=?",
                          (shopify_store_id,)).fetchall()
        if len(rows) == 1:
            return rows[0]["id"]
    name = str(brand.get("name") or "").strip()
    if name:
        rows = db.execute("SELECT id FROM brands WHERE name=?", (name,)).fetchall()
        if len(rows) == 1:
            return rows[0]["id"]
    return None


def _record_if_missing(db, creator_id, brand_id, state, partnership_id=None,
                       provider_status="", evidence_ref="", origin="collabs"):
    current = db.execute("SELECT state FROM applications WHERE creator_id=? AND brand_id=?",
                         (creator_id, brand_id)).fetchone()
    if current is None:
        store.application(db, creator_id, brand_id, state, "", origin=origin,
                          partnership_id=partnership_id, provider_status=provider_status,
                          evidence_ref=evidence_ref)
        return True
    if partnership_id and not db.execute(
            "SELECT partnership_id FROM applications WHERE creator_id=? AND brand_id=?",
            (creator_id, brand_id)).fetchone()[0]:
        db.execute("UPDATE applications SET partnership_id=? WHERE creator_id=? AND brand_id=?",
                   (partnership_id, creator_id, brand_id))
    return False


def sync_account(db, client, identity_row, creator, commit=True, log=None):
    """Read quota and partnership states; fetch links for approved partnerships."""
    identity_id = identity_row["id"]
    user = client.user_data()
    matched, detail = session.verify_identity(user, creator)
    if matched != outcome.ALIVE:
        # Attribute nothing until the provider's subject matches the identity we
        # are about to write for: quota and partnerships are per account.
        raise ApError(outcome.reason(matched), detail)
    if user.get("creator_id") and not str(creator.get("collabs_creator_id") or "").strip():
        applystore.set_collabs_creator_id(db, identity_id, user["creator_id"])
    applystore.set_quota(db, identity_id, user["limit"], user["submitted"],
                         "API submittedApplications")
    nodes = client.partnerships()
    counts = {"partnerships": len(nodes), "matched": 0, "unmatched": 0,
              "approved": 0, "declined": 0, "links": 0, "inactive": 0}
    for node in nodes:
        status = str(node.get("status") or "").upper()
        state = STATE_MAP.get(status)
        partnership_id = node.get("id")
        brand_id = _brand_id_for_partnership(db, node)
        if brand_id is None:
            counts["unmatched"] += 1
            continue
        counts["matched"] += 1
        if str(node.get("partnershipState") or "").upper() == "INACTIVE":
            applystore.mark_brand_closed(db, brand_id, "left_collabs")
            counts["inactive"] += 1
        applystore.save_partnership(db, creator["id"], brand_id, node)
        current = db.execute("SELECT state, link FROM applications WHERE creator_id=? AND brand_id=?",
                             (creator["id"], brand_id)).fetchone()
        if state is None:
            continue
        if current is None:
            _record_if_missing(db, creator["id"], brand_id, state,
                               partnership_id, status, origin="collabs")
            current = db.execute("SELECT state, link FROM applications"
                                 " WHERE creator_id=? AND brand_id=?",
                                 (creator["id"], brand_id)).fetchone()
        if state == "submitted" and current["state"] not in {"submitted", "approved"}:
            store.application(db, creator["id"], brand_id, "submitted", "",
                              origin="collabs", partnership_id=partnership_id,
                              provider_status=status)
        if state == "approved":
            profile = client.partnership(partnership_id)
            applystore.save_partnership(db, creator["id"], brand_id, node, profile=profile)
            offer = profile.get("affiliateOffer") or {}
            link = str(offer.get("affiliateLink") or "").strip()
            if link:
                counts["links"] += 1
            if current["state"] != "approved":
                store.application(db, creator["id"], brand_id, "approved", link,
                                  origin="collabs", partnership_id=partnership_id,
                                  provider_status=status)
            elif link and link != current["link"]:
                db.execute("UPDATE applications SET link=?, updated_at=strftime("
                           "'%Y-%m-%dT%H:%M:%fZ','now') WHERE creator_id=? AND brand_id=?",
                           (link, creator["id"], brand_id))
            applystore.mark_brand_approved(db, brand_id, creator["id"])
            counts["approved"] += 1
        elif state == "declined" and current["state"] in {"submitted", "draft", "declined"}:
            if current["state"] != "declined":
                store.application(db, creator["id"], brand_id, "declined", "",
                                  origin="collabs", partnership_id=partnership_id,
                                  provider_status=status)
            counts["declined"] += 1
        applystore.record_attempt(db, identity_id, brand_id, "sync", "ok", status,
                                  f"partnership={partnership_id}")
        if log:
            log("sync", "ok", brand_id, status)
        _pause(0.2, 0.5)
    return {"quota": applystore.quota(db, identity_id), "user": user, **counts}


def _disabled_application(errors):
    text = api.user_error_text(errors)
    if "COMMUNITY_SIGN_UP_DISABLED" in text or "currently disabled" in text.lower():
        return "community_sign_up_disabled"
    return ""


def _tokens(value):
    return {token for token in re.findall(r"[a-z0-9]+", str(value or "").lower())
            if len(token) > 1}


def _compact(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def _names_related(catalog_name, api_name):
    first, second = _compact(catalog_name), _compact(api_name)
    if not first or not second:
        return True
    if first in second or second in first:
        return True
    return difflib.SequenceMatcher(None, first, second).ratio() >= 0.82


def survey_brand(db, client, identity_row, creator, brand, commit=True):
    """Read the brand survey and cache it; classify closed, dead or mismatched brands."""
    identity_id = identity_row["id"]
    gid = str(brand["agency_gid"] or "")
    if not gid:
        payload = {"state": "invalid", "reason": "missing_gid", "by": creator["id"],
                   "brand": None, "survey": None}
        if commit:
            applystore.save_survey(db, brand["id"], payload)
        applystore.record_attempt(db, identity_id, brand["id"], "survey", "invalid",
                                  "missing_gid", "")
        return {"state": "invalid", "questions": 0}
    started = time.monotonic()
    app = client.application(gid)
    elapsed = int((time.monotonic() - started) * 1000)
    if app is None:
        payload = {"state": "closed", "reason": "unauthorized", "by": creator["id"],
                   "brand": None, "survey": None}
        if commit:
            applystore.save_survey(db, brand["id"], payload)
        applystore.record_attempt(db, identity_id, brand["id"], "survey", "closed",
                                  "unauthorized", "", elapsed)
        return {"state": "closed", "questions": 0}
    node = app["brand"] or {}
    survey = app["survey"] or {}
    status, reason, matched = policy_module.classify(
        brand.get("categories_all") or "", node.get("name") or "", node.get("description") or "")
    if status == policy_module.PROHIBITED:
        applystore.set_policy(db, brand["id"], status, reason)
        payload = {"state": "closed", "reason": "policy_description", "by": creator["id"],
                   "brand": node, "survey": survey, "policy_rules": matched}
        if commit:
            applystore.save_survey(db, brand["id"], payload)
        applystore.record_attempt(db, identity_id, brand["id"], "survey", "closed",
                                  "policy_description", reason, elapsed)
        return {"state": "closed", "questions": 0, "reason": "policy_description"}
    if status != brand.get("policy_status"):
        applystore.set_policy(db, brand["id"], status, reason)
    payload = {
        "state": "surveyed",
        "reason": "",
        "by": creator["id"],
        "brand": node,
        "survey": survey,
        "social_accounts": app.get("social_accounts") or [],
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    api_store_id = str(((node.get("shopifyStore") or {}).get("shopifyStoreId")) or "")
    catalog_store_id = str(brand.get("shopify_store_id") or "")
    name_ok = _names_related(brand.get("name") or "", node.get("name") or "")
    store_differs = bool(api_store_id and catalog_store_id and api_store_id != catalog_store_id)
    reason = ""
    # Workbook store IDs are sometimes rounded placeholders, so only the
    # combination of an unrelated name and a different store ID is terminal.
    if not name_ok and store_differs:
        reason = "store_id_and_name_mismatch"
    elif app.get("survey") is None:
        reason = "no_survey"
    if reason:
        payload["state"] = "mismatch" if "mismatch" in reason else "closed"
        payload["reason"] = reason
        if commit:
            applystore.save_survey(db, brand["id"], payload)
        applystore.record_attempt(db, identity_id, brand["id"], "survey", payload["state"],
                                  reason, f"api_name={node.get('name','')[:60]}", elapsed)
        return {"state": payload["state"], "questions": 0, "reason": reason}
    already = bool(node.get("applicationSent") or survey.get("submitted"))
    if commit:
        applystore.save_survey(db, brand["id"], payload)
        if already:
            _record_if_missing(db, creator["id"], brand["id"], "submitted",
                               provider_status="APPLIED", origin=config.COLLABS_ORIGIN)
    applystore.record_attempt(db, identity_id, brand["id"], "survey", "ok",
                              "already" if already else "surveyed",
                              f"questions={len(survey.get('questions') or [])}", elapsed)
    return {"state": "already_applied" if already else "surveyed",
            "questions": len(survey.get("questions") or []),
            "available_profile_questions": survey.get("availableProfileQuestions") or []}


def ensure_answers(db, client, identity_row, creator, brand, survey, provider="deepseek",
                   force=False, log=None):
    """Return a cached or freshly drafted answer bundle, valid for this survey."""
    cached = applystore.get_answers(db, brand["id"], creator["persona_key"] or "general")
    current_ids = {str(item.get("id")) for item in
                   (survey.get("survey") or {}).get("questions") or []}
    if cached and not force:
        cached_ids = {str(item) for item in (cached.get("answers") or {})}
        if cached.get("needs_human"):
            # A newer rule set or profile facts may now cover these questions.
            cached = None
        elif current_ids <= cached_ids or not current_ids:
            return cached
    started = time.monotonic()
    bundle = draft.draft_answers(creator, brand, survey, provider=provider)
    applystore.save_answers(db, brand["id"], creator["persona_key"] or "general", bundle,
                            bundle.get("model") or provider,
                            bundle.get("usage", {}).get("prompt_tokens", 0),
                            bundle.get("usage", {}).get("completion_tokens", 0))
    applystore.record_attempt(db, identity_row["id"], brand["id"], "draft", "ok",
                              "needs_human" if bundle.get("needs_human") else "drafted",
                              f"answers={len(bundle.get('answers') or {})}",
                              int((time.monotonic() - started) * 1000))
    if log:
        log("draft", "ok", brand["id"], f"needs_human={len(bundle.get('needs_human') or [])}")
    return bundle


def apply_brand(db, client, identity_row, creator, brand, commit=False,
                provider="deepseek", force_answers=False, log=None, allow_restricted=False):
    """Survey, draft if needed, then submit one application. commit=False is a plan."""
    identity_id = identity_row["id"]
    brand_id = brand["id"]
    if brand["approved_creator"]:
        return {"state": "skip_approved", "brand": brand["name"],
                "reason": "Another account already has an approved partnership."}
    if brand.get("applied_creator") and brand["applied_creator"] != creator["id"]:
        return {"state": "skip_applied_other", "brand": brand["name"],
                "reason": "Another account already submitted this brand."}
    if brand.get("survey_state") in applystore.TERMINAL_SURVEY_STATES:
        return {"state": "skip_terminal", "brand": brand["name"],
                "reason": f"Survey marked {brand['survey_state']}; reset it before applying."}
    if brand["policy_status"] != "allowed" and not allow_restricted:
        raise Blocked("policy", "This brand is outside the allowed policy pool.", "apply", brand_id)
    current = db.execute("SELECT state FROM applications WHERE creator_id=? AND brand_id=?",
                         (creator["id"], brand_id)).fetchone()
    if current is not None:
        return {"state": "skip_applied", "brand": brand["name"], "existing": current["state"]}
    quota = applystore.quota(db, identity_id)
    if quota["remaining"] is not None and quota["remaining"] <= 0:
        raise Blocked("quota", "The weekly application limit is spent.", "apply", brand_id)
    gid = str(brand["agency_gid"] or "")
    if not gid:
        if commit:
            applystore.save_survey(db, brand_id, {"state": "invalid", "reason": "missing_gid",
                                                  "by": creator["id"], "brand": None,
                                                  "survey": None})
        return {"state": "invalid", "brand": brand["name"], "reason": "missing_gid"}
    claimed = False
    if commit:
        claimed = applystore.claim_brand(db, brand_id, creator["id"])
        if not claimed:
            return {"state": "skip_claimed", "brand": brand["name"],
                    "reason": "Another worker is submitting this brand."}
    started = time.monotonic()
    submitted = False
    try:
        app = client.application(gid)
        if app is None:
            applystore.save_survey(db, brand_id, {"state": "closed", "reason": "unauthorized",
                                                  "by": creator["id"], "brand": None,
                                                  "survey": None})
            applystore.record_attempt(db, identity_id, brand_id, "apply", "closed",
                                      "unauthorized", "", int((time.monotonic() - started) * 1000))
            return {"state": "closed", "brand": brand["name"]}
        node = app["brand"] or {}
        desc_status, desc_reason, _ = policy_module.classify(
            brand.get("categories_all") or "", node.get("name") or "",
            node.get("description") or "")
        if desc_status == policy_module.PROHIBITED:
            applystore.set_policy(db, brand_id, desc_status, desc_reason)
            return {"state": "skip_policy", "brand": brand["name"], "reason": desc_reason}
        if desc_status == policy_module.RESTRICTED:
            applystore.set_policy(db, brand_id, desc_status, desc_reason)
            if not allow_restricted:
                return {"state": "skip_policy", "brand": brand["name"], "reason": desc_reason}
        survey = {"brand": node, "survey": app["survey"] or {}, "state": "surveyed",
                  "by": creator["id"]}
        api_store_id = str(((node.get("shopifyStore") or {}).get("shopifyStoreId")) or "")
        catalog_store_id = str(brand.get("shopify_store_id") or "")
        name_ok = _names_related(brand.get("name") or "", node.get("name") or "")
        store_differs = bool(api_store_id and catalog_store_id and api_store_id != catalog_store_id)
        if not name_ok and store_differs:
            reason = "store_id_and_name_mismatch"
            applystore.save_survey(db, brand_id, {**survey, "state": "mismatch",
                                                  "reason": reason})
            applystore.record_attempt(db, identity_id, brand_id, "apply", "mismatch",
                                      reason, f"api_name={node.get('name','')[:60]}")
            return {"state": "mismatch", "brand": brand["name"], "reason": reason}
        if app.get("survey") is None:
            applystore.save_survey(db, brand_id, {**survey, "state": "closed",
                                                  "reason": "no_survey"})
            applystore.record_attempt(db, identity_id, brand_id, "apply", "closed",
                                      "no_survey", "")
            return {"state": "closed", "brand": brand["name"], "reason": "no_survey"}
        if node.get("applicationSent") or (app["survey"] or {}).get("submitted"):
            if commit:
                applystore.save_survey(db, brand_id, survey)
                _record_if_missing(db, creator["id"], brand_id, "submitted",
                                   provider_status="APPLIED", origin=config.COLLABS_ORIGIN)
            return {"state": "already_applied", "brand": brand["name"]}
        if commit:
            applystore.save_survey(db, brand_id, survey)
        bundle = ensure_answers(db, client, identity_row, creator, brand, survey,
                                provider=provider, force=force_answers, log=log)
        answers = bundle.get("answers") or {}
        question_answers = draft.to_question_answers(answers, survey)
        profile = draft.creator_profile_payload(creator, survey)
        plan = {
            "state": "plan",
            "brand": {"id": brand_id, "name": brand["name"],
                      "category": brand["product_category"], "agency_gid": gid},
            "questions": len((survey.get("survey") or {}).get("questions") or []),
            "submitted_answers": len(question_answers),
            "needs_human": bundle.get("needs_human") or [],
            "profile": profile,
            "answers": answers,
            "quota": quota,
        }
        missing = [field for field in ("firstName", "lastName") if not profile.get(field)]
        if missing:
            raise ApError("needs_human", "Creator name is missing for the About You step.",
                          "apply", brand_id)
        if not commit:
            return plan
        if bundle.get("needs_human"):
            raise Blocked("needs_human", "Some answers still need a human decision.",
                          "apply", brand_id)

        # Survey first (the UI saves answers before the About You step).
        if question_answers:
            result = client.submit_survey(gid, question_answers, origin=config.COLLABS_ORIGIN)
            if result["user_errors"]:
                disabled = _disabled_application(result["user_errors"])
                if disabled:
                    applystore.save_survey(db, brand_id, {**survey, "state": "closed",
                                                          "reason": disabled})
                    applystore.record_attempt(db, identity_id, brand_id, "apply", "closed",
                                              disabled, "")
                    return {"state": "closed", "brand": brand["name"], "reason": disabled}
                raise api.GraphQLFailure(api.user_error_text(result["user_errors"]),
                                         result["user_errors"])
            _pause()
        result = client.submit_application(gid, profile)
        if result["user_errors"]:
            disabled = _disabled_application(result["user_errors"])
            if disabled:
                applystore.save_survey(db, brand_id, {**survey, "state": "closed",
                                                      "reason": disabled})
                applystore.record_attempt(db, identity_id, brand_id, "apply", "closed",
                                          disabled, "")
                return {"state": "closed", "brand": brand["name"], "reason": disabled}
            raise api.GraphQLFailure(api.user_error_text(result["user_errors"]),
                                     result["user_errors"])
        partnership_id = result.get("partnership_id")
        if not partnership_id and result.get("submitted") is None:
            raise Blocked("graphql", "The submit response was empty; reconcile before retrying.",
                          "apply", brand_id)
        store.application(db, creator["id"], brand_id, "submitted", "",
                          origin=config.COLLABS_ORIGIN, partnership_id=partnership_id,
                          provider_status="PENDING")
        submitted = True
        applystore.record_attempt(db, identity_id, brand_id, "apply", "ok", "submitted",
                                  f"partnership={partnership_id}",
                                  int((time.monotonic() - started) * 1000))
        evidence = {
            "identity_id": identity_id, "brand_id": brand_id, "brand": brand["name"],
            "agency_gid": gid, "partnership_id": partnership_id,
            "submitted_answers": question_answers, "profile": profile,
            "answers": answers, "survey_questions": (survey.get("survey") or {}).get("questions"),
            "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }
        from .state import save_evidence
        path = save_evidence(identity_id, f"apply-{brand_id}", evidence)
        return {"state": "submitted", "brand": brand["name"], "partnership_id": partnership_id,
                "submitted_total": result.get("submitted"), "evidence": str(path),
                "quota_remaining": None if quota["remaining"] is None else quota["remaining"] - 1}
    finally:
        if claimed and not submitted:
            applystore.release_brand(db, brand_id, creator["id"])
