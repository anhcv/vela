"""Offline tests for the 50/day runtime changes.

Covers the per-screen watchdog, the two-step recovery cap, structural screen
classification, UI/CSV label mapping, profile leases, the focus mutex, WAL-safe
SQLite access, auto-replacement of dead Instagram accounts and the worker pool.
"""

from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import collabs_onboarding
import ig.connect as ig_connect
import ig.import_cookies as ig_import
import ig.pipeline as ig_pipeline
import ig.state as ig_state
import labels
import runtime_guard
import runtime_pool
import sp.pipeline as sp_pipeline
import shopify_signup
from check_connections import CheckFailed
from ig.state import Blocked as IgBlocked
from sp.state import Blocked as SpBlocked


class FakeBody:
    def __init__(self, text):
        self.text = text

    def inner_text(self, timeout=None):
        return self.text


class FakeItems:
    def __init__(self, items=()):
        self.items = list(items)

    def count(self):
        return len(self.items)

    def filter(self, **kwargs):
        return self

    def or_(self, other):
        return self

    def and_(self, other):
        return self

    def all_inner_texts(self):
        return [getattr(item, "text", str(item)) for item in self.items]

    def inner_text(self, timeout=None):
        return getattr(self.items[0], "text", "") if self.items else ""

    @property
    def first(self):
        return self

    def nth(self, index):
        return self.items[index] if self.items else self

    def all(self):
        return self.items

    def evaluate(self, script, *args):
        if self.items and hasattr(self.items[0], "evaluate"):
            return self.items[0].evaluate(script)
        return None

    def evaluate_all(self, script):
        if self.items and isinstance(self.items[0], (list, tuple)):
            return self.items
        return []

    def is_visible(self):
        return bool(self.items)

    def is_enabled(self, timeout=None):
        if self.items and hasattr(self.items[0], "is_enabled"):
            return self.items[0].is_enabled()
        return True

    def is_checked(self, timeout=None):
        return True

    def wait_for(self, **kwargs):
        return None

    def click(self, **kwargs):
        if self.items and hasattr(self.items[0], "click"):
            return self.items[0].click(**kwargs)
        return None

    def fill(self, *args, **kwargs):
        return None


class FakePage:
    """Minimal Playwright page for screen classification and the watchdog."""

    def __init__(self, url, text="", headings=(), buttons=()):
        self.url = url
        self.text = text
        self.heading_texts = list(headings)
        self.button_texts = list(buttons)
        self.closed = False

    def is_closed(self):
        return self.closed

    def wait_for_timeout(self, milliseconds):
        return None

    def screenshot(self, **kwargs):
        raise RuntimeError("no screenshot in tests")

    def locator(self, selector, **kwargs):
        if selector == "body":
            return FakeItems([FakeBody(self.text)])
        return FakeItems()

    def get_by_role(self, role, name=None, **kwargs):
        if role == "heading":
            return FakeItems([FakeBody(value) for value in self.heading_texts])
        if role == "button":
            values = self.button_texts
            if name is not None and hasattr(name, "search"):
                values = [value for value in values if name.search(value)]
            return FakeItems([FakeBody(value) for value in values])
        return FakeItems()

    @property
    def keyboard(self):
        return self

    def press(self, key):
        return None


