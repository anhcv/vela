import tempfile
import unittest
from pathlib import Path

from vela.ads import auth


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / ".env"

    def test_updates_a_plain_assignment(self):
        self.path.write_text("# keep me\nA=1\nGOOGLE_ADS_REFRESH_TOKEN=old\nB=2\n",
                             encoding="utf-8")
        result = auth.write_env_value(self.path, auth.ENV_KEY, "new-token")
        text = self.path.read_text(encoding="utf-8")
        self.assertTrue(result["updated"])
        self.assertFalse(result["inserted"])
        self.assertIn("GOOGLE_ADS_REFRESH_TOKEN=new-token", text)
        self.assertIn("# keep me", text)
        self.assertEqual(text.count("GOOGLE_ADS_REFRESH_TOKEN="), 1)

    def test_updates_export_prefixed_assignment(self):
        self.path.write_text("export GOOGLE_ADS_REFRESH_TOKEN=old\n", encoding="utf-8")
        result = auth.write_env_value(self.path, auth.ENV_KEY, "new")
        text = self.path.read_text(encoding="utf-8")
        self.assertTrue(result["updated"])
        self.assertEqual(text.count("GOOGLE_ADS_REFRESH_TOKEN="), 1)
        self.assertIn("export GOOGLE_ADS_REFRESH_TOKEN=new", text)

    def test_updates_spaced_assignment(self):
        self.path.write_text("GOOGLE_ADS_REFRESH_TOKEN = old\n", encoding="utf-8")
        result = auth.write_env_value(self.path, auth.ENV_KEY, "new")
        text = self.path.read_text(encoding="utf-8")
        self.assertTrue(result["updated"])
        self.assertEqual(text.count("GOOGLE_ADS_REFRESH_TOKEN"), 1)

    def test_appends_missing_key_once(self):
        self.path.write_text("A=1\n", encoding="utf-8")
        result = auth.write_env_value(self.path, auth.ENV_KEY, "token")
        self.assertTrue(result["inserted"])
        text = self.path.read_text(encoding="utf-8")
        self.assertEqual(text.count("GOOGLE_ADS_REFRESH_TOKEN="), 1)
        self.assertTrue(text.endswith("\n"))

    def test_preserves_crlf_line_endings(self):
        self.path.write_bytes(b"A=1\r\nGOOGLE_ADS_REFRESH_TOKEN=old\r\n")
        result = auth.write_env_value(self.path, auth.ENV_KEY, "new")
        raw = self.path.read_bytes()
        self.assertEqual(result["newline"], "crlf")
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        self.assertIn(b"GOOGLE_ADS_REFRESH_TOKEN=new", raw)

    def test_creates_file_when_absent(self):
        result = auth.write_env_value(self.path, auth.ENV_KEY, "token")
        self.assertTrue(result["inserted"])
        self.assertTrue(self.path.is_file())

    def test_mask_hides_the_middle(self):
        self.assertEqual(auth.mask("abcdefghijkl"), "abcd****ijkl")
        self.assertEqual(auth.mask("short"), "*****")
        self.assertEqual(auth.mask(""), "(empty)")

    def test_client_config_targets_installed_app(self):
        payload = auth.client_config("cid", "secret")
        self.assertIn("installed", payload)
        self.assertEqual(payload["installed"]["token_uri"], auth.TOKEN_URI)
        self.assertEqual(auth.SCOPE, "https://www.googleapis.com/auth/adwords")


if __name__ == "__main__":
    unittest.main()
