"""Capture Collabs analytics and payouts per account with a strict paginator.

Capture identity is the ``capture_id``, never the clock or a date. A replay
reuses the original id, observed_at and collection window; a genuinely later
read gets a new id even when the totals are identical. The unique index is
(account_id, partnership_id, source, capture_id), so a replay writes nothing and
a reused id with different data is a contract error.

Pagination is strict: a page that claims another page without a cursor is an
error, not the end. Rows collected before the error are stored with
observation_state=partial for diagnosis, and a partial capture never advances
the account watermark.
"""

from __future__ import annotations

import json
import secrets
import sqlite3

from . import config, db
from .errors import AffError

ANALYTICS_QUERY = """
query PartnershipsAnalyticsQuery(
  $first: Int
  $last: Int
  $after: String
  $before: String
) {
  partnershipsForPayouts(
    first: $first
    last: $last
    after: $after
    before: $before
  ) {
    totalCount
    pageInfo {
      hasNextPage
      hasPreviousPage
      endCursor
      startCursor
    }
    nodes {
      id
      partnershipBrand {
        logoUrl
        backgroundColor
        name
      }
      totalCommissionEarned {
        displayValue
        symbol
        currency
      }
      totalLinkVisits
      totalOrders
    }
  }
}
"""

PAYOUTS_QUERY = """
query Payouts {
  creator {
    id
    shopifyPartnerId
  }
  creatorProfile {
    paypalEmail
    taxCountry
  }
  manualPayoutsAvailableForAnyPartnership
  payouts {
    payoutMethod
    nextPayoutDate
    payoutAccount
    nextPayout {
      amount
      currency
    }
    totalPaid {
      amount
      currency
    }
    totalDisputed {
      amount
      currency
    }
    totalOnHold {
      amount
      currency
    }
    totalCommissionsInHolding: totalCommissions(group: IN_HOLDING_PERIOD) {
      amount
      currency
    }
    totalCommissionsPayoutRequested: totalCommissions(group: PAYOUT_REQUESTED) {
      amount
      currency
    }
    totalCommissionsAwaitingCreator: totalCommissions(group: CREATOR_ACTION_REQUIRED) {
      amount
      currency
    }
    totalCommissionsNextPayout: totalCommissions(group: NEXT_PAYOUT) {
      amount
      currency
    }
    totalCommissionsHistoryPayouts: totalCommissions(group: PAID_OUT) {
      amount
      currency
    }
  }
  manualPayouts {
    totalPaid {
      amount
      currency
    }
    totalPending {
      amount
      currency
    }
  }
  creatorPayoutErrors {
    error
    redirectUrl
  }
}
"""

ZERO_DECIMAL = {"VND", "JPY", "KRW", "CLP", "ISK", "HUF", "XOF", "XAF"}


class PageError(AffError):
    """A malformed page; carries the rows already collected for diagnosis."""

    def __init__(self, note, rows, pages, cause=None):
        super().__init__("page_shape", note, step="fetch", exit_code=1)
        self.note = note
        self.rows = rows
        self.pages = pages
        self.cause = cause


def currency_decimals(currency) -> int:
    return 0 if str(currency or "").upper() in ZERO_DECIMAL else 2


def minor_units(value, currency="USD"):
    """Parse a display amount to integer minor units; None when ambiguous."""
    if value is None or isinstance(value, bool):
        return None
    decimals = currency_decimals(currency)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value * 10 ** decimals))
    text = str(value).strip()
    if not text:
        return None
    negative = text.startswith("-") or (text.startswith("(") and text.endswith(")"))
    kept = "".join(character for character in text if character.isdigit() or character in ".,")
    if not kept:
        return None
    if "." in kept and "," in kept:
        if kept.rfind(",") > kept.rfind("."):
            kept = kept.replace(".", "").replace(",", ".")
        else:
            kept = kept.replace(",", "")
    elif "," in kept:
        if decimals == 0:
            kept = kept.replace(",", "")
        else:
            head, _, tail = kept.rpartition(",")
            if len(tail) in (1, 2):
                kept = head.replace(",", "") + "." + tail
            elif len(tail) == 3 and "," not in head:
                kept = kept.replace(",", "")
            else:
                return None
    elif "." in kept and decimals == 0:
        kept = kept.replace(".", "")
    elif "." in kept:
        head, _, tail = kept.rpartition(".")
        if len(tail) in (1, 2):
            kept = head.replace(".", "") + "." + tail
        elif len(tail) == 3 and "." not in head:
            kept = kept.replace(".", "")
        else:
            return None
    try:
        amount = round(float(kept) * 10 ** decimals)
    except ValueError:
        return None
    return -int(amount) if negative else int(amount)


