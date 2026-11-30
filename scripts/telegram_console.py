"""Private Telegram console for an existing Vela database. Python stdlib only."""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
COMMANDS = {
    "/status": ("status",),
    "/report": ("report",),
    "/pause": ("pause",),
    "/resume": ("resume",),
}
HELP = "Vela\n/status — trạng thái local\n/report — số liệu đã nhập\n/pause — tạm dừng luồng ghi nghiệp vụ local\n/resume — tiếp tục luồng ghi local\nKhông có lệnh điều khiển chiến dịch đang chạy trên Google."


def execute(db, message):
    command = message.strip()
    if command not in COMMANDS:
        return HELP
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONUTF8="1")
    for key in ("TELEGRAM_BOT_TOKEN", "DEEPSEEK_API_KEY", "GEMINI_API_KEY"):
        env.pop(key, None)
    try:
        result = subprocess.run(
            [sys.executable, "-m", "vela", "--db", str(db), *COMMANDS[command]],
            cwd=ROOT, env=env, text=True, encoding="utf-8",
            capture_output=True, timeout=30, check=False,
        )
    except subprocess.TimeoutExpired:
        return "Vela quá thời hạn phản hồi. Kiểm tra /status trước khi gửi lại."
    if result.returncode:
        return "Vela chưa hoàn tất lệnh. Kiểm tra CLI trên máy vận hành."
    return result.stdout.strip()[:1800] or "Đã xử lý."


def allowed_message(update, owner):
    msg = update.get("message", {})
    if (msg.get("chat", {}).get("type") == "private"
        and msg.get("chat", {}).get("id") == owner
        and msg.get("from", {}).get("id") == owner
        and isinstance(msg.get("text"), str)):
        return msg["text"]
    return None


class TelegramUnavailable(Exception):
    def __init__(self, delay=5):
        self.delay = delay


def telegram(token, method, fields):
    request = Request("https://api.telegram.org/bot" + token + "/" + method,
                      data=urlencode(fields).encode("utf-8"), method="POST")
    try:
        with urlopen(request, timeout=45) as response:
            result = json.load(response)
    except HTTPError as error:
        # HTTPError includes the credential-bearing URL. Never print that object.
        if error.code in (401, 404, 409):
            raise SystemExit("Kiểm tra token hoặc tiến trình khác đang nhận update cho bot này.") from None
        delay = 5
        if error.code == 429:
            try:
                delay = max(1, int(json.load(error)["parameters"]["retry_after"]))
            except (KeyError, ValueError, TypeError):
                pass
        raise TelegramUnavailable(delay) from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise TelegramUnavailable() from None
    if not result.get("ok"):
        raise TelegramUnavailable()
    return result["result"]


def serve(db, token, owner, daily_hour):
    # Keep the cursor separate from accounting. A replay of pause/resume sets
    # the same desired state. Queries may send a second reply after a crash.
    bot_key = hashlib.sha256(token.encode()).hexdigest()[:16]
    with sqlite3.connect(db.parent / ("telegram-" + bot_key + ".sqlite3")) as cursor_db:
        cursor_db.execute("CREATE TABLE IF NOT EXISTS position (id INTEGER PRIMARY KEY, next_id INTEGER NOT NULL)")
        cursor_db.execute("INSERT OR IGNORE INTO position VALUES (1, 0)")
        cursor_db.execute("CREATE TABLE IF NOT EXISTS daily_reports (day TEXT PRIMARY KEY)")
        cursor_db.commit()
        while True:
            offset = cursor_db.execute("SELECT next_id FROM position WHERE id=1").fetchone()[0]
            try:
                now = datetime.now(timezone(timedelta(hours=7)))
                today = now.date().isoformat()
                if (daily_hour is not None and now.hour >= daily_hour
                    and not cursor_db.execute("SELECT 1 FROM daily_reports WHERE day=?", (today,)).fetchone()):
                    answer = execute(db, "/report")
                    telegram(token, "sendMessage", {"chat_id": owner, "text": f"Tổng hợp lũy kế Vela · {today}\n{answer}"})
                    cursor_db.execute("INSERT OR IGNORE INTO daily_reports VALUES (?)", (today,))
                    cursor_db.commit()
                updates = telegram(token, "getUpdates", {
                    "timeout": 25, "offset": offset, "allowed_updates": '["message"]',
                })
                for update in updates:
                    message = allowed_message(update, owner)
                    if message is not None:
                        answer = execute(db, message)
                        telegram(token, "sendMessage", {"chat_id": owner, "text": answer})
                    cursor_db.execute("UPDATE position SET next_id=? WHERE id=1", (update["update_id"] + 1,))
                    cursor_db.commit()
            except TelegramUnavailable as error:
                print("Telegram tạm thời chưa phản hồi.", file=sys.stderr, flush=True)
                time.sleep(error.delay)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--local", choices=[*COMMANDS, "/help"],
                        help="Run a console command on this machine without contacting Telegram.")
    parser.add_argument("--daily-hour", type=int, choices=range(24), metavar="0..23",
                        help="Send one cumulative report a day from this hour in Vietnam.")
    args = parser.parse_args()
    db = args.db.resolve()
    if not db.is_file():
        parser.error("Khởi tạo DB Vela bằng CLI trước.")
    if args.local:
        print(execute(db, args.local))
        return
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    owner = os.getenv("VELA_TELEGRAM_USER_ID", "").strip()
    if not token or not owner.isdecimal() or int(owner) <= 0:
        parser.error("Cần TELEGRAM_BOT_TOKEN và VELA_TELEGRAM_USER_ID của chủ bot.")
    serve(db, token, int(owner), args.daily_hour)


if __name__ == "__main__":
    main()
