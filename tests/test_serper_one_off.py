import json
import unittest
from unittest.mock import patch

from scripts import prepare_scf_discovery_candidates as discovery
from scripts import run_serper_one_off as serper


class SerperOneOffTests(unittest.TestCase):
    def test_load_canonical_context_accepts_short_form_of_canonical_term(self):
        profile, _ = serper.load_canonical_context()
        self.assertIn("Semantic Connectome", profile["concept_anchors"])

    def test_build_serper_query_preserves_query_and_excludes_first_party_domain(self):
        self.assertEqual(
            serper.build_serper_query('"DIO/ODI"'),
            '"DIO/ODI" -site:danielberanek.cz',
        )
        self.assertEqual(
            serper.build_serper_query('Digital Identity Optimization (DIO)'),
            'Digital Identity Optimization (DIO) -site:danielberanek.cz',
        )
        self.assertEqual(
            serper.build_serper_query('"Semantic Connectome" -site:danielberanek.cz'),
            '"Semantic Connectome" -site:danielberanek.cz',
        )

    def test_serper_metadata_is_discarded_and_only_original_pages_are_returned(self):
        serper_response = {
            "organic": [
                {
                    "title": "SERP-only title must not be retained",
                    "link": "https://example.org/dio-odi",
                    "snippet": "SERP-only snippet must not be retained",
                    "position": 1,
                },
                {
                    "title": "First-party result",
                    "link": "https://vocab.danielberanek.cz/dio-odi/",
                    "snippet": "Must be excluded",
                    "position": 2,
                },
                {
                    "title": "Duplicate URL",
                    "link": "https://example.org/dio-odi?utm_source=google",
                    "snippet": "Must not be retained",
                    "position": 3,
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
        with patch.object(
            discovery, "fetch_json", return_value=serper_response
        ) as api_call, patch.object(
            discovery, "fetch_primary_page", return_value=source_page
        ) as fetch_page, patch.object(serper.time, "sleep"):
            pages, stats = serper.search_serper_private(
                [{"id": "test-query", "query": '"DIO/ODI"', "group": "identity"}],
                "test-api-key",
            )

        self.assertEqual(pages, [source_page])
        self.assertEqual(stats["queries_attempted"], 1)
        self.assertEqual(stats["requests_succeeded"], 1)
        self.assertEqual(stats["first_party_urls_excluded"], 1)
        self.assertEqual(fetch_page.call_count, 1)
        payload = api_call.call_args.kwargs["payload"]
        self.assertEqual(
            payload["q"], '"DIO/ODI" -site:danielberanek.cz'
        )
        self.assertEqual(payload["num"], 5)
        self.assertEqual(api_call.call_args.kwargs["headers"]["X-API-KEY"], "test-api-key")

        serialized = json.dumps(pages, ensure_ascii=False)
        self.assertNotIn("SERP-only title", serialized)
        self.assertNotIn("SERP-only snippet", serialized)
        self.assertNotIn('"position"', serialized)
        self.assertNotIn("test-query", serialized)

    def test_candidates_use_source_page_metadata_and_have_no_query_mapping(self):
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
            "works": [],
        }
        context = discovery.build_known_context(
            works, {}, {}, {}, {"events": []}
        )
        context["orcid_values"] = [works["author"]["orcid"]]
        context["author_names"] = [works["author"]["name"]]
        page = {
            "title": "Independent DIO/ODI reference",
            "url": "https://example.org/dio-odi-reference",
            "published_date": "2026-11-20",
            "content": "Digital Identity Optimization and Ontology of Digital Identity.",
            "public_description": "Source-authored description from the fetched page.",
        }

        candidates = serper.build_candidate_records(
            [page], profile=profile, context=context
        )
        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]
        self.assertEqual(candidate["observations"][0]["provider"], "Primary source page")
        self.assertEqual(candidate["snippet"], "Source-authored description from the fetched page.")
        self.assertEqual(candidate["queries"], [])
        self.assertNotIn("serper", json.dumps(candidate).casefold())
        self.assertNotIn("query", candidate)
        self.assertNotIn("SERP-only", json.dumps(candidate))


if __name__ == "__main__":
    unittest.main()
