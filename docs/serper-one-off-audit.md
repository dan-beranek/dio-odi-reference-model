# High-recall Serper discovery and manual review

This is a local, manually run discovery pass. It does not add Serper to the scheduled SCF workflow and does not send results to GitHub Actions.

## Discovery scope

The runner uses the canonical DIO/ODI query profile, but overrides the shared provider caps for this Serper pass: it searches all eligible canonical work titles and all registered primary DOI identifiers, not just the first eight titles and six DOI values. Explicit title exclusions in the profile remain in force. It also searches every explicit arXiv identifier and its URL/operator variants.

- The default is **100 organic results per page**, the maximum accepted by the Serper Search request schema.
- The runner paginates with Serper's one-based `page` parameter. The default budget is **10 pages per query** (up to 1,000 organic result rows per query if Google supplies them). Use `--max-pages-per-query` to change this budget (1–100). Every page is a separate API request.
- Serper does not provide a reliable next-page token. The runner continues after short pages and stops only when a page has no organic results, a request fails, or the per-query page budget is reached. The report records pages requested and the stop reason for each query.
- The runner does not explicitly inject `gl` or `hl`. Serper may still apply provider-side defaults when those fields are omitted; this change removes our hard-coded US/English overrides, but does not claim exhaustive coverage of every language or country.
- It does not append `-site:danielberanek.cz`. First-party results and subdomains remain visible in the review queue.
- It does not apply a relevance threshold. The resolver attaches identity signals and a score, but even a result with no detected DIO/ODI signal remains reviewable with `match_class: unmatched-review-lead` and score `0`.
- Canonical arXiv works generate explicit searches for the `arXiv:` identifier, the quoted `https://arxiv.org/abs/…` URL, the quoted `arxiv.org/abs/…` host/path, an `intext:` variant, and an `inurl:` variant.

The page size is a request limit, not a promise that Google will return that many results. Serper may return fewer organic results on a page. Pagination is bounded by the explicit page budget because the API does not expose a reliable end-of-results marker.

## Review-first data model

The report contains **one row per organic search result**, including repeated URLs returned by different queries or positions. Every row retains:

- query ID, query text, query group, page number, and result position;
- the SERP title, snippet, date (when supplied), and original URL;
- URL/identifier matches and non-binding relevance signals;
- an optional primary-source fetch status and any parsed source metadata;
- a `human_review_status` field initially set to `pending`;
- a `post_review_deduplication_key` to support a later deduplication pass.

No URL occurrences, DOI matches, or arXiv matches are merged before human review. Repeated URL occurrences remain separate rows. The deduplication key is a hint only; it does not merge or suppress records. The intended sequence is:

1. inspect and mark the individual rows in the local JSON review file;
2. only after that review, run a separate deduplication step against the rows accepted by the reviewer;
3. manually verify the resulting identity groups before any canonical registry or SCF change.

The collector never writes to the External Reception Registry, application mappings, Research Genealogy, or SCF.

## Optional primary-page fetching

By default, the runner does **not** fetch every result page. This avoids turning a broad search into thousands of sequential HTTP requests and prevents inaccessible pages from disappearing from the review queue.

To fetch each unique valid URL once while retaining all result rows:

```powershell
python scripts/run_serper_one_off.py --fetch-pages
```

Increase the result-page budget explicitly when a broader and more expensive pass is appropriate:

```powershell
python scripts/run_serper_one_off.py --max-pages-per-query 20
```

The upper bound is the report's actual `query_count` multiplied by `max_pages_per_query`. Because all eligible work titles and DOI identifiers are included, the query count is derived from the current canonical registry and can change when that registry changes. The report's `provider_stats.requests_attempted` and `per_query` records show the actual request count and where each query stopped.

A fetch is cached by normalized URL only to avoid repeating the same network request. This cache does not collapse review rows. Failed fetches remain in the queue with `page_fetch_status: not-retrieved`.

When fetching is enabled, the existing SSRF protections remain in force: HTTP(S) only, public IP validation, no credential-bearing URLs or sensitive URL parameters, HTTPS downgrade rejection, bounded redirects, HTML/XHTML content only, an 8-second timeout, and a 2 MB response limit. These are transport/security boundaries, not relevance filters. PDF, JavaScript-rendered, and other non-HTML pages can still be present in the queue even when the optional fetcher cannot parse them.

## URL normalization

Normalization is used for fetch caching and as a potential later deduplication aid. It does not remove review rows. It removes common tracking parameters (`utm_*`, `fbclid`, `gclid`, `mc_cid`, and `mc_eid`), normalizes host casing, `www.`, and default ports, and removes URL fragments.

Parameters named `ref` and `source` are preserved because they can identify meaningful source variants rather than tracking alone. The raw URL returned by Serper is retained in each review row.

## Human review and second-stage deduplication

The discovery report is intentionally not deduplicated. Review individual entries in the JSON file and edit only the `human_review_status` field:

- `accepted` — relevant evidence; include it in the later grouping pass;
- `rejected` — reviewed and irrelevant; exclude it from grouping;
- `pending` — not reviewed yet; leave it out of grouping.

Do not change the stored source URL, query, position, snippets, or provenance fields while making the decision.

After saving the reviewed JSON, run:

```powershell
python scripts/deduplicate_serper_review.py
```

The script reads `.local/serper-one-off-review.json` and writes `.local/serper-one-off-deduplicated.json`. It groups only rows explicitly marked `accepted`, using the prospective DOI/arXiv/URL key. Every accepted source row remains inside its group, including its original query, rank, title, snippet, fetch status, and URL. Accepted rows without a usable key are listed separately rather than discarded. Pending and rejected rows are counted but are not added to groups.

This is still a local review artefact. The deduplication script does not add or update entries in External Reception, Research Genealogy, application mappings, or the Semantic Change Feed. Grouping is not a decision that two sources are interchangeable; inspect the retained records before any canonical change.

## Run locally

Requires Python 3.10+ and only the Python standard library. Run from the repository root:

```powershell
python scripts/run_serper_one_off.py
```

The script asks for the API key using hidden terminal input. Alternatively, set `SERPER_API_KEY` in the current PowerShell session before running it. Do not put the key into a source file, command-line argument, issue, pull request, or chat.

Optional explicit localization overrides:

```powershell
python scripts/run_serper_one_off.py --gl cz
python scripts/run_serper_one_off.py --hl cs
```

The default output is:

```text
.local/serper-one-off-review.json
```

The `.local/` directory is ignored by Git. The local report deliberately retains SERP titles, snippets, positions, query text, and query-to-result associations because the first review is performed by a human. It never contains the API key. Keep the report local until candidates have been reviewed.
