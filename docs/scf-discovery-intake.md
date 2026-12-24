# SCF discovery-first evidence intake

The discovery intake is a broad, query-led discovery layer. It complements the three existing read-only intake workflows; it does not replace their more precise checks of known registries, project deployments, releases, or configured public records.

## Discovery model

The engine starts from the canonical DIO/ODI identity and works outward. It does not maintain a preferred list of publication platforms or a fixed list of external registries.

The query profile in discovery/query-profile.json supplies an explicit set of outbound identity queries:

- Digital Identity Optimization (DIO), Ontology of Digital Identity (ODI), and Beránek Digital Identity Optimization are sent without search operators;
- "DIO/ODI" and "dio-odi" are sent as exact-phrase queries;
- the author's ORCID, the distinctive concept "Semantic Connectome", selected canonical work titles, and the works' own DOI/arXiv identifiers supplement those identity queries;
- "The Match Is Easy, the Merge Is Not" is explicitly excluded from the work-title query set.

The identity phrases used later for candidate relevance matching remain distinct from the literal outbound query strings. The query builder preserves punctuation and quotation marks so that DIO/ODI and dio-odi remain separate forms. The query profile now has two additional recall-oriented groups:

- `reference-url-discovery` derives exact-URL queries from canonical work metadata (repositories, canonical pages, endpoints, vocabulary identifiers and web representations). This catches directory records and other pages that link directly to a DIO/ODI artifact without repeating its title or terminology.
- `mcp-directory-discovery` searches the MCP server by its display name, namespace-qualified registry identifier, hosted endpoint, GitHub repository and directory/marketplace wording. These queries are shared by Tavily and Brave; they are not restricted to one provider.

The profile can be extended when the identity vocabulary or canonical work inventory changes. Work-title and reference-URL queries are derived from canonical metadata rather than maintained as duplicated publication inventories. MCP-directory searches use a separate result budget of up to 10 results per query; general searches retain the standard budget. The query builder does not maintain a fixed directory allowlist, so new catalogs can be discovered without adding each domain to the code.

## Query rotation and provider state

The scheduled collector retains the full query inventory but runs only due groups. Rotation state is stored in `discovery/rotation-state.json` and is tracked independently for Tavily and Brave, so a successful provider does not advance the other provider's schedule. The current intervals are: identity and author-identifier anchors daily; concept anchors, work titles, relationship queries and MCP directories every seven days; canonical reference URLs in daily batches of five (the current 26-URL inventory completes in about six days); and DOI/arXiv identifiers in batches of eight every two days (the current 35-query identifier inventory completes in about eight days). The collector supports `--force-full-sweep` for an explicit complete pass.

New query IDs are prioritised immediately after the provider's initial inventory has been established. Bing Webmaster checks use their own provider state and only target first-party DIO/ODI pages under the author's domains; they do not consume Tavily or Brave query batches. A failed provider batch does not update its last-success timestamp, inventory baseline or rotation cursor. Each provider also performs an automatic full-inventory sweep every 21 days; a manual full sweep can be requested with `--force-full-sweep`. Successful provider state is committed by the scheduled workflow; concurrent scheduled/manual runs are serialized to prevent state races. The state contains query IDs and scheduling metadata only, not search results, snippets, rankings or raw query observations.

## Search providers

**Temporary budget guard:** Brave Search API calls are blocked through 31 December 2026, using the `Europe/Prague` calendar date. The collector automatically resumes Brave Search on 1 January 2027. Tavily, Bing Webmaster, and the separate read-only Brave Admin usage endpoint are not disabled by this guard. The central API Integration Runner uses this same canonical collector, so the guard applies there as well.

The collector uses adapters rather than a platform allowlist:

- **Tavily Search** provides general indexed-web discovery and retains its current review-candidate metadata path. Configure the repository Actions secret TAVILY_API_KEY to enable it. The API request does not force English-only language filtering.
- **Brave Search API** provides a second general-web index. Configure the repository Actions secret BRAVE_SEARCH_API_KEY to enable it. Brave queries add the operator `NOT site:danielberanek.cz`; Tavily receives the native `exclude_domains: ["danielberanek.cz"]` filter. The collector also rejects first-party result URLs locally across both general-web providers and includes subdomains. General Brave queries can return up to five results; focused MCP-directory queries can return up to ten. Brave requests do not force English-only language filtering. Brave responses are used only transiently to obtain candidate URLs; the collector does not retain or publish Brave titles, snippets, ranking, scores, or per-candidate query text. Each URL is fetched directly from its public source page, with redirect and public-IP validation. For the targeted MCP-directory and canonical-reference URL groups, a page-fetch failure no longer discards the result: the safe public URL is retained as a URL-only manual-review lead, without search-result title, snippet or ranking. Search request bodies and raw responses are not written to workflow logs, summaries, or artifacts.
- **OpenAlex and Crossref are not queried by this discovery collector.** They are reserved for a separate downstream bibliographic enrichment/verification step after a candidate has been discovered through a general-web or structured-source path. Their bibliographic coverage must not be used as a substitute for broad external-web discovery.

