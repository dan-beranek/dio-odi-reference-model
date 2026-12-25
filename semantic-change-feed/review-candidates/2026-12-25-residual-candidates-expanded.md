# SCF — expanded residual candidates under editorial inclusion criteria

**Date:** 2026-12-25  
**Basis:** residual 58-row queue from artifact 17725450505, after merged PR #189.

## Inclusion rules applied

Include as many substantiated DIO/ODI milestones as possible, while excluding:
- unrelated medical/clinical material and shop/company-name collisions;
- SEO audit/test pages and crawler reports;
- self-promotional social posts that merely announce or link to already-covered work;
- the author's Hacker News submission;
- generic reposts, mirrors, and indexes when they add no distinct content.

Social posts are retained only when they materially extend the interpretation of DIO/ODI, or introduce a new example, graphic, diagram, or other substantive material. A social post is evidence of the publication/distribution of that material, not independent reception.

## Candidates to add to the review set

The IDs below are provisional labels for this review document only. They are not SCF IDs and must not be inserted into events.json until approved.

| Review ID | Residual row(s) | Proposed event / treatment | Rationale and limits |
|---|---:|---|---|
| R-01 | 12 | **Digital Identity Optimization for Open-Source Projects** — Artifact / published | First-party applied-DIO publication with a public repository and Pages site (metadata date 2026-08-12). Include as an application artifact, not a new theoretical model. https://github.com/dan-beranek/digital-identity-optimization-for-open-source-projects |
| R-02 | 15 | **The DIO Terminology Paradox** — ResearchProcess or Artifact / published | Public self-referential case study on terminology overlap and ontology governance. Include once the repository's original publication/deployment date and content are confirmed. https://github.com/dan-beranek/dio-terminology-paradox |
| R-03 | 17 | **Crisis of Entity Resolution: Identity Collapse example** — Distribution / distributed | Include with R-04 as one distribution activity only if the LinkedIn post contains a substantive example/graphic beyond a link. Dated 2026-08-23; author-owned channel, not independent reception. https://www.linkedin.com/posts/danielberanek_identitycollapse-digitalidentityoptimization-activity-7497372205241167872-TM2t |
| R-04 | 39 | **Beyond Buzzwords** — Artifact / published + Distribution / distributed | Include Czech original and English reader edition as a substantive interpretive derivative: DIO is related to GEO, AIO, Brand SEO and SEvO. It is generated with Qwen3.7-Max from public DIO/ODI material, so explicitly label it an AI-assisted author derivative, not independent research, independent validation, or a canonical change to DIO. https://www.slideshare.net/slideshow/beyond-buzzwords-digital-identity-optimization-as-the-foundational-framework-for-geo-aio-brand-seo-and-sevo-czech-original/288361863 |
| R-05 | 24 | **DIO Manifest dataset on Hugging Face** — Distribution / distributed | Include: source-verified 435-row text dataset, CC BY 4.0, explicitly secondary to the canonical Zenodo Manifest. https://huggingface.co/datasets/danielberanek/manifest-digital-identity-optimization |
| R-06 | 27 | **DIO/ODI MCP accepted into Awesome MCP Servers** — Distribution / listed | Include as accepted third-party catalogue listing, while stating that the PR was self-submitted and disclosed author affiliation. Do not call it independent endorsement/adoption. https://github.com/Sagargupta16/awesome-mcp-servers/pull/689 |
| R-07 | 29 | **DIO/ODI MCP official MCP Registry registration** — Distribution / registered | Include the official registry record, not MCPtry as a separate event. The official record is active/latest v0.1.5, published 2026-12-03. Do not imply endorsement or security audit. https://registry.modelcontextprotocol.io/v0.1/servers/io.github.dan-beranek%2Fdio-odi-mcp/versions/latest |
| R-08 | 31–34 | **DIO/ODI MCP v0.1.5 and v0.1.6** — Artifact / extended | Include the two versioned software releases as distinct events if release notes support material capability changes. v0.1.6 is the stronger milestone (bounded ORKG search and one-hop graph traversal); catalog-source and works-registry changes are corroborating evidence, not separate events. v0.1.5 should be retained only if its tool/discovery changes are substantive rather than metadata-only. https://github.com/dan-beranek/dio-odi-mcp/releases/tag/v0.1.5 ; https://github.com/dan-beranek/dio-odi-mcp/releases/tag/v0.1.6 |
| R-09 | 10 | **Bioregistry cross-registry mapping tib.ts → dioodi** — Mapping / synchronized or refined | Include as a distinct cross-registry integration milestone only if history confirms the mapping was newly added after SCF-2026-051 and is not already covered by SCF-2026-064. It is not a new prefix registration. https://bioregistry.io/registry/dio-odi |
| R-10 | 1, 46 | **Existing works' ResearchGate manifestations** — Distribution / distributed | Add ResearchGate manifestations to distribution metadata for the DIO Conceptual Framework and Reconstruction Failure Modes Taxonomic Note, after verifying that each record resolves to the same DOI/version and is author-controlled. Do not create new work/publication events. https://www.researchgate.net/publication/411808845_Digital_Identity_Optimization_DIO_A_Conceptual_Framework_for_Entity-Based_Visibility_in_the_Age_of_AI-Mediated_Search ; https://researchgate.net/publication/415499566_From_Entity_Resolution_Anomalies_to_Reconstruction_Failure_Modes_A_Taxonomic_Note_Following_Minimum_Viable_Digital_Identity_Optimization_DIO |
| R-11 | 14 | **Mapping Digital Optimizations in AI-Mediated Environments** — Artifact / published (derivative) | Include as a public derivative artefact if its repository has a stable public release. State that it is an author-curated synthesis derived from an AI-assisted Qwen Studio draft; do not treat as independent research or canonical DIO/ODI ontology change. https://github.com/dan-beranek/mapping-digital-optimizations-in-ai-mediated-environments |
| R-12 | 58 | **Thermodynamic stabilization of digital identity** — Conceptual / elaborated | Explicitly retain this social post because it states the formulation “DIO is the thermodynamic stabilization of the digital construct.” Treat it as a dated public articulation/interpretive elaboration, not proof that the underlying concept originated on that date. Compare its wording with the Manifest, conceptual framework and Semantic Connectome before deciding whether it merits a standalone event or should be added as evidence to an existing conceptual event. https://instagram.com/p/DeCLZ6BABPS |
| R-13 | 63 | **Merge Failure / Reconstruction Failure explanatory example** — Distribution / elaborated | Retain only if the Facebook post contains a distinct example, graphic, or explanatory material not already present in the Taxonomic Note or its visualizations. If it only repeats the taxonomy labels, use as supporting evidence for SCF-2026-019 and PR #189 CAND-03, not as a separate event. https://facebook.com/photo.php?fbid=1615355887274382&set=a=415616313915018&type=3 |
| R-14 | 25 | **DIO Manifest dataset on Kaggle** — Distribution / distributed | Verified interactive distribution of the Manifest corpus: 16 multilingual HTML documents plus one hub document. Treat Kaggle as an access/browsing layer, not the canonical bibliographic source; canonical citation remains Zenodo DOI 10.5281/zenodo.21610934. https://www.kaggle.com/datasets/seocopydanielberanek/digital-identity-optimization-dio-manifest |
| R-15 | 4 | **Commit Boundary paper on Bytez** — Distribution / mirrored or reader-hosted | Verified secondary reader/hosting manifestation of the existing arXiv paper. Record as an access/distribution endpoint only; do not count as a new paper, independent review, or validation unless the page contains additional editorial analysis. https://bytez.com/docs/arxiv/2610.37407/paper |
| R-16 | 5 | **DIO/ODI MCP in Lazaretto registry** — ExternalReception / listed | Verified third-party MCP registry/index listing. Complete the existing link-only External Reception record rather than creating a duplicate. Record listing/discoverability only; do not imply endorsement, deployment, or security audit. https://lazaretto.dev/mcp-registry/io-github-dan-beranek-dio-odi-mcp |
| R-17 | 30 | **Commit Boundary record in TIB scholarly catalogue** — Distribution / indexed | Verified bibliographic catalogue record for arXiv:2610.37407. This is distinct from the DIO/ODI Terminology Service vocabulary listing in SCF-2026-064. Record as scholarly discovery/indexing, not as a new publication or ontology registration. https://www.tib.eu/en/search/id/arxiv:d96489bb63ef30500a2b5edd68fa2911004937b5 |
| R-18 | 69 | **Franklin AI editorial profile of Commit Boundary** — ExternalReception / editorially profiled | Verified editorial research/profile page. Record as external editorial coverage of the existing Commit Boundary paper; preserve authorship and editorial-independence details exactly as shown on the page. Do not inflate this into peer review, formal validation, or adoption. https://franklineh.com/learn/research/editorial-research-b952aa6eca85093b383b4ed956e3c141 |

