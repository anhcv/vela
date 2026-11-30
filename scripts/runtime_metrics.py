"""Batch metrics: per-step latency, failure reasons, recoveries and token cost."""

from __future__ import annotations

import json
import math
from pathlib import Path
import statistics
import time
from collections import Counter, defaultdict


def percentile(values, fraction):
    ordered = sorted(float(value) for value in values)
    if not ordered:
        return None
    index = max(0, min(len(ordered) - 1, math.ceil(fraction * len(ordered)) - 1))
    return round(ordered[index], 1)


def latency(values):
    values = [float(value) for value in values]
    if not values:
        return {"n": 0, "median": None, "p90": None}
    return {
        "n": len(values),
        "median": round(statistics.median(values), 1),
        "p90": percentile(values, 0.9),
    }


def step_latency(events):
    buckets = defaultdict(list)
    for event in events:
        seconds = event.get("seconds")
        if seconds is None:
            continue
        buckets[event.get("step") or "unknown"].append(seconds)
    return {step: latency(values) for step, values in sorted(buckets.items())}


def recovery_stats(events):
    rungs = Counter()
    per_identity = Counter()
    for event in events:
        if event.get("step") != "recovery":
            continue
        rungs[str(event.get("status") or "unknown")] += 1
        per_identity[int(event.get("identity_id") or 0)] += 1
    return {
        "total": sum(rungs.values()),
        "by_rung": dict(sorted(rungs.items())),
        "per_identity": {str(key): value for key, value in sorted(per_identity.items())},
    }


def token_stats(events):
    per_identity = Counter()
    for event in events:
        if event.get("step") == "buy" and event.get("status") == "ok":
            per_identity[int(event.get("identity_id") or 0)] += 1
    return {
        "total": sum(per_identity.values()),
        "per_identity": {str(key): value for key, value in sorted(per_identity.items())},
        "max_per_identity": max(per_identity.values(), default=0),
    }


def summarize(events, results=None, timings=None, workers=1, started_at=None, reasons=None):
    started_at = time.time() if started_at is None else started_at
    timings = timings or {}
    results = results or {}
    failures = Counter(reasons or {})
    if not failures:
        for value in results.values():
            text = str(value)
            if ":" in text and text.split(":", 1)[0] in {"blocked", "stopped", "error"}:
                failures[text.split(":", 1)[1]] += 1
    return {
        "workers": int(workers),
        "wall_seconds": round(time.time() - started_at, 1),
        "identities": len(results) if results else len(timings),
        "ok": sum(1 for value in results.values() if value in {"done", "waitlist_ineligible"}
                  or str(value).startswith("waiting_social")),
        "per_identity_seconds": latency(timings.values()),
        "per_step": step_latency(events),
        "failures": dict(sorted(failures.items())),
        "recoveries": recovery_stats(events),
        "tokens": token_stats(events),
        "focus_waits": 0,
    }


def write_metrics(folder, stamp, payload):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"metrics-{stamp}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
