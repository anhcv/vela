"""Vela preflight checks and an explicit diagnostic profile setup."""
import argparse
from contextlib import contextmanager
from email.utils import getaddresses
import ipaddress
import json
import logging
from pathlib import Path
import re
import secrets
import subprocess
from string import ascii_lowercase, digits
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_PROFILE = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
GMAIL_MESSAGES = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
RECIPIENT_HEADERS = ("To", "X-Original-To", "Delivered-To")
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
EVOMI_PORTS = {"http": 1000, "https": 1001, "socks5": 1002, "socks5h": 1002}
PILOT_NAME = "VELA-DIAG-EVOMI"


class CheckFailed(Exception):
    """Only use fixed, sanitized messages with this exception."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def load_config():
    config = {}
    for line in Path(".env").read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.strip().partition("=")
        if not separator or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key.strip()):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] in "\"'" and value[0] == value[-1]:
            value = value[1:-1]
        config[key.strip()] = value
    return config


def gpm_base_url(config):
    url = urlsplit(config.get("GPM_API_BASE_URL", ""))
    path = url.path.rstrip("/")
    if (
        url.scheme != "http"
        or url.hostname not in {"localhost", "127.0.0.1", "::1"}
        or url.username is not None
        or url.query
        or url.fragment
        or path not in {"", "/api/v1", "/api/v3"}
    ):
        raise CheckFailed("Set GPM_API_BASE_URL to the Local API URL shown in GPM.")
    if config.get("GPM_API_KEY"):
        raise CheckFailed("This Local API check expects GPM_API_KEY to be empty.")
    return f"http://{url.netloc}{path or '/api/v1'}"


def check_gpm(config):
    read_url = gpm_base_url(config) + "/profiles?page=1&page_size=1"
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(read_url, timeout=6) as response:
        payload = json.load(response)
    if payload.get("success") is not True or not isinstance(payload.get("data"), (dict, list)):
        raise CheckFailed("The read-only endpoint did not return a successful GPM response.")
    sender = payload.get("sender", "")
    version = re.fullmatch(r"GPMLogin Global v([0-9.]+(?:-stable)?)", sender)
    return "HTTP 200, GPM API responded" + (f", v{version[1]}" if version else "")


def private_path(config, key):
    path = Path(config[key]).resolve()
    if not path.is_relative_to(Path(".local").resolve()):
        raise CheckFailed("Keep Gmail OAuth files under .local/.")
    return path


def check_catch_all(session, code):
    if not re.fullmatch(r"[a-z0-9]{6,20}", code):
        raise CheckFailed("Use 6–20 lowercase letters or digits for the sample code.")
    subject = f"vela-check-{code}"
    expected = f"{subject}@insightapps.io"
    listing = session.get(
        GMAIL_MESSAGES,
        params={"q": f'newer_than:2d subject:"{subject}"', "maxResults": 10},
        timeout=15, allow_redirects=False,
    )
    if listing.status_code != 200:
        raise CheckFailed(f"Gmail sample search returned HTTP {listing.status_code}.")
    page = listing.json()
    if page.get("nextPageToken"):
        raise CheckFailed("Too many sample candidates. Use a fresh sample code.")
    matches = []
    for message in page.get("messages", []):
        message_id = message["id"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", message_id):
            raise CheckFailed("Gmail returned an unexpected sample identifier.")
        detail = session.get(
            f"{GMAIL_MESSAGES}/{message_id}",
            params={"format": "metadata", "metadataHeaders": ["Subject", *RECIPIENT_HEADERS]},
            timeout=15, allow_redirects=False,
        )
        if detail.status_code != 200:
            raise CheckFailed(f"Gmail sample metadata returned HTTP {detail.status_code}.")
        headers = detail.json().get("payload", {}).get("headers", [])
        subjects = [header["value"] for header in headers if header["name"].casefold() == "subject"]
        if subjects == [subject]:
            matches.append(headers)
    if len(matches) != 1:
        raise CheckFailed("Expected one recent message with the exact sample subject.")
    matched_headers = []
    for name in RECIPIENT_HEADERS:
        values = [header["value"] for header in matches[0] if header["name"].casefold() == name.casefold()]
        if any(address.casefold() == expected for _, address in getaddresses(values)):
            matched_headers.append(name)
    if not matched_headers:
        raise CheckFailed("Sample arrived, but the original recipient was absent from the checked headers.")
    return ", ".join(matched_headers)


@contextmanager
def gmail_session(config, authorize=False):
    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    mailbox = config.get("GMAIL_MAILBOX_ADDRESS", "").strip()
    if not mailbox:
        raise CheckFailed("Set GMAIL_MAILBOX_ADDRESS to the catch-all mailbox.")
    client = private_path(config, "GMAIL_OAUTH_CLIENT_FILE")
    token = private_path(config, "GMAIL_OAUTH_TOKEN_FILE")
    installed = json.loads(client.read_text(encoding="utf-8-sig")).get("installed", {})
    if (
        installed.get("project_id") != "vela-gmail-integration"
        or installed.get("auth_uri") != "https://accounts.google.com/o/oauth2/auth"
        or installed.get("token_uri") != GOOGLE_TOKEN
        or not installed.get("client_id")
        or not installed.get("client_secret")
        or client == token
    ):
        raise CheckFailed("Expected a Desktop OAuth client from vela-gmail-integration.")
    if authorize and token.exists():
        raise CheckFailed("A token file already exists. Run gmail without --authorize first.")
    if not authorize and not token.exists():
        raise CheckFailed("Desktop client verified. No token. Run gmail --authorize on Windows.")

    if authorize:
        flow = InstalledAppFlow.from_client_config(
            {"installed": installed}, [GMAIL_SCOPE], autogenerate_code_verifier=True
        )
        credentials = flow.run_local_server(
            host="127.0.0.1", port=0, timeout_seconds=180,
            authorization_prompt_message=None,
            success_message="Return to PowerShell to see the mailbox check.",
            prompt="consent", login_hint=mailbox,
        )
    else:
        stored = json.loads(token.read_text(encoding="utf-8-sig"))
        if stored.get("client_id") != installed["client_id"] or stored.get("scopes") != [GMAIL_SCOPE]:
            raise CheckFailed("The saved token does not match the configured client and scope.")
        credentials = Credentials.from_authorized_user_info(stored, [GMAIL_SCOPE])
        if not credentials.valid:
            credentials.refresh(Request())

    if credentials.granted_scopes is not None and set(credentials.granted_scopes) != {GMAIL_SCOPE}:
        raise CheckFailed("The granted Google scopes differ from gmail.readonly.")
    with AuthorizedSession(credentials) as session:
        response = session.get(GMAIL_PROFILE, timeout=15, allow_redirects=False)
        if response.status_code != 200:
            raise CheckFailed(f"Gmail API returned HTTP {response.status_code}. Check project and consent.")
        address = response.json().get("emailAddress", "")
        if address.casefold() != mailbox.casefold():
            raise CheckFailed("The OAuth account does not match the configured catch-all mailbox.")
        yield session
    if authorize:
        with token.open("x", encoding="utf-8") as file:
            file.write(credentials.to_json())


def check_gmail(config, authorize, catch_all=None):
    with gmail_session(config, authorize) as session:
        sample_headers = check_catch_all(session, catch_all) if catch_all is not None else None
    result = "HTTP 200, authorized mailbox matches .env"
    if sample_headers:
        result += f"; catch-all sample recipient matched in {sample_headers}"
    return result


def parse_evomi(value):
    # The generator can export either a URI or a GPM-style host-first string.
    legacy = re.fullmatch(r"(https?|socks5h?)://([a-zA-Z0-9.-]+):(\d+):([^:\s]+):(.+)", value)
    if legacy and "@" not in value:
        protocol, host, port, user, password = legacy.groups()
        port = int(port)
    else:
        url = urlsplit(value)
        if url.path not in {"", "/"} or url.query or url.fragment:
            raise CheckFailed("Expected a base proxy without a URL path, query, or fragment.")
        protocol, host, port, user, password = url.scheme, url.hostname, url.port, url.username, url.password
        user, password = unquote(user or ""), unquote(password or "")
    if (
        protocol not in EVOMI_PORTS
        or not host
        or not re.fullmatch(r"[a-zA-Z0-9.-]+\.(?:evomi\.com|evomi-proxy\.com)", host, re.I)
        or port != EVOMI_PORTS[protocol]
        or (protocol == "https" and not host.lower().endswith(".evomi-proxy.com"))
        or not user
        or not password
        or any(ord(char) < 32 for char in user + password)
    ):
        raise CheckFailed("Check the Residential Proxy Generator format, protocol, port and credentials.")
    if not re.search(r"_country-US(?:_|$)", password, re.I):
        raise CheckFailed("The base proxy does not specify US.")
    if re.search(r"_(?:hard|locked)?session-|_(?:session)?lifetime-", password, re.I):
        raise CheckFailed("Remove existing session and lifetime parameters from the base proxy.")
    return protocol, host, port, user, password


def check_evomi(config, live):
    if config.get("VELA_PROXY_LIST_PATH"):
        raise CheckFailed("Leave VELA_PROXY_LIST_PATH empty to check a single base proxy.")
    proxy = parse_evomi(config.get("VELA_PROXY_URL", ""))
    if not live:
        return "base proxy format OK, US selector present, no session parameters (offline)"
    evomi_exit_ip(*proxy)
    return "the Evomi endpoint returned an exit IP (country and GPM routing not verified)"


def evomi_exit_ip(protocol, host, port, user, password):
    # curl config goes over stdin so the credentials stay out of argv and logs.
    curl_config = (
        "proxy = " + json.dumps(f"{protocol}://{host}:{port}") + "\n"
        "proxy-user = " + json.dumps(f"{user}:{password}", ensure_ascii=False) + "\n"
    )
    result = subprocess.run(
        ["curl.exe", "-q", "--config", "-", "--noproxy", "", "--silent", "--fail",
         "--max-time", "15", "https://ip.evomi.com/s"],
        input=curl_config, encoding="utf-8", capture_output=True, timeout=18,
    )
    if result.returncode:
        raise CheckFailed(f"Evomi probe failed (curl exit {result.returncode}).")
    return ipaddress.ip_address(result.stdout.strip())


def find_gpm_pilot(opener, base_url):
    with opener.open(f"{base_url}/profiles?page=1&page_size=20&search={PILOT_NAME}", timeout=8) as response:
        listing = json.load(response)
    data = listing.get("data")
    if isinstance(data, dict) and data.get("last_page", 1) != 1:
        raise CheckFailed("GPM returned multiple result pages; reconcile the pilot name in GPM first.")
    profiles = data.get("data") if isinstance(data, dict) else data
    if listing.get("success") is not True or not isinstance(profiles, list):
        raise CheckFailed("GPM returned an unexpected profile list. No create was sent.")
    matches = [profile for profile in profiles if profile.get("name", "").casefold() == PILOT_NAME.casefold()]
    if len(matches) > 1:
        raise CheckFailed("Multiple diagnostic profiles have the same name. Inspect them in GPM.")
    return matches[0] if matches else None


def read_gpm_pilot(opener, base_url, expected_proxy):
    profile = find_gpm_pilot(opener, base_url)
    if profile is None:
        raise CheckFailed("The diagnostic profile was not found.")
    protocol, host, port, user, password = expected_proxy
    protocol = "socks5" if protocol == "socks5h" else protocol
    raw_proxy = profile.get("raw_proxy")
    if not isinstance(raw_proxy, str) or not raw_proxy:
        raise CheckFailed("GPM did not return a stored proxy for the diagnostic profile.")
    prefix = f"{protocol}://"
    uri_prefix = f"{prefix}{quote(user, safe='')}:{quote(password, safe='')}_hardsession-"
    legacy_prefix = f"{prefix}{host}:{port}:{user}:{password}_hardsession-"
    session_pattern = r"([a-z0-9]{6,10})"
    match = re.fullmatch(re.escape(uri_prefix) + session_pattern + re.escape(f"@{host}:{port}"), raw_proxy)
    if match is None:
        match = re.fullmatch(re.escape(legacy_prefix) + session_pattern, raw_proxy)
    if match is None and protocol == "http":
        match = re.fullmatch(re.escape(legacy_prefix.removeprefix(prefix)) + session_pattern, raw_proxy)
    if match is None:
        raise CheckFailed("The stored proxy does not match the configured Evomi protocol, gateway and hard-session format.")
    return profile, match[1]


def format_gpm_proxy(protocol, host, port, user, password):
    if protocol == "http" and ":" not in user + password:
        # GPM accepted this HTTP form at launch. The same authenticated
        # proxy in either scheme-prefixed form failed GPM's proxy check.
        return f"{host}:{port}:{user}:{password}"
    gpm_protocol = "socks5" if protocol == "socks5h" else protocol
    return f"{gpm_protocol}://{quote(user, safe='')}:{quote(password, safe='')}@{host}:{port}"


def verify_gpm_pilot(opener, base_url, proxy, profile, session_id):
    from getpass import GetPassWarning, getpass
    import sys
    import warnings

    if not sys.stdin.isatty():
        raise CheckFailed("Run this browser check in interactive PowerShell.")
    profile_id = profile.get("id", "")
    if not isinstance(profile_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", profile_id):
        raise CheckFailed("GPM did not return a usable diagnostic profile ID.")
    protocol, host, port, user, password = proxy
    password += f"_hardsession-{session_id}"
    first_ip = evomi_exit_ip(protocol, host, port, user, password)
    with opener.open(f"{base_url}/profiles/start/{profile_id}", timeout=60) as response:
        result = json.load(response)
    data = result.get("data")
    message = result.get("message")
    if result.get("success") is False and isinstance(message, str) and "proxy" in message.casefold():
        raise CheckFailed("GPM rejected the proxy during browser launch. The Local API itself responded.")
    if result.get("success") is not True or not isinstance(data, dict) or data.get("profile_id") != profile_id:
        raise CheckFailed("GPM did not confirm that the diagnostic browser started. Check its window before retrying.")
    print("In VELA-DIAG-EVOMI, open https://ipinfo.io/json in a new tab.")
    print("Enter the displayed country code and IP for local comparison.")
    if input("Browser country code: ").strip().upper() != "US":
        raise CheckFailed("The browser country code was not US.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        browser_ip = ipaddress.ip_address(getpass("Browser IP (hidden): ").strip())
    last_ip = evomi_exit_ip(protocol, host, port, user, password)
    if first_ip != last_ip:
        raise CheckFailed("Evomi changed exit IP during this check. Browser routing is inconclusive.")
    if browser_ip != last_ip:
        raise CheckFailed("The browser IP did not match the Evomi hard session.")
    return "diagnostic browser IP matches the Evomi hard session; operator observed country US"


def setup_gpm_pilot(config, create, inspect=False, verify=False):
    base_url = gpm_base_url(config)
    if not base_url.endswith("/api/v1"):
        raise CheckFailed("This pilot uses the documented GPM v1 endpoints.")
    if config.get("VELA_PROXY_LIST_PATH"):
        raise CheckFailed("Leave VELA_PROXY_LIST_PATH empty for the diagnostic profile.")
    proxy = parse_evomi(config.get("VELA_PROXY_URL", ""))
    if not (create or inspect or verify):
        return "configuration validated offline; use --create to prepare one diagnostic profile"
    opener = build_opener(ProxyHandler({}), NoRedirect())
    if inspect or verify:
        profile, session_id = read_gpm_pilot(opener, base_url, proxy)
        if verify:
            return verify_gpm_pilot(opener, base_url, proxy, profile, session_id)
        protocol = "socks5" if proxy[0] == "socks5h" else proxy[0]
        return f"stored Evomi proxy matches .env ({protocol.upper()}); hard session present"

    marker = Path(".local/vela-gpm-pilot.attempt")
    if marker.exists():
        raise CheckFailed("A create attempt is recorded. Inspect VELA-DIAG-EVOMI in GPM before retrying.")
    if find_gpm_pilot(opener, base_url) is not None:
        raise CheckFailed("The pilot name already exists. No create was sent.")

    protocol, host, port, user, password = proxy
    session_id = "".join(secrets.choice(ascii_lowercase + digits) for _ in range(10))
    password += f"_hardsession-{session_id}"
    if evomi_exit_ip(protocol, host, port, user, password) != evomi_exit_ip(protocol, host, port, user, password):
        raise CheckFailed("The hard session returned different IPs. No create was sent.")
    proxy_url = format_gpm_proxy(protocol, host, port, user, password)
    request = Request(
        f"{base_url}/profiles/create",
        data=json.dumps({"name": PILOT_NAME, "raw_proxy": proxy_url}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    marker.parent.mkdir(exist_ok=True)
    try:
        with marker.open("x", encoding="utf-8") as file:
            file.write("Check VELA-DIAG-EVOMI in GPM before retrying a profile create.\n")
    except FileExistsError:
        raise CheckFailed("Another create attempt is recorded. Inspect the diagnostic profile in GPM.")
    try:
        with opener.open(request, timeout=20) as response:
            result = json.load(response)
        if result.get("success") is not True or not result.get("data", {}).get("id"):
            raise CheckFailed("Unconfirmed create")
    except (Exception, KeyboardInterrupt):
        raise CheckFailed("Create was not confirmed. Inspect VELA-DIAG-EVOMI in GPM before retrying.")
    return "Evomi returned the same IP twice; VELA-DIAG-EVOMI created, browser launch pending"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    checks = parser.add_subparsers(dest="service", required=True)
    checks.add_parser("gpm")
    gmail_options = checks.add_parser("gmail").add_mutually_exclusive_group()
    gmail_options.add_argument("--authorize", action="store_true")
    gmail_options.add_argument("--catch-all", metavar="CODE", help="verify a recent catch-all sample")
    checks.add_parser("evomi").add_argument("--live", action="store_true")
    pilot_options = checks.add_parser("gpm-pilot").add_mutually_exclusive_group()
    pilot_options.add_argument("--create", action="store_true")
    pilot_options.add_argument("--inspect", action="store_true")
    pilot_options.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        config = load_config()
        if args.service == "gpm":
            outcome = check_gpm(config)
        elif args.service == "gmail":
            outcome = check_gmail(config, args.authorize, args.catch_all)
        elif args.service == "evomi":
            outcome = check_evomi(config, args.live)
        else:
            outcome = setup_gpm_pilot(config, args.create, args.inspect, args.verify)
    except CheckFailed as exc:
        print(f"{args.service}: {exc}")
    except HTTPError as exc:
        print(f"{args.service}: HTTP {exc.code}; check the API path in this installed version.")
    except URLError as exc:
        error_code = getattr(exc.reason, "winerror", None) or getattr(exc.reason, "errno", None)
        if args.service in {"gpm", "gpm-pilot"} and error_code == 10013:
            print(f"{args.service}: Windows denied this process access to the Local API socket (10013).")
        else:
            print(f"{args.service}: transport error ({type(exc.reason).__name__}, code {error_code}).")
    except (Exception, KeyboardInterrupt) as exc:
        # Parser and transport exceptions can include raw credentials and response bodies.
        print(f"{args.service}: check failed ({type(exc).__name__}).")
    else:
        print(f"{args.service}: {outcome}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