## Supporting social material — do not create separate events by default

These author-owned posts are not new events on current evidence:
- LinkedIn post for DIO Conceptual Framework (row 20): promotional pointer to already-covered publication/version records; no distinct explanatory content identified.
- Instagram announcements for the Manifest (rows 56, 61, 62): redundant with SCF-2026-005, -006 and -010.
- Instagram announcement for Commit Boundary (row 57): redundant with SCF-2026-038.
- Instagram post on match/merge (row 59): redundant with SCF-2026-058 and -063 unless it adds a new example/graphic.
- Instagram post on digital identity → entity (row 60): no distinct artefact identified.
- X aggregator repost (row 38): not independent reception and no new content identified.
- Threads records (rows 64 and 66): no demonstrated DIO/ODI relationship in the intake evidence.
- Hacker News self-submission (row 43): explicitly excluded per editorial instruction.

## Unresolved records — keep visible, do not claim as events yet

| Residual row | Candidate | Next verification |
|---:|---|---|
| 42 | Cool Papers Commit Boundary profile | Treat as indexing/mirroring only unless it adds substantive independent content. |
| 51 | Unlabelled Instagram item | Inspect the actual post before classifying. |
| 52 | Právě dnes Internet page | Identify the exact item and ownership; current evidence does not establish a DIO/ODI record. |

