# Ecosyste.ms discovery integration

Ecosyste.ms is integrated as a separate structured-data source for DIO/ODI discovery. The integration uses two complementary APIs and exposes the upstream MCP server for interactive local use.

## Source surfaces

- Science API: software lookup by exact name, DOI, repository URL, homepage URL, and PURL; substring search over software names; scientific-project metadata; external identifiers; Software Heritage observations; and structured search seeds.
- Science Search Seeds: project/package names and identifiers with source provenance and typed relations. The normal scheduled run uses bounded identifier lookups. A separate opt-in full scan paginates the live seed catalogue and retains only DIO/ODI identity matches; it does not save the full catalogue.
- Papers API: maps paper DOIs to software projects mentioned in those papers and software projects to papers that mention them. This provides two directions: software context in canonical DIO/ODI papers, and potential external papers that mention the DIO/ODI software repositories.
- Science MCP: 15 local, read-only MCP tools for interactive lookups, project context, identifiers, archive evidence, packages, dependencies, and research-organization relationships. It communicates over stdio; GitHub Actions therefore call the REST APIs directly.

## Automated operation

The daily workflow is .github/workflows/ecosyste-ms-discovery.yml. It produces a short-lived GitHub Actions artifact and workflow summary. It does not write to the External Reception Registry, metadata/works.json, metadata/distributions.json, or the SCF event feed.

The optional full seed scan is available through the workflow dispatch input. It walks the live /projects/search_seeds pages (100 projects per page) and keeps only records matching a strong DIO/ODI identity signal or a canonical repository URL. The live catalogue can change during pagination; it is not a frozen snapshot.

The output has three distinct views:

1. identity-matched Science projects, including source-backed project identifiers and archive observations;
2. papers that mention a matched DIO/ODI software project, which become external-reception review candidates;
3. software projects mentioned by the canonical DIO/ODI papers, retained as research-context links rather than DIO/ODI reception claims.

The two Papers directions are deliberately kept separate. A software tool mentioned in one of our papers is not evidence that its authors adopted DIO/ODI. Likewise, a paper mentioning our repository is a candidate observation until its content, author identity, and relationship to the specific DIO/ODI work are reviewed.

## Interactive Science MCP

On a machine with uv installed, run:

    uvx --from git+https://github.com/ecosyste-ms/science-mcp science-mcp

For Codex:

    codex mcp add ecosystems-science -- uvx --from git+https://github.com/ecosyste-ms/science-mcp science-mcp

For Claude Code:

    claude mcp add --transport stdio --scope user ecosystems-science -- uvx --from git+https://github.com/ecosyste-ms/science-mcp science-mcp

The upstream server declares all tools read-only and uses the public Science API by default. It requires Python 3.11+ and has no local database requirement. The API lookup/search endpoints must be deployed and indexed by the service operator; a 404 means the specific endpoint is unavailable.

## Identity and provenance rules

- Exact canonical repository matches are strong identity signals.
- Distinctive terms include DIO/ODI, dio-odi, Digital Identity Optimization, and Ontology of Digital Identity.
- DIO or ODI alone is never sufficient.
- Science scores and ranks are preserved as platform metadata, not treated as independent peer review or validation.
- Paper-to-software mention records remain separate from software-to-paper mention records.
- API 404s, unavailable routes, missing seed matches, and incomplete pagination are explicit coverage states, not proof of absence.
- External API data is licensed CC BY-SA 4.0. Reports retain attribution and remain separate from canonical CC BY 4.0 reference artifacts.

## Source documentation

- Science API: https://science.ecosyste.ms/docs
- Science repository: https://github.com/ecosyste-ms/science
- Science Search Seeds: https://github.com/ecosyste-ms/science/blob/main/docs/search-seeds.md
- Science MCP: https://github.com/ecosyste-ms/science-mcp
- Papers API: https://papers.ecosyste.ms/docs
- Papers repository: https://github.com/ecosyste-ms/papers