class WatchdogTests(unittest.TestCase):
    def test_screen_watch_resets_when_the_key_changes(self):
        watch = runtime_guard.ScreenWatch(stall_seconds=60)
        now = 1000.0
        watch.observe(("category", "/a", "Select a category"), now=now)
        self.assertEqual(watch.observe(("category", "/a", "Select a category"), now=now + 30), 30.0)
        self.assertEqual(watch.observe(("ready", "/b", "Done"), now=now + 31), 0.0)

    def test_recovery_ladder_stops_at_two_actions(self):
        ladder = runtime_guard.RecoveryLadder(2)
        self.assertTrue(ladder.take("dismiss"))
        self.assertFalse(ladder.take("dismiss"))
        self.assertTrue(ladder.take("reclick"))
        self.assertFalse(ladder.take("restart"))
        self.assertTrue(ladder.exhausted)
        self.assertEqual(ladder.count, 2)

    def test_redaction_removes_secrets_from_unknown_screen_samples(self):
        sample = runtime_guard.redact_text(
            "Mail a@example.test token abcdefghijklmnopqrstuvwxyz0123456789 "
            "at https://www.instagram.com/oauth/authorize/?code=SECRET&state=x"
        )
        self.assertNotIn("a@example.test", sample)
        self.assertNotIn("SECRET", sample)
        self.assertIn("<email>", sample)
        self.assertIn("<url>", sample)

    def test_unknown_capture_writes_a_screenshot_and_a_redacted_text(self):
        with tempfile.TemporaryDirectory() as folder:
            page = FakePage("https://www.instagram.com/x", text="weird a@example.test")
            written = runtime_guard.capture_unknown(page, 21, folder, label="unknown-screen")
            self.assertTrue(Path(written["text"]).exists())
            self.assertIn("<email>", Path(written["text"]).read_text(encoding="utf-8"))

    def test_unknown_screen_fails_fast_with_evidence(self):
        page = FakePage("https://www.instagram.com/accounts/foo", text="A brand new screen without a role tree")
        with tempfile.TemporaryDirectory() as folder,                 patch.object(ig_connect, "EVIDENCE_ROOT", Path(folder)),                 patch.object(ig_connect, "UNKNOWN_SCREEN_SECONDS", 0.0):
            with self.assertRaises(IgBlocked) as caught:
                ig_connect.advance_instagram(page, 21, ["Health/beauty"])
            self.assertEqual(caught.exception.reason, "unknown_screen")
            self.assertTrue(list(Path(folder).rglob("*-unknown-screen.png")) or list(Path(folder).rglob("*.txt")))

    def test_proxy_tunnel_error_is_a_network_retry_not_an_unknown_screen(self):
        page = FakePage("chrome-error://chromewebdata/", text="ERR_TUNNEL_CONNECTION_FAILED")
        with self.assertRaises(IgBlocked) as caught:
            ig_connect.advance_instagram(page, 21, ["Health/beauty"])
        self.assertEqual(caught.exception.reason, "network_timeout")

    def test_two_recoveries_then_needs_human(self):
        page = FakePage(
            "https://www.instagram.com/accounts/convert_to_professional_account/",
            text="Allow the use of cookies by Instagram",
        )
        with patch.object(ig_connect, "SCREEN_STALL_SECONDS", 0.01),                 patch.object(ig_connect, "click_button", return_value=False):
            with self.assertRaises(IgBlocked) as caught:
                ig_connect.advance_instagram(page, 21, ["Health/beauty"])
        self.assertEqual(caught.exception.reason, "needs_human")


class StructuralDetectionTests(unittest.TestCase):
    def test_consent_is_recognized_by_oauth_path_and_allow_role(self):
        screen = ig_connect.classify_instagram_screen(
            "https://www.instagram.com/oauth/authorize/?client_id=1",
            ["Shopify Collabs-IG is requesting access to"], ["Allow"], "",
        )
        self.assertEqual(screen, "consent")

    def test_both_professional_wordings_are_recognized(self):
        for heading in ("Change to professional profile?", "Change to professional account?"):
            self.assertEqual(
                ig_connect.classify_instagram_screen("https://www.instagram.com/x", [heading], ["Change"], ""),
                "change",
            )
        for heading in ("Your Instagram creator profile is ready", "Your Instagram creator account is ready"):
            self.assertEqual(
                ig_connect.classify_instagram_screen("https://www.instagram.com/x", [heading], ["Done"], ""),
                "ready",
            )

    def test_text_variants_still_work_for_a_page_without_headings(self):
        self.assertEqual(
            ig_connect.detect_instagram_screen("switch to a professional account? continue"),
            "switch",
        )
        self.assertEqual(
            ig_connect.detect_instagram_screen("your instagram creator account is ready"),
            "ready",
        )

    def test_foreign_host_never_matches(self):
        self.assertIsNone(ig_connect.classify_instagram_screen(
            "https://collabs.shopify.com/x", ["Select a category"], ["Done"], "select a category",
        ))

    def test_reconsent_page_is_consent(self):
        self.assertEqual(
            ig_connect.classify_instagram_screen(
                "https://www.instagram.com/consent/",
                [],
                ["Allow", "Cancel"],
                "You previously connected Shopify Collabs-IG. Would you like to continue sharing information?",
            ),
            "consent",
        )

    def test_cookie_prompt_wins_only_when_present(self):
        self.assertEqual(
            ig_connect.classify_instagram_screen(
                "https://www.instagram.com/", ["Allow the use of cookies by Instagram"], [], "",
            ),
            "cookie_consent",
        )

    def test_account_form_mismatch_waits_for_a_late_render(self):
        page = FakePage("https://accounts.shopify.com/signup", text="")
        results = iter([False, False, True])
        with patch.object(shopify_signup, "account_form_matches", side_effect=lambda *args: next(results)):
            self.assertTrue(shopify_signup.wait_for_account_form(page, "a@example.test", timeout=2))

    def test_shopify_405_uses_heading_and_absent_email_form(self):
        page = FakePage("https://admin.shopify.com/signup", text="Method Not Allowed", headings=["Method Not Allowed"])
        self.assertEqual(shopify_signup.signup_page_issue(page), "shopify_method_not_allowed")
        self.assertIsNone(shopify_signup.signup_page_issue(
            FakePage("https://admin.shopify.com/store/x", text="Method Not Allowed", headings=["Method Not Allowed"]),
        ))


