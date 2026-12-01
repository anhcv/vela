"""Google Ads REST client (API v26) built on google-auth and requests.

The engine talks to the REST interface instead of the gRPC client library, so a
Windows pilot needs no compiled dependency.

Output policy: nothing a provider controls is published verbatim. Errors carry a
reason code, an allowlisted enum code list and a validated request id; messages
come from a fixed table. A committed mutation is never retried on a 5xx and must
acknowledge every operation or it is reported as an unknown outcome.
"""

from __future__ import annotations

import json
import random
import time

import requests
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials

from . import redact
from .config import AdsSettings, clean_customer_id

API_ROOT = "https://googleads.googleapis.com"
TOKEN_URI = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/adwords"
CUSTOMER_QUERY = (
    "SELECT customer.id, customer.descriptive_name, customer.currency_code, "
    "customer.time_zone, customer.status, customer.manager, customer.test_account "
    "FROM customer"
)


class AdsError(RuntimeError):
    reason = "ads_error"

    def __init__(self, message=None, *, request_id="", codes=()):
        super().__init__(message or redact.message(self.reason))
        self.request_id = redact.safe_request_id(request_id)
        self.codes = tuple(redact.safe_codes(codes))


class AuthExpired(AdsError):
    reason = "auth_expired"


class PermissionDenied(AdsError):
    reason = "permission_denied"


class CustomerNotFound(AdsError):
    reason = "customer_not_found"


class CustomerNotEnabled(AdsError):
    reason = "customer_not_enabled"


class NotAClientAccount(AdsError):
    reason = "manager_account"


class AccessLevelTooLow(AdsError):
    reason = "access_level_test_only"


class QuotaExceeded(AdsError):
    reason = "quota"


class InvalidRequest(AdsError):
    reason = "invalid_request"


class InvalidResponse(AdsError):
    reason = "invalid_response"

    def __init__(self, message=None, *, request_id="", codes=(), unknown_outcome=False):
        super().__init__(message, request_id=request_id, codes=codes)
        self.unknown_outcome = unknown_outcome


class PartialResult(AdsError):
    reason = "partial_result"

    def __init__(self, message=None, *, count=0, request_id=""):
        super().__init__(message, request_id=request_id)
        self.count = count


class Transient(AdsError):
    reason = "transient"

    def __init__(self, message=None, *, request_id="", codes=(), unknown_outcome=False):
        super().__init__(message, request_id=request_id, codes=codes)
        self.unknown_outcome = unknown_outcome


def _parse_json(response):
    try:
        return response.json()
    except (ValueError, TypeError):
        pass
    text = getattr(response, "text", "") or ""
    if not text.strip():
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def error_codes(payload) -> list:
    codes = []
    if not isinstance(payload, dict):
        return codes
    error = payload.get("error")
    if not isinstance(error, dict):
        return codes
    details = error.get("details")
    if not isinstance(details, list):
        return codes
    for detail in details:
        if not isinstance(detail, dict):
            continue
        items = detail.get("errors")
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            code = item.get("errorCode")
            if isinstance(code, dict):
                for kind, value in code.items():
                    codes.append(str(kind) + "." + str(value))
    return codes


def request_id_from(payload) -> str:
    if not isinstance(payload, dict):
        return ""
    error = payload.get("error")
    if not isinstance(error, dict):
        return ""
    details = error.get("details")
    if not isinstance(details, list):
        return ""
    for detail in details:
        if isinstance(detail, dict) and detail.get("requestId"):
            return redact.safe_request_id(detail["requestId"])
    return ""


def classify(status: int, codes) -> type:
    upper = " ".join(codes).upper()
    if "CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION" in upper:
        return AccessLevelTooLow
    if "CUSTOMER_NOT_ENABLED" in upper:
        return CustomerNotEnabled
    if "CUSTOMER_NOT_FOUND" in upper:
        return CustomerNotFound
    if "QUOTA" in upper or "RESOURCE_EXHAUSTED" in upper:
        return QuotaExceeded
    if status == 401:
        return AuthExpired
    if status == 403:
        return PermissionDenied
    if status == 404:
        return CustomerNotFound
    if status == 429:
        return QuotaExceeded
    if status >= 500:
        return Transient
    return InvalidRequest


