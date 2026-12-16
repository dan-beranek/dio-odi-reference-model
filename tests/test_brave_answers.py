import json
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError

from scripts import run_brave_answers


class FakeResponse:
    def __init__(self, chunks, headers=None):
        self._chunks = [chunk.encode("utf-8") for chunk in chunks]
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __iter__(self):
        return iter(self._chunks)

    def getheader(self, name):
        return self.headers.get(name)


def sse(content):
    payload = {"choices": [{"delta": {"content": content}}]}
    return "data: " + json.dumps(payload) + "\n\n"


class BraveAnswersTests(unittest.TestCase):
    def test_parse_questions_is_bounded_and_ignores_blank_lines(self):
        self.assertEqual(
            run_brave_answers.parse_questions("first question\n\nsecond question\n"),
            ["first question", "second question"],
        )
        with self.assertRaises(run_brave_answers.BraveAnswersError):
            run_brave_answers.parse_questions("")
        with self.assertRaises(run_brave_answers.BraveAnswersError):
            run_brave_answers.parse_questions("\n".join(["question"] * 6))

    def test_answer_stream_extracts_citations_usage_and_plain_answer(self):
        citation = {
            "number": 1,
            "url": "https://example.org/paper",
            "snippet": "Primary source",
            "start_index": 0,
            "end_index": 6,
        }
        usage = {"X-Request-Requests": 1, "X-Request-Queries": 1}
        stream = (
            "The paper describes DIO. "
            f"<citation>{json.dumps(citation)}</citation>"
            f"<usage>{json.dumps(usage)}</usage>"
        )
        answer, citations, parsed_usage = run_brave_answers.parse_stream(stream)
        self.assertEqual(answer, "The paper describes DIO.")
        self.assertEqual(len(citations), 1)
        self.assertEqual(citations[0]["url"], "https://example.org/paper")
        self.assertEqual(parsed_usage["X-Request-Queries"], 1)

    def test_request_uses_separate_answers_key_single_user_message_and_citations(self):
        citation = {"number": 1, "url": "https://example.org", "snippet": "Source"}
        stream_content = (
            "A cited answer."
            f"<citation>{json.dumps(citation)}</citation>"
            f"<usage>{json.dumps({'X-Request-Queries': 1})}</usage>"
        )
        response = FakeResponse(
            [sse(stream_content), "data: [DONE]\n\n"],
            headers={"X-Request-Total-Cost": "0.004"},
        )
        opener = Mock(return_value=response)
        result, request_at = run_brave_answers.request_answer(
            "Explain this DIO/ODI reference",
            "answers-secret",
            country="ALL",
            opener=opener,
            clock=Mock(return_value=10.0),
        )
        request = opener.call_args.args[0]
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.get_header("X-subscription-token"), "answers-secret")
        self.assertEqual(body["messages"], [{
            "role": "user",
            "content": "Explain this DIO/ODI reference",
        }])
        self.assertEqual(body["country"], "ALL")
        self.assertTrue(body["stream"])
        self.assertTrue(body["enable_citations"])
        self.assertFalse(body["enable_research"])
        self.assertEqual(result["answer"], "A cited answer.")
        self.assertEqual(result["citations"][0]["url"], "https://example.org")
        self.assertEqual(result["usage"]["response_headers"]["X-Request-Total-Cost"], 0.004)
        self.assertEqual(request_at, 10.0)

    def test_sequential_requests_wait_at_least_six_hundred_milliseconds(self):
        response_one = FakeResponse([sse("First answer"), "data: [DONE]\n\n"])
        response_two = FakeResponse([sse("Second answer"), "data: [DONE]\n\n"])
        opener = Mock(side_effect=[response_one, response_two])
        clock = Mock(side_effect=[0.0, 0.2, 0.6])
        sleeper = Mock()
        report = run_brave_answers.run_answers(
            ["first", "second"], "answers-secret",
            opener=opener, sleeper=sleeper, clock=clock,
        )
        self.assertEqual(report["request_count"], 2)
        sleeper.assert_called_once()
        self.assertAlmostEqual(sleeper.call_args.args[0], 0.4)

    def test_rate_limit_retries_but_quota_limit_does_not_expose_secret(self):
        secret = "answers-secret"
        limited = HTTPError(
            run_brave_answers.API_URL, 429, "Rate limited",
            {"X-RateLimit-Reset": "1, 1000"}, None,
        )
        limited.read = lambda size=-1: json.dumps({
            "error": {"code": "RATE_LIMITED"}
        }).encode("utf-8")
        success = FakeResponse([sse("Recovered answer"), "data: [DONE]\n\n"])
        opener = Mock(side_effect=[limited, success])
        sleeper = Mock()
        result, _ = run_brave_answers.request_answer(
            "retry after rate limiting", secret, opener=opener,
            sleeper=sleeper, clock=Mock(side_effect=[0.0, 1.0]),
        )
        self.assertEqual(result["answer"], "Recovered answer")
        sleeper.assert_called_once_with(1.0)

        quota = HTTPError(run_brave_answers.API_URL, 429, "Quota", {}, None)
        quota.read = lambda size=-1: json.dumps({
            "error": {"code": "QUOTA_LIMITED"}
        }).encode("utf-8")
        quota_opener = Mock(side_effect=quota)
        with self.assertRaises(run_brave_answers.BraveAnswersError) as raised:
            run_brave_answers.request_answer("question", secret, opener=quota_opener)
        self.assertIn("quota", str(raised.exception).lower())
        self.assertNotIn(secret, str(raised.exception))


if __name__ == "__main__":
    unittest.main()
