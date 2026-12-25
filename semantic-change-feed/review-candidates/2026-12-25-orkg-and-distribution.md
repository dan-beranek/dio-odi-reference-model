# SCF review candidates — ORKG and distribution audit (2026-12-25)

> **Review draft only.** This file is not part of the canonical Semantic Change Feed. No event has been appended to events.json, no SCF identifier has been consumed, and no ORKG or Nanopublication Registry data has been changed by this PR. The proposed IDs below are provisional and must be assigned only when an event is approved.

## Why this review exists

The historical candidate triage treated some first-party ORKG work as routine author-corpus activity. That was too broad. In this project, the first-party repository, production read-back evidence, versioned registry, Zenodo archive and public Nanopublication Registry are often the primary sources for material cross-system changes.

The audit separates:
- verified production graph changes;
- verified mappings to resources that already existed in ORKG;
- author-maintained registry changes that did not write to ORKG;
- candidate-only mappings for which production import/read-back is still pending;
- distribution manifestations of existing scholarly works.

## Proposed event candidates

| Candidate | Provisional SCF ID | Event date | Proposed class / operation | Review status |
|---|---:|---|---|---|
| CAND-01 | SCF-2026-074 | 2026-08-17* | Distribution / distributed | Strong; one event for two language editions |
| CAND-02 | SCF-2026-075 | 2026-12-10 | Mapping / synchronized | Strong; production read-back verified |
| CAND-03 | SCF-2026-076 | 2026-12-10 | Mapping / synchronized | Strong; taxonomy graph verified |
| CAND-04 | SCF-2026-077 | 2026-12-15 | Mapping / synchronized | Review; registry reconciliation only |
| CAND-05 | SCF-2026-078 | 2026-12-18 | Conceptual / refined | Strong; vocabulary and ORKG label were updated |
| CAND-06 | SCF-2026-079 | 2026-12-18 | Mapping / synchronized | Strong, but preserve candidate status for R2001008 |
| CAND-07 | SCF-2026-080 | 2026-12-18 | Mapping / introduced | Optional; mapping correspondence recorded, no annotation writes |
| CAND-08 | SCF-2026-081 | 2026-12-20 | Mapping / corrected | Strong; Paper metadata correction read back |
| CAND-09 | SCF-2026-082 | 2026-12-21 | Mapping / synchronized | Strong; predicate mappings and direction verified |
| CAND-10 | SCF-2026-083 | 2026-12-21 | Mapping / synchronized | Strong; 26 RAG statements read back |
| CAND-11 | SCF-2026-084 | 2026-12-22 | Distribution / distributed | Strong; dataset release and nanopublication publication |

\* 17 August is the date printed on both presentation title slides. It is not asserted here as the exact SlideShare upload timestamp.

### CAND-01 — The Crisis of Entity Resolution is distributed as English and Czech presentations

**Proposed event:** SCF-2026-074  
**Date basis to review:** publication_date, with an explicit note that the date is printed on the presentation title slides and is not a verified platform upload timestamp.

Two source-verified SlideShare manifestations are recorded in metadata/distributions.json but are not named by any of the current 73 SCF events:

- English: https://www.slideshare.net/slideshow/the-crisis-of-entity-resolution-in-heterogeneous-ai-environments-data-financial-and-semantic-dimensions/289325700
- Czech: https://www.slideshare.net/slideshow/krize-identifikace-entit-v-heterogennim-prostredi-ai-datove-financni-a-semanticke-dimenze/289325363

Both pages identify the same underlying Crisis of Entity Resolution work; the Czech page links the English edition. Treat them as two language manifestations in one Distribution event, not as two separate scholarly works. The current SCF events 016 and 017 already cover the original paper and the later supplementary visualizations; this candidate adds the missing presentation distribution layer.

Related source:
- Distribution registry: https://github.com/dan-beranek/dio-odi-reference-model/blob/main/metadata/distributions.json
- Existing SCF: https://github.com/dan-beranek/dio-odi-reference-model/blob/main/semantic-change-feed/events.json

### CAND-02 — MVDIO paper and 30 DIO/ODI concept mappings are synchronized into ORKG