def _integer(value):
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return int(value)


def _node_row(node: dict) -> dict:
    money = node.get("totalCommissionEarned")
    if not isinstance(money, dict):
        money = {}
    currency = str(money.get("currency") or "")
    amount = minor_units(money.get("displayValue"), currency)
    orders = _integer(node.get("totalOrders"))
    link_visits = _integer(node.get("totalLinkVisits"))
    missing = [name for name, value in (("orders", orders), ("link_visits", link_visits),
                                        ("commission", amount)) if value is None]
    return {
        "partnership_id": str(node.get("id") or "").strip(),
        "orders": orders,
        "link_visits": link_visits,
        "commission_amount": amount,
        "commission_currency": currency,
        "row_complete": not missing,
        "note": "missing:" + ",".join(missing) if missing else "",
    }


def collect_analytics(fetch_page, page_size=100, max_pages=None):
    """Return (nodes, pages, terminal) or raise PageError with partial rows."""
    max_pages = max_pages or config.MAX_PAGES
    rows, pages, cursor = [], 0, None
    while True:
        pages += 1
        try:
            page = fetch_page(cursor)
        except Exception as exc:  # noqa: BLE001 - keep collected rows for diagnosis
            raise PageError("fetch_failed:" + type(exc).__name__, rows, pages, exc) from None
        if not isinstance(page, dict):
            raise PageError("page is not an object", rows, pages)
        nodes = page.get("nodes")
        info = page.get("pageInfo")
        if not isinstance(nodes, list):
            raise PageError("nodes is not a list", rows, pages)
        if not isinstance(info, dict):
            raise PageError("pageInfo is not an object", rows, pages)
        has_next = info.get("hasNextPage")
        end_cursor = info.get("endCursor")
        if not isinstance(has_next, bool):
            raise PageError("hasNextPage is not a boolean", rows, pages)
        if end_cursor is not None and not isinstance(end_cursor, str):
            raise PageError("endCursor is not a string", rows, pages)
        for node in nodes:
            if not isinstance(node, dict) or not str(node.get("id") or "").strip():
                raise PageError("node without an id", rows, pages)
            rows.append(node)
        if not has_next and end_cursor:
            raise PageError("terminal page returned a cursor", rows, pages)
        if has_next and not end_cursor:
            raise PageError("page claims another page without a cursor", rows, pages)
        if not has_next:
            return rows, pages, True
        cursor = end_cursor
        if pages >= max_pages:
            raise PageError("page limit reached", rows, pages)


def _compact(stamp: str) -> str:
    return "".join(character for character in str(stamp)
                   if character.isdigit() or character in "TZ")


def new_capture_id(observed_at: str) -> str:
    return "cap-" + _compact(observed_at) + "-" + secrets.token_hex(3)


def _row_checksum(row: dict) -> str:
    payload = {key: row.get(key) for key in (
        "account_id", "partnership_id", "capture_id", "observed_at", "source",
        "source_cutoff", "collection_start", "collection_end", "orders", "link_visits",
        "commission_amount", "commission_currency", "observation_state",
        "coverage_note")}
    return db.digest(db.canonical(payload))


