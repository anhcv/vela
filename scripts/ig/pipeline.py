"""Run the Instagram pipeline without a language model in the loop.

The runner only calls deterministic steps. When a step stops it writes one
incident file and moves to the next identity; an operator (or an agent) reads
the incident later instead of watching every screen. Up to three identities can
run in parallel, each with its own database connection and GPM profile lease.
"""

from contextlib import closing
import inspect
from queue import Empty, Queue
import json
from pathlib import Path
import random
import threading
import time

from check_connections import CheckFailed, load_config
from clonefbig_client import MAX_REPURCHASE, PurchaseFailed
from runtime_metrics import summarize, write_metrics
from runtime_pool import LockBusy, ProfileLease, between_identities, focus_waits, start_offset

from .buy import buy_identity
from .config import EVIDENCE_ROOT, INCIDENTS_DIR, LOGS_DIR, NEXT_ACTION
from .connect import connect_identity
from .import_cookies import import_identity
from .state import (
    Blocked, connect_db, ensure_run, load_store, retire_account, stage_rank, update_run,
)


STEPS = ("buy", "import", "connect")
RETIRING_REASONS = {
    "token_invalid", "account_suspended", "handle_mismatch", "account_missing", "login_challenge",
}
TRANSIENT_REASONS = {"network_timeout"}


def record_step_failure(db, identity_id, step, error):
    """Persist a stopped step so the next reader needs one file, not a transcript."""
    update_run(db, identity_id, stage="blocked", reason=getattr(error, "reason", "error"))
    return write_incident(identity_id, step, error, ensure_run(db, identity_id))


def parse_identities(text):
    values = []
    for chunk in str(text).split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            start, _, end = chunk.partition("-")
            values.extend(range(int(start), int(end) + 1))
        else:
            values.append(int(chunk))
    return sorted(set(values))


def latest_evidence(identity_id):
    folder = EVIDENCE_ROOT / f"{identity_id:04d}"
    if not folder.is_dir():
        return None
    files = sorted(folder.glob("*.png"), key=lambda path: path.stat().st_mtime)
    return files[-1] if files else None


def write_incident(identity_id, step, error, run=None):
    INCIDENTS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "identity_id": identity_id,
        "step": step,
        "reason": getattr(error, "reason", "unexpected"),
        "message": str(error)[:300],
        "stage": run["stage"] if run is not None else None,
        "handle": run["handle"] if run is not None else None,
        "evidence": str(latest_evidence(identity_id)) if latest_evidence(identity_id) else None,
        "next_action": NEXT_ACTION.get(getattr(error, "reason", "unexpected"), NEXT_ACTION["unexpected"]),
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    path = INCIDENTS_DIR / f"{identity_id:04d}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def clear_incident(identity_id):
    path = INCIDENTS_DIR / f"{identity_id:04d}.json"
    if path.exists():
        path.unlink()


def read_incident(identity_id):
    path = INCIDENTS_DIR / f"{identity_id:04d}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_log(events, started_at):
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S", time.localtime(started_at))
    path = LOGS_DIR / f"run-{stamp}.jsonl"
    with path.open("w", encoding="utf-8") as output:
        for event in events:
            output.write(json.dumps(event, ensure_ascii=False) + "\n")
    return path


def _emit(events, identity_id, step, status, detail=None, seconds=None, quiet=False):
    event = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "epoch": round(time.time(), 3),
        "identity_id": identity_id,
        "step": step,
        "status": status,
    }
    if detail:
        event["detail"] = detail
    if seconds is not None:
        event["seconds"] = round(seconds, 1)
    if events is not None:
        events.append(event)
    if not quiet:
        suffix = f" ({detail})" if detail else ""
        print(f"{identity_id:04d} {step}: {status}{suffix}", flush=True)


def _purchase(db, identity_id, max_repurchase, events, quiet):
    started = time.monotonic()
    _emit(events, identity_id, "buy", "start", quiet=quiet)
    try:
        account = buy_identity(db, identity_id, load_config(), max_repurchase)
    except PurchaseFailed as error:
        reason = "purchase_ambiguous" if error.ambiguous else "purchase_failed"
        raise Blocked(reason, str(error)) from None
    except CheckFailed as error:
        if "no confirmed result" in str(error):
            raise Blocked("purchase_ambiguous", str(error)) from None
        raise
    _emit(events, identity_id, "buy", "ok", account.get("handle"), time.monotonic() - started, quiet=quiet)
    return account


