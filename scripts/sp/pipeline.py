"""Run the deterministic Shopify/Collabs pipeline without a language model.

The runner advances one identity as far as the step tools allow. Failures are
reduced to one incident file per identity; the runner continues with the rest.
"""

from contextlib import closing
import re
import time

from check_connections import CheckFailed

from . import steps
from .config import NEXT_ACTION
from .state import (
    Blocked, clear_incident, connect_db, status, write_incident, write_log,
)

DONE = "waiting_social"
TRANSIENT_REASONS = {"gpm_unavailable"}


def classify(error):
    message = str(error)
    if re.search(r"connection (?:check|needs to be verified)|checking the connection", message, re.I):
        return "bot_check"
    if re.search(r"GPM|CDP|proxy|tunnel|10013|timeout|timed out", message, re.I):
        return "gpm_unavailable"
    if re.search(r"Several|multiple|ambiguous", message, re.I):
        return "tabs_ambiguous"
    if re.search(r"account form|Create account|Shopify account", message, re.I):
        return "account_pending" if "pending" in message.lower() else "account_form_missing"
    if re.search(r"Collabs|social screen", message, re.I):
        return "collabs_state"
    if re.search(r"email|verification", message, re.I):
        return "email_state"
    return "unexpected"


def plan(row):
    steps_ = []
    if not row["profile_ready"]:
        steps_.append("prepare")
    if row["shopify"] == "account_click_pending":
        steps_.extend(["reconcile-account", "retry-account"])
    elif row["shopify"] == "trial_click_pending":
        steps_.append("retry-trial")
    elif row["shopify"] != "verified":
        steps_.append("advance-signup")
    if row["shopify"] == "email_found":
        steps_.append("verify-email")
    if row["collabs"] != DONE:
        steps_.append("collabs")
    return steps_


def _emit(events, identity_id, step, state, detail=None, seconds=None, quiet=False):
    event = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "identity_id": identity_id,
        "step": step,
        "status": state,
    }
    if detail:
        event["detail"] = detail
    if seconds is not None:
        event["seconds"] = round(seconds, 1)
    if events is not None:
        events.append(event)
    if not quiet:
        suffix = f" ({detail})" if detail else ""
        print(f"{identity_id:04d} {step}: {state}{suffix}", flush=True)


def run_identity(db, identity_id, seconds=120, create_account=True, dry_run=False, events=None, quiet=False):
    row = status(db, identity_id)
    if row["collabs"] == DONE and row["shopify"] == "verified":
        _emit(events, identity_id, "run", "done", "waiting_social", quiet=quiet)
        return "done"
    if dry_run:
        planned = ",".join(plan(row)) or "nothing"
        _emit(events, identity_id, "run", "dry_run", planned, quiet=quiet)
        return f"dry_run:{planned}"
    if not row["profile_ready"]:
        started = time.monotonic()
        _emit(events, identity_id, "prepare", "start", quiet=quiet)
        steps.prepare_identity(db, identity_id)
        _emit(events, identity_id, "prepare", "ok", seconds=time.monotonic() - started, quiet=quiet)
        row = status(db, identity_id)

    for _ in range(3):
        if row["shopify"] == "account_click_pending":
            started = time.monotonic()
            _emit(events, identity_id, "reconcile-account", "start", quiet=quiet)
            steps.reconcile_account(db, identity_id)
            row = status(db, identity_id)
            if row["shopify"] == "account_click_pending":
                _emit(events, identity_id, "retry-account", "start", quiet=quiet)
                steps.retry_account(db, identity_id)
                row = status(db, identity_id)
            if row["shopify"] == "account_click_pending":
                raise Blocked(
                    "account_pending",
                    "Create account is still pending after a verified retry.",
                    "retry-account",
                )
            _emit(events, identity_id, "account", "ok", row["shopify"], time.monotonic() - started, quiet=quiet)
            continue

        if row["shopify"] == "trial_click_pending":
            started = time.monotonic()
            _emit(events, identity_id, "retry-trial", "start", quiet=quiet)
            steps.retry_trial(db, identity_id)
            row = status(db, identity_id)
            _emit(events, identity_id, "retry-trial", "ok", row["shopify"], time.monotonic() - started, quiet=quiet)
            if row["shopify"] == "trial_click_pending":
                raise Blocked(
                    "trial_unconfirmed",
                    "The trial click is still unconfirmed after a reconciled retry.",
                    "retry-trial",
                )
            continue

        if row["shopify"] != "verified":
            started = time.monotonic()
            _emit(events, identity_id, "advance-signup", "start", row["shopify"], quiet=quiet)
            try:
                steps.advance_signup(db, identity_id, seconds, create_account)
            except CheckFailed as error:
                if "Create account is still pending" in str(error):
                    _emit(events, identity_id, "advance-signup", "pending", "account", time.monotonic() - started, quiet=quiet)
                    row = status(db, identity_id)
                    continue
                raise
            row = status(db, identity_id)
            _emit(events, identity_id, "advance-signup", "ok", row["shopify"], time.monotonic() - started, quiet=quiet)
            if row["shopify"] == "account_click_pending":
                continue

            if row["shopify"] == "email_found":
                started = time.monotonic()
                _emit(events, identity_id, "verify-email", "start", quiet=quiet)
                steps.verify_email(db, identity_id)
                row = status(db, identity_id)
                _emit(events, identity_id, "verify-email", "ok", row["shopify"], time.monotonic() - started, quiet=quiet)

        if row["collabs"] != DONE:
            started = time.monotonic()
            _emit(events, identity_id, "collabs", "start", quiet=quiet)
            steps.run_collabs(db, identity_id)
            row = status(db, identity_id)
            _emit(events, identity_id, "collabs", "ok", row["collabs"], time.monotonic() - started, quiet=quiet)

        if row["collabs"] == DONE:
            break
        row = status(db, identity_id)

    if row["collabs"] != DONE:
        raise Blocked("collabs_state", "The Collabs social screen was not reached.", "collabs")
    clear_incident(identity_id)
    if row["shopify"] == "verified":
        return "done"
    if row["shopify"] == "email_verify_pending":
        return "waiting_social:email_pending"
    return f"waiting_social:{row['shopify']}"


