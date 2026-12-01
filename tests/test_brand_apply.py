import contextlib
import csv
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from vela import applystore, catalog, policy, store  # noqa: E402
from ap import api, draft  # noqa: E402


class PolicyTests(unittest.TestCase):
    def check(self, categories, name, expected):
        status, reason, rules = policy.classify(json.dumps(categories), name)
        self.assertEqual(status, expected, (categories, name, reason, rules))
        self.assertTrue(reason)

    def test_categories(self):
        self.check(["TOBACCO_AND_VAPE|TOBACCO_AND_VAPE"], "Anything", policy.PROHIBITED)
        self.check(["MATURE|MATURE"], "Anything", policy.PROHIBITED)
        self.check(["HEALTH_AND_WELLNESS|HEALTH_AND_WELLNESS"], "Anything", policy.RESTRICTED)
        self.check(["CLOTHING_AND_ACCESSORIES|WOMENS_CLOTHING"], "Plain Tee", policy.ALLOWED)
        self.check([], "Unknown", policy.UNKNOWN)

    def test_name_overrides(self):
        self.check(["CLOTHING_AND_ACCESSORIES|WOMENS_CLOTHING"], "Vape Nation", policy.PROHIBITED)
        self.check(["CLOTHING_AND_ACCESSORIES|WOMENS_CLOTHING"], "Napa Wine Co", policy.RESTRICTED)
        self.check(["BEAUTY|BEAUTY"], "Glow Botox Clinic", policy.RESTRICTED)
        self.check(["CLOTHING_AND_ACCESSORIES|WOMENS_CLOTHING"], "Lingerie Lab", policy.RESTRICTED)
        self.check(["AUTOMOTIVE|AUTOMOTIVE"], "GPS Tracker Pro", policy.RESTRICTED)

    def test_conflicting_categories_use_worst_case(self):
        pairs = ["BEAUTY|BEAUTY", "TOBACCO_AND_VAPE|TOBACCO_AND_VAPE"]
        self.check(pairs, "Mixed", policy.PROHIBITED)


class CatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = store.connect(self.root / "vela.sqlite3", init=True)

    def tearDown(self):
        self.db.close()

    def write_full(self, rows):
        path = self.root / "full.csv"
        with path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=catalog.FULL_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_enrich_policy_and_audit(self):
        path = self.write_full([
            {"brand_name": "Plain Tee", "application_url": "https://collabs.shopify.com/application/abc",
             "external_id": "brand-1", "agency_gid": "gid://dovetale-api/Agency/1", "agency_id": "1",
             "store_id": "10", "shopify_store_id": "100", "category_filter": "WOMENS_CLOTHING",
             "product_category": "CLOTHING_AND_ACCESSORIES",
             "categories_all": '["WOMENS_CLOTHING|CLOTHING_AND_ACCESSORIES"]',
             "name_status": "verified", "source_rows": "2", "name_conflict": "0", "gid_conflict": "0"},
            {"brand_name": "Vape Nation", "application_url": "https://collabs.shopify.com/application/def",
             "external_id": "brand-2", "agency_gid": "gid://dovetale-api/Agency/2", "agency_id": "2",
             "store_id": "", "shopify_store_id": "", "category_filter": "TOBACCO_AND_VAPE",
             "product_category": "TOBACCO_AND_VAPE",
             "categories_all": '["TOBACCO_AND_VAPE|TOBACCO_AND_VAPE"]',
             "name_status": "verified", "source_rows": "1", "name_conflict": "0", "gid_conflict": "0"},
        ])
        result = catalog.enrich(self.db, path)
        self.assertEqual(result["inserted"], 2)
        screen = catalog.policy_scan(self.db)
        self.assertEqual(screen["by_status"][policy.PROHIBITED], 1)
        self.assertEqual(screen["by_status"][policy.ALLOWED], 1)
        audit = catalog.audit(self.db)
        self.assertEqual(audit["brands"], 2)
        self.assertEqual(audit["with_category"], 2)

    def test_policy_scan_dry_run_does_not_write(self):
        self.db.execute("INSERT INTO brands(id,name,application_url) VALUES('b','B','https://x.test')")
        result = catalog.policy_scan(self.db, apply_changes=False)
        self.assertEqual(result["scanned"], 1)
        self.assertEqual(self.db.execute("SELECT policy_status FROM brands").fetchone()[0], "unknown")

    def test_selection_excludes_prohibited_and_approved_brands(self):
        self.db.execute("INSERT INTO creators(id,consent_ref) VALUES('c','consent')")
        insert = "INSERT INTO brands(id,name,application_url,policy_status,approved_creator) VALUES(?,?,?,?,?)"
        self.db.execute(insert, ("b1", "Allowed", "https://a.test", "allowed", None))
        self.db.execute(insert, ("b2", "Blocked", "https://b.test", "prohibited", None))
        self.db.execute(insert, ("b3", "Approved", "https://c.test", "allowed", "other"))
        rows = applystore.candidate_rows(self.db, "c", purpose="survey")
        self.assertEqual([row["id"] for row in rows], ["b1"])
        store.application(self.db, "c", "b1", "submitted", "")
        self.assertEqual(applystore.candidate_rows(self.db, "c", purpose="survey"), [])

    def test_restricted_brands_are_out_of_the_default_pool(self):
        self.db.execute("INSERT INTO creators(id,consent_ref) VALUES('c','consent')")
        self.db.execute("INSERT INTO brands(id,name,application_url,policy_status)"
                        " VALUES('r','Review','https://r.test','restricted')")
        self.assertEqual(applystore.candidate_rows(self.db, "c"), [])
        self.assertEqual(len(applystore.candidate_rows(self.db, "c", purpose="survey",
                                                       include_restricted=True)), 1)

    def test_brand_claim_and_applied_slot(self):
        self.db.execute("INSERT INTO creators(id,consent_ref) VALUES('c1','consent'),('c2','consent')")
        self.db.execute("INSERT INTO brands(id,name,application_url,policy_status)"
                        " VALUES('b','B','https://b.test','allowed')")
        self.assertTrue(applystore.claim_brand(self.db, "b", "c1"))
        self.assertFalse(applystore.claim_brand(self.db, "b", "c2"))
        self.assertEqual(applystore.candidate_rows(self.db, "c2", purpose="survey"), [])
        applystore.release_brand(self.db, "b", "c1")
        self.assertEqual(len(applystore.candidate_rows(self.db, "c2", purpose="survey")), 1)
        store.application(self.db, "c1", "b", "submitted", "")
        self.assertEqual(self.db.execute("SELECT applied_creator FROM brands WHERE id='b'").fetchone()[0],
                         "c1")
        self.assertEqual(applystore.candidate_rows(self.db, "c2", purpose="survey"), [])

    def test_partnership_and_links(self):
        self.db.execute("INSERT INTO creators(id,consent_ref) VALUES('c','consent')")
        self.db.execute("INSERT INTO brands(id,name,application_url,policy_status)"
                        " VALUES('b','B','https://b.test','allowed')")
        node = {"id": "p1", "status": "PENDING", "partnershipState": "PENDING",
                "appliedOn": "2026-11-30",
                "partnershipBrand": {"name": "B", "currency": {"isoCode": "USD"},
                                     "holdingPeriod": 30},
                "affiliateOffer": {}}
        profile = {"id": "p1", "status": "APPROVED", "partnershipState": "JOINED",
                   "appliedOn": "2026-11-30",
                   "partnershipBrand": {"name": "B", "currency": {"isoCode": "USD"},
                                        "holdingPeriod": 30},
                   "affiliateOffer": {"affiliateCode": "ABC", "affiliateLink": "https://b.test/a",
                                      "commissionRules": [{"type": "PERCENT", "value": 10}]}}
        applystore.save_partnership(self.db, "c", "b", node)
        applystore.save_partnership(self.db, "c", "b", node, profile=profile)
        links = applystore.links(self.db)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["affiliate_link"], "https://b.test/a")
        self.assertEqual(links[0]["affiliate_code"], "ABC")
        self.assertIn("PERCENT", links[0]["commission_rules"])

    def test_keepalive_due_and_record(self):
        self.db.execute("INSERT INTO creators(id,consent_ref,identity_id,handle)"
                        " VALUES('c7','consent',7,'@h')")
        applystore.save_keepalive(self.db, 7, True, "", 3600)
        state = applystore.keepalive_state(self.db, 7)
        self.assertTrue(state["next_due_at"])
        self.assertEqual(applystore.keepalive_due(self.db, 3600, [7]), [])
        self.db.execute("UPDATE session_keepalive SET next_due_at='2000-01-01T00:00:00.000Z'"
                        " WHERE identity_id=7")
        self.assertEqual(len(applystore.keepalive_due(self.db, 3600, [7])), 1)

    def test_recycle_declined_releases_slot_and_answers(self):
        self.db.execute("INSERT INTO creators(id,consent_ref) VALUES('c','consent')")
        self.db.execute("INSERT INTO brands(id,name,application_url,policy_status)"
                        " VALUES('b','B','https://b.test','allowed')")
        store.application(self.db, "c", "b", "submitted", "")
        store.application(self.db, "c", "b", "declined", "")
        applystore.save_answers(self.db, "b", "persona", {"1": "x"}, "test")
        self.db.execute("UPDATE brands SET applied_at='2000-01-01T00:00:00.000Z' WHERE id='b'")
        result = applystore.recycle_brands(self.db, declined_days=30)
        self.assertEqual(result["recycled"], 1)
        row = self.db.execute("SELECT applied_creator, recycle_count FROM brands WHERE id='b'").fetchone()
        self.assertIsNone(row[0])
        self.assertEqual(row[1], 1)
        self.assertIsNone(applystore.get_answers(self.db, "b", "persona"))
        self.assertEqual(self.db.execute("SELECT count(*) FROM brand_recycles").fetchone()[0], 1)

    def test_recycle_never_touches_approved(self):
        self.db.execute("INSERT INTO creators(id,consent_ref) VALUES('c','consent')")
        self.db.execute("INSERT INTO brands(id,name,application_url,policy_status)"
                        " VALUES('b','B','https://b.test','allowed')")
        store.application(self.db, "c", "b", "approved", "https://b.test/a")
        self.db.execute("UPDATE brands SET applied_at='2000-01-01T00:00:00.000Z' WHERE id='b'")
        result = applystore.recycle_brands(self.db, declined_days=30, pending_days=30)
        self.assertEqual(result["recycled"], 0)

    def test_terminal_survey_states_are_skipped_until_reset(self):
        self.db.execute("INSERT INTO creators(id,consent_ref) VALUES('c','consent')")
        self.db.execute("INSERT INTO brands(id,name,application_url,policy_status)"
                        " VALUES('b','B','https://b.test','allowed')")
        applystore.save_survey(self.db, "b", {"state": "closed", "reason": "unauthorized",
                                              "brand": None, "survey": None})
        self.assertEqual(applystore.candidate_rows(self.db, "c", purpose="survey"), [])
        row = self.db.execute("SELECT survey_reason, survey_attempts FROM brands WHERE id='b'").fetchone()
        self.assertEqual(row[0], "unauthorized")
        self.assertEqual(row[1], 1)
        applystore.reset_survey(self.db, "b")
        self.assertEqual(len(applystore.candidate_rows(self.db, "c", purpose="survey")), 1)

    def test_cohort_week_is_recorded(self):
        self.db.execute("INSERT INTO creators(id,consent_ref) VALUES('c','consent')")
        self.db.execute("INSERT INTO brands(id,name,application_url,policy_status)"
                        " VALUES('b','B','https://b.test','allowed')")
        store.application(self.db, "c", "b", "submitted", "")
        week = self.db.execute("SELECT cohort_week FROM applications").fetchone()[0]
        self.assertRegex(week, r"^\d{4}-W\d{2}$")

    def test_quota_counts_rolling_week(self):
        self.db.execute("INSERT INTO creators(id,consent_ref,identity_id) VALUES('c','consent',7)")
        self.db.execute("INSERT INTO brands(id,name,application_url) VALUES('b','B','https://x.test')")
        applystore.set_quota(self.db, 7, 10, 3)
        quota = applystore.quota(self.db, 7)
        self.assertEqual(quota["limit"], 10)
        self.assertEqual(quota["remaining"], 7)
        store.application(self.db, "c", "b", "submitted", "")
        quota = applystore.quota(self.db, 7)
        self.assertEqual(quota["used_local_7d"], 1)