def _import_with_replacement(db, identity_id, account, max_repurchase, events, quiet):
    retried_same_token = False
    while True:
        started = time.monotonic()
        try:
            handle = import_identity(db, identity_id, account)
            _emit(events, identity_id, "import", "ok", f"@{handle}", time.monotonic() - started, quiet=quiet)
            return handle, account
        except Blocked as error:
            attempts = ensure_run(db, identity_id)["purchase_attempts"] or 0
            if error.reason == "token_invalid" and not retried_same_token:
                retried_same_token = True
                _emit(events, identity_id, "import", "retry", "same token", time.monotonic() - started, quiet=quiet)
                continue
            if error.reason in RETIRING_REASONS and attempts < max_repurchase + 1:
                _emit(events, identity_id, "import", "retry", f"new token after {error.reason}",
                      time.monotonic() - started, quiet=quiet)
                retire_account(db, identity_id, error.reason)
                update_run(db, identity_id, stage="not_started", handle=None, reason=None)
                account = _purchase(db, identity_id, max_repurchase, events, quiet)
                continue
            raise


def _connect_identity(db, identity_id, account, events):
    """Pass recovery events only when the real step (or a compatible fake) takes them."""
    try:
        takes_events = "events" in inspect.signature(connect_identity).parameters
    except (TypeError, ValueError):
        takes_events = False
    if takes_events:
        return connect_identity(db, identity_id, account, events=events)
    return connect_identity(db, identity_id, account)


def _connect_with_replacement(db, identity_id, account, max_repurchase, events, quiet):
    while True:
        started = time.monotonic()
        try:
            handle = _connect_identity(db, identity_id, account, events)
            _emit(events, identity_id, "connect", "ok", f"@{handle}", time.monotonic() - started, quiet=quiet)
            return handle
        except Blocked as error:
            attempts = ensure_run(db, identity_id)["purchase_attempts"] or 0
            if error.reason in RETIRING_REASONS and attempts < max_repurchase + 1:
                _emit(events, identity_id, "connect", "retry", f"new token after {error.reason}",
                      time.monotonic() - started, quiet=quiet)
                retire_account(db, identity_id, error.reason)
                update_run(db, identity_id, stage="not_started", handle=None, reason=None)
                account = _purchase(db, identity_id, max_repurchase, events, quiet)
                _import_with_replacement(db, identity_id, account, max_repurchase, events, quiet)
                continue
            raise


def run_identity(identity_id, max_repurchase=MAX_REPURCHASE, dry_run=False, events=None, quiet=False, db=None):
    """Advance one identity as far as the deterministic steps allow."""
    own_db = db is None
    connection = db or connect_db()
    try:
        run = ensure_run(connection, identity_id)
        if run["stage"] in {"waitlist_ineligible", "collabs_connected", "guidelines_done"}:
            _emit(events, identity_id, "run", "done", run["stage"], quiet=quiet)
            return run["stage"]
        store = load_store()
        account = store["accounts"].get(str(identity_id))
        if dry_run:
            if not isinstance(account, dict) or not account.get("token"):
                action = "buy"
            elif stage_rank(run["stage"]) < stage_rank("ig_logged_in"):
                action = "import"
            else:
                action = "connect"
            _emit(events, identity_id, "run", "dry_run", action, quiet=quiet)
            return f"dry_run:{action}"
        try:
            lease = ProfileLease(run["profile_id"]).acquire(timeout=0)
        except LockBusy:
            raise Blocked("profile_locked", "Another worker already holds this GPM profile.") from None
        step = "run"
        try:
            if not isinstance(account, dict) or not account.get("token"):
                step = "buy"
                account = _purchase(connection, identity_id, max_repurchase, events, quiet)
            run = ensure_run(connection, identity_id)
            needs_import = stage_rank(run["stage"]) < stage_rank("ig_logged_in")
            if needs_import:
                step = "import"
                _, account = _import_with_replacement(
                    connection, identity_id, account, max_repurchase, events, quiet,
                )
            run = ensure_run(connection, identity_id)
            if stage_rank(run["stage"]) < stage_rank("waitlist_ineligible"):
                step = "connect"
                _connect_with_replacement(connection, identity_id, account, max_repurchase, events, quiet)
            clear_incident(identity_id)
            final = ensure_run(connection, identity_id)["stage"]
            return final if final in {"waitlist_ineligible", "collabs_connected", "guidelines_done"} else "waitlist_ineligible"
        except Blocked as error:
            current = ensure_run(connection, identity_id)
            if current["stage"] == "token_pending":
                # Never lose the purchase guard: a second run must reconcile the
                # order instead of buying another token.
                update_run(connection, identity_id, reason=error.reason)
            elif stage_rank(current["stage"]) >= stage_rank("ig_logged_in"):
                # A connect failure must resume at connect. Resetting to
                # `blocked` ranks zero and makes the next run re-import the
                # token, which is itself one of the ways Instagram drops the
                # session.
                update_run(connection, identity_id, reason=error.reason)
            else:
                update_run(connection, identity_id, stage="blocked", reason=error.reason)
            write_incident(identity_id, step, error, ensure_run(connection, identity_id))
            raise
        finally:
            lease.release()
    finally:
        if own_db:
            connection.close()