def backoff(attempt: int) -> float:
    base = min(8.0, 0.5 * (2 ** (attempt - 1)))
    return base * (0.75 + random.random() / 2.0)


class GoogleAdsClient:
    def __init__(self, settings: AdsSettings, *, session=None, credentials=None,
                 sleep=time.sleep, attempts=3, timeout=30.0):
        self.settings = settings
        self._session = session if session is not None else requests.Session()
        self._sleep = sleep
        self.attempts = max(1, int(attempts))
        self.timeout = timeout
        self.last_request_id = ""
        self._credentials = credentials if credentials is not None else Credentials(
            token=None,
            refresh_token=settings.refresh_token,
            client_id=settings.client_id,
            client_secret=settings.client_secret,
            token_uri=TOKEN_URI,
            scopes=[SCOPE],
        )

    def _access_token(self, force: bool = False) -> str:
        if force or not self._credentials.token or self._credentials.expired:
            try:
                self._credentials.refresh(GoogleAuthRequest())
            except Exception as exc:  # noqa: BLE001 - only the type survives
                hint = ""
                lowered = str(exc).lower()
                for token in ("invalid_grant", "invalid_client", "unauthorized_client"):
                    if token in lowered:
                        hint = " (" + token + ")"
                        break
                raise AuthExpired("token refresh failed: " + type(exc).__name__ + hint) from None
        return self._credentials.token

    def _url(self, path: str) -> str:
        return API_ROOT + "/" + self.settings.api_version + "/" + path

    def request(self, method: str, path: str, *, body=None, login_customer_id=None,
                mutate: bool = False, validate_only: bool = False):
        headers = {"Content-Type": "application/json"}
        login = clean_customer_id(login_customer_id) if login_customer_id else ""
        if login:
            headers["login-customer-id"] = login
        payload = None if body is None else json.dumps(body).encode("utf-8")
        committed = bool(mutate and not validate_only)
        refreshed = False
        budget = self.attempts
        attempt = 0
        while attempt < budget:
            attempt += 1
            headers["Authorization"] = "Bearer " + self._access_token()
            try:
                response = self._session.request(
                    method, self._url(path), headers=headers, data=payload, timeout=self.timeout
                )
            except requests.RequestException as exc:
                if not committed and attempt < budget:
                    self._sleep(backoff(attempt))
                    continue
                raise Transient("transport error: " + type(exc).__name__,
                                unknown_outcome=committed) from None
            status = response.status_code
            request_id = ""
            if response.headers:
                request_id = redact.safe_request_id(response.headers.get("request-id", ""))
            if status == 200:
                data = _parse_json(response)
                if not isinstance(data, dict):
                    if committed:
                        raise Transient(request_id=request_id, unknown_outcome=True)
                    raise InvalidResponse(request_id=request_id)
                self.last_request_id = request_id
                return data
            data = _parse_json(response)
            codes = redact.safe_codes(error_codes(data))
            kind = classify(status, codes)
            request_id = request_id or request_id_from(data)
            self.last_request_id = request_id
            if kind is AuthExpired and not refreshed:
                refreshed = True
                budget += 1
                self._access_token(force=True)
                continue
            if committed:
                retryable = status == 429
            else:
                retryable = kind in (QuotaExceeded, Transient)
            if retryable and attempt < budget:
                self._sleep(backoff(attempt))
                continue
            if kind is Transient or (committed and status >= 500):
                raise Transient(request_id=request_id, codes=codes,
                                unknown_outcome=committed)
            raise kind(request_id=request_id, codes=codes)
        raise Transient(request_id=self.last_request_id, unknown_outcome=committed)

    def list_accessible_customers(self) -> list:
        data = self.request("GET", "customers:listAccessibleCustomers")
        names = data.get("resourceNames")
        if names is None:
            return []
        if not isinstance(names, list):
            raise InvalidResponse(request_id=self.last_request_id)
        customers = []
        for item in names:
            text = item if isinstance(item, str) else ""
            prefix, _, tail = text.partition("/")
            if prefix != "customers" or not redact.safe_customer_id(tail):
                raise InvalidResponse(request_id=self.last_request_id)
            customers.append(tail)
        return customers

    def search(self, customer_id: str, query: str, *, login_customer_id=None,
               max_pages: int = 50) -> list:
        """Return every row, or raise if the final page was not reached."""
        customer = clean_customer_id(customer_id)
        login = login_customer_id or self.settings.login_customer_id
        results = []
        token = ""
        seen = set()
        for _ in range(max(1, int(max_pages))):
            body = {"query": query}
            if token:
                body["pageToken"] = token
            data = self.request(
                "POST", "customers/" + customer + "/googleAds:search",
                body=body, login_customer_id=login,
            )
            rows = data.get("results")
            if rows is None:
                rows = []
            if not isinstance(rows, list):
                raise InvalidResponse(request_id=self.last_request_id)
            for row in rows:
                if not isinstance(row, dict):
                    raise InvalidResponse(request_id=self.last_request_id)
            results.extend(rows)
            token = ""
            if "nextPageToken" in data:
                token = data["nextPageToken"]
                if not isinstance(token, str):
                    raise InvalidResponse(request_id=self.last_request_id)
            if not token:
                return results
            if token in seen:
                raise InvalidResponse(request_id=self.last_request_id)
            seen.add(token)
        raise PartialResult(count=len(results), request_id=self.last_request_id)

    def mutate(self, customer_id: str, operations: list, *, login_customer_id=None,
               validate_only: bool = False, partial_failure: bool = False) -> dict:
        customer = clean_customer_id(customer_id)
        login = login_customer_id or self.settings.login_customer_id
        body = {
            "mutateOperations": list(operations),
            "validateOnly": bool(validate_only),
            "partialFailure": bool(partial_failure),
        }
        data = self.request(
            "POST", "customers/" + customer + "/googleAds:mutate",
            body=body, login_customer_id=login, mutate=True, validate_only=validate_only,
        )
        if not validate_only and not partial_failure:
            # googleAds:mutate answers with mutateOperationResponses, one entry
            # per operation. The service-level move methods use "results"; this
            # endpoint does not.
            responses = data.get("mutateOperationResponses")
            if not isinstance(responses, list) or len(responses) != len(operations):
                raise Transient(request_id=self.last_request_id, unknown_outcome=True)
            for item in responses:
                if not isinstance(item, dict):
                    raise Transient(request_id=self.last_request_id, unknown_outcome=True)
            if data.get("partialFailureError"):
                raise Transient(request_id=self.last_request_id, unknown_outcome=True)
        return data

    def customer(self, customer_id: str, *, login_customer_id=None) -> dict:
        rows = self.search(customer_id, CUSTOMER_QUERY, login_customer_id=login_customer_id)
        for row in rows:
            node = row.get("customer")
            if node is None:
                continue
            if not isinstance(node, dict):
                raise InvalidResponse(request_id=self.last_request_id)
            if not redact.safe_customer_id(node.get("id")):
                raise InvalidResponse(request_id=self.last_request_id)
            return node
        raise CustomerNotFound(request_id=self.last_request_id)


def error_summary(exc: AdsError) -> dict:
    return {
        "reason": getattr(exc, "reason", "ads_error"),
        "message": str(exc),
        "request_id": getattr(exc, "request_id", ""),
        "codes": list(getattr(exc, "codes", ())),
        "unknown_outcome": bool(getattr(exc, "unknown_outcome", False)),
    }
