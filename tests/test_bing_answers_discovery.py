import unittest
from unittest.mock import patch

from scripts import bing_answers_discovery as pilot


class BingAnswersPilotTests(unittest.TestCase):
    def test_eight_distinct_questions(self):
        self.assertEqual(len(pilot.QUESTIONS), 8)
        self.assertEqual(len({item["id"] for item in pilot.QUESTIONS}), 8)

    def test_bing_query_relevance_filter(self):
        self.assertTrue(pilot.is_relevant_bing_query("Digital Identity Optimization"))
        self.assertTrue(pilot.is_relevant_bing_query("ODI ontology registry"))
        self.assertTrue(pilot.is_relevant_bing_query("Daniel Beránek"))
        self.assertFalse(pilot.is_relevant_bing_query("weather in Prague"))
        self.assertFalse(pilot.is_relevant_bing_query("best running shoes"))

    def test_reuses_existing_answers_client_for_all_eight_questions(self):
        outputs = [
            ({"question": item["question"], "answer": "answer", "citations": [], "usage": {}}, float(i))
            for i, item in enumerate(pilot.QUESTIONS)
        ]
        with patch.object(pilot.run_brave_answers, "request_answer", side_effect=outputs) as request:
            results = pilot.collect_answers("brave-key")
        self.assertEqual(len(results), 8)
        self.assertEqual(request.call_count, 8)
        self.assertTrue(all(result["status"] == "success" for result in results))
        self.assertTrue(all(call.kwargs["country"] == "ALL" for call in request.call_args_list))

    def test_answer_errors_are_recorded_per_question(self):
        from scripts.run_brave_answers import BraveAnswersError
        with patch.object(
            pilot.run_brave_answers,
            "request_answer",
            side_effect=[BraveAnswersError("Answers plan unavailable")] + [
                ({"question": q["question"], "answer": "ok", "citations": [], "usage": {}}, float(i))
                for i, q in enumerate(pilot.QUESTIONS[1:], start=1)
            ],
        ):
            results = pilot.collect_answers("brave-key")
        self.assertEqual(results[0]["status"], "error")
        self.assertEqual(sum(r["status"] == "success" for r in results), 7)


if __name__ == "__main__":
    unittest.main()
