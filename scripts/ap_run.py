"""Run the brand application pipeline for a set of accounts without a model.

One command surveys candidates, drafts cached answers, fills each account's
weekly limit and syncs the result. Accounts run in parallel (one GPM profile and
proxy each) while every account stays sequential inside itself with a jittered
gap between submissions. The AI is only called for free-text answers the rule
layer cannot answer; a failed answer blocks that brand, not the account.
"""

import argparse
import json
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import config, outcome, runner, state  # noqa: E402
from ap import session as ap_session  # noqa: E402
from ap.api import ApiError, AuthError, RateLimited  # noqa: E402
from ap.state import ApError, Blocked  # noqa: E402
from vela import applystore  # noqa: E402


class Budget:
    """Global application cap shared by account workers."""

    def __init__(self, maximum=0):
        self.maximum = int(maximum or 0)
        self.count = 0
        self.lock = threading.Lock()

    def take(self):
        with self.lock:
            if self.maximum and self.count >= self.maximum:
                return False
            self.count += 1
            return True


class AuthBreaker:
    """Stop scheduling work once a few accounts in a row look like a revoke.

    A global Shopify revoke makes every cached cookie dead at the same time.
    Without a breaker the run answers it by opening one GPM profile per account,
    which is the proxy bill this guard exists to prevent.
    """

    def __init__(self, limit=3):
        self.limit = int(limit or 0)
        self.consecutive = 0
        self.tripped = False
        self.lock = threading.Lock()

    def record(self, reason):
        with self.lock:
            if reason == "auth_expired":
                self.consecutive += 1
                if self.limit and self.consecutive >= self.limit:
                    self.tripped = True
            else:
                self.consecutive = 0


def gate_sessions(identities, workers=4):
    """Probe every selected identity over HTTP before any profile is opened.

    The gate admits only identities whose session was verified. Unverified
    accounts are held individually rather than silently mixed into the batch,
    and any identity-integrity failure aborts the whole selection: a session
    that belongs to the wrong account would attribute its quota and
    partnerships to the wrong identity.
    """
    def check(identity_id):
        try:
            identity = state.identity(identity_id)
        except Exception:  # noqa: BLE001 - a missing row is a fact, not a crash
            return {"identity_id": identity_id, "state": outcome.UNVERIFIED,
                    "reason": "identity_missing", "detail": "no identity row"}
        return ap_session.probe(identity_id, identity.get("profile_id", ""))

    if len(identities) > 1 and workers > 1:
        with ThreadPoolExecutor(max_workers=min(workers, 8)) as pool:
            results = list(pool.map(check, identities))
    else:
        results = [check(identity_id) for identity_id in identities]

    verified, held, integrity = [], [], []
    for item in results:
        if outcome.verified(item["state"]):
            verified.append(item["identity_id"])
            continue
        held.append(item)
        if outcome.normalise(item["state"]) in {outcome.MISMATCH, outcome.UNVERIFIED}:
            integrity.append(item)
    counts = {}
    for item in results:
        key = outcome.normalise(item["state"])
        counts[key] = counts.get(key, 0) + 1
    return {
        "accounts": results,
        "states": counts,
        "verified": verified,
        "held": held,
        "integrity": integrity,
        "verified_count": len(verified),
        "held_count": len(held),
        "abort": bool(identities) and (not verified or bool(integrity)),
        "abort_reason": (
            "identity_integrity" if integrity else ("no_verified_session" if not verified else "")
        ),
    }


def survey_batch(db, client, identity, creator, args, summary, events, quiet, limit):
    candidates = applystore.candidate_rows(
        db, creator["id"], purpose="survey", limit=limit,
        survey_retry_days=args.survey_retry_days, claim_ttl_minutes=args.claim_ttl_minutes)
    for brand in candidates:
        try:
            result = runner.survey_brand(db, client, identity, creator, brand, commit=True)
        except AuthError:
            raise
        except RateLimited:
            raise
        except ApiError as error:
            summary["errors"].append({"brand": brand["name"], "step": "survey",
                                      "reason": getattr(error, "reason", "api"),
                                      "message": str(error)[:200]})
            continue
        if result["state"] == "surveyed":
            summary["surveyed"] += 1
            state.emit(events, identity["id"], "survey", "ok", brand["name"],
                       brand["id"], quiet=quiet)
        elif result["state"] in {"closed", "invalid", "mismatch"}:
            summary[result["state"]] = summary.get(result["state"], 0) + 1
        elif result["state"] == "already_applied":
            summary["skipped"].append({"brand": brand["name"], "state": "already_applied"})
        time.sleep(random.uniform(args.survey_gap * 0.6, args.survey_gap * 1.4))
    return len(candidates)