**Proposed event:** SCF-2026-075  
**Date basis:** documentation_date / verified_at 2026-12-10.

PR #155 recorded the production result:
- ORKG Paper R2000482 for MVDIO, DOI 10.5281/zenodo.23226205;
- 30 verified concept resources linked to canonical DIO/ODI Vocabulary URIs;
- 12 bibliographic references;
- 53 ORKG statements passed production read-back verification;
- existing Manifest Dataset R2000442 was reused as a distinct based-on target and citation target;
- ORKG mapping registry advanced to 0.2.0.

This is not covered by SCF-2026-070, which is the later DIO-MF mapping to ORKG Paper R2003153.

Evidence:
- PR #155: https://github.com/dan-beranek/dio-odi-reference-model/pull/155
- Registry commit: https://github.com/dan-beranek/dio-odi-reference-model/commit/0771a63a08831317912e878b30353b8a2761fd9b
- ORKG Paper: https://orkg.org/paper/R2000482
- Source publication: https://doi.org/10.5281/zenodo.23226205

### CAND-03 — Reconstruction Failure Modes is materialized as an ORKG taxonomy graph

**Proposed event:** SCF-2026-076  
**Date basis:** documentation_date / verified_at 2026-12-10.

The mapping registry records a verified taxonomy graph:
- root: Reconstruction Failure Mode, ORKG R2000526;
- four branches;
- eight leaf concepts;
- twelve hierarchy edges;
- verified hierarchy predicate P231048 (has subcategory);
- existing MVDIO leaf resources are reused where identities match.

The Taxonomic Note DOI 10.5281/zenodo.23269323 is provenance for the taxonomy, not the taxonomy resource itself. This distinction must remain explicit in the SCF event.

Evidence:
- Registry commit: https://github.com/dan-beranek/dio-odi-reference-model/commit/0ff4b46175bd291ccfb94e1cb521af7d6c1d47c6
- Current taxonomy mapping: https://github.com/dan-beranek/dio-odi-reference-model/blob/main/integrations/orkg/concept-mapping.json
- ORKG root resource: https://orkg.org/resource/R2000526
- Source publication: https://doi.org/10.5281/zenodo.23269323

### CAND-04 — Three existing ORKG concept resources are reconciled into the mapping registry

**Proposed event:** SCF-2026-077  
**Date basis:** documentation_date 2026-12-15.

PR #169 adds three verified concept mappings:
- Ontology of Digital Identity → R2001034;
- Entity Resolution Anomaly → R2000525;
- Semantic Robustness → R2000533.

Important boundary: this was registry reconciliation of existing ORKG resources, not creation or mutation of those resources. The three IDs, labels and canonical URIs were independently checked through a read-only ORKG API workflow. The candidate is therefore about completing the cross-system identity map, not a production graph write.

Evidence:
- PR #169: https://github.com/dan-beranek/dio-odi-reference-model/pull/169
- Registry commit: https://github.com/dan-beranek/dio-odi-reference-model/commit/7b97f1d4c378486619309e8410f44323e29e41f0
- Read-only verification: https://github.com/dan-beranek/api-integr-runner/actions/runs/49428044034

Editorial question: retain this as its own mapping event, or consolidate it with another crosswalk-maintenance event?

### CAND-05 — Reference Vocabulary v0.2.3 establishes Semantic Connectome as the preferred label

**Proposed event:** SCF-2026-078  
**Date basis:** version_publication_date 2026-12-18.

Vocabulary v0.2.3:
- changes the preferred label of the stable concept URI #K6 to Semantic Connectome;
- removes Semantic Connectome from skos:altLabel;
- retains the former designation K6 Semantic Connectome only in skos:historyNote;
- removes obsolete “candidate model” wording from the definition;
- preserves the URI, six dimensions, structural relations and provenance.

The corresponding ORKG resource R2000486 was separately updated from K6 Semantic Connectome to Semantic Connectome; the workflow read the resource back and verified that the canonical URI and identity/metadata fields were preserved.

This is a conceptual/vocabulary refinement, not a new concept or a new six-dimensional model.

