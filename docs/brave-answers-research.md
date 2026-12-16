# Brave Answers manual research

This workflow adds a separate, optional research layer to DIO/ODI discovery. It is not part of the scheduled backlink-discovery pipeline.

## Activation

Add a repository Actions secret named BRAVE_ANSWERS_API_KEY containing the API key created for the Answers plan. Keep BRAVE_SEARCH_API_KEY and BRAVE_ADMIN_API_KEY unchanged. This workflow does not migrate or replace either key.

Start **Brave Answers manual research** from GitHub Actions → Workflows → Run workflow. Supply one question per line, up to five questions per run. It is manual-dispatch only; no scheduled or automatic requests are made. The country input defaults to CZ.

## Request and rate-limit policy

- Uses the Answers chat-completions endpoint with a plan-specific key.
- Sends exactly one user message per API request, as required by the endpoint.
- Enables citations and explicitly enables streaming so citation metadata is returned.
- Keeps research mode disabled for the initial pilot. Research mode performs iterative multi-search and has a materially higher and less predictable usage profile.
- Executes requests sequentially with at least 600 ms between request starts. The Answers plan currently documents a default limit of two requests per second. A 429 RATE_LIMITED response is retried with bounded backoff; monthly quota and credit errors are not retried.
- The limit is enforced at subscription/plan level, not independently per key. A second key does not create a second rate-limit pool.

The workflow accepts at most five questions per run. Keep runs deliberate and use the monthly spending controls configured in the Brave dashboard.

## Output and evidence policy

Each run uploads a JSON report and a Markdown report as a 30-day GitHub Actions artifact. The output retains the question, generated answer, citation URLs/snippets, and usage metadata where returned by the API.

Answers output is AI-generated research assistance. It is not treated as primary evidence, verified backlink data, proof of adoption, or a confirmed external-reception event. Citation URLs must be opened and checked against the original source. The workflow never writes to the Semantic Change Feed, External Reception Registry, or any canonical metadata, and does not commit its outputs to the repository.

## Official Brave references

- https://api-dashboard.search.brave.com/documentation/services/answers
- https://api-dashboard.search.brave.com/api-reference/ai/answers
- https://api-dashboard.search.brave.com/documentation/guides/rate-limiting
- https://api-dashboard.search.brave.com/documentation/pricing
