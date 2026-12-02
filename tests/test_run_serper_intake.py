import unittest
from unittest.mock import Mock

from scripts import prepare_scf_discovery_candidates as discovery
from scripts.deduplicate_serper_review import build_deduplication_report
from scripts.run_serper_intake import (
    apply_automatic_triage,
    combine_intake_reports,
    prepare_automatic_verification,
    run_automated_intake,
)


class AutomatedSerperIntakeTests(unittest.TestCase):
    def setUp(self):
        self.profile = {
            "identity_phrases": [
                "Digital Identity Optimization",
                "Ontology of Digital Identity",
                "DIO/ODI",
            ],
            "concept_anchors": ["Semantic Connectome"],
        }
        self.works = {
            "author": {
                "name": "Daniel Beránek",
                "orcid": "0009-0004-0050-0264",
                "person_uri": "https://danielberanek.cz/#person",
            },
            "works": [{
                "id": "manifest",
                "title": "Manifest of DIO/ODI",
                "version_doi": "10.5281/zenodo.1234567",
            }],
        }
        self.context = discovery.build_known_context(
            self.works, {}, {}, {}, {"events": []}
        )
        self.context["orcid_values"] = [self.works["author"]["orcid"]]
        self.context["author_names"] = [self.works["author"]["name"]]

    def test_all_unreviewed_occurrences_are_sent_to_verification(self):
        report = {
            "candidates": [
                {"candidate_id": "pending", "human_review_status": "pending"},
                {"candidate_id": "explicitly-excluded", "human_review_status": "rejected"},
            ]
        }
        prepared = prepare_automatic_verification(report)
        self.assertEqual(prepared["candidates"][0]["processing_decision"], "include")
        self.assertEqual(prepared["candidates"][1]["processing_decision"], "exclude")
        self.assertFalse(
            prepared["automation_intake_policy"]["per_result_human_decision_required"]
        )

    def test_fetched_low_evidence_result_is_excluded_but_retained_in_audit(self):
        report = {
            "report_type": "serper-one-off-post-review-verification",
            "candidates": [{
                "candidate_id": "unrelated",
                "source_url": "https://example.org/unrelated",
                "processing_decision": "review",
                "automation_intake": {"serp_evidence": {}},
                "verification": {
                    "status": "needs-manual-review",
                    "page_fetch_status": "fetched",
                    "matched_signals": [],
                    "primary_doi_values": [],
                    "referenced_doi_values": [],
                    "primary_arxiv_ids": [],
                    "referenced_arxiv_ids": [],
                    "relevance_score": 0,
                },
            }],
        }
        routed = apply_automatic_triage(report)
        row = routed["candidates"][0]
        self.assertEqual(len(routed["candidates"]), 1)
        self.assertEqual(row["processing_decision"], "exclude")
        self.assertEqual(
            row["verification"]["status"], "auto-excluded-low-evidence"
        )
        self.assertEqual(row["destination_classification"], "excluded-low-evidence")
        self.assertEqual(routed["automation_summary"]["auto_excluded_low_evidence"], 1)

    def test_unavailable_source_is_retained_in_a_separate_unverified_bucket(self):
        report = {
            "candidates": [{
                "candidate_id": "unavailable",
                "source_url": "https://example.org/blocked",
                "processing_decision": "review",
                "automation_intake": {"serp_evidence": {"matched_signals": ["core-identity-phrase"]}},
                "verification": {
                    "status": "needs-manual-review",
                    "page_fetch_status": "not-retrieved",
                    "matched_signals": [],
                    "relevance_score": 0,
                },
            }]
        }
        routed = apply_automatic_triage(report)
        row = routed["candidates"][0]
        self.assertEqual(row["processing_decision"], "include")
        self.assertEqual(
            row["verification"]["status"], "auto-routed-unverified-source"
        )
        self.assertEqual(row["destination_classification"], "unverified-source")
        self.assertEqual(routed["automation_summary"]["manual_exceptions"], 0)

    def test_relevant_but_unattributed_source_is_grouped_without_becoming_er(self):
        url = "https://example.org/reference"
        page = {
            "title": "Digital Identity Optimization overview",
            "url": url,
            "content": "This page discusses Digital Identity Optimization and its concepts.",
            "public_description": "A third-party overview.",
            "published_date": None,
        }
        candidates = [
            {
                "candidate_id": "occurrence-one",
                "source_url": url,
                "source_urls": [url],
                "title": "DIO overview",
                "serp_title": "DIO overview",
                "serp_snippet": "",
                "search_observation": {"query_id": "identity", "query": '"DIO/ODI"', "query_group": "identity"},
                "matched_signals": [],
                "doi_values": [],
                "referenced_doi_values": [],
                "primary_arxiv_ids": [],
                "referenced_arxiv_ids": [],
                "relevance_score": 0,
            },
            {
                "candidate_id": "occurrence-two",
                "source_url": url,
                "source_urls": [url],
                "title": "DIO overview",
                "serp_title": "DIO overview",
                "serp_snippet": "",
                "search_observation": {"query_id": "identity", "query": '"DIO/ODI"', "query_group": "identity"},
                "matched_signals": [],
                "doi_values": [],
                "referenced_doi_values": [],
                "primary_arxiv_ids": [],
                "referenced_arxiv_ids": [],
                "relevance_score": 0,
            },
        ]
        fetcher = Mock(return_value=page)
        verified, grouped, exceptions = run_automated_intake(
            {"report_type": "serper-one-off-manual-review-queue", "candidates": candidates},
            profile=self.profile,
            context=self.context,
            fetch_page=fetcher,
            page_fetch_delay=0,
        )

        self.assertEqual(fetcher.call_count, 1)
        self.assertEqual(len(verified["candidates"]), 2)
        self.assertEqual(
            {row["verification"]["status"] for row in verified["candidates"]},
            {"auto-routed-unattributed-lead"},
        )
        self.assertEqual(
            {row["destination_classification"] for row in verified["candidates"]},
            {"unattributed-or-ambiguous"},
        )
        self.assertEqual(grouped["counts"]["unique_identity_groups"], 1)
        self.assertEqual(grouped["groups"][0]["candidate_count"], 2)
        self.assertEqual(exceptions["exception_count"], 0)
        self.assertFalse(grouped["review_policy"]["canonical_registry_writes"])
        self.assertFalse(grouped["review_policy"]["semantic_change_feed_writes"])

    def test_provisional_identical_identifiers_stay_separate_by_destination(self):
        key = "doi:10.5281/zenodo.1234567"
        review = {
            "report_type": "serper-one-off-post-review-verification",
            "candidates": [
                {
                    "candidate_id": "unattributed",
                    "processing_decision": "include",
                    "verification": {"status": "auto-routed-unattributed-lead"},
                    "destination_classification": "unattributed-or-ambiguous",
                    "post_review_deduplication_key": key,
                },
                {
                    "candidate_id": "external-lead",
                    "processing_decision": "include",
                    "verification": {"status": "auto-routed-external-reception-lead"},
                    "destination_classification": "external-reception-lead",
                    "post_review_deduplication_key": key,
                },
            ],
        }
        grouped = build_deduplication_report(review)
        self.assertEqual(grouped["counts"]["unique_identity_groups"], 2)
        self.assertEqual(
            {group["destination_classification"] for group in grouped["groups"]},
            {"unattributed-or-ambiguous", "external-reception-lead"},
        )


    def test_primary_page_parser_extracts_structured_authors(self):
        html = """
        <html>
          <head>
            <title>Independent paper</title>
            <meta name="citation_author" content="Alex Researcher">
            <meta name="citation_author" content="Morgan Scholar">
            <meta name="author" content="Alex Researcher">
          </head>
          <body><p>Paper body.</p></body>
        </html>
        """
        page = discovery.parse_primary_page_html(
            html, "https://example.org/paper"
        )
        self.assertEqual(
            page["authors"], ["Alex Researcher", "Morgan Scholar"]
        )

    def test_external_author_with_known_work_reference_is_classified_as_er(self):
        page = {
            "title": "Independent analysis",
            "url": "https://example.org/study",
            "content": "This study cites 10.5281/zenodo.1234567.",
            "authors": ["External Researcher"],
            "published_date": None,
        }
        observation = discovery.resolve_result(
            page,
            provider="Primary source page",
            query={"id": "test", "query": '"DIO/ODI"', "group": "identity"},
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertEqual(observation["authorship_status"], "other-authors-listed")
        candidate = {
            "source_url": observation["url"],
            "authorship_status": observation["authorship_status"],
            "doi_values": observation["doi_values"],
            "referenced_doi_values": observation["referenced_doi_values"],
            "primary_arxiv_ids": observation["primary_arxiv_ids"],
            "referenced_arxiv_ids": observation["referenced_arxiv_ids"],
            "matched_signals": observation["matched_signals"],
        }
        classification = discovery.classify_candidate(candidate, self.context)
        self.assertEqual(
            classification["category"], "independent-external-reception"
        )
        self.assertEqual(classification["confidence"], "high")

    def test_canonical_author_in_primary_page_metadata_routes_to_author_corpus(self):
        page = {
            "title": "DIO/ODI work",
            "url": "https://example.org/work",
            "content": "A page describing a known DIO/ODI work.",
            "authors": ["Daniel Beránek"],
            "published_date": None,
        }
        observation = discovery.resolve_result(
            page,
            provider="Primary source page",
            query={"id": "test", "query": '"DIO/ODI"', "group": "identity"},
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertEqual(observation["authorship_status"], "author-listed")
        classification = discovery.classify_candidate(
            {
                "source_url": observation["url"],
                "authorship_status": observation["authorship_status"],
                "doi_values": observation["doi_values"],
                "primary_arxiv_ids": observation["primary_arxiv_ids"],
                "matched_signals": observation["matched_signals"],
            },
            self.context,
        )
        self.assertEqual(classification["category"], "author-corpus")


    def test_external_author_with_unrelated_doi_is_not_high_confidence_er(self):
        page = {
            "title": "Independent paper about a neighbouring topic",
            "url": "https://example.org/study",
            "content": "This page discusses the topic and cites 10.9999/unrelated.",
            "authors": ["External Researcher"],
            "published_date": None,
        }
        observation = discovery.resolve_result(
            page,
            provider="Primary source page",
            query={"id": "test", "query": '"DIO/ODI"', "group": "identity"},
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertEqual(observation["authorship_status"], "other-authors-listed")
        self.assertIn("10.9999/unrelated", observation["referenced_doi_values"])
        candidate = {
            "source_url": observation["url"],
            "authorship_status": observation["authorship_status"],
            "doi_values": observation["doi_values"],
            "referenced_doi_values": observation["referenced_doi_values"],
            "primary_arxiv_ids": observation["primary_arxiv_ids"],
            "referenced_arxiv_ids": observation["referenced_arxiv_ids"],
            "matched_signals": observation["matched_signals"],
        }
        classification = discovery.classify_candidate(candidate, self.context)
        self.assertEqual(classification["category"], "unattributed-or-ambiguous")
        self.assertEqual(classification["confidence"], "low")
        self.assertEqual(
            classification["subcategory"],
            "author-attribution-or-relevance-unresolved",
        )


    def test_unrelated_doi_does_not_prevent_low_evidence_auto_exclusion(self):
        url = "https://example.org/unrelated"
        page = {
            "title": "Neighbouring topic",
            "url": url,
            "content": "This page concerns an unrelated topic and cites 10.9999/unrelated.",
            "authors": ["External Researcher"],
            "published_date": None,
        }
        candidate = {
            "candidate_id": "unrelated-doi",
            "source_url": url,
            "source_urls": [url],
            "title": "Neighbouring topic",
            "serp_title": "Neighbouring topic",
            "serp_snippet": "",
            "search_observation": {
                "query_id": "identity-dio",
                "query": '"Digital Identity Optimization (DIO)"',
                "query_group": "identity",
            },
            "matched_signals": [],
            "doi_values": [],
            "referenced_doi_values": [],
            "primary_arxiv_ids": [],
            "referenced_arxiv_ids": [],
            "relevance_score": 0,
        }
        verified, grouped, exceptions = run_automated_intake(
            {"candidates": [candidate]},
            profile=self.profile,
            context=self.context,
            fetch_page=lambda _url: page,
            page_fetch_delay=0,
        )
        row = verified["candidates"][0]
        self.assertEqual(row["verification"]["status"], "auto-excluded-low-evidence")
        self.assertEqual(row["processing_decision"], "exclude")
        self.assertEqual(grouped["counts"]["unique_identity_groups"], 0)
        self.assertEqual(exceptions["exception_count"], 0)
        self.assertEqual(len(verified["candidates"]), 1)
        self.assertIn("10.9999/unrelated", row["verification"]["referenced_doi_values"])


    def test_combined_reports_are_verified_once_and_grouped_as_one_intake(self):
        url = "https://example.org/shared-reference"
        row = {
            "candidate_id": "discovery:same-result",
            "source_url": url,
            "source_urls": [url],
            "title": "Digital Identity Optimization overview",
            "serp_title": "Digital Identity Optimization overview",
            "serp_snippet": "",
            "search_observation": {
                "query_id": "identity-dio",
                "query": '"Digital Identity Optimization (DIO)"',
                "query_group": "identity",
            },
            "matched_signals": ["core-identity-phrase"],
            "doi_values": [],
            "referenced_doi_values": [],
            "primary_arxiv_ids": [],
            "referenced_arxiv_ids": [],
            "relevance_score": 50,
        }
        existing = {
            "report_type": "serper-one-off-manual-review-queue",
            "generated_at": "2026-12-02T18:55:00+00:00",
            "query_count": 51,
            "organic_result_count": 255,
            "provider_stats": {"requests_attempted": 81},
            "candidates": [row],
        }
        fresh = {
            "report_type": "serper-one-off-manual-review-queue",
            "generated_at": "2026-12-02T22:00:00+00:00",
            "query_count": 51,
            "organic_result_count": 1,
            "provider_stats": {"requests_attempted": 10},
            "candidates": [row],
        }
        combined = combine_intake_reports([existing, fresh])

        self.assertEqual(len(combined["candidates"]), 2)
        self.assertEqual(combined["query_count"], 102)
        self.assertEqual(combined["organic_result_count"], 256)
        self.assertEqual(combined["provider_stats"]["requests_attempted"], 91)
        self.assertEqual(combined["provider_stats"]["unique_source_urls"], 1)
        self.assertEqual(
            combined["provider_stats"]["duplicate_url_occurrences_retained"], 1
        )
        self.assertEqual(
            {candidate["source_candidate_id"] for candidate in combined["candidates"]},
            {"discovery:same-result"},
        )
        self.assertEqual(
            len({candidate["candidate_id"] for candidate in combined["candidates"]}),
            2,
        )

        page = {
            "title": "Digital Identity Optimization overview",
            "url": url,
            "content": "This page discusses Digital Identity Optimization.",
            "public_description": "An external overview.",
            "published_date": None,
        }
        fetcher = Mock(return_value=page)
        verified, grouped, exceptions = run_automated_intake(
            combined,
            profile=self.profile,
            context=self.context,
            fetch_page=fetcher,
            page_fetch_delay=0,
        )
        self.assertEqual(fetcher.call_count, 1)
        self.assertEqual(len(verified["candidates"]), 2)
        self.assertEqual(grouped["counts"]["accepted_rows_grouped"], 2)
        self.assertEqual(grouped["counts"]["unique_identity_groups"], 1)
        self.assertEqual(grouped["groups"][0]["candidate_count"], 2)
        self.assertEqual(exceptions["exception_count"], 0)


if __name__ == "__main__":
    unittest.main()
