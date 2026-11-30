#!/usr/bin/env python
"""Chain the three deterministic Vela stages for a range of identities.

Stage 1 (onboard)  : sp_run  -> Collabs waiting_social
Stage 2 (instagram): ig_run  -> Instagram waitlist_ineligible
Stage 3 (apply)    : sync creators, mint sessions sequentially, ap_run -> 10 applications

No model runs in this file. Every stage is a separate tool with its own
checkpoint and incident; this chain only decides order, surfaces exit codes and
stops before a parallel apply when a browser session has not been minted yet.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from ap import config as ap_config  # noqa: E402
from ap import state as ap_state  # noqa: E402
from vela import applystore  # noqa: E402

STAGES = ("onboard", "instagram", "apply")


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
            result = run_tool([
                "scripts/ig_run.py", "--identities", args.identities,
                "--workers", str(args.workers), "--json",
            ])
        else:
            result = run_apply(args)
        summary["stages"][stage] = stage_summary(result)
        summary["stages"][stage]["run"] = {key: result[key] for key in ("cmd", "exit", "seconds")}
        if result["exit"] not in (0, 2):
            exit_code = 1
        elif result["exit"] == 2:
            exit_code = 2
        if result["exit"] not in (0, 2) and not args.continue_on_error:
            break
        if result["exit"] == 2 and not args.continue_on_error:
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
    if not identity_ids:
        return {"exit": 0, "skipped": "no eligible creator with remaining quota"}
    try:
        cache = json.loads(ap_config.SESSION_STORE.read_text(encoding="utf-8")) if ap_config.SESSION_STORE.is_file() else {}
    except (OSError, ValueError):
        cache = {}
    missing = mint_plan(identity_ids, cache)
    minted = []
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
    command = [
        "scripts/ap_run.py", "--identities", target,
        "--workers", str(args.workers), "--max-applications", str(args.apply_limit),
        "--survey-per-account", "12", "--min-gap", "12", "--json",
    ]
    if args.commit:
        command.append("--commit")
    result = run_tool(command)
    result["minted"] = minted
    return result


if __name__ == "__main__":
    raise SystemExit(main())