def _summary(results, events, started_at, dry_run=False):
    ok = sum(1 for value in results.values() if value == "done" or value.startswith("waiting_social"))
    email_pending = [key for key, value in results.items() if "email_pending" in value]
    log_path = None if dry_run else write_log(events, started_at)
    return {
        "ok": ok,
        "total": len(results),
        "results": {str(key): value for key, value in results.items()},
        "email_pending": email_pending,
        "log": str(log_path) if log_path else None,
    }


def run_batch(identities, seconds=120, stop_on_error=False, dry_run=False, quiet=False, retry_transient=1):
    started_at = time.time()
    events = []
    results = {}
    with closing(connect_db()) as db:
        for identity_id in identities:
            for attempt in range(retry_transient + 1):
                try:
                    results[identity_id] = run_identity(
                        db, identity_id, seconds=seconds, dry_run=dry_run, events=events, quiet=quiet,
                    )
                    break
                except Blocked as error:
                    if error.reason in TRANSIENT_REASONS and attempt < retry_transient:
                        _emit(events, identity_id, "run", "retry", error.reason, quiet=quiet)
                        time.sleep(5)
                        continue
                    try:
                        payload = status(db, identity_id)
                    except CheckFailed:
                        payload = {}
                    write_incident(identity_id, error.step, error.reason, error, payload)
                    results[identity_id] = f"blocked:{error.reason}"
                    if stop_on_error:
                        return _summary(results, events, started_at, dry_run)
                    break
                except CheckFailed as error:
                    try:
                        payload = status(db, identity_id)
                    except CheckFailed:
                        payload = {}
                    reason = classify(error)
                    write_incident(identity_id, "run", reason, error, payload)
                    results[identity_id] = f"stopped:{reason}"
                    _emit(events, identity_id, "run", "stopped", reason, quiet=quiet)
                    if stop_on_error:
                        return _summary(results, events, started_at, dry_run)
                    break
                except Exception as error:  # noqa: BLE001 - one bad identity must not stop the batch
                    write_incident(identity_id, "run", "unexpected", error, {})
                    results[identity_id] = f"error:{type(error).__name__}"
                    _emit(events, identity_id, "run", "error", type(error).__name__, quiet=quiet)
                    if stop_on_error:
                        return _summary(results, events, started_at, dry_run)
                    break
    return _summary(results, events, started_at, dry_run)
