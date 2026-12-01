"""Environment configuration for the Google Ads engine.

Values come from the process environment first, then from a .env file next to
the repository root. Errors list variable names, never values. Required values
that still look like documentation placeholders are refused before any network
call.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ENV = ROOT / ".env"
DEFAULT_API_VERSION = "v26"

ENV_KEYS = (
    "GOOGLE_CLOUD_PROJECT",
    "GOOGLE_ADS_API_VERSION",
    "GOOGLE_ADS_LOGIN_CUSTOMER_ID",
    "GOOGLE_ADS_CUSTOMER_ID",
    "GOOGLE_ADS_CLIENT_ID",
    "GOOGLE_ADS_CLIENT_SECRET",
    "GOOGLE_ADS_REFRESH_TOKEN",
)

PLACEHOLDER_HINTS = ("xxxx", "your-", "your_", "changeme", "placeholder", "example.com")


class ConfigError(RuntimeError):
    reason = "config"


@dataclass(frozen=True)
class AdsSettings:
    project: str = field(default="", repr=False)
    api_version: str = "v26"
    login_customer_id: str = ""
    customer_id: str = ""
    client_id: str = field(default="", repr=False)
    client_secret: str = field(default="", repr=False)
    refresh_token: str = field(default="", repr=False)

    def __repr__(self) -> str:
        return ("AdsSettings(api_version=" + self.api_version
                + ", login_customer_id=" + (self.login_customer_id or "-")
                + ", customer_id=" + (self.customer_id or "-") + ")")

    def with_customer(self, customer_id: str) -> "AdsSettings":
        return AdsSettings(
            project=self.project,
            api_version=self.api_version,
            login_customer_id=self.login_customer_id,
            customer_id=clean_customer_id(customer_id),
            client_id=self.client_id,
            client_secret=self.client_secret,
            refresh_token=self.refresh_token,
        )


def read_env(path: Path | str | None = None) -> dict:
    """Read KEY=VALUE lines without interpolating or logging values."""
    path = Path(path) if path else DEFAULT_ENV
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        key, _, value = text.partition("=")
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        values[key] = value.strip().strip('"').strip("'")
    return values


def effective(env_path: Path | str | None = None) -> dict:
    """The configuration the process would actually use: env overrides file."""
    merged = read_env(env_path)
    for key in ENV_KEYS:
        value = os.environ.get(key)
        if value is not None and value.strip():
            merged[key] = value.strip()
    return merged


def clean_customer_id(value: str) -> str:
    """Accept a ten digit customer id, dashes and spaces allowed."""
    text = str(value or "").strip()
    if not text:
        return ""
    compact = text.replace("-", "").replace(" ", "")
    if not compact.isdigit() or len(compact) != 10:
        raise ConfigError("customer id must be exactly 10 digits (dashes allowed)")
    return compact


def looks_like_placeholder(value: str) -> bool:
    text = str(value or "").strip().lower()
    if not text:
        return False
    if text in {"1234567890", "123456789-abc.apps.googleusercontent.com",
                "gocspx-xxxxxxxxxxxxxxxx"}:
        return True
    return any(hint in text for hint in PLACEHOLDER_HINTS)


def load(env_path: Path | str | None = None, require: tuple[str, ...] = (),
         reject_placeholders: bool = True) -> AdsSettings:
    merged = effective(env_path)

    missing = [key for key in require if not str(merged.get(key, "")).strip()]
    if missing:
        raise ConfigError("missing environment values: " + ", ".join(missing))
    if reject_placeholders:
        placeholders = [key for key in require
                        if looks_like_placeholder(merged.get(key, ""))]
        if placeholders:
            raise ConfigError("placeholder environment values: " + ", ".join(placeholders))

    api_version = str(merged.get("GOOGLE_ADS_API_VERSION", "")).strip() or DEFAULT_API_VERSION
    if not api_version.startswith("v") or not api_version[1:].isdigit():
        raise ConfigError("GOOGLE_ADS_API_VERSION must look like v26")

    return AdsSettings(
        project=str(merged.get("GOOGLE_CLOUD_PROJECT", "")).strip(),
        api_version=api_version,
        login_customer_id=clean_customer_id(merged.get("GOOGLE_ADS_LOGIN_CUSTOMER_ID", "")),
        customer_id=clean_customer_id(merged.get("GOOGLE_ADS_CUSTOMER_ID", "")),
        client_id=str(merged.get("GOOGLE_ADS_CLIENT_ID", "")).strip(),
        client_secret=str(merged.get("GOOGLE_ADS_CLIENT_SECRET", "")).strip(),
        refresh_token=str(merged.get("GOOGLE_ADS_REFRESH_TOKEN", "")).strip(),
    )


def present(env_path: Path | str | None = None) -> dict:
    """Report whether each variable has a usable value, never the value."""
    merged = effective(env_path)
    return {key: bool(str(merged.get(key, "")).strip()) for key in ENV_KEYS}


def placeholder_map(env_path: Path | str | None = None) -> dict:
    merged = effective(env_path)
    return {key: looks_like_placeholder(merged.get(key, "")) for key in ENV_KEYS}
