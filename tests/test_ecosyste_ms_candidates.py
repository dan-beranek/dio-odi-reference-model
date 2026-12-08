import unittest

from scripts import prepare_ecosyste_ms_candidates as collector


class EcosysteMsDiscoveryTests(unittest.TestCase):
    def test_exact_repository_is_a_strong_identity_match(self):
        repos = {"https://github.com/dan-beranek/dio-odi-reference-model"}
        self.assertTrue(collector.strong_match(
            "Reference Model",
            "https://github.com/dan-beranek/dio-odi-reference-model/",
            repositories=repos,
        ))

    def test_distinctive_terms_match_but_acronym_alone_does_not(self):
        self.assertTrue(collector.strong_match("DIO/ODI Reference Model"))
        self.assertTrue(collector.strong_match("Digital Identity Optimization"))
        self.assertFalse(collector.strong_match("DIO"))
        self.assertFalse(collector.strong_match("ODI"))

    def test_repository_url_normalisation(self):
        self.assertEqual(
            collector.norm_url("https://GITHUB.com/dan-beranek/dio-odi-reference-model/"),
            "https://github.com/dan-beranek/dio-odi-reference-model",
        )

    def test_papers_urls_are_restricted_to_canonical_host(self):
        self.assertEqual(
            collector.safe_papers_url("https://papers.ecosyste.ms/api/v1/papers/10.1/xyz"),
            "https://papers.ecosyste.ms/api/v1/papers/10.1/xyz",
        )
        self.assertIsNone(collector.safe_papers_url("https://example.com/papers/10.1/xyz"))
        self.assertIsNone(collector.safe_papers_url("http://papers.ecosyste.ms/api/v1/papers/10.1/xyz"))

    def test_doi_extraction_handles_nested_work_metadata(self):
        value = {"works": [{"id": "reference-model",
                            "current_release": {"doi": "10.5281/zenodo.24085589"},
                            "releases": [{"doi": "10.5281/zenodo.24056601"}]}]}
        self.assertEqual(
            collector.extract_dois(value),
            ["10.5281/zenodo.24085589", "10.5281/zenodo.24056601"],
        )

    def test_project_result_filter_requires_identity_evidence(self):
        target = {"https://github.com/dan-beranek/dio-odi-reference-model"}
        candidate = {"project_id": 10, "name": "unrelated",
                     "repository_url": "https://github.com/example/unrelated",
                     "description": "A general data processing toolkit"}
        self.assertIsNone(collector.project_summary(candidate, "test", target))

    def test_project_result_accepts_exact_repository(self):
        target = {"https://github.com/dan-beranek/dio-odi-reference-model"}
        candidate = {"project_id": 1667772, "name": "Reference Model",
                     "repository_url": "https://github.com/dan-beranek/dio-odi-reference-model"}
        self.assertEqual(collector.project_summary(candidate, "test", target)["project_id"], 1667772)

    def test_science_project_merge_fills_missing_metadata(self):
        current = {"project_id": 1667772, "name": None, "science_score": None,
                   "repository_url": "https://github.com/dan-beranek/dio-odi-reference-model",
                   "discovery_sources": ["configured_project_id"]}
        richer = {"project_id": 1667772, "name": "DIO/ODI Reference Model",
                  "science_score": 51, "source": "software_lookup_repository"}
        for key, value in richer.items():
            if key in {"project_id", "source", "discovery_sources"} or value in (None, "", [], {}):
                continue
            if current.get(key) in (None, "", [], {}):
                current[key] = value
        self.assertEqual(current["name"], "DIO/ODI Reference Model")
        self.assertEqual(current["science_score"], 51)
        self.assertEqual(current["repository_url"], "https://github.com/dan-beranek/dio-odi-reference-model")

    def test_repository_targets_extracts_software_repositories(self):
        works = {"works": [
            {"id": "reference-model", "repository": "https://github.com/dan-beranek/dio-odi-reference-model"},
            {"id": "mcp-server", "repository": "https://github.com/dan-beranek/dio-odi-mcp"},
        ]}
        result = collector.repository_targets(works)
        self.assertEqual(result["https://github.com/dan-beranek/dio-odi-reference-model"], "reference-model")
        self.assertEqual(result["https://github.com/dan-beranek/dio-odi-mcp"], "mcp-server")


    def test_seed_scan_page_budget_is_explicit_and_checkpointed(self):
        import json
        import tempfile
        from pathlib import Path

        repository = "https://github.com/dan-beranek/dio-odi-reference-model"

        class FakeClient:
            def __init__(self):
                self.requests = 0
                self.not_found = 0

            def get(self, path="", params=None):
                self.requests += 1
                if path == "projects/search_seeds":
                    page = params["page"]
                    return [{"project_id": page * 100 + i, "seeds": []} for i in range(100)]
                return []

        with tempfile.TemporaryDirectory() as tmp:
            checkpoint_path = Path(tmp) / "seed-scan-checkpoint.json"
            report = collector.collect_science(
                FakeClient(),
                {"services": {"science": {"project_ids": []}}},
                {"works": []},
                {repository: "reference-model"},
                True,
                max_seed_pages=2,
                checkpoint_every=1,
                checkpoint_path=checkpoint_path,
            )

            scan = report["seed_scan"]
            self.assertEqual(report["status"], "partial")
            self.assertEqual(scan["pages_completed_total"], 2)
            self.assertEqual(scan["records_seen_total"], 200)
            self.assertEqual(scan["stop_reason"], "page_budget_reached")
            self.assertFalse(scan["catalog_exhausted"])
            self.assertTrue(scan["limit_reached"])
            self.assertEqual(scan["next_page"], 3)
            self.assertTrue(checkpoint_path.exists())

            saved = json.loads(checkpoint_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["seed_scan"]["next_page"], 3)
            self.assertFalse(saved["policy"]["raw_catalogue_rows_retained"])

    def test_seed_scan_resumes_from_checkpoint_and_detects_short_final_page(self):
        import tempfile
        from pathlib import Path

        repository = "https://github.com/dan-beranek/dio-odi-reference-model"

        class FakeClient:
            def __init__(self, rows):
                self.rows = rows
                self.requests = 0
                self.not_found = 0

            def get(self, path="", params=None):
                self.requests += 1
                if path == "projects/search_seeds":
                    return self.rows.get(params["page"], [])
                return []

        with tempfile.TemporaryDirectory() as tmp:
            first_checkpoint = Path(tmp) / "first-checkpoint.json"
            matching_row = {
                "project_id": 1667772,
                "repository_url": repository,
                "seeds": [{"value": repository, "normalized_value": repository}],
            }
            first_rows = [matching_row] + [
                {"project_id": 2000 + i, "seeds": []} for i in range(99)
            ]
            first = collector.collect_science(
                FakeClient({1: first_rows}),
                {"services": {"science": {"project_ids": []}}},
                {"works": []},
                {repository: "reference-model"},
                True,
                max_seed_pages=1,
                checkpoint_every=1,
                checkpoint_path=first_checkpoint,
            )
            self.assertEqual(first["seed_scan"]["stop_reason"], "page_budget_reached")
            self.assertEqual(first["seed_scan"]["next_page"], 2)

            resume_state = collector.read_json(first_checkpoint)
            second = collector.collect_science(
                FakeClient({2: [{"project_id": 3000 + i, "seeds": []} for i in range(12)]}),
                {"services": {"science": {"project_ids": []}}},
                {"works": []},
                {repository: "reference-model"},
                True,
                max_seed_pages=3,
                checkpoint_every=1,
                checkpoint_path=Path(tmp) / "resumed-checkpoint.json",
                resume_state=resume_state,
            )

            self.assertEqual(second["status"], "complete")
            self.assertTrue(second["seed_scan"]["resumed"])
            self.assertEqual(second["seed_scan"]["pages_completed_total"], 2)
            self.assertEqual(second["seed_scan"]["records_seen_total"], 112)
            self.assertEqual(second["seed_scan"]["stop_reason"], "short_page")
            self.assertTrue(second["seed_scan"]["catalog_exhausted"])
            self.assertIsNone(second["seed_scan"]["next_page"])
            self.assertEqual(second["seed_projects_with_identity_matches"], 1)
            self.assertEqual(
                second["identity_matched_projects"][0]["project_id"], 1667772
            )


if __name__ == "__main__":
    unittest.main()
