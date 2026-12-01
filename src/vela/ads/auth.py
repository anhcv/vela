"""OAuth loopback flow and .env writing for the Google Ads API.

The refresh token is written to .env and never printed. The writer is atomic,
keeps every unrelated line and line ending, understands the same assignment
forms the reader accepts (export prefix, spaces around the equals sign) and
takes a short file lock so two runs cannot interleave.
"""

from __future__ import annotations

import os
import re
import time
from contextlib import contextmanager
from pathlib import Path

from .api import SCOPE, TOKEN_URI

AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
ENV_KEY = "GOOGLE_ADS_REFRESH_TOKEN"
PLAYGROUND_REDIRECT = "https://developers.google.com/oauthplayground"

ASSIGNMENT = re.compile(r"^(?P<prefix>\s*(?:export\s+)?)(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?P<value>.*)$")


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
        authorization_prompt_message="Dang cho cap quyen trong trinh duyet...",
        success_message="Da cap quyen. Co the dong tab nay.",
    )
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


@contextmanager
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
    """Update or append one key atomically, preserving comments and line endings."""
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
        temporary = path.with_name(path.name + ".tmp")
        mode = None
        if path.is_file():
            mode = path.stat().st_mode & 0o777
        temporary.write_bytes(text.encode("utf-8"))
        if mode is not None:
            try:
                os.chmod(temporary, mode)
            except OSError:
                pass
        os.replace(temporary, path)
    return {"updated": updated, "inserted": inserted, "key": key,
            "length": len(value), "newline": "crlf" if newline == "\r\n" else "lf"}


def mask(value: str) -> str:
    text = str(value or "")
    if not text:
        return "(empty)"
    if len(text) <= 8:
        return "*" * len(text)
    return text[:4] + "*" * (len(text) - 8) + text[-4:]
