# ORKG integration registry

This directory maintains the bidirectional mapping between the DIO/ODI Reference Model and the Open Research Knowledge Graph (ORKG).

## Authority boundaries

- **Reference Vocabulary** is authoritative for DIO/ODI concept identity, preferred labels, definitions, vocabulary relations and canonical concept URIs.
- **ORKG** is authoritative for its own resource identifiers and research-graph statements (papers, authors, research fields, citations and other scholarly relations).
- **This registry** is the reviewed integration layer connecting those authorities. It does not redefine either side.

A matching label is not sufficient to establish identity. A mapping is recorded only after the ORKG resource has been checked for semantic identity and its URI / resource identifier has been read back from ORKG. Concept resolution uses the exact canonical Vocabulary URI as the identity key; legacy ORKG resources that share a label but lack that URI are never silently reused or treated as blockers. The expected label and ORKG concept class are integrity checks on the URI-matched resource.

## Files

- `concept-mapping.json`: canonical concept URI ↔ ORKG resource mapping, publication mappings, RDF relation mappings and application relation-type mappings.
- `concept-mapping.schema.json`: JSON Schema for the mapping registry.
- `README.md`: policy and workflow.

The registry can later be generated or consumed by the ORKG publisher, validation scripts and the Reference Model frontend.

## Mapping record

Each concept mapping contains:

- `concept_uri`: canonical URI from the Reference Vocabulary.
- `preferred_label`: the vocabulary's preferred label, for human review.
- `orkg_resource_id`: ORKG resource ID (for example `R123456`).
- `orkg_resource_uri`: canonical ORKG resource URL.
- `status`: `candidate`, `verified`, `deprecated` or `rejected`.
- `verified_at`: date of the last successful ORKG read-back; required for `verified`.
- `source_artifacts`: publications or artifacts supporting the concept identity.
- `notes`: optional identity-resolution or scope notes.

Publication resources are recorded separately from concept mappings. A paper resource must never be mistaken for a concept resource merely because its title contains a concept label. Taxonomy graphs are recorded in `taxonomy_mappings`, separately from both publications and individual concept mappings. A source publication DOI in a taxonomy mapping denotes provenance only; it does not mean that the source paper is the taxonomy being mapped.

Each publication mapping records a stable `publication_key`, exact title, DOI identifier, the ORKG Paper resource ID and URI, a verification status, and the ORKG resource type. `verified_at` is optional for `candidate` records and required for `verified` records; a candidate must not carry a verification date that implies a successful read-back. The legacy `doi` field is retained for compatibility and identifies the exact version represented by the mapped Paper when a version-specific DOI is available. `concept_doi` identifies the work across versions, while `version_doi` identifies the exact archived version. `version_history` retains the version number and version DOI for each confirmed or source-verified release, optionally with its publication date and landing-page URL. The current Crisis of Entity Resolution mapping records concept DOI `10.5281/zenodo.22257503`, version DOI `10.5281/zenodo.22416026` (v1.1.0), and its earlier v1.0.0 DOI `10.5281/zenodo.22257504`. The DIO-MF mapping records concept DOI `10.5281/zenodo.25141903` and version DOI `10.5281/zenodo.25141904`. A publication mapping becomes `verified` only after the Paper and its identifying metadata have been read back from ORKG; title-only or citation-only matches remain candidates. A source publication may simultaneously be provenance for a taxonomy, but the publication mapping and taxonomy provenance entry are separate relationships. Related ORKG Contribution and methodology nodes remain distinct from Paper and DIO/ODI concept mappings unless a separate vocabulary concept decision warrants that step.

Lexical annotation mappings are recorded in `annotation_mappings`. The registry distinguishes:
- `semantic_correspondence`: an ORKG predicate has a reviewed, compatible meaning but a different identifier. This is not a formal property-equivalence assertion.
- `exact_uri_identity`: ORKG uses the exact same predicate URI as the source vocabulary. The identity follows from the shared URI; it does not mint an `owl:equivalentProperty` axiom.

A `candidate` annotation mapping may record the source and target URI and intended label without an ORKG predicate ID. It must not include `verified_at`. An ID and verification date are required only after the predicate has been imported or resolved in ORKG and read back with its exact URI. English SKOS lexical values are projected as `xsd:string` Literals because the current ORKG Literal model does not preserve the source `@en` language tag.


## Bidirectional workflow

### Vocabulary → ORKG

1. Read the canonical concept URI and preferred label from `vocabulary/dio-odi-skos.ttl`.
2. Search ORKG for candidate resources.
3. Resolve identity using URI, definition, class and provenance—not label alone.
4. Reuse an existing ORKG resource if it is demonstrably the same concept; otherwise create a resource with the canonical vocabulary URI where ORKG supports resource URIs.
5. Read the resource back from ORKG and verify its ID, URI, label and type.
6. Add or update the mapping record in this registry in a reviewed pull request.

