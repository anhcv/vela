"""Operator-supplied assumptions, stored outside the database.

AOV is the one number the engine cannot read reliably: Shopify closes its product
JSON to us and a theme's rendered prices include shipping thresholds and
identifiers. So the operator states it once per brand, with a note, and every
build reads it back. The file is plain JSON so it can be inspected and corrected
by hand.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PATH = ROOT / ".local" / "ads" / "assumptions.json"


class AssumptionError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def load() -> dict:
    if PATH.is_file():
        try:
            data = json.loads(PATH.read_text(encoding="utf-8"))
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}
    return {}


def save(data: dict) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True),
                    encoding="utf-8")


def set_aov(offer_id: str, aov_vnd, *, note: str = "", source: str = "operator",
            now: str = "") -> dict:
    try:
        value = int(aov_vnd)
    except (TypeError, ValueError):
        raise AssumptionError("aov_invalid", "AOV must be a number of VND.") from None
    if value <= 0:
        raise AssumptionError("aov_invalid", "AOV must be positive.")
    data = load()
    entry = {"aov_vnd": value, "source": source, "note": note[:200], "updated_at": now}
    data[str(offer_id)] = entry
    save(data)
    return entry


def get_aov(offer_id: str) -> dict | None:
    return load().get(str(offer_id))


def aov_for(offer_id: str, explicit=None, measured=None, default: int = 1_000_000) -> dict:
    """Pick the AOV in the order that keeps the most evidence.

    An explicit flag wins because a person typed it for this build. Then the
    operator's stored assumption, because it was written down. Then a measured
    page median. The default is last and says so.
    """
    if explicit:
        return {"aov_vnd": int(explicit), "basis": "cli", "source": "operator"}
    stored = get_aov(offer_id)
    if stored and stored.get("aov_vnd"):
        return {"aov_vnd": int(stored["aov_vnd"]),
                "basis": "operator", "source": stored.get("source", "operator"),
                "note": stored.get("note", "")}
    if measured and measured.get("aov"):
        return {"aov_vnd": int(measured["aov"]),
                "basis": "page_" + str(measured.get("source", "")),
                "source": "page", "prices": measured.get("prices")}
    return {"aov_vnd": int(default), "basis": "assumed_default", "source": "default"}
