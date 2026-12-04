#!/usr/bin/env python
"""Install or inspect the two Windows Scheduled Tasks for the pilot.

VelaGuard   every 5 minutes: ads_guard check --commit (pause on a breach)
VelaDaily   every 30 minutes: vela_daily --due (metrics + daily reconcile)

install  create both tasks with a hidden pythonw entry point (no console flash)
status   query both tasks and parse their state/last result
run      start a task now
delete   remove both tasks

One JSON object is always printed to stdout; progress goes to stderr.
Exit 0 done, 1 command failure, 2 needs a person.
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vela.ads import report, store  # noqa: E402

TOOL = "vela_scheduler"
TASKS = {"guard": "VelaGuard", "daily": "VelaDaily",
         "keepalive": "VelaKeepalive", "sweep": "VelaSweep",
         "digest": "VelaDigest", "backup": "VelaBackup"}
TASK_DIR = ROOT / ".local" / "tasks"
LOG_DIR = ROOT / ".local" / "logs"
ENTRY = ROOT / "scripts" / "vela_task.pyw"
GUARD_MANUAL = TASK_DIR / "vela_guard.cmd"
DAILY_MANUAL = TASK_DIR / "vela_daily.cmd"


def pythonw_path() -> Path:
    """The console-less interpreter next to the running Python, or on PATH."""
    candidate = Path(sys.executable).with_name("pythonw.exe")
    if candidate.is_file():
        return candidate
    found = shutil.which("pythonw")
    if found:
        return Path(found)
    raise FileNotFoundError("pythonw.exe was not found next to Python or on PATH")


def active_campaigns(conn) -> list:
    """Every campaign under an active binding; the guard task covers all of them."""
    rows = conn.execute(
        "SELECT campaign_id FROM campaign_bindings WHERE effective_to IS NULL"
        " ORDER BY id").fetchall()
    return [str(row[0]) for row in rows]


def write_manual_wrappers(campaign_id):
    """Keep .cmd wrappers for manual runs and rollback; tasks never use them."""
    TASK_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    guard = ("@echo off\r\ncd /d " + str(ROOT) + "\r\nset PYTHONPATH=src\r\n"
             "set PYTHONUTF8=1\r\npython scripts\\ads_guard.py check --all-bindings"
             " --commit --json >> .local\\logs\\guard-task.log 2>&1\r\n")
    daily = ("@echo off\r\ncd /d " + str(ROOT) + "\r\nset PYTHONPATH=src\r\n"
             "set PYTHONUTF8=1\r\npython scripts\\vela_daily.py --due --json"
             " >> .local\\logs\\daily-task.log 2>&1\r\n")
    GUARD_MANUAL.write_text(guard, encoding="utf-8")
    DAILY_MANUAL.write_text(daily, encoding="utf-8")
    return {"guard": str(GUARD_MANUAL), "daily": str(DAILY_MANUAL)}


def run_command(arguments):
    result = subprocess.run(arguments, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", check=False)
    return {"command": " ".join(arguments[:3]), "code": result.returncode,
            "stdout": (result.stdout or "")[:1000],
            "stderr": (result.stderr or "")[:1000]}


def create_task(name, tool, minutes):
    action = '"' + str(pythonw_path()) + '" "' + str(ENTRY) + '" ' + tool
    return run_command(["schtasks", "/Create", "/TN", name, "/TR", action,
                        "/SC", "MINUTE", "/MO", str(minutes), "/IT", "/F"])


def create_daily_task(name, tool, at: str):
    """One run a day at a local clock time, for reports and backups."""
    action = '"' + str(pythonw_path()) + '" "' + str(ENTRY) + '" ' + tool
    return run_command(["schtasks", "/Create", "/TN", name, "/TR", action,
                        "/SC", "DAILY", "/ST", at, "/IT", "/F"])


def install(campaign_id):
    TASK_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    manual = write_manual_wrappers(campaign_id)
    return {"pythonw": str(pythonw_path()), "entry": str(ENTRY),
            "manual": manual,
            "guard": create_task(TASKS["guard"], "guard", 5),
            "daily": create_task(TASKS["daily"], "daily", 30),
            "keepalive": create_task(TASKS["keepalive"], "keepalive", 180),
            "sweep": create_task(TASKS["sweep"], "sweep", 30),
            # Frequent, self-gating tasks beat a single daily slot: a missed
            # start (asleep, locked) otherwise costs the whole day.
            "digest": create_task(TASKS["digest"], "digest", 30),
            "backup": create_task(TASKS["backup"], "backup", 60)}


def query_task(name):
    result = subprocess.run(["schtasks", "/Query", "/TN", name, "/FO", "LIST", "/V"],
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", check=False)
    fields = {}
    for line in (result.stdout or "").splitlines():
        key, separator, value = line.partition(":")
        if separator and key.strip() in ("TaskName", "Status", "Last Run Time",
                                          "Last Result", "Next Run Time", "Task To Run"):
            fields[key.strip()] = value.strip()
    return {"name": name, "code": result.returncode, "fields": fields}


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["install", "status", "run", "delete"])
    parser.add_argument("--campaign", help="campaign id (default: active binding)")
    parser.add_argument("--task", choices=list(TASKS), default="guard")
    parser.add_argument("--db", help="Ads database path (default: repository .local)")
    parser.add_argument("--json", action="store_true",
                        help="accepted for consistency; one JSON object is always printed")
    args = parser.parse_args()

    started = report.timestamp()
    code = 1
    connection = None
    try:
        result = {}
        if args.command == "install":
            connection = store.connect(Path(args.db) if args.db else store.DEFAULT_PATH,
                                       init=True)
            campaigns = ([args.campaign] if args.campaign
                         else active_campaigns(connection))
            result = install(campaigns[0] if campaigns else "")
            result["campaigns"] = campaigns
            code = 0 if all(item["code"] == 0 for item in
                            (result["guard"], result["daily"])) else 1
        elif args.command == "status":
            result = {"tasks": [query_task(name) for name in TASKS.values()]}
            code = 0
        elif args.command == "run":
            result = run_command(["schtasks", "/Run", "/TN", TASKS[args.task]])
            code = 0 if result["code"] == 0 else 1
        else:
            results = [run_command(["schtasks", "/Delete", "/TN", name, "/F"])
                       for name in TASKS.values()]
            result = {"delete": results}
            code = 0 if all(item["code"] == 0 for item in results) else 1
        payload = report.envelope(TOOL, ok=1 if code == 0 else 0, total=1,
                                  scope={"command": args.command}, results=[result])
        print("vela_scheduler " + args.command + ": " + json.dumps(result)[:400],
              file=sys.stderr)
    except Exception as exc:  # noqa: BLE001
        path = report.write_incident(
            TOOL, "scheduler", {"reason": "config", "message": type(exc).__name__},
            step=args.command, next_action="check schtasks and the active binding")
        payload = report.envelope(
            TOOL, scope={"command": args.command},
            incident={"reason": "config", "message": type(exc).__name__,
                      "next_action": "check schtasks and the active binding",
                      "evidence_ref": path, "attempts": 1})
        code = 1
    finally:
        if connection is not None:
            connection.close()

    payload["run"] = report.record_run(TOOL, args.command, code,
                                      {"ok": payload.get("ok")}, started)
    if payload["run"] is None:
        print("warning: run row was not recorded", file=sys.stderr)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