class DraftTests(unittest.TestCase):
    creator = {"given_name": "Blake", "family_name": "Adams", "handle": "blake.a",
               "content_categories": "Fashion | Lifestyle", "product_types": "Clothing | Accessories",
               "persona_key": "fashion-lifestyle__clothing-accessories", "country": "United States",
               "facts": {"height_ft": "5'6\"", "height_cm": "168", "pant_size": "M",
                         "shirt_size": "M", "shoe_size": "8", "comfort_camera": "9",
                         "parent_teen": "No", "followers": "3000",
                         "follower_range": "1,000-5,000", "region": "USA",
                         "engagement": "Weekly", "age": "37", "email": "blake@example.test"}}
    brand = {"id": "b", "name": "Plain Tee", "product_category": "CLOTHING_AND_ACCESSORIES"}
    survey = {"brand": {"name": "Plain Tee", "description": "Everyday cotton tees."},
              "survey": {"questions": [
                  {"id": "1", "question": "Have you made a purchase from us before?",
                   "questionType": "SELECT_RADIO", "answerOptions": ["Yes", "No"], "required": False},
                  {"id": "2", "question": "What is your niche?", "questionType": "TEXT",
                   "answerOptions": [], "required": True},
              ], "availableProfileQuestions": []}}

    def test_rules_answer_boilerplate(self):
        bundle = draft.draft_answers(self.creator, self.brand, self.survey, provider="offline")
        self.assertEqual(bundle["answers"]["1"], "No")
        self.assertEqual(bundle["answers"]["2"], "Fashion and Lifestyle creator focused on Clothing and Accessories")
        self.assertEqual(bundle["needs_human"], [])
        self.assertEqual(bundle["sources"]["1"], "rule")

    def test_personal_facts_are_answered(self):
        survey = {"brand": {"name": "Plain Tee"}, "survey": {"questions": [
            {"id": "1", "question": "Are you a parent of a teen?", "questionType": "SELECT_RADIO",
             "answerOptions": ["Yes", "No"], "required": True},
            {"id": "2", "question": "Height", "questionType": "TEXT",
             "answerOptions": [], "required": True},
            {"id": "3", "question": "Pant size", "questionType": "TEXT",
             "answerOptions": [], "required": True},
            {"id": "4", "question": "Comfort in front of a camera (from 1 - 10).",
             "questionType": "TEXT", "answerOptions": [], "required": True},
            {"id": "5", "question": "What is your Instagram follower count?",
             "questionType": "TEXT", "answerOptions": [], "required": True},
        ]}}
        bundle = draft.draft_answers(self.creator, self.brand, survey, provider="offline")
        self.assertEqual(bundle["answers"]["1"], "No")
        self.assertEqual(bundle["answers"]["2"], "5'6\"")
        self.assertEqual(bundle["answers"]["3"], "M")
        self.assertEqual(bundle["answers"]["4"], "9")
        self.assertEqual(bundle["answers"]["5"], "3000")
        self.assertEqual(bundle["needs_human"], [])

    def test_unknown_required_question_needs_human(self):
        survey = {"brand": {"name": "Plain Tee"}, "survey": {"questions": [
            {"id": "1", "question": "What makes a brand stand out?", "questionType": "TEXT_LONG",
             "answerOptions": [], "required": True}]}}
        bundle = draft.draft_answers(self.creator, self.brand, survey, provider="offline")
        self.assertEqual(bundle["needs_human"][0]["id"], "1")

    def test_style_checks(self):
        facts = {"name": "x"}
        self.assertIn("dash", draft.style_issues("A — B", facts))
        self.assertIn("ai_phrase:not only\\b", draft.style_issues("Not only good", facts))
        self.assertIn("contact_or_link", draft.style_issues("See https://x.test", facts))
        self.assertIn("declines_brand", draft.style_issues("That's a mismatch, so I'll pass.", facts))
        self.assertEqual(draft.style_issues("Short and plain.", facts), [])

    def test_work_with_question_is_yes(self):
        survey = {"brand": {"name": "Plain Tee"}, "survey": {"questions": [
            {"id": "1", "question": "Would you like to work with us?", "questionType": "TEXT",
             "answerOptions": [], "required": True}]}}
        bundle = draft.draft_answers(self.creator, self.brand, survey, provider="offline")
        self.assertEqual(bundle["answers"]["1"], "Yes, I'd like to work with you.")

    def test_description_adult_policy(self):
        status, reason, rules = policy.classify(
            '["BEAUTY|BEAUTY"]', "Carabux", "We are a newly established adult online site")
        self.assertEqual(status, policy.PROHIBITED)
        self.assertIn("description:adult", rules)

    def test_question_answer_shape(self):
        bundle = draft.draft_answers(self.creator, self.brand, self.survey, provider="offline")
        payload = draft.to_question_answers(bundle["answers"], self.survey)
        self.assertEqual(payload, [{"questionId": "1", "answers": ["No"]},
                                   {"questionId": "2", "answers": [
                                       "Fashion and Lifestyle creator focused on Clothing and Accessories"]}])


