# ORKG Mapping Registry v0.4.6

**Date:** 2026-12-18  
**Previous registry version:** 0.4.5  
**Reference Vocabulary:** 0.2.3

## Change

Adds two candidate lexical-annotation mappings:

- `skos:scopeNote` → exact URI identity, pending ORKG import.
- `skos:historyNote` → exact URI identity, pending ORKG import.

The current ORKG instance has no predicate with either exact URI. The mapping schema now supports candidate annotations without an ORKG predicate ID, and distinguishes `exact_uri_identity` from `semantic_correspondence`.

## Semantic boundary

These mappings preserve the SKOS properties as distinct annotation properties. They do not claim a new `owl:equivalentProperty` axiom and do not collapse scope notes or history notes into definitions or a generic description field.

## Verification and production state

The exact URI lookups were completed read-only in [schema audit #50211378957](https://github.com/dan-beranek/api-integr-runner/actions/runs/50211378957) and independently in [focused audit #50211859707](https://github.com/dan-beranek/api-integr-runner/actions/runs/50211859707). Both returned zero matching predicates for both URIs. No ORKG production writes were performed. Predicate import, read-back and publication of the 7 scope notes and 3 history notes remain pending separate implementation and explicit production approval.
