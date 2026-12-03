"""The mail watcher is only useful if it reads the message correctly."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from scripts import collab_mail  # noqa: E402


def message(subject, html):
    import base64
    return {
        "id": "abc123",
        "internalDate": "1796260789000",
        "payload": {
            "headers": [
                {"name": "Subject", "value": subject},
                {"name": "To", "value": "owen.baker@insightapps.io"},
                {"name": "Delivered-To", "value": "anhc.direct@gmail.com"},
            ],
            "body": {"data": base64.urlsafe_b64encode(html.encode()).decode()},
        },
    }


BODY = """<html><head><link href="https://fonts.googleapis.com/css?family=Droid">
<style>@import url("http://www.w3.org/1999/xhtml");</style></head><body>
<p>We've approved your application. Link to share on social networks</p>
<p>lacemade.com/NEHAALI62717</p>
<p>You earn 10% on any product</p>
</body></html>"""


class ParseTest(unittest.TestCase):
    def test_brand_link_and_rate_are_read_from_the_message(self):
        parsed = collab_mail.parse_message(message("New collab with LaceMade", BODY))
        self.assertEqual(parsed["brand"], "LaceMade")
        self.assertEqual(parsed["link"], "https://lacemade.com/NEHAALI62717")
        self.assertEqual(parsed["percent"], 10.0)

    def test_an_alert_subject_carries_the_first_name(self):
        parsed = collab_mail.parse_message(message("New collab alert! Owen + Phone Loops", BODY))
        self.assertEqual(parsed["brand"], "Phone Loops")

    def test_font_and_namespace_urls_are_not_the_store(self):
        parsed = collab_mail.parse_message(message("New collab with LaceMade", BODY))
        self.assertNotIn("fonts.googleapis", parsed["link"])
        self.assertNotIn("w3.org", parsed["link"])

    def test_the_identity_is_matched_by_recipient(self):
        parsed = collab_mail.parse_message(message("New collab with LaceMade", BODY))
        aliases = {"owen.baker": 86}
        self.assertEqual(collab_mail.identity_for(parsed, aliases), 86)
        self.assertIsNone(collab_mail.identity_for(parsed, {"other": 1}))

    def test_a_missing_rate_stays_empty(self):
        parsed = collab_mail.parse_message(message("New collab with LaceMade", "<p>hi</p>"))
        self.assertIsNone(parsed["percent"])


if __name__ == "__main__":
    unittest.main()