### ORKG discovery → Vocabulary / Reference Model

1. Record the discovery as a candidate, with its source publication and exact context.
2. Check for an existing concept, synonym, narrower/broader concept, historical term or merely descriptive phrase.
3. Do not mint a URI based only on a term occurrence.
4. If it is a genuine new concept or a material definition/relation change, update the SKOS vocabulary, terminology, source map and any affected documentation through a reviewed pull request.
5. Update the ORKG mapping only after the canonical vocabulary identity is accepted.
6. Preserve provenance and vocabulary version history; never silently repurpose an existing URI.

## Semantic relation policy

The mapping registry is the primary cross-system identity link. Do not add `owl:sameAs`, `skos:exactMatch` or another equivalence assertion automatically. Such a relation may be added only after a separate semantic decision that the two resources have the intended equivalence semantics.

Likewise, ORKG relations such as `addresses`, `has part`, `based on` and `cites` must not be substituted for one another. Each predicate must be resolved by exact label, checked for direction and read back after writing.

The `relation_mappings` array records the direction of each reviewed correspondence. It supports both `parent-to-child` and `child-to-parent` mappings. Current verified mappings include:

- `dcterms:hasPart` → ORKG `P17 has part` (`parent-to-child`).
- `dcterms:isPartOf` → ORKG `P49028 is part of` (`child-to-parent`).
- `skos:narrower` → ORKG `P231048 has subcategory` (`parent-to-child`).

The first two mappings mirror the six-part Semantic Connectome structure in `vocabulary/dio-odi-skos.ttl`. Their ORKG statements have been read-back verified. The mapping records semantic correspondence and direction; it does not assert `owl:equivalentProperty`.

Application Mapping relation types are recorded separately in `application_relation_type_mappings`. These entries map a qualified relation-type concept (for example a SKOS Concept) to an ORKG-local predicate used to materialize that relation in an application graph. They are not canonical Reference Vocabulary properties and must not be interpreted as `owl:equivalentProperty` assertions.

The RAG application mapping defines `map:MayContributeTo` as a SKOS Concept with a non-deterministic meaning. Its ORKG projection is local predicate `P234004 may contribute to`, directed from a RAG process stage to a DIO reconstruction failure mode. All 26 such stage-to-failure statements were read-back verified. The relation expresses a possible contribution under some conditions; it does not state necessary or sufficient causation, entailment, implication, or deterministic production of a failure.

The ORKG-local predicate `P234002 operationalizes` currently connects the DIO concept to the ODI concept. It expresses an authorial interpretation of the applied-discipline / theoretical-meta-layer distinction, but it is not a property in Reference Vocabulary v0.2.3 and is intentionally not listed as a vocabulary relation mapping. It must not be projected into the canonical vocabulary or Zenodo metadata unless that property is added through a reviewed vocabulary change.

The ORKG-local predicate `P234003 formalizes architecture specified in` links the Agentic ER architecture mapping to the source paper whose architecture it formalizes. Its direction is mapping → source paper. It records the distinction already stated in the mapping's own RDF metadata; it is not a property in Reference Vocabulary v0.2.3 and is intentionally not listed as a vocabulary relation mapping. Neither `P234002` nor `P234003` should be projected into the canonical vocabulary or Zenodo metadata without a reviewed vocabulary change.

The ORKG-local predicate `P234004 may contribute to` is the ORKG projection of the application relation-type concept `map:MayContributeTo` in `mappings/rag-pipeline-mapping.ttl`. Its direction is RAG process stage → DIO reconstruction failure mode. Unlike `P234002` and `P234003`, this mapping is recorded under `application_relation_type_mappings`, not `relation_mappings`, because the source is a SKOS Concept describing a relation type rather than an RDF property. It is local to the RAG application mapping and is not part of the canonical DIO/ODI Reference Vocabulary.

## Status semantics

- `candidate`: possible match, not yet accepted as identity.
- `verified`: identity confirmed by human review and successful ORKG read-back.
- `deprecated`: historical mapping retained for traceability; do not use for new writes.
- `rejected`: investigated candidate that is not the same concept.

An absent mapping means **not yet mapped**, not that no ORKG resource exists.

## Change control

Changes to concept definitions and canonical URIs belong in the Reference Vocabulary. Changes to ORKG IDs and verification dates belong in this integration registry. A change affecting both sides should update both in coordinated pull requests, with no production publisher run until both are reviewed.

Never write ORKG production data directly from an unreviewed candidate registry. Production publication or mapping workflows must be triggered deliberately after their target and source metadata are reviewed (for example through a reviewed merge-triggered workflow or an explicit workflow dispatch), and must perform preflight checks, idempotent writes and production read-back verification.
