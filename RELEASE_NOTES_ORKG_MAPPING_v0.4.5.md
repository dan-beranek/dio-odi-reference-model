# ORKG Mapping Registry v0.4.5

**Date:** 2026-12-18  
**Previous registry version:** 0.4.4  
**Reference Vocabulary:** 0.2.3

## Change

Adds a typed lexical-annotation mapping for:

- Source property: `skos:altLabel`
- ORKG predicate: `P36018 – alternative label`
- Projection: Resource → Literal (`xsd:string`)
- Language handling: the canonical SKOS source retains `@en`; ORKG receives the English lexical value as `xsd:string`, consistent with the current ORKG Literal model and the DIO/ODI English-only projection policy.

## Verification basis

The mapping is recorded as a verified **semantic correspondence**, not as a formal `owl:equivalentProperty` assertion. Its evidence includes the reviewed predicate description, a six-statement usage sample, the ORKG predicate catalogue, the SKOS definition, and the authenticated read-only preflight in api-integr-runner workflow run [50203531920](https://github.com/dan-beranek/api-integr-runner/actions/runs/50203531920).

The preflight verified all 40 canonical concept Resource identities. It found no existing matching Literal or `P36018` Statement for the three canonical values DIO, ODI, and MVDIO. It performed no writes.

## Explicit scope limits

This mapping applies only to alternative lexical labels, including abbreviations and shortened forms. It does not map `skos:scopeNote` or `skos:historyNote`. The former designation “K6 Semantic Connectome” remains historical context, not an alternative label. No ORKG production annotations were created by this registry update.
