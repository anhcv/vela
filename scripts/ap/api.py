"""Typed Collabs creator API calls.

Endpoints and documents were captured from the live web app on 30/11/2026:
``HEAD /ping`` issues a one-use ``x-csrf-token``; every GraphQL response rotates
it. The creator GraphQL endpoint is ``/creator/graphql``. These are the app's own
authenticated operations, not a documented public API; keep request volume low
and respect the platform limits.
"""

from __future__ import annotations

import json
import time

import requests

from . import config


class ApiError(RuntimeError):
    reason = "graphql"


class AuthError(ApiError):
    """The session is gone: the provider rejected the credentials."""

    reason = "auth_expired"


class Denied(ApiError):
    """The provider refused the request for a reason that re-login will not fix.

    A 403 says "no", not "expired". Treating it as an expired session sends an
    operator to open a browser for an account that may be fine, and hides a
    possible access or identity problem behind a routine re-login.
    """

    reason = "denied"


class Unauthorized(ApiError):
    reason = "unauthorized"


class Unavailable(ApiError):
    reason = "unauthorized"


class RateLimited(ApiError):
    reason = "quota"


class Transient(ApiError):
    reason = "network"

    def __init__(self, message, unknown_outcome=False):
        super().__init__(message)
        self.unknown_outcome = unknown_outcome


class GraphQLFailure(ApiError):
    reason = "graphql"

    def __init__(self, message, errors=None):
        super().__init__(message)
        self.errors = errors or []


USER_DATA = """
query UserDataQuery {
  user { email firstName lastName }
  creator {
    id submittedApplications submittedApplicationsLimit discoveryWaitlistStatus
    completedSignup completedOnboardingSurvey acceptedCommunityGuidelines
  }
  partnerships { totalCount }
}
"""

APPLICATION_QUERY = """
query ApplicationQuery($brandId: GID!) {
  creatorProfile {
    gender birthday firstName lastName contactEmail
    location { country }
  }
  socialAccounts { username platform }
  brandSurvey(brandId: $brandId) {
    submitted
    availableProfileQuestions
    availableSocialPlatforms
    questions {
      id question questionType answers answerOptions placeholder required
    }
  }
  node(id: $brandId) {
    id
    ... on BrandInterface {
      name logoUrl backgroundColor description applicationSent
      shopifyStore { shopifyStoreId }
    }
  }
}
"""

APPLICATION_SURVEY_MUTATION = """
mutation ApplicationSurveyMutation($input: ApplicationSurveySubmitInput!) {
  applicationSurveySubmit(input: $input) {
    userErrors { code field message }
  }
}
"""

APPLICATION_MUTATION = """
mutation ApplicationMutation($input: ApplicationSubmitInput!) {
  applicationSubmit(input: $input) {
    partnership { id }
    submittedApplications
    userErrors { code field message }
  }
}
"""

PARTNERSHIPS = """
query PartnershipsQuery(
  $first: Int $last: Int $after: String $before: String
  $status: [PartnershipStatus!] $partnershipState: PartnershipState
) {
  partnerships(first: $first last: $last after: $after before: $before
               status: $status partnershipState: $partnershipState) {
    totalCount
    pageInfo { hasNextPage endCursor }
    nodes {
      id
      appliedOn
      status
      partnershipState
      partnershipBrand {
        name productCategory logoUrl backgroundColor
        shopifyStore { id shopifyStoreId active }
      }
      affiliateOffer {
        commissionRules {
          ... on CollectionCommissionRule { collection { title } }
          ... on ProductCommissionRule { product { title } }
          type value segmentValue
        }
      }
    }
  }
}
"""

PARTNERSHIP_PROFILE = """
query PartnershipProfile($id: ID!) {
  partnership(id: $id) {
    id
    status
    partnershipState
    appliedOn
    affiliateOffer {
      affiliateCode
      affiliateLink
      commissionRules {
        ... on CollectionCommissionRule { collection { title } }
        ... on ProductCommissionRule { product { title } }
        type value segmentValue
      }
      discountRules {
        appliesTo value valueType appliesOncePerCustomer
        minimumOrderType minimumOrderValue totalUsageLimit
      }
    }
    partnershipBrand {
      id name holdingPeriod logoUrl backgroundColor description
      contactEmail images saved productCategory targetCountries brandValues
      brandBenefits networkApplicationsAllowed networkCommissionRange
      currency { isoCode symbol }
      shopifyStore { id shopifyStoreId }
      socialLinks { platform url }
    }
  }
  socialAccounts { platform username }
}
"""

CREATOR_PROFILE = """
query CreatorProfile {
  creatorProfile {
    firstName lastName displayName contactEmail birthday gender
    profileVisibility
    location { city state country }
    contentCategories productCategories about
  }
  socialAccounts { id platform username }
}
"""

