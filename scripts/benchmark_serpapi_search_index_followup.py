#!/usr/bin/env python3
"""Compare SerpApi Search Index web, Boolean-query, catalogue, and publication search.

Search API metadata is transient. Only candidate URLs are retained long enough to
fetch original public pages. The output contains aggregate per-group metrics and
metadata parsed from those original pages; it never stores raw SERPs or which query
returned a particular URL.
"""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import prepare_scf_discovery_candidates as discovery  # noqa: E402


ENDPOINT = "https://serpapi.com/search"
RESULTS_PER_QUERY = 10
MAX_SOURCE_PAGES = 240
REQUEST_TIMEOUT = 35

QUERY_GROUPS = {
    "exact_phrases": [
        {"q": '"Digital Identity Optimization (DIO)"',
         "checks": {"all": ["Digital Identity Optimization"]}},
        {"q": '"Ontology of Digital Identity (ODI)"',
         "checks": {"all": ["Ontology of Digital Identity"]}},
        {"q": '"DIO/ODI Reference Model"',
         "checks": {"all": ["DIO/ODI", "Reference Model"]}},
        {"q": '"Semantic Connectome" "DIO/ODI"',
         "checks": {"all": ["Semantic Connectome", "DIO/ODI"]}},
        {"q": '"Reconstruction Failure Modes"',
         "checks": {"all": ["Reconstruction Failure Modes"]}},
        {"q": '"Entity Resolution Crisis"',
         "checks": {"all": ["Entity Resolution Crisis"]}},
        {"q": '"Constraining the Commit Boundary: A DIO/ODI-Informed Authorization Guardrail for Agentic Entity Resolution"',
         "checks": {"all": ["Constraining the Commit Boundary"]}},
        {"q": '"The Match Is Easy, the Merge Is Not"',
         "checks": {"all": ["The Match Is Easy", "Merge Is Not"]}},
    ],
    "boolean_operators": [
        {"q": '"DIO/ODI" AND "Daniel Beránek"',
         "checks": {"all": ["DIO/ODI", "Daniel Beránek"]}, "operator": "AND"},
        {"q": '"Ontology of Digital Identity" OR "DIO/ODI"',
         "checks": {"any": ["Ontology of Digital Identity", "DIO/ODI"]}, "operator": "OR"},
        {"q": '"DIO/ODI" NOT cricket',
         "checks": {"all": ["DIO/ODI"], "none": ["cricket"]}, "operator": "NOT"},
        {"q": '"DIO/ODI" -cricket',
         "checks": {"all": ["DIO/ODI"], "none": ["cricket"]}, "operator": "minus"},
        {"q": '("Digital Identity Optimization" OR "Ontology of Digital Identity") AND "Daniel Beránek"',
         "checks": {"any": ["Digital Identity Optimization", "Ontology of Digital Identity"],
                    "all": ["Daniel Beránek"]}, "operator": "combined"},
    ],
    "mcp_catalogue_discovery": [
        {"q": 'site:mcpservers.org "DIO/ODI MCP"',
         "checks": {"all": ["DIO/ODI MCP"]}, "expected_host": "mcpservers.org"},
        {"q": 'site:glama.ai "DIO/ODI MCP"',
         "checks": {"all": ["DIO/ODI MCP"]}, "expected_host": "glama.ai"},
        {"q": 'site:lobehub.com "DIO/ODI MCP"',
         "checks": {"all": ["DIO/ODI MCP"]}, "expected_host": "lobehub.com"},
        {"q": '"dan-beranek-dio-odi-mcp"',
         "checks": {"all": ["dan-beranek-dio-odi-mcp"]}},
        {"q": '"mcp.danielberanek.cz"',
         "checks": {"all": ["mcp.danielberanek.cz"]}},
    ],
}

PUBLICATION_QUERIES = [
    '"Digital Identity Optimization"',
    '"Ontology of Digital Identity"',
    '"Semantic Connectome"',
    '"Reconstruction Failure Modes"',
    '"Constraining the Commit Boundary"',
    '"DIO/ODI"',
]


