import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.error import HTTPError

from scripts import bing_webmaster_backlinks as bing


class BingWebmasterBacklinkTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 15, 20, tzinfo=timezone.utc)

    def test_only_verified_site_properties_are_used_and_results_are_paginated(self):
        calls = []

        def fake_request(method, params, api_key):
            calls.append((method, params, api_key))
            if method == "GetUserSites":
                return {"d": [
                    {"Url": "https://danielberanek.cz/", "IsVerified": True},
                    {"Url": "https://unverified.example/", "IsVerified": False},
                ]}
            self.assertEqual(method, "GetUrlLinks")
            if params["page"] == 0:
                return {"d": {
                    "Details": [
                        {"Url": "https://catalog.example.org/item", "AnchorText": "DIO/ODI"},
                        {"Url": "https://danielberanek.cz/about", "AnchorText": "internal"},
                    ],
                    "TotalPages": 2,
                }}
            return {"d": {
                "Details": [
                    {"Url": "https://journal.example.net/review", "AnchorText": "Reference Model"}
                ],
                "TotalPages": 2,
            }}

        links, check = bing.collect_inbound_links(
            "test-key",
            {
                "https://danielberanek.cz/manifest-dio/",
                "https://unverified.example/asset",
                "https://outside.example/asset",
            },
            now=self.now,
            request_json=fake_request,
        )
        self.assertEqual(check["verified_sites"], 1)
        self.assertEqual(check["target_pages_queried"], 1)
        self.assertEqual(check["api_pages_read"], 2)
        self.assertTrue(check["complete"])
        self.assertEqual(len(links), 3)
        self.assertTrue(all(item["provider"] == "Bing Webmaster API" for item in links))
        self.assertEqual(links[0]["reported_at"], "2026-12-15T20:00:00Z")
        self.assertEqual([call[1].get("page") for call in calls if call[0] == "GetUrlLinks"], [0, 1])
        self.assertTrue(all(call[2] == "test-key" for call in calls))

    def test_property_path_matching_does_not_accept_prefix_lookalikes(self):
        self.assertTrue(bing._site_url_matches_target(
            "https://example.org/research/",
            "https://example.org/research/manifest",
        ))
        self.assertFalse(bing._site_url_matches_target(
            "https://example.org/research/",
            "https://example.org/researcher/manifest",
        ))
        self.assertFalse(bing._site_url_matches_target(
            "https://example.org/research/",
            "https://example.net/research/manifest",
        ))
        self.assertFalse(bing._site_url_matches_target(
            "https://example.org/research/",
            "http://example.org/research/manifest",
        ))

    def test_pagination_truncation_is_reported_as_incomplete(self):
        def fake_request(method, params, api_key):
            if method == "GetUserSites":
                return {"d": [{"Url": "https://example.org/", "IsVerified": True}]}
            return {"d": {"Details": [], "TotalPages": 3}}

        links, check = bing.collect_inbound_links(
            "test-key",
            {"https://example.org/manifest"},
            max_pages_per_target=1,
            request_json=fake_request,
        )
        self.assertEqual(links, [])
        self.assertFalse(check["complete"])
        self.assertTrue(any("pagination limit reached" in item for item in check["errors"]))

    def test_no_verified_sites_is_reported_as_limited_coverage(self):
        links, check = bing.collect_inbound_links(
            "test-key",
            {"https://danielberanek.cz/manifest-dio/"},
            request_json=lambda method, params, key: {"d": [
                {"Url": "https://danielberanek.cz/", "IsVerified": False}
            ]},
        )
        self.assertEqual(links, [])
        self.assertTrue(check["complete"])
        self.assertEqual(check["verified_sites"], 0)
        self.assertIn("No verified", check["reason"])

    def test_api_key_is_not_exposed_in_http_error(self):
        secret = "bing-api-secret"
        error = HTTPError(
            "https://ssl.bing.com/webmaster/api.svc/json/GetUserSites?apikey=" + secret,
            403, "Forbidden", {}, None,
        )
        with patch.object(bing, "urlopen", side_effect=error):
            with self.assertRaises(bing.BingWebmasterError) as raised:
                bing.fetch_bing_json("GetUserSites", {}, secret)
        self.assertNotIn(secret, str(raised.exception))

    def test_json_endpoint_and_response_unwrap(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, limit):
                return json.dumps({"d": [{"Url": "https://example.org/", "IsVerified": True}]}).encode()

        with patch.object(bing, "urlopen", return_value=FakeResponse()) as mocked:
            payload = bing.fetch_bing_json("GetUserSites", {}, "test-key")
        request = mocked.call_args.args[0]
        self.assertIn("/json/GetUserSites?", request.full_url)
        self.assertIn("apikey=test-key", request.full_url)
        self.assertEqual(bing._unwrap(payload)[0]["IsVerified"], True)


if __name__ == "__main__":
    unittest.main()
