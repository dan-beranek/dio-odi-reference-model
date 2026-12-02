import json
import unittest
from unittest.mock import patch

from scripts import prepare_scf_discovery_candidates as discovery
from scripts import run_serper_one_off as serper


class SerperOneOffTests(unittest.TestCase):
    def test_load_canonical_context_accepts_short_form_of_canonical_term(self):
        profile, _ = serper.load_canonical_context()
        self.assertIn("Semantic Connectome", profile["concept_anchors"])

    def test_serper_queries_include_all_eligible_work_titles_and_dois(self):
        profile = {
            "identity_queries": [],
            "identity_phrases": [],
            "concept_anchors": [],
            "work_title_query_limit": 1,
            "identifier_query_limit": 1,
            "excluded_work_titles": [],
            "relationship_queries": [],
        }
        works = {
            "author": {"name": "Researcher", "orcid": "0000-0000-0000-0000"},
            "works": [
                {
                    "id": "paper-one",
                    "title": "First Canonical Paper",
                    "type": "publication-preprint",
                    "version_doi": "10.5281/zenodo.1111111",
                    "concept_doi": "10.5281/zenodo.1111110",
                },
                {
                    "id": "paper-two",
                    "title": "Second Canonical Paper",
                    "type": "publication-article",
                    "versions": [
                        {"version": "1.0", "doi": "10.5281/zenodo.2222222"},
                    ],
                },
                {
                    "id": "software",
                    "title": "Software Is Not a Work-Title Query",
                    "type": "software",
                    "version_doi": "10.5281/zenodo.3333333",
                },
                {
                    "id": "arxiv-paper",
                    "title": "Third Canonical Paper",
                    "type": "publication-preprint",
                    "version_doi": "10.5281/zenodo.4444444",
                    "arxiv": {"id": "2610.37407"},
                },
            ],
        }

        queries = serper.build_serper_queries(profile, works)
        title_queries = [
            item["query"] for item in queries
            if item["group"] == "known-work-title"
        ]
        doi_queries = [
            item["query"] for item in queries
            if item["group"] == "work-identifier"
            and item["query"].startswith('"10.')
        ]
        arxiv_queries = [
            item["query"] for item in queries
            if item["group"] == "work-identifier"
            and ("2610.37407" in item["query"] or "arXiv:2610.37407" in item["query"])
        ]

        self.assertEqual(len(title_queries), 3)
        self.assertIn('"First Canonical Paper"', title_queries)
        self.assertIn('"Second Canonical Paper"', title_queries)
        self.assertIn('"Third Canonical Paper"', title_queries)
        self.assertEqual(len(doi_queries), 5)
        self.assertGreaterEqual(len(arxiv_queries), 5)
        self.assertTrue(any('"https://arxiv.org/abs/2610.37407"' == q for q in arxiv_queries))
        self.assertTrue(any('intext:"arxiv.org/abs/2610.37407"' == q for q in arxiv_queries))

    def test_build_serper_query_does_not_inject_a_domain_exclusion(self):
        self.assertEqual(
            serper.build_serper_query('"DIO/ODI"'),
            '"DIO/ODI"',
        )
        self.assertEqual(
            serper.build_serper_query('"https://arxiv.org/abs/2610.37407"'),
            '"https://arxiv.org/abs/2610.37407"',
        )

    def test_every_organic_result_is_retained_and_page_fetch_is_only_cached(self):
        serper_response = {
            "organic": [
                {
                    "title": "External result title",
                    "link": "https://example.org/dio-odi",
                    "snippet": "External result snippet",
                    "position": 1,
                },
                {
                    "title": "First-party result",
                    "link": "https://vocab.danielberanek.cz/dio-odi/",
                    "snippet": "First-party content is still reviewable",
                    "position": 2,
                },
                {
                    "title": "Duplicate URL variant",
                    "link": "https://example.org/dio-odi?utm_source=google",
                    "snippet": "This hit must remain a separate review row",
                    "position": 3,
                },
                {
                    "title": "Result without URL",
                    "snippet": "Retain even when no URL is supplied",
                    "position": 4,
                },
                {
                    "title": "Invalid non-HTTP URL",
                    "link": "ftp://example.org/archive",
                    "snippet": "Retain as an un-fetchable lead",
                    "position": 5,
                },
            ]
        }
        source_page = {
            "title": "Title parsed from the original source page",
            "url": "https://example.org/dio-odi",
            "published_date": "2026-11-20",
            "content": "Digital Identity Optimization and the DIO/ODI reference model.",
            "public_description": "Description parsed from the original source page.",
        }
        first_party_page = {
            "title": "First-party source page",
            "url": "https://vocab.danielberanek.cz/dio-odi/",
            "published_date": None,
            "content": "Canonical DIO/ODI vocabulary.",
            "public_description": "Canonical vocabulary page.",
        }

        def fetch_page(url):
            return first_party_page if "vocab." in url else source_page

        with patch.object(
            discovery, "fetch_json", return_value=serper_response
        ) as api_call, patch.object(
            discovery, "fetch_primary_page", side_effect=fetch_page
        ) as fetch, patch.object(serper.time, "sleep"):
            rows, stats = serper.search_serper_private(
                [{"id": "test-query", "query": '"DIO/ODI"', "group": "identity"}],
                "test-api-key",
                fetch_pages=True,
                max_pages_per_query=1,
            )

        self.assertEqual(len(rows), 5)
        self.assertEqual(stats["organic_results_seen"], 5)
        self.assertEqual(stats["review_rows_retained"], 5)
        self.assertEqual(stats["unique_source_urls"], 2)
        self.assertEqual(stats["duplicate_url_occurrences_retained"], 1)
        self.assertEqual(stats["first_party_urls_included"], 1)
        self.assertEqual(stats["organic_results_without_url"], 1)
        self.assertEqual(stats["organic_results_with_invalid_url"], 1)
        self.assertEqual(stats["source_pages_fetched"], 2)
        self.assertEqual(fetch.call_count, 2)

        payload = api_call.call_args.kwargs["payload"]
        self.assertEqual(payload["q"], '"DIO/ODI"')
        self.assertEqual(payload["num"], 100)
        self.assertNotIn("gl", payload)
        self.assertNotIn("hl", payload)
        self.assertNotIn("-site:danielberanek.cz", payload["q"])
        self.assertEqual(api_call.call_args.kwargs["headers"]["X-API-KEY"], "test-api-key")

        # The duplicate URL has its own row and query/rank context. A fetch cache
        # must not become a result filter.
        self.assertEqual(rows[0]["normalized_url"], rows[2]["normalized_url"])
        self.assertNotEqual(rows[0]["discovered_url"], rows[2]["discovered_url"])
        self.assertEqual(rows[0]["page_fetch_status"], "fetched")
        self.assertEqual(rows[2]["page_fetch_status"], "fetched")
        self.assertEqual(rows[3]["page_fetch_status"], "invalid-or-missing-url")
        self.assertEqual(rows[4]["page_fetch_status"], "invalid-or-missing-url")

    def test_pagination_continues_after_a_short_page_and_stops_on_empty_page(self):
        page_one = {
            "organic": [
                {"title": "Page one result 1", "link": "https://example.org/a", "position": 1},
                {"title": "Page one result 2", "link": "https://example.org/b", "position": 2},
            ]
        }
        page_two = {
            "organic": [
                {"title": "Page two result 1", "link": "https://example.org/c", "position": 1},
            ]
        }
        page_three = {"organic": []}
        responses = {1: page_one, 2: page_two, 3: page_three}

        def fetch_json(_url, **kwargs):
            return responses[kwargs["payload"]["page"]]

        with patch.object(
            discovery, "fetch_json", side_effect=fetch_json
        ) as api_call, patch.object(serper.time, "sleep") as sleep_mock:
            rows, stats = serper.search_serper_private(
                [{"id": "arxiv-url", "query": '"arxiv.org/abs/2610.37407"', "group": "work-identifier"}],
                "test-key",
                results_per_query=100,
                max_pages_per_query=10,
            )

        self.assertEqual(sleep_mock.call_args_list, [unittest.mock.call(4.0), unittest.mock.call(4.0)])
        self.assertEqual(stats["request_interval_seconds"], 4.0)
        self.assertEqual(len(rows), 3)
        self.assertEqual(stats["requests_attempted"], 3)
        self.assertEqual(stats["requests_succeeded"], 3)
        self.assertEqual(stats["pages_with_results"], 2)
        self.assertEqual([row["search_observation"]["page"] for row in rows], [1, 1, 2])
        self.assertEqual(
            [call.kwargs["payload"]["page"] for call in api_call.call_args_list],
            [1, 2, 3],
        )
        self.assertEqual(stats["per_query"][0]["stop_reason"], "empty-page")
        self.assertEqual(stats["per_query"][0]["organic_results"], 3)

    def test_max_page_budget_is_reported_without_dropping_short_pages(self):
        responses = [
            {"organic": [{"title": "page one", "link": "https://example.org/1"}]},
            {"organic": [{"title": "page two", "link": "https://example.org/2"}]},
        ]
        with patch.object(
            discovery, "fetch_json", side_effect=responses
        ), patch.object(serper.time, "sleep"):
            rows, stats = serper.search_serper_private(
                [{"id": "q", "query": "wide query", "group": "identity"}],
                "test-key",
                max_pages_per_query=2,
            )
        self.assertEqual(len(rows), 2)
        self.assertEqual(stats["requests_attempted"], 2)
        self.assertEqual(stats["per_query"][0]["stop_reason"], "page-budget-reached")
        self.assertEqual(stats["per_query"][0]["pages_requested"], 2)


    def test_rate_limit_stops_all_queries_and_is_recorded(self):
        queries = [
            {"id": "q1", "query": "first", "group": "identity"},
            {"id": "q2", "query": "second", "group": "identity"},
            {"id": "q3", "query": "third", "group": "identity"},
        ]
        with patch.object(
            discovery, "fetch_json", side_effect=discovery.DiscoveryError("HTTP 429 for https://google.serper.dev/search")
        ) as api_call, patch.object(serper.time, "sleep") as sleep_mock:
            rows, stats = serper.search_serper_private(
                queries, "test-key", request_interval_seconds=4.0
            )

        self.assertEqual(rows, [])
        self.assertEqual(api_call.call_count, 1)
        self.assertEqual(stats["requests_failed"], 1)
        self.assertEqual(stats["abort_reason"], "rate-limit")
        self.assertEqual(stats["request_errors"][0]["http_status"], 429)
        self.assertEqual(stats["per_query"][0]["stop_reason"], "rate-limit")
        self.assertEqual(sleep_mock.call_count, 0)

    def test_consecutive_request_errors_stop_the_audit_after_configured_limit(self):
        queries = [
            {"id": f"q{index}", "query": f"query {index}", "group": "identity"}
            for index in range(1, 6)
        ]
        with patch.object(
            discovery, "fetch_json", side_effect=discovery.DiscoveryError("Request failed: connection reset")
        ) as api_call, patch.object(serper.time, "sleep") as sleep_mock:
            rows, stats = serper.search_serper_private(
                queries,
                "test-key",
                request_interval_seconds=4.0,
                max_consecutive_request_errors=3,
            )

        self.assertEqual(rows, [])
        self.assertEqual(api_call.call_count, 3)
        self.assertEqual(sleep_mock.call_args_list, [
            unittest.mock.call(4.0),
            unittest.mock.call(4.0),
        ])
        self.assertEqual(stats["requests_failed"], 3)
        self.assertEqual(stats["abort_reason"], "consecutive-request-errors")
        self.assertEqual(len(stats["request_errors"]), 3)
        self.assertTrue(all(item["error_type"] == "transport-error" for item in stats["request_errors"]))

    def test_primary_page_fetch_is_opt_in_and_failed_fetches_do_not_drop_results(self):
        response = {
            "organic": [{
                "title": "Search result that remains reviewable",
                "link": "https://example.org/blocked",
                "snippet": "The original site may block automated fetching.",
                "position": 1,
            }]
        }
        with patch.object(
            discovery, "fetch_json", return_value=response
        ), patch.object(
            discovery, "fetch_primary_page", return_value=None
        ) as fetch, patch.object(serper.time, "sleep"):
            rows, stats = serper.search_serper_private(
                [{"id": "q", "query": "example query", "group": "identity"}],
                "test-key",
                fetch_pages=True,
                max_pages_per_query=1,
            )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["page_fetch_status"], "not-retrieved")
        self.assertEqual(stats["source_pages_not_retrieved"], 1)
        self.assertEqual(fetch.call_count, 1)

    def test_candidate_rows_are_not_semantically_deduplicated_before_human_review(self):
        profile = {
            "identity_phrases": [
                "Digital Identity Optimization",
                "Ontology of Digital Identity",
                "DIO/ODI",
            ],
            "concept_anchors": ["Semantic Connectome", "Reconstruction Failure Modes"],
        }
        works = {
            "author": {
                "name": "Daniel Beránek",
                "orcid": "0009-0004-0050-0264",
            },
            "works": [{
                "id": "manifest",
                "title": "Manifest of DIO/ODI",
                "version_doi": "10.5281/zenodo.1234567",
            }],
        }
        context = discovery.build_known_context(
            works, {}, {}, {}, {"events": []}
        )
        context["orcid_values"] = [works["author"]["orcid"]]
        context["author_names"] = [works["author"]["name"]]
        rows = [
            {
                "discovered_url": "https://doi.org/10.5281/zenodo.1234567",
                "normalized_url": "https://doi.org/10.5281/zenodo.1234567",
                "source_page": None,
                "page_fetch_status": "not-requested",
                "search_observation": {
                    "provider": "Serper Google Search API",
                    "query_id": "arxiv-url",
                    "query": '"https://arxiv.org/abs/2610.37407"',
                    "query_group": "work-identifier",
                    "position": 1,
                    "title": "A first representation",
                    "snippet": "A low-signal result is still reviewable.",
                    "date": None,
                    "url": "https://doi.org/10.5281/zenodo.1234567",
                },
            },
            {
                "discovered_url": "https://zenodo.org/records/1234567",
                "normalized_url": "https://zenodo.org/records/1234567",
                "source_page": None,
                "page_fetch_status": "not-requested",
                "search_observation": {
                    "provider": "Serper Google Search API",
                    "query_id": "identity",
                    "query": '"DIO/ODI"',
                    "query_group": "identity",
                    "position": 2,
                    "title": "A second representation",
                    "snippet": "Another search hit for the same DOI.",
                    "date": None,
                    "url": "https://zenodo.org/records/1234567",
                },
            },
            {
                "discovered_url": "https://example.org/unmatched",
                "normalized_url": "https://example.org/unmatched",
                "source_page": None,
                "page_fetch_status": "not-requested",
                "search_observation": {
                    "provider": "Serper Google Search API",
                    "query_id": "concept",
                    "query": '"Semantic Connectome"',
                    "query_group": "concept-anchor",
                    "position": 3,
                    "title": "A concept-only match",
                    "snippet": "An unrelated result about a different subject.",
                    "date": None,
                    "url": "https://example.org/unmatched",
                },
            },
        ]

        candidates = serper.build_candidate_records(
            rows, profile=profile, context=context
        )
        self.assertEqual(len(candidates), 3)
        self.assertEqual(len({item["candidate_id"] for item in candidates}), 3)
        self.assertEqual(
            candidates[0]["post_review_deduplication_key"],
            candidates[1]["post_review_deduplication_key"],
        )
        self.assertEqual(candidates[2]["match_class"], "unmatched-review-lead")
        self.assertEqual(candidates[2]["relevance_score"], 0)
        self.assertTrue(all(item["human_review_status"] == "pending" for item in candidates))
        self.assertTrue(all(
            item["deduplication_status"] == "deferred-until-human-review"
            for item in candidates
        ))
        self.assertEqual(candidates[0]["search_query_id"], "arxiv-url")

    def test_candidate_queue_contains_every_result_even_without_a_valid_url(self):
        profile = {"identity_phrases": [], "concept_anchors": []}
        works = {"author": {"name": "Daniel Beránek"}, "works": []}
        context = discovery.build_known_context(works, {}, {}, {}, {"events": []})
        rows = [{
            "discovered_url": "",
            "normalized_url": "",
            "source_page": None,
            "page_fetch_status": "invalid-or-missing-url",
            "search_observation": {
                "provider": "Serper Google Search API",
                "query_id": "q",
                "query": "test",
                "query_group": "identity",
                "position": 1,
                "title": "An organic result without a URL",
                "snippet": "Keep this visible for manual review.",
                "date": None,
                "url": "",
            },
        }]
        candidates = serper.build_candidate_records(
            rows, profile=profile, context=context
        )
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["match_class"], "unresolved-url")
        self.assertEqual(candidates[0]["serp_title"], "An organic result without a URL")


if __name__ == "__main__":
    unittest.main()
