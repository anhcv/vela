import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from observe_shopify_signup import navigation_response, shopify_route


class SignupObservationTests(unittest.TestCase):
    def test_only_known_routes_are_reported(self):
        self.assertEqual(
            shopify_route("https://admin.shopify.com/store/private-store/setup?code=private#secret"),
            "admin.shopify.com/store/{store}",
        )
        self.assertEqual(
            shopify_route("https://accounts.shopify.com/unknown/private-path?email=private"),
            "accounts.shopify.com/{other}",
        )
        self.assertIsNone(shopify_route("https://admin.shopify.com@other.example/signup"))
        self.assertIsNone(shopify_route("https://[unclosed"))

    @patch("observe_shopify_signup.emit")
    def test_records_only_allowed_response_metadata(self, emit):
        request = Mock(
            url="https://admin.shopify.com/signup?private=secret",
            method="POST",
            redirected_from=Mock(url="https://www.shopify.com/free-trial?private=secret"),
        )
        request.is_navigation_request.return_value = True
        response = Mock(request=request, status=405)
        response.header_value.side_effect = {
            "location": "https://accounts.shopify.com/signup?code=secret",
            "allow": "POST, GET, private",
            "cf-mitigated": "challenge",
            "cf-ray": "0123456789abcdef-SJC",
        }.get
        navigation_response(6, response)
        emit.assert_called_once_with(
            6, "navigation_response", route="admin.shopify.com/signup", status=405,
            method="POST", redirected_from="www.shopify.com/free-trial",
            location="accounts.shopify.com/signup", allow=["POST", "GET"],
            cloudflare_challenge=True, cf_ray="0123456789abcdef-SJC",
        )


if __name__ == "__main__":
    unittest.main()
