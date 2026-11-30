"""Run the Instagram pipeline without a language model in the loop.

The runner only calls deterministic steps. When a step stops it writes one
incident file and moves to the next identity; an operator (or an agent) reads
the incident later instead of watching every screen.
"""

from contextlib import closing
import json
from pathlib import Path
import time

from check_connections import CheckFailed, load_config
from clonefbig_client import MAX_REPURCHASE

from .buy import buy_identity
from .config import EVIDENCE_ROOT, INCIDENTS_DIR, LOGS_DIR
from .connect import connect_identity
from .import_cookies import import_identity
from .config import NEXT_ACTION
from .state import (
    Blocked, connect_db, ensure_run, load_store, retire_account, stage_rank, update_run,
)


STEPS = ("buy", "import", "connect")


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


def run_identity(identity_id, max_repurchase=MAX_REPURCHASE, dry_run=False, events=None, quiet=False):
    """Advance one identity as far as the deterministic steps allow."""
    with closing(connect_db()) as db:
        run = ensure_run(db, identity_id)
        if run["stage"] == "waitlist_ineligible":
            _emit(events, identity_id, "run", "done", "waitlist_ineligible", quiet=quiet)
            return "waitlist_ineligible"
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
        if not isinstance(account, dict) or not account.get("token"):
            started = time.monotonic()
            _emit(events, identity_id, "buy", "start", quiet=quiet)
            account = buy_identity(db, identity_id, load_config(), max_repurchase)
            _emit(events, identity_id, "buy", "ok", account.get("handle"), time.monotonic() - started, quiet=quiet)
        run = ensure_run(db, identity_id)
        needs_import = stage_rank(run["stage"]) < stage_rank("ig_logged_in") and not (
            run["stage"] == "blocked" and run["handle"]
        )
        if needs_import:
            retried_same_token = False
            while True:
                started = time.monotonic()
                try:
                    handle = import_identity(db, identity_id, account)
                    _emit(events, identity_id, "import", "ok", f"@{handle}", time.monotonic() - started, quiet=quiet)
                    break
                except Blocked as error:
                    attempts = ensure_run(db, identity_id)["purchase_attempts"] or 0
                    if error.reason == "token_invalid" and not retried_same_token:
                        retried_same_token = True
                        _emit(events, identity_id, "import", "retry", "same token", time.monotonic() - started, quiet=quiet)
                        continue
                    if error.reason in {"token_invalid", "account_suspended"} and attempts < max_repurchase + 1:
                        _emit(events, identity_id, "import", "retry", "new token", time.monotonic() - started, quiet=quiet)
                        retire_account(db, identity_id, error.reason)
                        account = buy_identity(db, identity_id, load_config(), max_repurchase)
                        continue
                    update_run(db, identity_id, stage="blocked", reason=error.reason)
                    write_incident(identity_id, "import", error, ensure_run(db, identity_id))
                    _emit(events, identity_id, "import", "blocked", error.reason, time.monotonic() - started, quiet=quiet)
                    raise
        run = ensure_run(db, identity_id)
        if stage_rank(run["stage"]) < stage_rank("waitlist_ineligible"):
            started = time.monotonic()
            try:
                handle = connect_identity(db, identity_id, account)
                _emit(events, identity_id, "connect", "ok", f"@{handle}", time.monotonic() - started, quiet=quiet)
            except Blocked as error:
                update_run(db, identity_id, stage="blocked", reason=error.reason)
                write_incident(identity_id, "connect", error, ensure_run(db, identity_id))
                _emit(events, identity_id, "connect", "blocked", error.reason, time.monotonic() - started, quiet=quiet)
                raise
        clear_incident(identity_id)
        return "waitlist_ineligible"


TRANSIENT_REASONS = {"network_timeout"}


def _summary(results, events, started_at):
    ok = sum(1 for value in results.values() if value == "waitlist_ineligible")
    log_path = write_log(events, started_at) if events else None
    return {
        "ok": ok,
        "total": len(results),
        "results": {str(key): value for key, value in results.items()},
        "log": str(log_path) if log_path else None,
    }


def run_batch(identities, max_repurchase=MAX_REPURCHASE, stop_on_error=False, dry_run=False, quiet=False,
              retry_transient=1):
    started_at = time.time()
    events = []
    results = {}
    for identity_id in identities:
        for attempt in range(retry_transient + 1):
            try:
                results[identity_id] = run_identity(
                    identity_id, max_repurchase=max_repurchase, dry_run=dry_run, events=events, quiet=quiet,
                )
                break
            except Blocked as error:
                if error.reason in TRANSIENT_REASONS and attempt < retry_transient:
                    _emit(events, identity_id, "run", "retry", error.reason, quiet=quiet)
                    time.sleep(5)
                    continue
                results[identity_id] = f"blocked:{error.reason}"
                if stop_on_error:
                    return _summary(results, events, started_at)
                break
            except CheckFailed as error:
                write_incident(identity_id, "run", error)
                results[identity_id] = f"stopped:{str(error)[:80]}"
                if stop_on_error:
                    return _summary(results, events, started_at)
                break
            except Exception as error:  # noqa: BLE001 - the runner must survive one bad identity
                write_incident(identity_id, "run", error)
                results[identity_id] = f"error:{type(error).__name__}"
                if stop_on_error:
                    return _summary(results, events, started_at)
                break
    return _summary(results, events, started_at)