The collector uses two distinct general-web handling paths. Tavily's existing path retains short search-result snippets for review. Brave's private-discovery path treats Search API URLs only as transient locators: its search-result title, text, ranking, score, and result metadata are discarded in memory after the locator is used to fetch the original public HTML page. The page fetcher accepts only HTTP(S) HTML, rejects destinations resolving to non-public IP addresses (including redirect targets), and limits response size and request time. Candidate titles, dates and short descriptions for this path are parsed from the fetched source page, not copied from Brave. If the page cannot be fetched, the collector preserves a URL-only lead only for the targeted MCP-directory and canonical-reference URL query groups; the candidate is clearly marked as awaiting manual review. Per-candidate Brave query text and result metadata are not retained. The collector does not scrape social-network interfaces or infer platform support. First-party exclusion is applied at the provider API where supported and repeated locally against returned source URLs so that subdomains and results from providers without domain-filter parameters are also excluded.

The workflow runs daily at 07:17 UTC and can also be started manually. Search queries are not limited to a publication-date window: a page newly indexed today may describe an older event, and a current search result is not reliable evidence of when the underlying event occurred.

## Provider failure isolation

Each enabled general-web provider is evaluated independently; query counts, observations, completion state and errors remain visible in the report. The Brave report distinguishes successful search requests, successfully fetched source pages, URL-only candidates and pages that could not be fetched. A provider can therefore complete its search requests while still reporting incomplete source-page retrieval. At least one configured general-web provider must complete for the run to claim discovery coverage. If one web provider completes while another fails, the report marks the scan complete with provider gaps.

If neither Tavily nor Brave is configured or completes, the scan is incomplete. OpenAlex and Crossref are explicitly disabled in this workflow and cannot make an otherwise empty discovery run appear successful. Their use is deferred to downstream bibliographic enrichment of already-discovered candidates.

## Bing Webmaster direct inbound-link source

An optional Bing Webmaster API adapter complements general-web search with direct inbound-link reports for DIO/ODI pages covered by a verified Bing Webmaster site property. It calls the JSON/HTTP endpoints `GetUserSites` and `GetUrlLinks`; only properties whose API response marks `IsVerified=true` are queried. The API reports the source URL and anchor text for links to a target page. Results are paginated and kept separate from general-web search observations.

To enable the adapter, add the repository Actions secret `BING_WEBMASTER_API_KEY`. Microsoft documents API-key creation in Bing Webmaster Tools under Settings → API Access; the key is associated with the user account and can be used for that account's verified sites. No site is queried unless it is returned by `GetUserSites` as verified. See the [official access guide](https://learn.microsoft.com/en-us/bingwebmaster/getting-access), [GetUserSites API reference](https://learn.microsoft.com/en-us/dotnet/api/microsoft.bing.webmaster.api.interfaces.iwebmasterapi.getusersites), and [GetUrlLinks API reference](https://learn.microsoft.com/en-us/dotnet/api/microsoft.bing.webmaster.api.interfaces.iwebmasterapi.geturllinks).

