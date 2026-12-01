"""Passive link checks and the one deliberate destination verification.

``check`` never sends an HTTP request to the affiliate URL: every hit registers a
link visit in Collabs and corrupts the only metric this phase measures. It does
DNS and TLS only.

``verify-destination`` is the deliberate GET. The daily attempt is reserved in
``link_observations`` before the request leaves the machine, so a timeout still
counts as an attempted visit. Redirects are followed by hand and a redirect back
to the tracking URL is not requested a second time.
"""

from __future__ import annotations

import socket
import ssl
from urllib.parse import urljoin, urlsplit

from . import config, db, offers
from .errors import AffError

TRACKING_KEYS = ("http", "https")


class Transport:
    """Real network probes; tests inject a fake with the same methods."""

    def resolve(self, host, port):
        addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        return sorted({str(item[4][0]) for item in addresses})

    def tls(self, host, port, timeout=5):
        context = ssl.create_default_context()
        try:
            with socket.create_connection((host, port), timeout=timeout) as raw:
                with context.wrap_socket(raw, server_hostname=host) as wrapped:
                    certificate = wrapped.getpeercert() or {}
            issuer = ", ".join(
                "=".join(pair) for rdn in certificate.get("issuer", ()) for pair in rdn)
            return {"ok": True, "not_after": certificate.get("notAfter", ""),
                    "issuer": issuer[:200]}
        except (ssl.SSLError, OSError) as exc:
            return {"ok": False, "error": type(exc).__name__}

    def get(self, url, timeout=30):
        import requests

        response = requests.get(url, allow_redirects=False, timeout=timeout,
                                headers={"user-agent": "Mozilla/5.0 (compatible; VelaLinkCheck/1.0)"})
        return {"status": response.status_code, "headers": dict(response.headers),
                "url": response.url or url}


def _host(value: str) -> str:
    return (urlsplit(value).hostname or "").lower()


def _bare_host(value: str) -> str:
    text = str(value or "").strip()
    if text and "://" not in text:
        text = "https://" + text
    host = _host(text)
    return host[4:] if host.startswith("www.") else host


def _same_tracking_target(left: str, right: str) -> bool:
    first, second = urlsplit(left), urlsplit(right)
    return ((_bare_host(left), first.path.rstrip("/"))
            == (_bare_host(right), second.path.rstrip("/")))


def parse_link(url: str) -> dict:
    """Syntax only: scheme, host, port, path and absence of credentials."""
    text = str(url or "").strip()
    result = {"ok": False, "url": text, "scheme": "", "host": "", "port": None,
              "path": "", "reason": ""}
    if not text:
        result["reason"] = "empty"
        return result
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:
        result["reason"] = "invalid_port"
        return result
    host = (parts.hostname or "").lower()
    result.update({"scheme": parts.scheme.lower(), "host": host,
                   "port": port, "path": parts.path or ""})
    if parts.scheme.lower() not in TRACKING_KEYS:
        result["reason"] = "scheme"
    elif not host:
        result["reason"] = "host"
    elif parts.username or parts.password:
        result["reason"] = "credentials_in_url"
    elif not (parts.path or parts.query):
        result["reason"] = "path"
    else:
        result["ok"] = True
    return result


def check_url(url: str, destination: str | None = None,
              transport: Transport | None = None, timeout: int = 5) -> dict:
    """Syntax + DNS + TLS + declared destination; never an HTTP request."""
    transport = transport or Transport()
    parsed = parse_link(url)
    result = {
        "url": parsed["url"], "host": parsed["host"], "scheme": parsed["scheme"],
        "syntax": {"ok": parsed["ok"], "reason": parsed["reason"]},
        "dns": {"ok": False, "addresses": 0, "error": ""},
        "tls": {"ok": None, "not_after": "", "issuer": "", "error": ""},
        "destination": {"provided": bool(destination), "expected_host": "",
                        "match": None},
        "tracking_http_requests": 0,
        "ok": False,
    }
    if parsed["ok"]:
        port = parsed["port"] or (443 if parsed["scheme"] == "https" else 80)
        try:
            addresses = transport.resolve(parsed["host"], port)
            result["dns"] = {"ok": bool(addresses), "addresses": len(addresses),
                             "error": "" if addresses else "no_addresses"}
        except OSError as exc:
            result["dns"] = {"ok": False, "addresses": 0, "error": type(exc).__name__}
        if parsed["scheme"] == "https":
            try:
                result["tls"] = transport.tls(parsed["host"], port, timeout)
            except OSError as exc:
                result["tls"] = {"ok": False, "not_after": "", "issuer": "",
                                 "error": type(exc).__name__}
        else:
            result["tls"] = {"ok": False, "not_after": "", "issuer": "",
                             "error": "not_https"}
    if destination:
        expected_host = _bare_host(destination)
        result["destination"]["expected_host"] = expected_host
        result["destination"]["match"] = (
            bool(expected_host) and expected_host == _bare_host(url))
    result["ok"] = bool(
        result["syntax"]["ok"]
        and result["dns"]["ok"]
        and (result["tls"]["ok"] is None or result["tls"]["ok"])
        and result["destination"]["match"] is not False)
    return result


