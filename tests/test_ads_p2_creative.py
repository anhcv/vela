import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ads_p2_support import add_offer, ads_db  # noqa: E402

from vela.ads import creative  # noqa: E402
from scripts import ads_creative  # noqa: E402

OFFER = {"offer_id": "offer-10553191", "brand_name": "Jeans4you.shop",
         "link": "https://jeans4you.shop/VATHUD6740"}


class CreativeTemplateTests(unittest.TestCase):
    def test_template_produces_two_valid_rsas(self):
        rsas = creative.build_rsas(OFFER, category="Denim")
        self.assertEqual(len(rsas), 2)
        for rsa in rsas:
            self.assertEqual(len(rsa["headlines"]), 8)
            self.assertEqual(len(rsa["descriptions"]), 3)
            self.assertEqual(rsa["final_url"], OFFER["link"])
            self.assertTrue(all(len(text) <= 30 for text in rsa["headlines"]))
            self.assertTrue(all(len(text) <= 90 for text in rsa["descriptions"]))
            self.assertEqual(creative.validate_rsa(rsa), [])
        review = creative.review(rsas)
        self.assertTrue(review["valid"])

    def test_validator_rejects_more_than_fifteen_headlines(self):
        rsa = creative.build_rsas(OFFER)[0]
        rsa["headlines"] = ["Headline " + str(index) for index in range(16)]
        codes = [error["code"] for error in creative.validate_rsa(rsa)]
        self.assertIn("too_many_headlines", codes)

    def test_validator_rejects_a_headline_over_thirty_characters(self):
        rsa = creative.build_rsas(OFFER)[0]
        rsa["headlines"][0] = "This headline is far too long to fit"
        codes = [error["code"] for error in creative.validate_rsa(rsa)]
        self.assertIn("headline_too_long", codes)

    def test_validator_rejects_a_duplicate_headline(self):
        rsa = creative.build_rsas(OFFER)[0]
        rsa["headlines"][1] = rsa["headlines"][0]
        codes = [error["code"] for error in creative.validate_rsa(rsa)]
        self.assertIn("duplicate_headline", codes)

    def test_validator_rejects_a_missing_url(self):
        rsa = creative.build_rsas(OFFER)[0]
        rsa["final_url"] = ""
        codes = [error["code"] for error in creative.validate_rsa(rsa)]
        self.assertIn("missing_url", codes)


class CreativeCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "ads.sqlite3"
        self.conn = ads_db(self.path)
        self.addCleanup(self.conn.close)
        add_offer(self.conn)

    def test_cli_draft_prints_two_rsas_and_records_a_run(self):
        captured = {}

        def fake_run(tool, scope, code, summary, started):
            captured.update({"tool": tool, "code": code})
            return 51

        with patch.object(ads_creative.report, "record_run", side_effect=fake_run), \
                patch.object(sys, "argv", [
                    "ads_creative.py", "draft", "--offer", "10553191",
                    "--db", str(self.path)]), \
                redirect_stdout(io.StringIO()) as out:
            code = ads_creative.main()
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(payload["run"], 51)
        self.assertEqual(len(payload["results"][0]["rsas"]), 2)
        self.assertTrue(payload["results"][0]["review"]["valid"])
        self.assertEqual(captured["tool"], "ads_creative")

    def test_cli_review_rejects_invalid_copy(self):
        rsa = creative.build_rsas(OFFER)[0]
        rsa["headlines"] = rsa["headlines"][:2]      # too few
        path = Path(self.tmp.name) / "rsas.json"
        path.write_text(json.dumps({"rsas": [rsa]}), encoding="utf-8")
        with patch.object(ads_creative.report, "record_run", return_value=52), \
                patch.object(sys, "argv", [
                    "ads_creative.py", "review", "--file", str(path),
                    "--db", str(self.path)]), \
                redirect_stdout(io.StringIO()) as out:
            code = ads_creative.main()
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 1)
        self.assertFalse(payload["results"][0]["valid"])
        self.assertIn("too_few_headlines",
                      [error["code"] for error in payload["results"][0]["rsas"][0]["errors"]])


if __name__ == "__main__":
    unittest.main()
