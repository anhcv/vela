from contextlib import redirect_stdout
import csv
import io
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_connections import CheckFailed
from corrected_identity_list import FINAL_COLUMNS, FINAL_IDENTITY_LIST, read_rows
import clonefbig_client
import ig.buy as ig_buy
import ig.connect as ig_connect
import ig.pipeline as ig_pipeline
import ig.state as ig_state
import ig.token as ig_token


class FakeResponse:
    def __init__(self, body):
        self.body = body
        self.status = 200

    def read(self, size=-1):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.request = None

    def open(self, request, timeout=60):
        self.request = request
        if self.error:
            raise self.error
        return self.response


class TokenParseTests(unittest.TestCase):
    def test_splits_handle_and_cookie_pairs(self):
        token = (
            "amitali53076|kamro1@28|GACORITJA3DHY4GY|"
            "csrftoken=su6uGrgAzyxr85LpogVKNV6zWICAPyEe; datr=sfIKay_TskcKO0myWc2F80Np; "
            "ig_did=77F31C4A-0C61-460A-9621-654DF4E91C61; useragent=Windows; _uafec=Windows"
        )
        info = ig_token.parse_token(token)
        self.assertEqual(info.handle, "amitali53076")
        self.assertEqual([name for name, _ in info.cookies], ["csrftoken", "datr", "ig_did"])

    def test_keeps_cookie_values_that_contain_equals(self):
        info = ig_token.parse_token("creator|secret|2fa|sessionid=abc%3D%3D; ds_user_id=12345")
        values = dict(info.cookies)
        self.assertEqual(values["sessionid"], "abc%3D%3D")
        self.assertEqual(values["ds_user_id"], "12345")

    def test_accepts_a_bare_cookie_string(self):
        info = ig_token.parse_token("csrftoken=x; ds_user_id=1")
        self.assertIsNone(info.handle)
        self.assertEqual(len(info.cookies), 2)

    def test_rejects_tokens_without_cookie_pairs(self):
        with self.assertRaises(CheckFailed):
            ig_token.parse_token("creator|secret|2fa")
        with self.assertRaises(CheckFailed):
            ig_token.parse_token("   ")

    def test_cookie_payload_targets_instagram_with_a_long_lifetime(self):
        payload = ig_token.cookie_payload([("sessionid", "abc")], now=1000)
        self.assertEqual(payload, [{
            "name": "sessionid", "value": "abc", "domain": ".instagram.com", "path": "/",
            "secure": True, "expires": 1000 + ig_token.COOKIE_LIFETIME,
        }])

    def test_exposes_password_and_twofa_seed_for_meta_login(self):
        info = ig_token.parse_token("creator|secret-pw|GACORITJA3DHY4GY|sessionid=x; ds_user_id=1")
        self.assertEqual(info.password, "secret-pw")
        self.assertEqual(info.twofa, "GACORITJA3DHY4GY")

    def test_totp_matches_rfc_6238_vectors(self):
        seed = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # base32 of 12345678901234567890
        self.assertEqual(ig_token.totp(seed, at=59, digits=8), "94287082")
        self.assertEqual(ig_token.totp(seed, at=1111111109, digits=8), "07081804")


class FakeRowPage:
    def __init__(self, row):
        self.row = row

    def evaluate(self, script):
        # The real JS narrows to a visible row that contains "Instagram".
        if not self.row or "instagram" not in str(self.row.get("text", "")).casefold():
            return None
        return self.row


class RowVerifierTests(unittest.TestCase):
    def check(self, text, expected, status):
        page = FakeRowPage({"text": text, "tag": "DIV"})
        self.assertEqual(ig_connect.read_instagram_row(page, expected)[0], status)

    def test_exact_connected_row_is_the_only_positive(self):
        self.check("Instagram\n@sample\nConnected", "sample", "connected_match")

    def test_disconnected_row_with_handle_is_not_connected(self):
        self.check("Instagram\n@sample\nDisconnected", "sample", "disconnected")
        self.check("Instagram\n@sample\nConnect", "sample", "disconnected")

    def test_other_handle_is_not_a_match(self):
        self.check("Instagram\n@sample_extra\nConnected", "sample", "connected_other_handle")

    def test_facebook_row_cannot_satisfy_instagram(self):
        page = FakeRowPage({"text": "Facebook\n@sample\nConnected", "tag": "DIV"})
        self.assertEqual(ig_connect.read_instagram_row(page, "sample")[0], "unavailable")


