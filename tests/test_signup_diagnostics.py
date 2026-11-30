import sys
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from shopify_signup import (
    account_form_matches, passkey_prompt, reconcile_trial, shopify_account_created,
    shopify_admin_onboarding, signup_page_issue, verified_account_profile,
)


class SignupDiagnosticsTests(unittest.TestCase):
    def test_method_not_allowed_is_not_store_onboarding(self):
        page = Mock(url="https://admin.shopify.com/signup")
        page.locator.return_value.inner_text.return_value = "Method Not Allowed"
        self.assertEqual(signup_page_issue(page), "shopify_method_not_allowed")
        self.assertFalse(shopify_admin_onboarding(page.url))

    def test_matching_form_requires_assigned_email(self):
        page = Mock(url="https://accounts.shopify.com/signup")
        email, password = Mock(), Mock()
        email.count.return_value = password.count.return_value = 1
        email.input_value.return_value = "other@example.test"
        page.locator.side_effect = [email, password]
        self.assertFalse(account_form_matches(page, "assigned@example.test"))

    def test_signup_error_does_not_match_other_hosts(self):
        page = Mock(url="https://example.test/signup")
        self.assertIsNone(signup_page_issue(page))

    def test_trial_checkout_counts_as_account_created(self):
        self.assertTrue(shopify_account_created(
            "https://admin.shopify.com/signup/40d59730-9174-46ec-9dff-5108d22f65e1/subscribe/checkout",
        ))
        self.assertFalse(shopify_account_created("https://admin.shopify.com/signup"))
        self.assertFalse(shopify_account_created("https://accounts.shopify.com/signup"))

    def test_passkey_prompt_matches_only_its_path(self):
        self.assertTrue(passkey_prompt(Mock(url="https://accounts.shopify.com/enroll-passkeys")))
        self.assertFalse(passkey_prompt(Mock(url="https://accounts.shopify.com/select")))

    def test_verified_profile_requires_account_profile_path(self):
        self.assertFalse(verified_account_profile(
            Mock(url="https://accounts.shopify.com/signup"), "assigned@example.test",
        ))

    @patch("shopify_signup.transition")
    @patch("shopify_signup.load_config", return_value={})
    @patch("shopify_signup.gpm_browser")
    def test_reconcile_uses_matching_form_when_old_error_tab_remains(self, gpm_browser, load_config, transition):
        stale = Mock(url="https://admin.shopify.com/signup")
        stale.locator.return_value.inner_text.return_value = "Method Not Allowed"
        account = Mock(url="https://accounts.shopify.com/signup")
        email, password = Mock(), Mock()
        email.count.return_value = password.count.return_value = 1
        email.input_value.return_value = "assigned@example.test"
        account.locator.side_effect = [email, password]
        gpm_browser.return_value = nullcontext(Mock(contexts=[Mock(pages=[stale, account])]))
        db = Mock()
        run = {"alias": "assigned@example.test"}
        reconcile_trial(db, {"profile_id": "profile"}, run)
        transition.assert_called_once_with(db, run, "trial_opened")


if __name__ == "__main__":
    unittest.main()
