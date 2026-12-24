# SCF candidate triage

The candidate-triage layer consolidates observations from the discovery, external-source, operational, and canonical-registry intake workflows. It applies deterministic, auditable rules to decide which observations can be closed from the SCF editorial queue and which need further review.

It is deliberately **not an event generator**. It does not allocate SCF IDs, change the semantic-change feed, update the External Reception Registry, create releases, or deploy the feed.

## Inputs and schedule

The scheduled workflow runs daily at 10:17 UTC, after the three scheduled intake collectors. It downloads up to the latest 20 scheduled artifacts from each daily collector (within the 30-day artifact-retention window), plus up to 20 push-triggered review-intake artifacts. The triage merges repeated candidate identities and keeps the newest candidate state while preserving dates and source observations. This means a lead is not forgotten simply because a search provider does not return it again the next day.

- SCF discovery intake — broad external-web discovery;
- SCF external evidence intake — known registry and publication-source changes;
- SCF operational intake — releases and deployment observations;
- SCF review intake — the most recent tracked source-registry delta, when an artifact exists.

The current External Reception Registry is also read so records marked link-only or partially reviewed remain visible even when a fresh search does not return them. A candidate matching a record already marked reviewed is not reopened; partially reviewed AI summaries and presentations remain derivative support rather than independent adoption signals. If a required intake source is unavailable, the workflow reports the missing artifact as an error rather than interpreting the missing input as an empty queue. Review intake is optional because it runs only when tracked registry files change.

The JSON and Markdown outputs are uploaded as a GitHub Actions artifact for 30 days and the Markdown report is added to the Actions run summary. Historical report errors are retained as provenance; current input report timestamps and scan-completeness fields identify the most recent source state.

## Disposition model

### Automatically classified without an SCF action

These observations are closed from the SCF editorial queue, not deleted from source or discovery history:

- exact sources already cited by an SCF event, unless an updated payload signals a new delta;
- sources already represented in canonical registries;
- author-authored, author-maintained, and known-work distribution traces;
- known-work copies/index pages without evidence of a new independent citation;
- search/results pages, archive intermediaries, generic indexes, unrelated arXiv records, and weak acronym or identity matches;
- successful deployment observations on their own;
- derivative AI summaries, explanations, or presentations when they are only secondary representations of an existing work;
- registry regeneration metadata when only version/date bookkeeping fields changed.

Every automatic disposition retains the candidate ID, source URL, classification, rationale, and recommended handling in the JSON output. Automatic does not mean an SCF event or registry record is written.

### Human review required

The queue is prioritised:

- **High:** a new externally authored work that may represent independent reception; a previously cited source whose payload changed; or an existing External Reception record whose evidence remains only link-level.
- **Medium:** a plausible third-party registry/application listing, a published release whose materiality is not yet established, or a source record that needs completion.
- **Low:** identity-linked or canonical-reference leads whose attribution, independence, or substantive relationship remains uncertain.

The report provides a reason and a concrete next action for each item. It does not infer a citation, adoption, endorsement, implementation, or event date from a search result alone.

## Rules and safety boundaries

- Exact URL and canonical-identifier matches detect existing coverage; they are not treated as complete semantic duplicate detection.
- Discovery class and author attribution from the intake are preserved as signals, not promoted beyond their stated confidence.
- A direct MCP directory record is different from a directory search page, an archive snapshot, a GitHub pull request, or an upstream registry mirror. Only the direct record can be considered a listing candidate, and it still requires verification.
- An update to an already cited source is routed to a delta review; it is not silently discarded as a duplicate.
- A successful deployment is operational evidence, not proof of a material semantic change.
- Diffs to the author's own External Reception curation file are not treated as external events. The current External Reception record state is authoritative: link-only and partially reviewed records are queued once, while reviewed records are not reopened.
- Changes to authoritative works, distributions, application-mappings, and discovery-catalog records remain reviewable. The report exposes changed fields and prioritises record additions/removals because they may affect a publication, distribution, mapping, or public infrastructure state.
- Registry-envelope bookkeeping (version/date/description fields) is closed automatically; unknown source paths remain in the human queue.
- All external-source errors are retained in the report. An incomplete upstream scan is not presented as complete coverage.

The implementation is deterministic Python logic, not an LLM-based semantic decision. Its rules are tested against fixtures and historical intake artifacts. The test suite verifies that SCF and External Reception write policies remain disabled.

## Local test and replay

Run the unit tests:

    python -m unittest discover -s tests -p "test_scf_candidate_triage.py" -v

Replay existing reports by invoking the triage script with the discovery, external, operational, and review JSON report paths, the current External Reception Registry, and an output directory. The generated JSON contains the review queue and all automatic dispositions, so classifications can be audited and rules refined without modifying the canonical feed.
