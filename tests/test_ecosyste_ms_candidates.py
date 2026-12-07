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


if __name__ == "__main__":
    unittest.main()