def apply_batch(db, client, identity, creator, args, summary, events, quiet, budget, limit):
    # Fetch more candidates than the target: a brand whose answers need a human
    # (or is closed) must not consume the account's remaining application slot.
    candidates = applystore.candidate_rows(
        db, creator["id"], purpose="apply", limit=max(limit * 3, limit + 5),
        claim_ttl_minutes=args.claim_ttl_minutes)
    start_submitted = len(summary["submitted"])
    first = True
    for brand in candidates:
        if len(summary["submitted"]) - start_submitted >= limit:
            break
        quota = applystore.quota(db, identity["id"])
        if quota["remaining"] is not None and quota["remaining"] <= 0:
            break
        if not budget.take():
            summary["stopped"] = "global_budget"
            break
        if not first or summary.get("_gap_used"):
            time.sleep(random.uniform(args.min_gap * 0.5, args.min_gap * 1.5))
        first = False
        summary["_gap_used"] = True
        try:
            result = runner.apply_brand(db, client, identity, creator, brand,
                                        commit=True, provider=args.provider)
        except AuthError:
            raise
        except RateLimited as error:
            summary["errors"].append({"brand": brand["name"], "step": "apply",
                                      "reason": "rate_limited", "message": str(error)[:200]})
            summary["state"] = "blocked:rate_limited"
            break
        except Blocked as error:
            if error.reason == "quota":
                break
            if error.reason == "needs_human":
                summary["needs_human"].append({"brand": brand["name"],
                                               "reason": "needs_human"})
                continue
            summary["errors"].append({"brand": brand["name"], "step": "apply",
                                      "reason": error.reason, "message": str(error)[:200]})
            continue
        except ApiError as error:
            summary["errors"].append({"brand": brand["name"], "step": "apply",
                                      "reason": getattr(error, "reason", "api"),
                                      "message": str(error)[:200]})
            continue
        result_state = result.get("state")
        if result_state == "submitted":
            summary["submitted"].append({"brand": brand["name"],
                                         "partnership_id": result.get("partnership_id")})
            state.emit(events, identity["id"], "apply", "ok", brand["name"],
                       brand["id"], quiet=quiet)
        elif result_state == "needs_human" or result.get("needs_human"):
            summary["needs_human"].append({"brand": brand["name"]})
        else:
            summary["skipped"].append({"brand": brand["name"], "state": result_state})
    return len(candidates)


def local_remaining(db, identity_id):
    quota = applystore.quota(db, identity_id)
    remaining = quota["remaining"]
    if remaining is None:
        remaining = max(0, config.DEFAULT_APPLICATION_LIMIT - quota["used_local_7d"])
    return quota, remaining


