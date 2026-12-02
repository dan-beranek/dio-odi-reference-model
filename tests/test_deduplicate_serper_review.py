import unittest

from scripts.deduplicate_serper_review import build_deduplication_report


class SerperReviewDeduplicationTests(unittest.TestCase):
    def test_only_accepted_rows_are_grouped_and_all_provenance_is_preserved(self):
        review = {
            "report_type": "serper-one-off-primary-source-review",
            "generated_at": "2026-12-02T18:00:00+00:00",
            "candidates": [
                {
                    "candidate_id": "row-a",
                    "human_review_status": "accepted",
                    "post_review_deduplication_key": "doi:10.5281/zenodo.1234567",
                    "title": "First representation",
                    "source_url": "https://doi.org/10.5281/zenodo.1234567",
                    "source_urls": ["https://doi.org/10.5281/zenodo.1234567"],
                    "search_query": '"DIO/ODI"',
                    "serp_position": 1,
                    "relevance_score": 90,
                },
                {
                    "candidate_id": "row-b",
                    "human_review_status": "accepted",
                    "post_review_deduplication_key": "doi:10.5281/zenodo.1234567",
                    "title": "Second representation",
                    "source_url": "https://zenodo.org/records/1234567",
                    "source_urls": ["https://zenodo.org/records/1234567"],
                    "search_query": '"10.5281/zenodo.1234567"',
                    "serp_position": 7,
                    "relevance_score": 100,
                },
                {
                    "candidate_id": "row-c",
                    "human_review_status": "rejected",
                    "post_review_deduplication_key": "doi:10.5281/zenodo.1234567",
                    "source_url": "https://example.org/rejected",
                },
                {
                    "candidate_id": "row-d",
                    "human_review_status": "pending",
                    "post_review_deduplication_key": "doi:10.5281/zenodo.1234567",
                    "source_url": "https://example.org/pending",
                },
                {
                    "candidate_id": "row-e",
                    "human_review_status": "accepted",
                    "post_review_deduplication_key": None,
                    "source_url": "https://example.org/accepted-without-key",
                },
            ],
        }

        report = build_deduplication_report(review)

        self.assertEqual(report["counts"]["input_rows"], 5)
        self.assertEqual(report["counts"]["accepted_rows"], 3)
        self.assertEqual(report["counts"]["rejected_rows"], 1)
        self.assertEqual(report["counts"]["pending_or_unreviewed_rows"], 1)
        self.assertEqual(report["counts"]["accepted_rows_grouped"], 2)
        self.assertEqual(report["counts"]["unique_identity_groups"], 1)
        self.assertEqual(report["counts"]["accepted_rows_without_deduplication_key"], 1)

        group = report["groups"][0]
        self.assertEqual(group["candidate_count"], 2)
        self.assertEqual(set(group["candidate_ids"]), {"row-a", "row-b"})
        self.assertEqual(
            set(group["source_urls"]),
            {
                "https://doi.org/10.5281/zenodo.1234567",
                "https://zenodo.org/records/1234567",
            },
        )
        self.assertEqual(
            {row["search_query"] for row in group["records"]},
            {'"DIO/ODI"', '"10.5281/zenodo.1234567"'},
        )
        self.assertEqual(
            report["accepted_rows_without_deduplication_key"][0]["candidate_id"],
            "row-e",
        )
        self.assertFalse(report["review_policy"]["canonical_registry_writes"])
        self.assertFalse(report["review_policy"]["semantic_change_feed_writes"])



    def test_same_identifier_is_never_grouped_across_destination_classes(self):
        key = "doi:10.5281/zenodo.1234567"
        review = {"candidates": [
            {
                "candidate_id": "author-copy",
                "processing_decision": "include",
                "destination_classification": "author-corpus",
                "post_review_deduplication_key": key,
                "source_url": "https://zenodo.org/records/1234567",
            },
            {
                "candidate_id": "external-copy",
                "processing_decision": "include",
                "destination_classification": "external-reception",
                "post_review_deduplication_key": key,
                "source_url": "https://example.org/citation",
            },
            {
                "candidate_id": "excluded",
                "processing_decision": "exclude",
                "destination_classification": "excluded",
                "post_review_deduplication_key": key,
            },
        ]}
        report = build_deduplication_report(review)
        self.assertEqual(report["counts"]["accepted_rows"], 2)
        self.assertEqual(report["counts"]["rejected_rows"], 1)
        self.assertEqual(report["counts"]["unique_identity_groups"], 2)
        self.assertEqual(
            {group["destination_classification"] for group in report["groups"]},
            {"author-corpus", "external-reception"},
        )


    def test_verified_report_does_not_deduplicate_rows_requiring_manual_review(self):
        review = {
            "report_type": "serper-one-off-post-review-verification",
            "candidates": [
                {
                    "candidate_id": "verified",
                    "processing_decision": "include",
                    "verification": {"status": "verified"},
                    "destination_classification": "author-corpus",
                    "post_review_deduplication_key": "doi:10.5281/zenodo.1234567",
                },
                {
                    "candidate_id": "needs-review",
                    "processing_decision": "include",
                    "verification": {"status": "needs-manual-review"},
                    "destination_classification": "unresolved",
                    "post_review_deduplication_key": "doi:10.5281/zenodo.1234567",
                },
            ],
        }
        report = build_deduplication_report(review)
        self.assertEqual(report["counts"]["accepted_rows"], 1)
        self.assertEqual(report["counts"]["pending_or_unreviewed_rows"], 1)
        self.assertEqual(report["counts"]["unique_identity_groups"], 1)
        self.assertEqual(report["groups"][0]["candidate_ids"], ["verified"])

if __name__ == "__main__":
    unittest.main()
