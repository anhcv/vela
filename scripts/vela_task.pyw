"""Silent Task Scheduler entry point for VelaGuard and VelaDaily.

Run with ``pythonw.exe`` so Windows never allocates a console window. All output
is appended to the existing task logs; a non-zero exit sends one throttled
Telegram alert (the alert itself falls back to the outbox when unconfigured).
"""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
os.chdir(ROOT)

TOOL = (sys.argv[1] if len(sys.argv) > 1 else "").strip()
if TOOL not in {"guard", "daily", "keepalive", "sweep", "digest", "backup"}:
    raise SystemExit(2)

LOG_DIR = ROOT / ".local" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG = LOG_DIR / (
    {"guard": "guard-task.log", "daily": "daily-task.log",
     "keepalive": "keepalive-task.log", "sweep": "sweep-task.log",
     "digest": "digest-task.log", "backup": "backup-task.log"}[TOOL]
)
ALERT_STATE = LOG_DIR / "task-alert.state"

# Every alert says what the task is for, in words, before it says it failed.
PURPOSE = {
    "guard": ("chặn chi tiêu",
              "đọc chi phí từng campaign và pause campaign nào vượt 80% ngân sách ngày"),
    "daily": ("thu chi phí + đối soát",
              "ghi cost/impression/click hôm nay, đối soát đơn và cập nhật Ad Strength"),
    "keepalive": ("giữ phiên Collabs", "ping từng tài khoản để phiên không hết hạn"),
    "sweep": ("quét partnership", "đồng bộ trạng thái 10 tài khoản cũ nhất mỗi lượt"),
    "digest": ("bản tin ads", "tổng hợp số liệu và bất thường rồi gửi Telegram"),
    "backup": ("sao lưu SQLite", "sao chép database và kiểm tra toàn vẹn"),
}

stream = open(LOG, "a", encoding="utf-8", buffering=1)
sys.stdout = stream
sys.stderr = stream


def alert(text):
    """Send at most one task alert every 30 minutes per tool."""
    now = time.time()
    try:
        state = json.loads(ALERT_STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    if now - float(state.get(TOOL, 0)) < 1800:
        return
    state[TOOL] = now
    try:
        ALERT_STATE.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass
    try:
        import vela_alert
        vela_alert.deliver("[ALERT] " + text)
    except Exception as error:  # noqa: BLE001 - alerting must not crash the task
        print("alert failed:", type(error).__name__, file=sys.stderr)


def active_campaign():
    from contextlib import closing
    from vela.ads import store
    with closing(store.connect()) as connection:
        rows = connection.execute(
            "SELECT campaign_id FROM campaign_bindings"
            " WHERE effective_to IS NULL").fetchall()
    if len(rows) != 1:
        raise RuntimeError("need exactly one active campaign binding")
    return str(rows[0][0])


try:
    if TOOL == "guard":
        # One pass over every campaign that has an active binding: the fleet is
        # expected to grow, and a single-campaign task would leave the rest
        # unguarded.
        sys.argv = ["ads_guard.py", "check", "--all-bindings", "--commit", "--json"]
        from ads_guard import main
    elif TOOL == "keepalive":
        # Scope: every creator by default. A ping is one small GraphQL request
        # through the profile's resident proxy; the browser is never opened, so
        # covering the whole fleet costs almost nothing. Refreshing a dead
        # session is deliberately *not* part of the sweep: one revoke would
        # otherwise open one GPM profile per account. Set VELA_KEEPALIVE_SCOPE=linked
        # to fall back to the old behaviour (only accounts that own a live link).
        scope = (os.environ.get("VELA_KEEPALIVE_SCOPE") or "all").strip().lower()
        if scope == "linked":
            from contextlib import closing
            from vela.ads import store
            with closing(store.connect()) as connection:
                rows = connection.execute(
                    "SELECT DISTINCT o.creator_id FROM offers o"
                    " JOIN offer_versions v ON v.offer_id=o.id"
                    " WHERE o.status='open' AND v.link IS NOT NULL"
                    " AND v.link <> ''").fetchall()
            identities = sorted({str(int(str(row[0]).split("-")[-1]))
                                 for row in rows if str(row[0]).split("-")[-1].isdigit()})
            if not identities:
                raise RuntimeError("no open offer with a verified link for keepalive")
            sys.argv = ["ap_keepalive.py", "--identities", ",".join(identities),
                        "--all", "--json"]
        else:
            sys.argv = ["ap_keepalive.py", "--due", "--json"]
        from ap_keepalive import main
    elif TOOL == "digest":
        # The task runs often and the script decides: one message a day, only
        # after 07:00, so a missed slot cannot cost the whole day.
        import datetime as _dt
        now = _dt.datetime.now()
        if now.hour < 7:
            print("digest: before 07:00, nothing to send", file=sys.stderr)
            raise SystemExit(0)
        sys.argv = ["vela_digest.py", "send", "--once-per-day", "--json"]
        from vela_digest import main
    elif TOOL == "backup":
        # One backup a day is enough; a frequent task that checks is more
        # reliable than a daily task the machine may be asleep for.
        import time as _time
        folder = ROOT / ".local" / "backups"
        newest = max((p.stat().st_mtime for p in folder.glob("*.sqlite3")),
                     default=0) if folder.is_dir() else 0
        if _time.time() - newest < 20 * 3600:
            print("backup: a fresh copy already exists", file=sys.stderr)
            raise SystemExit(0)
        sys.argv = ["vela_backup.py", "create", "--json"]
        from vela_backup import main
    elif TOOL == "sweep":
        # A rolling sweep: ten stalest accounts every half hour, each under its
        # own timeout, skipping whatever cannot log in. Mail catches new collabs;
        # this catches everything else without ever hanging.
        sys.argv = ["ap_sync.py", "--batch", "10", "--timeout-seconds", "45",
                    "--budget-seconds", "900", "--json"]
        from ap_sync import main
    else:
        sys.argv = ["vela_daily.py", "--due", "--json"]
        from vela_daily import main
    code = int(main())
except SystemExit as error:
    code = int(error.code or 0)
except Exception as error:  # noqa: BLE001 - log and alert, never a dialog
    print("task crashed:", type(error).__name__, str(error)[:300], file=sys.stderr)
    purpose, doing = PURPOSE.get(TOOL, (TOOL, "chạy một bước"))
    alert("Vela " + purpose + ": lỗi không mong đợi (" + type(error).__name__ + ")\n"
          + "Nhiệm vụ: " + doing + "\n"
          + "Chi tiết: " + str(error)[:200] + "\n"
          + "Xem file " + str(LOG) + ".")
    code = 2
finally:
    try:
        stream.flush()
    except OSError:
        pass

if code:
    purpose, doing = PURPOSE.get(TOOL, (TOOL, "chạy một bước"))
    last = ""
    try:
        lines = [line for line in LOG.read_text(encoding="utf-8", errors="replace"
                                                ).splitlines() if line.strip()]
        last = lines[-1][:200] if lines else ""
    except OSError:
        last = ""
    alert("Vela " + purpose + ": dừng với mã " + str(code) + "\n"
          + "Nhiệm vụ: " + doing + "\n"
          + ("Dòng log cuối: " + last + "\n" if last else "")
          + "Xem file " + str(LOG) + " để biết chi tiết.")
raise SystemExit(code)