def _attempt(db, identity_id, max_repurchase, stop_on_error, dry_run, quiet, events, retry_transient):
    started = time.monotonic()
    for attempt in range(retry_transient + 1):
        try:
            value = run_identity(
                identity_id, max_repurchase=max_repurchase, dry_run=dry_run,
                events=events, quiet=quiet, db=db,
            )
            return value, None, time.monotonic() - started
        except Blocked as error:
            if error.reason in TRANSIENT_REASONS and attempt < retry_transient:
                _emit(events, identity_id, "run", "retry", error.reason, quiet=quiet)
                time.sleep(5)
                continue
            if error.reason in {"profile_locked"}:
                write_incident(identity_id, "run", error)
            return f"blocked:{error.reason}", error.reason, time.monotonic() - started
        except CheckFailed as error:
            write_incident(identity_id, "run", error)
            return f"stopped:{str(error)[:80]}", "check_failed", time.monotonic() - started
        except Exception as error:  # noqa: BLE001 - the runner must survive one bad identity
            write_incident(identity_id, "run", error)
            return f"error:{type(error).__name__}", type(error).__name__, time.monotonic() - started
    return "blocked:unexpected", "unexpected", time.monotonic() - started


def _summary(results, events, started_at, timings, workers, dry_run=False):
    ok = sum(1 for value in results.values()
             if value in {"waitlist_ineligible", "collabs_connected", "guidelines_done"})
    log_path = None if dry_run else write_log(events, started_at)
    metrics = summarize(events, results, timings, workers=workers, started_at=started_at)
    metrics["focus_waits"] = focus_waits()
    if not dry_run:
        stamp = time.strftime("%Y%m%dT%H%M%S", time.localtime(started_at))
        metrics["path"] = str(write_metrics(LOGS_DIR, stamp, metrics))
    return {
        "ok": ok,
        "total": len(results),
        "results": {str(key): value for key, value in results.items()},
        "log": str(log_path) if log_path else None,
        "metrics": metrics,
    }


def run_batch(identities, max_repurchase=MAX_REPURCHASE, stop_on_error=False, dry_run=False, quiet=False,
              retry_transient=1, workers=1):
    started_at = time.time()
    events = []
    results = {}
    timings = {}
    workers = max(1, min(int(workers), 3))
    jitter = len(identities) > 1
    if workers == 1:
        with closing(connect_db()) as db:
            for identity_id in identities:
                value, _reason, seconds = _attempt(
                    db, identity_id, max_repurchase, stop_on_error, dry_run, quiet, events, retry_transient,
                )
                results[identity_id] = value
                timings[identity_id] = seconds
                if stop_on_error and (value.startswith("blocked:") or value.startswith("stopped:")
                                      or value.startswith("error:")):
                    break
                if jitter and not dry_run:
                    time.sleep(between_identities())
        return _summary(results, events, started_at, timings, workers, dry_run)

    queue = Queue()
    for identity_id in identities:
        queue.put(identity_id)
    lock = threading.Lock()
    stop = threading.Event()

    def worker(index):
        delay = 0 if dry_run else start_offset(index)
        if delay:
            time.sleep(delay)
        db = connect_db()
        try:
            while not stop.is_set():
                try:
                    identity_id = queue.get_nowait()
                except Empty:
                    break
                value, _reason, seconds = _attempt(
                    db, identity_id, max_repurchase, stop_on_error, dry_run, quiet, events, retry_transient,
                )
                with lock:
                    results[identity_id] = value
                    timings[identity_id] = seconds
                if stop_on_error and (value.startswith("blocked:") or value.startswith("stopped:")
                                      or value.startswith("error:")):
                    stop.set()
                    break
                if jitter and not dry_run:
                    time.sleep(between_identities())
        finally:
            db.close()

    threads = [threading.Thread(target=worker, args=(index,), name=f"ig-worker-{index}")
               for index in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return _summary(results, events, started_at, timings, workers, dry_run)
