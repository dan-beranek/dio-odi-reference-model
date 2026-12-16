import json
import unittest

from scripts.bing_answers_discovery import QUESTIONS, is_relevant_bing_query, parse_answers_stream


class AnswersDiscoveryTests(unittest.TestCase):
    def test_eight_distinct_questions(self):
        self.assertEqual(len(QUESTIONS), 8)
        self.assertEqual(len({item["id"] for item in QUESTIONS}), 8)

    def test_relevance_filter(self):
        self.assertTrue(is_relevant_bing_query("Digital Identity Optimization"))
        self.assertTrue(is_relevant_bing_query("ODI ontology registry"))
        self.assertTrue(is_relevant_bing_query("Daniel Beránek"))
        self.assertFalse(is_relevant_bing_query("weather in Prague"))
        self.assertFalse(is_relevant_bing_query("best running shoes"))

    def test_stream_parser(self):
        events = [
            {"choices": [{"delta": {"content": "Answer text. "}}]},
            {"choices": [{"delta": {"content": '<citation>{"number":1,"url":"https://example.org/ref","snippet":"Example source."}</citation>'}}]},
            {"choices": [{"delta": {"content": '<usage>{"X-Request-Requests":1,"X-Request-Queries":1}</usage>'}}]},
        ]
        raw = "".join("data: " + json.dumps(item) + "\n\n" for item in events) + "data: [DONE]\n\n"
        parsed = parse_answers_stream(raw.encode("utf-8"))
        self.assertEqual(parsed["answer"], "Answer text.")
        self.assertEqual(parsed["citations"][0]["url"], "https://example.org/ref")
        self.assertEqual(parsed["usage"]["X-Request-Requests"], 1)

    def test_deduplicate_citations(self):
        event = {"choices": [{"delta": {"content": (
            '<citation>{"number":1,"url":"https://example.org/ref","snippet":"one"}</citation>'
            '<citation>{"number":2,"url":"https://example.org/ref","snippet":"two"}</citation>'
        )}}]}
        parsed = parse_answers_stream(("data: " + json.dumps(event) + "\n\n").encode("utf-8"))
        self.assertEqual(len(parsed["citations"]), 1)


if __name__ == "__main__":
    unittest.main()
