# DIO/ODI Semantic Change Feed

**Feed version:** 0.1.25  
**Schema version:** 0.2.1  
**Status:** Live append-only maintenance after archived Reference Model v0.9.0; no new Reference Model release  
**Maintainer:** Daniel Beránek  
**License:** CC BY 4.0

## Purpose

The Semantic Change Feed (SCF) is a curated, append-only record of documented events that materially affect the DIO/ODI conceptual system, publications, vocabulary, application mappings, provenance, distributions, and versioned reference artifacts.

It is not a Git commit log. Repository diffs are not authoritative evidence of conceptual intent, and dates in the feed must not be read as source-control timestamps unless explicitly stated.

## Methodological and reflexive role

DIO/ODI emerged through an iterative process of ethnographic observation, structured documentation, pattern analysis, interpretation, and practical reapplication. Situated experiences were recorded and compared; recurring patterns were interpreted; and possible optimization approaches were derived and brought back into practice, generating further observations.

The Semantic Change Feed is a structured, reflexive artefact within this cycle. It documents evidenced changes across DIO/ODI and its public infrastructure, preserving their context, scope, provenance, and lineage for longitudinal analysis. Read across events, the feed can help reveal recurring optimization strategies and inform further applications. It does not replace the underlying observational corpus, and documented changes alone do not establish the effectiveness of an intervention.

## Coverage

Version 0.1.25 is the current live feed and covers:

