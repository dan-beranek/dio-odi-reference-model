# One-off Serper discovery audit

This is a local, manually run experiment. It does not add Serper to the scheduled SCF workflow and does not send results to GitHub Actions.

## What it does

1. Reads the current canonical discovery profile and registries from the repository checkout.
2. Sends the profile's generated queries to the Serper Google Search API, appending `-site:danielberanek.cz` to each request.
3. Reads only the `organic[].link` field from each Serper response. Serper titles, snippets, positions, rankings, and query-to-result associations are discarded.
4. Fetches each public source page directly using the existing SSRF-safe primary-page fetcher.
5. Applies the canonical DIO/ODI relevance and classification logic to the independently fetched page metadata.
6. Writes a local JSON review file. It does not change the SCF feed, external-reception registry, or any other canonical file.

The default profile currently produces 25 query requests. The default is five organic URLs per query, so at most 125 source URLs are considered before deduplication and first-party filtering. The run is a point-in-time discovery sample, not exhaustive Google coverage.

## Run locally

Requires Python 3.10+ and only the Python standard library. Run from the repository root:

```powershell
python scripts/run_serper_one_off.py
```

The script asks for the API key using hidden terminal input. Alternatively, set `SERPER_API_KEY` in the current PowerShell session before running it. Do not put the key into a source file, command-line argument, issue, pull request, or chat.

Default output:

```text
.local/serper-one-off-review.json
```

The `.local/` directory is ignored by Git. The report contains only metadata parsed from the original source pages, candidate classifications, source URLs, and aggregate request counts. It does not contain Serper response metadata, outbound query strings, query IDs, or query-to-candidate associations. Keep the report local until its candidates have been reviewed.

The default market is `gl=us` and language is `hl=en`. Change them only deliberately, for example:

```powershell
python scripts/run_serper_one_off.py --gl cz --hl en
```

No automatic retries are performed, to avoid unnecessary credit consumption. A failed request is counted and the run continues unless Serper reports an authentication or rate-limit status. Each returned URL is fetched independently; the original SERP text is never used as evidence.
