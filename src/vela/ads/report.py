"""Shared envelope, incident and logging helpers for the ads tools.

Every tool prints exactly one JSON object when --json is set, so a scheduler can
read a single document. Progress text goes to stderr.
"""

from __future__ import annotations

import json
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
INCIDENT_ROOT = ROOT / ".local" / "incidents" / "ads"
LOG_ROOT = ROOT / ".local" / "logs" / "ads"


def timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_id(tool: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    return tool + "-" + stamp + "-" + secrets.token_hex(3)


def envelope(tool: str, *, ok: int = 0, total: int = 0, skipped: int = 0,
             scope=None, results=None, checkpoint=None, incident=None,
             log=None, run=None) -> dict:
    return {
        "tool": tool,
        "run_id": run or run_id(tool),
        "at": timestamp(),
        "ok": ok,
        "total": total,
        "skipped": skipped,
        "scope": scope or {},
        "results": results or [],
        "checkpoint": checkpoint or {},
        "log": log,
        "incident": incident,
    }


def write_incident(kind: str, scope: str, payload: dict, *, step: str = "",
                   next_action: str = "", attempts: int = 0) -> str:
    INCIDENT_ROOT.mkdir(parents=True, exist_ok=True)
    safe = "".join(character for character in str(scope) if character.isalnum() or character in "-_")
    name = kind + "-" + (safe or "global") + ".json"
    path = INCIDENT_ROOT / name
    relative = str(path.relative_to(ROOT)).replace("\\", "/")
    body = {
        "at": timestamp(),
        "kind": kind,
        "scope": str(scope),
        "step": step or kind,
        "next_action": next_action,
        "evidence_ref": relative,
        "attempts": int(attempts),
        **payload,
    }
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
    return relative


def log_path(tool: str, identifier: str) -> str:
    LOG_ROOT.mkdir(parents=True, exist_ok=True)
    return str((LOG_ROOT / (tool + "-" + identifier + ".jsonl")).relative_to(ROOT)).replace("\\", "/")


def emit(payload: dict, as_json: bool, text: str = "") -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif text:
        print(text)
