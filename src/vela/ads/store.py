"""Local ads database: schema, connection and run logging.

The ads database is separate from the catalog database so that high volume
daily metrics never contend with the apply pipeline. Every enumerated state is
constrained, because a typo in a coverage or observation state would silently
turn missing data into zero.

Schema v2 changes from v1: customer plus campaign identity for campaign_state,
nullable run exit for unfinished runs, constrained states, report_watermarks.
The upgrade path refuses to drop tables that already hold rows.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PATH = ROOT / ".local" / "vela-ads.sqlite3"
SCHEMA_VERSION = 6

NOW = "(strftime('%Y-%m-%dT%H:%M:%fZ','now'))"

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS offers (
        id TEXT PRIMARY KEY,
        partnership_id TEXT NOT NULL UNIQUE,
        creator_id TEXT NOT NULL,
        brand_id TEXT NOT NULL,
        brand_name TEXT NOT NULL DEFAULT '',
        store_id TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','inactive')),
        created_at TEXT NOT NULL DEFAULT """ + NOW + """)""",

    """CREATE TABLE IF NOT EXISTS offer_versions (
        id TEXT PRIMARY KEY,
        offer_id TEXT NOT NULL REFERENCES offers(id),
        link TEXT NOT NULL DEFAULT '',
        link_state TEXT NOT NULL DEFAULT 'unconfirmed'
            CHECK(link_state IN ('unconfirmed','confirmed','retained','stale','failed_sync','no_link')),
        link_observed_at TEXT,
        currency TEXT NOT NULL DEFAULT '',
        holding_days INTEGER,
        commission_json TEXT NOT NULL DEFAULT '[]',
        checksum TEXT NOT NULL,
        effective_from TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT """ + NOW + """)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS offer_versions_checksum"
    " ON offer_versions(offer_id, checksum)",

    """CREATE TABLE IF NOT EXISTS link_observations (
        id INTEGER PRIMARY KEY,
        offer_id TEXT NOT NULL REFERENCES offers(id),
        observed_at TEXT NOT NULL,
        state TEXT NOT NULL,
        deliberate INTEGER NOT NULL DEFAULT 0,
        http_status INTEGER,
        final_host TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL DEFAULT '')""",

    """CREATE TABLE IF NOT EXISTS launch_approvals (
        id TEXT PRIMARY KEY,
        offer_version_id TEXT NOT NULL REFERENCES offer_versions(id),
        customer_id TEXT NOT NULL,
        environment TEXT NOT NULL DEFAULT 'production'
            CHECK(environment IN ('production','test')),
        market TEXT NOT NULL,
        language TEXT NOT NULL,
        destination_url TEXT NOT NULL,
        daily_cap_native INTEGER NOT NULL,
        currency TEXT NOT NULL,
        bid_cap_native INTEGER NOT NULL,
        bid_cap_brand INTEGER NOT NULL DEFAULT 0,
        total_cap_vnd INTEGER NOT NULL,
        start_date TEXT NOT NULL,
        end_date TEXT NOT NULL,
        approved_by TEXT NOT NULL,
        approved_at TEXT NOT NULL,
        expires_at TEXT,
        terms_ref TEXT NOT NULL DEFAULT '',
        state TEXT NOT NULL DEFAULT 'active' CHECK(state IN ('active','expired','revoked')))""",
    "CREATE UNIQUE INDEX IF NOT EXISTS launch_approvals_one_active"
    " ON launch_approvals(offer_version_id, customer_id, environment)"
    " WHERE state='active'",

    """CREATE TABLE IF NOT EXISTS campaign_bindings (
        id INTEGER PRIMARY KEY,
        customer_id TEXT NOT NULL,
        campaign_id TEXT NOT NULL,
        offer_version_id TEXT NOT NULL REFERENCES offer_versions(id),
        experiment TEXT NOT NULL DEFAULT '',
        effective_from TEXT NOT NULL,
        effective_to TEXT)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS binding_active_campaign"
    " ON campaign_bindings(customer_id, campaign_id) WHERE effective_to IS NULL",
    "CREATE UNIQUE INDEX IF NOT EXISTS binding_active_offer"
    " ON campaign_bindings(offer_version_id) WHERE effective_to IS NULL",

    """CREATE TABLE IF NOT EXISTS deployment_intents (
        intent_key TEXT PRIMARY KEY,
        customer_id TEXT NOT NULL,
        environment TEXT NOT NULL,
        experiment TEXT NOT NULL DEFAULT '',
        blueprint_checksum TEXT NOT NULL,
        request_id TEXT NOT NULL DEFAULT '',
        state TEXT NOT NULL DEFAULT 'pending'
            CHECK(state IN ('pending','committed','unknown','abandoned')),
        created_at TEXT NOT NULL DEFAULT """ + NOW + """,
        resolved_at TEXT)""",

    """CREATE TABLE IF NOT EXISTS ads_cost_daily (
        customer_id TEXT NOT NULL,
        campaign_id TEXT NOT NULL,
        date TEXT NOT NULL,
        currency TEXT NOT NULL,
        impressions INTEGER NOT NULL DEFAULT 0,
        clicks INTEGER NOT NULL DEFAULT 0,
        cost_micros INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (customer_id, campaign_id, date))""",

    """CREATE TABLE IF NOT EXISTS report_coverage (
        customer_id TEXT NOT NULL,
        campaign_id TEXT NOT NULL DEFAULT '*',
        date TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('complete','partial','missing','failed')),
        query_id TEXT NOT NULL DEFAULT '',
        checked_at TEXT NOT NULL,
        PRIMARY KEY (customer_id, campaign_id, date))""",

    """CREATE TABLE IF NOT EXISTS report_watermarks (
        tool TEXT NOT NULL,
        scope TEXT NOT NULL DEFAULT '',
        report_type TEXT NOT NULL DEFAULT 'default',
        last_complete_date TEXT,
        last_attempt_at TEXT,
        state TEXT NOT NULL DEFAULT 'unknown'
            CHECK(state IN ('unknown','complete','partial','failed')),
        PRIMARY KEY (tool, scope, report_type))""",

    """CREATE TABLE IF NOT EXISTS aff_snapshots (
        id INTEGER PRIMARY KEY,
        account_id TEXT NOT NULL,
        partnership_id TEXT NOT NULL,
        capture_id TEXT NOT NULL,
        observed_at TEXT NOT NULL,
        source TEXT NOT NULL,
        source_cutoff TEXT,
        collection_start TEXT,
        collection_end TEXT,
        orders INTEGER,
        link_visits INTEGER,
        commission_amount INTEGER,
        commission_currency TEXT NOT NULL DEFAULT '',
        observation_state TEXT NOT NULL
            CHECK(observation_state IN ('complete','partial','failed')),
        coverage_note TEXT NOT NULL DEFAULT '',
        raw_json TEXT NOT NULL DEFAULT '',
        checksum TEXT NOT NULL)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS aff_snapshots_capture"
    " ON aff_snapshots(account_id, partnership_id, source, capture_id)",

    """CREATE TABLE IF NOT EXISTS offer_periods (
        id INTEGER PRIMARY KEY,
        offer_id TEXT NOT NULL REFERENCES offers(id),
        start_at TEXT NOT NULL,
        end_at TEXT NOT NULL,
        orders_delta INTEGER,
        commission_delta INTEGER,
        corrections INTEGER NOT NULL DEFAULT 0,
        resets INTEGER NOT NULL DEFAULT 0,
        coverage TEXT NOT NULL DEFAULT 'unknown'
            CHECK(coverage IN ('unknown','complete','partial','missing','failed')),
        method TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT """ + NOW + """)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS offer_periods_unique"
    " ON offer_periods(offer_id, start_at, end_at)",

    """CREATE TABLE IF NOT EXISTS payouts (
        payout_id TEXT PRIMARY KEY,
        account_id TEXT NOT NULL DEFAULT '',
        amount INTEGER,
        currency TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT '',
        paid_at TEXT,
        observed_at TEXT NOT NULL)""",

    """CREATE TABLE IF NOT EXISTS offer_performance (
        id INTEGER PRIMARY KEY,
        offer_id TEXT NOT NULL REFERENCES offers(id),
        period_start TEXT NOT NULL,
        period_end TEXT NOT NULL,
        spend_vnd INTEGER,
        clicks INTEGER,
        orders INTEGER,
        earned INTEGER,
        pending INTEGER,
        settled INTEGER,
        cash INTEGER,
        coverage TEXT NOT NULL DEFAULT 'unknown'
            CHECK(coverage IN ('unknown','complete','partial','missing','failed')),
        maturity TEXT NOT NULL DEFAULT 'unknown',
        traffic_scope TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT """ + NOW + """)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS offer_performance_unique"
    " ON offer_performance(offer_id, period_start, period_end)",

    """CREATE TABLE IF NOT EXISTS keyword_sets (
        id TEXT PRIMARY KEY,
        offer_id TEXT NOT NULL REFERENCES offers(id),
        market TEXT NOT NULL,
        language TEXT NOT NULL,
        source TEXT NOT NULL,
        metric_type TEXT NOT NULL DEFAULT 'unknown',
        payload_json TEXT NOT NULL,
        checksum TEXT NOT NULL,
        fetched_at TEXT NOT NULL)""",

    """CREATE TABLE IF NOT EXISTS blueprints (
        blueprint_id TEXT PRIMARY KEY,
        offer_id TEXT NOT NULL REFERENCES offers(id),
        version INTEGER NOT NULL,
        payload_json TEXT NOT NULL,
        checksum TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT """ + NOW + """)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS blueprints_version"
    " ON blueprints(offer_id, version)",

    """CREATE TABLE IF NOT EXISTS deployments (
        intent_key TEXT PRIMARY KEY REFERENCES deployment_intents(intent_key),
        customer_id TEXT NOT NULL,
        campaign_id TEXT NOT NULL,
        resource_names_json TEXT NOT NULL DEFAULT '{}',
        state TEXT NOT NULL DEFAULT 'staged'
            CHECK(state IN ('staged','enabled','paused','killed','archived')),
        created_at TEXT NOT NULL DEFAULT """ + NOW + """,
        updated_at TEXT)""",

    """CREATE TABLE IF NOT EXISTS campaign_state (
        customer_id TEXT NOT NULL,
        campaign_id TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT '',
        budget_micros INTEGER,
        bid_micros INTEGER,
        start_date TEXT,
        end_date TEXT,
        checked_at TEXT NOT NULL,
        ad_strength TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (customer_id, campaign_id))""",

    """CREATE TABLE IF NOT EXISTS actions (
        id INTEGER PRIMARY KEY,
        idempotency_key TEXT NOT NULL UNIQUE,
        kind TEXT NOT NULL,
        target TEXT NOT NULL,
        input_ref TEXT NOT NULL DEFAULT '',
        before_json TEXT NOT NULL DEFAULT '{}',
        after_json TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'proposed'
            CHECK(status IN ('proposed','applied','verified','failed','expired')),
        expires_at TEXT,
        created_at TEXT NOT NULL DEFAULT """ + NOW + """,
        applied_at TEXT,
        verified_at TEXT)""",

    """CREATE TABLE IF NOT EXISTS envelopes (
        id TEXT PRIMARY KEY,
        currency TEXT NOT NULL,
        daily_cap_native INTEGER NOT NULL,
        fx_rate REAL NOT NULL,
        fx_as_of TEXT NOT NULL,
        total_cap_vnd INTEGER NOT NULL,
        tolerated_loss_vnd INTEGER NOT NULL DEFAULT 0,
        effective_from TEXT NOT NULL,
        effective_to TEXT,
        approved_by TEXT NOT NULL DEFAULT '')""",

    """CREATE TABLE IF NOT EXISTS guard_events (
        id INTEGER PRIMARY KEY,
        at TEXT NOT NULL,
        kind TEXT NOT NULL,
        spend_native INTEGER,
        spend_vnd INTEGER,
        cap_native INTEGER,
        action TEXT NOT NULL DEFAULT '',
        verified INTEGER NOT NULL DEFAULT 0,
        reason TEXT NOT NULL DEFAULT '')""",

    """CREATE TABLE IF NOT EXISTS fx_rates (
        id INTEGER PRIMARY KEY,
        base TEXT NOT NULL,
        quote TEXT NOT NULL,
        rate REAL NOT NULL,
        source TEXT NOT NULL,
        as_of TEXT NOT NULL)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS fx_rates_unique"
    " ON fx_rates(base, quote, as_of, source)",

    """CREATE TABLE IF NOT EXISTS copy_cache (
        brand_key TEXT NOT NULL,
        page_hash TEXT NOT NULL,
        provider TEXT NOT NULL,
        model TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY (brand_key, page_hash, provider))""",

    """CREATE TABLE IF NOT EXISTS runs (
        id INTEGER PRIMARY KEY,
        tool TEXT NOT NULL,
        scope TEXT NOT NULL DEFAULT '',
        exit INTEGER,
        summary_json TEXT NOT NULL DEFAULT '{}',
        started_at TEXT NOT NULL,
        finished_at TEXT)""",
)


def connect(path: Path | str = DEFAULT_PATH, init: bool = False) -> sqlite3.Connection:
    path = Path(path)
    if not init and not path.is_file():
        raise ValueError("Ads database unavailable. Run init first.")
    if init:
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=15, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        if init:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA busy_timeout=5000")
            with db:
                db.execute("BEGIN IMMEDIATE")
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version > SCHEMA_VERSION:
                    raise ValueError("ads database schema " + str(version)
                                     + " is newer than this client (" + str(SCHEMA_VERSION) + ")")
                if 0 < version < 3:
                    _reset_if_empty(db)
                elif version == 3:
                    _upgrade_v3_to_v4(db)
                elif version == 4:
                    _upgrade_v4_to_v5(db)
                elif version == 5:
                    _upgrade_v5_to_v6(db)
                for statement in SCHEMA:
                    db.execute(statement)
                db.execute("PRAGMA user_version=" + str(SCHEMA_VERSION))
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version != SCHEMA_VERSION:
            raise ValueError("Run init to create or upgrade the ads database.")
    except Exception:
        db.close()
        raise
    return db


def _upgrade_v3_to_v4(db: sqlite3.Connection) -> None:
    """Replace only the snapshot table; it is empty until P1 collects data."""
    rows = db.execute("SELECT count(*) FROM aff_snapshots").fetchone()[0]
    if rows:
        raise ValueError("ads database has " + str(rows) + " snapshot row(s);"
                         " back it up and migrate manually")
    db.execute("DROP TABLE aff_snapshots")


def _upgrade_v4_to_v5(db: sqlite3.Connection) -> None:
    """Add the measured Ad Strength column; existing rows keep an empty value."""
    columns = {row[1] for row in db.execute("PRAGMA table_info(campaign_state)")}
    if "ad_strength" not in columns:
        db.execute("ALTER TABLE campaign_state ADD COLUMN ad_strength TEXT NOT NULL DEFAULT ''")


def _upgrade_v5_to_v6(db: sqlite3.Connection) -> None:
    """Add the brand bid cap; existing approvals keep the generic cap only."""
    columns = {row[1] for row in db.execute("PRAGMA table_info(launch_approvals)")}
    if "bid_cap_brand" not in columns:
        db.execute("ALTER TABLE launch_approvals ADD COLUMN bid_cap_brand INTEGER"
                   " NOT NULL DEFAULT 0")


def _reset_if_empty(db: sqlite3.Connection) -> None:
    """Rebuild every table so an upgraded database matches a fresh install.

    A partial rebuild is what produced two different schemas both labelled
    version 2, so the upgrade is all-or-nothing and refuses to drop rows.
    """
    tables = [row[0] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    for table in tables:
        rows = db.execute("SELECT count(*) FROM " + table).fetchone()[0]
        if rows:
            raise ValueError("ads database has " + str(rows) + " row(s) in " + table
                             + "; back it up and migrate manually")
    for table in tables:
        db.execute("DROP TABLE " + table)


def _now() -> str:
    stamp = datetime.now(timezone.utc)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S") + "." + f"{stamp.microsecond // 1000:03d}Z"


def canonical(value) -> str:
    """Stable JSON for checksums: sorted keys, compact separators."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def start_run(db: sqlite3.Connection, tool: str, scope: str = "") -> int:
    cursor = db.execute(
        "INSERT INTO runs(tool, scope, started_at) VALUES(?,?,?)",
        (tool, scope, _now()),
    )
    return int(cursor.lastrowid)


