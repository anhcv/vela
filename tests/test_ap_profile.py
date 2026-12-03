import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from vela import applystore, store  # noqa: E402
from ap import profile  # noqa: E402


def creator(**overrides):
    record = {
        "id": "creator-0001", "identity_id": 1, "alias": "avery.adams@insightapps.io",
        "handle": "amitali53076", "birthday": "1989-07-16", "country": "United States",
        "content_categories": "Beauty | Lifestyle", "product_types": "Skin Care | Makeup",
    }
    record.update(overrides)
    return record


class ProfilePayloadTests(unittest.TestCase):
    def test_desired_profile_uses_verified_facts(self):
        desired = profile.desired_profile(creator())
        self.assertEqual(desired["displayName"], "amitali53076")
        self.assertEqual(desired["contactEmail"], "avery.adams@insightapps.io")
        self.assertEqual(desired["birthday"], "1989-07-16")
        self.assertEqual(desired["gender"], "PREFER_NOT_TO_SAY")
        self.assertEqual(desired["location"], {"country": "US"})
        self.assertTrue(desired["profileVisibility"])
        self.assertIn("skincare", desired["about"])

    def test_about_follows_the_content_niche(self):
        self.assertIn("outfits", profile.desired_profile(
            creator(content_categories="Fashion | Lifestyle"))["about"])
        self.assertIn("recipes", profile.desired_profile(
            creator(content_categories="Food & Drink | Lifestyle"))["about"])
        self.assertIn("tech", profile.desired_profile(
            creator(content_categories="Technology | Lifestyle"))["about"])
        self.assertIn("home decor", profile.desired_profile(
            creator(content_categories="Home & Living | Lifestyle"))["about"])

    def test_about_falls_back_without_a_known_category(self):
        self.assertEqual(profile.desired_profile(creator(content_categories=""))["about"],
                         profile.ABOUT_FALLBACK)

    def test_country_codes(self):
        self.assertEqual(profile.country_code("United States"), "US")
        self.assertEqual(profile.country_code("Canada"), "CA")
        self.assertEqual(profile.country_code("gb"), "GB")
        self.assertEqual(profile.country_code("Atlantis"), "")

    def test_plan_changes_only_fills_empty_fields(self):
        current = {
            "displayName": "", "contactEmail": "avery.adams@insightapps.io",
            "birthday": "1989-07-16", "gender": None, "about": "",
            "profileVisibility": False, "location": {"country": None},
        }
        changes = profile.plan_changes(current, profile.desired_profile(creator()))
        self.assertEqual(changes["displayName"], "amitali53076")
        self.assertNotIn("contactEmail", changes)
        self.assertNotIn("birthday", changes)
        self.assertEqual(changes["gender"], "PREFER_NOT_TO_SAY")
        self.assertEqual(changes["location"], {"country": "US"})
        self.assertTrue(changes["profileVisibility"])
        self.assertIn("about", changes)

    def test_plan_changes_never_replaces_a_human_value(self):
        current = {
            "displayName": "Avery A.", "contactEmail": "other@example.com",
            "birthday": "1990-01-01", "gender": "WOMAN",
            "about": "My own words.", "profileVisibility": True,
            "location": {"country": "CA"},
        }
        self.assertEqual(profile.plan_changes(current, profile.desired_profile(creator())), {})


class ProfileCheckpointTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = store.connect(Path(temp.name) / "vela.sqlite3", init=True)
        self.addCleanup(self.db.close)
        self.db.execute("INSERT INTO creators(id,consent_ref) VALUES('creator-0001','consent')")

    def test_schema_has_the_profile_checkpoint(self):
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone()[0], 9)
        row = self.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='creator_profiles'"
        ).fetchone()
        self.assertIsNotNone(row)

    def test_save_and_read_roundtrip(self):
        self.assertEqual(applystore.profile_record(self.db, 1)["state"], "none")
        applystore.save_profile(self.db, 1, "ready", display_name="amitali53076",
                                about="bio", changed_fields=["about"],
                                payload={"displayName": "amitali53076"})
        record = applystore.profile_record(self.db, 1)
        self.assertEqual(record["state"], "ready")
        self.assertEqual(record["changed_fields"], ["about"])
        self.assertEqual(record["payload"]["displayName"], "amitali53076")
        self.assertTrue(applystore.profile_ready(self.db, 1))
        applystore.save_profile(self.db, 1, "failed", user_errors="bad")
        self.assertEqual(applystore.profile_record(self.db, 1)["attempts"], 2)
        self.assertFalse(applystore.profile_ready(self.db, 1))

    def test_unknown_identity_returns_empty_defaults(self):
        record = applystore.profile_record(self.db, 99)
        self.assertEqual(record["state"], "none")
        self.assertEqual(record["changed_fields"], [])


class FakeClient:
    def __init__(self, current, errors=None, updated=None):
        self.current = current
        self.errors = errors or []
        self.updated = updated or {}
        self.calls = []

    def creator_profile(self):
        return {"profile": dict(self.current), "social_accounts": []}

    def update_profile(self, payload):
        self.calls.append(payload)
        self.current.update(payload["creatorProfile"])
        self.current.update(self.updated)
        return {"profile": dict(self.current), "user_errors": self.errors}


class EnsureProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = store.connect(Path(temp.name) / "vela.sqlite3", init=True)
        self.addCleanup(self.db.close)
        self.db.execute("INSERT INTO creators(id,consent_ref) VALUES('creator-0001','consent')")

    def test_plan_does_not_call_the_mutation(self):
        client = FakeClient({"displayName": "", "location": {"country": None}})
        result = profile.ensure_profile(self.db, client, {"id": 1}, creator(), commit=False)
        self.assertEqual(result["state"], "plan")
        self.assertEqual(client.calls, [])
        self.assertEqual(applystore.profile_record(self.db, 1)["state"], "none")

    def test_commit_fills_and_verifies_once(self):
        client = FakeClient({"displayName": "", "contactEmail": "",
                             "birthday": "", "gender": None, "about": "",
                             "profileVisibility": False, "location": {"country": None}})
        result = profile.ensure_profile(self.db, client, {"id": 1}, creator(), commit=True)
        self.assertEqual(result["state"], "updated")
        self.assertEqual(len(client.calls), 1)
        self.assertIn("creatorProfile", client.calls[0])
        self.assertIn("about", client.calls[0]["creatorProfile"])
        self.assertEqual(applystore.profile_record(self.db, 1)["state"], "ready")
        # A second run is a no-op and does not call the API again.
        again = profile.ensure_profile(self.db, client, {"id": 1}, creator(), commit=True)
        self.assertEqual(again["state"], "already")
        self.assertEqual(len(client.calls), 1)

    def test_ready_without_changes_is_recorded(self):
        current = profile.desired_profile(creator())
        current["location"] = {"country": "US"}
        client = FakeClient(current)
        result = profile.ensure_profile(self.db, client, {"id": 1}, creator(), commit=True)
        self.assertEqual(result["state"], "ready")
        self.assertEqual(client.calls, [])
        self.assertTrue(applystore.profile_ready(self.db, 1))

    def test_user_errors_mark_failed_and_raise(self):
        client = FakeClient({"displayName": "", "location": {"country": None}},
                            errors=[{"field": "about", "code": "INVALID",
                                     "message": "About is too long"}])
        with self.assertRaises(profile.ProfileError):
            profile.ensure_profile(self.db, client, {"id": 1}, creator(), commit=True)
        record = applystore.profile_record(self.db, 1)
        self.assertEqual(record["state"], "failed")
        self.assertIn("About is too long", record["user_errors"])


if __name__ == "__main__":
    unittest.main()
