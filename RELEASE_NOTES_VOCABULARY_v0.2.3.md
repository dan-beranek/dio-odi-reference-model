# DIO/ODI Reference Vocabulary v0.2.3

**Release date:** 2026-12-18  
**Release type:** Preferred-label and semantic metadata correction  
**Previous vocabulary version:** v0.2.2  
**Parent DIO/ODI Reference Model Concept DOI:** https://doi.org/10.5281/zenodo.23272897

## Scope

Version 0.2.3 establishes **Semantic Connectome** as the preferred public designation for the six-dimension model. The former editorial designation **K6 Semantic Connectome** is historical context, not a current preferred or alternative label.

## Changes

- Changes the preferred label of the existing concept `#K6` to **Semantic Connectome**.
- Removes **Semantic Connectome** from `skos:altLabel`; it is now the `skos:prefLabel`.
- Records the former designation in `skos:historyNote`, without promoting it as a searchable synonym.
- Removes the obsolete “candidate model” wording from the concept definition.
- Preserves the existing concept URI, six dimension concepts, `hasPart` structure, related-concept links, and source provenance.
- Updates the ORKG mapping registry to the canonical label and records the K6 mapping as `verified` after the separately approved live ORKG label update and successful read-back verification (api-integr-runner workflow run `50201367759`).
- Synchronizes Turtle, JSON-LD, DCAT metadata, the public vocabulary page, and release metadata.

## Identifier and ORKG boundary

The stable concept URI remains:

`https://vocab.danielberanek.cz/dio-odi/#K6`

The local identifier is retained for referential continuity; it is not the public concept label. The corresponding ORKG Resource is `R2000486`. Its label was separately updated from `K6 Semantic Connectome` to `Semantic Connectome` after explicit approval. The production workflow read the resource back and verified the new label together with preservation of its canonical URI and identity/metadata fields. The mapping is therefore recorded as `verified` (`verified_at: 2026-12-18`).

## Preservation statement

No concept URI or dimension URI is changed. The six-dimensional structure and its existing semantic relations remain intact. The former designation is retained only as historical editorial context, not as an alternative label.