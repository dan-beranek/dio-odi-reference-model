# High-recall Serper discovery and manual review

This is a local, manually run discovery pass. It does not add Serper to the scheduled SCF workflow and does not send results to GitHub Actions.

## Discovery scope

The runner uses the canonical DIO/ODI query profile, but overrides the shared provider caps for this Serper pass: it searches all eligible canonical work titles and all registered primary DOI identifiers, not just the first eight titles and six DOI values. Explicit title exclusions in the profile remain in force. It also searches every explicit arXiv identifier and its URL/operator variants.

- The default is **100 organic results per page**, the maximum accepted by the Serper Search request schema.
- The runner paginates with Serper's one-based `page` parameter. The default budget is **10 pages per query** (up to 1,000 organic result rows per query if Google supplies them). Use `--max-pages-per-query` to change this budget (1–100). Every page is a separate API request.
- Serper does not provide a reliable next-page token. The runner continues after short pages and stops only when a page has no organic results, a request fails, or the per-query page budget is reached. The report records pages requested and the stop reason for each query.
- The runner does not explicitly inject `gl` or `hl`. Serper may still apply provider-side defaults when those fields are omitted; this removes our hard-coded US/English overrides, but does not claim exhaustive coverage of every language or country.
- By default, the runner waits **4 seconds between Serper API requests**. Change this with `--request-interval-seconds` (0–60 seconds). The pause is applied before each request after the first; source-page fetching is a separate optional operation.
- HTTP 429 and server-side 5xx failures stop the complete audit immediately. Other consecutive request failures stop the run after three by default. Error status, type, message, query, and page are recorded in the local report, without storing the API key.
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

Increase the result-page budget explicitly when a broader and more expensive pass is appropriate. The default request interval is four seconds:

```powershell
python scripts/run_serper_one_off.py --max-pages-per-query 20 --request-interval-seconds 4
```

With 51 queries and 20 pages per query, the theoretical ceiling is 1,020 API requests. A four-second minimum gap alone can add about 68 minutes at that ceiling, excluding provider response time. Actual runs usually stop earlier when a query returns an empty page or the runner aborts on persistent errors.

The upper bound is the report's actual `query_count` multiplied by `max_pages_per_query`. Because all eligible work titles and DOI identifiers are included, the query count is derived from the current canonical registry and can change when that registry changes. The report's `provider_stats.requests_attempted` and `per_query` records show the actual request count and where each query stopped.

A fetch is cached by normalized URL only to avoid repeating the same network request. This cache does not collapse review rows. Failed fetches remain in the queue with `page_fetch_status: not-retrieved`.

When fetching is enabled, the existing SSRF protections remain in force: HTTP(S) only, public IP validation, no credential-bearing URLs or sensitive URL parameters, HTTPS downgrade rejection, bounded redirects, HTML/XHTML content only, an 8-second timeout, and a 2 MB response limit. These are transport/security boundaries, not relevance filters. PDF, JavaScript-rendered, and other non-HTML pages can still be present in the queue even when the optional fetcher cannot parse them.

## URL normalization

Normalization is used for fetch caching and as a potential later deduplication aid. It does not remove review rows. It removes common tracking parameters (`utm_*`, `fbclid`, `gclid`, `mc_cid`, and `mc_eid`), normalizes host casing, `www.`, and default ports, and removes URL fragments.

Parameters named `ref` and `source` are preserved because they can identify meaningful source variants rather than tracking alone. The raw URL returned by Serper is retained in each review row.

## Human review and second-stage deduplication

The discovery report is intentionally not deduplicated. Human review is limited to **ambiguous cases**, not the complete result set.

Open the offline review table from the repository root:

```powershell
start .\docs\serper-review-ui.html
```

In the browser:

1. Select the local `.local/serper-one-off-review.json` report.
2. The table shows only cases that the automatic classification cannot confidently include or exclude. Search and pagination operate locally; the page makes no network requests.
3. Check **Přibrat** for results to pass to the next verification stage. Leave the box unchecked to exclude that ambiguous result.
4. Export the reviewed report. The browser downloads `serper-one-off-reviewed.json`.

The review table applies destination-aware automatic triage:
- High-confidence `author-corpus` rows are preserved as `author-corpus`.
- Lower-confidence `author-corpus` rows are still preserved as `author-corpus-provisional`; the weaker ownership signal is retained in `destination_confidence` for later verification, rather than silently discarding the result.
- `external-registry-or-application` leads are preserved in their own `registry-application-review` branch. They are not automatically treated as External Reception.
- High-confidence `independent-external-reception` rows are included in the External Reception verification branch.
- Only `unattributed-or-ambiguous` and other unrecognized destinations remain in the manual queue. This includes unresolved authorship, citations whose destination is unclear, and results whose identity/relevance cannot yet be established.
- The checkbox means only **include/exclude from further processing**. It does not confirm that an item belongs to External Reception. Manually accepted rows carry `destination_classification: requires-destination-review`.
- Post-review deduplication separates author corpus, provisional author sources, External Reception, registry/application leads, and unresolved destination groups, so different types cannot be merged into one another.
- A confirmed Instagram handle in SERP metadata and the author's Zenodo community URL are recognized as author-owned sources; Hugging Face owner slugs and recognized LinkedIn/Witter account slugs are classified as author-associated sources.
- A missing relevance signal is **not** an automatic rejection. The result remains reviewable because SERP snippets and metadata can be incomplete.

The original discovery JSON is not modified. The reviewed export retains every original result occurrence and provenance row. No URL, DOI, or arXiv deduplication happens before this human decision.

Copy the downloaded reviewed report into the local working directory and run the second-stage grouping:

```powershell
Copy-Item "$HOME\Downloads\serper-one-off-reviewed.json" ".local\serper-one-off-reviewed.json" -Force
python scripts/deduplicate_serper_review.py --input ".local\serper-one-off-reviewed.json"
```

The deduplication script groups only rows whose `human_review_status` is `accepted`. It preserves every accepted source row inside its group, including original query, page, rank, title, snippet, fetch status, and URL. Groups are partitioned by `destination_classification`; an author-corpus item cannot be merged into an External Reception group. Accepted rows without a usable key are listed separately. Pending and rejected rows are not grouped.

This remains a local review artefact. Neither the review table nor the deduplication script writes to External Reception, Research Genealogy, application mappings, or the Semantic Change Feed. Grouping does not itself establish that two sources are interchangeable; inspect the retained evidence before any canonical change.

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
