"""OAuth loopback flow and .env writing for the Google Ads API.

The refresh token is written to .env and never printed. The writer is atomic,
keeps every unrelated line and line ending, understands the same assignment
forms the reader accepts (export prefix, spaces around the equals sign) and
takes a short file lock so two runs cannot interleave.

OAuth libraries log token-exchange bodies at DEBUG, so logging is pinned to
WARNING for the duration of the flow.
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
import time
from pathlib import Path

from .api import SCOPE, TOKEN_URI

AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
ENV_KEY = "GOOGLE_ADS_REFRESH_TOKEN"
PLAYGROUND_REDIRECT = "https://developers.google.com/oauthplayground"
PROMPT = "Mo URL sau de cap quyen Google Ads: {url}"

ASSIGNMENT = re.compile(
    r"^(?P<prefix>\s*(?:export\s+)?)(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?P<value>.*)$"
)
QUIET_LOGGERS = ("requests_oauthlib", "oauthlib", "google_auth_oauthlib", "urllib3")


def client_config(client_id: str, client_secret: str) -> dict:
    return {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": AUTH_URI,
            "token_uri": TOKEN_URI,
            "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
            "redirect_uris": ["http://127.0.0.1"],
        }
    }


@contextlib.contextmanager
def quiet_oauth_logging():
    """Silence the flow even when a host enabled DEBUG on a child logger."""
    previous_levels = {}
    for name in QUIET_LOGGERS:
        logger = logging.getLogger(name)
        previous_levels[name] = logger.level
        logger.setLevel(logging.WARNING)
    previous_disable = logging.root.manager.disable
    logging.disable(logging.DEBUG)
    try:
        yield
    finally:
        logging.disable(previous_disable)
        for name, level in previous_levels.items():
            logging.getLogger(name).setLevel(level)


def build_flow(client_id: str, client_secret: str, redirect_uri: str | None = None):
    from google_auth_oauthlib.flow import Flow

    return Flow.from_client_config(
        client_config(client_id, client_secret),
        scopes=[SCOPE],
        redirect_uri=redirect_uri,
    )


def run_local_flow(client_id: str, client_secret: str, *, port: int = 0,
                   open_browser: bool = True, timeout_seconds: int = 180) -> str:
    """Open the browser, capture the loopback redirect and return a refresh token."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_config(client_config(client_id, client_secret), [SCOPE])
    options = dict(
        port=port,
        access_type="offline",
        prompt="consent",
        open_browser=open_browser,
        authorization_prompt_message=PROMPT,
        success_message="Da cap quyen. Co the dong tab nay.",
    )
    with quiet_oauth_logging():
        try:
            credentials = flow.run_local_server(timeout_seconds=timeout_seconds, **options)
        except TypeError:
            credentials = flow.run_local_server(**options)
    token = getattr(credentials, "refresh_token", None)
    if not token:
        raise RuntimeError("Google did not return a refresh token; retry with consent")
    return token


def run_manual_flow(client_id: str, client_secret: str, *, redirect_uri: str,
                    input_fn=input, printer=None) -> str:
    """Fallback for web-application clients: print the URL, paste the code back."""
    printer = printer or (lambda message: None)
    with quiet_oauth_logging():
        flow = build_flow(client_id, client_secret, redirect_uri=redirect_uri)
        url, _ = flow.authorization_url(access_type="offline", prompt="consent")
        printer("Mo URL sau bang dung tai khoan Google co quyen MCC:")
        printer(url)
        code = input_fn("Dan ma authorization code: ").strip()
        flow.fetch_token(code=code)
    token = getattr(flow.credentials, "refresh_token", None)
    if not token:
        raise RuntimeError("Google did not return a refresh token; retry with consent")
    return token


@contextlib.contextmanager
def _file_lock(path: Path, timeout: float = 5.0):
    lock = path.with_name(path.name + ".lock")
    deadline = time.monotonic() + timeout
    handle = None
    while True:
        try:
            handle = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > 30:
                    lock.unlink()
                    continue
            except OSError:
                pass
            if time.monotonic() >= deadline:
                raise TimeoutError("could not lock " + path.name + " for update")
            time.sleep(0.05)
    try:
        yield
    finally:
        try:
            os.close(handle)
        except (OSError, TypeError):
            pass
        try:
            lock.unlink()
        except OSError:
            pass


def write_env_value(path: Path | str, key: str, value: str) -> dict:
    """Update or append one key atomically, preserving comments and line endings.

    A failed replace removes the temporary file, so a credential cannot survive
    in a second file on disk.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _file_lock(path):
        raw = path.read_bytes().decode("utf-8-sig") if path.is_file() else ""
        newline = "\r\n" if "\r\n" in raw else "\n"
        lines = raw.splitlines()
        updated = False
        inserted = False
        result = []
        for line in lines:
            match = ASSIGNMENT.match(line)
            if match and match.group("key") == key:
                prefix = match.group("prefix") or ""
                result.append(prefix + key + "=" + value)
                updated = True
            else:
                result.append(line)
        if not updated:
            if result and result[-1].strip():
                result.append("")
            result.append(key + "=" + value)
            inserted = True
        text = newline.join(result) + newline
        # One atomic path on every platform. Replacing the file means an
        # explicit Windows DACL is not carried over: keep .env in a directory
        # whose inheritance is already restrictive. Crash safety wins here.
        temporary = path.with_name(path.name + ".tmp")
        mode = path.stat().st_mode & 0o777 if path.is_file() else None
        try:
            descriptor = os.open(str(temporary), os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
            with os.fdopen(descriptor, "wb") as output:
                output.write(text.encode("utf-8"))
            if mode is not None and os.name != "nt":
                os.chmod(temporary, mode)
            os.replace(temporary, path)
        except BaseException:
            try:
                temporary.unlink()
            except OSError:
                pass
            raise
    return {"updated": updated, "inserted": inserted, "key": key,
            "length": len(value), "newline": "crlf" if newline == "\r\n" else "lf"}


def mask(value: str) -> str:
    text = str(value or "")
    if not text:
        return "(empty)"
    if len(text) <= 8:
        return "*" * len(text)
    return text[:4] + "*" * (len(text) - 8) + text[-4:]
