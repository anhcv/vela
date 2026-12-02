"""One-time Collabs profile enrichment through the creator API.

The web UI only shows the full dashboard after the first application, so the
profile cannot be edited in the browser before that. The app's own
``CreatorProfileMutation`` accepts the same fields without a browser: display
name, about, visibility, contact email, birthday, gender and location. This
module fills the fields onboarding leaves empty; it never overwrites a value a
person already set, and records one durable checkpoint per identity so the step
runs once.
"""

from __future__ import annotations

import re
import unicodedata

from vela import applystore

from . import api
from .state import ApError, save_evidence


class ProfileError(ApError):
    def __init__(self, message, reason="profile_failed"):
        super().__init__(reason, message, "profile")


COUNTRY_CODES = {
    "united states": "US", "united states of america": "US", "usa": "US", "us": "US",
    "canada": "CA", "united kingdom": "GB", "great britain": "GB", "uk": "GB",
    "australia": "AU", "new zealand": "NZ", "germany": "DE", "france": "FR",
    "spain": "ES", "italy": "IT", "netherlands": "NL", "belgium": "BE",
    "sweden": "SE", "norway": "NO", "denmark": "DK", "finland": "FI",
    "ireland": "IE", "portugal": "PT", "poland": "PL", "switzerland": "CH",
    "austria": "AT", "japan": "JP", "south korea": "KR", "singapore": "SG",
    "philippines": "PH", "india": "IN", "indonesia": "ID", "malaysia": "MY",
    "thailand": "TH", "vietnam": "VN", "mexico": "MX", "brazil": "BR",
    "argentina": "AR", "chile": "CL", "colombia": "CO", "south africa": "ZA",
    "united arab emirates": "AE", "saudi arabia": "SA", "israel": "IL",
    "turkey": "TR", "china": "CN", "hong kong": "HK", "taiwan": "TW",
}

ABOUT_BY_NICHE = {
    "beauty": "Sharing skincare routines, makeup favorites and everyday beauty finds, "
              "with honest reviews of products I actually use.",
    "fashion": "Sharing everyday outfits, styling ideas and accessory finds, with honest "
               "reviews of pieces I actually wear.",
    "food": "Sharing easy recipes, kitchen favorites and everyday food ideas, the meals "
            "and products I reach for at home.",
    "technology": "Sharing everyday tech, gadget tips and honest reviews of the "
                  "electronics I actually use.",
    "home": "Sharing home decor ideas, cozy corners and practical finds that make a "
            "space feel like home.",
}
ABOUT_FALLBACK = ("Sharing everyday lifestyle finds and honest reviews of products I "
                  "actually use.")


def _key(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def country_code(value):
    text = _key(value)
    if not text:
        return ""
    if text in COUNTRY_CODES:
        return COUNTRY_CODES[text]
    upper = str(value or "").strip().upper()
    return upper if re.fullmatch(r"[A-Z]{2}", upper) else ""


def about_for(creator):
    """A short, niche-specific bio; never mentions audience numbers."""
    categories = re.split(r"[|,]", str(creator.get("content_categories") or ""))
    for category in categories:
        text = _key(category)
        if not text:
            continue
        for key, template in ABOUT_BY_NICHE.items():
            if key in text:
                return template
    return ABOUT_FALLBACK


def desired_profile(creator):
    """The fields the profile should expose to brands, derived from verified data."""
    desired = {
        "about": about_for(creator),
        "profileVisibility": True,
        "gender": "PREFER_NOT_TO_SAY",
    }
    handle = str(creator.get("handle") or "").strip()
    if handle:
        desired["displayName"] = handle
    email = str(creator.get("alias") or "").strip()
    if email:
        desired["contactEmail"] = email
    birthday = str(creator.get("birthday") or "").strip()
    if birthday:
        desired["birthday"] = birthday
    code = country_code(creator.get("country"))
    if code:
        desired["location"] = {"country": code}
    return desired


def plan_changes(current, desired):
    """Only fill empty fields; never replace a value the creator already set."""
    current = current or {}
    changes = {}
    for field in ("displayName", "contactEmail", "birthday", "gender"):
        value = desired.get(field)
        if value and not str(current.get(field) or "").strip():
            changes[field] = value
    if desired.get("about") and not str(current.get("about") or "").strip():
        changes["about"] = desired["about"]
    location = current.get("location") or {}
    want = (desired.get("location") or {}).get("country")
    if want and not str(location.get("country") or "").strip():
        changes["location"] = {"country": want}
    if desired.get("profileVisibility") is True and current.get("profileVisibility") is not True:
        changes["profileVisibility"] = True
    return changes


def ensure_profile(db, client, identity, creator, commit=True, force=False):
    """Read, fill and verify the profile once; a rerun is a no-op with state=ready.

    The creator API accepts the update before the first application: the menu
    gating in the web UI is presentation only, so the chain can prepare the
    profile as soon as Instagram is connected, before any brand is contacted.
    """
    identity_id = identity["id"]
    record = applystore.profile_record(db, identity_id)
    if record["state"] == "ready" and not force:
        return {"state": "already", "changed": [], "profile": record.get("payload") or {}}
    current = (client.creator_profile().get("profile") or {})
    desired = desired_profile(creator)
    changes = plan_changes(current, desired)
    plan = {"state": "plan", "changed": sorted(changes), "desired": desired,
            "current": current}
    if not commit:
        return plan
    if not changes:
        applystore.save_profile(db, identity_id, "ready",
                                display_name=current.get("displayName", ""),
                                about=current.get("about", ""), payload=current)
        return {"state": "ready", "changed": [], "profile": current}

    result = client.update_profile({"creatorProfile": changes})
    errors = result.get("user_errors") or []
    if errors:
        text = api.user_error_text(errors)
        applystore.save_profile(db, identity_id, "failed", changed_fields=sorted(changes),
                                payload=current, user_errors=text)
        raise ProfileError(f"Collabs rejected the profile update: {text}")

    after = (client.creator_profile().get("profile") or {})
    missed = []
    for field, value in changes.items():
        if field == "profileVisibility":
            if after.get(field) is not True:
                missed.append(field)
        elif field == "location":
            if (after.get("location") or {}).get("country") != value.get("country"):
                missed.append(field)
        elif str(after.get(field) or "").strip() != str(value).strip():
            missed.append(field)
    evidence = save_evidence(identity_id, "profile", {
        "identity_id": identity_id, "creator": creator["id"],
        "handle": creator.get("handle"), "changed": sorted(changes),
        "desired": desired, "profile": after, "missed": missed,
    })
    if missed:
        text = "The profile response still misses " + ", ".join(missed) + "."
        applystore.save_profile(db, identity_id, "failed", changed_fields=sorted(changes),
                                payload=after, user_errors=text,
                                evidence_ref=str(evidence))
        raise ProfileError(text, "profile_unverified")
    applystore.save_profile(db, identity_id, "ready",
                            display_name=after.get("displayName", ""),
                            about=after.get("about", ""), changed_fields=sorted(changes),
                            payload=after, evidence_ref=str(evidence))
    return {"state": "updated", "changed": sorted(changes), "profile": after,
            "evidence": str(evidence)}
