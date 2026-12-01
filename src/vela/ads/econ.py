"""Pilot economics: commission per order and break-even CPC per CVR.

The bid boundary is a hard invariant, not advice: the pilot bid is 500 VND,
anything above 500 is refused, and anything at or above the 1,000 VND hard
ceiling is refused with its own reason so callers cannot confuse the two.
Commission is computed from the offer's percentage rule and an explicit,
labelled AOV assumption; no live AOV exists yet.
"""

from __future__ import annotations

from .offer import OfferError

PILOT_MAX_CPC_VND = 500
HARD_CEILING_CPC_VND = 1000
DEFAULT_CVRS = (0.002, 0.0028, 0.004, 0.006)


class BidRejected(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def check_pilot_bid(bid) -> int:
    """Return the integer bid or raise with a stable, specific code."""
    if isinstance(bid, bool) or not isinstance(bid, (int, float)):
        raise BidRejected("bid_invalid", "Bid must be a number of VND.")
    if bid < 0:
        raise BidRejected("bid_invalid", "Bid cannot be negative.")
    if bid >= HARD_CEILING_CPC_VND:
        raise BidRejected("bid_at_or_above_hard_ceiling",
                          "Bid " + str(bid) + " VND is at or above the 1,000 VND ceiling.")
    if bid > PILOT_MAX_CPC_VND:
        raise BidRejected("bid_above_pilot_max",
                          "Bid " + str(bid) + " VND is above the 500 VND pilot maximum.")
    return int(bid)


def evaluate(offer: dict, aov_vnd, cvrs=None,
             pilot_cpc_vnd: int = PILOT_MAX_CPC_VND) -> dict:
    try:
        aov = float(aov_vnd)
    except (TypeError, ValueError):
        raise OfferError("aov_invalid", "AOV must be a positive number of VND.") from None
    if aov <= 0:
        raise OfferError("aov_invalid", "AOV must be a positive number of VND.")
    check_pilot_bid(pilot_cpc_vnd)
    scenarios_in = list(cvrs or DEFAULT_CVRS)
    if not scenarios_in:
        raise OfferError("cvr_invalid", "At least one CVR scenario is required.")
    commission_per_order = round(aov * float(offer["commission_rate"]))
    if commission_per_order <= 0:
        raise OfferError("commission_invalid", "Commission per order rounds to zero.")

    scenarios = []
    for value in scenarios_in:
        try:
            cvr = float(value)
        except (TypeError, ValueError):
            raise OfferError("cvr_invalid", "CVR must be a number between 0 and 1.") from None
        if cvr <= 0 or cvr > 1:
            raise OfferError("cvr_invalid", "CVR must be between 0 and 1.")
        commission_per_click = commission_per_order * cvr
        break_even_cpc = round(commission_per_click)
        roas = break_even_cpc / pilot_cpc_vnd
        if roas > 1:
            verdict = "profit"
        elif roas == 1:
            verdict = "break_even"
        else:
            verdict = "loss"
        scenarios.append({
            "cvr": cvr,
            "cvr_percent": round(cvr * 100, 4),
            "commission_per_click_vnd": round(commission_per_click, 2),
            "break_even_cpc_vnd": break_even_cpc,
            "roas_at_pilot_cpc": round(roas, 4),
            "verdict_at_pilot_cpc": verdict,
        })

    break_even_cvr = pilot_cpc_vnd / commission_per_order
    return {
        "offer_id": offer["offer_id"],
        "partnership_id": offer["partnership_id"],
        "brand_name": offer.get("brand_name", ""),
        "offer_version_id": offer["version_id"],
        "currency": offer.get("currency", ""),
        "commission_rate": offer["commission_rate"],
        "aov": {"vnd": int(aov), "basis": "estimated",
                "note": "no live AOV yet; update after the first order"},
        "commission_per_order_vnd": commission_per_order,
        "pilot_cpc_vnd": int(pilot_cpc_vnd),
        "pilot_max_cpc_vnd": PILOT_MAX_CPC_VND,
        "hard_ceiling_cpc_vnd": HARD_CEILING_CPC_VND,
        "break_even_cvr_at_pilot_cpc": round(break_even_cvr, 6),
        "break_even_cvr_percent": round(break_even_cvr * 100, 4),
        "scenarios": scenarios,
        "read": ("At the 500 VND pilot bid the risk is delivery, not margin: "
                 "ordinary US CPCs are far above the break-even CPC."),
    }