class ScreenDetectionTests(unittest.TestCase):
    def test_reads_the_current_professional_account_wording(self):
        self.assertEqual(
            ig_connect.detect_instagram_screen("change to professional account? change cancel"),
            "change",
        )
        self.assertEqual(
            ig_connect.detect_instagram_screen("switch to a professional account? continue"),
            "switch",
        )

    def test_reads_the_cookie_prompt_before_the_flow(self):
        self.assertEqual(
            ig_connect.detect_instagram_screen("allow the use of cookies by instagram? decline optional cookies"),
            "cookie_consent",
        )

    def test_reads_the_ready_screen_either_way(self):
        self.assertEqual(ig_connect.detect_instagram_screen("your instagram creator account is ready"), "ready")
        self.assertEqual(ig_connect.detect_instagram_screen("your instagram creator profile is ready"), "ready")

    def test_keeps_the_older_profile_wording(self):
        self.assertEqual(ig_connect.detect_instagram_screen("change to professional profile"), "change")


class CategoryTests(unittest.TestCase):
    def test_maps_primary_content_category(self):
        self.assertEqual(ig_connect.category_choices(["Beauty", "Lifestyle"]), ("Health/beauty",))
        self.assertEqual(ig_connect.category_choices(["Fashion", "Lifestyle"]), ("Shopping & retail",))
        self.assertEqual(ig_connect.category_choices(["Technology"]), ("Science & Tech", "Tech", "Computers & Internet Website"))

    def test_unknown_category_falls_back_instead_of_blocking(self):
        self.assertEqual(ig_connect.category_choices(["Travel"]), ig_connect.CATEGORY_FALLBACK)


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = ig_state.connect_db(Path(temp.name) / "identity.sqlite3")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE identity (id INTEGER PRIMARY KEY, alias TEXT, profile_id TEXT)")
        self.db.execute("INSERT INTO identity VALUES (2, 'blake.adams@insightapps.io', 'profile-2')")
        self.db.commit()

    def test_new_identity_starts_and_rejects_unknown_fields(self):
        run = ig_state.ensure_run(self.db, 2)
        self.assertEqual(run["stage"], "not_started")
        ig_state.update_run(self.db, 2, stage="ig_logged_in", handle="blake")
        self.assertEqual(ig_state.ensure_run(self.db, 2)["stage"], "ig_logged_in")
        with self.assertRaises(CheckFailed):
            ig_state.update_run(self.db, 2, cookie="secret")

    def test_missing_profile_is_refused(self):
        self.db.execute("UPDATE identity SET profile_id = NULL WHERE id = 2")
        with self.assertRaises(CheckFailed):
            ig_state.ensure_run(self.db, 2)

    def test_stage_order(self):
        self.assertLess(ig_state.stage_rank("token_purchased"), ig_state.stage_rank("ig_logged_in"))
        self.assertLess(ig_state.stage_rank("collabs_connected"), ig_state.stage_rank("waitlist_ineligible"))


class PurchaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        patcher = patch.object(clonefbig_client, "ORDERS_DIR", self.dir / "orders")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_success_saves_the_raw_answer_before_returning(self):
        body = b'{"status":"success","msg":"ok","trans_id":"T1","data":["u|p|2fa|sessionid=s; ds_user_id=1"]}'
        opener = FakeOpener(FakeResponse(body))
        trans_id, items, path = clonefbig_client.buy_token("k" * 64, opener=opener)
        self.assertEqual(trans_id, "T1")
        self.assertEqual(items, ["u|p|2fa|sessionid=s; ds_user_id=1"])
        self.assertTrue(path.exists())
        self.assertIn("api_key", opener.request.data.decode())

    def test_request_uses_the_documented_form_fields(self):
        opener = FakeOpener(FakeResponse(b'{"status":"success","trans_id":"T","data":["a|b|sessionid=1"]}'))
        clonefbig_client.buy_token("key-123", opener=opener)
        body = opener.request.data.decode()
        for fragment in ('name="action"', "buyProduct", 'name="id"', "16", 'name="amount"', 'name="coupon"', 'name="api_key"'):
            self.assertIn(fragment, body)

    def test_remote_error_does_not_echo_the_api_key(self):
        payload = b'{"status":"error","msg":"S\u1ed1 d\u01b0 kh\u00f4ng \u0111\u1ee7"}'
        opener = FakeOpener(error=HTTPError("https://x", 400, "Bad", {}, io.BytesIO(payload)))
        with self.assertRaises(clonefbig_client.PurchaseFailed) as caught:
            clonefbig_client.buy_token("supersecret", opener=opener)
        self.assertNotIn("supersecret", str(caught.exception))
        self.assertIn("S\u1ed1 d\u01b0", str(caught.exception))

    def test_transport_failure_is_marked_ambiguous(self):
        opener = FakeOpener(error=URLError(ConnectionRefusedError(10061, "refused")))
        with self.assertRaises(clonefbig_client.PurchaseFailed) as caught:
            clonefbig_client.buy_token("key", opener=opener)
        self.assertTrue(caught.exception.ambiguous)

    def test_no_balance_is_retryable_and_releases_the_guard(self):
        """HTTP 402 proves no token was issued, so a top-up can buy again."""
        payload = b'{"status":"error","msg":"Insufficient balance, please top up."}'
        opener = FakeOpener(error=HTTPError("https://x", 402, "Payment Required", {}, io.BytesIO(payload)))
        with self.assertRaises(clonefbig_client.PurchaseFailed) as caught:
            clonefbig_client.buy_token("key", opener=opener)
        self.assertFalse(caught.exception.ambiguous)
        self.assertTrue(caught.exception.retryable)

    def test_success_without_data_is_ambiguous_and_saves_nothing(self):
        opener = FakeOpener(FakeResponse(b'{"status":"success","trans_id":"T2","data":[]}'))
        with self.assertRaises(clonefbig_client.PurchaseFailed) as caught:
            clonefbig_client.buy_token("key", opener=opener)
        self.assertTrue(caught.exception.ambiguous)

    def test_missing_key_fails_before_the_network(self):
        with self.assertRaises(clonefbig_client.PurchaseFailed):
            clonefbig_client.buy_token("", opener=FakeOpener())


class BuyGuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(patch.stopall)
        patch.object(ig_state, "IDENTITY_DB", Path(temp.name) / "identity.sqlite3").start()
        patch.object(ig_state, "TOKEN_STORE", Path(temp.name) / "tokens.json").start()
        from contextlib import closing
        import sqlite3
        with closing(sqlite3.connect(Path(temp.name) / "identity.sqlite3")) as db:
            db.execute("CREATE TABLE identity (id INTEGER PRIMARY KEY, alias TEXT, profile_id TEXT)")
            db.execute("INSERT INTO identity VALUES (1, 'a@example.invalid', 'profile-1')")
            db.commit()

    def test_unconfirmed_order_blocks_a_second_purchase(self):
        from contextlib import closing
        with closing(ig_state.connect_db()) as db:
            ig_state.ensure_run(db, 1)
            ig_state.update_run(db, 1, stage="token_pending")
            with self.assertRaisesRegex(CheckFailed, "no confirmed result"):
                ig_buy.buy_identity(db, 1, {})

    def test_repurchase_limit_is_enforced_before_the_network(self):
        from contextlib import closing
        with closing(ig_state.connect_db()) as db:
            ig_state.ensure_run(db, 1)
            ig_state.update_run(db, 1, stage="token_purchased", purchase_attempts=3)
            with self.assertRaisesRegex(CheckFailed, "repurchase limit"):
                ig_buy.buy_identity(db, 1, {}, limit=2)

    def test_purchase_hold_blocks_even_the_first_order(self):
        from contextlib import closing
        with closing(ig_state.connect_db()) as db:
            ig_state.ensure_run(db, 1)
            with patch.dict("os.environ", {"VELA_IG_PURCHASE_HOLD": "1"}):
                with self.assertRaisesRegex(CheckFailed, "on hold"):
                    ig_buy.buy_identity(db, 1, {}, limit=0)


class IdentityCsvTests(unittest.TestCase):
    def test_writes_handle_and_reference_without_touching_other_rows(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "final_identity_list.csv"
        rows = [
            ["1", "a@example.invalid", "A", "A", "yes", "1990-01-01", "United States", "Beauty | Lifestyle",
             "Skin Care | Makeup", "yes", "", ""],
            ["2", "b@example.invalid", "B", "B", "no", "1990-02-02", "United States", "Fashion | Lifestyle",
             "Clothing", "yes", "", ""],
        ]
        with path.open("w", encoding="utf-8-sig", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(FINAL_COLUMNS)
            writer.writerows(rows)
        with patch.object(ig_state, "FINAL_IDENTITY_LIST", path):
            ig_state.update_identity_csv(2, "blake.ig", "local:instagram-tokens.json#0002")
            saved = read_rows(path, FINAL_COLUMNS)
        self.assertEqual(saved[1], rows[0])
        self.assertEqual(saved[2][-2:], ["blake.ig", "local:instagram-tokens.json#0002"])

    def test_repository_list_matches_the_expected_columns(self):
        with FINAL_IDENTITY_LIST.open(encoding="utf-8-sig", newline="") as source:
            header = next(csv.reader(source))
        self.assertEqual(tuple(header), FINAL_COLUMNS)


class CliTests(unittest.TestCase):
    def test_identity_ranges_are_parsed_and_deduplicated(self):
        self.assertEqual(ig_pipeline.parse_identities("2-5, 4"), [2, 3, 4, 5])
        self.assertEqual(ig_pipeline.parse_identities(" 7 "), [7])


if __name__ == "__main__":
    unittest.main()
