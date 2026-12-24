import unittest

from scripts.triage_scf_candidates import (
    build_report,
    changed_paths,
    merge_intake_reports,
    triage_discovery,
    triage_external,
    triage_operational,
    triage_registry_change,
)


class TestScfCandidateTriage(unittest.TestCase):
    def test_author_corpus_is_not_promoted_to_external_reception(self):
        candidate = {
            "candidate_id": "discovery:author-1",
            "source_url": "https://github.com/dan-beranek/example",
            "title": "Author repository",
            "reference_status": "review-required",
            "discovery_class": "author-corpus",
            "discovery_subclass": "author-profile-or-repository",
            "classification_confidence": "high",
        }
        row = triage_discovery(candidate, {})
        self.assertEqual(row["triage_disposition"], "author-corpus-or-distribution-trace")
        self.assertFalse(row["requires_human_review"])

    def test_independent_external_reception_requires_review(self):
        candidate = {
            "candidate_id": "discovery:external-1",
            "source_url": "https://zenodo.org/records/25531079",
            "title": "DIO/ODI interoperability export",
            "reference_status": "review-required",
            "discovery_class": "independent-external-reception",
            "discovery_subclass": "externally-authored-identity-related-work",
            "classification_confidence": "medium",
        }
        row = triage_discovery(candidate, {})
        self.assertEqual(row["priority"], "high")
        self.assertTrue(row["requires_human_review"])

    def test_targeted_mcp_search_page_is_not_treated_as_listing(self):
        candidate = {
            "candidate_id": "discovery:mcp-search",
            "source_url": "https://glama.ai/mcp/servers?query=dio-odi-mcp",
            "title": "External DIO/ODI reference URL — source page unavailable",
            "reference_status": "review-required",
            "discovery_class": "unattributed-or-ambiguous",
            "match_class": "targeted-mcp-directory-result",
            "matched_signals": ["mcp-directory-query"],
        }
        row = triage_discovery(candidate, {})
        self.assertEqual(row["triage_disposition"], "directory-search-page-not-record")
        self.assertFalse(row["requires_human_review"])

    def test_known_work_mirror_is_not_counted_as_new_reception(self):
        candidate = {
            "candidate_id": "discovery:mirror",
            "source_url": "https://explore.openaire.eu/search/result?pid=10.5281%2Fzenodo.22257504",
            "title": "The Crisis of Entity Resolution in Heterogeneous AI Environments",
            "reference_status": "review-required",
            "discovery_class": "unattributed-or-ambiguous",
            "match_class": "known-work-or-identifier",
            "matched_signals": ["exact-known-work-title"],
            "related_work_ids": ["crisis-entity-resolution"],
        }
        row = triage_discovery(candidate, {})
        self.assertEqual(row["triage_disposition"], "known-work-index-or-copy")
        self.assertFalse(row["requires_human_review"])

    def test_updated_previously_cited_registry_record_requires_delta_review(self):
        candidate = {
            "candidate_id": "bioregistry-record-change:123",
            "source_url": "https://bioregistry.io/registry/dio-odi",
            "title": "BioRegistry DIO/ODI record update",
            "reference_status": "previously-cited-source-updated",
            "existing_event_ids": ["SCF-2026-051"],
            "before_record": {"name": "DIO/ODI"},
            "after_record": {"name": "DIO/ODI", "mappings": {"tib.ts": "dioodi"}},
        }
        row = triage_external(candidate)
        self.assertEqual(row["triage_disposition"], "human-review-existing-event-delta")
        self.assertEqual(row["changed_fields"], ["mappings"])
        self.assertEqual(row["existing_event_ids"], ["SCF-2026-051"])
        self.assertTrue(row["requires_human_review"])

    def test_deployment_alone_is_not_an_scf_event(self):
        candidate = {
            "candidate_id": "github-deployment:repo:1",
            "kind": "deployment",
            "repository": "dan-beranek/dio-odi-reference-model",
            "head_sha": "abc123",
            "source_url": "https://github.com/actions/runs/1",
            "title": "Pages deployment",
        }
        row = triage_operational(candidate)
        self.assertEqual(row["triage_disposition"], "deployment-observation-not-an-event-by-itself")
        self.assertFalse(row["requires_human_review"])

    def test_incomplete_reception_records_are_routed_by_review_status(self):
        registry = {
            "entries": [
                {
                    "id": "directory-1",
                    "title": "Directory record",
                    "url": "https://example.org/server",
                    "review_status": "link-only",
                    "category": "mcp-directory-discovery",
                },
                {
                    "id": "summary-1",
                    "title": "AI summary",
                    "url": "https://example.org/summary",
                    "review_status": "partially-reviewed",
                    "category": "ai-summary",
                },
            ]
        }
        report = build_report(reception=registry)
        by_id = {row.get("external_reception_record_id"): row for row in report["observations"]}
        self.assertTrue(by_id["directory-1"]["requires_human_review"])
        self.assertFalse(by_id["summary-1"]["requires_human_review"])

    def test_registry_bookkeeping_only_diff_does_not_need_review(self):
        review = {
            "candidates": [
                {
                    "candidate_id": "registry-meta",
                    "title": "External Reception Registry",
                    "source_path": "metadata/external-reception.json",
                    "source_record_id": "__registry_metadata__",
                    "before": {"registry_version": "0.1.1", "generated_on": "2026-12-01"},
                    "after": {"registry_version": "0.1.2", "generated_on": "2026-12-02"},
                }
            ]
        }
        report = build_report(review=review)
        row = report["observations"][0]
        self.assertEqual(row["triage_disposition"], "registry-maintenance-metadata-only")
        self.assertFalse(row["requires_human_review"])

    def test_changed_paths_are_leaf_level_and_deterministic(self):
        self.assertEqual(
            changed_paths({"a": {"x": 1}, "keep": True}, {"a": {"x": 2}, "keep": True}),
            ["a.x"],
        )

    def test_archive_intermediary_is_not_a_directory_listing(self):
        candidate = {
            "candidate_id": "discovery:archive",
            "source_url": "https://archive.ph/fWgSy",
            "title": "archive.ph",
            "reference_status": "review-required",
            "discovery_class": "unattributed-or-ambiguous",
            "match_class": "targeted-mcp-directory-result",
            "matched_signals": ["mcp-directory-query"],
        }
        row = triage_discovery(candidate, {})
        self.assertEqual(row["triage_disposition"], "intermediary-or-generic-index-no-scf-action")
        self.assertFalse(row["requires_human_review"])

    def test_unrelated_arxiv_record_from_reference_query_is_suppressed(self):
        candidate = {
            "candidate_id": "discovery:unrelated-arxiv",
            "source_url": "https://arxiv.org/abs/2610.37207",
            "title": "A nilpotent version of the first Kac conjecture",
            "reference_status": "review-required",
            "discovery_class": "unattributed-or-ambiguous",
            "match_class": "canonical-reference-url-result",
            "matched_signals": ["canonical-reference-url-query"],
            "related_work_ids": [],
        }
        row = triage_discovery(candidate, {})
        self.assertEqual(row["triage_disposition"], "unrelated-arxiv-record-no-scf-action")
        self.assertFalse(row["requires_human_review"])

    def test_discovered_link_only_record_is_not_duplicated_in_registry_queue(self):
        reception = {
            "entries": [{
                "id": "mcp-listing-1",
                "title": "DIO/ODI MCP directory record",
                "url": "https://example.org/mcp/dio-odi",
                "review_status": "link-only",
                "category": "mcp-directory-discovery",
            }]
        }
        discovery = {"candidates": [{
            "candidate_id": "discovery:mcp-listing-1",
            "source_url": "https://example.org/mcp/dio-odi",
            "title": "Search result title",
            "reference_status": "already-registered",
            "discovery_class": "unattributed-or-ambiguous",
            "match_class": "targeted-mcp-directory-result",
            "matched_signals": ["mcp-directory-query"],
        }]}
        report = build_report(discovery=discovery, reception=reception)
        self.assertEqual(len(report["observations"]), 1)
        self.assertEqual(report["observations"][0]["title"], "DIO/ODI MCP directory record")
        self.assertEqual(report["observations"][0]["triage_disposition"], "existing-reception-record-needs-completion")

    def test_external_registry_name_is_used_when_candidate_has_no_title(self):
        row = triage_external({
            "candidate_id": "bioregistry-record-change:123",
            "registry": "BioRegistry",
            "reference_status": "previously-cited-source-updated",
            "existing_event_ids": ["SCF-2026-051"],
            "before_record": {"name": "DIO/ODI"},
            "after_record": {"name": "DIO/ODI", "mappings": {"tib.ts": "dioodi"}},
        })
        self.assertEqual(row["title"], "BioRegistry record update")

    def test_operational_deployment_snapshots_are_deduplicated_by_head_sha(self):
        candidate = {
            "candidate_id": "github-deployment:repo:1",
            "kind": "deployment",
            "repository": "dan-beranek/dio-odi-reference-model",
            "head_sha": "abc123",
            "source_url": "https://github.com/actions/runs/1",
            "title": "Pages deployment",
        }
        from scripts.triage_scf_candidates import deduplicate_candidates
        rows = [triage_operational(candidate), triage_operational({**candidate, "candidate_id": "github-deployment:repo:2"})]
        merged = deduplicate_candidates(rows)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["observed_in_reports"], 2)

    def test_build_report_does_not_enable_writes(self):
        report = build_report()
        self.assertFalse(report["policy"]["automatic_scf_writes"])
        self.assertFalse(report["policy"]["automatic_external_reception_writes"])

    def test_historical_discovery_reports_keep_candidates_missing_from_latest_run(self):
        older = {
            "generated_at": "2026-12-20T10:00:00Z",
            "scan_status": "complete",
            "candidates": [
                {"candidate_id": "candidate-a", "candidate_fingerprint": "fp-a",
                 "title": "Historical lead", "source_url": "https://example.org/a",
                 "reference_status": "review-required"}
            ],
        }
        newer = {
            "generated_at": "2026-12-21T10:00:00Z",
            "scan_status": "complete",
            "candidates": [
                {"candidate_id": "candidate-b", "candidate_fingerprint": "fp-b",
                 "title": "New lead", "source_url": "https://example.org/b",
                 "reference_status": "review-required"}
            ],
        }
        merged = merge_intake_reports([older, newer])
        self.assertEqual({x["candidate_id"] for x in merged["candidates"]}, {"candidate-a", "candidate-b"})
        self.assertEqual(merged["history_report_count"], 2)

    def test_historical_duplicate_uses_latest_candidate_state_and_keeps_provenance(self):
        older = {
            "generated_at": "2026-12-20T10:00:00Z",
            "candidates": [
                {"candidate_id": "candidate-a", "candidate_fingerprint": "fp-a",
                 "title": "Old title", "source_url": "https://example.org/a",
                 "reference_status": "review-required", "matched_signals": ["identity-phrase"]}
            ],
        }
        newer = {
            "generated_at": "2026-12-21T10:00:00Z",
            "candidates": [
                {"candidate_id": "candidate-a", "candidate_fingerprint": "fp-a",
                 "title": "Updated title", "source_url": "https://example.org/a",
                 "reference_status": "already-registered", "matched_signals": ["known-doi"]}
            ],
        }
        merged = merge_intake_reports([newer, older])
        candidate = merged["candidates"][0]
        self.assertEqual(candidate["title"], "Updated title")
        self.assertEqual(candidate["reference_status"], "already-registered")
        self.assertEqual(candidate["historical_report_count"], 2)
        self.assertEqual(candidate["matched_signals"], ["identity-phrase", "known-doi"])



    def test_completed_reception_review_suppresses_historical_discovery_candidate(self):
        reception = {
            "entries": [{
                "id": "mcp-listing-reviewed",
                "title": "DIO/ODI MCP directory listing",
                "url": "https://example.org/mcp/dio-odi",
                "review_status": "reviewed",
                "category": "mcp-directory-discovery",
            }]
        }
        discovery = {"candidates": [{
            "candidate_id": "discovery:mcp-listing-reviewed",
            "source_url": "https://example.org/mcp/dio-odi",
            "title": "Old discovery title",
            "reference_status": "review-required",
            "discovery_class": "external-registry-or-application",
            "match_class": "targeted-mcp-directory-result",
            "matched_signals": ["mcp-directory-query"],
        }]}
        report = build_report(discovery=discovery, reception=reception)
        row = report["observations"][0]
        self.assertEqual(row["triage_disposition"], "existing-reception-record-already-reviewed")
        self.assertFalse(row["requires_human_review"])
        self.assertEqual(row["external_reception_record_id"], "mcp-listing-reviewed")

    def test_partial_ai_support_record_is_not_promoted_to_human_review(self):
        reception = {
            "entries": [{
                "id": "summary-reviewed-partial",
                "title": "Paper AI summary",
                "url": "https://example.org/paper-summary",
                "review_status": "partially-reviewed",
                "category": "ai-summary",
            }]
        }
        discovery = {"candidates": [{
            "candidate_id": "discovery:summary",
            "source_url": "https://example.org/paper-summary",
            "title": "Paper summary",
            "reference_status": "review-required",
            "discovery_class": "unattributed-or-ambiguous",
            "match_class": "identity-linked-identity",
            "matched_signals": ["distinctive-identity-phrase"],
        }]}
        report = build_report(discovery=discovery, reception=reception)
        row = report["observations"][0]
        self.assertEqual(row["triage_disposition"], "partial-supporting-representation-no-event")
        self.assertFalse(row["requires_human_review"])



    def test_external_reception_inventory_diff_uses_current_review_status_instead_of_new_scf_item(self):
        row = triage_registry_change({
            "candidate_key": "metadata/external-reception.json::mcp-listing",
            "source_path": "metadata/external-reception.json",
            "source_record_id": "mcp-listing",
            "change_kind": "modified",
            "title": "MCP directory listing",
            "before": {"review_status": "link-only"},
            "after": {"review_status": "reviewed"},
        })
        self.assertEqual(row["triage_disposition"], "author-maintained-reception-inventory-edit")
        self.assertFalse(row["requires_human_review"])

    def test_authoritative_work_and_distribution_diffs_remain_reviewable(self):
        for path in ("metadata/works.json", "metadata/distributions.json", "discovery/catalog-source.json"):
            with self.subTest(path=path):
                row = triage_registry_change({
                    "candidate_key": path + "::some-record",
                    "source_path": path,
                    "source_record_id": "some-record",
                    "change_kind": "modified",
                    "before": {"version": "0.1.0"},
                    "after": {"version": "0.1.1"},
                })
                self.assertEqual(row["triage_disposition"], "human-review-source-registry-record-delta")
                self.assertTrue(row["requires_human_review"])

    def test_added_authoritative_work_record_exposes_added_fields(self):
        row = triage_registry_change({
            "candidate_key": "metadata/works.json::new-work",
            "source_path": "metadata/works.json",
            "source_record_id": "new-work",
            "change_kind": "added",
            "before": None,
            "after": {"id": "new-work", "title": "New DIO/ODI work", "doi": "10.0000/example"},
        })
        self.assertEqual(row["priority"], "high")
        self.assertEqual(row["changed_fields"], ["doi", "id", "title"])
        self.assertTrue(row["requires_human_review"])

    def test_unknown_registry_change_origin_remains_for_human_review(self):
        row = triage_registry_change({
            "candidate_key": "unknown/path.json::record",
            "source_path": "unknown/path.json",
            "source_record_id": "record",
            "change_kind": "modified",
        })
        self.assertEqual(row["triage_disposition"], "human-review-unknown-source-registry-delta")
        self.assertTrue(row["requires_human_review"])



    def test_historical_review_diffs_merge_by_stable_record_key(self):
        older = {
            "generated_at": "2026-12-20T10:00:00Z",
            "candidates": [{
                "candidate_key": "metadata/works.json::reference-model",
                "source_path": "metadata/works.json",
                "source_record_id": "reference-model",
                "change_kind": "modified",
                "change_fingerprint": "fingerprint-old",
                "before": {"version": "0.9.0", "status": "draft"},
                "after": {"version": "0.9.1", "status": "draft"},
            }],
        }
        newer = {
            "generated_at": "2026-12-21T10:00:00Z",
            "candidates": [{
                "candidate_key": "metadata/works.json::reference-model",
                "source_path": "metadata/works.json",
                "source_record_id": "reference-model",
                "change_kind": "modified",
                "change_fingerprint": "fingerprint-new",
                "before": {"version": "0.9.1", "status": "draft"},
                "after": {"version": "0.9.2", "status": "released"},
            }],
        }
        merged = merge_intake_reports([older, newer])
        self.assertEqual(len(merged["candidates"]), 1)
        candidate = merged["candidates"][0]
        self.assertEqual(candidate["before"], {"version": "0.9.0", "status": "draft"})
        self.assertEqual(candidate["after"], {"version": "0.9.2", "status": "released"})
        self.assertEqual(candidate["change_kind"], "modified")
        self.assertEqual(candidate["history_change_fingerprints"], ["fingerprint-new", "fingerprint-old"])

if __name__ == "__main__":
    unittest.main()
