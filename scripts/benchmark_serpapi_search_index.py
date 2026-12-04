#!/usr/bin/env python3
"""Bounded, review-only benchmark of SerpApi's first-party Search Index.

Search result titles, snippets, positions, scores, and query-to-result links are
used only in memory. Result URLs are transient locators: candidate metadata is
retained only after independently fetching and parsing each public source page.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import prepare_scf_discovery_candidates as discovery


ENDPOINT = "https://serpapi.com/search"
RESULTS_PER_QUERY = 20
MAX_SOURCE_PAGES = 120
REQUEST_TIMEOUT = 35

# Fixed, bounded benchmark set. Query text is never written to the report.
QUERIES = [
    ("Digital Identity Optimization", "standard"),
    ('"Digital Identity Optimization"', "standard"),
    ("Ontology of Digital Identity", "standard"),
    ('"DIO/ODI"', "standard"),
    ('"DIO/ODI MCP"', "standard"),
    ('"Constraining the Commit Boundary"', "standard"),
    ("Digital Identity Optimization", "deep"),
    ('"DIO/ODI MCP"', "deep"),
]

SIGNAL_PHRASES = [
    "Digital Identity Optimization",
    "Ontology of Digital Identity",
    "DIO/ODI",
    "DIO/ODI MCP",
    "Semantic Connectome",
    "Constraining the Commit Boundary",
]


def search_index(query: str, api_key: str, mode: str) -> tuple[list[dict], str | None]:
    params = {
        "engine": "search_index",
        "q": query,
        "num": str(RESULTS_PER_QUERY),
        "api_key": api_key,
    }
    if mode == "deep":
        params["mode"] = "deep"
    request = Request(
        f"{ENDPOINT}?{urlencode(params)}",
        headers={
            "Accept": "application/json",
            "User-Agent": discovery.USER_AGENT,
        },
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
    results = payload.get("organic_results", [])
    if not isinstance(results, list):
        return [], "missing-organic-results"
    return [item for item in results if isinstance(item, dict)], None


def markdown_cell(value: object) -> str:
    text = str(value or "").replace("|", r"\|")
    return " ".join(text.split())


def main() -> int:
    api_key = os.environ.get("SERPAPI_API_KEY", "").strip()
    if not api_key:
        print("SERPAPI_API_KEY is not configured.", file=sys.stderr)
        return 2

    attempted = 0
    succeeded = 0
    raw_results = 0
    first_party_excluded = 0
    errors: list[dict[str, str]] = []
    locators: dict[str, None] = {}

    for query, mode in QUERIES:
        attempted += 1
        results, error = search_index(query, api_key, mode)
        if error:
            errors.append({"stage": "search", "error": error})
            continue
        succeeded += 1
        raw_results += len(results)
        for result in results:
            candidate_url = result.get("link") or result.get("url")
            if not isinstance(candidate_url, str):
                continue
            clean_url = discovery.normalise_url(candidate_url)
            if not clean_url:
                continue
            if discovery.is_first_party_url(clean_url):
                first_party_excluded += 1
                continue
            locators.setdefault(clean_url, None)

    unique_urls = list(locators)
    truncated = len(unique_urls) > MAX_SOURCE_PAGES
    selected_urls = unique_urls[:MAX_SOURCE_PAGES]

    candidates: list[dict] = []
    page_failures = 0
    for source_url in selected_urls:
        page = discovery.fetch_primary_page(source_url)
        if not page:
            page_failures += 1
            continue

        resolved_url = discovery.normalise_url(page.get("url") or source_url)
        if not resolved_url or discovery.is_first_party_url(resolved_url):
            page_failures += 1
            continue

        content = " ".join(
            str(value or "") for value in (page.get("title"), page.get("content"))
        )
        folded_content = discovery.normalise_text(content)
        signals = [
            phrase for phrase in SIGNAL_PHRASES
            if discovery.normalise_text(phrase) in folded_content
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
        })

    candidates.sort(
        key=lambda item: (
            -len(item["relevance_signals"]),
            item["domain"],
            item["title"].casefold(),
            item["url"],
        )
    )

    report = {
        "provider": "SerpApi Search Index",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "search_requests_attempted": attempted,
        "search_requests_succeeded": succeeded,
        "raw_result_count_transient": raw_results,
        "first_party_urls_excluded": first_party_excluded,
        "unique_source_urls_observed": len(unique_urls),
        "source_page_fetch_limit": MAX_SOURCE_PAGES,
        "source_page_fetch_limit_reached": truncated,
        "source_pages_attempted": len(selected_urls),
        "source_pages_retrieved": len(candidates),
        "source_page_fetch_failures": page_failures,
        "errors": errors,
        "candidates": candidates,
    }

    output_dir = Path(os.environ.get("SERPAPI_OUTPUT_DIR", "serpapi-search-index-output"))
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "serpapi-search-index-benchmark.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    lines = [
        "# SerpApi Search Index benchmark",
        "",
        f"- Search requests: **{succeeded}/{attempted} succeeded**",
        f"- Search results observed (transient): **{raw_results}**",
        f"- Unique source URLs: **{len(unique_urls)}**",
        f"- First-party URLs excluded: **{first_party_excluded}**",
        f"- Original pages retrieved: **{len(candidates)}/{len(selected_urls)}**",
        f"- Page-fetch failures: **{page_failures}**",
        f"- Fetch limit reached: **{'yes' if truncated else 'no'}**",
        "",
        "Only URLs were used from Search Index responses. Titles, dates, authors, "
        "descriptions, and relevance signals below were parsed from independently "
        "fetched source pages. Search-result titles, snippets, ranks, scores, and "
        "per-result query provenance were discarded.",
        "",
        "## Retrieved source pages",
        "",
    ]
    if candidates:
        lines.extend([
            "| Source page | Domain | Published | Signals |",
            "|---|---|---:|---:|",
        ])
        for item in candidates:
            title = markdown_cell(item["title"]) or "(untitled source page)"
            url = item["url"].replace(" ", "%20").replace(")", "%29")
            signals = ", ".join(item["relevance_signals"]) or "none"
            lines.append(
                f"| [{title}]({url}) | {markdown_cell(item['domain'])} | "
                f"{markdown_cell(item['published_date']) or '—'} | "
                f"{markdown_cell(signals)} |"
            )
            if item["description"]:
                lines.append(f"\n{markdown_cell(item['description'])}\n")
    else:
        lines.append("No independently retrievable source pages were found.")

    if errors:
        lines.extend(["", "## Provider errors", ""])
        for error in errors:
            lines.append(f"- {error['stage']}: {error['error']}")

    (output_dir / "serpapi-search-index-benchmark.md").write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )

    print(
        "SerpApi Search Index benchmark finished: "
        f"{succeeded}/{attempted} requests succeeded; "
        f"{len(candidates)} primary source pages retrieved."
    )
    return 0 if succeeded else 1


if __name__ == "__main__":
    raise SystemExit(main())
