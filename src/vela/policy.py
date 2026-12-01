"""Google Ads policy screening for catalog brands.

The catalog gives one coarse product category per brand, so the screen keeps a
small, explicit mapping from that category to a policy class. A brand name can
only tighten the result: a clear prohibited term blocks it even when the
category is otherwise allowed. Anything the screen cannot place stays
``unknown`` and is kept out of the apply pool until a person reviews it.

This module does not decide whether an *offer* permits paid search or brand
bidding. That permission stays per offer (``brands.paid_media``). Compliance for
a campaign belongs to the advertiser account and its destination, so a brand's
category screen is a first gate, not a certification.
"""

import json
import re

POLICY_VERSION = "2026-11-30"

# Official policies used for this mapping; sources are cited in docs/brand-apply.md.
POLICY_SOURCES = (
    "https://support.google.com/adspolicy/answer/6008942",  # Policy overview
    "https://support.google.com/adspolicy/answer/6014299",  # Dangerous products
    "https://support.google.com/adspolicy/answer/6015406",  # Inappropriate content
    "https://support.google.com/adspolicy/answer/6023699",  # Sexual content
    "https://support.google.com/adspolicy/answer/176017",   # Counterfeit goods
    "https://support.google.com/adspolicy/answer/6016086",  # Enabling dishonest behavior
    "https://support.google.com/adspolicy/answer/6012382",  # Alcohol
    "https://support.google.com/adspolicy/answer/6018017",  # Gambling
    "https://support.google.com/adspolicy/answer/176031",   # Healthcare and medicines
    "https://support.google.com/adspolicy/answer/2464998",  # Financial products
)

PROHIBITED = "prohibited"
RESTRICTED = "restricted"
ALLOWED = "allowed"
UNKNOWN = "unknown"

# Category -> (class, reason code, short reason).
CATEGORY_RULES = {
    "TOBACCO_AND_VAPE": (PROHIBITED, "tobacco",
                         "Tobacco, vaping and nicotine products are prohibited by Google Ads."),
    "MATURE": (PROHIBITED, "adult",
               "Adult and mature products are prohibited by Google Ads."),
    "HEALTH_AND_WELLNESS": (RESTRICTED, "healthcare",
                            "Healthcare, supplements and health claims need policy review."),
    "BEAUTY": (ALLOWED, "general", "Beauty is allowed unless it sells medical treatments."),
    "FOOD_AND_DRINK": (ALLOWED, "general",
                       "Food and drink is allowed; alcohol and CBD need eligibility review."),
    "SPORTS_GOODS": (ALLOWED, "general",
                     "Sporting goods is allowed unless it sells weapons or projectiles."),
    "ARTS_AND_CRAFTS": (ALLOWED, "general", "Arts and crafts products are allowed."),
    "AUTOMOTIVE": (ALLOWED, "general", "Automotive products are allowed."),
    "BABY_AND_TODDLER": (ALLOWED, "general", "Baby and toddler products are allowed."),
    "CLOTHING_AND_ACCESSORIES": (ALLOWED, "general", "Clothing and accessories are allowed."),
    "DIY": (ALLOWED, "general", "DIY products are allowed."),
    "ELECTRONICS": (ALLOWED, "general", "Consumer electronics are allowed."),
    "GARDENING": (ALLOWED, "general", "Gardening products are allowed."),
    "HOME_GOODS_AND_DECOR": (ALLOWED, "general", "Home goods and decor are allowed."),
    "MENS_CLOTHING": (ALLOWED, "general", "Mens clothing is allowed."),
    "MUSICAL_INSTRUMENTS_AND_ACCESSORIES": (ALLOWED, "general", "Musical instruments are allowed."),
    "PET_SUPPLIES_AND_ACCESSORIES": (ALLOWED, "general", "Pet supplies are allowed."),
    "PHOTOGRAPHY": (ALLOWED, "general", "Photography products and services are allowed."),
    "TECH": (ALLOWED, "general", "Technology products are allowed."),
    "WOMENS_CLOTHING": (ALLOWED, "general", "Womens clothing is allowed."),
}

