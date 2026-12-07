# SCF discovery-first evidence intake

The discovery intake is a broad, query-led discovery layer. It complements the three existing read-only intake workflows; it does not replace their more precise checks of known registries, project deployments, releases, or configured public records.

## Discovery model

The engine starts from the canonical DIO/ODI identity and works outward. It does not maintain a preferred list of publication platforms or a fixed list of external registries.

The query profile in discovery/query-profile.json supplies an explicit set of outbound identity queries:

- Digital Identity Optimization (DIO), Ontology of Digital Identity (ODI), and Beránek Digital Identity Optimization are sent without search operators;
- "DIO/ODI" and "dio-odi" are sent as exact-phrase queries;
- the author's ORCID, the distinctive concepts "Semantic Connectome" and "Reconstruction Failure Modes", selected canonical work titles, and the works' own DOI/arXiv identifiers supplement those identity queries;
- "The Match Is Easy, the Merge Is Not" is explicitly excluded from the work-title query set.

The identity phrases used later for candidate relevance matching remain distinct from the literal outbound query strings. The query builder preserves punctuation and quotation marks so that DIO/ODI and dio-odi remain separate forms. A small, explicit relationship-query set supplements those anchors with queries for third-party registry/vocabulary records, implementation/application traces, and independent citations or reviews. These are relationship intents, not preferred platforms.

The profile can be extended when the identity vocabulary changes. Work-title queries are derived from the work registry rather than duplicated as another manually maintained publication inventory. A small number of distinctive concept anchors are selected deliberately; the engine does not send every generic keyword to a search provider. Provider-specific extensions can be kept separate from the shared query set: `brave_only_queries` is appended only to Brave Search requests and is never passed to Tavily, OpenAlex, or Crossref.

## Search providers

The collector uses adapters rather than a platform allowlist:

- **Tavily Search** provides general indexed-web discovery and retains its current review-candidate metadata path. Configure the repository Actions secret TAVILY_API_KEY to enable it.
- **Brave Search API** provides a second general-web index. Configure the repository Actions secret BRAVE_SEARCH_API_KEY to enable it. Brave queries add the operator `NOT site:danielberanek.cz`; Tavily receives the native `exclude_domains: ["danielberanek.cz"]` filter. The collector also rejects first-party result URLs locally across all providers, including scholarly metadata adapters, and includes subdomains. Brave responses are used only transiently to obtain candidate URLs; the collector does not retain or publish Brave titles, snippets, ranking, scores, or per-candidate query provenance. Each URL is fetched directly from its public source page, with redirect and public-IP validation. Only metadata and a short description parsed from that independently fetched page can enter the review report. Search request bodies and raw responses are not written to workflow logs, summaries, or artifacts.
- **OpenAlex** searches scholarly works and author/work metadata. Basic queries are available without a key; an optional OPENALEX_API_KEY Actions secret can be supplied for the account's larger daily budget.
- **Crossref** searches registered scholarly metadata through the public Works API. The collector uses the public author contact in metadata/works.json as its polite-pool mailto parameter.

The collector uses two distinct general-web handling paths. Tavily's existing path retains short search-result snippets for review. Brave's private-discovery path treats Search API URLs only as transient locators: its search-result title, text, ranking, score, and result metadata are discarded in memory after the locator is used to fetch the original public HTML page. The page fetcher accepts only HTTP(S) HTML, rejects destinations resolving to non-public IP addresses (including redirect targets), and limits response size and request time. Candidate titles, dates, and short descriptions for this path are parsed from the fetched source page, not copied from Brave. The shared canonical query profile remains the query source; per-candidate Brave query provenance is not retained. The collector does not scrape social-network interfaces or infer platform support. First-party exclusion is applied at the provider API where supported and repeated locally against returned source URLs so that subdomains and results from providers without domain-filter parameters are also excluded.

The workflow runs daily at 07:17 UTC and can also be started manually. Search queries are not limited to a publication-date window: a page newly indexed today may describe an older event, and a current search result is not reliable evidence of when the underlying event occurred.

## Provider failure isolation

Each provider is evaluated independently and its query count, returned observations, completion state, and errors remain visible in the report.

When Tavily is configured, a fully completed Tavily scan is the workflow's acceptance criterion. An unavailable supplemental scholarly provider (for example, OpenAlex returning HTTP 429) is reported as a provider gap but does not mark the completed general-web scan as failed. The coverage label distinguishes web-and-scholarly from general-web-only when neither scholarly index completes.

When Tavily is not configured, the run remains scholarly-only and requires at least one scholarly metadata provider to complete. If no enabled provider completes, the workflow fails rather than presenting an empty or partial run as a successful scan.

## Ecosyste.ms structured software discovery

The separate [Ecosyste.ms integration](ecosyste-ms-discovery.md) adds two structured-data services to the broader discovery process:

- Science supplies software identity lookup by canonical repository URL and DOI, plus project context, external identifiers, Software Heritage archive observations, and provenance-bearing search seeds.
- Papers supplies the reverse relation between software projects and papers that mention them, as well as software mentions found in canonical DIO/ODI papers. These two directions are reported separately.

The daily adapter uses bounded Science lookups and Papers checks. A weekly run paginates the broader Science Search Seeds catalogue and retains only strong DIO/ODI identity matches. The source's local MCP server is available for interactive research; scheduled automation uses the REST APIs directly.

Ecosyste.ms records are discovery evidence, not automatically External Reception entries. The adapter creates review-only artifacts and does not update canonical registries or SCF. The platform's Science Score is retained as platform metadata, not treated as peer review or validation.

## Candidate classification

Each deduplicated candidate receives a separate discovery class. This is a triage aid, not a finding that the item constitutes reception or adoption:

- **author-corpus** — a publication whose metadata lists the author, an author-maintained page or repository, an author profile, or a distribution trace associated with a canonical work;
- **independent-external-reception** — a source whose structured publication metadata lists authors other than the canonical author and that references or independently discusses DIO/ODI; a mere unattributed reference is not sufficient;
- **external-registry-or-application** — a third-party registry-like record or a page suggesting an implementation or application, both requiring primary-source verification;
- **unattributed-or-ambiguous** — an identity-related result for which available metadata does not establish authorship or ownership, including a reference to a canonical work whose source authorship is unknown.

Authorship is considered explicit only when OpenAlex or Crossref supplies an author list. A page URL on a known first-party domain, a GitHub Pages hostname matching the canonical repository owner, an author-confirmed distribution URL, an ORCID profile, or an account slug matching canonical metadata can identify author-associated traces; account-slug matches are deliberately lower confidence. A search snippet mentioning the author is not itself treated as authorship.

The report includes a class summary and clusters separate records under linked canonical work IDs. A cluster does not merge distinct DOI records: it shows that different platform records may represent distributions or versions of one canonical work. Each record retains its own persistent identifier and observed URLs.

## Platform-URL identity resolution

When a provider returns a landing URL instead of a DOI field, the collector can infer the result's own identifier from supported URL patterns: Zenodo record IDs, Figshare article IDs, SSRN abstract/PDF IDs, and arXiv identifiers. These URL-derived identifiers are treated as the discovered object's identity, not as citations found in page text. This allows DOI pages, platform landing pages, PDFs, and versioned arXiv pages for the same object to collapse into one candidate.

Where an identifier is mapped to a canonical work or registered distribution, that relation is used for classification and work-level clustering. Distinct DOIs on different platforms remain distinct records unless they resolve to the same DOI. Near-identical title matching is conservative and requires a clear similarity margin over other registered work titles.

## Research Genealogy source attribution

The discovery collector reads `metadata/research-genealogy.json` alongside the works, distributions, and external-source registries. Exact item URLs registered under an author-confirmed source collection are recognized as curated author-corpus artefacts when the item uploader attribution matches the canonical author metadata.

This provides stable attribution for reviewed SlideShare items whose individual document URLs do not contain the profile handle. The profile URL and each item URL remain separate source records. New items are added to the Research Genealogy Registry after their page title, uploader attribution, content origin, and research role have been reviewed.

The registry distinguishes model-generated readings of the professional ethnography from model-generated conceptual notes, multi-report analyses, and presentation layers for canonical research works. A platform uploader, a named model, and the research role of the material are retained as separate fields.

## Candidate resolution

Results are normalised and deduplicated by the discovered object's own DOI when available, otherwise by its canonical arXiv ID or URL. When a provider omits the DOI field, supported DOI-bearing landing URLs (Zenodo, Figshare and SSRN) and arXiv landing URLs are used to resolve the same object identity. A DOI or arXiv identifier merely cited in page text is retained as a reference to a related canonical work; it is never substituted for the discovered object's identity. The collector retains provider and query provenance so that DOI pages, platform landing pages, PDFs, and audio/HTML variants for the same identified object appear as one candidate with multiple observations.

Deterministic relevance signals include distinctive DIO/ODI phrases, exact canonical work titles, known DOI/arXiv identifiers, and distinctive keyword anchors corroborated by identity context. The broader phrase Digital Identity Optimization alone is treated as ambiguous: it must be corroborated by the author name/ORCID or a distinctive concept. An author identifier alone, an author name alone, or a generic acronym match is insufficient.

Each candidate is compared against the canonical work and distribution metadata and the exact evidence URLs already present in the SCF. External Reception entries may also define `discovery_url_aliases`: observed alternative URLs returned by search providers for an already-curated record. These aliases are used only for matching; they do not assert that the alternate URL redirects to the canonical URL or is an equivalent URI. The candidate retains the URL actually returned by the provider. The resulting statuses are:

- already-cited — an exact evidence URL is already cited by one or more SCF events;
- already-registered — the URL or DOI is present in the current metadata registries but not found as an exact SCF evidence URL;
- review-required — the result is not matched to an existing canonical record.

These are matching outcomes, not semantic judgments. A result may still be a duplicate, an incidental mention, a syndicated copy, a low-quality index page, an AI-generated summary, or an unrelated use of similar terminology. Exact matching does not establish semantic equivalence.

## Output and operational boundary

Each run creates:

- scf-discovery-candidates.json — structured candidate records, source URLs, identifiers, dates, relevance signals, and provider observations. Tavily observations retain the existing query/snippet fields; Brave-derived candidates contain only independently fetched source-page metadata and do not retain Brave result data or per-candidate queries;
- scf-discovery-candidates.md — a human-readable triage report containing query and provider coverage.

Reports are uploaded as GitHub Actions artifacts for 30 days and the Markdown report is added to the workflow summary. An API error from an enabled provider is reported as an incomplete scan; missing Tavily credentials are not silently passed off as general-web coverage.

Zenodo record landing pages are matched to registered Zenodo DOIs through their numeric record IDs. This prevents already registered archived versions from reappearing as new review candidates merely because a search provider returned the `zenodo.org/records/{id}` URL instead of the DOI URL.

The collector is review-only. It does not assign SCF event IDs, classify semantic change, decide whether an event is material, establish a definitive event date, update the External Reception Registry or any other canonical registry, modify semantic-change-feed/events.json, increment the feed version, create an archive, open issues, or deploy the site. All discovered items remain candidates for editorial assessment against primary evidence. Brave Search responses are not published or archived; only metadata from independently fetched source pages can become Brave-discovered review candidates.

The workflow reads the canonical registries but does not make any changes to them. No search provider is treated as an authority for DIO/ODI identity or for the truth of a candidate's claims.
