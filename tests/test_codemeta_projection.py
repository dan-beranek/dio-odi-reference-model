from __future__ import annotations

import copy
import runpy
import unittest


MODULE = runpy.run_path("scripts/generate_projections.py")
WORKS = MODULE["load_json"]("metadata/works.json")
KEYWORDS = MODULE["load_json"]("metadata/keywords.json")
MODEL = next(item for item in WORKS["works"] if item.get("id") == "reference-model")
AUTHOR = WORKS["author"]
PROFILE = KEYWORDS["work_profiles"][MODEL["keyword_profile"]]["resolved_keywords"]


class TestCodeMetaProjection(unittest.TestCase):
    def test_reference_model_identity_and_current_release_are_distinct(self):
        codemeta = MODULE["render_codemeta"](MODEL, AUTHOR, PROFILE)

        self.assertEqual(codemeta["@context"], "https://w3id.org/codemeta/4.0")
        self.assertEqual(codemeta["@type"], "SoftwareSourceCode")
        self.assertEqual(codemeta["name"], "DIO/ODI Reference Model")
        self.assertEqual(
            codemeta["identifier"],
            "https://doi.org/10.5281/zenodo.23272897",
        )
        self.assertEqual(codemeta["softwareVersion"], "0.9.0")
        self.assertEqual(
            codemeta["citeAsID"],
            "https://doi.org/10.5281/zenodo.24085589",
        )
        self.assertEqual(codemeta["datePublished"], "2026-11-09")

    def test_authorship_license_and_keyword_sequence_follow_canonical_sources(self):
        codemeta = MODULE["render_codemeta"](MODEL, AUTHOR, PROFILE)

        self.assertEqual(codemeta["author"][0]["name"], "Daniel Beránek")
        self.assertEqual(
            codemeta["author"][0]["@id"],
            "https://orcid.org/0009-0004-0050-0264",
        )
        self.assertEqual(
            codemeta["maintainer"]["@id"],
            "https://orcid.org/0009-0004-0050-0264",
        )
        self.assertEqual(
            codemeta["license"],
            "https://creativecommons.org/licenses/by/4.0/",
        )
        self.assertEqual(codemeta["keywords"], PROFILE)

    def test_model_components_are_linked_without_reclassifying_mcp_as_a_part(self):
        codemeta = MODULE["render_codemeta"](MODEL, AUTHOR, PROFILE)
        parts = {item["name"]: item for item in codemeta["hasPart"]}

        self.assertEqual(
            parts["DIO/ODI Reference Vocabulary"]["@id"],
            MODEL["reference_vocabulary_uri"],
        )
        self.assertIn("DIO/ODI Application Mappings", parts)
        self.assertIn("DIO/ODI Semantic Change Feed", parts)
        self.assertNotIn("DIO/ODI MCP", parts)

    def test_release_candidate_without_minted_doi_is_not_given_archive_identity(self):
        candidate = copy.deepcopy(MODEL)
        candidate["release_candidate"] = {"version": "0.10.0"}
        codemeta = MODULE["render_codemeta"](candidate, AUTHOR, PROFILE)

        self.assertEqual(codemeta["softwareVersion"], "0.10.0")
        self.assertNotIn("citeAsID", codemeta)
        self.assertNotIn("datePublished", codemeta)


if __name__ == "__main__":
    unittest.main()