# Name-level overrides. Prohibited matches win over everything; restricted
# matches raise an allowed brand to review.
NAME_RULES = (
    (PROHIBITED, "tobacco",
     r"\b(?:vape|vapes|vaping|vapor|e-?cig|e-?cigs|e-?liquid|cigarette|cigarettes|cigars?|"
     r"tobacco|nicotine|snus|hookah|shisha|pouch)\b",
     "Brand name points to tobacco or vaping products."),
    (PROHIBITED, "adult",
     r"\b(?:sex\s?toys?|vibrators?|dildos?|bondage|porn|porno|erotic|nsfw|adult\s?toys?)\b",
     "Brand name points to adult products."),
    (PROHIBITED, "weapons",
     r"\b(?:ammunition|ammo|firearms?|handguns?|rifles?|pistols?|suppressors?|silencers?|"
     r"gun|guns|gunsmith)\b",
     "Brand name points to weapons or ammunition."),
    (PROHIBITED, "recreational_drugs",
     r"\b(?:cannabis|marijuana|thc|psilocybin|magic\s?mushrooms?|kratom|delta-?8)\b",
     "Brand name points to recreational drugs."),
    (PROHIBITED, "counterfeit",
     r"\b(?:replica|replicas|knockoff|knock-offs?|fake\s+designer|super\s?fake)\b",
     "Brand name points to counterfeit goods."),
    (RESTRICTED, "alcohol",
     r"\b(?:alcohol|wine|wines|beer|beers|brewery|liquor|spirits?|whisk(?:e)?y|vodka|tequila|"
     r"rum|gin|champagne|mezcal|hard\s?soda)\b",
     "Brand name points to alcohol; Google Ads requires eligibility and no minor targeting."),
    (RESTRICTED, "cbd",
     r"\b(?:cbd|hemp)\b",
     "Brand name points to CBD or hemp; Google Ads requires certification."),
    (RESTRICTED, "gambling",
     r"\b(?:casino|sportsbook|betting|poker|lottery|slots?)\b",
     "Brand name points to gambling; Google Ads requires certification."),
    (RESTRICTED, "healthcare",
     r"\b(?:pharmacy|prescription|rx|clinic|telehealth|telemedicine|viagra|ozempic|"
     r"semaglutide|hcg|ephedra|dhea|botox|filler|inject|peptide|laser|medspa|"
     r"weight\s?loss\s?pills?|medical\s?device)\b",
     "Brand name points to healthcare, medicines or medical treatments."),
    (RESTRICTED, "financial",
     r"\b(?:loan|loans|credit\s?card|mortgage|insurance|crypto|forex|trading)\b",
     "Brand name points to financial services; Google Ads restricts some products."),
    (RESTRICTED, "sexual_content",
     r"\b(?:lingerie|fetish|latex|erotic)\b",
     "Brand name points to sexual content; Google Ads restricts it to Search."),
    (RESTRICTED, "surveillance",
     r"\b(?:spy|hidden\s?camera|nanny\s?cam|tracker|jammer|keystroke|cheat)\b",
     "Brand name points to surveillance or dishonest-use products."),
    (RESTRICTED, "projectiles",
     r"\b(?:crossbow|airsoft|paintball|bb\s?gun)\b",
     "Brand name points to projectile products that Google Ads restricts."),
)

CLASS_ORDER = {ALLOWED: 0, RESTRICTED: 1, PROHIBITED: 2}