class LabelMappingTests(unittest.TestCase):
    def test_family_mapping_matches_collabs_taxonomy(self):
        self.assertTrue(labels.same_family("Beauty", "Beauty & Personal Care", "content_categories"))
        self.assertTrue(labels.same_family("Skin Care", "Beauty & Personal Care", "product_types"))
        self.assertTrue(labels.same_family("Home & Living", "Home & Garden", "content_categories"))
        self.assertTrue(labels.same_family("Kitchenware", "Kitchen & Dining", "product_types"))
        self.assertFalse(labels.same_family("Technology", "Beauty & Personal Care", "content_categories"))

    def test_rank_prefers_exact_then_family(self):
        ranked = labels.rank_controls(
            ["BEAUTY", "Fashion"],
            ["beauty & personal care", "beauty", "style", "other"],
            "content_categories",
        )
        self.assertEqual(ranked[:2], ["beauty", "beauty & personal care"])
        self.assertIn("style", ranked)

    def test_matched_preferences_report_real_matches(self):
        matched = labels.matched_preferences(
            ["Beauty", "Lifestyle", "Technology"],
            ["beauty & personal care", "lifestyle", "other"],
            "content_categories",
        )
        self.assertEqual(matched, ["Beauty", "Lifestyle"])

    def test_selection_records_the_labels_actually_chosen(self):
        class ChoicePage:
            def __init__(self):
                self.rows = [
                    ["Beauty & Personal Care", False, True],
                    ["Fashion & Style", False, True],
                    ["Kitchen & Dining", False, True],
                    ["Electronics & Technology", False, True],
                    ["Home & Garden", False, True],
                ]

            def locator(self, selector, **kwargs):
                return FakeItems()

            def get_by_role(self, role, name=None, **kwargs):
                if role in {"checkbox", "button"}:
                    if role == "button":
                        return FakeItems()
                    return FakeItems(self.rows)
                return FakeItems()

        recorded = {}
        collabs_onboarding.select_choices(
            ChoicePage(), "content_categories", ["Beauty", "Lifestyle"], recorded.update,
        )
        self.assertEqual(recorded["step"], "content_categories")
        self.assertIn("Beauty & Personal Care", recorded["selected"])
        self.assertIn("Beauty & Personal Care", recorded["ranked"])
        self.assertEqual(recorded["matched_csv"], ["Beauty"])