- Every dated entry in the DIO/ODI Hub Changelog from **25 March through 25 October 2026**.
- The appearance of a Google Search Knowledge Panel for Daniel Beránek on **21 September 2026** (SCF-2026-062), recorded as an externally visible structural outcome associated with DIO. Contemporaneous author announcements across Instagram, LinkedIn, Pinterest, X, Facebook, Tumblr, Mastodon, Bluesky, Witter, and Threads are treated as multiple records of one observation; Witter's 33-minute approval interval is identified as an author-reported elapsed time, not a Google processing timestamp. The public panel is not conflated with direct access to Google's internal Knowledge Graph record.
- A separate Google Search entity presentation for the canonical multilingual Manifest, reached through the observed `kgmid` `/g/11nvyf2y1y` and documented on **10 December 2026** (SCF-2026-067). This records the Search-side representation of the Manifest, not direct access to Google's internal Knowledge Graph record, API-level retrieval, or inferred graph relationships.
- Subsequent documented vocabulary, mapping, publication, provenance, registry, and deployment milestones through **16 December 2026**, including the Agentic Entity Resolution Guardrail Planner product website and DIO/ODI methodology page deployed on **18 November 2026** (SCF-2026-054), the BARTOC catalogue record for the DIO/ODI Reference Vocabulary created on **19 November 2026** (SCF-2026-055), and the TIB Terminology Service listing documented on **9 December 2026** (SCF-2026-064), alongside the BioRegistry and Semantic Farm prefix/resolver integrations and the two archive milestones reconciled into the live chronology on **10 November 2026**.
- Deployment of the DIO/ODI agent-facing discovery layer on **22 November 2026** (SCF-2026-056): separate ARD v0.91 and Common AI Catalog v0.9 manifests generated from a single versioned source catalog, the experimental MCP Server Card v0.1.4 connection document, and homepage/Agentmap discovery links. The deployment passed manifest reproducibility, Reference Model integrity, public HTTP 200, and MIME-type validation; the standards' proposal/Release Candidate status and the Server Card's experimental status remain explicit.
- Publication of the service-level RFC 9727 API Catalog for the public read-only MCP endpoint on **22 November 2026** (SCF-2026-057). Its Linkset identifies `/mcp` and links the versioned MCP-specific interface contract, service documentation, experimental Server Card, and health endpoint. The homepage advertises `rel="api-catalog"` through HTML and HTTP `Link` metadata. Production checks passed for GET/HEAD, media type and profile, linked-resource reachability, and the existing modern/legacy MCP protocol suites. The MCP contract is not OpenAPI, and the catalog does not change the service's read-only or unauthenticated boundary.
- The engineering deep dive “The Match Is Easy, the Merge Is Not” was added as a non-normative application-layer publication on 22 November 2026 (SCF-2026-058). Hashnode is the canonical publication and DEV.to is a secondary representation of the same work. It supports communication around the Agentic Entity Resolution Guardrail Planner; it is not a change to the DIO/ODI model or a Planner implementation milestone. The separate LinkedIn architectural overview and other Planner-promotion articles are not included.
- Two source-verified expert contributions in Ecommerce Bridge's Slovak-language editorial coverage were added to the live feed on 23 November 2026 (SCF-2026-059 and SCF-2026-060), preserving their original article dates of 15 October and 20 November respectively. The first articulates multi-epistemic copywriting across people, search engines, knowledge graphs, and LLMs; the second applies consistency across product feeds, websites, structured data, and commercial information to an e-shop's digital identity. In both cases, the Slovak page is treated as the primary edition and the Czech page as a localized counterpart, not presumed identical or functionally equivalent. Neither article names DIO/ODI; their relationship is recorded as author-led applied articulation.
- FAIRsharing record **#9470** for the DIO/ODI Reference Vocabulary was publicly available from **23 November 2026** and documented on 24 November (SCF-2026-061). The FAIRsharing record currently has no DOI.
- An editorially revised HackerNoon variant of the engineering deep dive was documented on 25 November 2026 (SCF-2026-063). Its editorial contribution is attributed to Sheharyar Khan. Hashnode remains canonical; HackerNoon is represented as a variant form rather than an identical copy.
- TIB Terminology Service made the DIO/ODI Reference Vocabulary available in its terminology catalogue on **9 December 2026** (SCF-2026-064), with the subject Computer Science and collection assignment NFDIxCS. The public record's HomePage field currently displays N/A; the canonical human-readable vocabulary page has been identified as the appropriate value to request.
- Publication of DIO Measurement Methodology v0.1.0 as a PDF-only Zenodo preprint on **13 December 2026** (SCF-2026-069), DOI [10.5281/zenodo.25141904](https://doi.org/10.5281/zenodo.25141904). The existing structured overview and full-text HTML are recorded as first-party web representations of the same version; the DIO-MF GitHub repository is the accompanying research-software source, not part of the PDF-only deposit. The paper cites archived Reference Model v0.9.0. The publication adds corpus provenance and typed relations only; it does not modify the Reference Vocabulary or create a new Reference Model archive.
- Synchronization of DIO Measurement Methodology v0.1.0 into ORKG on **13 December 2026** (SCF-2026-070): Paper R2003153, Contribution R2003155 and versioned Methodology resource R2003156 have been read back and verified. ORKG is a structured research-graph representation, not a second archival deposit or repository mirror; the Reference Model stores the Paper link under publication mappings, not concept mappings.
- Synchronization of the additional DIO-MF v0.1.0 DOI identifiers into ORKG on **14 December 2026** (SCF-2026-071): Paper R2003153 now carries the canonical Zenodo DOI **10.5281/zenodo.25141904** together with Figshare **10.6084/m9.figshare.35308921** and ResearchGate **10.13140/RG.2.2.13999.37285**. The production read-back verified the native DOI list and corresponding DOI URL graph statements; Zenodo remains the canonical preprint/version DOI, and the additional identifiers do not create new publication versions.
- Publication of DIO Measurement Methodology v0.1.1 as a revised PDF-only Zenodo preprint on **16 December 2026** (SCF-2026-072), DOI [10.5281/zenodo.25264409](https://doi.org/10.5281/zenodo.25264409). Zenodo remains the canonical scholarly preprint and version record; v0.1.0 remains available under DOI 10.5281/zenodo.25141904. The existing Figshare item **35308921** is retained and advanced to **version 2**, rather than recreated as a new item, with item DOI [10.6084/m9.figshare.35308921](https://doi.org/10.6084/m9.figshare.35308921). The ResearchGate publication page is a secondary distribution record for v0.1.1 and uses the canonical Zenodo DOI; no independent ResearchGate DOI is asserted. The revision adds standardized author affiliation and contact information, restores the complete approved 19-term keyword profile, and adds an explicit methodological disclosure on AI use. The methodological scope, metric specifications, mathematical formulations, and synthetic CMPA demonstration remain unchanged; no new empirical validation is claimed.
- Correction to the Figshare identifier detail in **SCF-2026-072** was added on **16 December 2026** as **SCF-2026-073**. The unsuffixed DOI [10.6084/m9.figshare.35308921](https://doi.org/10.6084/m9.figshare.35308921) identifies the continuing item **35308921**; the version-specific DOI [10.6084/m9.figshare.35308921.v2](https://doi.org/10.6084/m9.figshare.35308921.v2) identifies its **version 2**, which carries DIO-MF v0.1.1. The direct v2 file URL remains [item 35308921, version 2, file 72626905](https://figshare.com/articles/preprint/From_Metric_Values_to_Configurations_A_Multi-Metric_Methodology_for_Observing_Digital_Identity_Representations_within_Digital_Identity_Optimization_DIO_/35308921/2?file=72626905). The correction is append-only and does not create another Figshare item or alter the publication.
- Initial publication of the public **DIO to DIO** portfolio with ten author-led, model-specific reconstruction analyses, followed by a separate event recording the addition of the eleventh report (Claude Sonnet 5.5) on 7 November 2026.
- Compound Changelog bullets split into separate records where they describe distinct conceptual, publication, distribution, mapping, or archival events.
- The live Reference Vocabulary v0.2.2 metadata-only prefix-alignment update on 9 November 2026.
- The canonical SPARQL query endpoint at `examples/queries.rq`, publicly deployed on 9 November 2026 with `application/sparql-query`; the former `.sparql` path remains a legacy compatibility copy.
- The public read-only DIO/ODI MCP service deployment and 31/31 production smoke validation on 11 November 2026, recorded as SCF-2026-049; the v0.1.1 Zenodo archival publication and its version/Concept DOIs, recorded as SCF-2026-050; BioRegistry's external registration of the DIO/ODI Reference Vocabulary under prefix `dio-odi`, recorded as SCF-2026-051 on 14 November 2026; publication of the Agentic Entity Resolution Guardrail Planner as a design-time Agent Skill on Agensi, recorded as SCF-2026-052 on 16 November 2026; the separate Semantic Farm registry and compact-identifier resolver integration for `dio-odi`, recorded as SCF-2026-053 on 16 November 2026; deployment of the companion Agentic ER product website and standalone DIO/ODI methodology page on 18 November 2026, recorded as SCF-2026-054; and BARTOC's catalogue listing of the DIO/ODI Reference Vocabulary as Terminology, recorded as SCF-2026-055 on 19 November 2026.
- Explicit chronology entries for archived Reference Model v0.8.0 and v0.9.0. These entries were added to the live feed on 10 November 2026 while preserving the releases' actual publication dates and immutable component snapshots.

This is complete coverage of the dated Hub Changelog entries, not a claim that every repository commit or every undated intermediate artifact has its own event.

## Public resources

- Human-readable frontend: https://vocab.danielberanek.cz/semantic-change-feed/
- Canonical event feed: https://vocab.danielberanek.cz/semantic-change-feed/events.json
- JSON Schema: https://vocab.danielberanek.cz/semantic-change-feed/schema.json
- Primary historical source: https://danielberanek.cz/manifest-dio/
- Source repository: https://github.com/dan-beranek/dio-odi-reference-model/tree/main/semantic-change-feed

## Architectural boundary

- **Reference Vocabulary** remains authoritative for current canonical concept identifiers, labels, definitions, and SKOS relations.
- **Application Mappings** remain derived, non-normative analytical projections.
- **Corpus Metadata Registry** remains authoritative for publication identities, versions, references, distributions, and inter-work relations.
- **Reference Model releases** remain immutable versioned research-software snapshots.
- **The Hub Changelog** remains the author-maintained public chronology; SCF provides a structured, machine-readable event model and source-linked event granularity.

The SCF does not replace or redefine any of these sources.

The human-readable SCF frontend is generated from `events.json` by `scripts/generate_projections.py`. Event cards, class/component filter options, and chronology dates are projections of the canonical event records; do not maintain a second manual event inventory in HTML. The `event_count` field in `events.json` is recalculated from the length of `events` during generation. When adding records, edit the event array only; do not maintain the count manually.

The archived Reference Model v0.9.0 (https://doi.org/10.5281/zenodo.24085589) contains SCF v0.1.1 with 45 events and schema v0.2.0 through 9 November 2026. The live feed now advances independently to v0.1.25 with schema v0.2.1. The archive-reconciliation records, SPARQL endpoint record, MCP integration-service deployment record, and MCP Zenodo archival-publication record are live maintenance only: neither v0.8.0 nor v0.9.0 is rewritten, and no new Reference Model archive or DOI is created.

The DIO to DIO portfolio is included as a documented research-and-distribution milestone, not as an authority for historical claims. Its model-specific analyses retain different observation boundaries and interpretations; they may guide discovery of potentially relevant evidence, but factual claims entering the SCF must be checked against primary publications, release records, registries, or archives.

## Record model

Each event has a stable identifier (SCF-YYYY-NNN) and records classification, operation, scope, previous and resulting state, preserved invariants, impact, evidence, and lineage.

Event classes: Conceptual, Relational, Theoretical, Structural, Provenance, Mapping, Artifact, Distribution, ResearchProcess.

Operations: introduced, refined, reclassified, extended, synchronized, archived, corrected, deprecated, published, documented, distributed.

### Temporal discipline

The `date_basis` field distinguishes:

- `hub_changelog_date` — date stated in the author-maintained Hub Changelog.
- `activity_period` — bounded period stated by the Changelog; `date_range_start` and `date_range_end` preserve the interval.
- `publication_date` — date of a publication.
- `first_archival_inclusion` — first archived package state containing a component change.
- `version_publication_date` — publication date of a versioned component.
- `archive_publication_date` — publication date of an immutable Reference Model archive.
- `deployment_date` — date of a successful public deployment of a technical artifact; it is not assumed to be the source commit or merge date.
- `documentation_date` — date on which a previously completed, source-verified historical milestone was first added to the live feed. Its original event date must be stated separately in the temporal note and evidence.

A date from the Hub Changelog is not silently converted into an exact edit or commit timestamp. A `documentation_date` preserves append-only chronology when a historical event is reconciled after its original date; it must never replace or obscure the underlying publication or archive date.

## Append-only and correction policy

Published identifiers are stable. New events are appended; historical events are not silently deleted or rewritten. A correction is a new event linked through `lineage.corrects`; a replacement is linked through `lineage.supersedes`. Related events are linked only where their relationship is source-supported.

## Validation

The repository validator checks JSON Schema conformance, event ID uniqueness, chronological order, lineage references, archive-snapshot reconciliation, HTML/feed inventory parity, shared navigation, and sitemap presence. The public-endpoint workflow checks deployment and MIME types on `main`.

## Automated evidence intake

Four read-only workflows prepare review material without writing to the canonical event feed:

- [SCF review-candidate intake](../docs/scf-review-intake.md) detects record-level changes in the authoritative works, distributions, external-reception, application-mapping, and discovery registries.
- [SCF operational evidence intake](../docs/scf-operational-intake.md) collects successful deployments and published GitHub Releases from the six configured DIO/ODI project repositories, then checks their source URLs against existing SCF evidence.
- [SCF external evidence intake](../docs/scf-external-intake.md) checks the BioRegistry/Semantic Farm prefix record (one upstream record exposed through two interfaces), the BARTOC JSKOS catalogue record, the arXiv version state, and relevant Hashnode/DEV.to/Medium representations grouped under the Hashnode canonical URL.
- [SCF discovery-first evidence intake](../docs/scf-discovery-intake.md) searches the indexed web and scholarly metadata using the canonical DIO/ODI identity, ORCID, distinctive vocabulary anchors, and work titles derived from the works registry; it has no preferred-platform allowlist.

All four workflows produce review artifacts. They do not assign event IDs, classify semantic change, decide temporal basis, modify events.json, increment the feed version, update source registries, create archives, or publish SCF events. Inclusion remains an editorial decision based on primary evidence, source state, scope, impact, preserved invariants, and lineage.

## License

The files are licensed under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/).
