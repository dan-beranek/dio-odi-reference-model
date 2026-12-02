import unittest
from unittest.mock import Mock

from scripts import prepare_scf_discovery_candidates as discovery
from scripts.verify_serper_review import verify_review_report


class SerperPostReviewVerificationTests(unittest.TestCase):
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

    def test_corrects_wrong_destination_when_registered_primary_doi_proves_author_work(self):
        report = {
            "generated_at": "2026-12-02T18:00:00+00:00",
            "candidates": [{
                "candidate_id": "wrong-destination",
                "source_url": "https://doi.org/10.5281/zenodo.1234567",
                "title": "Manifest of DIO/ODI",
                "serp_title": "Manifest of DIO/ODI",
                "serp_snippet": "",
                "search_observation": {
                    "query_id": "doi",
                    "query": '"10.5281/zenodo.1234567"',
                    "query_group": "work-identifier",
                },
                "processing_decision": "include",
                "human_review_status": "accepted",
                "destination_classification": "external-reception",
                "review_decision_source": "human",
            }],
        }

        verified = verify_review_report(
            report,
            profile=self.profile,
            context=self.context,
            fetch_page=lambda _url: None,
            verified_at="2026-12-02T21:00:00+01:00",
        )
        row = verified["candidates"][0]
        self.assertEqual(row["processing_decision"], "include")
        self.assertEqual(row["destination_classification"], "author-corpus")
        self.assertEqual(row["verification"]["status"], "verified")
        self.assertTrue(row["verification"]["destination_corrected"])
        self.assertEqual(row["human_review_status"], "accepted")
        self.assertEqual(row["review_decision_source"], "human")
        self.assertEqual(verified["verification_summary"]["destinations_corrected"], 1)

    def test_unrelated_fetched_page_returns_to_manual_review_instead_of_silent_exclusion(self):
        report = {
            "candidates": [{
                "candidate_id": "possible-false-positive",
                "source_url": "https://example.org/registry/unrelated",
                "title": "Unrelated result",
                "serp_title": "Unrelated result",
                "serp_snippet": "A general page about unrelated subject matter.",
                "search_observation": {"query_id": "concept", "query": '"Semantic Connectome"', "query_group": "concept-anchor"},
                "processing_decision": "include",
                "human_review_status": "accepted",
                "destination_classification": "unresolved",
            }],
        }
        page = {
            "title": "Unrelated result",
            "url": "https://example.org/unrelated",
            "content": "This page discusses unrelated content only.",
            "public_description": "A general page.",
            "published_date": None,
        }
        verified = verify_review_report(
            report, profile=self.profile, context=self.context,
            fetch_page=lambda _url: page,
            verified_at="2026-12-02T21:00:00+01:00",
        )
        row = verified["candidates"][0]
        self.assertEqual(row["processing_decision"], "review")
        self.assertEqual(row["destination_classification"], "unresolved")
        self.assertEqual(row["verification"]["status"], "needs-manual-review")
        self.assertEqual(row["human_review_status"], "accepted")
        self.assertEqual(verified["verification_summary"]["needs_manual_review"], 1)

    def test_duplicate_occurrences_are_kept_while_source_page_is_fetched_once(self):
        url = "https://doi.org/10.5281/zenodo.1234567"
        report = {"candidates": [
            {
                "candidate_id": "occurrence-one",
                "source_url": url,
                "title": "Manifest",
                "processing_decision": "include",
                "human_review_status": "accepted",
                "destination_classification": "unresolved",
            },
            {
                "candidate_id": "occurrence-two",
                "source_url": url,
                "title": "Manifest",
                "processing_decision": "include",
                "human_review_status": "accepted",
                "destination_classification": "unresolved",
            },
        ]}
        fetcher = Mock(return_value=None)
        verified = verify_review_report(
            report, profile=self.profile, context=self.context,
            fetch_page=fetcher, verified_at="2026-12-02T21:00:00+01:00",
        )
        self.assertEqual(len(verified["candidates"]), 2)
        self.assertEqual(fetcher.call_count, 1)
        self.assertEqual(
            [row["candidate_id"] for row in verified["candidates"]],
            ["occurrence-one", "occurrence-two"],
        )

    def test_excluded_rows_are_not_fetched_or_reclassified(self):
        report = {"candidates": [{
            "candidate_id": "excluded",
            "source_url": "https://example.org/not-to-fetch",
            "processing_decision": "exclude",
            "human_review_status": "rejected",
            "destination_classification": "excluded",
        }]}
        fetcher = Mock()
        verified = verify_review_report(
            report, profile=self.profile, context=self.context,
            fetch_page=fetcher, verified_at="2026-12-02T21:00:00+01:00",
        )
        self.assertEqual(fetcher.call_count, 0)
        self.assertEqual(verified["candidates"][0]["processing_decision"], "exclude")
        self.assertEqual(verified["candidates"][0]["verification"]["status"], "not-included")


if __name__ == "__main__":
    unittest.main()
