import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aff_support import FIXED_NOW, ready  # noqa: E402

from vela import store  # noqa: E402

from ap import config as ap_config  # noqa: E402
from aff import db, offers  # noqa: E402
from aff.errors import AffError  # noqa: E402
from scripts import aff_offers  # noqa: E402

LINK = "https://jeans4you.shop/VATHUD6740"


def update_link(path, link):
    catalog = store.connect(path)
    try:
        catalog.execute("UPDATE partnerships SET affiliate_link=? WHERE id='10553191'",
                        (link,))
        catalog.commit()
    finally:
        catalog.close()


class OffersTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.catalog_path, self.ads_path, self.ads, self.summary = ready(self.tmp.name)
        self.addCleanup(self.ads.close)

    def export(self, now=FIXED_NOW):
        catalog = db.open_catalog(self.catalog_path)
        try:
            return offers.export_offers(self.ads, catalog, now=now)
        finally:
            catalog.close()

    def test_export_reports_the_required_counts(self):
        self.assertEqual(self.summary["offers"], 5)
        self.assertEqual(self.summary["open"], 3)
        self.assertEqual(self.summary["link_states"]["retained"], 1)
        self.assertEqual(self.summary["link_states"]["no_link"], 4)
        self.assertEqual(self.summary["offers_with_link"], 1)
        self.assertEqual(self.summary["awaiting_link"], 2)
        self.assertEqual(self.summary["applications_missing_partnership"], 1)
        self.assertEqual(self.summary["draft_partnerships"], 1)
        self.assertEqual(self.summary["draft_without_application"], 1)
        self.assertEqual(self.summary["versions_created"], 5)

    def test_rerun_with_unchanged_data_writes_nothing(self):
        before = (self.ads.execute("SELECT count(*) FROM offers").fetchone()[0],
                  self.ads.execute("SELECT count(*) FROM offer_versions").fetchone()[0])
        again = self.export()
        self.assertEqual(again["offers_created"], 0)
        self.assertEqual(again["offers_updated"], 0)
        self.assertEqual(again["versions_created"], 0)
        self.assertEqual(again["versions_reused"], 0)
        self.assertEqual(again["versions_updated"], 0)
        after = (self.ads.execute("SELECT count(*) FROM offers").fetchone()[0],
                 self.ads.execute("SELECT count(*) FROM offer_versions").fetchone()[0])
        self.assertEqual(before, after)

    def test_new_version_only_when_terms_change_and_return_reuses_it(self):
        original = self.ads.execute(
            "SELECT * FROM offer_versions WHERE offer_id='offer-10553191'").fetchone()
        update_link(self.catalog_path, "https://jeans4you.shop/OTHER-CODE")
        changed = self.export("2026-12-02T01:00:00Z")
        self.assertEqual(changed["versions_created"], 1)
        self.assertEqual(self.ads.execute(
            "SELECT count(*) FROM offer_versions WHERE offer_id='offer-10553191'"
        ).fetchone()[0], 2)
        again = self.export("2026-12-02T02:00:00Z")
        self.assertEqual(again["versions_created"], 0)

        update_link(self.catalog_path, LINK)
        back = self.export("2026-12-02T03:00:00Z")
        self.assertEqual(back["versions_reused"], 1)
        self.assertEqual(back["versions_created"], 0)
        versions = self.ads.execute(
            "SELECT * FROM offer_versions WHERE offer_id='offer-10553191'"
            " ORDER BY effective_from, id").fetchall()
        self.assertEqual(len(versions), 2)
        current = versions[-1]
        self.assertEqual(current["checksum"], original["checksum"])
        self.assertEqual(current["effective_from"], "2026-12-02T03:00:00Z")

    def test_stored_link_is_retained_and_only_an_observation_confirms(self):
        version = self.ads.execute(
            "SELECT * FROM offer_versions WHERE offer_id='offer-10553191'").fetchone()
        self.assertEqual(version["link_state"], "retained")
        self.ads.execute(
            "INSERT INTO link_observations(offer_id, observed_at, state, deliberate,"
            " http_status, final_host, source) VALUES(?,?,?,?,?,?,?)",
            ("offer-10553191", "2026-12-02T01:00:00Z", "confirmed", 1, 200,
             "jeans4you.shop", offers.link_fingerprint(LINK)))
        confirmed = self.export("2026-12-02T02:00:00Z")
        self.assertEqual(confirmed["link_states"]["confirmed"], 1)
        version = self.ads.execute(
            "SELECT * FROM offer_versions WHERE offer_id='offer-10553191'").fetchone()
        self.assertEqual(version["link_state"], "confirmed")
        self.assertEqual(version["link_observed_at"], "2026-12-02T01:00:00Z")

        stale = self.export("2026-12-03T02:00:00Z")
        self.assertEqual(stale["link_states"]["stale"], 1)

    def test_confirmation_for_a_different_link_does_not_apply(self):
        self.ads.execute(
            "INSERT INTO link_observations(offer_id, observed_at, state, deliberate,"
            " http_status, final_host, source) VALUES(?,?,?,?,?,?,?)",
            ("offer-10553191", "2026-12-02T01:00:00Z", "confirmed", 1, 200,
             "other.example", offers.link_fingerprint("https://other.example/x")))
        summary = self.export("2026-12-02T02:00:00Z")
        self.assertEqual(summary["link_states"]["retained"], 1)
        self.assertEqual(summary["link_states"]["confirmed"], 0)

    def test_list_and_show(self):
        everything = offers.list_offers(self.ads)
        self.assertEqual(len(everything), 5)
        self.assertEqual(len(offers.list_offers(self.ads, status="open")), 3)
        self.assertEqual(len(offers.list_offers(self.ads, link_state="retained")), 1)
        item = offers.show_offer(self.ads, "10553191")
        self.assertEqual(item["id"], "offer-10553191")
        self.assertEqual(len(item["versions"]), 1)
        self.assertEqual(item["versions"][0]["link"], LINK)
        with self.assertRaises(AffError):
            offers.show_offer(self.ads, "missing")

    def test_cli_records_one_run_row_and_prints_one_object(self):
        captured = {}

        def fake_run(tool, scope, code, summary, started):
            captured.update({"tool": tool, "scope": scope, "code": code,
                             "summary": summary, "started": started})
            return 7

        with patch.object(aff_offers.config, "CATALOG_DB", self.catalog_path), \
                patch.object(ap_config, "CATALOG_DB", self.catalog_path), \
                patch.object(aff_offers.report, "record_run", side_effect=fake_run), \
                patch.object(sys, "argv", ["aff_offers.py", "export",
                                           "--db", str(self.ads_path)]), \
                redirect_stdout(io.StringIO()) as out:
            code = aff_offers.main()
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(payload["tool"], "aff_offers")
        self.assertEqual(payload["run"], 7)
        self.assertEqual(payload["results"][0]["offers"], 5)
        self.assertEqual(captured["tool"], "aff_offers")
        self.assertEqual(captured["scope"], "export")


if __name__ == "__main__":
    unittest.main()
