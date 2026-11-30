import unittest
from unittest.mock import patch

from scripts import telegram_console as console


class TelegramConsoleTests(unittest.TestCase):
    def test_private_owner_only(self):
        msg = {"chat": {"type": "private", "id": 123}, "from": {"id": 123}, "text": "/status"}
        self.assertEqual(console.allowed_message({"message": msg}, 123), "/status")
        self.assertIsNone(console.allowed_message({"message": msg}, 124))
        self.assertIsNone(console.allowed_message({"message": {**msg, "from": {"id": 99}}}, 123))
        self.assertIsNone(console.allowed_message({"message": {**msg, "chat": {"type": "group", "id": 123}}}, 123))

    def test_unknown_text_cannot_run_command(self):
        with patch.object(console.subprocess, "run", side_effect=AssertionError):
            self.assertEqual(console.execute("unused", "/report & whoami"), console.HELP)