The adapter uses the JSON/HTTP API path. Microsoft's notice states that legacy SOAP and POX/HTTP endpoints were retired on 31 August 2026; JSON/HTTP remains supported. The API key is sent only in the HTTPS request and is not included in workflow output or discovery artifacts. See [Microsoft's protocol notice](https://learn.microsoft.com/en-us/bingwebmaster/api-protocols).

Bing-reported inbound links are not automatically treated as HTML-verified backlinks. The collector keeps them in `bing_reported_links`, then fetches up to 50 distinct external source pages per run with the existing public-IP/redirect-safe page fetcher. A matching HTML `href` is separately recorded in `verified_external_links`. If a page cannot be fetched or the target link is absent from its current HTML, the report preserves the Bing observation with an explicit unverified status rather than silently promoting it to an exact hyperlink. Bing reports are therefore a discovery/index signal; source-page HTML remains the stronger verification layer.


The Google Search Console API is not used as a parallel backlink source in this implementation: Google's current API reference documents Search Analytics, Sitemaps, Sites and URL Inspection services, but does not document a Links/backlink service. The UI Links report therefore remains a manual reference rather than an API integration. See the [Search Console API service reference](https://developers.google.com/webmaster-tools/v1/api_reference_index).

Bing can report inbound links only for DIO/ODI targets that lie within one of the user's verified Bing site properties. It does not provide backlink data for arbitrary third-party DOI, Zenodo, arXiv, registry or catalogue pages unless those target pages are themselves covered by a verified property. This is a complementary first-party-web view, not a replacement for Tavily/Brave discovery.

## Ecosyste.ms structured software discovery

The separate [Ecosyste.ms integration](ecosyste-ms-discovery.md) adds two structured-data services to the broader discovery process:

- Science supplies software identity lookup by canonical repository URL and DOI, plus project context, external identifiers, Software Heritage archive observations, and provenance-bearing search seeds.
- Papers supplies the reverse relation between software projects and papers that mention them, as well as software mentions found in canonical DIO/ODI papers. These two directions are reported separately.

The daily adapter uses bounded Science lookups and Papers checks. A weekly run paginates the broader Science Search Seeds catalogue and retains only strong DIO/ODI identity matches. The source's local MCP server is available for interactive research; scheduled automation uses the REST APIs directly.

Ecosyste.ms records are discovery evidence, not automatically External Reception entries. The adapter creates review-only artifacts and does not update canonical registries or SCF. The platform's Science Score is retained as platform metadata, not treated as peer review or validation.

## Provider usage and budget telemetry

The discovery report now records operational usage separately from candidate yield:

- Tavily Search: the collector requests `include_usage=true` and sums the returned `usage.credits` values for the current run. The report also shows how many successful responses supplied a usage value.
- Brave Search: the report records successful Web Search API requests for the current run. These are request counts, not a monetary charge estimate.
- Optional Brave month-to-date usage: add the repository Actions secret `BRAVE_ADMIN_API_KEY` to retrieve usage buckets grouped by endpoint and plan from the read-only Admin API. Create a separate admin key in the Brave dashboard with only the `usage:read` scope. The key must not be the normal Brave Search API key; Admin API and search API keys are separate. The usage response reports requests/queries/tokens and each plan's `billed_on` measure, but does not report monetary charges. The returned month-to-date data is account/organization-wide, so it may include other keys or integrations on the same Brave account.

The Admin API secret is optional. Without it, discovery still runs and reports Tavily credits and per-run Brave request counts; the monthly Brave usage block is marked disabled. Usage telemetry errors do not invalidate general-web coverage or advance/rewind discovery query rotation. Do not copy secret values into repository files or artifacts.

See the official [Tavily Search API response schema](https://docs.tavily.com/documentation/api-reference/endpoint/search) for `usage.credits`, and the [Brave Admin API usage guide](https://api-dashboard.search.brave.com/documentation/guides/admin-api) and [Brave rate-limit guide](https://api-dashboard.search.brave.com/documentation/guides/rate-limiting) for usage buckets and request-quota headers.

## Candidate classification

Each deduplicated candidate receives a separate discovery class. This is a triage aid, not a finding that the item constitutes reception or adoption:

- **author-corpus** — a publication whose metadata lists the author, an author-maintained page or repository, an author profile, or a distribution trace associated with a canonical work;
- **independent-external-reception** — a source whose structured publication metadata lists authors other than the canonical author and that references or independently discusses DIO/ODI; a mere unattributed reference is not sufficient;
- **external-registry-or-application** — a third-party registry-like record or a page suggesting an implementation or application, both requiring primary-source verification;
- **unattributed-or-ambiguous** — an identity-related result for which available metadata does not establish authorship or ownership, including a reference to a canonical work whose source authorship is unknown.

Authorship is considered explicit only when the independently fetched primary page supplies author metadata or another canonical source provides a reviewed attribution. A page URL on a known first-party domain, a GitHub Pages hostname matching the canonical repository owner, an author-confirmed distribution URL, an ORCID profile, or an account slug matching canonical metadata can identify author-associated traces; account-slug matches are deliberately lower confidence. A search snippet mentioning the author is not itself treated as authorship.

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

- scf-discovery-candidates.json — structured candidate records, source URLs, identifiers, dates, relevance signals, provider observations, and a separate `verified_external_links` collection containing only exact HTML `href` matches to canonical DIO/ODI targets. Tavily observations retain the existing query/snippet fields; Brave-derived candidates contain only independently fetched source-page metadata and do not retain Brave result data or per-candidate queries;
- scf-discovery-candidates.md — a human-readable triage report containing query and provider coverage, Bing-reported inbound-link observations, separately HTML-confirmed hyperlinks, per-provider yield and distinct external source-domain counts.

Reports are uploaded as GitHub Actions artifacts for 30 days and the Markdown report is added to the workflow summary. An API error from an enabled provider is reported as an incomplete scan; missing Tavily credentials are not silently passed off as general-web coverage.

Zenodo record landing pages are matched to registered Zenodo DOIs through their numeric record IDs. This prevents already registered archived versions from reappearing as new review candidates merely because a search provider returned the `zenodo.org/records/{id}` URL instead of the DOI URL.

The collector is review-only. It does not assign SCF event IDs, classify semantic change, decide whether an event is material, establish a definitive event date, update the External Reception Registry or any other canonical registry, modify semantic-change-feed/events.json, increment the feed version, create an archive, open issues, or deploy the site. All discovered items remain candidates for editorial assessment against primary evidence. Brave Search responses are not published or archived; only metadata from independently fetched source pages can become Brave-discovered review candidates. OpenAlex and Crossref are not direct discovery inputs.

The workflow reads the canonical registries but does not make any changes to them. No search provider is treated as an authority for DIO/ODI identity or for the truth of a candidate's claims.