Evidence:
- Release notes: https://github.com/dan-beranek/dio-odi-reference-model/blob/main/RELEASE_NOTES_VOCABULARY_v0.2.3.md
- PR #184: https://github.com/dan-beranek/dio-odi-reference-model/pull/184
- ORKG registry commit: https://github.com/dan-beranek/dio-odi-reference-model/commit/b725a4e5a67ea700eb53b93a361807b8cb78802b
- Production read-back: https://github.com/dan-beranek/api-integr-runner/actions/runs/50201367759
- ORKG resource: https://orkg.org/resource/R2000486

### CAND-06 — ORKG publication crosswalk gains version-aware publication mappings

**Proposed event:** SCF-2026-079  
**Date basis:** documentation_date 2026-12-18.

PR #184 advances the registry to 0.4.4 and makes several distinct publication-provenance changes:
- refreshes the Crisis of Entity Resolution mapping for Paper R2000463, aligning its DOI/version metadata with the current v1.1.0 record;
- adds the Taxonomic Note as a verified Paper mapping to R2000524;
- retains the Taxonomic Note DOI separately as provenance for the Reconstruction Failure Modes taxonomy;
- introduces version_history to distinguish work-level concept DOI from version-level DOI;
- records Zenodo 10.5281/zenodo.23580733 / ORKG Paper R2001008 as candidate only.

Do not state or imply that R2001008 is a verified mapping. The candidate status is intentional because its explicit work/version relation had not been established. The Taxonomic Note’s publication Paper and the taxonomy graph are separate resources and separate relationships.

Evidence:
- PR #184: https://github.com/dan-beranek/dio-odi-reference-model/pull/184
- Mapping registry at the PR commit: https://github.com/dan-beranek/dio-odi-reference-model/commit/b725a4e5a67ea700eb53b93a361807b8cb78802b
- Current ORKG Paper R2000463: https://orkg.org/paper/R2000463
- Taxonomic Note Paper R2000524: https://orkg.org/paper/R2000524
- Candidate Paper R2001008: https://orkg.org/paper/R2001008

### CAND-07 — ORKG lexical-annotation correspondence is added for skos:altLabel

**Proposed event:** SCF-2026-080  
**Date basis:** documentation_date 2026-12-18.

Mapping registry v0.4.5 records a typed semantic correspondence:
- source property skos:altLabel;
- ORKG predicate P36018, alternative label;
- projection Resource → Literal (xsd:string);
- correspondence is semantic, not owl:equivalentProperty.

Boundary: the preflight verified predicate semantics and existing concept identities, but explicitly found no matching P36018 statements for DIO, ODI and MVDIO. No ORKG production annotations were created by this registry update. The candidate event, if retained, must describe the introduction of the verified mapping correspondence, not publication of annotation statements.

Evidence:
- Release notes: https://github.com/dan-beranek/dio-odi-reference-model/blob/main/RELEASE_NOTES_ORKG_MAPPING_v0.4.5.md
- Verification workflow: https://github.com/dan-beranek/api-integr-runner/actions/runs/50203531920
- Registry history: https://github.com/dan-beranek/dio-odi-reference-model/commits/main/integrations/orkg/concept-mapping.json

### CAND-08 — The ORKG Conceptual Framework Paper mapping is corrected to Zenodo v1.1

**Proposed event:** SCF-2026-081  
**Date basis:** documentation_date 2026-12-20.

The verified mapping for ORKG Paper R2000437 was corrected:
- current v1.1 DOI: 10.5281/zenodo.23305929;
- earlier v1 DOI: 10.5281/zenodo.21839423;
- previous registry DOI 10.5281/zenodo.21839422 was incorrect;
- ORKG Paper metadata was separately corrected and read-back verified;
- version_history now distinguishes v1 and v1.1.

This candidate records an identifier/provenance correction to an existing Paper, not a new publication. SCF-2026-026 already records publication of v1.1 on 11 October; this candidate covers the later ORKG cross-system correction.

Evidence:
- Registry commit: https://github.com/dan-beranek/dio-odi-reference-model/commit/9578ba04b469f7ab7b8c3000cb0d6fc15e72aa1a
- ORKG Paper: https://orkg.org/paper/R2000437
- Canonical Zenodo v1.1 record: https://zenodo.org/records/23305929
- Earlier Zenodo v1 record: https://zenodo.org/records/21839423

