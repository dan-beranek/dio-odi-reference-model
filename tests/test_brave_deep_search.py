from __future__ import annotations

import unittest
from unittest.mock import patch

from scripts import run_brave_deep_search as deep_search


def observation_from_page(page, **_kwargs):
    return {
        "provider": "Primary source page",
        "query_id": "",
        "query": "",
        "query_group": "manual-deep-search",
        "title": page["title"],
        "url": page["url"],
        "doi_values": [],
        "referenced_doi_values": [],
        "primary_arxiv_ids": [],
        "referenced_arxiv_ids": ["2610.37407"],
        "published_date": page.get("published_date"),
        "snippet": page.get("public_description", ""),
        "provider_score": None,
        "authorship_status": "not-provided",
        "detected_authors": [],
        "matched_signals": ["known-arxiv-reference"],
        "match_class": "known-work-reference",
        "relevance_score": 95,
        "related_work_ids": ["commit-boundary-paper"],
        "reference_status": "review-required",
        "existing_event_ids": [],
        "evidence_urls": [page["url"]],
    }


class BraveDeepSearchTests(unittest.TestCase):
    def test_main_skips_all_search_calls_during_budget_pause(self):
        with patch.object(
            deep_search.discovery, "brave_search_is_paused", return_value=True
        ), patch("sys.argv", ["run_brave_deep_search.py", "--query", "budget check"]), patch.dict(
            deep_search.os.environ, {"GITHUB_STEP_SUMMARY": ""}
        ), patch.object(deep_search.discovery, "fetch_json") as api_call:
            self.assertEqual(deep_search.main(), 0)
        api_call.assert_not_called()

    def test_short_semantic_connectome_anchor_maps_to_canonical_term(self):
        keywords = {
            "chunks": {
                "C4_semantic_connectome": {"terms": ["Semantic Connectome"]},
                "C5_failures": {"terms": ["Reconstruction Failure Modes"]},
            }
        }
        self.assertEqual(
            deep_search.discovery.noncanonical_concept_anchors(
                ["Semantic Connectome", "Reconstruction Failure Modes"], keywords
            ),
            [],
        )
        self.assertEqual(
            deep_search.discovery.noncanonical_concept_anchors(
                ["Semantic Connectome", "Unknown anchor"], keywords
            ),
            ["Unknown anchor"],
        )
        self.assertEqual(
            deep_search.discovery.noncanonical_concept_anchors(
                ["Semantic Connectome"],
                {"chunks": {"C4": {"terms": ["Semantic Connectome"]}}},
            ),
            [],
        )

    def test_load_context_accepts_discovery_anchors_independent_of_exported_keywords(self):
        documents = {
            "discovery/query-profile.json": {
                "identity_phrases": ["Digital Identity Optimization", "Ontology of Digital Identity"],
                "concept_anchors": ["Semantic Connectome", "Reconstruction Failure Modes"],
            },
            "metadata/works.json": {
                "author": {"name": "Daniel Beranek", "orcid": "0009-0004-0050-0264"}
            },
            "metadata/distributions.json": {},
            "metadata/external-reception.json": {},
            "metadata/application-mappings.json": {},
            "metadata/research-genealogy.json": {},
            "semantic-change-feed/events.json": {},
        }

        with patch.object(
            deep_search.discovery, "read_json",
            side_effect=lambda path: documents[path],
        ), patch.object(
            deep_search.discovery, "build_known_context", return_value={}
        ), patch.object(
            deep_search.discovery, "noncanonical_concept_anchors",
            side_effect=AssertionError("Discovery anchors must not be gated by export keywords"),
        ):
            context, identity_phrases, concept_anchors = deep_search.load_context()

        self.assertEqual(identity_phrases, documents["discovery/query-profile.json"]["identity_phrases"])
        self.assertEqual(concept_anchors, ["Semantic Connectome", "Reconstruction Failure Modes"])
        self.assertEqual(context["author_names"], ["Daniel Beranek"])
        self.assertEqual(context["orcid_values"], ["0009-0004-0050-0264"])

    def test_paginates_until_brave_says_no_more_results_and_discards_serp_metadata(self):
        api_pages = [
            {
                "web": {
                    "results": [
                        {
                            "url": "https://example.org/a",
                            "title": "API-only result title",
                            "description": "API-only search snippet",
                            "rank": 1,
                        },
                        {"url": "https://danielberanek.cz/own-page"},
                    ]
                },
                "query": {"more_results_available": True},
            },
            {
                "web": {
                    "results": [
                        {"url": "https://example.org/a", "title": "Duplicate API title"},
                        {"url": "https://example.net/b", "title": "Another API title"},
                    ]
                },
                "query": {"more_results_available": False},
            },
        ]
        fetched_pages = {
            "https://example.org/a": {
                "title": "Source page A",
                "url": "https://example.org/a",
                "published_date": "2026-11-20",
                "content": "The original source refers to arXiv:2610.37407.",
                "public_description": "Source-authored description A.",
            },
            "https://example.net/b": {
                "title": "Source page B",
                "url": "https://example.net/b",
                "published_date": "2026-11-21",
                "content": "The original source refers to arXiv:2610.37407.",
                "public_description": "Source-authored description B.",
            },
        }

        with patch.object(
            deep_search.discovery, "fetch_json", side_effect=api_pages
        ) as api_call, patch.object(
            deep_search.discovery, "fetch_primary_page",
            side_effect=lambda url: fetched_pages.get(url),
        ) as fetch_page, patch.object(
            deep_search.discovery, "resolve_result", side_effect=observation_from_page
        ), patch.object(
            deep_search.discovery, "classify_candidate",
            return_value={
                "category": "unattributed-or-ambiguous",
                "subcategory": "unattributed-citation-or-reference-lead",
                "confidence": "low",
                "basis": "Test classification.",
            },
        ), patch.object(deep_search.time, "sleep"):
            report = deep_search.run_deep_search(
                '"arXiv:2610.37407"',
                "test-api-key",
                {},
                ["Digital Identity Optimization", "Ontology of Digital Identity"],
                [],
                pages=10,
                count=20,
            )

        self.assertEqual(api_call.call_count, 2)
        self.assertEqual(
            [call.kwargs["payload"]["offset"] for call in api_call.call_args_list],
            [0, 1],
        )
        for call in api_call.call_args_list:
            payload = call.kwargs["payload"]
            self.assertEqual(payload["count"], 20)
            self.assertIn("NOT site:danielberanek.cz", payload["q"])
        self.assertEqual(fetch_page.call_count, 2)
        self.assertEqual(report["pagination"]["stop_reason"], "more_results_unavailable")
        self.assertEqual(report["pagination"]["last_more_results_available"], False)
        self.assertEqual(report["stats"]["api_results_returned"], 4)
        self.assertEqual(report["stats"]["duplicate_result_urls_skipped"], 1)
        self.assertEqual(report["stats"]["first_party_urls_excluded"], 1)
        self.assertEqual(report["stats"]["primary_pages_fetched"], 2)
        self.assertEqual(report["stats"]["unique_source_candidates"], 2)

        serialized = str(report)
        self.assertNotIn("API-only result title", serialized)
        self.assertNotIn("API-only search snippet", serialized)
        self.assertNotIn("Duplicate API title", serialized)
        self.assertIn("Source page A", serialized)
        self.assertIn("Source-authored description A.", serialized)

    def test_page_and_count_limits_are_enforced_before_network_access(self):
        for kwargs in ({"pages": 0}, {"pages": 11}, {"count": 0}, {"count": 21}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    deep_search.run_deep_search(
                        "test query", "test-api-key", {}, [], [], **kwargs
                    )

    def test_missing_pagination_flag_stops_safely(self):
        response = {
            "web": {"results": []},
        }
        with patch.object(
            deep_search.discovery, "fetch_json", return_value=response
        ) as api_call:
            report = deep_search.run_deep_search(
                "test query", "test-api-key", {}, [], [], pages=10, count=20,
            )
        self.assertEqual(api_call.call_count, 1)
        self.assertEqual(report["pagination"]["stop_reason"], "empty_page")
        self.assertEqual(report["pagination"]["pages_checked"], 1)

    def test_provider_query_length_is_validated_after_first_party_exclusion(self):
        with self.assertRaises(ValueError):
            deep_search.run_deep_search(
                "x" * 400, "test-api-key", {}, [], [], pages=1, count=20,
            )


if __name__ == "__main__":
    unittest.main()