def run_identity(identity_id, args, events, budget, quiet=False, breaker=None):
    summary = {"identity_id": identity_id, "quota_before": None, "quota_after": None,
               "surveyed": 0, "closed": 0, "invalid": 0, "mismatch": 0,
               "submitted": [], "skipped": [],
               "needs_human": [], "errors": [], "state": "ok"}
    if breaker is not None and breaker.tripped:
        # The fleet looks revoked; opening more profiles only spends proxy.
        summary["state"] = "stopped:auth_circuit"
        return summary
    try:
        with state.open_catalog(init=False) as db:
            identity = state.identity(identity_id)
            creator = state.creator_for(db, identity_id)
            quota, remaining = local_remaining(db, identity_id)
            summary["quota_before"] = quota
            if args.dry_run:
                survey_candidates = applystore.candidate_rows(
                    db, creator["id"], purpose="survey",
                    limit=min(args.survey_per_account, max(remaining * 3, 6)))
                apply_candidates = applystore.candidate_rows(
                    db, creator["id"], purpose="apply", limit=min(remaining, args.max_apply))
                summary["planned_survey"] = [brand["name"] for brand in survey_candidates]
                summary["planned_apply"] = [brand["name"] for brand in apply_candidates]
                summary["quota_after"] = quota
                return summary
            if remaining <= 0:
                summary["state"] = "quota_exhausted"
                return summary
            if args.due_hours:
                last = db.execute(
                    "SELECT max(at) FROM apply_attempts WHERE identity_id=? AND action='apply'",
                    (identity_id,)).fetchone()[0]
                if last:
                    from datetime import datetime, timezone
                    then = datetime.fromisoformat(last.replace("Z", "+00:00"))
                    age = (datetime.now(timezone.utc) - then).total_seconds() / 3600
                    if age < args.due_hours:
                        summary["state"] = "not_due"
                        return summary
            client = runner.client_for(identity)
            synced = runner.sync_account(db, client, identity, creator, commit=True)
            summary["partnerships"] = {key: synced[key] for key in
                                       ("partnerships", "matched", "approved", "links")}
            quota, remaining = local_remaining(db, identity_id)
            target = min(remaining, args.max_apply)
            if target <= 0:
                summary["quota_after"] = quota
                return summary
            survey_limit = min(args.survey_per_account, max(target * 3, 6))
            survey_batch(db, client, identity, creator, args, summary, events, quiet,
                         survey_limit)
            apply_candidates = apply_batch(db, client, identity, creator, args, summary,
                                           events, quiet, budget, target)
            submitted_now = len(summary["submitted"])
            if submitted_now < target and not summary.get("stopped"):
                # A second survey round covers closed or already-applied brands
                # found in the first round.
                survey_batch(db, client, identity, creator, args, summary, events, quiet,
                             max(target * 2, 6))
                apply_batch(db, client, identity, creator, args, summary, events, quiet,
                            budget, target - submitted_now)
            synced = runner.sync_account(db, client, identity, creator, commit=True)
            summary["quota_after"] = applystore.quota(db, identity_id)
            summary["sent_total"] = len(summary["submitted"])
            state.clear_incident(identity_id)
            if breaker is not None:
                breaker.record(None)
    except (ApError, ApiError) as error:
        reason = getattr(error, "reason", "unexpected")
        if breaker is not None:
            breaker.record(reason)
        summary["state"] = f"blocked:{reason}"
        summary["error"] = str(error)
        try:
            with state.open_catalog(init=False) as db:
                creator = state.creator_for(db, identity_id)
                payload = {"creator": creator["id"], "handle": creator["handle"],
                           "quota": applystore.quota(db, identity_id)}
        except Exception:
            payload = {}
        state.write_incident(identity_id, "run", reason, error, payload)
    except Exception as error:  # noqa: BLE001 - one account must not crash the batch
        if breaker is not None:
            breaker.record("unexpected")
        summary["state"] = "blocked:unexpected"
        summary["error"] = f"{type(error).__name__}: {error}"[:300]
        state.write_incident(identity_id, "run", "unexpected", error, {})
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", default="", help="comma list or range; omit for all")
    parser.add_argument("--all", action="store_true", help="every synced creator")
    parser.add_argument("--commit", action="store_true", help="survey and submit for real")
    parser.add_argument("--dry-run", action="store_true", help="plan only; default when no --commit")
    parser.add_argument("--survey-per-account", type=int, default=30)
    parser.add_argument("--max-apply", type=int, default=10)
    parser.add_argument("--max-applications", type=int, default=0,
                        help="global cap for this run (0 = no cap)")
    parser.add_argument("--min-gap", type=float, default=20,
                        help="minimum seconds between applications for one account")
    parser.add_argument("--survey-gap", type=float, default=1.5,
                        help="seconds between survey reads for one account")
    parser.add_argument("--workers", type=int, default=3, help="accounts in parallel (1-6)")
    parser.add_argument("--due-hours", type=float, default=0,
                        help="skip an account whose last apply was fewer than N hours ago")
    parser.add_argument("--provider", choices=["deepseek", "gemini", "offline"], default="deepseek")
    parser.add_argument("--survey-retry-days", type=int, default=30)
    parser.add_argument("--claim-ttl-minutes", type=int, default=90)
    parser.add_argument("--recycle", action="store_true",
                        help="release old declined/pending brand slots before selecting")
    parser.add_argument("--recycle-declined-days", type=int, default=7)
    parser.add_argument("--recycle-pending-days", type=int, default=14,
                        help="0 disables recycling still-pending applications")
    parser.add_argument("--recycle-limit", type=int, default=200)
    parser.add_argument("--no-sync-creators", action="store_true")
    parser.add_argument("--stop-on-error", action="store_true")
    parser.add_argument("--max-auth-failures", type=int, default=3,
                        help="stop scheduling accounts after N consecutive auth failures (0 = off)")
    preflight_group = parser.add_mutually_exclusive_group()
    preflight_group.add_argument("--preflight", dest="preflight", action="store_true",
                                 default=None,
                                 help="probe cached sessions first (default: on for --all --commit)")
    preflight_group.add_argument("--no-preflight", dest="preflight", action="store_false")
    parser.add_argument("--preflight-workers", type=int, default=4)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    args.dry_run = not args.commit
    args.workers = max(1, min(int(args.workers), 6))
    state.load_env()
    started_at = time.time()
    events = []
    with state.open_catalog() as db:
        if not args.no_sync_creators:
            # Local bookkeeping only: no profile is opened, so this stays before
            # the admission gate without spending proxy.
            applystore.sync_creators(db, config.IDENTITY_DB, config.IDENTITY_CSV,
                                     only_ready=True)
        if args.identities:
            identities = state.parse_identities(args.identities)
        else:
            identities = state.identity_ids_only(db)
    summary = {"identities": identities, "commit": args.commit,
               "accounts": {}, "log": None}

    explicit_preflight = args.preflight is True
    if args.preflight is None:
        # Any write run is gated, not only the ones that spelled --all: the same
        # fleet can be selected three ways and must get one level of protection.
        args.preflight = bool(args.commit)
    admitted = identities
    if args.preflight and (args.commit or explicit_preflight):
        gate = gate_sessions(identities, args.preflight_workers)
        summary["gate"] = {
            "states": gate["states"],
            "verified_count": gate["verified_count"],
            "held_count": gate["held_count"],
            "abort_reason": gate["abort_reason"] or None,
            "held": [{"identity_id": item["identity_id"],
                      "state": outcome.normalise(item["state"]),
                      "reason": item.get("reason", "")} for item in gate["held"]],
        }
        if gate["abort"]:
            summary["state"] = "aborted_gate"
            summary["message"] = (
                f"Admission closed before any browser opened: "
                f"{gate['verified_count']} of {len(identities)} identities verified "
                f"({gate['abort_reason']}). Refresh deliberately with "
                f"'ap_keepalive --identities <ids> --refresh --max-refresh N', then rerun.")
            if args.json:
                print(json.dumps(summary, ensure_ascii=False, indent=2))
            else:
                print(summary["message"])
            return 2
        admitted = gate["verified"]

    with state.open_catalog() as db:
        summary["quota_before"] = {str(i): applystore.quota(db, i) for i in admitted}
        if args.recycle:
            summary["recycle"] = applystore.recycle_brands(
                db, declined_days=args.recycle_declined_days,
                pending_days=args.recycle_pending_days, limit=args.recycle_limit,
                dry_run=args.dry_run)
    budget = Budget(args.max_applications)
    breaker = AuthBreaker(args.max_auth_failures)

    def work(identity_id):
        return identity_id, run_identity(identity_id, args, events, budget,
                                         quiet=args.workers > 1, breaker=breaker)

    if args.workers > 1 and len(admitted) > 1:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(work, identity_id): identity_id for identity_id in admitted}
            for future in futures:
                identity_id, result = future.result()
                summary["accounts"][str(identity_id)] = result
                if args.stop_on_error and result["state"] != "ok":
                    break
    else:
        for identity_id in admitted:
            _, result = work(identity_id)
            summary["accounts"][str(identity_id)] = result
            if args.stop_on_error and result["state"] != "ok":
                break
    summary["log"] = str(state.write_log(events, started_at, "run")) if events else None
    summary["auth_circuit"] = {"tripped": breaker.tripped,
                               "consecutive": breaker.consecutive,
                               "limit": args.max_auth_failures}
    summary["circuit_stopped"] = [int(key) for key, item in summary["accounts"].items()
                                  if item["state"] == "stopped:auth_circuit"]
    summary["ok"] = sum(1 for item in summary["accounts"].values() if item["state"] == "ok")
    summary["total"] = len(summary["accounts"])
    summary["blocked"] = [int(key) for key, item in summary["accounts"].items()
                          if str(item["state"]).startswith("blocked")]
    summary["skipped"] = [int(key) for key, item in summary["accounts"].items()
                          if str(item["state"]) in {"quota_exhausted", "not_due"}]
    summary["submitted"] = sum(len(item.get("submitted") or [])
                               for item in summary["accounts"].values())
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        for key, item in summary["accounts"].items():
            print(f"{int(key):04d} {item['state']:<22} sent={len(item.get('submitted') or [])} "
                  f"surveyed={item.get('surveyed', 0)} "
                  f"needs_human={len(item.get('needs_human') or [])} "
                  f"errors={len(item.get('errors') or [])}")
        print(json.dumps({key: summary[key] for key in
                          ("ok", "total", "submitted", "blocked", "skipped", "log",
                           "auth_circuit", "circuit_stopped")},
                         ensure_ascii=False))
    if breaker.tripped:
        print("Auth circuit tripped: stopping the fleet instead of opening more profiles.")
        return 2
    return 2 if summary["blocked"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
