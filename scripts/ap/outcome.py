"""One table that turns a session observation into an operator decision.

Every caller - the HTTP probe, the keepalive sweep and the apply gate - reads
this table so the exit code, the JSON field, the incident reason and the next
action cannot disagree. The previous code reported a confirmed dead session as
a network error with exit 0, which is worse than no guard: it buys confidence.

The split that matters:

* `dead`      the provider rejected the credentials (HTTP 401). Re-login helps.
* `denied`    the provider refused the request (HTTP 403). Re-login may not help.
* `no_session` nothing local to test with. We did not reach the provider at all.
* `unknown`   we reached it and learned nothing (transport, throttling).
"""

ALIVE = "alive"
DEAD = "dead"
DENIED = "denied"
UNVERIFIED = "unverified"
MISMATCH = "identity_mismatch"
NO_SESSION = "no_session"
UNKNOWN = "unknown"

TABLE = {
    ALIVE: {"verified": True, "fatal": False, "reason": ""},
    DEAD: {"verified": False, "fatal": True, "reason": "auth_expired"},
    DENIED: {"verified": False, "fatal": True, "reason": "denied"},
    UNVERIFIED: {"verified": False, "fatal": True, "reason": "identity_missing"},
    MISMATCH: {"verified": False, "fatal": True, "reason": "identity_mismatch"},
    NO_SESSION: {"verified": False, "fatal": False, "reason": "no_session"},
    UNKNOWN: {"verified": False, "fatal": False, "reason": "network"},
}

# Older call sites and the probe speak 'ok'; keep one alias so a caller cannot
# invent a state the table does not know.
_ALIASES = {"ok": ALIVE}


def normalise(state):
    value = str(state or "").strip().lower()
    return _ALIASES.get(value, value)


def known(state):
    return normalise(state) in TABLE


def verified(state):
    return bool(TABLE.get(normalise(state), {}).get("verified"))


def fatal(state):
    return bool(TABLE.get(normalise(state), {}).get("fatal"))


def reason(state):
    entry = TABLE.get(normalise(state))
    if entry is None:
        return "unexpected"
    return entry["reason"]


def terminal(state):
    """True when the provider told us no, so retrying the same session is waste."""
    return normalise(state) in {DEAD, DENIED}


def fleet_exit(states, transport_tolerance=0.25):
    """Decide the sweep exit code from every observation, not from a few.

    A single transient failure and a whole fleet with no usable observation
    deserve different answers, so 'no verified session at all' always fails.
    """
    values = [normalise(item) for item in states]
    total = len(values)
    if not total:
        return 0
    if any(fatal(item) for item in values):
        return 2
    verified_count = sum(1 for item in values if verified(item))
    if verified_count == 0:
        return 2
    unknown_count = sum(1 for item in values if item == UNKNOWN)
    if unknown_count > max(3, int(total * transport_tolerance)):
        return 2
    return 0