# The brand description is checked after the link form is opened. The workbook
# category is often wrong (e.g. an adult site listed under BEAUTY), so a clear
# description hit is a hard stop even when the category is allowed.
TEXT_RULES = (
    (PROHIBITED, "adult",
     r"(?:\badult\b.{0,40}\b(?:content|site|website|online|products?|entertainment|toys?)\b|"
     r"\b18\+|\bporn\w*|\berotic\b|\bnsfw\b|\bsex\s?toys?\b|\bsexually\s+explicit\b)",
     "Brand description points to adult content; Google Ads prohibits it."),
    (PROHIBITED, "tobacco",
     r"\b(?:vape|vapes|vaping|e-?cig\w*|nicotine|tobacco|cigars?|cigarettes?)\b",
     "Brand description points to tobacco or vaping products."),
    (PROHIBITED, "recreational_drugs",
     r"\b(?:cannabis|marijuana|thc|kratom|psilocybin|magic\s?mushrooms?)\b",
     "Brand description points to recreational drugs."),
    (PROHIBITED, "weapons",
     r"\b(?:ammunition|firearms?|handguns?|rifles?|pistols?|suppressors?)\b",
     "Brand description points to weapons or ammunition."),
    (RESTRICTED, "alcohol",
     r"\b(?:alcohol|wine|beer|liquor|spirits?|whisk(?:e)?y|vodka|tequila|champagne)\b",
     "Brand description points to alcohol; Google Ads requires eligibility."),
    (RESTRICTED, "gambling",
     r"\b(?:casino|sportsbook|betting|poker|lottery)\b",
     "Brand description points to gambling; Google Ads requires certification."),
    (RESTRICTED, "healthcare",
     r"\b(?:prescription|pharmacy|clinic|telehealth|semaglutide|hcg|botox|filler)\b",
     "Brand description points to healthcare or medical treatment."),
)


def parse_categories(value):
    """Return the (category_filter, product_category) pairs stored on a brand."""
    if not value:
        return []
    try:
        items = json.loads(value)
    except (TypeError, ValueError):
        return []
    pairs = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, str):
            continue
        category, _, product = item.partition("|")
        pairs.append((category.strip(), product.strip()))
    return [pair for pair in pairs if any(pair)]


def classify(categories, name="", description=""):
    """Return (status, reason, matched_rules) for one brand.

    ``categories`` accepts the stored JSON array or a list of pairs.
    """
    pairs = parse_categories(categories) if isinstance(categories, str) else list(categories or [])
    matched = []
    status = None
    reason = ""

    for category, product in pairs:
        for key in (product, category):
            rule = CATEGORY_RULES.get(key)
            if not rule:
                continue
            candidate, code, text = rule
            matched.append(f"category:{key}={code}")
            if status is None or CLASS_ORDER[candidate] > CLASS_ORDER[status]:
                status, reason = candidate, text
            break

    if status is None:
        if pairs:
            # A category exists but is outside the known taxonomy: review it,
            # do not silently allow it.
            labels = sorted({key for pair in pairs for key in pair if key})
            status = RESTRICTED
            reason = "Unmapped Collabs category: " + ", ".join(labels)
            matched.append("category:unmapped")
        else:
            status = UNKNOWN
            reason = ("No product category is available; keep this brand out of automated "
                      "traffic until reviewed.")

    if name:
        for candidate, code, pattern, text in NAME_RULES:
            if not re.search(pattern, name, re.IGNORECASE):
                continue
            matched.append(f"name:{code}")
            if candidate == PROHIBITED:
                status, reason = PROHIBITED, text
                break
            if status == ALLOWED:
                status, reason = RESTRICTED, text

    if description:
        for candidate, code, pattern, text in TEXT_RULES:
            if not re.search(pattern, description, re.IGNORECASE):
                continue
            matched.append(f"description:{code}")
            if candidate == PROHIBITED:
                status, reason = PROHIBITED, text
                break
            if status == ALLOWED:
                status, reason = RESTRICTED, text
    return status, reason, matched


def explain(statuses):
    counts = {status: 0 for status in (ALLOWED, RESTRICTED, PROHIBITED, UNKNOWN)}
    for status in statuses:
        counts[status] = counts.get(status, 0) + 1
    return counts
