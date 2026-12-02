# Automated Serper intake (preferred workflow)

The normal workflow no longer requires a per-result human checkbox decision. Use
`scripts/run_serper_intake.py` to verify, route, and group the evidence in one
pass. The older manual-review sequence below remains available as a fallback,
not as a prerequisite.

## Run the next intake and include the existing 255 results

This is the recommended next run. It performs a **fresh Serper search and
combines it with the existing raw report before verification**:

```powershell
python scripts/run_serper_intake.py --include-report ".local\serper-one-off-review.json" --max-pages-per-query 10
```

The previous 255 occurrences and the new search results then pass through one
verification and grouping run. Every occurrence keeps its original query,
page, rank, title, snippet, date, URL, and source-report reference. Candidate
IDs are made unique across source reports. If a URL occurs in both reports,
its primary page is fetched only once across the combined intake; no source
occurrence is dropped.

Additional raw reports can be supplied by repeating `--include-report`.

The API key is read from `SERPER_API_KEY` or requested as hidden terminal
input. The existing four-second delay after every Serper API request remains
in effect. Source-page fetching runs once per unique normalized URL, with a
default 0.25-second inter-request delay. Search collection does not fetch pages
itself, preventing the old double-fetch pattern.

## Process an existing report without another Serper search

This alternative reuses existing results and spends **zero additional Serper
search credits**:

```powershell
python scripts/run_serper_intake.py --input-report ".local\serper-one-off-review.json"
```

Use it only when no new search pass is planned. It follows the same automatic
verification, routing, and grouping path.

The command writes timestamped files to `.local/`:

- `serper-intake-<run-id>-raw.json` — untouched search-result occurrences;
- `serper-intake-<run-id>-verified.json` — page verification and automated routing;
- `serper-intake-<run-id>-deduplicated.json` — provisional identity groups;
- `serper-intake-<run-id>-exceptions.json` — only cases the routing logic could not classify.

## Automated routing policy

- Primary-page HTML author metadata (`citation_author`, `author`,
  `article:author`, `dc.creator`, and `parsely-author`) is captured.
  An externally listed author plus a DOI/arXiv identifier that resolves
  to a canonical DIO/ODI work can establish high-confidence independent
  external reception. An arbitrary DOI mention is not enough; missing author
  metadata remains unknown rather than being guessed.
- Strong evidence is verified and routed to its supported destination.
- Relevant but insufficiently attributed evidence is retained in a provisional
  destination such as `unattributed-or-ambiguous`,
  `external-reception-lead`, or `author-corpus-provisional`. It is not
  promoted to verified External Reception.
- A source that cannot be fetched is retained under `unverified-source`.
- A successfully fetched page with no identity signal in either the page or
  the original SERP metadata is excluded from active grouping, but its complete
  row remains in the verified audit report.
- Deduplication occurs only after verification and uses refreshed DOI/arXiv
  identifiers where available. Groups never cross destination classes, and
  every original result occurrence remains inside the group records.

Human review is no longer a per-result gate. The exceptions file is reserved
for unexpected states that the automated routes do not handle. The process
does not write to External Reception, application mappings, Research Genealogy,
or the Semantic Change Feed. Provisional grouping is not a registry decision.

## Legacy manual-review fallback

This is a local, manually run discovery pass. It does not add Serper to the scheduled SCF workflow and does not send results to GitHub Actions.

## Discovery scope

The runner uses the canonical DIO/ODI query profile, but overrides the shared provider caps for this Serper pass: it searches all eligible canonical work titles and all registered primary DOI identifiers, not just the first eight titles and six DOI values. Explicit title exclusions in the profile remain in force. It also searches every explicit arXiv identifier and its URL/operator variants.

- The default is **100 organic results per page**, the maximum accepted by the Serper Search request schema.
- The runner waits **4 seconds after every Serper API request**, including failures; a provider `Retry-After` value extends that wait. Any failed API request stops the run and records its status and reason. The runner paginates with Serper's one-based `page` parameter. The default budget is **10 pages per query** (up to 1,000 organic result rows per query if Google supplies them). Use `--max-pages-per-query` to change this budget (1–100). Every page is a separate API request.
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

The review table separates **processing decision** from **destination classification**:
- High-confidence `author-corpus` rows are automatically included for further processing and classified as `author-corpus`. They are not External Reception, but remain available for corpus, distribution, and genealogy processing.
- High-confidence `independent-external-reception` rows are automatically included as `external-reception`.
- High-confidence `external-registry-or-application` rows are automatically included as `registry-or-application`.
- All other rows remain in the manual queue. The checkbox means only **include/exclude from further processing**; it does not confirm External Reception.
- Dedupe runs only after review and keeps groups separate by destination classification.
- A missing relevance signal is **not** an automatic rejection. The result remains reviewable because SERP snippets and metadata can be incomplete.

The original discovery JSON is not modified. The reviewed export retains every original result occurrence and provenance row. No URL, DOI, or arXiv deduplication happens before this human decision.

Copy the downloaded reviewed report into the local working directory and run the second-stage grouping:

```powershell
Copy-Item "$HOME\Downloads\serper-one-off-reviewed.json" ".local\serper-one-off-reviewed.json" -Force
python scripts/verify_serper_review.py
```

## Post-review verification and correction

After the first checkbox decision, run `scripts/verify_serper_review.py`. It re-fetches each included valid source URL once (using the existing public-HTTP/SSRF protections), checks the primary page against the current canonical DIO/ODI context, and keeps each original SERP occurrence as a separate row.

- Strong evidence can correct the destination classification. For example, a primary DOI that maps to a registered author work is routed to `author-corpus`, not External Reception.
- A high-confidence independent authored work that references a known DIO/ODI work can be routed to `external-reception`.
- Recognized third-party registry/application leads remain in `registry-or-application`.
- If a fetched page has no detectable DIO/ODI identity or identifier signal, or the evidence conflicts/is insufficient, the row is moved to `processing_decision: review` and returned to the same offline table. It is not silently discarded.
- Original checkbox decision, source rows, and any prior verification result remain in the JSON audit trail. The verifier never writes to canonical registries or SCF.

The verified report is saved as `.local/serper-one-off-verified.json`. Check `verification_summary.needs_manual_review`. When non-zero, open the same review table and load the verified report; it will show only unresolved verification exceptions. Check or uncheck those rows, export, copy the new reviewed JSON back to `.local/serper-one-off-reviewed.json`, and run the verifier again. A row explicitly approved or excluded in this second human pass is recorded as `human-approved` or `human-excluded`.

Only after verification is complete, run deduplication against the verified report:

```powershell
python scripts/deduplicate_serper_review.py --input ".local\\serper-one-off-verified.json"
```

The deduplication script groups rows whose `processing_decision` is `include` (and supports legacy `human_review_status: accepted` reports). It keeps groups separate by `destination_classification`, so author corpus cannot be merged into External Reception. It preserves every accepted source row inside its group, including original query, page, rank, title, snippet, fetch status, and URL. Accepted rows without a usable key are listed separately. Pending and rejected rows are not grouped.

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

The `.local/` directory is ignored by Git. The local report retains SERP titles, snippets, positions, query text, and query-to-result associations for automated verification and audit. It never contains the API key. Keep it local; do not commit raw discovery reports.