class FakeResponse:
    def __init__(self, status=200, headers=None, payload=None, text=None):
        self.status_code = status
        self.headers = headers or {}
        self._payload = payload
        self.text = text if text is not None else json.dumps(payload or {})

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.headers = {}
        self.cookies = []

    def head(self, url, timeout=None):
        self.calls.append(("HEAD", url))
        return self.responses.pop(0)

    def post(self, url, json=None, timeout=None, headers=None):
        self.calls.append(("POST", url))
        return self.responses.pop(0)


class ApiClientTests(unittest.TestCase):
    def client(self, responses):
        client = api.CollabsClient([])
        client.session = FakeSession(responses)
        return client

    def test_token_is_used_and_rotated(self):
        client = self.client([
            FakeResponse(204, {"x-csrf-token": "one"}),
            FakeResponse(200, {"x-csrf-token": "two"},
                         {"data": {"creator": {"id": "1", "submittedApplications": 0,
                                               "submittedApplicationsLimit": 10}}}),
        ])
        data = client.user_data()
        self.assertEqual(data["limit"], 10)
        self.assertEqual(client.token, "two")
        self.assertEqual([call[0] for call in client.session.calls], ["HEAD", "POST"])

    def test_csrf_failure_repings_once(self):
        client = self.client([
            FakeResponse(204, {"x-csrf-token": "one"}),
            FakeResponse(401, {}, text="Can't verify CSRF token authenticity."),
            FakeResponse(204, {"x-csrf-token": "two"}),
            FakeResponse(200, {"x-csrf-token": "three"},
                         {"data": {"creator": {"id": "1", "submittedApplications": 0,
                                               "submittedApplicationsLimit": 10}}}),
        ])
        self.assertEqual(client.user_data()["submitted"], 0)
        self.assertEqual(len(client.session.calls), 4)

    def test_expired_session_raises_auth(self):
        client = self.client([FakeResponse(401, {}, text="unauthorized")])
        with self.assertRaises(api.AuthError):
            client.user_data()

    def test_unauthorized_object_is_unavailable(self):
        client = self.client([
            FakeResponse(204, {"x-csrf-token": "one"}),
            FakeResponse(200, {}, {"errors": [{"message": "Unauthorized object",
                                               "extensions": {"code": "UNAUTHORIZED"}}]}),
        ])
        self.assertIsNone(client.application("gid://dovetale-api/Agency/1"))

    def test_user_error_text(self):
        text = api.user_error_text([{"field": "gender", "code": "INVALID", "message": "bad"}])
        self.assertIn("gender", text)
        self.assertIn("bad", text)


if __name__ == "__main__":
    unittest.main()
