#!/usr/bin/env python3
"""Run a local, one-off Serper discovery pass without retaining SERP metadata.

The Serper response is used only to obtain transient source URLs. Each URL is
fetched independently with the existing SSRF-safe primary-page fetcher. The
local JSON report contains source-page-derived candidates only: no SERP title,
snippet, position, rank, query text, or query-to-candidate association.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import prepare_scf_discovery_candidates as discovery  # noqa: E402

SERPER_ENDPOINT = "https://google.serper.dev/search"
FIRST_PARTY_DOMAIN = "danielberanek.cz"


def build_serper_query(query: str) -> str:
    """Add the Google exclusion operator for the first-party domain."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query must be a non-empty string")
    exclusion = f"-site:{FIRST_PARTY_DOMAIN}"
    if exclusion.casefold() in query.casefold():
        return query.strip()
    return f"{query.strip()} {exclusion}"


def search_serper_private(
    queries: list[dict[str, str]],
    api_key: str,
    *,
    gl: str = "us",
    hl: str = "en",
    results_per_query: int = 5,
    fetch_json: Callable[..., Any] | None = None,
    fetch_page: Callable[..., Any] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Use Serper URLs transiently, retaining only pages fetched from their source."""
    if not api_key or not api_key.strip():
        raise ValueError("A Serper API key is required")
    if not 1 <= results_per_query <= 10:
        raise ValueError("results_per_query must be between 1 and 10")

    request_json = fetch_json or discovery.fetch_json
    fetch_source_page = fetch_page or discovery.fetch_primary_page
    source_pages: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    attempted = 0
    succeeded = 0
    failed = 0
    page_fetch_failed = 0
    first_party_excluded = 0

    for query in queries:
        attempted += 1
        try:
            response = request_json(
                SERPER_ENDPOINT,
                method="POST",
                headers={
                    "X-API-KEY": api_key,
                    "Content-Type": "application/json",
                },
                payload={
                    "q": build_serper_query(query["query"]),
                    "num": results_per_query,
                    "gl": gl,
                    "hl": hl,
                },
                timeout=25,
            )
            if not isinstance(response, dict) or response.get("error"):
                failed += 1
                continue
            organic = response.get("organic", [])
            if not isinstance(organic, list):
                failed += 1
                continue
            succeeded += 1
        except discovery.DiscoveryError as exc:
            failed += 1
            # Invalid credentials or rate limits are not helped by spending the
            # remaining quota on identical requests. Never persist provider text.
            detail = str(exc)
            if any(code in detail for code in ("HTTP 401", "HTTP 403", "HTTP 429")):
                break
            continue

        for result in organic[:results_per_query]:
            if not isinstance(result, dict):
                continue

            # Deliberately read only the source URL. Serper title/snippet/position
            # and every other result field are neither copied nor logged.
            locator = result.get("link")
            if not isinstance(locator, str) or not locator.strip():
                continue
            locator = locator.strip()

            if discovery.is_first_party_url(locator):
                first_party_excluded += 1
                continue

            clean_locator = discovery.normalise_url(locator)
            if not clean_locator or clean_locator in seen_urls:
                continue
            seen_urls.add(clean_locator)

            try:
                page = fetch_source_page(locator)
            except discovery.DiscoveryError:
                page = None
            if not isinstance(page, dict):
                page_fetch_failed += 1
                continue

            page_url = page.get("url") or locator
            if discovery.is_first_party_url(page_url):
                first_party_excluded += 1
                continue

            # Only independently fetched source-page metadata leaves this loop.
            source_pages.append(page)
            time.sleep(0.1)

        # A small delay keeps the one-off run polite; no automatic retries.
        time.sleep(0.15)

    stats = {
        "queries_attempted": attempted,
        "requests_succeeded": succeeded,
        "requests_failed": failed,
        "source_pages_fetched": len(source_pages),
        "source_pages_not_retrieved": page_fetch_failed,
        "first_party_urls_excluded": first_party_excluded,
    }
    return source_pages, stats


def build_candidate_records(
    source_pages: list[dict[str, Any]],
    *,
    profile: dict[str, Any],
    context: dict[str, Any],
) -> list[dict[str, Any]]:
    """Resolve and classify only metadata obtained from independently fetched pages."""
    private_query = {"id": "", "query": "", "group": "private-discovery"}
    observations: list[dict[str, Any]] = []

    for page in source_pages:
        page_url = page.get("url") if isinstance(page, dict) else None
        if discovery.is_first_party_url(page_url or ""):
            continue
        observation = discovery.resolve_result(
            page,
            provider="Primary source page",
            query=private_query,
            context=context,
            identity_phrases=profile.get("identity_phrases", []),
            concept_anchors=profile.get("concept_anchors", []),
        )
        if observation:
            observations.append(observation)

    candidates = discovery.merge_observations(observations)
    for candidate in candidates:
        classification = discovery.classify_candidate(candidate, context)
        candidate["discovery_class"] = classification["category"]
        candidate["discovery_subclass"] = classification["subcategory"]
        candidate["classification_confidence"] = classification["confidence"]
        candidate["classification_basis"] = classification["basis"]
    return candidates


def load_canonical_context() -> tuple[dict[str, Any], dict[str, Any]]:
    """Load the repository's local canonical profile and identity registries."""
    profile = discovery.read_json("discovery/query-profile.json")
    works = discovery.read_json("metadata/works.json")
    distributions = discovery.read_json("metadata/distributions.json")
    external_reception = discovery.read_json("metadata/external-reception.json")
    application_mappings = discovery.read_json("metadata/application-mappings.json")
    feed = discovery.read_json("semantic-change-feed/events.json")
    research_genealogy = discovery.read_json("metadata/research-genealogy.json")
    keywords = discovery.read_json("metadata/keywords.json")

    canonical_terms = {
        discovery.normalise_text(term)
        for chunk in keywords.get("chunks", {}).values()
        if isinstance(chunk, dict)
        for term in chunk.get("terms", [])
        if isinstance(term, str)
    }
    invalid_anchors = [
        anchor for anchor in profile.get("concept_anchors", [])
        if not any(
            f" {discovery.normalise_text(anchor)} " in f" {term} "
            for term in canonical_terms
        )
    ]
    if invalid_anchors:
        raise discovery.DiscoveryError(
            "Concept anchors are missing from the canonical keyword grammar"
        )

    context = discovery.build_known_context(
        works,
        distributions,
        external_reception,
        application_mappings,
        feed,
        research_genealogy=research_genealogy,
    )
    author = works.get("author", {}) if isinstance(works.get("author"), dict) else {}
    context["orcid_values"] = [author["orcid"]] if author.get("orcid") else []
    context["author_names"] = [author["name"]] if author.get("name") else []

    # Preserve the source data needed for result resolution without re-reading it.
    context["_canonical_author_name"] = author.get("name", "")
    return profile, {"works": works, "context": context}


def run_audit(
    api_key: str,
    *,
    gl: str = "us",
    hl: str = "en",
    results_per_query: int = 5,
) -> dict[str, Any]:
    """Run one Serper pass and return a source-page-only review report."""
    profile, loaded = load_canonical_context()
    works = loaded["works"]
    context = loaded["context"]
    queries = discovery.build_search_queries(profile, works)
    if not queries:
        raise discovery.DiscoveryError("The canonical query profile produced no queries")

    pages, stats = search_serper_private(
        queries,
        api_key,
        gl=gl,
        hl=hl,
        results_per_query=results_per_query,
    )
    if stats["requests_succeeded"] == 0:
        raise discovery.DiscoveryError(
            "Serper did not return any successful search response"
        )
    candidates = build_candidate_records(pages, profile=profile, context=context)

    categories = {
        category: sum(
            1 for item in candidates if item.get("discovery_class") == category
        )
        for category in (
            "author-corpus",
            "independent-external-reception",
            "external-registry-or-application",
            "unattributed-or-ambiguous",
        )
    }

    return {
        "report_type": "serper-one-off-primary-source-review",
        "report_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "search_provider": "Serper Google Search API",
        "search_market": gl,
        "search_language": hl,
        "query_profile_version": profile.get("profile_version"),
        "query_count": len(queries),
        "results_per_query": results_per_query,
        "provider_stats": stats,
        "candidate_count": len(candidates),
        "classification_counts": categories,
        "policy": {
            "first_party_domain_excluded": FIRST_PARTY_DOMAIN,
            "serp_metadata_retained": False,
            "query_text_retained": False,
            "query_to_candidate_mapping_retained": False,
            "automatic_registry_writes": False,
            "automatic_scf_writes": False,
            "candidates_require_primary_source_review": True,
        },
        "candidates": candidates,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run one private Serper pass and save only source-page-derived candidates."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".local" / "serper-one-off-review.json",
        help="Local output path (default: .local/serper-one-off-review.json)",
    )
    parser.add_argument(
        "--gl",
        default="us",
        help="Google country/market code (default: us)",
    )
    parser.add_argument(
        "--hl",
        default="en",
        help="Google interface language (default: en)",
    )
    parser.add_argument(
        "--results-per-query",
        type=int,
        default=5,
        help="Maximum organic source URLs to inspect per query (1-10, default: 5)",
    )
    args = parser.parse_args()

    api_key = os.environ.get("SERPER_API_KEY", "").strip()
    if not api_key:
        api_key = getpass.getpass("Serper API key (hidden input): ").strip()
    if not api_key:
        parser.error("No Serper API key supplied")

    try:
        report = run_audit(
            api_key,
            gl=args.gl,
            hl=args.hl,
            results_per_query=args.results_per_query,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except (discovery.DiscoveryError, OSError, ValueError) as exc:
        # Keep the API key, search strings, and provider response bodies out of
        # logs; display only a high-level failure reason.
        print(f"Serper audit failed: {type(exc).__name__}", file=sys.stderr)
        return 1

    print(
        "Serper audit complete: "
        f"{report['query_count']} queries, "
        f"{report['provider_stats']['source_pages_fetched']} source pages fetched, "
        f"{report['candidate_count']} review candidates."
    )
    print(f"Local report: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
