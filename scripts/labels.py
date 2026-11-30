"""UI label <-> CSV label families for Collabs and Instagram.

The CSV uses short creator labels (Beauty, Home & Living, Skin Care). Shopify
Collabs and Instagram render their own taxonomy. Matching only by exact string
made the runtime select arbitrary fallbacks while printing a success line, so
this module keeps an explicit family table and ranks the controls that really
exist on the current screen.
"""

from __future__ import annotations

import re

CONTENT_FAMILIES = {
    "beauty": ("beauty", "beauty & personal care", "beauty and personal care", "health & beauty"),
    "fashion": ("fashion", "fashion & style", "fashion and style", "style", "clothing & accessories"),
    "food & drink": ("food & drink", "food & beverage", "food and beverage", "food", "grocery"),
    "technology": ("technology", "tech", "science & tech", "science/tech", "computers & internet",
                   "electronics & technology", "computers & electronics"),
    "home & living": ("home & living", "home and living", "home & garden", "home and garden",
                      "home decor", "home", "interior design"),
    "lifestyle": ("lifestyle", "personal blog", "daily life", "life"),
}
PRODUCT_FAMILIES = {
    "skin care": ("skin care", "skincare", "beauty", "beauty & personal care"),
    "makeup": ("makeup", "make up", "beauty", "beauty & personal care"),
    "clothing": ("clothing", "clothing & accessories", "fashion", "apparel", "fashion & accessories"),
    "accessories": ("accessories", "clothing & accessories", "fashion accessories"),
    "food": ("food", "food & beverage", "grocery", "food & drink", "gourmet"),
    "electronics": ("electronics", "electronics & technology", "technology", "tech", "gadgets"),
    "home decor": ("home decor", "home & garden", "home", "home & living", "interior"),
    "kitchenware": ("kitchenware", "kitchen & dining", "kitchen", "cookware", "home & garden"),
}
IG_CATEGORY = {
    "beauty": ("Health/beauty",),
    "fashion": ("Shopping & retail",),
    "food & drink": ("Food & Drink", "Grocery Store"),
    "technology": ("Science & Tech", "Tech", "Computers & Internet Website"),
    "home & living": ("Home decor", "Home & Garden Website", "Home & Garden Store"),
    "lifestyle": ("Personal blog",),
}

_PUNCT = re.compile(r"[^a-z0-9& ]+")


def normalize(label):
    value = str(label or "").casefold().replace("&", " and ")
    value = _PUNCT.sub(" ", value)
    return re.sub(r"\s+", " ", value).strip()


def families(step):
    return PRODUCT_FAMILIES if step == "product_types" else CONTENT_FAMILIES


def family_keys(label, step):
    """Return the family names a CSV label belongs to."""
    wanted = normalize(label)
    return [
        family for family, aliases in families(step).items()
        if wanted == normalize(family) or wanted in {normalize(alias) for alias in aliases}
    ]


def same_family(csv_label, ui_label, step):
    ui = normalize(ui_label)
    for family in family_keys(csv_label, step):
        if ui in {normalize(alias) for alias in families(step)[family]}:
            return True
    if normalize(csv_label) == ui:
        return True
    # Last resort: one label contains the other and is long enough to be meaningful.
    a, b = normalize(csv_label), ui
    return len(a) >= 5 and len(b) >= 5 and (a in b or b in a)


def rank_controls(preferences, available, step):
    """Order the controls that exist on screen: exact, family, substring, rest."""
    keys = list(available)
    ranked = []
    for label in preferences:
        exact = normalize(label)
        for key in keys:
            if key not in ranked and normalize(key) == exact:
                ranked.append(key)
        for key in keys:
            if key not in ranked and same_family(label, key, step):
                ranked.append(key)
    return ranked + [key for key in keys if key not in ranked]


def matched_preferences(preferences, available, step):
    return [label for label in preferences if any(same_family(label, key, step) for key in available)]


def ig_category_choices(categories):
    """Pick the first real content category, not the shared Lifestyle filler."""
    for label in categories:
        hit = IG_CATEGORY.get(normalize(label))
        if hit:
            return hit
    return None


def mapping_table():
    """Readable table for docs/tests: CSV label -> UI families."""
    return {
        "content_categories": {key: values for key, values in CONTENT_FAMILIES.items()},
        "product_types": {key: values for key, values in PRODUCT_FAMILIES.items()},
        "instagram": {key: values for key, values in IG_CATEGORY.items()},
    }