PROFILE_UPDATE = """
mutation CreatorProfileMutation($input: ProfileUpdateInput!) {
  profileUpdate(input: $input) {
    creatorProfile {
      firstName lastName displayName contactEmail birthday gender
      location { city state country }
    }
    userErrors { code field message }
  }
}
"""

DISCOVER_BRAND = """
query DiscoverBrandProfileQuery($shopifyStoreId: GID!) {
  socialAccounts { id }
  brand(shopifyStoreId: $shopifyStoreId) {
    id
    ... on BrandInterface {
      name description productCategory targetCountries brandValues
      networkCommissionRange applicationSent partnershipStatus
      networkApplicationsAllowed
      shopifyStore { id shopifyStoreId }
    }
  }
  creator { submittedApplications submittedApplicationsLimit }
}
"""


class CollabsClient:
    """One authenticated creator session (one account, one proxy)."""

    def __init__(self, cookies, proxy=None, user_agent="", timeout=30):
        self.session = requests.Session()
        self.session.trust_env = False
        if proxy:
            self.session.proxies.update({"http": proxy, "https": proxy})
        for cookie in cookies:
            try:
                self.session.cookies.set(
                    cookie["name"], cookie["value"],
                    domain=cookie.get("domain") or None,
                    path=cookie.get("path") or "/",
                )
            except (KeyError, ValueError):
                continue
        self.user_agent = user_agent or (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
        self.session.headers.update({
            "accept": "*/*",
            "accept-language": "en-US,en;q=0.9",
            "content-type": "application/json",
            "origin": "https://collabs.shopify.com",
            "referer": "https://collabs.shopify.com/",
            "user-agent": self.user_agent,
            "x-client-type": "web",
        })
        self.timeout = timeout
        self.token = None

    def _ping(self):
        try:
            response = self.session.head(config.PING_URL, timeout=self.timeout)
        except requests.RequestException as error:
            raise Transient(f"Collabs ping failed: {type(error).__name__}") from None
        token = response.headers.get("x-csrf-token")
        if response.status_code == 401:
            raise AuthError("The Collabs session is no longer valid.")
        if response.status_code == 403:
            raise Denied("Collabs refused the ping (HTTP 403); re-login may not be the cause.")
        if response.status_code == 429:
            retry_after = response.headers.get("retry-after", "")
            raise RateLimited(f"Rate limited by Collabs (retry-after={retry_after}).")
        if response.status_code >= 500:
            raise Transient(f"Collabs ping returned HTTP {response.status_code}.")
        if not token:
            raise GraphQLFailure(f"Collabs ping returned HTTP {response.status_code} without a token.")
        self.token = token
        return token

    def graphql(self, operation, query, variables=None, idempotent=True):
        if self.token is None:
            self._ping()
        body = {"operationName": operation, "variables": variables or {}, "query": query}
        attempts = 0
        while True:
            attempts += 1
            try:
                response = self.session.post(
                    config.GRAPHQL_URL, json=body, timeout=self.timeout,
                    headers={"x-csrf-token": self.token},
                )
            except requests.RequestException as error:
                if idempotent and attempts <= 2:
                    time.sleep(1.5 * attempts)
                    continue
                raise Transient(f"{operation} transport failed: {type(error).__name__}",
                                unknown_outcome=not idempotent) from None
            new_token = response.headers.get("x-csrf-token")
            if new_token:
                self.token = new_token
            if response.status_code in (401, 403):
                text = response.text[:200]
                if "CSRF" in text and attempts <= 2:
                    self._ping()
                    continue
                if response.status_code == 401:
                    raise AuthError("Collabs rejected the session (HTTP 401).")
                raise Denied("Collabs refused the request (HTTP 403); this is a permission "
                             "or identity decision, not an expired session.")
            if response.status_code == 429:
                retry_after = response.headers.get("retry-after", "")
                raise RateLimited(f"Rate limited by Collabs (retry-after={retry_after}).")
            if response.status_code >= 500:
                if idempotent and attempts <= 2:
                    time.sleep(2 * attempts)
                    continue
                raise Transient(f"Collabs returned HTTP {response.status_code}.",
                                unknown_outcome=not idempotent)
            try:
                payload = response.json()
            except ValueError:
                raise GraphQLFailure(f"{operation} returned non-JSON HTTP {response.status_code}.") from None
            errors = payload.get("errors") or []
            if errors:
                codes = {((error.get("extensions") or {}).get("code") or "")
                         for error in errors if isinstance(error, dict)}
                message = "; ".join(
                    str(error.get("message"))[:160] for error in errors if isinstance(error, dict))
                if "UNAUTHORIZED" in codes:
                    raise Unauthorized(message or "Not authorized for this object.")
                if "NOT_FOUND" in codes:
                    raise Unavailable(message or "Object not found.")
                raise GraphQLFailure(message or f"{operation} failed.", errors)
            return payload.get("data")

    def user_data(self):
        data = self.graphql("UserDataQuery", USER_DATA)
        creator = (data or {}).get("creator") or {}
        return {
            "email": ((data or {}).get("user") or {}).get("email", ""),
            "creator_id": str(creator.get("id") or ""),
            "submitted": int(creator.get("submittedApplications") or 0),
            "limit": creator.get("submittedApplicationsLimit"),
            "waitlist": creator.get("discoveryWaitlistStatus", ""),
            "partnerships": ((data or {}).get("partnerships") or {}).get("totalCount", 0),
            "user": (data or {}).get("user") or {},
            "creator": creator,
        }

    def application(self, brand_gid):
        try:
            data = self.graphql("ApplicationQuery", APPLICATION_QUERY, {"brandId": brand_gid})
        except Unauthorized:
            return None
        if not data:
            return None
        node = data.get("node")
        survey = data.get("brandSurvey")
        if node is None:
            return None
        return {
            "brand": node,
            "survey": survey,
            "creator_profile": data.get("creatorProfile") or {},
            "social_accounts": data.get("socialAccounts") or [],
        }

    def submit_survey(self, brand_gid, question_answers, origin=None):
        payload = {"brandId": brand_gid, "questionAnswers": question_answers}
        if origin:
            payload["applicationOrigin"] = origin
        data = self.graphql("ApplicationSurveyMutation", APPLICATION_SURVEY_MUTATION,
                            {"input": payload}, idempotent=False)
        result = (data or {}).get("applicationSurveySubmit") or {}
        return {"user_errors": result.get("userErrors") or []}

    def submit_application(self, brand_gid, creator_profile):
        data = self.graphql("ApplicationMutation", APPLICATION_MUTATION,
                            {"input": {"brandId": brand_gid, "creatorProfile": creator_profile}},
                            idempotent=False)
        result = (data or {}).get("applicationSubmit") or {}
        return {
            "partnership_id": ((result.get("partnership") or {}).get("id")),
            "submitted": result.get("submittedApplications"),
            "user_errors": result.get("userErrors") or [],
        }

    def partnerships(self, first=100, status=None, partnership_state=None):
        nodes, cursor = [], None
        while True:
            data = self.graphql("PartnershipsQuery", PARTNERSHIPS, {
                "first": first, "after": cursor,
                "status": status, "partnershipState": partnership_state,
            })
            connection = (data or {}).get("partnerships") or {}
            nodes.extend(connection.get("nodes") or [])
            page = connection.get("pageInfo") or {}
            if not page.get("hasNextPage") or not page.get("endCursor"):
                break
            cursor = page["endCursor"]
        return nodes

    def partnership(self, partnership_id):
        data = self.graphql("PartnershipProfile", PARTNERSHIP_PROFILE, {"id": partnership_id})
        return (data or {}).get("partnership") or {}

    def creator_profile(self):
        data = self.graphql("CreatorProfile", CREATOR_PROFILE)
        return {
            "profile": (data or {}).get("creatorProfile") or {},
            "social_accounts": (data or {}).get("socialAccounts") or [],
        }

    def update_profile(self, payload):
        data = self.graphql("CreatorProfileMutation", PROFILE_UPDATE, {"input": payload},
                            idempotent=False)
        result = (data or {}).get("profileUpdate") or {}
        return {"profile": result.get("creatorProfile") or {},
                "user_errors": result.get("userErrors") or []}

    def discover_brand(self, shopify_store_id):
        data = self.graphql("DiscoverBrandProfileQuery", DISCOVER_BRAND,
                            {"shopifyStoreId": shopify_store_id})
        return {
            "brand": (data or {}).get("brand"),
            "creator": (data or {}).get("creator") or {},
        }


def brand_gid(value):
    """Accept a full GID or a bare agency number."""
    text = str(value or "").strip()
    if text.startswith("gid://") and text.rsplit("/", 1)[-1].isdigit():
        return text
    if text.isdigit():
        return f"gid://dovetale-api/Agency/{text}"
    return ""


def user_error_text(errors):
    parts = []
    for error in errors or []:
        if not isinstance(error, dict):
            continue
        field = error.get("field")
        if isinstance(field, (list, tuple)):
            field = ".".join(str(item) for item in field)
        code = error.get("code")
        if isinstance(code, (list, tuple)):
            code = ".".join(str(item) for item in code)
        message = str(error.get("message") or "")[:160]
        parts.append(" ".join(str(part) for part in (field, code, message) if part))
    return "; ".join(parts)[:500]