class PoolTests(unittest.TestCase):
    def test_profile_lease_is_exclusive(self):
        with tempfile.TemporaryDirectory() as folder:
            lease = runtime_pool.ProfileLease("profile-1", root=folder)
            lease.acquire()
            try:
                with self.assertRaises(runtime_pool.LockBusy):
                    runtime_pool.ProfileLease("profile-1", root=folder).acquire(timeout=0.05)
            finally:
                lease.release()
            runtime_pool.ProfileLease("profile-1", root=folder).acquire().release()

    def test_lease_from_a_dead_process_is_reclaimed_immediately(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profile-1.lock"
            path.write_text(json.dumps({"pid": 999999, "at": "x"}), encoding="utf-8")
            lease = runtime_pool.ProfileLease("profile-1", root=folder)
            lease.acquire()
            lease.release()

    def test_stale_lease_is_reclaimed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profile-1.lock"
            path.write_text("{}", encoding="utf-8")
            old = time.time() - 7 * 3600
            os.utime(path, (old, old))
            lease = runtime_pool.ProfileLease("profile-1", root=folder)
            lease.acquire()
            lease.release()
            self.assertFalse(path.exists())

    def test_wedged_live_process_loses_an_old_lock(self):
        # A process can be alive but stuck inside a GPM start; the age guard
        # must release the lock instead of blocking every later identity.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profile-start.lock"
            path.write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")
            old = time.time() - 20 * 60
            os.utime(path, (old, old))
            lock = runtime_pool.FileMutex(path, stale_after=15 * 60)
            lock.acquire(timeout=1)
            lock.release()
            self.assertFalse(path.exists())

    def test_profile_cap_can_be_raised_by_environment(self):
        import profile_queue
        with patch.dict(os.environ, {"VELA_MAX_PROFILES": "20"}):
            self.assertEqual(profile_queue.configured_max_active(), 20)
        with patch.dict(os.environ, {"VELA_MAX_PROFILES": "not-a-number"}):
            self.assertEqual(profile_queue.configured_max_active(),
                             profile_queue.DEFAULT_MAX_ACTIVE)
        with patch.dict(os.environ, {"VELA_MAX_PROFILES": "999"}):
            self.assertEqual(profile_queue.configured_max_active(), 50)

    def test_database_uses_wal_and_five_second_timeout(self):
        with tempfile.TemporaryDirectory() as folder:
            db = runtime_pool.connect(Path(folder) / "identity.sqlite3")
            try:
                self.assertEqual(db.execute("PRAGMA busy_timeout").fetchone()[0], 5000)
                self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0].casefold(), "wal")
            finally:
                db.close()

    def test_retry_locked_retries_the_transient_error(self):
        calls = []

        def operation():
            calls.append(1)
            if len(calls) < 3:
                raise sqlite3.OperationalError("database is locked")
            return "ok"

        self.assertEqual(runtime_pool.retry_locked(operation, attempts=4, delay=0), "ok")
        self.assertEqual(len(calls), 3)

    def test_stagger_and_jitter_stay_inside_the_documented_windows(self):
        class FixedRandom:
            def uniform(self, low, high):
                return high

        rng = FixedRandom()
        self.assertEqual(runtime_pool.start_offset(0, rng), 0)
        self.assertEqual(runtime_pool.start_offset(1, rng), 30)
        self.assertEqual(runtime_pool.start_offset(2, rng), 60)
        self.assertEqual(runtime_pool.between_identities(rng), 10)

    def test_focus_mutex_serializes_bring_to_front(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime_pool.reset_focus_waits()
            with patch.object(runtime_pool, "FOCUS_LOCK", Path(folder) / "focus.lock"):
                held = runtime_pool.FileMutex(runtime_pool.FOCUS_LOCK)
                held.acquire()
                try:
                    page = type("Page", (), {"bring_to_front": lambda self: None})()
                    with self.assertRaises(runtime_pool.LockBusy):
                        runtime_pool.focus_page(page, timeout=0.05)
                finally:
                    held.release()
                runtime_pool.focus_page(page, timeout=1)
                self.assertGreaterEqual(runtime_pool.focus_waits(), 1)

    def test_focus_waits_counts_a_blocked_attempt_without_waiting(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime_pool.reset_focus_waits()
            with patch.object(runtime_pool, "FOCUS_LOCK", Path(folder) / "focus.lock"):
                held = runtime_pool.FileMutex(runtime_pool.FOCUS_LOCK)
                held.acquire()
                try:
                    page = type("Page", (), {"bring_to_front": lambda self: None})()
                    with self.assertRaises(runtime_pool.LockBusy):
                        runtime_pool.focus_page(page, timeout=0)
                finally:
                    held.release()
                self.assertEqual(runtime_pool.focus_waits(), 1)


class HealthGateTests(unittest.TestCase):
    def context(self, names=("sessionid", "ds_user_id")):
        return type("Context", (), {"cookies": lambda self, url=None: [{"name": name} for name in names]})()

    def test_missing_session_cookie_is_token_invalid(self):
        page = FakePage("https://www.instagram.com/")
        with self.assertRaises(IgBlocked) as caught:
            ig_import.check_session_health(self.context(("csrftoken",)), page, "creator")
        self.assertEqual(caught.exception.reason, "token_invalid")

    def test_suspended_path_is_account_suspended(self):
        page = FakePage("https://www.instagram.com/accounts/suspended/")
        with self.assertRaises(IgBlocked) as caught:
            ig_import.check_session_health(self.context(), page, "creator")
        self.assertEqual(caught.exception.reason, "account_suspended")

    def test_login_challenge_is_detected_before_the_flow(self):
        page = FakePage("https://www.instagram.com/challenge/123/", text="Confirm it's you")
        with self.assertRaises(IgBlocked) as caught:
            ig_import.check_session_health(self.context(), page, "creator")
        self.assertEqual(caught.exception.reason, "login_challenge")


class ReplacementTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.addCleanup(patch.stopall)
        patch.object(ig_state, "IDENTITY_DB", self.root / "identity.sqlite3").start()
        patch.object(ig_state, "TOKEN_STORE", self.root / "tokens.json").start()
        patch.object(ig_pipeline, "INCIDENTS_DIR", self.root / "incidents").start()
        patch.object(ig_pipeline, "EVIDENCE_ROOT", self.root / "evidence").start()
        patch.object(ig_pipeline, "LOGS_DIR", self.root / "logs").start()
        with closing(sqlite3.connect(self.root / "identity.sqlite3")) as db:
            db.execute("CREATE TABLE identity (id INTEGER PRIMARY KEY, alias TEXT, profile_id TEXT)")
            db.execute("INSERT INTO identity VALUES (1, 'a@example.invalid', 'profile-1')")
            db.commit()
        with closing(ig_state.connect_db()) as db:
            ig_state.ensure_run(db, 1)

    def test_handle_mismatch_retires_and_buys_a_replacement(self):
        calls = {"buy": 0, "import": 0}

        def fake_buy(db, identity_id, config, limit=None):
            calls["buy"] += 1
            ig_state.update_run(db, identity_id, stage="token_purchased", purchase_attempts=calls["buy"])
            return {"token": f"t{calls['buy']}", "handle": "creator"}

        def fake_import(db, identity_id, account):
            calls["import"] += 1
            if calls["import"] == 1:
                raise IgBlocked("handle_mismatch", "Different handle.")
            ig_state.update_run(db, identity_id, stage="ig_logged_in", handle="creator")
            return "creator"

        def fake_connect(db, identity_id, account, events=None):
            ig_state.update_run(db, identity_id, stage="waitlist_ineligible", handle="creator")
            return "creator"

        with (
            patch.object(ig_pipeline, "buy_identity", fake_buy),
            patch.object(ig_pipeline, "import_identity", fake_import),
            patch.object(ig_pipeline, "connect_identity", fake_connect),
            patch.object(ig_pipeline, "retire_account"),
        ):
            summary = ig_pipeline.run_batch([1], quiet=True)

        self.assertEqual(summary["results"]["1"], "waitlist_ineligible")
        self.assertEqual(calls["buy"], 2)
        self.assertEqual(calls["import"], 2)

    def test_dead_session_at_connect_is_replaced_before_the_collabs_flow(self):
        calls = {"buy": 0, "connect": 0}

        def fake_buy(db, identity_id, config, limit=None):
            calls["buy"] += 1
            ig_state.update_run(db, identity_id, stage="token_purchased", purchase_attempts=calls["buy"])
            return {"token": f"t{calls['buy']}", "handle": "creator"}

        def fake_import(db, identity_id, account):
            ig_state.update_run(db, identity_id, stage="ig_logged_in", handle="creator")
            return "creator"

        def fake_connect(db, identity_id, account, events=None):
            calls["connect"] += 1
            if calls["connect"] == 1:
                raise IgBlocked("token_invalid", "Session died.")
            ig_state.update_run(db, identity_id, stage="waitlist_ineligible", handle="creator")
            return "creator"

        with (
            patch.object(ig_pipeline, "buy_identity", fake_buy),
            patch.object(ig_pipeline, "import_identity", fake_import),
            patch.object(ig_pipeline, "connect_identity", fake_connect),
            patch.object(ig_pipeline, "retire_account"),
            patch.object(ig_state, "load_store", lambda: {"accounts": {"1": {"token": "t", "handle": "creator"}}}),
        ):
            summary = ig_pipeline.run_batch([1], quiet=True)

        self.assertEqual(summary["results"]["1"], "waitlist_ineligible")
        self.assertEqual(calls["buy"], 2)
        self.assertEqual(calls["connect"], 2)

    def test_login_challenge_exhausts_the_repurchase_limit(self):
        calls = {"buy": 0}

        def fake_buy(db, identity_id, config, limit=None):
            calls["buy"] += 1
            ig_state.update_run(db, identity_id, stage="token_purchased", purchase_attempts=calls["buy"])
            return {"token": f"t{calls['buy']}", "handle": "creator"}

        def fake_import(db, identity_id, account):
            ig_state.update_run(db, identity_id, stage="ig_logged_in", handle="creator")
            return "creator"

        def fake_connect(db, identity_id, account, events=None):
            raise IgBlocked("login_challenge", "Challenge.")

        with (
            patch.object(ig_pipeline, "buy_identity", fake_buy),
            patch.object(ig_pipeline, "import_identity", fake_import),
            patch.object(ig_pipeline, "connect_identity", fake_connect),
            patch.object(ig_pipeline, "retire_account"),
            patch.object(ig_state, "load_store", lambda: {"accounts": {"1": {"token": "t", "handle": "creator"}}}),
        ):
            summary = ig_pipeline.run_batch([1], max_repurchase=1, quiet=True)

        self.assertEqual(summary["results"]["1"], "blocked:login_challenge")
        self.assertEqual(calls["buy"], 2)  # initial + one allowed replacement
        incident = (self.root / "incidents" / "0001.json").read_text(encoding="utf-8")
        self.assertIn("login_challenge", incident)


class SpGuardTests(unittest.TestCase):
    def test_collabs_stall_maps_to_needs_human(self):
        error = collabs_onboarding.ScreenStalled("content_categories", CheckFailed("did not retain"))
        self.assertEqual(error.reason, "needs_human")
        self.assertEqual(sp_pipeline.classify(error), "needs_human")

    def test_profile_lease_refuses_a_second_worker(self):
        row = {"identity_id": 1, "profile_id": "profile-1", "profile_ready": True,
               "shopify": "verified", "collabs": "not_started"}
        with (
            patch.object(sp_pipeline, "status", return_value=row),
            patch.object(sp_pipeline, "ProfileLease") as lease,
        ):
            lease.return_value.acquire.side_effect = runtime_pool.LockBusy("held")
            with self.assertRaises(SpBlocked) as caught:
                sp_pipeline.run_identity(None, 1, quiet=True)
        self.assertEqual(caught.exception.reason, "profile_locked")

    def test_returning_with_a_pending_trial_retries_instead_of_running_collabs(self):
        pending = {"identity_id": 1, "profile_id": "profile-1", "profile_ready": True,
                   "shopify": "trial_click_pending", "collabs": "not_started"}
        with (
            patch.object(sp_pipeline, "status", return_value=pending),
            patch.object(sp_pipeline.steps, "advance_signup", return_value=""),
            patch.object(sp_pipeline.steps, "retry_trial") as retry,
            patch.object(sp_pipeline.steps, "run_collabs") as collabs,
        ):
            with self.assertRaises(SpBlocked) as caught:
                sp_pipeline.run_identity(None, 1, quiet=True)
        self.assertEqual(caught.exception.reason, "trial_unconfirmed")
        self.assertGreaterEqual(retry.call_count, 1)
        collabs.assert_not_called()

    def test_parallel_batch_uses_one_connection_per_worker(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        with (
            patch.object(sp_pipeline, "LOGS_DIR", Path(temp.name)),
            patch.object(sp_pipeline, "connect_db") as connect,
            patch.object(sp_pipeline, "_attempt", return_value=("done", None, 1.0)),
            patch.object(sp_pipeline, "start_offset", return_value=0),
            patch.object(sp_pipeline, "between_identities", return_value=0),
        ):
            connect.return_value.close = lambda: None
            summary = sp_pipeline.run_batch([1, 2, 3], workers=2, quiet=True)
        self.assertEqual(connect.call_count, 2)
        self.assertEqual(summary["total"], 3)
        self.assertEqual(set(summary["results"]), {"1", "2", "3"})


class ChainTests(unittest.TestCase):
    def test_mint_plan_only_includes_accounts_without_a_signed_session(self):
        import chain_run
        cache = {
            "1": {"cookies": [{"name": "signed_user_id", "value": "x"}]},
            "2": {"cookies": [{"name": "other", "value": "x"}]},
        }
        self.assertEqual(chain_run.mint_plan([1, 2, 3], cache), [2, 3])


class RestartSafetyTests(unittest.TestCase):
    def test_restart_is_refused_when_any_account_evidence_exists(self):
        import sp_restart
        self.assertTrue(sp_restart.restartable("trial_opened", None, [])[0])
        self.assertFalse(sp_restart.restartable("trial_opened", "msg-1", [])[0])
        self.assertFalse(sp_restart.restartable(
            "trial_opened", None,
            ["https://admin.shopify.com/store/abc"],
        )[0])
        self.assertFalse(sp_restart.restartable(
            "trial_opened", None,
            ["https://admin.shopify.com/signup/40d59730-9174-46ec-9dff-5108d22f65e1/subscribe/checkout"],
        )[0])
        self.assertFalse(sp_restart.restartable("verified", None, [])[0])


class StartRecoveryTests(unittest.TestCase):
    def test_proxy_start_failure_releases_one_finished_profile_and_retries(self):
        calls = []

        def fake_gpm(opener, url):
            calls.append(url)
            if len(calls) == 1:
                raise CheckFailed("GPM rejected the proxy.")
            return {"profile_id": "p1", "remote_debugging_port": 1234}

        db = type("Db", (), {"close": lambda self: None})()
        with (
            patch.object(shopify_signup, "gpm_request", side_effect=fake_gpm),
            patch.object(shopify_signup, "gpm_base_url", return_value="http://127.0.0.1:1/api/v1"),
            patch("sp_release.release_one", return_value=[9]) as release,
            patch("sp.state.connect_db", return_value=db),
            patch("profile_queue.ensure_capacity", return_value=[]),
            patch("profile_queue.note_start"),
            patch.object(shopify_signup.time, "sleep", lambda seconds: None),
        ):
            started = shopify_signup.start_profile({}, "p1")
        self.assertEqual(started["profile_id"], "p1")
        self.assertEqual(len(calls), 2)
        release.assert_called_once()


class ProfileReleaseTests(unittest.TestCase):
    def test_only_finished_connected_identities_are_released(self):
        import sp_release
        self.assertTrue(sp_release.release_ready("email_verify_pending", "waiting_social", "waitlist_ineligible"))
        self.assertFalse(sp_release.release_ready("email_verify_pending", "waiting_social", "ig_logged_in"))
        self.assertFalse(sp_release.release_ready("verified", "onboarding_country", "waitlist_ineligible"))
        self.assertFalse(sp_release.release_ready("verified", "waiting_social", "not_started"))

    class _Lease:
        def __init__(self, *args, **kwargs):
            pass

        def acquire(self, timeout=0):
            return self

        def release(self):
            pass

    @staticmethod
    def _db():
        return type("Db", (), {"execute": lambda self, *args, **kwargs: []})()

    def test_a_profile_opened_by_hand_is_not_released(self):
        import sp_release
        rows = [{"identity_id": 49, "profile_id": "p49", "ready": True}]
        with (
            patch.object(sp_release, "candidate_rows", return_value=rows),
            patch.object(sp_release, "stop_profile") as stop,
            patch.object(sp_release, "ProfileLease", self._Lease),
        ):
            self.assertEqual(sp_release.release_one(self._db(), started=set()), [])
        stop.assert_not_called()

    def test_a_runtime_started_profile_is_released(self):
        import sp_release
        rows = [{"identity_id": 49, "profile_id": "p49", "ready": True}]
        with (
            patch.object(sp_release, "candidate_rows", return_value=rows),
            patch.object(sp_release, "stop_profile", return_value=True) as stop,
            patch.object(sp_release, "ProfileLease", self._Lease),
            patch.object(sp_release, "load_config", return_value={}),
            patch.object(sp_release, "gpm_base_url", return_value="http://127.0.0.1:1/api/v1"),
        ):
            self.assertEqual(sp_release.release_one(self._db(), started={"p49"}), [49])
        stop.assert_called_once()

    def test_an_already_stopped_profile_leaves_the_slot_ledger(self):
        import sp_release
        rows = [{"identity_id": 49, "profile_id": "p49", "ready": True}]
        with (
            patch.object(sp_release, "candidate_rows", return_value=rows),
            patch.object(sp_release, "stop_profile", return_value=False),
            patch.object(sp_release, "ProfileLease", self._Lease),
            patch.object(sp_release, "load_config", return_value={}),
            patch.object(sp_release, "gpm_base_url", return_value="http://127.0.0.1:1/api/v1"),
            patch("profile_queue.note_stop") as note_stop,
        ):
            self.assertEqual(sp_release.release_one(self._db(), started={"p49"}), [])
        note_stop.assert_called_once_with("p49")


class LiveFixTests(unittest.TestCase):
    def test_method_not_allowed_maps_to_trial_unconfirmed(self):
        self.assertEqual(
            sp_pipeline.classify(CheckFailed(
                "Signup diagnostic: shopify_method_not_allowed. Trial outcome is unconfirmed."
            )),
            "trial_unconfirmed",
        )

    def test_trial_entry_page_returns_a_405_tab_to_the_entry(self):
        page = FakePage("https://admin.shopify.com/signup", text="Method Not Allowed")
        page.goto_calls = []
        page.goto = lambda url, **kwargs: page.goto_calls.append(url)
        browser = type("Browser", (), {"contexts": [type("Context", (), {"pages": [page], "new_page": lambda self: page})()]})()
        with patch.object(shopify_signup, "trial_entry_page", wraps=shopify_signup.trial_entry_page):
            result = shopify_signup.trial_entry_page(browser)
        self.assertIs(result, page)
        self.assertEqual(page.goto_calls, [shopify_signup.SIGNUP])

    def test_finish_onboarding_waits_for_the_next_button(self):
        page = FakePage("https://collabs.shopify.com/onboarding/socials", text="Instagram connected")
        state = {"next": 0}

        def fake_click(target, name, **kwargs):
            if name == "Next":
                state["next"] += 1
                if state["next"] == 1:
                    return False
                target.text = "Community guidelines"
                return True
            if name == "Sounds good":
                target.text = "You don't meet the requirements, yet"
                return True
            return False

        with patch.object(ig_connect, "click_button", side_effect=fake_click), \
                patch.object(ig_connect, "capture", lambda *args, **kwargs: None):
            ig_connect.finish_onboarding(page, 21)
        self.assertEqual(state["next"], 2)

    def test_consent_enables_the_required_switch_before_allow(self):
        switch = type("Switch", (), {
            "checked": False,
            "get_attribute": lambda self, name: "true" if self.checked else "false",
            "click": lambda self, **kwargs: setattr(self, "checked", True),
            "evaluate": lambda self, script: setattr(self, "checked", True),
            "bounding_box": lambda self: {"x": 0, "y": 0, "width": 10, "height": 10},
        })()
        allow = type("Allow", (), {
            "clicked": False,
            "is_enabled": lambda self: switch.checked,
            "evaluate": lambda self, script: setattr(self, "clicked", True),
            "bounding_box": lambda self: {"x": 0, "y": 0, "width": 10, "height": 10},
        })()

        class ConsentPage(FakePage):
            def get_by_role(self, role, name=None, **kwargs):
                if role == "switch":
                    return FakeItems([switch])
                if role == "checkbox":
                    return FakeItems()
                if role == "button" and name is not None and hasattr(name, "search") and name.search("Allow"):
                    return FakeItems([allow])
                return FakeItems()

            def get_by_placeholder(self, name, **kwargs):
                return FakeItems()

        page = ConsentPage(
            "https://www.instagram.com/oauth/authorize/",
            text="Shopify Collabs-IG is requesting access to: creator",
        )
        with patch.object(ig_connect, "capture", lambda *args, **kwargs: None):
            ig_connect.grant_access(page)
        self.assertTrue(switch.checked)
        self.assertTrue(allow.clicked)


if __name__ == "__main__":
    unittest.main()