## Explicit exclusions

Exclude:
- rows 7, 8, 47: unrelated medical/clinical failure-mode articles;
- row 44: DIO ODI SHOP SRL company-name collision;
- rows 9, 37: SEO audit/crawler/test pages;
- rows 40, 48: unrelated SQL Connectome project;
- rows 49, 50, 67: generic MCP/Grafana health endpoint documentation;
- row 53: generic MDM matching/merging article absent a direct DIO/ODI citation;
- row 54: unrelated LinkedIn profile name collision;
- rows 2 and 3: duplicate Bioregistry prefix views already covered by SCF-2026-051;
- rows 26 and 36: parent/work envelope or review-state metadata, not events;
- row 28: alternate Awesome MCP Servers list without a direct DIO/ODI entry;
- row 41 and row 68: generic GitHub topic pages;
- row 43: author's Hacker News self-submission.

## Editorial recommendation

Use the broad inclusion set above as the review pool, but preserve evidence levels:
1. **Ready to draft:** R-01, R-04, R-05, R-06, R-07, R-08 (especially v0.1.6), R-10, R-14, R-16, R-17.
2. **Include with qualified event semantics:** R-15 (secondary reader/host), R-18 (editorial profile; preserve independence/authorship), R-02, R-09, R-11, R-12.
3. **Requires content/date decision:** R-03, R-13 and MCP v0.1.5.
4. **Do not create a new event yet:** remaining unresolved records table.
5. **Do not add:** explicit exclusions table.

No canonical SCF events are appended by this document. It is an expanded editorial candidate inventory for review.