def store_capture(conn: sqlite3.Connection, account_id: str, source: str,
                  rows: list) -> dict:
    """Insert one capture atomically; an exact replay is a no-op."""
    stored = skipped = 0
    with db.transaction(conn):
        for row in rows:
            row["account_id"] = account_id
            row["source"] = source
            row["checksum"] = _row_checksum(row)
            existing = conn.execute(
                "SELECT checksum FROM aff_snapshots"
                " WHERE account_id=? AND partnership_id=? AND source=? AND capture_id=?",
                (account_id, row["partnership_id"], source, row["capture_id"])).fetchone()
            if existing is not None:
                if existing["checksum"] != row["checksum"]:
                    raise AffError(
                        "capture_conflict",
                        "capture " + row["capture_id"] + " for partnership "
                        + row["partnership_id"] + " was already stored with different data",
                        step="store", exit_code=1)
                skipped += 1
                continue
            conn.execute(
                "INSERT INTO aff_snapshots(account_id, partnership_id, capture_id,"
                " observed_at, source, source_cutoff, collection_start, collection_end,"
                " orders, link_visits, commission_amount, commission_currency,"
                " observation_state, coverage_note, raw_json, checksum)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (account_id, row["partnership_id"], row["capture_id"],
                 row["observed_at"], source, row.get("source_cutoff"),
                 row.get("collection_start"), row.get("collection_end"),
                 row.get("orders"), row.get("link_visits"),
                 row.get("commission_amount"), row.get("commission_currency") or "",
                 row["observation_state"], row.get("coverage_note") or "",
                 row.get("raw_json") or "", row["checksum"]))
            stored += 1
    return {"stored": stored, "skipped": skipped}


def set_watermark(conn: sqlite3.Connection, scope: str, report_type: str,
                  state: str, complete_at=None, attempt_at=None) -> dict:
    """Advance last_complete_date only for a verified complete capture.

    ``state`` describes the latest attempt; ``complete_at`` is only supplied
    from a capture that terminated on a verified terminal page, so an older
    complete point survives a newer partial attempt.
    """
    existing = conn.execute(
        "SELECT * FROM report_watermarks WHERE tool='aff_harvest'"
        " AND scope=? AND report_type=?", (scope, report_type)).fetchone()
    last = existing["last_complete_date"] if existing else None
    if complete_at and (last is None or complete_at >= last):
        last = complete_at
    attempt = attempt_at or db.now_iso()
    with db.transaction(conn):
        conn.execute(
            "INSERT INTO report_watermarks(tool, scope, report_type,"
            " last_complete_date, last_attempt_at, state) VALUES('aff_harvest',?,?,?,?,?)"
            " ON CONFLICT(tool, scope, report_type) DO UPDATE SET"
            " last_complete_date=excluded.last_complete_date,"
            " last_attempt_at=excluded.last_attempt_at, state=excluded.state",
            (scope, report_type, last, attempt, state))
    return {"scope": scope, "report_type": report_type, "state": state,
            "last_complete_date": last, "last_attempt_at": attempt}


def fetch_analytics_page(client, page_size):
    def fetch(cursor):
        data = client.graphql("PartnershipsAnalyticsQuery", ANALYTICS_QUERY,
                              {"first": page_size, "after": cursor})
        return (data or {}).get("partnershipsForPayouts")
    return fetch


def _capture_rows(nodes, capture_id, observed_at, collection_start, collection_end,
                  state, note, scope):
    rows = []
    for node in nodes:
        item = _node_row(node)
        if not item["partnership_id"]:
            continue
        row_state = state
        row_note = note
        if state == "complete" and not item["row_complete"]:
            row_state = "partial"
            row_note = item["note"]
        rows.append({
            "partnership_id": item["partnership_id"],
            "capture_id": capture_id,
            "observed_at": observed_at,
            "source_cutoff": None,
            "collection_start": collection_start,
            "collection_end": collection_end,
            "orders": item["orders"],
            "link_visits": item["link_visits"],
            "commission_amount": item["commission_amount"],
            "commission_currency": item["commission_currency"],
            "observation_state": row_state,
            "coverage_note": row_note,
            "raw_json": db.canonical({"scope": scope, "node": node})[:20000],
        })
    return rows


