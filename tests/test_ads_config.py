import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vela.ads import config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / ".env"
        self.addCleanup(dict(os.environ).clear)  # no-op guard for patched env
        patcher = patch.dict(os.environ, {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, text):
        self.path.write_text(text, encoding="utf-8")

    def test_read_env_ignores_comments_and_strips_quotes(self):
        self.write("# comment\nA=1\nB = \"two\"\nexport C='three'\nbroken\n")
        values = config.read_env(self.path)
        self.assertEqual(values["A"], "1")
        self.assertEqual(values["B"], "two")
        self.assertEqual(values["C"], "three")
        self.assertNotIn("broken", values)

    def test_missing_file_yields_empty_mapping(self):
        self.assertEqual(config.read_env(Path(self.tmp.name) / "absent.env"), {})

    def test_load_reports_missing_names_not_values(self):
        self.write("GOOGLE_ADS_CLIENT_ID=abc\n")
        with self.assertRaises(config.ConfigError) as caught:
            config.load(self.path, require=("GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_REFRESH_TOKEN"))
        self.assertIn("GOOGLE_ADS_REFRESH_TOKEN", str(caught.exception))

    def test_load_refuses_placeholder_required_values(self):
        self.write("GOOGLE_ADS_CLIENT_ID=real\nGOOGLE_ADS_REFRESH_TOKEN=1//0gxxxxxxxxxxxxxxxx\n")
        with self.assertRaises(config.ConfigError) as caught:
            config.load(self.path, require=("GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_REFRESH_TOKEN"))
        self.assertIn("placeholder", str(caught.exception))
        self.assertIn("GOOGLE_ADS_REFRESH_TOKEN", str(caught.exception))

    def test_customer_ids_are_strictly_ten_digits(self):
        self.assertEqual(config.clean_customer_id("123-456-7890"), "1234567890")
        self.assertEqual(config.clean_customer_id("123 456 7890"), "1234567890")
        for bad in ("123456789", "12345678901", "ABC1234567890", "12345abc90", "12"):
            with self.assertRaises(config.ConfigError):
                config.clean_customer_id(bad)

    def test_environment_overrides_the_file_everywhere(self):
        self.write("GOOGLE_ADS_CUSTOMER_ID=1111111111\n")
        with patch.dict(os.environ, {"GOOGLE_ADS_CUSTOMER_ID": "2222222222"}):
            self.assertEqual(config.effective(self.path)["GOOGLE_ADS_CUSTOMER_ID"], "2222222222")
            self.assertFalse(config.placeholder_map(self.path)["GOOGLE_ADS_CUSTOMER_ID"])

    def test_api_version_defaults_and_validates(self):
        self.write("GOOGLE_ADS_CLIENT_ID=a\nGOOGLE_ADS_CLIENT_SECRET=b\n")
        self.assertEqual(config.load(self.path).api_version, "v26")
        self.write("GOOGLE_ADS_API_VERSION=26\n")
        with self.assertRaises(config.ConfigError):
            config.load(self.path)

    def test_placeholder_detection(self):
        self.assertTrue(config.looks_like_placeholder("1//0gxxxxxxxxxxxxxxxx"))
        self.assertTrue(config.looks_like_placeholder("1234567890"))
        self.assertTrue(config.looks_like_placeholder("your-customer-id"))
        self.assertFalse(config.looks_like_placeholder("2666152335"))
        self.assertFalse(config.looks_like_placeholder(""))

    def test_present_never_returns_values(self):
        self.write("GOOGLE_ADS_CLIENT_ID=secret-value\n")
        present = config.present(self.path)
        self.assertTrue(present["GOOGLE_ADS_CLIENT_ID"])
        self.assertFalse(present["GOOGLE_ADS_REFRESH_TOKEN"])
        self.assertNotIn("secret-value", str(present))

    def test_settings_repr_hides_credentials(self):
        values = dict(project="p", api_version="v26", login_customer_id="1112223333",
                      customer_id="4445556666", client_id="CLIENTID",
                      client_secret="CLIENTSECRET", refresh_token="REFRESHTOKEN")
        text = repr(config.AdsSettings(**values))
        for secret in ("CLIENTID", "CLIENTSECRET", "REFRESHTOKEN"):
            self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