def search_index(query: str, api_key: str, *, corpus: str) -> tuple[list[dict], str | None]:
    params = {
        "engine": "search_index",
        "q": query,
        "type": corpus,
        "num": str(RESULTS_PER_QUERY),
        "api_key": api_key,
    }
    request = Request(
        f"{ENDPOINT}?{urlencode(params)}",
        headers={"Accept": "application/json", "User-Agent": discovery.USER_AGENT},
    )
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            raw = response.read(discovery.MAX_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        return [], f"HTTP {exc.code}"
    except (URLError, TimeoutError, OSError) as exc:
        return [], type(exc).__name__

    if len(raw) > discovery.MAX_RESPONSE_BYTES:
        return [], "response-too-large"
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return [], "invalid-json"
    if not isinstance(payload, dict):
        return [], "invalid-response"

    metadata = payload.get("search_metadata")
    if isinstance(metadata, dict):
        status = metadata.get("status")
        if status and status != "Success":
            return [], "provider-status-error"

    result_key = "publication_results" if corpus == "publication" else "organic_results"
    results = payload.get(result_key, [])
    if not isinstance(results, list):
        return [], f"missing-{result_key}"
    return [item for item in results if isinstance(item, dict)], None


def result_url(result: dict) -> str:
    value = result.get("link") or result.get("url")
    return discovery.normalise_url(value) if isinstance(value, str) else ""


def markdown_cell(value: object) -> str:
    return " ".join(str(value or "").replace("|", r"\|").split())


def evaluate_check(text: str, checks: dict) -> bool:
    folded = discovery.normalise_text(text)
    all_terms = checks.get("all", [])
    any_terms = checks.get("any", [])
    none_terms = checks.get("none", [])
    if any(discovery.normalise_text(term) not in folded for term in all_terms):
        return False
    if any_terms and not any(discovery.normalise_text(term) in folded for term in any_terms):
        return False
    if any(discovery.normalise_text(term) in folded for term in none_terms):
        return False
    return True


def main() -> int:
    api_key = os.environ.get("SERPAPI_API_KEY", "").strip()
    if not api_key:
        print("SERPAPI_API_KEY is not configured.", file=sys.stderr)
        return 2

    # URL -> transient checks attached to the URL. This mapping is discarded
    # after aggregation; no individual query is written to the report.
    locators: dict[str, list[dict]] = defaultdict(list)
    group_metrics: dict[str, dict] = {}
    operator_checks: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    operator_result_checks: dict[str, dict[str, int]] = defaultdict(
        lambda: {"results_observed": 0, "title_snippet_matching_expected_terms": 0}
    )
    site_filter_checks: dict[str, dict[str, int]] = defaultdict(
        lambda: {"requests": 0, "results_observed": 0, "results_on_expected_domain": 0}
    )
    errors: list[dict[str, str]] = []

    for group, query_specs in QUERY_GROUPS.items():
        attempted = succeeded = raw_count = 0
        urls_seen: set[str] = set()
        for spec in query_specs:
            attempted += 1
            results, error = search_index(spec["q"], api_key, corpus="web")
            if error:
                errors.append({"group": group, "error": error})
                continue
            succeeded += 1
            raw_count += len(results)
            if spec.get("expected_host"):
                host_key = spec["expected_host"]
                site_filter_checks[host_key]["requests"] += 1
            for item in results:
                url = result_url(item)
                if spec.get("expected_host"):
                    host_key = spec["expected_host"]
                    site_filter_checks[host_key]["results_observed"] += 1
                    result_host = (urlparse(url).hostname or "").casefold() if url else ""
                    if result_host == host_key or result_host.endswith("." + host_key):
                        site_filter_checks[host_key]["results_on_expected_domain"] += 1
                if spec.get("operator"):
                    op = spec["operator"]
                    operator_result_checks[op]["results_observed"] += 1
                    snippet = " ".join(
                        str(item.get(key) or "") for key in ("title", "snippet")
                    )
                    if evaluate_check(snippet, spec["checks"]):
                        operator_result_checks[op]["title_snippet_matching_expected_terms"] += 1
                if not url or discovery.is_first_party_url(url):
                    continue
                urls_seen.add(url)
                locators[url].append(spec["checks"])
                if spec.get("operator"):
                    operator_checks[spec["operator"]].append((url, spec["checks"]))
        group_metrics[group] = {
            "requests_attempted": attempted,
            "requests_succeeded": succeeded,
            "results_observed_transient": raw_count,
            "unique_source_urls": len(urls_seen),
        }

    publication_attempted = publication_succeeded = publication_count = 0
    publication_with_authors = publication_with_cited_by = 0
    publication_field_presence: dict[str, int] = defaultdict(int)
    publication_urls: set[str] = set()
    for query in PUBLICATION_QUERIES:
        publication_attempted += 1
        results, error = search_index(query, api_key, corpus="publication")
        if error:
            errors.append({"group": "publication_corpus", "error": error})
            continue
        publication_succeeded += 1
        publication_count += len(results)
        for item in results:
            for field in ("result_id", "publication_info", "resources", "inline_links"):
                if field in item:
                    publication_field_presence[field] += 1
            info = item.get("publication_info")
            if isinstance(info, dict):
                publication_field_presence["publication_info.summary"] += int(bool(info.get("summary")))
                publication_field_presence["publication_info.authors"] += int(
                    isinstance(info.get("authors"), list) and bool(info.get("authors"))
                )
            inline = item.get("inline_links")
            if isinstance(inline, dict):
                publication_field_presence["inline_links.cited_by"] += int(
                    isinstance(inline.get("cited_by"), dict)
                )
            info = info if isinstance(info, dict) else {}
            authors = info.get("authors")
            if isinstance(authors, list) and authors:
                publication_with_authors += 1
            inline = item.get("inline_links")
            cited_by = inline.get("cited_by") if isinstance(inline, dict) else None
            if isinstance(cited_by, dict) and cited_by.get("total") is not None:
                publication_with_cited_by += 1
            url = result_url(item)
            if not url or discovery.is_first_party_url(url):
                continue
            publication_urls.add(url)
            locators[url].append({"publication": True})

    # Evaluate whether Boolean operators appear to constrain returned pages.
    # This is a heuristic based on fetched page text, not parser certification.
    all_urls = list(locators)
    truncated = len(all_urls) > MAX_SOURCE_PAGES
    selected_urls = all_urls[:MAX_SOURCE_PAGES]
    candidates: list[dict] = []
    page_text_by_url: dict[str, str] = {}
    page_failures = 0
    failed_source_urls: list[str] = []

    def fetch_one(source_url: str):
        # Retry transient timeouts, connection resets, and temporary upstream errors.
        # Only the final page observation is retained; individual attempts are aggregate-only.
        attempts = 0
        for attempt in range(1, 4):
            attempts = attempt
            try:
                page = discovery.fetch_primary_page(source_url, timeout=8)
            except Exception:
                page = None
            if page:
                return source_url, page, attempts
            if attempt < 3:
                time.sleep(1.25 * attempt)
        return source_url, None, attempts

    fetch_attempts_total = fetch_retries = 0
    with ThreadPoolExecutor(max_workers=12) as executor:
        futures = {executor.submit(fetch_one, source_url): source_url for source_url in selected_urls}
        for future in as_completed(futures):
            source_url = futures[future]
            try:
                _, page, attempts = future.result()
            except Exception:
                page, attempts = None, 1
            fetch_attempts_total += attempts
            fetch_retries += max(0, attempts - 1)
            if not page:
                page_failures += 1
                failed_source_urls.append(source_url)
                continue
            resolved_url = discovery.normalise_url(page.get("url") or source_url)
            if not resolved_url or discovery.is_first_party_url(resolved_url):
                page_failures += 1
                failed_source_urls.append(source_url)
                continue
            title = page.get("title") or ""
            content = page.get("content") or ""
            joined = f"{title} {content}"
            page_text_by_url[source_url] = joined
            folded = discovery.normalise_text(joined)
            signals = [
                phrase for phrase in [
                    "Digital Identity Optimization",
                    "Ontology of Digital Identity",
                    "DIO/ODI",
                    "DIO/ODI MCP",
                    "DIO/ODI Reference Model",
                    "Semantic Connectome",
                    "Reconstruction Failure Modes",
                    "Entity Resolution Crisis",
                    "Constraining the Commit Boundary",
                    "The Match Is Easy",
                ]
                if discovery.normalise_text(phrase) in folded
            ]
            host = (urlparse(resolved_url).hostname or "").casefold()
            candidates.append({
                "title": title,
                "url": resolved_url,
                "domain": host,
                "published_date": page.get("published_date"),
                "authors": page.get("authors") or [],
                "description": page.get("public_description") or "",
                "relevance_signals": signals,
                "publication_candidate": source_url in publication_urls,
            })

    boolean_metrics = {}
    for operator, entries in operator_checks.items():
        checks_total = checks_passed = 0
        seen_pairs = set()
        for url, checks in entries:
            pair = (url, json.dumps(checks, sort_keys=True))
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            text_value = page_text_by_url.get(url)
            if text_value is None:
                continue
            checks_total += 1
            if evaluate_check(text_value, checks):
                checks_passed += 1
        boolean_metrics[operator] = {
            "source_pages_evaluable": checks_total,
            "source_pages_matching_expected_terms": checks_passed,
        }

    candidates.sort(
        key=lambda item: (
            -len(item["relevance_signals"]),
            not item["publication_candidate"],
            item["domain"],
            item["title"].casefold(),
            item["url"],
        )
    )

    report = {
        "provider": "SerpApi Search Index",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "query_group_metrics": group_metrics,
        "publication_corpus": {
            "requests_attempted": publication_attempted,
            "requests_succeeded": publication_succeeded,
            "results_observed_transient": publication_count,
            "results_with_structured_authors_transient": publication_with_authors,
            "results_with_cited_by_metadata_transient": publication_with_cited_by,
            "field_presence_transient": dict(publication_field_presence),
            "unique_source_urls": len(publication_urls),
        },
        "boolean_operator_page_content_checks": boolean_metrics,
        "boolean_operator_result_snippet_checks": dict(operator_result_checks),
        "site_filter_domain_checks": dict(site_filter_checks),
        "unique_source_urls_observed": len(all_urls),
        "source_page_fetch_limit": MAX_SOURCE_PAGES,
        "source_page_fetch_limit_reached": truncated,
        "source_pages_attempted": len(selected_urls),
        "source_page_fetch_attempts_total": fetch_attempts_total,
        "source_page_fetch_retries": fetch_retries,
        "source_pages_retrieved": len(candidates),
        "source_page_fetch_failures": page_failures,
        # Short-lived operational locators for alternate retrieval; no SERP metadata or query provenance.
        "failed_source_urls_transient": sorted(set(failed_source_urls)),
        "errors": errors,
        "candidates": candidates,
    }

    output_dir = Path(os.environ.get("SERPAPI_OUTPUT_DIR", "serpapi-search-index-followup"))
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "serpapi-search-index-followup.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# SerpApi Search Index follow-up benchmark",
        "",
        "Search-result titles, snippets, ranking, scores, and individual query-to-URL "
        "provenance were discarded. Query groups are reported only in aggregate. "
        "Candidate metadata below comes from independently fetched source pages.",
        "",
        "## Query-group coverage",
        "",
        "| Group | Requests | Successful | Results observed (transient) | Unique URLs |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, metrics in group_metrics.items():
        lines.append(
            f"| {name} | {metrics['requests_attempted']} | "
            f"{metrics['requests_succeeded']} | "
            f"{metrics['results_observed_transient']} | {metrics['unique_source_urls']} |"
        )
    lines.extend([
        "",
        "## Publication corpus",
        "",
        f"- Requests: **{publication_succeeded}/{publication_attempted} succeeded**",
        f"- Results observed (transient): **{publication_count}**",
        f"- Results with structured authors (transient): **{publication_with_authors}**",
        f"- Results with cited-by metadata (transient): **{publication_with_cited_by}**",
        f"- Unique source URLs: **{len(publication_urls)}**",
        f"- Structured publication fields present (transient): **{dict(publication_field_presence)}**",
        "",
        "## Boolean-operator check",
        "",
        "The API documentation specifies a free-text query parameter but does not "
        "document Boolean semantics. This section checks whether fetched pages "
        "match the intended terms; it is a heuristic, not a parser certification.",
        "",
        "| Operator | Pages evaluable | Pages matching expected conditions |",
        "|---|---:|---:|",
    ])
    for operator, metrics in boolean_metrics.items():
        lines.append(
            f"| {operator} | {metrics['source_pages_evaluable']} | "
            f"{metrics['source_pages_matching_expected_terms']} |"
        )
    lines.extend([
        "",
        "Result-title/snippet checks (transient):",
        "",
        "| Operator | Results examined | Results matching expected conditions |",
        "|---|---:|---:|",
    ])
    for operator, metrics in operator_result_checks.items():
        lines.append(
            f"| {operator} | {metrics['results_observed']} | "
            f"{metrics['title_snippet_matching_expected_terms']} |"
        )
    lines.extend([
        "",
        "Site-filter domain checks (transient):",
        "",
        "| Expected host | Requests | Results | Results on expected host |",
        "|---|---:|---:|---:|",
    ])
    for host, metrics in site_filter_checks.items():
        lines.append(
            f"| {host} | {metrics['requests']} | {metrics['results_observed']} | "
            f"{metrics['results_on_expected_domain']} |"
        )
    lines.extend([
        "",
        "## Source-page retrieval",
        "",
        f"- Unique source URLs: **{len(all_urls)}**",
        f"- Retrieved original pages: **{len(candidates)}/{len(selected_urls)}**",
        f"- HTTP fetch attempts including retries: **{fetch_attempts_total}**",
        f"- Retries after an initial failure: **{fetch_retries}**",
        f"- Failed page fetches after retries: **{page_failures}**",
        f"- Fetch limit reached: **{'yes' if truncated else 'no'}**",
        "",
        "## Retrieved source pages",
        "",
    ])
    if candidates:
        lines.extend([
            "| Source page | Domain | Published | Signals | Publication result |",
            "|---|---|---:|---|---:|",
        ])
        for item in candidates:
            title = markdown_cell(item["title"]) or "(untitled source page)"
            url = item["url"].replace(" ", "%20").replace(")", "%29")
            signals = ", ".join(item["relevance_signals"]) or "none"
            lines.append(
                f"| [{title}]({url}) | {markdown_cell(item['domain'])} | "
                f"{markdown_cell(item['published_date']) or '—'} | "
                f"{markdown_cell(signals)} | "
                f"{'yes' if item['publication_candidate'] else 'no'} |"
            )
            if item["description"]:
                lines.append(f"\n{markdown_cell(item['description'])}\n")
    else:
        lines.append("No independently retrievable source pages were found.")

    if errors:
        lines.extend(["", "## Provider errors", ""])
        for error in errors:
            lines.append(f"- **{error['group']}**: {error['error']}")

    (output_dir / "serpapi-search-index-followup.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    print(
        "Search Index follow-up complete: "
        f"{sum(x['requests_succeeded'] for x in group_metrics.values())}/"
        f"{sum(x['requests_attempted'] for x in group_metrics.values())} web and "
        f"{publication_succeeded}/{publication_attempted} publication requests; "
        f"{len(candidates)} primary source pages retrieved."
    )
    return 0 if all(x["requests_succeeded"] == x["requests_attempted"] for x in group_metrics.values()) and publication_succeeded == publication_attempted else 1


if __name__ == "__main__":
    raise SystemExit(main())