def flatten_money(prefix, value, output):
    if isinstance(value, dict):
        if "amount" in value or "displayValue" in value:
            output.append((prefix, value))
            return
        for key, item in value.items():
            flatten_money(prefix + "." + str(key), item, output)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            flatten_money(prefix + "[" + str(index) + "]", item, output)


def store_payouts(conn: sqlite3.Connection, account_id: str, payload: dict,
                  observed_at: str) -> dict:
    """Account-level totals only; there is no reliable partnership breakdown."""
    if not isinstance(payload, dict):
        return {"rows": 0, "groups": []}
    found = []
    for key in ("payouts", "manualPayouts"):
        flatten_money(key, payload.get(key), found)
    groups = []
    with db.transaction(conn):
        for path, money in found:
            currency = str(money.get("currency") or "")
            amount = minor_units(money.get("amount", money.get("displayValue")), currency)
            payout_id = account_id + ":" + path
            conn.execute(
                "INSERT INTO payouts(payout_id, account_id, amount, currency, status,"
                " paid_at, observed_at) VALUES(?,?,?,?,?,?,?)"
                " ON CONFLICT(payout_id) DO UPDATE SET amount=excluded.amount,"
                " currency=excluded.currency, status=excluded.status,"
                " paid_at=excluded.paid_at, observed_at=excluded.observed_at",
                (payout_id, account_id, amount, currency, path, None, observed_at))
            groups.append({"payout_id": payout_id, "status": path,
                           "amount": amount, "currency": currency})
    return {"rows": len(groups), "groups": groups}


def resolve_account(catalog: sqlite3.Connection, value) -> dict:
    text = str(value).strip()
    row = None
    if text.isdigit():
        row = catalog.execute(
            "SELECT id, identity_id, profile_id, handle FROM creators"
            " WHERE identity_id=?", (int(text),)).fetchone()
    if row is None:
        row = catalog.execute(
            "SELECT id, identity_id, profile_id, handle FROM creators WHERE id=?",
            (text,)).fetchone()
    if row is None:
        raise AffError("account", "No creator matches account " + text, exit_code=2)
    return dict(row)


def all_accounts(catalog: sqlite3.Connection) -> list:
    return [dict(row) for row in catalog.execute(
        "SELECT id, identity_id, profile_id, handle FROM creators"
        " WHERE identity_id IS NOT NULL ORDER BY identity_id").fetchall()]


def _page_error_exit(error: PageError):
    reason = getattr(error.cause, "reason", "")
    if reason == "auth_expired":
        return AffError("auth_expired", "The Collabs session is no longer valid.",
                        step="fetch", exit_code=2)
    if reason in ("unauthorized", "quota"):
        return AffError("rate_limited", "Collabs refused the read: " + reason,
                        step="fetch", exit_code=2)
    if reason in ("network", "transient"):
        return AffError("network", "Collabs transport failed during pagination.",
                        step="fetch", exit_code=2)
    return AffError("graphql", "Analytics query failed: " + reason, step="fetch",
                    exit_code=1)


