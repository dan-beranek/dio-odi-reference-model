#!/usr/bin/env python3
"""Bounded four-engine SerpApi discovery pilot.

Search responses and query-to-URL relationships stay in memory only. The report
contains aggregate engine metrics and observations parsed from independently
fetched source pages. Raw SERPs, ranks, snippets, scores, and query provenance
are never written to disk or workflow logs.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import prepare_scf_discovery_candidates as discovery  # noqa: E402


ENDPOINT = "https://serpapi.com/search"
REQUEST_TIMEOUT = 40
RESULTS_PER_QUERY = 10
MAX_SOURCE_PAGES = 160
FETCH_WORKERS = 12

COMMON_QUERIES = [
    ("dio_exact", '"Digital Identity Optimization"'),
    ("odi_exact", '"Ontology of Digital Identity"'),
    ("dio_odi_author", '"DIO/ODI" "Daniel Beránek"'),
]

ENGINE_SPECS = {
    "bing": {
        "query_parameter": "q",
        "common_params": {"mkt": "en-US"},
        "localized_query": '"optimalizace digitální identity" "Daniel Beránek"',
        "localized_params": {"mkt": "cs-CZ"},
    },
    "yandex": {
        "query_parameter": "text",
        "common_params": {"yandex_domain": "yandex.ru", "lang": "ru"},
        "localized_query": 'оптимизация цифровой идентичности "DIO/ODI"',
        "localized_params": {"yandex_domain": "yandex.ru", "lang": "ru"},
    },
    "baidu": {
        "query_parameter": "q",
        "common_params": {"ct": "2"},
        "localized_query": '数字身份优化 "DIO/ODI"',
        "localized_params": {"ct": "2"},
    },
    "naver": {
        "query_parameter": "query",
        "common_params": {"where": "web"},
        "localized_query": '디지털 신원 최적화 "DIO/ODI"',
        "localized_params": {"where": "web"},
    },
}

RELEVANCE_PHRASES = [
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
    "optimalizace digitální identity",
    "оптимизация цифровой идентичности",
    "数字身份优化",
    "디지털 신원 최적화",
]


def organic_results(payload: dict) -> list[dict]:
    """Accept the organic-result key variants used by the search engines."""
    for key in ("organic_results", "web_results", "organic", "results"):
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
    return []


def result_url(result: dict) -> str:
    value = result.get("link") or result.get("url") or result.get("target")
    return discovery.normalise_url(value) if isinstance(value, str) else ""


def classify_exception(exc: Exception) -> str:
    if isinstance(exc, HTTPError):
        return f"http-{exc.code}"
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, URLError):
        return "network-error"
    return "request-error"


def search_once(engine: str, query: str, params: dict, api_key: str) -> tuple[list[dict], str | None]:
    spec = ENGINE_SPECS[engine]
    request_params = {
        "engine": engine,
        spec["query_parameter"]: query,
        **params,
        "api_key": api_key,
    }
    request = Request(
        f"{ENDPOINT}?{urlencode(request_params)}",
        headers={
            "Accept": "application/json",
            "User-Agent": discovery.USER_AGENT,
        },
    )
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            raw = response.read(discovery.MAX_RESPONSE_BYTES + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        return [], classify_exception(exc)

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
    if isinstance(payload.get("error"), str):
        return [], "provider-error"

    return organic_results(payload)[:RESULTS_PER_QUERY], None


def search_with_retry(engine: str, query: str, params: dict, api_key: str) -> tuple[list[dict], str | None, int]:
    retryable_prefixes = ("http-429", "http-5", "timeout", "network-error")
    last_error = None
    for attempt in range(1, 4):
        results, error = search_once(engine, query, params, api_key)
        if error is None:
            return results, None, attempt
        last_error = error
        if not error.startswith(retryable_prefixes) or attempt == 3:
            break
        time.sleep(2 * attempt)
    return [], last_error, attempt


def fetch_one(source_url: str) -> tuple[str, dict | None, int]:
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


def build_queries() -> list[tuple[str, str, dict]]:
    planned = []
    for engine, spec in ENGINE_SPECS.items():
        for group, query in COMMON_QUERIES:
            planned.append((engine, query, {**spec["common_params"], "_group": group}))
        planned.append((
            engine,
            spec["localized_query"],
            {**spec["localized_params"], "_group": "localized"},
        ))
    return planned


def main() -> int:
    api_key = os.environ.get("SERPAPI_API_KEY", "").strip()
    if not api_key:
        print("SERPAPI_API_KEY is not configured.", file=sys.stderr)
        return 2

    # These URL and engine associations exist only in process memory. No query
    # string or query-to-result mapping is emitted into the report.
    urls_by_engine: dict[str, set[str]] = {
        engine: set() for engine in ENGINE_SPECS
    }
    engines_by_url: dict[str, set[str]] = defaultdict(set)
    metrics = {
        engine: {
            "requests_planned": 4,
            "requests_succeeded": 0,
            "http_attempts": 0,
            "results_observed_transient": 0,
            "unique_source_urls": 0,
            "request_errors": {},
        }
        for engine in ENGINE_SPECS
    }

    for engine, query, query_params in build_queries():
        params = {key: value for key, value in query_params.items() if key != "_group"}
        results, error, attempts = search_with_retry(engine, query, params, api_key)
        engine_metrics = metrics[engine]
        engine_metrics["http_attempts"] += attempts
        if error:
            errors = engine_metrics["request_errors"]
            errors[error] = errors.get(error, 0) + 1
        else:
            engine_metrics["requests_succeeded"] += 1
            engine_metrics["results_observed_transient"] += len(results)
            for item in results:
                source_url = result_url(item)
                if not source_url or discovery.is_first_party_url(source_url):
                    continue
                urls_by_engine[engine].add(source_url)
                engines_by_url[source_url].add(engine)
        time.sleep(1.0)

    all_urls = sorted(engines_by_url)
    for engine in ENGINE_SPECS:
        metrics[engine]["unique_source_urls"] = len(urls_by_engine[engine])
        metrics[engine]["exclusive_source_urls"] = sum(
            1 for url in urls_by_engine[engine] if len(engines_by_url[url]) == 1
        )

    candidates: list[dict] = []
    failed_source_urls: list[str] = []
    fetch_attempts_total = 0
    fetch_retries = 0

    with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as executor:
        futures = {
            executor.submit(fetch_one, source_url): source_url
            for source_url in all_urls[:MAX_SOURCE_PAGES]
        }
        for future in as_completed(futures):
            source_url = futures[future]
            try:
                _, page, attempts = future.result()
            except Exception:
                page, attempts = None, 1
            fetch_attempts_total += attempts
            fetch_retries += max(0, attempts - 1)
            if not page:
                failed_source_urls.append(source_url)
                continue

            resolved_url = discovery.normalise_url(page.get("url") or source_url)
            if not resolved_url or discovery.is_first_party_url(resolved_url):
                failed_source_urls.append(source_url)
                continue

            folded = discovery.normalise_text(
                f"{page.get('title') or ''} {page.get('content') or ''}"
            )
            signals = [
                phrase for phrase in RELEVANCE_PHRASES
                if discovery.normalise_text(phrase) in folded
            ]
            host = (urlparse(resolved_url).hostname or "").casefold()
            candidates.append({
                "title": page.get("title") or "",
                "url": resolved_url,
                "domain": host,
                "published_date": page.get("published_date"),
                "authors": page.get("authors") or [],
                "description": page.get("public_description") or "",
                "relevance_signals": signals,
                "discovery_engines": sorted(engines_by_url[source_url]),
            })

    candidates.sort(key=lambda item: (
        -len(item["relevance_signals"]),
        item["domain"],
        item["title"].casefold(),
        item["url"],
    ))

    shared_urls = sum(1 for engines in engines_by_url.values() if len(engines) > 1)
    report = {
        "provider": "SerpApi",
        "pilot": "Bing, Yandex, Baidu, Naver",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "request_plan": {
            "queries_per_engine": 4,
            "engines": list(ENGINE_SPECS),
            "total_planned_requests": 16,
        },
        "engine_metrics": metrics,
        "cross_engine": {
            "unique_source_urls": len(all_urls),
            "urls_returned_by_multiple_engines": shared_urls,
            "urls_exclusive_to_one_engine": len(all_urls) - shared_urls,
        },
        "source_page_fetch": {
            "unique_source_urls_observed": len(all_urls),
            "source_page_fetch_limit": MAX_SOURCE_PAGES,
            "source_page_fetch_limit_reached": len(all_urls) > MAX_SOURCE_PAGES,
            "source_pages_attempted": min(len(all_urls), MAX_SOURCE_PAGES),
            "source_page_fetch_attempts_total": fetch_attempts_total,
            "source_page_fetch_retries": fetch_retries,
            "source_pages_retrieved": len(candidates),
            "source_page_fetch_failures": len(failed_source_urls),
        },
        "failed_source_urls_transient": sorted(set(failed_source_urls)),
        "candidates": candidates,
    }

    output_dir = ROOT / "serpapi-alternative-engines-pilot"
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "serpapi-alternative-engines-pilot.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    lines = [
        "# SerpApi alternative search engines pilot",
        "",
        f"Generated: {report['generated_at']}",
        "",
        "| Engine | Requests | Succeeded | Transient results | Unique URLs | Engine-exclusive URLs |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for engine, values in metrics.items():
        lines.append(
            f"| {engine} | {values['requests_planned']} | "
            f"{values['requests_succeeded']} | {values['results_observed_transient']} | "
            f"{values['unique_source_urls']} | {values['exclusive_source_urls']} |"
        )
    lines.extend([
        "",
        f"- Unique URLs across all engines: {len(all_urls)}",
        f"- URLs returned by multiple engines: {shared_urls}",
        f"- Source pages retrieved: {len(candidates)}",
        f"- Source page fetch failures: {len(failed_source_urls)}",
        "",
        "Search query strings, query-to-URL mappings, raw SERPs, snippets, ranks, "
        "and scores are not included. Candidate metadata comes from independently "
        "fetched source pages; failed URLs are temporary retrieval locators.",
        "",
    ])
    (output_dir / "serpapi-alternative-engines-pilot.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )

    print(
        "Alternative-engine pilot completed: "
        f"{sum(x['requests_succeeded'] for x in metrics.values())}/16 requests succeeded; "
        f"{len(all_urls)} unique source URLs; {len(candidates)} source pages retrieved."
    )
    if not any(x["requests_succeeded"] for x in metrics.values()):
        print("No engine request succeeded.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