def log_run(db: sqlite3.Connection, tool: str, scope: str, exit_code: int,
            summary=None, started_at: str | None = None) -> int:
    """Record one completed invocation in a single statement."""
    cursor = db.execute(
        "INSERT INTO runs(tool, scope, exit, summary_json, started_at, finished_at)"
        " VALUES(?,?,?,?,?,?)",
        (tool, scope, int(exit_code), json.dumps(summary or {}, ensure_ascii=False),
         started_at or _now(), _now()),
    )
    return int(cursor.lastrowid)


def finish_run(db: sqlite3.Connection, run_id: int, exit_code: int, summary=None) -> None:
    db.execute(
        "UPDATE runs SET exit=?, finished_at=?, summary_json=? WHERE id=?",
        (int(exit_code), _now(), json.dumps(summary or {}, ensure_ascii=False), int(run_id)),
    )


def read_copy_cache(db: sqlite3.Connection, brand_key: str, page_hash: str,
                    provider: str) -> dict | None:
    row = db.execute(
        "SELECT * FROM copy_cache WHERE brand_key=? AND page_hash=? AND provider=?",
        (str(brand_key), str(page_hash), str(provider))).fetchone()
    if row is None:
        return None
    item = dict(row)
    try:
        item["payload"] = json.loads(item.get("payload_json") or "{}")
    except ValueError:
        return None
    return item


def write_copy_cache(db: sqlite3.Connection, brand_key: str, page_hash: str,
                     provider: str, model: str, payload, now: str) -> None:
    db.execute(
        "INSERT INTO copy_cache(brand_key, page_hash, provider, model, payload_json,"
        " created_at) VALUES(?,?,?,?,?,?)"
        " ON CONFLICT(brand_key, page_hash, provider) DO UPDATE SET"
        " model=excluded.model, payload_json=excluded.payload_json,"
        " created_at=excluded.created_at",
        (str(brand_key), str(page_hash), str(provider), str(model),
         canonical(payload), str(now)))


def counts(path: Path | str = DEFAULT_PATH) -> dict:
    with connect(path) as db:
        tables = [
            row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
        ]
        return {
            "tables": len(tables),
            "schema_version": db.execute("PRAGMA user_version").fetchone()[0],
            "offers": db.execute("SELECT count(*) FROM offers").fetchone()[0],
            "runs": db.execute("SELECT count(*) FROM runs").fetchone()[0],
        }