### CAND-09 — ORKG predicate mappings preserve Semantic Connectome partonomy

**Proposed event:** SCF-2026-082  
**Date basis:** documentation_date / verified_at 2026-12-21.

The registry records direction-preserving mappings:
- dcterms:hasPart → ORKG P17 has part, parent-to-child;
- dcterms:isPartOf → ORKG P49028 is part of, child-to-parent;
- skos:narrower → ORKG P231048 has subcategory, parent-to-child.

The hasPart and isPartOf edges for the six Semantic Connectome dimensions were read-back verified. The taxonomy hierarchy mapping is kept distinct from these partonomy links. The crosswalk records semantic correspondence and direction; it does not assert owl:equivalentProperty.

Evidence:
- Registry commit: https://github.com/dan-beranek/dio-odi-reference-model/commit/74aaa899189380f5a34060ed1f1635db62dd3fef
- Integration policy and current mapping: https://github.com/dan-beranek/dio-odi-reference-model/blob/main/integrations/orkg/README.md
- Current ORKG mapping registry: https://github.com/dan-beranek/dio-odi-reference-model/blob/main/integrations/orkg/concept-mapping.json

### CAND-10 — The RAG application relation is projected into ORKG as may contribute to

**Proposed event:** SCF-2026-083  
**Date basis:** documentation_date / verified_at 2026-12-21.

The DIO/ODI application relation type map:MayContributeTo is projected to ORKG-local predicate P234004, may contribute to:
- source: RAG process stage;
- target: DIO Reconstruction Failure Mode;
- all 26 source-to-target statements passed production read-back verification;
- the relation is non-deterministic and explicitly does not mean causes, entails, implies, necessarily produces or equivalence.

The final registry correctly places this entry in application_relation_type_mappings. It is not a canonical DIO/ODI Reference Vocabulary property and must not be described as one.

Evidence:
- Mapping commit: https://github.com/dan-beranek/dio-odi-reference-model/commit/1e50d818971e67736c7b0591269a4c4cbfa176b0
- Final typed registry commit: https://github.com/dan-beranek/dio-odi-reference-model/commit/232584045f9850c2a965e6d8b6c9a6cc8d362803
- ORKG resource: https://orkg.org/resource/R2005099
- RAG mapping source: https://github.com/dan-beranek/dio-odi-reference-model/blob/main/mappings/rag-pipeline-mapping.ttl

### CAND-11 — ORKG interoperability export v2.0.0 is published as a nanopublication dataset

**Proposed event:** SCF-2026-084  
**Date basis:** archive_publication_date 2026-12-22, with the Nanopublication Registry publication also dated 22 December.

This is the principal distribution milestone:
- dedicated repository: https://github.com/dan-beranek/dio-odi-orkg-interoperability
- GitHub release v2.0.0: https://github.com/dan-beranek/dio-odi-orkg-interoperability/releases/tag/v2.0.0
- version DOI: https://doi.org/10.5281/zenodo.25531079
- Concept DOI: https://doi.org/10.5281/zenodo.25531078
- public Nanopublication Registry dataset root: https://registry.knowledgepixels.com/np/RAogKyqtOaCk8q-gKTZ2gGWC3He4Q_RgVuAWz0vJbutvs
- resource parent: https://registry.knowledgepixels.com/np/RA2wy71rU7U62D6vggAQH5EEijfELnO0gjLCRt6YKDMEs

Published inventory:
- dataset root lists 186 hasPart items: 179 main components, 6 supporting shards and 1 resource-parent nanopublication;
- five publication templates are separate registry infrastructure dependencies;
- including five templates, 185 components, resource parent and dataset root, the production publication sequence comprises 192 nanopublications;
- the 186 hasPart items were individually retrieved from the production registry: 186/186 passed HTTP availability and basic content checks, with zero failed retrievals;
- the HTTP availability audit is not a fresh cryptographic verification of all retrieved representations. The publication workflow separately checked local signatures and Trusty URIs before submission.