def _same_request(result: dict, tracking: str) -> bool:
    return _same_tracking_target(result.get("url", ""), tracking)


def deliberate_get(url: str, transport: Transport, timeout: int = 30) -> dict:
    """One initial GET plus manual redirects that never return to the tracker."""
    tracking = url
    current = url
    redirects = []
    visited = {url}
    status = None
    for _ in range(6):
        result = transport.get(current, timeout=timeout)
        status = result["status"]
        location = ""
        for key, value in (result.get("headers") or {}).items():
            if str(key).lower() == "location":
                location = str(value)
                break
        if status in (301, 302, 303, 307, 308) and location:
            target = urljoin(current, location)
            redirects.append({"from": current, "to": target, "status": status})
            if _same_tracking_target(target, tracking):
                return {"status": status, "url": target, "final_host": _host(target),
                        "redirects": redirects, "blocked": "tracking_url",
                        "tracking_requests": 1}
            if target in visited:
                return {"status": status, "url": target, "final_host": _host(target),
                        "redirects": redirects, "blocked": "redirect_loop",
                        "tracking_requests": 1}
            visited.add(target)
            current = target
            continue
        final = result.get("url") or current
        return {"status": status, "url": final, "final_host": _host(final),
                "redirects": redirects, "blocked": "", "tracking_requests": 1}
    return {"status": status, "url": current, "final_host": _host(current),
            "redirects": redirects, "blocked": "too_many_redirects",
            "tracking_requests": 1}


def resolve_offer(conn, value: str) -> dict:
    row = conn.execute(
        "SELECT o.id AS offer_id, o.partnership_id, o.brand_name, o.status,"
        " v.id AS version_id, v.link, v.link_state, v.effective_from"
        " FROM offers o LEFT JOIN offer_versions v ON v.id = ("
        "   SELECT id FROM offer_versions WHERE offer_id=o.id"
        "   ORDER BY effective_from DESC, id DESC LIMIT 1)"
        " WHERE o.id=? OR o.partnership_id=?", (value, value)).fetchone()
    if row is None:
        raise AffError("offer", "No offer matches " + str(value), exit_code=1)
    if not row["version_id"]:
        raise AffError("offer", "Offer " + row["offer_id"] + " has no version",
                       exit_code=1)
    return dict(row)


def verify_destination(conn, value: str, *, destination=None, transport=None,
                       now: str | None = None, timeout: int = 30) -> dict:
    """Reserve the daily attempt, send one deliberate GET, record the outcome."""
    transport = transport or Transport()
    now = now or db.now_iso()
    offer = resolve_offer(conn, value)
    link = str(offer["link"] or "")
    if not link:
        raise AffError("offer", "Offer " + offer["offer_id"] + " has no link",
                       exit_code=1)
    fingerprint = offers.link_fingerprint(link)
    previous = conn.execute(
        "SELECT observed_at FROM link_observations"
        " WHERE offer_id=? AND deliberate=1 AND source=?"
        " ORDER BY observed_at DESC, id DESC LIMIT 1",
        (offer["offer_id"], fingerprint)).fetchone()
    if previous is not None:
        age = db.seconds_between(now, previous["observed_at"])
        if age is None or age < config.VERIFY_INTERVAL_SECONDS:
            return {"skipped": True, "reason": "rate_limited", "offer_id":
                    offer["offer_id"], "link": link,
                    "last_observed_at": previous["observed_at"]}

    with db.transaction(conn):
        cursor = conn.execute(
            "INSERT INTO link_observations(offer_id, observed_at, state, deliberate,"
            " http_status, final_host, source) VALUES(?,?,?,?,?,?,?)",
            (offer["offer_id"], now, config.ATTEMPTED_STATE, 1, None, "", fingerprint))
        attempt_id = int(cursor.lastrowid)

    try:
        outcome = deliberate_get(link, transport, timeout=timeout)
        state = "stale"
        note = outcome.get("blocked", "")
        final_host = outcome.get("final_host", "")
        if not note and 200 <= int(outcome["status"]) < 400:
            if destination and _bare_host(destination) != _bare_host(outcome["url"]):
                note = "destination_mismatch"
            else:
                state = "confirmed"
                note = ""
        elif not note:
            note = "http_" + str(outcome["status"])
    except Exception as exc:  # noqa: BLE001 - a timeout is still an attempted visit
        outcome = {"status": None, "url": link, "final_host": "", "redirects": [],
                   "blocked": "", "tracking_requests": 1}
        state, note, final_host = "failed_sync", type(exc).__name__, ""

    with db.transaction(conn):
        conn.execute(
            "UPDATE link_observations SET state=?, http_status=?, final_host=?"
            " WHERE id=?",
            (state, outcome.get("status"), final_host, attempt_id))
    return {"skipped": False, "attempt_id": attempt_id, "offer_id": offer["offer_id"],
            "link": link, "state": state, "http_status": outcome.get("status"),
            "final_host": final_host, "redirects": outcome.get("redirects", []),
            "note": note, "deliberate": 1,
            "tracking_requests": outcome.get("tracking_requests", 1),
            "observed_at": now}
