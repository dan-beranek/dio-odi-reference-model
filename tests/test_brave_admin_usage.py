import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.error import HTTPError

from scripts import brave_admin_usage


class BraveAdminUsageTests(unittest.TestCase):
    def test_monthly_usage_is_aggregated_without_computing_cost(self):
        payload = {
            "data": [
                {
                    "starting_at": "2026-12-01T00:00:00Z",
                    "results": [
                        {
                            "endpoint": "web",
                            "plan_id": "plan-search",
                            "requests": 12,
                            "queries": None,
                            "input_tokens": None,
                            "output_tokens": None,
                        }
                    ],
                },
                {
                    "starting_at": "2026-12-02T00:00:00Z",
                    "results": [
                        {
                            "endpoint": "web",
                            "plan_id": "plan-search",
                            "requests": 8,
                            "queries": None,
                            "input_tokens": None,
                            "output_tokens": None,
                        },
                        {
                            "endpoint": "answers",
                            "plan_id": "plan-answers",
                            "requests": None,
                            "queries": 3,
                            "input_tokens": 150,
                            "output_tokens": 60,
                        },
                    ],
                },
            ],
            "plans": {
                "plan-search": {
                    "name": "Search",
                    "billing_model": "metered_postpaid",
                    "billed_on": ["requests"],
                },
                "plan-answers": {
                    "name": "Answers",
                    "billing_model": "metered_postpaid",
                    "billed_on": ["queries", "input_tokens", "output_tokens"],
                },
            },
            "data_refreshed_at": "2026-12-02T01:00:00Z",
            "has_more": False,
        }

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, limit):
                return json.dumps(payload).encode("utf-8")

        now = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
        with patch.object(brave_admin_usage, "urlopen", return_value=FakeResponse()) as mocked:
            result = brave_admin_usage.fetch_monthly_usage("admin-key", now=now)

        request = mocked.call_args.args[0]
        self.assertIn("group_by=endpoint", request.full_url)
        self.assertIn("group_by=plan_id", request.full_url)
        self.assertEqual(request.get_header("Authorization"), "Bearer admin-key")
        self.assertEqual(result["period_start"], "2026-12-01")
        self.assertEqual(result["usage_totals"]["requests"], 20)
        self.assertEqual(result["usage_totals"]["queries"], 3)
        self.assertEqual(result["usage_totals"]["input_tokens"], 150)
        self.assertEqual(len(result["by_endpoint_and_plan"]), 2)
        self.assertIn("does not report monetary charges", result["billing_note"])

    def test_admin_key_is_not_exposed_in_http_error(self):
        secret = "brave-admin-secret"
        error = HTTPError(
            "https://api.search.brave.com/admin/v1/usage",
            403, "Forbidden", {}, None,
        )
        with patch.object(brave_admin_usage, "urlopen", side_effect=error):
            with self.assertRaises(brave_admin_usage.BraveAdminUsageError) as raised:
                brave_admin_usage.fetch_monthly_usage(secret)
        self.assertNotIn(secret, str(raised.exception))

    def test_missing_key_and_malformed_response_are_rejected(self):
        with self.assertRaises(brave_admin_usage.BraveAdminUsageError):
            brave_admin_usage.fetch_monthly_usage("")

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, limit):
                return b'{"unexpected": []}'

        with patch.object(brave_admin_usage, "urlopen", return_value=FakeResponse()):
            with self.assertRaises(brave_admin_usage.BraveAdminUsageError):
                brave_admin_usage.fetch_monthly_usage("admin-key")


if __name__ == "__main__":
    unittest.main()
