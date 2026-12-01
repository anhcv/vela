"""Allowlist the few provider-controlled values that may reach output.

Upstream text is never published. Google controls error messages, headers and
even echo fields, so each value is either validated against a strict pattern or
dropped. The only surviving diagnostic details are a request id shaped like a
Google request id and error codes shaped like enum members.
"""

import re

MAX_LEN = 300

REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{20,24}$")
ERROR_CODE = re.compile(r"^[A-Za-z][A-Za-z]*Error\.[A-Z][A-Z0-9_]{2,60}$")
CUSTOMER_ID = re.compile(r"^[0-9]{10}$")

MESSAGES = {
    "auth_expired": "authentication expired or the token was rejected",
    "permission_denied": "the caller lacks permission for this customer",
    "customer_not_found": "customer was not found",
    "customer_not_enabled": "customer is not enabled",
    "manager_account": "customer is a manager account",
    "access_level_test_only": "the Cloud project has test-only API access",
    "quota": "the API quota was exhausted",
    "invalid_request": "the request was rejected as invalid",
    "transient": "the service returned a temporary failure",
    "invalid_response": "the response did not match the API contract",
    "partial_result": "the page cap was reached before the final page",
    "ads_error": "the request failed",
}


def message(reason: str) -> str:
    return MESSAGES.get(reason, MESSAGES["ads_error"])


def redact(text, secrets=()) -> str:
    value = str(text or "")
    for secret in secrets:
        if secret and len(secret) >= 8:
            value = value.replace(secret, "[redacted]")
    return value[:MAX_LEN]


def safe_request_id(value) -> str:
    text = str(value or "")
    return text if REQUEST_ID.match(text) else ""


def safe_codes(values) -> list:
    kept = []
    for item in values or ():
        text = str(item or "")
        if ERROR_CODE.match(text) and text not in kept:
            kept.append(text)
    return kept[:10]


def safe_customer_id(value) -> str:
    text = value if isinstance(value, str) else ""
    return text if CUSTOMER_ID.fullmatch(text) else ""
