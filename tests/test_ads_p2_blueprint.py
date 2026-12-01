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

from vela.ads import blueprint, econ, keywords, offer, store  # noqa: E402
from scripts import ads_blueprint  # noqa: E402

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "ads" / "jeans_us_keywords.csv"
START, END = "2026-12-03", "2026-12-09"


def rehash(payload):
    payload.pop("checksum", None)
    payload["checksum"] = store.digest(store.canonical(payload))
    return payload


def codes(payload):
    return [error["code"] for error in blueprint.validate_payload(payload)]


class BlueprintTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "ads.sqlite3"
        self.conn = ads_db(self.path)
        self.addCleanup(self.conn.close)
        add_offer(self.conn)
        self.offer = offer.load_offer(self.conn, "10553191")
        items = keywords.parse_csv(FIXTURE.read_text(encoding="utf-8-sig"))
        keyword_payload = keywords.build_set(
            self.offer["offer_id"], items, source="fixture:jeans-us",
            metric_type="search_volume", fetched_at="2026-12-02")
        stored = keywords.store_set(self.conn, keyword_payload)
        self.keyword_set = keywords.load_set(self.conn, stored["id"])
        self.economics = econ.evaluate(self.offer, 1_785_000)

    def payload(self, **overrides):
        return blueprint.build(self.offer, self.keyword_set, self.economics,
                               start_date=overrides.get("start_date", START),
                               end_date=overrides.get("end_date", END),
                               campaign_name_value=overrides.get("campaign_name"))

    def test_valid_blueprint_structure_and_money(self):
        payload = self.payload()
        self.assertEqual(blueprint.validate_payload(payload), [])
        self.assertEqual(len(payload["ad_groups"]), 3)
        self.assertEqual(sum(len(group["keywords"]) for group in payload["ad_groups"]), 50)
        self.assertEqual(sum(len(group["rsas"]) for group in payload["ad_groups"]), 6)
        campaign = payload["campaign"]
        self.assertEqual(campaign["name"], "VL-J4Y-US-SRCH-PROD-V01")
        self.assertEqual(campaign["budget_amount_vnd"], 450_000)
        self.assertEqual(campaign["daily_cap_vnd"], 1_000_000)
        self.assertEqual(campaign["total_cap_vnd"], 20_000_000)
        self.assertEqual(campaign["max_cpc_bid_vnd"], 500)
        self.assertEqual(campaign["start_date"], START)
        self.assertEqual(campaign["end_date"], END)
        self.assertEqual(campaign["geo"], "US")
        self.assertEqual(campaign["language"], "en")
        self.assertEqual(campaign["network"], "SEARCH")
        self.assertFalse(campaign["partner_network"])
        self.assertFalse(campaign["display_network"])
        self.assertEqual(payload["checksum"],
                         store.digest(store.canonical(
                             {k: v for k, v in payload.items() if k != "checksum"})))

    def test_bid_501_is_rejected_as_above_the_pilot_maximum(self):
        payload = self.payload()
        payload["campaign"]["max_cpc_bid_vnd"] = 501
        rehash(payload)
        self.assertIn("bid_above_pilot_max", codes(payload))

    def test_bid_1000_is_rejected_at_the_hard_ceiling(self):
        payload = self.payload()
        payload["campaign"]["max_cpc_bid_vnd"] = 1000
        rehash(payload)
        self.assertIn("bid_at_or_above_hard_ceiling", codes(payload))

    def test_more_than_fifteen_headlines_are_rejected(self):
        payload = self.payload()
        payload["ad_groups"][0]["rsas"][0]["headlines"] = [
            "Headline " + str(index) for index in range(16)]
        rehash(payload)
        self.assertIn("too_many_headlines", codes(payload))

    def test_headline_over_thirty_characters_is_rejected(self):
        payload = self.payload()
        payload["ad_groups"][0]["rsas"][0]["headlines"][0] = "This headline is far too long to fit"
        rehash(payload)
        self.assertIn("headline_too_long", codes(payload))

    def test_duplicate_headline_is_rejected(self):
        payload = self.payload()
        rsa = payload["ad_groups"][0]["rsas"][0]
        rsa["headlines"][1] = rsa["headlines"][0]
        rehash(payload)
        self.assertIn("duplicate_headline", codes(payload))

    def test_missing_url_is_rejected(self):
        payload = self.payload()
        payload["ad_groups"][0]["rsas"][0]["final_url"] = ""
        rehash(payload)
        self.assertIn("missing_url", codes(payload))

    def test_broad_keyword_is_rejected(self):
        payload = self.payload()
        payload["ad_groups"][0]["keywords"][0]["match_type"] = "BROAD"
        rehash(payload)
        self.assertIn("broad_match_not_allowed", codes(payload))

    def test_keyword_count_outside_range_is_rejected(self):
        payload = self.payload()
        payload["ad_groups"][0]["keywords"] = payload["ad_groups"][0]["keywords"][:9]
        rehash(payload)
        self.assertIn("keyword_count_out_of_range", codes(payload))

    def test_budget_and_tranche_are_invariants(self):
        payload = self.payload()
        payload["campaign"]["budget_amount_vnd"] = 500_000
        rehash(payload)
        self.assertIn("budget_mismatch", codes(payload))

        payload = self.payload()
        payload["campaign"]["end_date"] = "2026-12-10"
        rehash(payload)
        self.assertIn("tranche_not_seven_days", codes(payload))

    def test_store_is_idempotent_and_bumps_version_on_change(self):
        first = blueprint.store_blueprint(self.conn, self.payload())
        again = blueprint.store_blueprint(self.conn, self.payload())
        self.assertTrue(first["created"])
        self.assertFalse(again["created"])
        self.assertEqual(first["blueprint_id"], again["blueprint_id"])
        changed = self.payload(campaign_name="VL-J4Y-US-SRCH-PROD-V02")
        second = blueprint.store_blueprint(self.conn, changed)
        self.assertTrue(second["created"])
        self.assertEqual(second["version"], 2)
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM blueprints").fetchone()[0], 2)


class BlueprintCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "ads.sqlite3"
        self.conn = ads_db(self.path)
        self.addCleanup(self.conn.close)
        add_offer(self.conn)
        item = offer.load_offer(self.conn, "10553191")
        items = keywords.parse_csv(FIXTURE.read_text(encoding="utf-8-sig"))
        payload = keywords.build_set(item["offer_id"], items, source="fixture",
                                     metric_type="search_volume",
                                     fetched_at="2026-12-02")
        self.set_id = keywords.store_set(self.conn, payload)["id"]

    def test_cli_build_prints_one_object_and_records_a_run(self):
        captured = {}

        def fake_run(tool, scope, code, summary, started):
            captured.update({"tool": tool, "code": code})
            return 61

        with patch.object(ads_blueprint.report, "record_run", side_effect=fake_run), \
                patch.object(sys, "argv", [
                    "ads_blueprint.py", "build", "--offer", "10553191",
                    "--keyword-set", self.set_id, "--aov-vnd", "1785000",
                    "--start-date", START, "--end-date", END,
                    "--db", str(self.path)]), \
                redirect_stdout(io.StringIO()) as out:
            code = ads_blueprint.main()
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(payload["run"], 61)
        self.assertEqual(payload["results"][0]["version"], 1)
        self.assertEqual(payload["results"][0]["campaign"]["name"],
                         "VL-J4Y-US-SRCH-PROD-V01")
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM blueprints").fetchone()[0], 1)
        self.assertEqual(captured["tool"], "ads_blueprint")

    def test_cli_validate_rejects_an_invalid_file(self):
        bad = {"campaign": {"name": "BAD", "max_cpc_bid_vnd": 1000},
               "ad_groups": [], "negative_keywords": []}
        path = Path(self.tmp.name) / "bad.json"
        path.write_text(json.dumps(bad), encoding="utf-8")
        with patch.object(ads_blueprint.report, "record_run", return_value=62), \
                patch.object(sys, "argv", [
                    "ads_blueprint.py", "validate", "--file", str(path),
                    "--db", str(self.path)]), \
                redirect_stdout(io.StringIO()) as out:
            code = ads_blueprint.main()
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 1)
        self.assertFalse(payload["results"][0]["valid"])
        self.assertIn("campaign_name_invalid",
                      [error["code"] for error in payload["results"][0]["errors"]])


if __name__ == "__main__":
    unittest.main()
