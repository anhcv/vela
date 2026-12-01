import csv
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

from vela.ads import keywords  # noqa: E402
from scripts import ads_keywords  # noqa: E402

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "ads" / "jeans_us_keywords.csv"


def fixture_text():
    return FIXTURE.read_text(encoding="utf-8-sig")


def rewrite(rows):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["keyword", "match_type", "ad_group",
                                                "search_volume", "competition"])
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


class KeywordParseTests(unittest.TestCase):
    def test_fixture_has_fifty_keywords_and_three_groups(self):
        items = keywords.parse_csv(fixture_text())
        self.assertEqual(len(items), 50)
        self.assertEqual({item["ad_group"] for item in items},
                         {"product", "category", "long_tail"})
        counts = {}
        for item in items:
            counts[item["ad_group"]] = counts.get(item["ad_group"], 0) + 1
        self.assertEqual(counts, {"product": 20, "category": 15, "long_tail": 15})
        self.assertEqual({item["match_type"] for item in items}, {"EXACT", "PHRASE"})

    def test_broad_match_is_rejected(self):
        rows = list(csv.DictReader(io.StringIO(fixture_text())))
        rows[0]["match_type"] = "BROAD"
        with self.assertRaises(keywords.KeywordError) as caught:
            keywords.parse_csv(rewrite(rows))
        self.assertEqual(caught.exception.code, "broad_match_not_allowed")

    def test_duplicate_keyword_is_rejected(self):
        rows = list(csv.DictReader(io.StringIO(fixture_text())))
        rows[1]["keyword"] = rows[0]["keyword"].upper()
        with self.assertRaises(keywords.KeywordError) as caught:
            keywords.parse_csv(rewrite(rows))
        self.assertEqual(caught.exception.code, "duplicate_keyword")

    def test_keyword_count_bounds_are_enforced(self):
        rows = list(csv.DictReader(io.StringIO(fixture_text())))[:39]
        with self.assertRaises(keywords.KeywordError) as caught:
            keywords.parse_csv(rewrite(rows))
        self.assertEqual(caught.exception.code, "keyword_count_out_of_range")

        extra = list(csv.DictReader(io.StringIO(fixture_text())))
        for index in range(11):
            row = dict(extra[index])
            row["keyword"] = "extra denim phrase " + str(index)
            extra.append(row)
        with self.assertRaises(keywords.KeywordError) as caught:
            keywords.parse_csv(rewrite(extra))
        self.assertEqual(caught.exception.code, "keyword_count_out_of_range")

    def test_missing_column_is_rejected(self):
        text = "keyword,match_type\nmens jeans,EXACT\n"
        with self.assertRaises(keywords.KeywordError) as caught:
            keywords.parse_csv(text)
        self.assertEqual(caught.exception.code, "csv_header")

    def test_metric_type_and_source_are_required_in_the_payload(self):
        items = keywords.parse_csv(fixture_text())
        with self.assertRaises(keywords.KeywordError):
            keywords.build_set("offer-1", items, source="", metric_type="search_volume",
                               fetched_at="2026-12-02")
        with self.assertRaises(keywords.KeywordError):
            keywords.build_set("offer-1", items, source="csv", metric_type="",
                               fetched_at="2026-12-02")


class KeywordStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "ads.sqlite3"
        self.conn = ads_db(self.path)
        self.addCleanup(self.conn.close)
        add_offer(self.conn)
        self.items = keywords.parse_csv(fixture_text())

    def payload(self, source="tests/fixtures/ads/jeans_us_keywords.csv",
                metric_type="search_volume", fetched_at="2026-12-02"):
        return keywords.build_set("offer-10553191", self.items, source=source,
                                  metric_type=metric_type, fetched_at=fetched_at)

    def test_store_is_idempotent_and_records_provenance(self):
        payload = self.payload()
        first = keywords.store_set(self.conn, payload)
        second = keywords.store_set(self.conn, payload)
        self.assertTrue(first["created"])
        self.assertFalse(second["created"])
        self.assertEqual(first["id"], second["id"])
        row = self.conn.execute("SELECT * FROM keyword_sets WHERE id=?",
                                (first["id"],)).fetchone()
        self.assertEqual(row["source"], payload["source"])
        self.assertEqual(row["metric_type"], "search_volume")
        self.assertEqual(row["fetched_at"], "2026-12-02")
        self.assertEqual(row["market"], "US")
        self.assertEqual(row["language"], "en")
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM keyword_sets").fetchone()[0], 1)

    def test_score_reports_counts_and_shares(self):
        payload = self.payload()
        result = keywords.score(payload)
        self.assertEqual(result["count"], 50)
        self.assertEqual(result["match_types"], {"PHRASE": 30, "EXACT": 20})
        self.assertEqual(result["groups"], {"product": 20, "category": 15,
                                            "long_tail": 15})
        self.assertEqual(result["exact_share"], 0.4)
        self.assertEqual(result["long_tail_share"], 0.3)

    def test_load_latest_set(self):
        stored = keywords.store_set(self.conn, self.payload())
        loaded = keywords.load_set(self.conn, "offer-10553191")
        self.assertEqual(loaded["id"], stored["id"])
        self.assertEqual(loaded["payload"]["count"], 50)

    def test_cli_import_prints_one_object_and_records_a_run(self):
        captured = {}

        def fake_run(tool, scope, code, summary, started):
            captured.update({"tool": tool, "scope": scope, "code": code})
            return 41

        with patch.object(ads_keywords.report, "record_run", side_effect=fake_run), \
                patch.object(sys, "argv", [
                    "ads_keywords.py", "import", "--offer", "10553191",
                    "--file", str(FIXTURE), "--source", "fixture:jeans-us",
                    "--metric-type", "search_volume", "--fetched-at", "2026-12-02",
                    "--db", str(self.path)]), \
                redirect_stdout(io.StringIO()) as out:
            code = ads_keywords.main()
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(payload["run"], 41)
        self.assertEqual(payload["results"][0]["count"], 50)
        self.assertEqual(payload["results"][0]["source"], "fixture:jeans-us")
        self.assertEqual(captured["tool"], "ads_keywords")

    def test_cli_plan_defaults_source_and_metric(self):
        with patch.object(ads_keywords.report, "record_run", return_value=42), \
                patch.object(sys, "argv", [
                    "ads_keywords.py", "plan", "--offer", "10553191",
                    "--file", str(FIXTURE), "--db", str(self.path)]), \
                redirect_stdout(io.StringIO()) as out:
            code = ads_keywords.main()
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertTrue(payload["results"][0]["source"].startswith("seed:"))
        self.assertEqual(payload["results"][0]["metric_type"], "none")
        self.assertEqual(payload["results"][0]["fetched_at"],
                         keywords.today_iso())


if __name__ == "__main__":
    unittest.main()
