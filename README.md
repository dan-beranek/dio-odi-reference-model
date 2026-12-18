# DIO/ODI Reference Model

**Current archived Reference Model release:** v0.9.0 — https://doi.org/10.5281/zenodo.24085589
**Previous archived Reference Model release:** v0.8.0 — https://doi.org/10.5281/zenodo.24056601
**Live Reference Vocabulary:** v0.2.3
**Vocabulary included in archived v0.9.0:** 0.2.2

**Author:** Daniel Beránek (ORCID: 0009-0004-0050-0264)  
**Affiliation:** Independent Researcher, Brno, Czech Republic  
**Contact:** dan@danielberanek.cz

## Purpose

This repository provides the DIO/ODI Reference Model, centered on a machine-readable reference vocabulary derived from the published DIO/ODI corpus and extended by explicitly separated application mappings.

It does not replace the papers and does not claim to be a completed formal ontology. It provides a stable semantic layer in which machines and humans can identify DIO/ODI concepts, retrieve concise definitions, inspect conceptual hierarchy and relatedness, and trace concepts back to source publications.

The repository intentionally begins with **SKOS**. A future OWL layer should add stronger axioms only where the published corpus and subsequent review justify them.

## Site entry point and information architecture

The public site root, [vocab.danielberanek.cz](https://vocab.danielberanek.cz/), is the top-level overview of the Reference Model site. The [Reference Vocabulary page](https://vocab.danielberanek.cz/dio-odi/) is a distinct child resource identifying the canonical SKOS ConceptScheme; it is not the site's homepage. [Application Mappings](https://vocab.danielberanek.cz/mappings/) form a derived, non-normative layer. The [Corpus Metadata frontend](https://vocab.danielberanek.cz/metadata/) provides a human-readable entry point to the operational registry and its machine-readable records; the [technical registry documentation](https://vocab.danielberanek.cz/metadata/README.md) describes its workflow and governance rules. The wider Manifest and publication corpus is presented separately on the [DIO/ODI Hub](https://danielberanek.cz/manifest-dio/).

The [Research Genealogy frontend](https://vocab.danielberanek.cz/research-genealogy/) presents a navigable view of research objects, exploratory processes, thematic clusters, outputs, archive observations, and provenance leads. Its [canonical registry](https://vocab.danielberanek.cz/metadata/research-genealogy.json), [JSON Schema](https://vocab.danielberanek.cz/metadata/research-genealogy.schema.json), and [technical guide](https://vocab.danielberanek.cz/docs/research-genealogy.md) preserve the machine-readable record and curation conventions. The genealogy distinguishes underlying output identity, publication manifestations, and archive captures; uncertain equivalences remain explicit candidates. The separate [Genealogical Foundations of DIO/ODI](https://vocab.danielberanek.cz/research-genealogy/foundations/) provides the interpretive narrative connecting the historical, professional, intellectual, and methodological foundations represented in the registry.

The [Semantic Change Feed](https://vocab.danielberanek.cz/semantic-change-feed/) records documented semantic, structural, provenance, mapping, deployment, and artifact-state changes across the reference system. Its event registry is append-only and separate from the current component authorities. Archived Reference Model releases retain the feed and schema versions included in each immutable package. The live feed advances independently, recording later SPARQL, archive-reconciliation, MCP, external registry, and Agentic ER product-publication milestones. These are live maintenance updates only: archived packages remain immutable and no new Reference Model release is created. SCF is a Reference Model component, not a separately DOI-identified work.

The live Reference Vocabulary is v0.2.3. The current archived Reference Model package is v0.9.0 (https://doi.org/10.5281/zenodo.24085589); its predecessor is v0.8.0 (https://doi.org/10.5281/zenodo.24056601).

## Project website identity and H1 guidance

For maintainers of project, product, research, and application landing pages, see the [Project Landing-Page Identity and H1 Guidance](docs/project-landing-page-identity-and-h1-guidance.md). It treats the presence of a recognisable focal identity in the primary H1 as an editorial principle, not as a rule that the H1 must exactly equal an entity name. It separates deterministic source-to-output validation from semantic review and explicitly avoids imposing the homepage convention on child resources or individual reports.

This is operational implementation guidance for project websites. It does not modify the canonical Reference Vocabulary, introduce a new ontology axiom, or make every site's metadata fields interchangeable.

## External research-graph integration

The [ORKG integration registry](integrations/orkg/README.md) maintains reviewed mappings between canonical DIO/ODI concept URIs and ORKG resources. The registry separates concept mappings from publication-resource mappings and records verification status and provenance. The Reference Vocabulary remains authoritative for concept identity; ORKG remains authoritative for ORKG resource identifiers and research-graph statements. New concepts discovered through ORKG work return to the Reference Vocabulary only after semantic review.

## Agent-facing MCP distribution

The Reference Model is also exposed through a separate public, stateless, read-only Model Context Protocol server. **DIO/ODI MCP v0.1.6** Public, stateless, read-only MCP distribution exposing the DIO/ODI Reference Model, canonical SKOS vocabulary, selected Agentic ER and Policy-as-Code mappings, and read-only ORKG publication-graph access. Latest archived software release and last successfully deployed Worker version: v0.1.6 (2026-12-10), DOI 10.5281/zenodo.25073686; the last successful deployment exposed 12 tools. The Official MCP Registry still advertises v0.1.5 as active/latest (observed 2026-12-15); this is a separate registry record and has not yet been updated. Earlier archived releases: v0.1.5 (10.5281/zenodo.24883911) and v0.1.1 (10.5281/zenodo.24123229).

- MCP endpoint: https://mcp.danielberanek.cz/mcp
- Health endpoint: https://mcp.danielberanek.cz/healthz
- Source repository: https://github.com/dan-beranek/dio-odi-mcp
- Version DOI (v0.1.6): https://doi.org/10.5281/zenodo.25073686
- Concept DOI (all versions): https://doi.org/10.5281/zenodo.24123228

The MCP server is a separate derived software distribution. It does not alter the canonical vocabulary or the immutable Reference Model v0.9.0 archive.

## Related Agentic ER planning product

Agentic Entity Resolution Guardrail Planner is a separate published design-time Agent Skill. It prepares reviewable engineering plans for identity-changing operations; it does not execute mutations, authorize production writes, or deploy a runtime guard.

- Agensi listing: https://www.agensi.io/r/DANIELBERANEK?to=/skills/agentic-entity-resolution-guardrail-planner
- Product source repository: https://github.com/dan-beranek/agentic-entity-resolution-guardrail-planner
## Concept map

The current Reconstruction Failure Mode taxonomy is non-exclusive and multi-level. Dashed relations mark related concepts that are deliberately kept outside, or distinct from, the taxonomic hierarchy.

```mermaid
flowchart TD
    RFM["Reconstruction Failure Modes"]
    RRF["Referential Reconstruction Failures"]
    SCF["Semantic Coherence Failures"]
    TRF["Temporal Reconstruction Failures"]
    CAF["Contextual Adequacy Failures"]

    RFM --> RRF
    RFM --> SCF
    RFM --> TRF
    RFM --> CAF

    RRF --> ES["Entity Substitution"]
    RRF --> MF["Merge Failure"]
    RRF --> SF["Split Failure"]
    RRF --> EO["Entity Omission"]

    SCF --> SFR["Semantic Fragmentation"]
    TRF --> TD["Temporal Discontinuity"]
    TRF --> TM["Temporal Misalignment"]
    CAF --> CD["Contextual Displacement"]

    IC["Identity Collapse\nphenomenon-level concept"]
    SV["Semantic Vulnerability\nrobustness-related property"]
    SR["Semantic Robustness"]
    RC["Reconstruction Capture"]

    ES -. related .-> IC
    SV -. related .-> SR
    SV -. related .-> RC
    SF -. related, not equivalent .-> SFR

    classDef outside stroke-dasharray: 5 5;
    class IC,SV,SR,RC outside;
```

The standalone Mermaid source is available in `docs/concept-map.mmd`.

## Why this exists

The DIO/ODI corpus is distributed across a manifesto, conceptual papers, revisions, and taxonomic notes. Free text preserves argument, nuance, genealogy, and uncertainty, but a machine must reconstruct the conceptual system from those distributed texts.

This reference model adds an explicit semantic layer above the corpus:

- concepts have stable identifiers;
- current definitions are explicit;
- broader/narrower relations are machine-readable;
- concepts that should not be conflated are structurally separated;
- historical revisions can be recorded without silently rewriting earlier publications;
- every concept can point back to its source.

In that sense, the artifact applies a core DIO principle to DIO itself: the conceptual identity of the discipline should be reconstructable from explicit, distributed, provenance-aware representations rather than inferred anew from prose every time.

## Canonical namespace

`https://vocab.danielberanek.cz/dio-odi/#`

Example concept URI:

`https://vocab.danielberanek.cz/dio-odi/#SemanticFragmentation`

The namespace is owned by the author and is intended to remain stable independently of the repository host.

## Vocabulary and source repository

- **Vocabulary:** https://vocab.danielberanek.cz/dio-odi/
- **DIO/ODI Reference Model Concept DOI (all model versions):** https://doi.org/10.5281/zenodo.23272897
- **Reference Model & Source Repository:** https://github.com/dan-beranek/dio-odi-reference-model/

## Files

- `vocabulary/dio-odi-skos.ttl` — canonical SKOS/RDF vocabulary
- `vocabulary/dio-odi.jsonld` — JSON-LD serialization
- `vocabulary/dio-odi-dcat.ttl` — DCAT 3 dataset and distribution metadata for the canonical vocabulary
- `docs/terminology.md` — human-readable vocabulary
- `docs/source-map.md` — concept-to-source provenance
- `docs/concept-map.mmd` — Mermaid overview
- `examples/queries.rq` — canonical SPARQL query examples (W3C-recommended `.rq` extension; `application/sparql-query`).
- `examples/queries.sparql` — legacy compatibility copy; use the `.rq` endpoint for canonical access.
- `mappings/index.html` — public index of derived Application Mappings
- `mappings/rag-pipeline-mapping.md` — source for Application Mapping: DIO Reconstruction Failure Modes × RAG Pipeline
- `mappings/rag-pipeline-mapping.jsonld` — machine-readable RAG mapping representation (introduced in Reference Model v0.3.1)
- `mappings/rag-pipeline-mapping.ttl` — Turtle RDF with qualified RAG mapping assertions (introduced in Reference Model v0.3.1)
- `mappings/rag-pipeline/index.html` — human-readable RAG mapping frontend
- `mappings/hem-dio-mapping.md` — source for Application Mapping: HEM Heterogeneity Taxonomy × DIO Reconstruction Consequences
- `mappings/hem-dio-mapping.jsonld` — machine-readable metadata and mapping items for the HEM × DIO mapping
- `mappings/hem-dio-mapping.ttl` — Turtle RDF with qualified HEM × DIO mapping assertions (introduced in Reference Model v0.3.1)
- `mappings/hem-dio/index.html` — human-readable HEM × DIO mapping frontend
- `mappings/hem-dio/bridge.svg` — conceptual bridge diagram
- `mappings/commit-boundary-policy-mapping.md` — source for Application Mapping: DIO/ODI Commit-Boundary Contract × Policy-as-Code Authorization
- `mappings/commit-boundary-policy-mapping.jsonld` — machine-readable metadata and mapping items
- `mappings/commit-boundary-policy-mapping.ttl` — Turtle RDF with qualified commit-boundary mapping assertions
- `mappings/commit-boundary-policy/index.html` — human-readable Policy-as-Code mapping frontend
- `mappings/agentic-er-commit-boundary-architecture-mapping.md` — source for the live DIO/ODI-informed Agentic ER commit-boundary architecture mapping (version 0.3.1; provenance-only synchronization to arXiv v2); version 0.3.0 remains included in archived Reference Model v0.6.0
- `mappings/agentic-er-commit-boundary-architecture-mapping.jsonld` — JSON-LD with local architecture concepts and qualified relation assertions
- `mappings/agentic-er-commit-boundary-architecture-mapping.ttl` — Turtle RDF serialization of the qualified architecture assertions
- `mappings/agentic-er-architecture/index.html` and `architecture.svg` — human-readable architecture mapping frontend and diagram
- `mappings/` — derived application layer, deliberately separate from the canonical vocabulary
- `CITATION.cff` — repository citation metadata
- `codemeta.json` — generated CodeMeta 4.0 JSON-LD metadata for software discovery
- `.zenodo.json` — Zenodo-specific metadata projection for future Reference Model releases
- `metadata/works.json` — canonical operational registry of DIO/ODI works and Reference Model releases
- `metadata/relations.json` — directed inter-work relation graph
- `metadata/references.json` — canonical bibliographic references
- `metadata/distributions.json` — external distribution and supplementary representations with typed relations
- `metadata/keywords.json` — canonical ordered keyword grammar (C0–C6), work profiles, resolved keyword sequences, and non-export aliases
- `metadata/application-mappings.json` — canonical descriptive and release metadata for derived Application Mappings
- `metadata/application-mappings.schema.json` — validation schema for the Application Mappings metadata registry
- `metadata/research-genealogy.json` — structured research-object, process, milestone, and exploratory-artefact genealogy
- `metadata/research-genealogy.schema.json` — JSON Schema for the Research Genealogy Registry
- `docs/research-genealogy.md` — human-readable research genealogy and SlideShare curation guide
- `metadata/README.md` — metadata-registry workflow and relation discipline
- `semantic-change-feed/index.html` — human-readable Semantic Change Feed frontend
- `semantic-change-feed/events.json` — append-only event registry
- `semantic-change-feed/schema.json` — JSON Schema for the feed and event records
- `semantic-change-feed/README.md` — SCF model, temporal discipline, and correction policy
- `scripts/generate_projections.py` — regenerates HTML, JSON-LD, RDF/Turtle, CodeMeta, citation/archive metadata, and selected discovery metadata from canonical JSON registries
- `external-reception/index.html` and `metadata/external-reception.ttl` — generated projections of `metadata/external-reception.json`

## Derived application mappings

These mappings are not part of the canonical vocabulary. They project vocabulary concepts into external domains without changing their definitions, hierarchy, or relations.

Public index: https://vocab.danielberanek.cz/mappings/

- [Application Mapping: DIO Reconstruction Failure Modes × RAG Pipeline](https://vocab.danielberanek.cz/mappings/rag-pipeline/) — a derived diagnostic mapping from the current DIO failure taxonomy to generic RAG pipeline loci, mechanisms, observable symptoms, and hypothetical incidents. The live page includes an iterative/hypothesis-conditioned evidence-acquisition extension added on 2026-10-25 and linked to the scope boundary discussed in [Constraining the Commit Boundary, arXiv v2](https://arxiv.org/abs/2610.37407v2); the paper's earlier Zenodo version 1 record remains available at https://zenodo.org/records/23580733 (published 2026-10-22). The base mapping was introduced and archived in v0.2.0 and retained in later v0.3.x releases; the extension was first included in archived v0.4.0 and carried forward in archived v0.5.0 and v0.6.0; it is also present in archived v0.7.0, v0.8.0, and v0.9.0 (https://doi.org/10.5281/zenodo.24085589).
- [Application Mapping: HEM Heterogeneity Taxonomy × DIO Reconstruction Consequences](https://vocab.danielberanek.cz/mappings/hem-dio/) — uses the Heterogeneous Entity Matching taxonomy as an external analytical axis for examining how heterogeneous input conditions may contribute to DIO reconstruction failures or increase Semantic Vulnerability. HEM source: https://doi.org/10.1016/j.datak.2026.102575

- [Application Mapping: DIO/ODI Commit-Boundary Contract × Policy-as-Code Authorization](https://vocab.danielberanek.cz/mappings/commit-boundary-policy/) — maps published commit-boundary authorization obligations to Policy-as-Code capabilities and explicit integration gaps, using OPA/Rego and Cedar as reference points. Added to the source tree on 2026-10-25 and first included in archived Reference Model v0.4.0: https://doi.org/10.5281/zenodo.23632619; carried forward in v0.5.0: https://doi.org/10.5281/zenodo.23643845; v0.6.0: https://doi.org/10.5281/zenodo.23966487; carried forward in archived v0.7.0 and v0.8.0; current archived v0.9.0: https://doi.org/10.5281/zenodo.24085589.

- [Application Mapping: DIO/ODI-Informed Agentic ER Commit-Boundary Architecture](https://vocab.danielberanek.cz/mappings/agentic-er-architecture/) — part of one coordinated research artefact with *Constraining the Commit Boundary*, now publicly available as [arXiv v2](https://arxiv.org/abs/2610.37407v2): the paper specifies the architecture; the mapping formalizes its internal conceptual and functional relations, with Markdown, JSON-LD, and Turtle/RDF representations. The live mapping is v0.3.1, a provenance-only synchronization first included in archived Reference Model v0.7.0: https://doi.org/10.5281/zenodo.24020300; carried forward in v0.8.0 and current v0.9.0: https://doi.org/10.5281/zenodo.24085589; v0.3.0 remains the version included in archived Reference Model v0.6.0: https://doi.org/10.5281/zenodo.23966487. It is a non-normative derived layer and does not modify the canonical vocabulary.

The HEM × DIO mapping was introduced in **Reference Model v0.3.0**, included in archived v0.3.2, and carried forward in archived v0.4.0, v0.5.0, v0.6.0, v0.7.0, v0.8.0, and v0.9.0. The archived v0.4.0 package contains Reference Vocabulary v0.1.0. The archived v0.5.0 snapshot incorporates live Reference Vocabulary v0.2.0, including the new plural Identity-Preserving Constraints concept and a historical note on the retained singular entry. Earlier uses of the singular URI are not retroactively migrated, and no semantic relation between the two concepts is asserted. The snapshot carries forward the Commit-Boundary × Policy-as-Code mapping and the iterative/hypothesis-conditioned RAG extension. Archived v0.7.0 incorporates Reference Vocabulary v0.2.1, a metadata-only update to v0.2.0.

## Primary sources

1. Beránek, D. (2026). *Manifest of Digital Identity Optimization (DIO) and Ontology of Digital Identity (ODI): Canonical Multilingual Edition* (v1). Zenodo. https://doi.org/10.5281/zenodo.21610934
2. Beránek, D. (2026). *Manifesto of Digital Identity Optimization (DIO) and the Ontology of Digital Identity (ODI)* (v2, living web edition). https://danielberanek.cz/manifesto-of-digital-identity-optimization-dio-and-ontology-of-digital-identity-odi/
3. Beránek, D. (2026). *Digital Identity Optimization (DIO): A Conceptual Framework for Entity-Based Visibility in the Age of AI-Mediated Search* (v1.1.0). Zenodo. https://doi.org/10.5281/zenodo.23305929
4. Beránek, D. (2026). *The Crisis of Entity Resolution in Heterogeneous AI Environments: Data, Financial, and Semantic Dimensions* (v1.1.0; supplementary visualizations). Zenodo. https://doi.org/10.5281/zenodo.22416026 — adds four standalone conceptual visualizations (Identity Collapse, Semantic Fragmentation, Temporal Discontinuity, and Semantic Vulnerability); the primary PDF remains unchanged.
5. Beránek, D. (2026). *Minimum Viable Digital Identity Optimization (DIO): From Adversarial Reduction to the Semantic Field Dynamics of Digital Identity*. Zenodo. https://doi.org/10.5281/zenodo.23226205
6. Beránek, D. (2026). *From Entity Resolution Anomalies to Reconstruction Failure Modes: A Taxonomic Note Following Minimum Viable DIO*. Zenodo. https://doi.org/10.5281/zenodo.23269323
7. Beránek, D. (2026, 5 November). *Constraining the Commit Boundary: A DIO/ODI-Informed Authorization Guardrail for Agentic Entity Resolution* [Preprint, version 2]. arXiv. https://arxiv.org/abs/2610.37407v2. Concept DOI: https://doi.org/10.48550/arXiv.2610.37407. Earlier Zenodo version 1 record: https://zenodo.org/records/23580733
8. Beránek, D. (2026). *From Metric Values to Configurations: A Multi-Metric Methodology for Observing Digital Identity Representations within Digital Identity Optimization (DIO)* (v0.1.0). Zenodo. https://doi.org/10.5281/zenodo.25141904

## Epistemic rule

**The reference model must not silently strengthen the theory.**

In particular:

- Identity Collapse is not defined as a sum, superclass, consequence, or cause of the current Reconstruction Failure Modes.
- Semantic Vulnerability is not classified as a Reconstruction Failure Mode.
- The Semantic Connectome is represented as a finer-grained candidate model, not as a logical consequence of MVDIO.

## Citation and archival release

**Current archived release:** DIO/ODI Reference Model v0.9.0 — https://doi.org/10.5281/zenodo.24085589

**Previous archived release:** DIO/ODI Reference Model v0.8.0 — https://doi.org/10.5281/zenodo.24056601

**Earlier archived release:** DIO/ODI Reference Model v0.7.0 — https://doi.org/10.5281/zenodo.24020300

**Earlier archived release:** DIO/ODI Reference Model v0.6.0 — https://doi.org/10.5281/zenodo.23966487

**Earlier archived release:** DIO/ODI Reference Model v0.5.0 — https://doi.org/10.5281/zenodo.23643845

**Earlier archived release:** DIO/ODI Reference Model v0.4.0 — https://doi.org/10.5281/zenodo.23632619

**Earlier archived release:** DIO/ODI Reference Model v0.3.2 — https://doi.org/10.5281/zenodo.23300703

**Earlier archived release:** DIO/ODI Reference Model v0.3.1 — https://doi.org/10.5281/zenodo.23290683

**Earlier archived release:** DIO/ODI Reference Model v0.3.0 — https://doi.org/10.5281/zenodo.23289615

**Earlier archived release:** DIO/ODI Reference Model v0.2.0 — https://doi.org/10.5281/zenodo.23282752

**Earlier archived release:** DIO/ODI Reference Model v0.1.0 — https://doi.org/10.5281/zenodo.23272898

A Reference Model release DOI identifies the versioned repository package. It is not asserted as the source of every vocabulary concept; concept provenance remains attached to the underlying DIO/ODI publications.

Historical metadata states are not silently erased to create an artificially clean lineage. When an error is identified, the current canonical representation is corrected transparently while archived states remain identifiable as part of the provenance and temporal continuity of the artifact.

## License

The reference vocabulary and repository documentation are licensed under **Creative Commons Attribution 4.0 International (CC BY 4.0)**. See `LICENSE.md`.

## Repository

https://github.com/dan-beranek/dio-odi-reference-model
