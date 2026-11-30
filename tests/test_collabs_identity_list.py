from contextlib import redirect_stdout
import csv
import io
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_connections import CheckFailed
from corrected_identity_list import FINAL_COLUMNS, load_final_profile, read_rows
import prepare_shopify_pilot
import shopify_signup


class CollabsIdentityListTests(unittest.TestCase):
    alias = "creator@example.invalid"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.exported = Path(temp.name) / "identity-export.csv"
        self.final = Path(temp.name) / "final_identity_list.csv"
        self.row = [
            "1", self.alias, "Given", "Family", "yes", "1989-02-02",
            "United States", "Beauty | Lifestyle", "Skin Care | Makeup", "yes", "", "",
        ]

    def write_csv(self, path, columns, *rows):
        with path.open("w", encoding="utf-8-sig", newline="") as output:
            csv.writer(output).writerows((columns, *rows))

    def test_initialization_and_export_use_verified_rows_and_live_assignments(self):
        second = ["14", "second@example.invalid", *self.row[2:]]
        self.write_csv(self.final, FINAL_COLUMNS, self.row, second)
        original = self.final.read_bytes()
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        with patch.object(prepare_shopify_pilot, "FINAL_IDENTITY_LIST", self.final):
            prepare_shopify_pilot.initialize(db)
        self.assertEqual([tuple(r) for r in db.execute("SELECT id, alias FROM identity ORDER BY id")],
                         [(1, self.alias), (14, "second@example.invalid")])
        db.execute("UPDATE identity SET profile_id = 'test-profile' WHERE id = 14")
        with patch.object(shopify_signup, "FINAL_IDENTITY_LIST", self.final):
            shopify_signup.export_identities(db, self.exported)
            with self.assertRaises(FileExistsError):
                shopify_signup.export_identities(db, self.exported)
        self.assertEqual(read_rows(self.exported, FINAL_COLUMNS),
                         {1: [*self.row[:4], "no", *self.row[5:]], 14: second})
        self.assertEqual(self.final.read_bytes(), original)

    def test_verified_birthday_and_country_are_used_as_entered(self):
        self.write_csv(self.final, FINAL_COLUMNS, self.row)
        data = load_final_profile(self.final, 1, self.alias)
        self.assertEqual(data["date_of_birth"], "1989-02-02")
        self.assertEqual(data["country"], "United States")

    def test_rejects_wrong_alias_and_duplicate_ids(self):
        self.write_csv(self.final, FINAL_COLUMNS, self.row)
        with self.assertRaisesRegex(CheckFailed, "exact assigned email alias"):
            load_final_profile(self.final, 1, "different@example.invalid")
        self.write_csv(self.final, FINAL_COLUMNS, self.row, self.row)
        with self.assertRaisesRegex(CheckFailed, "duplicate identity ID"):
            load_final_profile(self.final, 1, self.alias)

    def test_collabs_action_uses_final_row_and_updates_its_checkpoint(self):
        self.row[5:10] = ["1992-11-02", "Canada", "Travel | Lifestyle", "Luggage", "no"]
        self.write_csv(self.final, FINAL_COLUMNS, self.row)
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE identity (id INTEGER, alias TEXT, profile_id TEXT)")
        db.execute("INSERT INTO identity VALUES (1, ?, 'test-profile')", (self.alias,))
        shopify_signup.current_run(db, 1)
        db.execute(
            "INSERT INTO signup_run (identity_id, alias, profile_id, stage, started_at, updated_at) "
            "VALUES (1, ?, 'test-profile', 'submitted', 1, 1)",
            (self.alias,),
        )

        with (
            patch.object(shopify_signup, "FINAL_IDENTITY_LIST", self.final),
            patch.object(shopify_signup, "load_config", return_value={}),
            patch.object(shopify_signup, "gpm_browser") as gpm,
            patch.object(shopify_signup, "collabs_login", return_value=True) as login,
            redirect_stdout(io.StringIO()),
        ):
            shopify_signup.run_action(db, SimpleNamespace(action="collabs", identity=1))

        gpm.assert_called_once_with({}, "test-profile")
        self.assertEqual(login.call_args.args[1:], (self.alias, {
            "alias": self.alias,
            "date_of_birth": "1992-11-02",
            "country": "Canada",
            "content_categories": ["Travel", "Lifestyle"],
            "product_types": ["Luggage"],
            "skip_values": False,
        }))
        self.assertEqual(shopify_signup.collabs_progress(db, 1)["stage"], "waiting_social")


if __name__ == "__main__":
    unittest.main()