**Important snapshot boundary:** v2.0.0 identifies mapping registry version 0.4.6 and Reference Vocabulary 0.2.3. The ORKG mapping registry later advanced through 0.4.7–0.4.10 (20–21 December). Do not describe the v2.0.0 dataset as if it already contains those later mapping changes.

Evidence:
- Repository README: https://github.com/dan-beranek/dio-odi-orkg-interoperability
- Release notes: https://github.com/dan-beranek/dio-odi-orkg-interoperability/blob/main/releases/v2.0.0/README.md
- GitHub release: https://github.com/dan-beranek/dio-odi-orkg-interoperability/releases/tag/v2.0.0
- Zenodo version record: https://doi.org/10.5281/zenodo.25531079
- Registry dataset root: https://registry.knowledgepixels.com/np/RAogKyqtOaCk8q-gKTZ2gGWC3He4Q_RgVuAWz0vJbutvs

## Registry changes reviewed but not proposed as production graph events yet

### ORKG mapping registry v0.4.6: scopeNote and historyNote

The registry added candidate mappings for skos:scopeNote and skos:historyNote based on exact URI identity. The ORKG instance did not yet contain predicates with those exact URIs; both read-only audits returned no matching predicates. No import, production write or read-back exists for these mappings. They should remain a review note, not be described as deployed mappings or graph events.

Evidence:
- v0.4.6 notes: https://github.com/dan-beranek/dio-odi-reference-model/blob/main/RELEASE_NOTES_ORKG_MAPPING_v0.4.6.md
- Schema audit: https://github.com/dan-beranek/api-integr-runner/actions/runs/50211378957
- Focused audit: https://github.com/dan-beranek/api-integr-runner/actions/runs/50211859707

### Current mapping registry v0.4.10

The current registry contains:
- 40 concept mappings;
- 7 publication mappings;
- 3 relation mappings;
- 1 taxonomy mapping;
- 3 annotation mappings;
- 1 application relation-type mapping.

The 0.4.7–0.4.10 changes are represented by CAND-08 to CAND-10 above. The dataset export v2.0.0 remains a distinct, earlier snapshot at 0.4.6.

Current registry:
https://github.com/dan-beranek/dio-odi-reference-model/blob/main/integrations/orkg/concept-mapping.json

## Existing work that should not be duplicated

### DIO Measurement Methodology paper

The paper “From Metric Values to Configurations: A Multi-Metric Methodology for Observing Digital Identity Representations within Digital Identity Optimization (DIO)” is already represented by:
- SCF-2026-069 — v0.1.0 publication on Zenodo, including first-party HTML representations and accompanying software source;
- SCF-2026-070 — verified ORKG Paper R2003153, Contribution R2003155 and Methodology resource R2003156;
- SCF-2026-071 — Figshare and ResearchGate DOI identifiers synchronized into ORKG;
- SCF-2026-072 — v0.1.1 publication;
- SCF-2026-073 — Figshare v2-specific DOI correction.

No further event is proposed for the paper's existence or the first-party overview/full-text HTML. A future event would need to document a distinct new version or material graph change.

## Editorial decisions for review

1. Keep all eleven candidates separate, or consolidate related registry-only mapping changes (CAND-04, CAND-06, CAND-07 and CAND-08) into fewer events?
2. Should CAND-04 (three existing-resource mappings) be a feed event despite no ORKG writes, or remain registry maintenance?
3. Should CAND-07 be included when P36018 semantic correspondence is verified but the corresponding DIO/ODI annotation statements were not written?
4. Is the SlideShare deck title-slide date sufficient for 17 August as event date, or should the feed use a later documentation date while retaining 17 August as the document date?
5. Keep CAND-09 and CAND-10 as distinct events: the former maps core partonomy, the latter maps a non-normative RAG application relation type.
6. Treat CAND-11 as one Distribution event covering repository, Zenodo archive and public nanopublication dataset, rather than separate events for each transport/archive layer.

## Production boundary

The current canonical feed remains unchanged at 73 events (latest: SCF-2026-073). This review package proposes no automatic writes to events.json and no production publication. When the editorial decisions are settled, approved candidates can be converted into schema-validated event records, appended to events.json, and the HTML projection regenerated from that canonical file.