def run_account(conn: sqlite3.Connection, creator: dict, client, *,
                now: str | None = None, capture_id: str | None = None,
                observed_at: str | None = None, page_size: int = 100,
                collection_start: str | None = None,
                collection_end: str | None = None,
                source: str = "collabs_api") -> dict:
    account_id = str(creator["id"])
    attempt_at = now or db.now_iso()
    observed_at = observed_at or attempt_at
    capture_id = capture_id or new_capture_id(observed_at)
    started = collection_start or attempt_at
    error = None
    nodes, pages, terminal = [], 0, False
    try:
        nodes, pages, terminal = collect_analytics(
            fetch_analytics_page(client, page_size), page_size)
    except PageError as exc:
        error = exc
        nodes, pages = exc.rows, exc.pages
    finished = collection_end or db.now_iso()
    scope = {"query": "PartnershipsAnalyticsQuery", "first": page_size}
    failure_state = "failed" if (error is not None and error.cause is not None) else "partial"
    rows = _capture_rows(nodes, capture_id, observed_at, started, finished,
                         "complete" if terminal else failure_state,
                         error.note if error else "", scope)
    capture_state = "complete" if terminal and all(
        row["observation_state"] == "complete" for row in rows) else failure_state
    stored = store_capture(conn, account_id, source, rows) if rows else {
        "stored": 0, "skipped": 0}
    if capture_state == "complete":
        watermark = set_watermark(conn, account_id, "collabs_analytics", "complete",
                                  complete_at=observed_at, attempt_at=attempt_at)
    else:
        watermark = set_watermark(conn, account_id, "collabs_analytics", capture_state,
                                  attempt_at=attempt_at)

    payouts = {"state": "not_attempted", "rows": 0}
    try:
        payload = client.graphql("Payouts", PAYOUTS_QUERY)
        stored_payouts = store_payouts(conn, account_id, payload or {}, observed_at)
        payouts = {"state": "complete", **stored_payouts}
        set_watermark(conn, account_id, "collabs_payouts", "complete",
                      complete_at=observed_at, attempt_at=attempt_at)
    except Exception as exc:  # noqa: BLE001 - analytics stays usable without cash data
        reason = getattr(exc, "reason", type(exc).__name__)
        payouts = {"state": "failed", "reason": str(reason)[:80], "rows": 0}
        set_watermark(conn, account_id, "collabs_payouts", "failed",
                      attempt_at=attempt_at)

    result = {
        "account": account_id, "identity_id": creator.get("identity_id"),
        "capture_id": capture_id, "observed_at": observed_at,
        "collection_start": collection_start, "collection_end": collection_end,
        "observation_state": capture_state, "terminal_page": bool(terminal),
        "pages": pages, "partnerships": len(rows),
        "stored": stored["stored"], "skipped": stored["skipped"],
        "coverage_note": error.note if error else "",
        "watermark": watermark, "payouts": payouts,
    }
    if error is not None and error.cause is not None:
        raise _page_error_exit(error)
    return result


def _require(payload: dict, key: str, where: str):
    if key not in payload:
        raise AffError("contract", where + " is missing " + key, exit_code=1)
    return payload[key]


