# Brave manual deep search

This is a manual, review-only deep-search tool for one focused query. It is separate from the scheduled SCF Discovery workflow and does not change that workflow's small per-query Brave result limit.

**Temporary budget guard:** manual runs do not call Brave Search through 31 December 2026 (`Europe/Prague` time). The script exits successfully with a pause notice and automatically becomes available again on 1 January 2027.

## Run

1. Open **Actions → Brave manual deep search** in the repository.
2. Select **Run workflow**.
3. Enter one focused query. The default is `"arXiv:2610.37407"`.
4. Choose 1, 3, 5 or 10 pages and start the workflow.

The workflow requests up to 20 results per page. Brave uses zero-based page offsets from 0 to 9, so the maximum run is 200 result positions. The script follows `query.more_results_available` and stops early when Brave says there are no more pages. Pages can overlap; duplicate URLs are skipped before source-page fetching.

## What is retained

Brave Search result URLs are used only as transient locators. Brave result titles, descriptions/snippets, ranking, scores and per-result query provenance are not written to the report. Each external URL is fetched directly using the existing public-URL validation and redirect checks. Candidate title, date, author metadata and short description are parsed from the original source page.

The output includes source-page URLs, DIO/ODI relevance signals, reference status, and a cautious discovery classification. It is a review queue, not proof of citation, independent reception, implementation, adoption or endorsement. The workflow never writes to the External Reception Registry or Semantic Change Feed.

## Output

Each run uploads a 30-day GitHub Actions artifact containing:

- `brave-deep-search.json` — structured source-page candidates and pagination counters;
- `brave-deep-search.md` — readable review report, also appended to the workflow run summary.

The existing `BRAVE_SEARCH_API_KEY` repository secret is reused. No new secret or dependency is required.
