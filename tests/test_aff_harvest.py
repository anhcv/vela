import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aff_support import (FIXTURE, FakeClient, analytics_node, analytics_page,  # noqa: E402
                         fixture_payload, ready)

from ap import api  # noqa: E402
from aff import db, harvest  # noqa: E402
from aff.errors import AffError  # noqa: E402
from scripts import aff_harvest  # noqa: E402

CREATOR = {"id": "creator-0015", "identity_id": 15, "profile_id": "p15",
           "handle": "vathud6740"}


def write_payload(folder, payload, name="report.json"):
    path = Path(folder) / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


class PaginatorTests(unittest.TestCase):
    def test_page_that_claims_another_page_without_a_cursor_is_an_error(self):
        client = FakeClient(analytics=[analytics_page(
            [analytics_node(commission="9.00", orders=9, visits=90)],
            has_next=True, end_cursor=None)])
        with self.assertRaises(harvest.PageError) as caught:
            harvest.collect_analytics(harvest.fetch_analytics_page(client, 100), 100)
        self.assertEqual(len(caught.exception.rows), 1)
        self.assertIn("cursor", caught.exception.note)
        self.assertFalse(caught.exception.rows == [])

    def test_terminal_page_with_a_cursor_is_still_terminal(self):
        client = FakeClient(analytics=[analytics_page(
            [analytics_node()], has_next=False, end_cursor="still-here")])
        rows, pages, terminal = harvest.collect_analytics(
            harvest.fetch_analytics_page(client, 100), 100)
        self.assertEqual(len(rows), 1)
        self.assertEqual(pages, 1)
        self.assertTrue(terminal)

    def test_paginator_follows_the_cursor_to_a_terminal_page(self):
        client = FakeClient(analytics=[
            analytics_page([analytics_node()], has_next=True, end_cursor="page-2"),
            analytics_page([analytics_node(orders=2)], has_next=False, end_cursor=None),
        ])
        rows, pages, terminal = harvest.collect_analytics(
            harvest.fetch_analytics_page(client, 100), 100)
        self.assertEqual(len(rows), 2)
        self.assertEqual(pages, 2)
        self.assertTrue(terminal)
        self.assertEqual(client.calls[0][1], {"first": 100, "after": None})
        self.assertEqual(client.calls[1][1], {"first": 100, "after": "page-2"})


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.catalog_path, self.ads_path, self.ads, _ = ready(self.tmp.name)
        self.addCleanup(self.ads.close)

    def import_payload(self, payload, now="2026-12-02T18:00:00Z"):
        safe = "".join(character for character in now if character.isdigit())
        path = write_payload(self.tmp.name, payload, name="report-" + safe + ".json")
        catalog = db.open_catalog(self.catalog_path)
        try:
            return harvest.import_file(self.ads, catalog, path, now=now)
        finally:
            catalog.close()

    def watermark(self):
        return self.ads.execute(
            "SELECT * FROM report_watermarks WHERE tool='aff_harvest'"
            " AND report_type='file:fixture:four_captures'").fetchone()

    def test_file_import_cannot_claim_collabs_api(self):
        with self.assertRaises(harvest.AffError) as caught:
            self.import_payload(fixture_payload(source="collabs_api"))
        self.assertEqual(caught.exception.reason, "source_reserved")

    def test_four_capture_series_and_replay(self):
        result = self.import_payload(fixture_payload())
        self.assertEqual(result["stored"], 4)
        self.assertEqual(result["skipped"], 0)
        replay = self.import_payload(fixture_payload(), now="2026-12-02T18:05:00Z")
        self.assertEqual(replay["stored"], 0)
        self.assertEqual(replay["skipped"], 4)
        rows = self.ads.execute(
            "SELECT capture_id, observation_state, commission_amount FROM aff_snapshots"
            " ORDER BY id").fetchall()
        self.assertEqual(len(rows), 4)
        self.assertEqual([row["commission_amount"] for row in rows], [100, 900, 120, 110])
        self.assertEqual(self.watermark()["last_complete_date"], "2026-12-02T17:00:00Z")
        self.assertEqual(self.watermark()["state"], "complete")

    def test_partial_capture_never_advances_the_watermark(self):
        payload = fixture_payload()
        payload["captures"] = payload["captures"][:2]      # 09:00 complete, noon partial
        first = self.import_payload(payload)
        self.assertEqual(first["stored"], 2)
        mark = self.watermark()
        self.assertEqual(mark["last_complete_date"], "2026-12-02T09:00:00Z")
        self.assertEqual(mark["state"], "partial")

        retry = fixture_payload()
        retry["captures"] = [retry["captures"][2]]        # 12:00 complete retry
        second = self.import_payload(retry, now="2026-12-02T12:05:00Z")
        self.assertEqual(second["stored"], 1)
        mark = self.watermark()
        self.assertEqual(mark["last_complete_date"], "2026-12-02T12:00:00Z")
        self.assertEqual(mark["state"], "complete")

    def test_complete_capture_wins_a_same_timestamp_watermark_tie(self):
        payload = fixture_payload()
        payload["captures"] = payload["captures"][:3]   # partial and complete both 12:00
        result = self.import_payload(payload)
        self.assertEqual(result["stored"], 3)
        mark = self.watermark()
        self.assertEqual(mark["last_complete_date"], "2026-12-02T12:00:00Z")
        self.assertEqual(mark["state"], "complete")

    def test_missing_observation_state_is_a_contract_error(self):
        payload = fixture_payload()
        del payload["captures"][0]["observation_state"]
        with self.assertRaises(AffError) as caught:
            self.import_payload(payload)
        self.assertEqual(caught.exception.reason, "contract")

    def test_reused_capture_id_with_different_data_is_refused(self):
        self.import_payload(fixture_payload())
        changed = fixture_payload()
        changed["captures"][2]["commission_amount"] = 121
        with self.assertRaises(AffError) as caught:
            self.import_payload(changed, now="2026-12-02T18:10:00Z")
        self.assertEqual(caught.exception.reason, "capture_conflict")
        amount = self.ads.execute(
            "SELECT commission_amount FROM aff_snapshots WHERE capture_id=?",
            ("cap-20261202T120000Z",)).fetchone()[0]
        self.assertEqual(amount, 120)

    def test_cli_import_records_one_run_row(self):
        captured = {}
        path = write_payload(self.tmp.name, fixture_payload(),
                             name="fixture-report.json")

        def fake_run(tool, scope, code, summary, started):
            captured.update({"tool": tool, "code": code})
            return 9

        with patch.object(aff_harvest.report, "record_run", side_effect=fake_run), \
                patch.object(sys, "argv", [
                    "aff_harvest.py", "import", "--file", str(path),
                    "--catalog", str(self.catalog_path), "--db", str(self.ads_path)]), \
                redirect_stdout(io.StringIO()) as out:
            code = aff_harvest.main()
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(payload["run"], 9)
        self.assertEqual(payload["ok"], 4)
        self.assertEqual(captured["tool"], "aff_harvest")


class RunAccountTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.catalog_path, self.ads_path, self.ads, _ = ready(self.tmp.name)
        self.addCleanup(self.ads.close)

    def test_complete_read_stores_the_capture_and_payouts(self):
        client = FakeClient(analytics=[analytics_page(
            [analytics_node(commission="1.20", orders=6, visits=60)])])
        result = harvest.run_account(
            self.ads, CREATOR, client, now="2026-12-02T09:00:00Z",
            capture_id="cap-live-1", observed_at="2026-12-02T09:00:00Z")
        self.assertEqual(result["observation_state"], "complete")
        self.assertTrue(result["terminal_page"])
        self.assertEqual(result["stored"], 1)
        self.assertEqual(result["payouts"]["rows"], 3)
        row = self.ads.execute("SELECT * FROM aff_snapshots").fetchone()
        self.assertEqual(row["commission_amount"], 120)
        self.assertEqual(row["observation_state"], "complete")
        mark = self.ads.execute(
            "SELECT * FROM report_watermarks WHERE report_type='collabs_analytics'"
        ).fetchone()
        self.assertEqual(mark["last_complete_date"], "2026-12-02T09:00:00Z")

    def test_partial_read_is_stored_and_keeps_the_complete_watermark(self):
        complete = FakeClient(analytics=[analytics_page(
            [analytics_node(commission="1.00", orders=5, visits=50)])])
        harvest.run_account(self.ads, CREATOR, complete,
                            now="2026-12-02T09:00:00Z",
                            capture_id="cap-live-1",
                            observed_at="2026-12-02T09:00:00Z")
        partial = FakeClient(analytics=[analytics_page(
            [analytics_node(commission="9.00", orders=9, visits=90)],
            has_next=True, end_cursor=None)])
        result = harvest.run_account(self.ads, CREATOR, partial,
                                     now="2026-12-02T12:00:00Z",
                                     capture_id="cap-live-2",
                                     observed_at="2026-12-02T12:00:00Z")
        self.assertEqual(result["observation_state"], "partial")
        self.assertFalse(result["terminal_page"])
        self.assertEqual(result["stored"], 1)
        mark = self.ads.execute(
            "SELECT * FROM report_watermarks WHERE report_type='collabs_analytics'"
        ).fetchone()
        self.assertEqual(mark["last_complete_date"], "2026-12-02T09:00:00Z")
        self.assertEqual(mark["state"], "partial")
        partial_row = self.ads.execute(
            "SELECT * FROM aff_snapshots WHERE capture_id='cap-live-2'").fetchone()
        self.assertEqual(partial_row["commission_amount"], 900)
        self.assertEqual(partial_row["observation_state"], "partial")

    def test_auth_failure_is_a_human_blocker(self):
        client = FakeClient(error=api.AuthError("expired"))
        with self.assertRaises(AffError) as caught:
            harvest.run_account(self.ads, CREATOR, client,
                                now="2026-12-02T12:00:00Z",
                                capture_id="cap-live-3",
                                observed_at="2026-12-02T12:00:00Z")
        self.assertEqual(caught.exception.exit_code, 2)
        self.assertEqual(caught.exception.reason, "auth_expired")
        mark = self.ads.execute(
            "SELECT state FROM report_watermarks WHERE report_type='collabs_analytics'"
        ).fetchone()
        self.assertEqual(mark["state"], "failed")


if __name__ == "__main__":
    unittest.main()