def _validate_time(value, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AffError("contract", where + " must be a non-empty ISO timestamp",
                       exit_code=1)
    if db.parse_iso(value) is None:
        raise AffError("contract", where + " is not an ISO timestamp", exit_code=1)
    return value.strip()


def _capture_row(capture: dict, index: int, payload: dict) -> dict:
    where = "captures[" + str(index) + "]"
    for key in ("capture_id", "observed_at", "collection_start", "collection_end",
                "observation_state", "orders", "link_visits", "commission_amount"):
        _require(capture, key, where)
    capture_id = str(capture["capture_id"]).strip()
    if not capture_id:
        raise AffError("contract", where + ".capture_id is empty", exit_code=1)
    observed_at = _validate_time(capture["observed_at"], where + ".observed_at")
    collection_start = _validate_time(capture["collection_start"],
                                      where + ".collection_start")
    collection_end = _validate_time(capture["collection_end"], where + ".collection_end")
    state = str(capture["observation_state"])
    if state not in config.CAPTURE_STATES:
        raise AffError("contract", where + ".observation_state is not allowed",
                       exit_code=1)
    partnership_id = str(capture.get("partnership_id")
                         or payload.get("partnership_id") or "").strip()
    if not partnership_id:
        raise AffError("contract", where + " has no partnership_id", exit_code=1)
    orders = capture["orders"]
    link_visits = capture["link_visits"]
    amount = capture["commission_amount"]
    for name, value in (("orders", orders), ("link_visits", link_visits),
                        ("commission_amount", amount)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
            raise AffError("contract", where + "." + name + " must be an integer or null",
                           exit_code=1)
    currency = str(capture.get("commission_currency")
                   or payload.get("currency") or "")
    if amount is not None and not currency:
        raise AffError("contract", where + " has a commission but no currency",
                       exit_code=1)
    source_cutoff = capture.get("source_cutoff")
    if source_cutoff is not None:
        source_cutoff = _validate_time(source_cutoff, where + ".source_cutoff")
    scope = payload.get("scope") or {}
    raw = {"scope": scope, "capture": capture}
    if capture.get("reset") is True:
        raw["reset"] = True
    return {
        "partnership_id": partnership_id,
        "capture_id": capture_id,
        "observed_at": observed_at,
        "source_cutoff": source_cutoff,
        "collection_start": collection_start,
        "collection_end": collection_end,
        "orders": orders,
        "link_visits": link_visits,
        "commission_amount": amount,
        "commission_currency": currency,
        "observation_state": state,
        "coverage_note": str(capture.get("coverage_note") or "")[:400],
        "raw_json": db.canonical(raw)[:20000],
    }


def import_file(conn: sqlite3.Connection, catalog: sqlite3.Connection, path,
                now: str | None = None) -> dict:
    """Ingest a report file through the same capture contract as the API."""
    try:
        with open(path, encoding="utf-8-sig") as stream:
            payload = json.load(stream)
    except (OSError, ValueError) as exc:
        raise AffError("contract", "Cannot read the report file: " + type(exc).__name__,
                       exit_code=1) from None
    if not isinstance(payload, dict):
        raise AffError("contract", "The report file is not an object", exit_code=1)
    if payload.get("contract") != "vela.aff.capture.v1":
        raise AffError("contract", "The report contract is not vela.aff.capture.v1",
                       exit_code=1)
    account = resolve_account(catalog, _require(payload, "account", "report"))
    source = str(_require(payload, "source", "report")).strip()
    if not source:
        raise AffError("contract", "report.source is empty", exit_code=1)
    if source == "collabs_api":
        raise AffError(
            "source_reserved",
            "A file import cannot claim source collabs_api; use the live harvest"
            " or set source='fixture:<name>' (fixtures are excluded from P&L).",
            exit_code=2)
    captures = _require(payload, "captures", "report")
    if not isinstance(captures, list) or not captures:
        raise AffError("contract", "report.captures must be a non-empty list",
                       exit_code=1)
    rows = [_capture_row(capture, index, payload)
            for index, capture in enumerate(captures)]
    grouped = {}
    for row in rows:
        grouped.setdefault(row["capture_id"], []).append(row)
    stored = skipped = 0
    for capture_rows in grouped.values():
        result = store_capture(conn, account["id"], source, capture_rows)
        stored += result["stored"]
        skipped += result["skipped"]
    report_type = "collabs_analytics" if source == "collabs_api" else "file:" + source
    latest = max(rows, key=lambda row: (
        row["observed_at"], row["observation_state"] == "complete"))
    complete = [row["observed_at"] for row in rows if row["observation_state"] == "complete"]
    if latest["observation_state"] == "complete":
        watermark = set_watermark(conn, account["id"], report_type, "complete",
                                  complete_at=max(complete), attempt_at=now)
    else:
        watermark = set_watermark(conn, account["id"], report_type,
                                  latest["observation_state"],
                                  complete_at=max(complete) if complete else None,
                                  attempt_at=now)
    return {"account": account["id"], "identity_id": account["identity_id"],
            "source": source, "captures": len(grouped), "rows": len(rows),
            "stored": stored, "skipped": skipped, "watermark": watermark}


def status(conn: sqlite3.Connection) -> dict:
    snapshots = {row["observation_state"]: row[1] for row in conn.execute(
        "SELECT observation_state, count(*) FROM aff_snapshots GROUP BY observation_state")}
    watermarks = [dict(row) for row in conn.execute(
        "SELECT * FROM report_watermarks WHERE tool='aff_harvest'"
        " ORDER BY scope, report_type")]
    accounts = [dict(row) for row in conn.execute(
        "SELECT account_id, count(*) AS captures, max(observed_at) AS observed_at"
        " FROM aff_snapshots GROUP BY account_id ORDER BY account_id")]
    return {
        "offers": conn.execute("SELECT count(*) FROM offers").fetchone()[0],
        "snapshots": sum(snapshots.values()),
        "snapshot_states": snapshots,
        "payouts": conn.execute("SELECT count(*) FROM payouts").fetchone()[0],
        "watermarks": watermarks,
        "accounts": accounts,
    }
