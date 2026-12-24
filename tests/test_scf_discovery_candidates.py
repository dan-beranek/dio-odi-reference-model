import unittest
from datetime import date
from unittest.mock import patch

from scripts import prepare_scf_discovery_candidates as discovery


class DiscoveryIntakeTests(unittest.TestCase):
    def test_brave_search_budget_pause_ends_on_2027_01_01_prague_date(self):
        self.assertTrue(discovery.brave_search_is_paused(date(2026, 12, 31)))
        self.assertFalse(discovery.brave_search_is_paused(date(2027, 1, 1)))

    def setUp(self):
        self.profile = {
            "profile_version": "0.1.0",
            "identity_phrases": [
                "Digital Identity Optimization",
                "Ontology of Digital Identity",
                "DIO/ODI",
            ],
            "concept_anchors": [
                "Semantic Connectome",
            ],
            "work_title_query_limit": 2,
            "max_results_per_query": 5,
        }
        self.works = {
            "author": {
                "name": "Daniel Beránek",
                "orcid": "0009-0004-0050-0264",
                "email": "public@example.invalid",
            },
            "works": [
                {
                    "id": "paper-a",
                    "title": "Digital Identity Optimization: A Test Framework",
                    "type": "publication-preprint",
                    "version_doi": "10.5281/zenodo.1234567",
                    "note": "Related background: 10.9999/external-reference.",
                },
                {
                    "id": "paper-b",
                    "title": "A Separate Identity Paper",
                    "type": "publication-preprint",
                },
            ],
        }
        self.keywords = {
            "chunks": {
                "C0": {
                    "terms": [
                        "Digital Identity Optimization",
                        "Ontology of Digital Identity",
                        "DIO",
                        "ODI",
                    ]
                },
                "C4": {"terms": ["Semantic Connectome"]},
                "C5": {"terms": ["Reconstruction Failure Modes"]},
            }
        }
        self.context = {
            "title_to_work": {
                discovery.normalise_text(self.works["works"][0]["title"]): "paper-a"
            },
            "doi_to_work": {"10.5281/zenodo.1234567": "paper-a"},
            "known_urls": set(),
            "known_ids": {"10.5281/zenodo.1234567"},
            "arxiv_to_work": {"2610.37407": "paper-a"},
            "evidence_index": {},
            "orcid_values": ["0009-0004-0050-0264"],
            "author_names": ["Daniel Beránek"],
            "author_name": "Daniel Beránek",
            "author_orcid": "0009-0004-0050-0264",
            "author_handles": {"daniel-beranek", "danielberanek", "dan-beranek"},
            "own_domains": {"danielberanek.cz"},
            "owned_url_prefixes": {"https://github.com/dan-beranek"},
            "work_id_to_title": {"paper-a": "Digital Identity Optimization: A Test Framework"},
        }

    def test_build_report_skips_bing_requests_when_target_rotation_is_not_due(self):
        target = "https://vocab.danielberanek.cz/"
        works = {
            "author": self.works["author"],
            "hub": target,
            "works": [],
        }
        with patch.object(
            discovery.bing_webmaster_backlinks,
            "collect_inbound_links",
        ) as collect:
            report = discovery.build_report(
                self.profile,
                works,
                self.keywords,
                {},
                {},
                {},
                {"events": []},
                bing_webmaster_api_key="test-key",
                bing_webmaster_targets=[],
            )
        collect.assert_not_called()
        bing_check = next(
            item for item in report["provider_checks"]
            if item["provider"] == "Bing Webmaster API"
        )
        self.assertTrue(bing_check["enabled"])
        self.assertTrue(bing_check["skipped"])
        self.assertTrue(bing_check["complete"])

    def test_build_report_separates_bing_reported_links_from_html_confirmed_links(self):
        target = "https://vocab.danielberanek.cz/"
        source = "https://catalog.example.org/records/dio-odi"
        works = {
            "author": self.works["author"],
            "hub": target,
            "works": [],
        }
        bing_links = [{
            "provider": "Bing Webmaster API",
            "site_url": "https://vocab.danielberanek.cz/",
            "source_url": source,
            "target_url": target,
            "anchor_text": "DIO/ODI vocabulary",
            "evidence_type": "bing-reported-inbound-link",
            "html_href_verified": False,
            "reported_at": "2026-12-15T20:00:00Z",
        }]
        bing_check = {
            "provider": "Bing Webmaster API",
            "enabled": True,
            "queries_attempted": 1,
            "requests_succeeded": 2,
            "source_links_reported": 1,
            "raw_results": 1,
            "errors": [],
            "complete": True,
        }
        source_page = {
            "links": [{
                "url": target,
                "anchor_text": "DIO/ODI vocabulary",
            }]
        }
        with (
            patch.object(
                discovery.bing_webmaster_backlinks,
                "collect_inbound_links",
                return_value=(bing_links, bing_check),
            ),
            patch.object(
                discovery,
                "fetch_primary_page",
                return_value=source_page,
            ),
            patch.object(
                discovery,
                "validate_public_http_url",
                return_value=["93.184.216.34"],
            ),
        ):
            report = discovery.build_report(
                self.profile,
                works,
                self.keywords,
                {},
                {},
                {},
                {"events": []},
                bing_webmaster_api_key="test-key",
            )
        self.assertEqual(len(report["bing_reported_links"]), 1)
        self.assertTrue(report["bing_reported_links"][0]["html_href_verified"])
        self.assertEqual(
            report["bing_reported_links"][0]["html_href_status"],
            "exact-href-confirmed",
        )
        self.assertEqual(report["stats"]["bing_inbound_links_reported"], 1)
        self.assertEqual(report["stats"]["bing_inbound_links_html_confirmed"], 1)
        self.assertEqual(len(report["verified_external_links"]), 1)
        self.assertEqual(
            report["verified_external_links"][0]["provider"],
            "Bing Webmaster API + source HTML",
        )

    def test_external_hyperlink_verification_requires_exact_canonical_target(self):
        works = {
            "hub": "https://vocab.example.org/",
            "works": [
                {
                    "id": "paper-a",
                    "title": "Paper A",
                    "canonical_url": "https://method.example.org/paper-a",
                    "version_doi": "10.5281/zenodo.24085589",
                    "arxiv": {"id": "2610.37407"},
                }
            ],
        }
        targets = discovery.canonical_link_targets(works, {}, {})
        page = {
            "links": [
                {"url": "https://doi.org/10.5281/zenodo.24085589", "anchor_text": "Reference Model"},
                {"url": "https://doi.org/10.5281/zenodo.24085589.evil", "anchor_text": "lookalike"},
                {"url": "https://method.example.org/paper-a", "anchor_text": "Paper A"},
            ]
        }
        matches = discovery.verify_page_links(
            page,
            "https://catalog.example.org/dio-odi",
            targets,
            provider="Tavily Search",
            verified_at="2026-12-15T12:00:00Z",
        )
        self.assertEqual(len(matches), 2)
        self.assertEqual(
            {item["target_url"] for item in matches},
            {
                "https://doi.org/10.5281/zenodo.24085589",
                "https://method.example.org/paper-a",
            },
        )
        self.assertTrue(all(item["verification"] == "html-href-exact-match" for item in matches))

    def test_first_party_source_is_not_counted_as_external_backlink(self):
        page = {"links": [{"url": "https://vocab.example.org/", "anchor_text": "Vocabulary"}]}
        matches = discovery.verify_page_links(
            page,
            "https://danielberanek.cz/manifest-dio/",
            {"https://vocab.example.org/"},
            provider="Tavily Search",
            verified_at="2026-12-15T12:00:00Z",
        )
        self.assertEqual(matches, [])

    def test_primary_page_parser_extracts_resolved_anchor_links(self):
        html = """
        <html><head><title>Directory</title></head>
        <body><p><a href="/registry/dio-odi">DIO/ODI <strong>vocabulary</strong></a></p>
        <a href="https://doi.org/10.5281/zenodo.24085589">Reference Model</a></body></html>
        """
        page = discovery.parse_primary_page_html(
            html, "https://catalog.example.org/listing"
        )
        self.assertEqual(
            page["links"],
            [
                {
                    "url": "https://catalog.example.org/registry/dio-odi",
                    "anchor_text": "DIO/ODI vocabulary",
                },
                {
                    "url": "https://doi.org/10.5281/zenodo.24085589",
                    "anchor_text": "Reference Model",
                },
            ],
        )

    def test_research_genealogy_artifacts_are_resolved_as_author_corpus(self):
        source_url = (
            "https://de.slideshare.net/slideshow/semioticka-a-diskurzivni-dekonstrukce-"
            "digitalni-identity-v-profesni-etnografii-daniela-beranka/287729434"
        )
        works = {
            **self.works,
            "author": {
                **self.works["author"],
                "person_uri": "https://danielberanek.cz/#person",
            },
        }
        research_genealogy = {
            "source_collections": [
                {
                    "id": "slideshare-danielberanek",
                    "attribution": {
                        "status": "author-confirmed",
                        "person_uri": "https://danielberanek.cz/#person",
                    },
                }
            ],
            "artefacts": [
                {
                    "url": source_url,
                    "source_collection_id": "slideshare-danielberanek",
                    "uploader_attribution": "Daniel Beránek",
                }
            ],
        }
        context = discovery.build_known_context(
            works, {}, {}, {}, {"events": []},
            research_genealogy=research_genealogy,
        )
        classification = discovery.classify_candidate(
            {"source_url": source_url}, context
        )
        self.assertEqual(classification["category"], "author-corpus")
        self.assertEqual(
            classification["subcategory"], "author-curated-research-artefact"
        )
        self.assertEqual(classification["confidence"], "high")
        self.assertIn(source_url, context["known_urls"])

    def test_known_context_maps_only_structured_distribution_identifiers(self):
        works = {
            "works": [
                {
                    "id": "paper-a",
                    "title": "Paper A",
                    "version_doi": "10.5281/zenodo.1111111",
                    "note": "Cites 10.9999/external-reference.",
                }
            ],
            "hub": "https://danielberanek.cz/manifest-dio/",
        }
        distributions = {
            "works": [
                {
                    "work": "paper-a",
                    "representations": [
                        {
                            "identifier_type": "doi",
                            "identifier": "10.5281/zenodo.7654321",
                            "evidence": "Relation page cites 10.9998/other-source.",
                        },
                        {
                            "identifier_type": "url",
                            "identifier": "https://example.org/paper-a-mirror",
                        },
                    ]
                }
            ]
        }
        reception = {
            "target_works": [
                {
                    "id": "paper-a",
                    "url": "https://doi.org/10.5281/zenodo.1111111",
                }
            ],
            "entries": [
                {
                    "id": "external-commentary",
                    "url": "https://example.org/commentary",
                    "cited_sources": [
                        {
                            "title": "Paper A",
                            "url": "https://doi.org/10.5281/zenodo.1111111",
                        },
                        {
                            "title": "Unrelated source",
                            "url": "https://doi.org/10.9997/cited-only",
                        },
                    ],
                }
            ],
        }
        mappings = {
            "mappings": [
                {
                    "title": "Mapping A",
                    "archived_release_doi": "10.5281/zenodo.2222222",
                    "external_source_doi": "10.1016/j.external.2026.123456",
                    "note": "Mentions 10.9996/narrative-only.",
                }
            ]
        }
        context = discovery.build_known_context(
            works, distributions, reception, mappings, {"events": []}
        )
        self.assertEqual(
            context["doi_to_work"]["10.5281/zenodo.7654321"], "paper-a"
        )
        self.assertIn("10.5281/zenodo.7654321", context["known_ids"])
        self.assertIn("10.5281/zenodo.1111111", context["known_ids"])
        self.assertIn("10.5281/zenodo.2222222", context["known_ids"])
        self.assertNotIn("10.9999/external-reference", context["known_ids"])
        self.assertNotIn("10.9998/other-source", context["known_ids"])
        self.assertNotIn("10.9996/narrative-only", context["known_ids"])
        self.assertNotIn("10.1016/j.external.2026.123456", context["known_ids"])
        self.assertIn(
            "https://example.org/commentary", context["known_urls"]
        )
        self.assertIn(
            "https://example.org/paper-a-mirror", context["known_urls"]
        )
        self.assertNotIn(
            "https://doi.org/10.9997/cited-only", context["known_urls"]
        )

    def test_discovery_url_alias_matches_curated_external_registry_record(self):
        reception = {
            "entries": [
                {
                    "id": "bioregistry-dio-odi-prefix",
                    "url": "https://bioregistry.io/registry/dio-odi",
                    "discovery_url_aliases": [
                        {
                            "url": "https://bioregistry.io/dio-odi",
                            "basis": "Observed indexed URL variant; no redirect is asserted.",
                        }
                    ],
                }
            ]
        }
        context = discovery.build_known_context(
            self.works, {}, reception, {}, {"events": []}
        )
        self.assertIn(
            "https://bioregistry.io/registry/dio-odi", context["known_urls"]
        )
        self.assertIn("https://bioregistry.io/dio-odi", context["known_urls"])

        result = discovery.resolve_result(
            {
                "title": "Bioregistry - Digital Identity Optimization and Ontology of Digital Identity Reference Vocabulary",
                "url": "https://bioregistry.io/dio-odi",
                "description": "The Digital Identity Optimization (DIO) and Ontology of Digital Identity (ODI) Reference Vocabulary is a domain-independent SKOS concept scheme.",
            },
            provider="Tavily Search",
            query={"id": "external-registry", "query": '"DIO/ODI" registry vocabulary terminology', "group": "external-relationship"},
            context=context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertIsNotNone(result)
        self.assertEqual(result["reference_status"], "already-registered")
        candidate = discovery.merge_observations([result])[0]
        classification = discovery.classify_candidate(candidate, context)
        self.assertEqual(classification["category"], "external-registry-or-application")
        self.assertEqual(classification["subcategory"], "registry-or-vocabulary-lead")

    def test_known_zenodo_record_url_is_already_registered(self):
        works = {
            "works": [
                {
                    "id": "reference-model",
                    "title": "DIO/ODI Reference Model",
                    "version_doi": "10.5281/zenodo.24085589",
                    "versions": [
                        {"version": "0.8.0", "doi": "10.5281/zenodo.24056601"},
                    ],
                }
            ]
        }
        context = discovery.build_known_context(
            works, {}, {}, {}, {"events": []}
        )
        self.assertIn(
            "https://zenodo.org/records/24085589", context["known_urls"]
        )
        self.assertIn(
            "https://zenodo.org/records/24056601", context["known_urls"]
        )
        result = discovery.resolve_result(
            {
                "title": "DIO/ODI Reference Model",
                "url": "https://zenodo.org/records/24085589",
                "content": "Digital Identity Optimization and Ontology of Digital Identity.",
            },
            provider="Tavily Search",
            query={
                "id": "identity-3",
                "query": '"DIO/ODI"',
                "group": "identity",
            },
            context={
                **context,
                "orcid_values": [],
                "author_names": [],
            },
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertEqual(result["reference_status"], "already-registered")

    def test_platform_landing_urls_infer_their_own_persistent_identifiers(self):
        cases = [
            ("https://zenodo.org/records/24085589", "10.5281/zenodo.24085589", None),
            ("https://figshare.com/articles/preprint/a_paper/34751127", "10.6084/m9.figshare.34751127", None),
            ("https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7659038", "10.2139/ssrn.7659038", None),
            ("https://papers.ssrn.com/sol3/Delivery.cfm/7582778.pdf?abstractid=7582778&mirid=1", "10.2139/ssrn.7582778", None),
            ("https://arxiv.org/html/2610.37407v2", "10.48550/arxiv.2610.37407", "2610.37407"),
            ("https://arxiv.org/audio/2610.37407", "10.48550/arxiv.2610.37407", "2610.37407"),
        ]
        for url, expected_doi, expected_arxiv in cases:
            with self.subTest(url=url):
                dois, arxiv_ids = discovery.identifiers_from_url(url)
                self.assertEqual(dois, [expected_doi])
                self.assertEqual(arxiv_ids, [expected_arxiv] if expected_arxiv else [])

    def test_arxiv_extraction_requires_an_explicit_arxiv_reference(self):
        self.assertEqual(
            discovery.extract_arxiv_ids(
                "arXiv:2610.37407v2 and https://arxiv.org/abs/2609.12345"
            ),
            ["2609.12345", "2610.37407"],
        )
        self.assertEqual(
            discovery.extract_arxiv_ids("10.48550/arXiv.2610.37407"),
            ["2610.37407"],
        )
        self.assertEqual(
            discovery.extract_arxiv_ids(
                "10.1287/orsc.1050.0133; "
                "10.1145/3589335.3651245; "
                "10.1109/tkde.2022.3200644; "
                "10.13140/rg.2.2.36724.72320"
            ),
            [],
        )

    def test_doi_extraction_removes_common_asset_file_suffixes(self):
        self.assertEqual(
            discovery.extract_dois(
                "https://zenodo.org/records/24085589/files/10.5281/zenodo.24085589.svg"
            ),
            ["10.5281/zenodo.24085589"],
        )

    def test_result_doi_field_resolves_primary_arxiv_identifier(self):
        result = discovery.resolve_result(
            {
                "title": "A paper profile",
                "url": "https://example.org/paper-profile",
                "doi": "10.48550/arXiv.2610.37407",
            },
            provider="OpenAlex",
            query={"id": "q", "query": '"arXiv:2610.37407"', "group": "work-identifier"},
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertEqual(result["primary_arxiv_ids"], ["2610.37407"])
        self.assertIn("known-arxiv-identifier", result["matched_signals"])

    def test_arxiv_doi_landing_url_resolves_its_arxiv_identifier(self):
        dois, arxiv_ids = discovery.identifiers_from_url(
            "https://doi.org/10.48550/arXiv.2610.37407"
        )
        self.assertEqual(dois, ["10.48550/arxiv.2610.37407"])
        self.assertEqual(arxiv_ids, ["2610.37407"])

    def test_ssrn_doi_and_abstract_page_deduplicate(self):
        shared = {
            "title": "Digital Identity Optimization: A Test Framework",
            "content": "Digital Identity Optimization and DIO/ODI.",
        }
        from_landing = discovery.resolve_result(
            dict(shared, url="https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7654321"),
            provider="Tavily Search",
            query={"id": "identity-1", "query": '"Digital Identity Optimization"', "group": "identity"},
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        from_doi = discovery.resolve_result(
            dict(shared, url="https://doi.org/10.2139/ssrn.7654321", doi="10.2139/ssrn.7654321"),
            provider="Crossref",
            query={"id": "identity-1", "query": '"Digital Identity Optimization"', "group": "identity"},
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertEqual(discovery.candidate_key(from_landing), discovery.candidate_key(from_doi))
        self.assertEqual(discovery.candidate_key(from_landing), "doi:10.2139/ssrn.7654321")

    def test_near_identical_title_links_to_canonical_work(self):
        context = dict(self.context)
        context["title_to_work"] = {
            "from entity resolution anomalies to reconstruction failure modes a taxonomic note following minimum viable dio": "taxonomic-note"
        }
        result = discovery.resolve_result(
            {
                "title": "From Entity Resolution Anomalies to Reconstruction Failure Modes: A Taxonomic Note Following Minimum Viable Digital Identity Optimization (DIO)",
                "url": "https://doi.org/10.2139/ssrn.7590979",
                "doi": "10.2139/ssrn.7590979",
                "description": "Authors: Daniel Beránek",
            },
            provider="OpenAlex",
            query={"id": "identity-3", "query": '"DIO/ODI"', "group": "identity"},
            context=context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertIn("taxonomic-note", result["related_work_ids"])
        self.assertIn("similar-known-work-title", result["matched_signals"])
        self.assertEqual(result["authorship_status"], "author-listed")

    def test_structured_author_list_classifies_own_research_output(self):
        result = discovery.resolve_result(
            {
                "title": "Digital Identity Optimization: A Test Framework",
                "url": "https://doi.org/10.9999/new-output",
                "doi": "10.9999/new-output",
                "description": "Authors: Daniel Beránek",
            },
            provider="OpenAlex",
            query={"id": "work-title-1", "query": '"Digital Identity Optimization"', "group": "known-work-title"},
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        candidate = discovery.merge_observations([result])[0]
        classification = discovery.classify_candidate(candidate, self.context)
        self.assertEqual(candidate["authorship_status"], "author-listed")
        self.assertEqual(classification["category"], "author-corpus")
        self.assertEqual(classification["confidence"], "high")

    def test_other_authors_and_known_work_reference_classifies_as_external_reception(self):
        result = discovery.resolve_result(
            {
                "title": "Independent analysis of DIO/ODI",
                "url": "https://example.org/independent-analysis",
                "content": "Authors: External Researcher; cites 10.5281/zenodo.1234567.",
            },
            provider="OpenAlex",
            query={"id": "identity-3", "query": '"DIO/ODI"', "group": "identity"},
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        candidate = discovery.merge_observations([result])[0]
        classification = discovery.classify_candidate(candidate, self.context)
        self.assertEqual(candidate["authorship_status"], "other-authors-listed")
        self.assertEqual(classification["category"], "independent-external-reception")
        self.assertEqual(classification["confidence"], "high")

    def test_unattributed_reference_is_not_counted_as_independent_reception(self):
        candidate = {
            "source_url": "https://instagram.com/p/example-post",
            "title": "Instagram",
            "snippet": "A post linking to a canonical DIO/ODI paper.",
            "authorship_status": "not-provided",
            "doi_values": [],
            "referenced_doi_values": ["10.5281/zenodo.1234567"],
            "primary_arxiv_ids": [],
            "referenced_arxiv_ids": [],
            "related_work_ids": ["paper-a"],
            "matched_signals": ["known-doi-reference"],
        }
        classification = discovery.classify_candidate(candidate, self.context)
        self.assertEqual(classification["category"], "unattributed-or-ambiguous")
        self.assertEqual(classification["subcategory"], "unattributed-citation-or-reference-lead")
        self.assertEqual(classification["confidence"], "low")

    def test_author_profiles_and_platform_handles_are_not_external_reception(self):
        context = dict(self.context)
        profile = discovery.detect_source_ownership(
            "https://bioregistry.io/contributor/0009-0004-0050-0264", context
        )
        github_pages = discovery.detect_source_ownership(
            "https://dan-beranek.github.io/dio-odi-autorsky-koncept/en", context
        )
        github = discovery.detect_source_ownership(
            "https://github.com/dan-beranek", context
        )
        huggingface = discovery.detect_source_ownership(
            "https://huggingface.co/datasets/danielberanek/manifest", context
        )
        self.assertEqual(profile["subclass"], "author-profile")
        self.assertEqual(github["subclass"], "author-profile-or-repository")
        self.assertEqual(github_pages["subclass"], "author-maintained-web-presence")
        self.assertEqual(huggingface["subclass"], "author-associated-distribution")
        researchgate = discovery.detect_source_ownership(
            "https://researchgate.net/profile/Daniel-Beranek", context
        )
        linkedin = discovery.detect_source_ownership(
            "https://linkedin.com/posts/seo-specialista-copywriter-daniel-beranek_digitalidentityoptimization-activity-7516523106669355008-tTtE",
            context,
        )
        self.assertEqual(researchgate["subclass"], "author-profile")
        self.assertEqual(linkedin["subclass"], "author-associated-social-content")

    def test_external_registry_record_is_classified_as_a_review_lead(self):
        candidate = {
            "source_url": "https://registry.example.org/entries/dio-odi",
            "title": "DIO/ODI registry entry",
            "snippet": "A controlled vocabulary record.",
            "authorship_status": "not-provided",
            "doi_values": [],
            "primary_arxiv_ids": [],
            "related_work_ids": [],
            "matched_signals": ["distinctive-identity-phrase"],
        }
        classification = discovery.classify_candidate(candidate, self.context)
        self.assertEqual(classification["category"], "external-registry-or-application")
        self.assertEqual(classification["subcategory"], "registry-record-lead")

    def test_work_clusters_keep_distinct_platform_identifiers(self):
        candidates = [
            {"candidate_id": "a", "related_work_ids": ["paper-a"], "doi_values": ["10.2139/ssrn.1"], "primary_arxiv_ids": []},
            {"candidate_id": "b", "related_work_ids": ["paper-a"], "doi_values": ["10.6084/m9.figshare.1"], "primary_arxiv_ids": []},
        ]
        groups = discovery.build_work_groups(candidates, self.context)
        self.assertEqual(groups[0]["candidate_count"], 2)
        self.assertEqual(
            groups[0]["identifiers"],
            ["10.2139/ssrn.1", "10.6084/m9.figshare.1"],
        )

    def test_work_notes_do_not_become_canonical_doi_identifiers(self):
        work = {
            "id": "paper-a",
            "title": "Paper A",
            "note": "Bibliographic reference: 10.9999/external-reference",
        }
        self.assertEqual(discovery.work_doi_identifiers(work), [])

    def test_normalise_url_removes_tracking_and_fragment(self):
        self.assertEqual(
            discovery.normalise_url(
                "HTTPS://WWW.Example.com/Article/?utm_source=x&v=2#section"
            ),
            "https://example.com/Article?v=2",
        )

    def test_normalise_url_preserves_ambiguous_ref_and_source_parameters(self):
        self.assertEqual(
            discovery.normalise_url(
                "https://example.org/article?ref=chapter-2&source=archive&utm_source=google"
            ),
            "https://example.org/article?ref=chapter-2&source=archive",
        )

    def test_normalise_url_rejects_malformed_port_without_crashing(self):
        self.assertEqual(
            discovery.normalise_url("https://example.org:not-a-port/article"),
            "",
        )

    def test_query_profile_has_no_platform_allowlist(self):
        queries = discovery.build_search_queries(self.profile, self.works)
        self.assertEqual(queries[0]["query"], '"Digital Identity Optimization"')
        self.assertTrue(any(item["id"] == "author-orcid" for item in queries))
        self.assertFalse(any(item["id"] == "author-identity" for item in queries))
        self.assertFalse(any("Daniel Beránek" in item["query"] for item in queries))
        self.assertFalse(any("Identity Collapse" in item["query"] or "Semantic Fragmentation" in item["query"] or "K6" in item["query"] for item in queries))
        self.assertTrue(any(item["id"] == "work-doi-1" for item in queries))
        self.assertFalse(any("10.9999/external-reference" in item["query"] for item in queries))
        self.assertEqual(
            [item["group"] for item in queries].count("known-work-title"), 2
        )
        self.profile["relationship_queries"] = [
            {"id": "external-registry", "query": '"DIO/ODI" registry vocabulary terminology'},
            {"id": "external-reception", "query": '"DIO/ODI" citation independent review'},
        ]
        expanded = discovery.build_search_queries(self.profile, self.works)
        self.assertTrue(any(item["id"] == "external-registry" and item["group"] == "external-relationship" for item in expanded))
        self.assertTrue(any(item["id"] == "external-reception" and item["group"] == "external-relationship" for item in expanded))


    def test_canonical_query_profile_uses_explicit_terms_and_exclusions(self):
        profile = discovery.read_json("discovery/query-profile.json")
        works = discovery.read_json("metadata/works.json")
        queries = [
            item["query"]
            for item in discovery.build_search_queries(profile, works)
        ]

        self.assertIn("Digital Identity Optimization (DIO)", queries)
        self.assertIn("Ontology of Digital Identity (ODI)", queries)
        self.assertIn("Beránek Digital Identity Optimization", queries)
        self.assertIn('"DIO/ODI"', queries)
        self.assertIn('"dio-odi"', queries)
        self.assertIn('"Semantic Connectome"', queries)
        self.assertNotIn('"Reconstruction Failure Modes"', queries)
        self.assertNotIn('"Ontology of Digital Identity"', queries)
        self.assertFalse(any("The Match Is Easy, the Merge Is Not" in q for q in queries))
        self.assertFalse(any("Identity Collapse" in q for q in queries))
        self.assertFalse(any("Semantic Fragmentation" in q for q in queries))
        self.assertFalse(any("K6" in q for q in queries))
        self.assertFalse(any('"Daniel Beránek"' in q for q in queries))

    def test_mcp_directory_queries_are_shared_by_both_general_web_providers(self):
        profile = discovery.read_json("discovery/query-profile.json")
        works = discovery.read_json("metadata/works.json")
        shared = discovery.build_search_queries(profile, works)
        brave_only = discovery.build_brave_only_queries(profile, shared)
        mcp_queries = [
            item for item in shared
            if item["group"] == "mcp-directory-discovery"
        ]

        self.assertGreaterEqual(len(mcp_queries), 5)
        self.assertTrue(any("io.github.dan-beranek/dio-odi-mcp" in item["query"] for item in mcp_queries))
        self.assertTrue(any("mcp.danielberanek.cz/mcp" in item["query"] for item in mcp_queries))
        self.assertEqual(brave_only, [])

    def test_canonical_url_and_identifier_query_limits_cover_full_inventory(self):
        profile = discovery.read_json("discovery/query-profile.json")
        works = discovery.read_json("metadata/works.json")
        queries = discovery.build_search_queries(profile, works)
        reference_queries = [
            item for item in queries
            if item["group"] == "reference-url-discovery"
        ]
        identifier_queries = [
            item for item in queries
            if item["group"] == "work-identifier"
        ]
        self.assertGreater(len(reference_queries), 20)
        self.assertGreater(len(identifier_queries), 25)
        self.assertGreaterEqual(profile["reference_url_query_limit"], len(reference_queries))
        self.assertGreaterEqual(profile["identifier_query_limit"], len(identifier_queries))

    def test_reference_url_queries_cover_canonical_repository_and_vocabulary_urls(self):
        profile = discovery.read_json("discovery/query-profile.json")
        works = discovery.read_json("metadata/works.json")
        queries = discovery.build_search_queries(profile, works)
        reference_queries = [
            item for item in queries
            if item["group"] == "reference-url-discovery"
        ]

        self.assertGreaterEqual(len(reference_queries), 3)
        joined = "\n".join(item["query"] for item in reference_queries)
        self.assertIn("github.com/dan-beranek/dio-odi-reference-model", joined)
        self.assertIn("vocab.danielberanek.cz/dio-odi", joined)
        self.assertIn("method.danielberanek.cz", joined)

    def test_mcp_directory_query_is_sent_to_both_web_providers(self):
        profile = dict(self.profile)
        profile["mcp_directory_queries"] = [
            {"id": "mcp-name", "query": '"DIO/ODI MCP"'}
        ]
        profile["brave_only_queries"] = []
        tavily_check = {
            "provider": "Tavily Search", "enabled": True,
            "queries_attempted": 1, "requests_succeeded": 1,
            "raw_results": 0, "errors": [], "complete": True,
        }
        brave_check = {
            "provider": "Brave Search (private discovery)", "enabled": True,
            "queries_attempted": 1, "requests_succeeded": 1,
            "primary_pages_fetched": 0, "primary_pages_not_retrieved": 0,
            "url_only_candidates": 0, "page_fetch_complete": True,
            "first_party_urls_excluded": 0, "errors": [], "complete": True,
        }
        with (
            patch.object(discovery, "search_tavily", return_value=([], tavily_check)) as tavily,
            patch.object(discovery, "search_brave_private", return_value=([], brave_check)) as brave,
            patch.object(discovery, "search_openalex") as openalex,
            patch.object(discovery, "search_crossref") as crossref,
        ):
            discovery.build_report(
                profile, self.works, self.keywords, {}, {}, {}, {"events": []},
                tavily_api_key="tavily-test-key",
                brave_api_key="brave-test-key",
            )

        self.assertIn('"DIO/ODI MCP"', [item["query"] for item in tavily.call_args.args[0]])
        self.assertIn('"DIO/ODI MCP"', [item["query"] for item in brave.call_args.args[0]])
        openalex.assert_not_called()
        crossref.assert_not_called()
    def test_brave_query_excludes_first_party_domain(self):
        self.assertEqual(
            discovery.brave_search_query('"DIO/ODI"'),
            '"DIO/ODI" NOT site:danielberanek.cz',
        )
        self.assertEqual(
            discovery.brave_search_query('example NOT site:danielberanek.cz'),
            'example NOT site:danielberanek.cz',
        )


    def test_tavily_usage_credits_are_aggregated_from_api_responses(self):
        queries = [
            {"id": "q1", "query": "DIO/ODI", "group": "identity"},
            {"id": "q2", "query": "Semantic Connectome", "group": "concept-anchor"},
            {"id": "q3", "query": "no usage sample", "group": "identity"},
        ]
        responses = [
            {"results": [{"url": "https://example.org/a"}], "usage": {"credits": 1}},
            {"results": [], "usage": {"credits": 2}},
            {"results": [], "usage": {}},
        ]
        with (
            patch.object(discovery, "fetch_json", side_effect=responses),
            patch.object(discovery.time, "sleep"),
        ):
            observations, check = discovery.search_tavily(
                queries, "test-key", max_results=5
            )
        self.assertEqual(len(observations), 1)
        self.assertEqual(check["requests_succeeded"], 3)
        self.assertEqual(check["usage_credits_reported"], 3)
        self.assertEqual(check["usage_responses"], 2)
        self.assertFalse(check["usage_reporting_complete"])

    def test_usage_telemetry_remains_separate_from_general_web_coverage(self):
        with patch.object(
            discovery.brave_admin_usage,
            "fetch_monthly_usage",
            return_value={
                "period_start": "2026-12-01",
                "period_end": "2026-12-15",
                "usage_totals": {
                    "requests": 15,
                    "queries": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                },
                "by_endpoint_and_plan": [],
            },
        ):
            report = discovery.build_report(
                self.profile,
                self.works,
                self.keywords,
                {},
                {},
                {},
                {"events": []},
                brave_admin_api_key="test-admin-key",
            )
        telemetry = report["usage_telemetry"]
        self.assertTrue(telemetry["brave_admin"]["enabled"])
        self.assertEqual(telemetry["brave_admin"]["usage_totals"]["requests"], 15)
        self.assertFalse(report["scan_complete"])

    def test_build_report_filters_first_party_urls_from_web_providers(self):
        first_party = {
            "title": "Own-site copy of the DIO/ODI work",
            "url": "https://vocab.danielberanek.cz/dio-odi/",
            "content": "Digital Identity Optimization and Ontology of Digital Identity.",
            "published_date": "2026-11-22",
        }
        external = {
            "title": "External DIO/ODI reference",
            "url": "https://example.org/dio-odi-reference",
            "content": "Digital Identity Optimization and Ontology of Digital Identity.",
            "published_date": "2026-11-22",
            "public_description": "Independent source page.",
        }
        query = {"id": "identity-1", "query": '"Digital Identity Optimization"', "group": "identity"}
        with patch.object(
            discovery, "search_tavily",
            return_value=([(first_party, query), (external, query)], {
                "provider": "Tavily Search", "enabled": True,
                "queries_attempted": 1, "requests_succeeded": 1,
                "raw_results": 2, "errors": [], "complete": True,
            }),
        ), patch.object(
            discovery, "search_brave_private", return_value=([], {
                "provider": "Brave Search (private discovery)", "enabled": False,
                "complete": None,
            })
        ):
            report = discovery.build_report(
                self.profile, self.works, self.keywords, {}, {}, {}, {"events": []},
                tavily_api_key="configured-test-key",
            )
        self.assertEqual(report["stats"]["unique_candidates"], 1)
        self.assertEqual(report["policy"]["first_party_observations_excluded"], 1)
        self.assertTrue(all(
            "danielberanek.cz" not in candidate["source_url"]
            for candidate in report["candidates"]
        ))
    def test_author_identifier_without_identity_or_work_signal_is_still_reviewable(self):
        result = discovery.resolve_result(
            {
                "title": "Daniel Beranek profile",
                "url": "https://example.org/profile",
                "content": "ORCID 0009-0004-0050-0264",
            },
            provider="Tavily Search",
            query={
                "id": "author-orcid",
                "query": '"0009-0004-0050-0264"',
                "group": "author-identifier",
            },
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertIsNotNone(result)
        self.assertEqual(result["match_class"], "weak-identity-signal")
        self.assertEqual(result["relevance_score"], 50)

    def test_ambiguous_core_phrase_without_identity_context_is_still_reviewable(self):
        result = discovery.resolve_result(
            {
                "title": "Technology Management for Digital Identity Optimization",
                "url": "https://example.org/college-professors",
                "content": "Digital identity optimisation for college professors.",
            },
            provider="OpenAlex",
            query={
                "id": "identity-1",
                "query": '"Digital Identity Optimization"',
                "group": "identity",
            },
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertIsNotNone(result)
        self.assertEqual(result["match_class"], "weak-identity-signal")
        self.assertIn("core-identity-phrase", result["matched_signals"])

    def test_core_phrase_with_author_identity_is_a_candidate(self):
        result = discovery.resolve_result(
            {
                "title": "Notes on Digital Identity Optimization",
                "url": "https://example.org/author-note",
                "content": "Daniel Beránek discusses Digital Identity Optimization.",
            },
            provider="Tavily Search",
            query={
                "id": "author-identity",
                "query": '"Daniel Beránek" "Digital Identity Optimization"',
                "group": "author-identity",
            },
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertIsNotNone(result)
        self.assertIn("author-linked-identity", result["matched_signals"])


    def test_concept_anchor_without_identity_context_is_rejected(self):
        result = discovery.resolve_result(
            {
                "title": "Semantic Connectome overview",
                "url": "https://example.org/semantic-connectome",
                "content": "A description of the Semantic Connectome.",
            },
            provider="Tavily Search",
            query={
                "id": "concept-1",
                "query": '"Semantic Connectome"',
                "group": "concept-anchor",
            },
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertIsNone(result)
    def test_concept_anchor_with_core_identity_is_a_candidate(self):
        result = discovery.resolve_result(
            {
                "title": "DIO/ODI and the Semantic Connectome",
                "url": "https://example.org/semantic-connectome-dio",
                "content": "Digital Identity Optimization and the Semantic Connectome.",
            },
            provider="Tavily Search",
            query={
                "id": "concept-1",
                "query": '"Semantic Connectome"',
                "group": "concept-anchor",
            },
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertIsNotNone(result)
        self.assertIn("identity-linked-concept", result["matched_signals"])

    def test_exact_work_doi_maps_to_registered_record(self):
        result = discovery.resolve_result(
            {
                "title": "Digital Identity Optimization: A Test Framework",
                "url": "https://doi.org/10.5281/zenodo.1234567",
                "doi": "10.5281/zenodo.1234567",
                "publication_date": "2026-11-20",
            },
            provider="OpenAlex",
            query={
                "id": "work-title-1",
                "query": '"Digital Identity Optimization: A Test Framework"',
                "group": "known-work-title",
            },
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertEqual(result["reference_status"], "already-registered")
        self.assertEqual(result["related_work_ids"], ["paper-a"])

    def test_cited_doi_links_candidate_without_becoming_its_identity(self):
        result = discovery.resolve_result(
            {
                "title": "An independent analysis of a related method",
                "url": "https://example.org/independent-analysis",
                "content": (
                    "This analysis discusses DIO/ODI and cites "
                    "10.5281/zenodo.1234567."
                ),
            },
            provider="Tavily Search",
            query={
                "id": "identity-1",
                "query": '"Digital Identity Optimization"',
                "group": "identity",
            },
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertIsNotNone(result)
        self.assertEqual(result["doi_values"], [])
        self.assertEqual(result["referenced_doi_values"], ["10.5281/zenodo.1234567"])
        self.assertEqual(result["related_work_ids"], ["paper-a"])
        self.assertIn("known-doi-reference", result["matched_signals"])
        self.assertEqual(result["reference_status"], "review-required")
        self.assertEqual(
            discovery.candidate_key(result),
            "url:https://example.org/independent-analysis",
        )

    def test_known_arxiv_reference_links_to_registered_work(self):
        result = discovery.resolve_result(
            {
                "title": "Independent commentary on an authorization design",
                "url": "https://example.org/commentary",
                "content": "See arXiv:2610.37407v2 for the related work.",
            },
            provider="Tavily Search",
            query={
                "id": "identity-1",
                "query": '"Digital Identity Optimization"',
                "group": "identity",
            },
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertIsNotNone(result)
        self.assertEqual(result["doi_values"], [])
        self.assertEqual(result["referenced_arxiv_ids"], ["2610.37407"])
        self.assertEqual(result["related_work_ids"], ["paper-a"])
        self.assertIn("known-arxiv-reference", result["matched_signals"])

    def test_exact_existing_evidence_maps_to_event_id(self):
        context = dict(self.context)
        context["evidence_index"] = {
            "https://doi.org/10.5281/zenodo.1234567": ["SCF-2026-001"]
        }
        result = discovery.resolve_result(
            {
                "title": "Digital Identity Optimization: A Test Framework",
                "url": "https://doi.org/10.5281/zenodo.1234567",
                "doi": "10.5281/zenodo.1234567",
            },
            provider="Crossref",
            query={
                "id": "identity-1",
                "query": '"Digital Identity Optimization"',
                "group": "identity",
            },
            context=context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertEqual(result["reference_status"], "already-cited")
        self.assertEqual(result["existing_event_ids"], ["SCF-2026-001"])

    def test_same_doi_from_multiple_providers_is_one_candidate(self):
        base = {
            "url": "https://doi.org/10.5281/zenodo.7654321",
            "doi_values": ["10.5281/zenodo.7654321"],
            "title": "Digital Identity Optimization external analysis",
            "published_date": "2026-11-20",
            "snippet": "Digital Identity Optimization and DIO/ODI.",
            "provider_score": 0.8,
            "matched_signals": ["core-identity-phrase"],
            "match_class": "core-identity-phrase",
            "relevance_score": 90,
            "related_work_ids": [],
            "reference_status": "review-required",
            "existing_event_ids": [],
            "evidence_urls": ["https://doi.org/10.5281/zenodo.7654321"],
        }
        observations = [
            dict(base, provider="OpenAlex", query_id="identity-1",
                 query='"Digital Identity Optimization"', query_group="identity"),
            dict(base, provider="Crossref", query_id="identity-1",
                 query='"Digital Identity Optimization"', query_group="identity"),
        ]
        candidates = discovery.merge_observations(observations)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(set(candidates[0]["observed_by"]), {"OpenAlex", "Crossref"})


    def test_tavily_failure_does_not_claim_general_web_coverage(self):
        with patch.object(
            discovery, "search_tavily",
            return_value=([], {
                "provider": "Tavily Search", "enabled": True,
                "queries_attempted": 3, "requests_succeeded": 2,
                "raw_results": 0, "errors": ["identity-3: timeout"],
                "complete": False,
            }),
        ):
            report = discovery.build_report(
                self.profile, self.works, self.keywords, {}, {}, {}, {"events": []},
                tavily_api_key="configured-test-key",
            )
        self.assertFalse(report["scan_complete"])
        self.assertTrue(report["coverage"]["general_web_search_configured"])
        self.assertFalse(report["coverage"]["general_web_search_enabled"])
        self.assertEqual(report["coverage"]["coverage_level"], "no-complete-provider")
        self.assertIn("did not complete all queries", report["coverage"]["limitation"])
        self.assertFalse(report["coverage"]["scholarly_indexes_enabled"])

    def test_bibliographic_indexes_are_not_invoked_by_direct_discovery(self):
        observation = (
            {
                "title": "An independently indexed DIO/ODI note",
                "url": "https://example.org/dio-odi-note",
                "content": "Digital Identity Optimization and Ontology of Digital Identity.",
                "published_date": "2026-11-22",
                "score": 0.9,
            },
            {
                "id": "identity-1",
                "query": '"Digital Identity Optimization"',
                "group": "identity",
            },
        )
        with patch.object(
            discovery, "search_tavily",
            return_value=([observation], {
                "provider": "Tavily Search", "enabled": True,
                "queries_attempted": 24, "requests_succeeded": 24,
                "raw_results": 1, "errors": [], "complete": True,
            }),
        ), patch.object(
            discovery, "search_openalex", side_effect=AssertionError("OpenAlex must not be queried")
        ) as openalex, patch.object(
            discovery, "search_crossref", side_effect=AssertionError("Crossref must not be queried")
        ) as crossref:
            report = discovery.build_report(
                self.profile, self.works, self.keywords, {}, {}, {}, {"events": []},
                tavily_api_key="configured-test-key",
            )

        openalex.assert_not_called()
        crossref.assert_not_called()
        self.assertTrue(report["scan_complete"])
        self.assertEqual(report["scan_status"], "complete")
        self.assertTrue(report["coverage"]["general_web_search_enabled"])
        self.assertFalse(report["coverage"]["scholarly_indexes_enabled"])
        self.assertFalse(report["coverage"]["scholarly_indexes_complete"])
        self.assertEqual(report["coverage"]["coverage_level"], "general-web-only")
        self.assertEqual(report["errors"], [])

    def test_build_report_marks_unconfigured_general_search_as_limited(self):
        report = discovery.build_report(
            self.profile, self.works, self.keywords, {}, {}, {}, {"events": []},
            now=__import__("datetime").datetime(
                2026, 11, 23, tzinfo=__import__("datetime").timezone.utc
            ),
        )
        self.assertFalse(report["scan_complete"])
        self.assertEqual(report["coverage"]["coverage_level"], "no-complete-provider")
        self.assertEqual(report["stats"]["unique_candidates"], 0)
        self.assertIn("OpenAlex and Crossref are intentionally excluded", report["coverage"]["limitation"])
        self.assertEqual(
            [check["provider"] for check in report["provider_checks"] if check["provider"] in {"OpenAlex", "Crossref"}],
            ["OpenAlex", "Crossref"],
        )
    def test_brave_results_are_transient_locators_and_never_candidate_metadata(self):
        api_result = {
            "title": "API-only result title must not be retained",
            "url": "https://example.org/source-record",
            "description": "API-only search snippet must not be retained",
            "score": 0.999,
        }
        primary_page = {
            "title": "Title fetched from the original source",
            "url": "https://example.org/source-record",
            "published_date": "2026-11-20",
            "content": "The original source discusses Digital Identity Optimization and DIO/ODI.",
            "public_description": "Description independently parsed from the original source page.",
        }
        query = {"id": "private-query-id", "query": '"PRIVATE QUERY TEXT"', "group": "identity"}
        with patch.object(
            discovery, "fetch_json", return_value={"web": {"results": [api_result]}}
        ) as api_call, patch.object(
            discovery, "fetch_primary_page", return_value=primary_page
        ):
            observations, check = discovery.search_brave_private([query], "test-api-key", 5)

        self.assertEqual(len(observations), 1)
        item, private_query = observations[0]
        self.assertEqual(item, primary_page)
        self.assertEqual(private_query, {"id": "", "query": "", "group": "private-discovery"})
        self.assertEqual(check["primary_pages_fetched"], 1)
        serialized = repr((item, private_query, check))
        self.assertNotIn("API-only result title", serialized)
        self.assertNotIn("API-only search snippet", serialized)
        self.assertNotIn("0.999", serialized)
        self.assertNotIn("PRIVATE QUERY TEXT", serialized)
        self.assertNotIn("example.org/source-record", repr(check))
        payload = api_call.call_args.kwargs["payload"]
        self.assertEqual(
            payload["q"],
            '"PRIVATE QUERY TEXT" NOT site:danielberanek.cz',
        )
        self.assertTrue(payload["operators"])
        self.assertEqual(payload["count"], 5)

    def test_brave_keeps_url_only_mcp_candidates_when_primary_page_fetch_fails(self):
        api_result = {
            "title": "API-only directory title must not be retained",
            "url": "https://catalog.example.org/servers/dio-odi",
            "description": "API-only description must not be retained",
            "score": 0.91,
        }
        query = {
            "id": "mcp-server-directory",
            "query": '"DIO/ODI MCP" directory listing',
            "group": "mcp-directory-discovery",
        }
        with patch.object(
            discovery, "fetch_json", return_value={"web": {"results": [api_result]}}
        ) as api_call, patch.object(
            discovery, "fetch_primary_page", return_value=None
        ), patch.object(
            discovery, "validate_public_http_url", return_value=["93.184.216.34"]
        ), patch.object(discovery.time, "sleep"):
            observations, check = discovery.search_brave_private(
                [query], "test-api-key", 5, 10
            )

        self.assertEqual(len(observations), 1)
        item, private_query = observations[0]
        self.assertEqual(item["url"], "https://catalog.example.org/servers/dio-odi")
        self.assertIn("source page unavailable", item["title"])
        self.assertEqual(private_query, {
            "id": "", "query": "", "group": "mcp-directory-discovery"
        })
        self.assertEqual(check["primary_pages_fetched"], 0)
        self.assertEqual(check["primary_pages_not_retrieved"], 1)
        self.assertEqual(check["url_only_candidates"], 1)
        self.assertFalse(check["page_fetch_complete"])
        self.assertEqual(api_call.call_args.kwargs["payload"]["count"], 10)

        candidate = discovery.resolve_result(
            item, provider="Primary source page", query=private_query,
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertIsNotNone(candidate)
        self.assertIn("mcp-directory-query", candidate["matched_signals"])
        self.assertEqual(candidate["reference_status"], "review-required")
        self.assertIn("URL-only lead", candidate["snippet"])

    def test_first_party_domain_exclusion_covers_apex_and_subdomains(self):
        for url in (
            "https://danielberanek.cz/",
            "https://www.danielberanek.cz/article",
            "https://apps.danielberanek.cz/tool/",
            "https://vocab.danielberanek.cz/concept/",
            "https://mcp.danielberanek.cz/mcp",
            "https://DANIELBERANEK.CZ./path",
        ):
            with self.subTest(url=url):
                self.assertTrue(discovery.is_first_party_url(url))

        for url in (
            "https://notdanielberanek.cz/",
            "https://danielberanek.cz.example.org/",
            "https://example.org/danielberanek.cz",
            "https://github.com/dan-beranek/",
        ):
            with self.subTest(url=url):
                self.assertFalse(discovery.is_first_party_url(url))

    def test_tavily_search_uses_native_exclude_domains_filter(self):
        query = {"id": "test", "query": '"DIO/ODI"', "group": "identity"}
        with patch.object(
            discovery, "fetch_json", return_value={"results": []}
        ) as api_call, patch.object(discovery.time, "sleep"):
            observations, check = discovery.search_tavily(
                [query], "test-api-key", 5
            )
        self.assertEqual(observations, [])
        self.assertTrue(check["complete"])
        self.assertEqual(
            api_call.call_args.kwargs["payload"]["exclude_domains"],
            ["danielberanek.cz"],
        )
        self.assertNotIn("language", api_call.call_args.kwargs["payload"])

    def test_tavily_uses_targeted_mcp_budget_without_english_only_filter(self):
        query = {
            "id": "mcp-server-id",
            "query": '"io.github.dan-beranek/dio-odi-mcp"',
            "group": "mcp-directory-discovery",
        }
        with patch.object(
            discovery, "fetch_json", return_value={"results": []}
        ) as api_call, patch.object(discovery.time, "sleep"):
            discovery.search_tavily([query], "test-api-key", 5, 10)
        payload = api_call.call_args.kwargs["payload"]
        self.assertEqual(payload["max_results"], 10)
        self.assertNotIn("language", payload)

    def test_brave_skips_first_party_result_urls_before_fetching_pages(self):
        results = [
            {"url": "https://danielberanek.cz/own-page"},
            {"url": "https://apps.danielberanek.cz/tool/"},
            {"url": "https://example.org/external-source"},
        ]
        page = {
            "title": "External DIO/ODI source",
            "url": "https://example.org/external-source",
            "published_date": "2026-11-20",
            "content": "Digital Identity Optimization and DIO/ODI.",
            "public_description": "Source-authored description.",
        }
        with patch.object(
            discovery, "fetch_json", return_value={"web": {"results": results}}
        ), patch.object(
            discovery, "fetch_primary_page", return_value=page
        ) as fetch_page, patch.object(discovery.time, "sleep"):
            observations, check = discovery.search_brave_private(
                [{"id": "q", "query": '"DIO/ODI"', "group": "identity"}],
                "test-api-key", 5
            )
        self.assertEqual(len(observations), 1)
        self.assertEqual(check["first_party_urls_excluded"], 2)
        self.assertEqual(fetch_page.call_count, 1)
        self.assertEqual(fetch_page.call_args.args[0], "https://example.org/external-source")

    def test_primary_page_html_parser_uses_source_metadata_not_search_metadata(self):
        html = """
        <html><head>
          <title>HTML source title</title>
          <meta property="og:title" content="Source page title">
          <meta name="description" content="This page describes Digital Identity Optimization and the DIO/ODI reference vocabulary.">
          <meta property="article:published_time" content="2026-11-20T10:00:00Z">
          <link rel="canonical" href="https://example.org/source-record">
        </head><body>
          <main><h1>Digital Identity Optimization</h1>
          <p>Ontology of Digital Identity and Semantic Connectome.</p></main>
          <script>Search result title and ranking must not be parsed.</script>
        </body></html>
        """
        page = discovery.parse_primary_page_html(
            html, "https://example.org/discovered-path",
            final_url="https://example.org/source-record"
        )
        self.assertEqual(page["title"], "Source page title")
        self.assertEqual(page["url"], "https://example.org/source-record")
        self.assertEqual(page["published_date"], "2026-11-20")
        self.assertIn("Ontology of Digital Identity", page["content"])
        self.assertNotIn("Search result title", page["content"])
        self.assertLessEqual(len(page["public_description"].split()), 20)

    def test_private_primary_page_candidates_do_not_retain_brave_query_or_result_score(self):
        source = {
            "title": "An independent source discussing DIO/ODI",
            "url": "https://example.org/dio-odi-analysis",
            "content": "Digital Identity Optimization and Ontology of Digital Identity.",
            "public_description": "A source-authored description.",
            "published_date": "2026-11-20",
        }
        candidate_observation = discovery.resolve_result(
            source, provider="Primary source page",
            query={"id": "", "query": "", "group": "private-discovery"},
            context=self.context,
            identity_phrases=self.profile["identity_phrases"],
            concept_anchors=self.profile["concept_anchors"],
        )
        self.assertIsNotNone(candidate_observation)
        self.assertIsNone(candidate_observation["provider_score"])
        self.assertEqual(candidate_observation["snippet"], "A source-authored description.")
        candidate = discovery.merge_observations([candidate_observation])[0]
        self.assertEqual(candidate["queries"], [])
        self.assertEqual(candidate["observations"][0]["provider"], "Primary source page")
        self.assertIsNone(candidate["observations"][0]["provider_score"])
        serialized = repr(candidate)
        self.assertNotIn("private-discovery", serialized)
        self.assertNotIn("query_id", serialized)

    def test_public_page_fetch_rejects_loopback_and_private_ip_targets(self):
        for url in ("http://127.0.0.1/", "http://10.0.0.1/", "http://[::1]/"):
            with self.subTest(url=url):
                with self.assertRaises(discovery.DiscoveryError):
                    discovery.validate_public_http_url(url)


    def test_public_page_fetch_rejects_urls_with_credentials_or_token_parameters(self):
        for url in (
            "https://user:password@example.org/public-page",
            "https://example.org/public-page?access_token=secret",
            "https://example.org/public-page?api_key=secret",
        ):
            with self.subTest(url=url):
                with self.assertRaises(discovery.DiscoveryError):
                    discovery.validate_public_http_url(url)

    def test_public_url_validation_returns_the_pinned_public_ip(self):
        with patch.object(
            discovery.socket, "getaddrinfo",
            return_value=[(None, None, None, None, ("93.184.216.34", 443))],
        ):
            addresses = discovery.validate_public_http_url("https://example.org/")
        self.assertEqual(addresses, ["93.184.216.34"])

if __name__ == "__main__":
    unittest.main()
