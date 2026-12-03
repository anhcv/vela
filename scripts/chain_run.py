#!/usr/bin/env python
"""Chain the three deterministic Vela stages for a range of identities.

Stage 1 (onboard)  : sp_run  -> Collabs waiting_social
Stage 2 (instagram): ig_run  -> Instagram waitlist_ineligible
Stage 3 (apply)    : sync creators, mint sessions sequentially, ap_profile once,
                     then ap_run -> 10 applications

No model runs in this file. Every stage is a separate tool with its own
checkpoint and incident; this chain only decides order, surfaces exit codes and
stops before a parallel apply when a browser session has not been minted yet.
"""

import argparse
import json
import os
from contextlib import closing
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from ap import config as ap_config  # noqa: E402
from ap import state as ap_state  # noqa: E402
from sp.state import connect_db as connect_identity_db  # noqa: E402
from sp.state import parse_identities  # noqa: E402
from sp.state import status as sp_status  # noqa: E402
from vela import applystore  # noqa: E402

STAGES = ("onboard", "instagram", "apply")
IG_CONNECTED = {"waitlist_ineligible", "collabs_connected", "guidelines_done"}


def run_tool(args, env=None):
    environment = os.environ.copy()
    environment.setdefault("PYTHONPATH", str(ROOT / "src"))
    environment.setdefault("PYTHONUTF8", "1")
    if env:
        environment.update(env)
    started = time.monotonic()
    process = subprocess.run(
        [sys.executable, *args], cwd=str(ROOT), env=environment,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return {
        "cmd": " ".join(args),
        "exit": process.returncode,
        "seconds": round(time.monotonic() - started, 1),
        "stdout": process.stdout[-8000:],
        "stderr": process.stderr[-4000:],
    }


def parse_json(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def stage_summary(result):
    payload = parse_json(result.get("stdout") or "")
    if payload is not None:
        return payload
    return {"exit": result["exit"], "stderr": (result.get("stderr") or "")[-800:]}


def session_missing(identity_id, cache):
    record = (cache or {}).get(str(identity_id))
    if not record or not isinstance(record.get("cookies"), list):
        return True
    return not any(cookie.get("name") == "signed_user_id" for cookie in record["cookies"])


def mint_plan(identity_ids, cache):
    return [identity for identity in identity_ids if session_missing(identity, cache)]


def apply_eligible(identity_ids):
    """Only creators with remaining weekly quota can be applied for."""
    eligible = []
    with ap_state.open_catalog(init=False) as db:
        for identity_id in identity_ids:
            try:
                ap_state.creator_for(db, identity_id)
                quota = applystore.quota(db, identity_id)
            except Exception:
                continue
            remaining = quota.get("remaining")
            if remaining is None or remaining > 0:
                eligible.append(identity_id)
    return eligible


def onboarded_identities(identity_ids):
    """Only identities that reached the Collabs social screen may continue.

    A chain that keeps a failed onboarding in the plan would buy an Instagram
    token for an account that cannot connect it yet. The stage stops here and
    the next run picks the identity up from its own checkpoint.
    """
    ready = []
    with closing(connect_identity_db()) as db:
        for identity_id in identity_ids:
            try:
                if sp_status(db, identity_id)["collabs"] == "waiting_social":
                    ready.append(identity_id)
            except Exception:  # noqa: BLE001 - a missing row must not stop the list
                continue
    return ready


def ig_connected_identities(identity_ids):
    ready = []
    with closing(connect_identity_db()) as db:
        for identity_id in identity_ids:
            row = db.execute(
                "SELECT stage FROM instagram_run WHERE identity_id = ?", (identity_id,)
            ).fetchone()
            if row is not None and row["stage"] in IG_CONNECTED:
                ready.append(identity_id)
    return ready


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", required=True, help="e.g. 21-40")
    parser.add_argument("--stages", default="onboard,instagram,apply",
                        help="comma list of onboard,instagram,apply")
    parser.add_argument("--workers", type=int, default=2, choices=range(1, 4))
    parser.add_argument("--apply-limit", type=int, default=10)
    parser.add_argument("--commit", action="store_true", help="apply for real; default is apply plan")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--continue-on-error", action="store_true")
    args = parser.parse_args()
    stages = [item.strip() for item in args.stages.split(",") if item.strip()]
    unknown = [item for item in stages if item not in STAGES]
    if unknown:
        print(f"chain_run: unknown stage(s): {', '.join(unknown)}")
        return 1
    summary = {"identities": args.identities, "stages": {}, "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    exit_code = 0
    for stage in stages:
        if stage == "onboard":
            result = run_tool([
                "scripts/sp_run.py", "--identities", args.identities,
                "--workers", str(args.workers), "--json", "--seconds", "90",
            ])
        elif stage == "instagram":
            targets = onboarded_identities(parse_identities(args.identities))
            if targets:
                result = run_tool([
                    "scripts/ig_run.py", "--identities", ",".join(str(item) for item in targets),
                    "--workers", str(args.workers), "--json",
                ])
            else:
                result = {"exit": 0, "cmd": "ig_run (skipped: no identity at waiting_social)",
                          "seconds": 0.0, "stdout": "", "stderr": ""}
        else:
            result = run_apply(args)
        summary["stages"][stage] = stage_summary(result)
        summary["stages"][stage]["run"] = {key: result.get(key) for key in ("cmd", "exit", "seconds")}
        status = result.get("exit", 1)
        if status not in (0, 2):
            exit_code = 1
        elif status == 2:
            exit_code = 2
        if status not in (0, 2) and not args.continue_on_error:
            break
        if status == 2 and not args.continue_on_error:
            break
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        for stage, payload in summary["stages"].items():
            run = payload.get("run", {})
            print(f"{stage}: exit={run.get('exit')} seconds={run.get('seconds')}")
            if "results" in payload:
                print(f"  results={payload['results']}")
    return exit_code


def run_apply(args):
    sync = run_tool(["-m", "vela", "sync-creators"])
    if sync["exit"] != 0:
        return sync
    identity_ids = apply_eligible(ap_state.parse_identities(args.identities))
    connected = set(ig_connected_identities(identity_ids))
    identity_ids = [identity_id for identity_id in identity_ids if identity_id in connected]
    if not identity_ids:
        return {"exit": 0, "skipped": "no eligible creator with remaining quota"}
    # Plan mode must not open a profile: minting a session starts a browser.
    minted = []
    if args.commit:
        try:
            cache = json.loads(ap_config.SESSION_STORE.read_text(encoding="utf-8")) if ap_config.SESSION_STORE.is_file() else {}
        except (OSError, ValueError):
            cache = {}
        missing = mint_plan(identity_ids, cache)
        for identity_id in missing:
            result = run_tool(["scripts/ap_session.py", "--identity", str(identity_id), "--json"])
            minted.append({"identity": identity_id, "exit": result["exit"], "seconds": result["seconds"]})
            if result["exit"] != 0:
                # A proxy slot can be busy; wait once and retry the same profile.
                time.sleep(60)
                retry = run_tool(["scripts/ap_session.py", "--identity", str(identity_id), "--json"])
                minted[-1]["retry_exit"] = retry["exit"]
                if retry["exit"] != 0:
                    return {"exit": 2, "error": "session_mint_failed", "minted": minted,
                            "stdout": retry["stdout"], "stderr": retry["stderr"]}
    target = ",".join(str(identity_id) for identity_id in identity_ids)
    common = [
        "scripts/ap_run.py", "--identities", target,
        "--workers", str(args.workers), "--max-applications", "0",
        "--survey-per-account", "12", "--min-gap", "12", "--json",
    ]
    profile_cmd = ["scripts/ap_profile.py", "--identities", target, "--json"]
    if not args.commit:
        profile_plan = run_tool(profile_cmd)
        plan = run_tool(common)
        plan["minted"] = minted
        plan["profile"] = phase_summary(profile_plan)
        return plan

    # The profile API works as soon as the Collabs account exists, before the
    # first application (the web menu gating is presentation only). Prepare the
    # full profile once, then fill the weekly quota; each phase is a separate
    # CLI with its own checkpoint and can be rerun on its own.
    profile = run_tool([*profile_cmd, "--commit"])
    if profile["exit"] != 0:
        # Do not fill a quota for an account whose profile step just failed: the
        # failure is usually the session, and apply would open a browser per
        # account to discover that again.
        return {"exit": 2, "minted": minted, "error": "profile_step_failed",
                "phases": {"profile": phase_summary(profile)},
                "stdout": profile["stdout"], "stderr": profile["stderr"]}
    apply_result = run_tool([*common, "--commit", "--max-apply", str(args.apply_limit)])
    exits = [profile["exit"], apply_result["exit"]]
    code = 1 if 1 in exits else (2 if 2 in exits else 0)
    return {
        "exit": code,
        "minted": minted,
        "phases": {
            "profile": phase_summary(profile),
            "apply": phase_summary(apply_result),
        },
    }


def phase_summary(result):
    payload = parse_json(result.get("stdout") or "")
    run = {"cmd": result["cmd"], "exit": result["exit"], "seconds": result["seconds"]}
    if payload is None:
        return {"run": run, "stderr": (result.get("stderr") or "")[-800:]}
    keep = ("ok", "total", "submitted", "blocked", "skipped", "counts",
            "identities", "quota_before", "quota_after")
    summary = {key: payload[key] for key in keep if key in payload}
    summary["run"] = run
    return summary


if __name__ == "__main__":
    raise SystemExit(main())
