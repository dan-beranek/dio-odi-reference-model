#!/usr/bin/env python3
"""Run a high-recall Serper discovery pass and create a human-review queue.

Every organic result is retained as a separate review row with its query,
position, title, snippet, and URL. Search-result occurrences and different URLs
are not deduplicated before human review. Optional source-page fetching enriches
rows but never gates retention. This script never writes canonical registries
or the Semantic Change Feed.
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
    """Return the configured query verbatim; discovery must not narrow its scope."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query must be a non-empty string")
    return query.strip()


def search_serper_private(
    queries: list[dict[str, str]],
    api_key: str,
    *,
    gl: str | None = None,
    hl: str | None = None,
    results_per_query: int = 100,
    max_pages_per_query: int = 10,
    request_delay: float = 4.0,
    fetch_json: Callable[..., Any] | None = None,
    fetch_page: Callable[..., Any] | None = None,
    fetch_pages: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Retain every organic result across a bounded, paginated Serper search.

    Repeated hits are kept as separate rows with their query, page, and rank.
    A short page does not end pagination; only an empty page, request failure,
    or the explicit per-query page budget stops the loop.
    """
    if not api_key or not api_key.strip():
        raise ValueError("A Serper API key is required")
    if not 1 <= results_per_query <= 100:
        raise ValueError("results_per_query must be between 1 and 100")
    if not 1 <= max_pages_per_query <= 100:
        raise ValueError("max_pages_per_query must be between 1 and 100")
    if request_delay < 0:
        raise ValueError("request_delay must be non-negative")

    request_json = fetch_json or discovery.fetch_json
    fetch_source_page = fetch_page or discovery.fetch_primary_page
    review_rows: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    page_cache: dict[str, dict[str, Any] | None] = {}
    queries_attempted = 0
    requests_attempted = 0
    requests_succeeded = 0
    requests_failed = 0
    organic_results_seen = 0
    organic_results_without_url = 0
    organic_results_with_invalid_url = 0
    duplicate_url_occurrences = 0
    first_party_urls_included = 0
    source_pages_fetched = 0
    source_pages_not_retrieved = 0
    per_query_stats: list[dict[str, Any]] = []
    request_errors: list[dict[str, Any]] = []
    stop_all_queries = False

    for query in queries:
        if stop_all_queries:
            break
        queries_attempted += 1
        query_pages_requested = 0
        query_pages_with_results = 0
        query_results = 0
        stop_reason = "page-budget-reached"

        for page_number in range(1, max_pages_per_query + 1):
            payload: dict[str, Any] = {
                "q": build_serper_query(query["query"]),
                "num": results_per_query,
                "page": page_number,
            }
            # No default country or language is injected. Explicit overrides are
            # available only when the operator deliberately wants localization.
            if gl:
                payload["gl"] = gl
            if hl:
                payload["hl"] = hl

            requests_attempted += 1
            wait_seconds = request_delay
            try:
                response = request_json(
                    SERPER_ENDPOINT,
                    method="POST",
                    headers={
                        "X-API-KEY": api_key,
                        "Content-Type": "application/json",
                    },
                    payload=payload,
                    timeout=120,
                )
                if not isinstance(response, dict) or response.get("error"):
                    requests_failed += 1
                    stop_reason = "request-error"
                    request_errors.append({"query_id": query.get("id", ""), "page": page_number, "status_code": None, "reason": "invalid-or-error-response"})
                    stop_all_queries = True
                    break
                organic = response.get("organic", [])
                if not isinstance(organic, list):
                    requests_failed += 1
                    stop_reason = "invalid-organic-response"
                    request_errors.append({"query_id": query.get("id", ""), "page": page_number, "status_code": None, "reason": "organic-field-not-a-list"})
                    stop_all_queries = True
                    break
                requests_succeeded += 1
                query_pages_requested += 1
            except discovery.DiscoveryError as exc:
                requests_failed += 1
                stop_reason = "request-error"
                if exc.retry_after is not None:
                    wait_seconds = max(wait_seconds, exc.retry_after)
                request_errors.append({
                    "query_id": query.get("id", ""),
                    "page": page_number,
                    "status_code": exc.status_code,
                    "retry_after_seconds": exc.retry_after,
                    "reason": f"HTTP {exc.status_code}" if exc.status_code else "network-or-response-error",
                })
                stop_all_queries = True
                break
            finally:
                if wait_seconds:
                    time.sleep(wait_seconds)

            if not organic:
                stop_reason = "empty-page"
                break

            query_pages_with_results += 1
            for index, result in enumerate(organic, start=1):
                if not isinstance(result, dict):
                    continue
                organic_results_seen += 1
                query_results += 1

                locator_value = result.get("link")
                locator = (
                    locator_value.strip()
                    if isinstance(locator_value, str) and locator_value.strip()
                    else ""
                )
                search_observation = {
                    "provider": "Serper Google Search API",
                    "query_id": query.get("id", ""),
                    "query": query.get("query", ""),
                    "query_group": query.get("group", ""),
                    "page": page_number,
                    "position": result.get("position", index),
                    "title": str(result.get("title") or ""),
                    "snippet": str(result.get("snippet") or ""),
                    "date": result.get("date"),
                    "url": locator,
                }

                normalized_url = discovery.normalise_url(locator) if locator else ""
                if not locator:
                    organic_results_without_url += 1
                elif not normalized_url:
                    organic_results_with_invalid_url += 1

                source_page = None
                if normalized_url:
                    if normalized_url in seen_urls:
                        duplicate_url_occurrences += 1
                    else:
                        seen_urls.add(normalized_url)

                    if discovery.is_first_party_url(locator):
                        first_party_urls_included += 1

                    if fetch_pages:
                        if normalized_url not in page_cache:
                            try:
                                page = fetch_source_page(locator)
                            except discovery.DiscoveryError:
                                page = None
                            page_cache[normalized_url] = (
                                page if isinstance(page, dict) else None
                            )
                            if page_cache[normalized_url] is None:
                                source_pages_not_retrieved += 1
                            else:
                                source_pages_fetched += 1
                            time.sleep(0.1)
                        source_page = page_cache[normalized_url]

                # One row per organic result, including repeated URLs and failed
                # fetches. The human reviewer sees what Google returned and why.
                review_rows.append({
                    "discovered_url": locator,
                    "normalized_url": normalized_url,
                    "source_page": source_page,
                    "page_fetch_status": (
                        "not-requested" if not fetch_pages
                        else "fetched" if source_page is not None
                        else "not-retrieved" if normalized_url
                        else "invalid-or-missing-url"
                    ),
                    "search_observation": search_observation,
                })

            # Serper's Search API exposes a page number but no reliable next-page
            # token. A short page is not treated as an end marker; continue until
            # a page is empty, the request fails, or the configured budget ends.
            time.sleep(0.15)

        per_query_stats.append({
            "query_id": query.get("id", ""),
            "pages_requested": query_pages_requested,
            "pages_with_results": query_pages_with_results,
            "organic_results": query_results,
            "stop_reason": stop_reason,
        })

    stats = {
        "queries_attempted": queries_attempted,
        "requests_attempted": requests_attempted,
        "requests_succeeded": requests_succeeded,
        "requests_failed": requests_failed,
        "request_delay_seconds": request_delay,
        "request_errors": request_errors,
        "pages_with_results": sum(item["pages_with_results"] for item in per_query_stats),
        "organic_results_seen": organic_results_seen,
        "organic_results_without_url": organic_results_without_url,
        "organic_results_with_invalid_url": organic_results_with_invalid_url,
        "review_rows_retained": len(review_rows),
        "unique_source_urls": len(seen_urls),
        "duplicate_url_occurrences_retained": duplicate_url_occurrences,
        "first_party_urls_included": first_party_urls_included,
        "source_page_fetch_requested": fetch_pages,
        "source_pages_fetched": source_pages_fetched,
        "source_pages_not_retrieved": source_pages_not_retrieved,
        "max_pages_per_query": max_pages_per_query,
        "per_query": per_query_stats,
    }
    return review_rows, stats

def build_serper_queries(
    profile: dict[str, Any], works: dict[str, Any]
) -> list[dict[str, str]]:
    """Build the full canonical title/identifier query set for the Serper audit.

    The shared discovery profile keeps conservative query caps for other
    providers. This manual Serper pass deliberately overrides only those caps
    so every eligible canonical work title and every registered work DOI is
    searched, while preserving explicit exclusions and exact query syntax.
    """
    work_records = [
        item for item in works.get("works", [])
        if isinstance(item, dict)
    ]
    serper_profile = dict(profile)
    serper_profile["work_title_query_limit"] = len(work_records)
    serper_profile["identifier_query_limit"] = sum(
        len(discovery.work_doi_identifiers(item))
        for item in work_records
    )
    return discovery.build_search_queries(serper_profile, works)


def build_candidate_records(
    review_rows: list[dict[str, Any]],
    *,
    profile: dict[str, Any],
    context: dict[str, Any],
) -> list[dict[str, Any]]:
    """Create one human-review row per search result; do not merge candidates."""
    candidates: list[dict[str, Any]] = []

    for row in review_rows:
        hit = row.get("search_observation") or {}
        page = row.get("source_page")
        discovered_url = str(row.get("discovered_url") or "")
        normalized_url = str(row.get("normalized_url") or "")
        search_title = str(hit.get("title") or "")
        search_snippet = str(hit.get("snippet") or "")

        if isinstance(page, dict):
            result = page
            provider = "Primary source page"
        else:
            # Search-result metadata remains discovery context, never primary
            # evidence. Keeping it allows manual review when fetching is disabled
            # or a page blocks automated retrieval.
            result = {
                "title": search_title,
                "url": discovered_url,
                "content": search_snippet,
                "published_date": hit.get("date"),
                "public_description": "",
            }
            provider = "Serper organic result"

        observation = None
        if discovered_url and normalized_url:
            observation = discovery.resolve_result(
                result,
                provider=provider,
                query={
                    "id": str(hit.get("query_id") or ""),
                    "query": str(hit.get("query") or ""),
                    "group": str(hit.get("query_group") or ""),
                },
                context=context,
                identity_phrases=profile.get("identity_phrases", []),
                concept_anchors=profile.get("concept_anchors", []),
            )

        identity = {
            "url": normalized_url or discovered_url,
            "query_id": str(hit.get("query_id") or ""),
            "page": hit.get("page", 1),
            "position": hit.get("position"),
        }
        fingerprint = discovery.stable_fingerprint(identity)
        source_title = (
            str(page.get("title") or "") if isinstance(page, dict) else ""
        )
        source_description = (
            str(page.get("public_description") or "")
            if isinstance(page, dict) else ""
        )
        source_page_url = (
            str(page.get("url") or "") if isinstance(page, dict) else ""
        )

        candidate: dict[str, Any] = {
            "candidate_id": f"discovery:{fingerprint[:16]}",
            "candidate_fingerprint": fingerprint,
            "kind": "web-discovery-observation",
            "source_url": discovered_url,
            "source_urls": [discovered_url] if discovered_url else [],
            "source_page_url": source_page_url or None,
            "title": (
                str(observation.get("title") or "")
                if observation else search_title or "(title unavailable)"
            ),
            "doi_values": observation.get("doi_values", []) if observation else [],
            "referenced_doi_values": observation.get("referenced_doi_values", []) if observation else [],
            "primary_arxiv_ids": observation.get("primary_arxiv_ids", []) if observation else [],
            "referenced_arxiv_ids": observation.get("referenced_arxiv_ids", []) if observation else [],
            "published_date": (
                observation.get("published_date") if observation else
                discovery.parse_date(hit.get("date"))
            ),
            "snippet": source_description or search_snippet,
            "serp_title": search_title,
            "serp_snippet": search_snippet,
            "serp_page": hit.get("page", 1),
            "serp_position": hit.get("position"),
            "search_query_id": hit.get("query_id"),
            "search_query": hit.get("query"),
            "search_query_group": hit.get("query_group"),
            "search_provider": hit.get("provider"),
            "page_fetch_status": row.get("page_fetch_status", "not-requested"),
            "authorship_status": observation.get("authorship_status", "not-provided") if observation else "not-provided",
            "matched_signals": observation.get("matched_signals", []) if observation else [],
            "match_class": observation.get("match_class", "unmatched-review-lead") if observation else "unresolved-url",
            "relevance_score": observation.get("relevance_score", 0) if observation else 0,
            "related_work_ids": observation.get("related_work_ids", []) if observation else [],
            "reference_status": observation.get("reference_status", "review-required") if observation else "unresolved",
            "existing_event_ids": observation.get("existing_event_ids", []) if observation else [],
            "evidence_urls": observation.get("evidence_urls", [discovered_url] if discovered_url else []) if observation else [],
            "observed_by": [provider],
            "search_observation": hit,
            "source_page_metadata": (
                {
                    "title": source_title,
                    "published_date": page.get("published_date"),
                    "public_description": source_description,
                } if isinstance(page, dict) else None
            ),
            "human_review_status": "pending",
            "post_review_deduplication_key": (
                discovery.candidate_key(observation) if observation else None
            ),
            "deduplication_status": "deferred-until-human-review",
            "editorial_status": "not-assessed",
        }

        classification = discovery.classify_candidate(candidate, context)
        candidate["discovery_class"] = classification["category"]
        candidate["discovery_subclass"] = classification["subcategory"]
        candidate["classification_confidence"] = classification["confidence"]
        candidate["classification_basis"] = classification["basis"]
        candidates.append(candidate)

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
    gl: str | None = None,
    hl: str | None = None,
    results_per_query: int = 100,
    max_pages_per_query: int = 10,
    fetch_pages: bool = False,
) -> dict[str, Any]:
    """Run one Serper pass and return a source-page-only review report."""
    profile, loaded = load_canonical_context()
    works = loaded["works"]
    context = loaded["context"]
    queries = build_serper_queries(profile, works)
    if not queries:
        raise discovery.DiscoveryError("The canonical query profile produced no queries")

    review_rows, stats = search_serper_private(
        queries,
        api_key,
        gl=gl,
        hl=hl,
        results_per_query=results_per_query,
        max_pages_per_query=max_pages_per_query,
        fetch_pages=fetch_pages,
    )
    if stats["requests_succeeded"] == 0:
        raise discovery.DiscoveryError(
            "Serper did not return any successful search response"
        )
    candidates = build_candidate_records(
        review_rows, profile=profile, context=context
    )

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
        "report_type": "serper-one-off-manual-review-queue",
        "report_version": "1.1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "search_provider": "Serper Google Search API",
        "search_market": gl,
        "search_language": hl,
        "query_profile_version": profile.get("profile_version"),
        "query_count": len(queries),
        "results_per_query": results_per_query,
        "max_pages_per_query": max_pages_per_query,
        "primary_page_fetch_enabled": fetch_pages,
        "provider_stats": stats,
        "candidate_count": len(candidates),
        "organic_result_count": stats["organic_results_seen"],
        "classification_counts": categories,
        "review_policy": {
            "one_review_row_per_organic_result": True,
            "query_text_and_result_context_retained": True,
            "first_party_results_included": True,
            "URL_occurrences_deduplicated_before_review": False,
            "DOI_and_arXiv_deduplicated_before_review": False,
            "algorithmic_deduplication": "deferred-until-human-review",
            "review_field": "human_review_status",
            "accepted_review_value": "accepted",
        },
        "policy": {
            "first_party_domain_excluded": False,
            "serp_metadata_retained": True,
            "query_text_retained": True,
            "query_to_candidate_mapping_retained": True,
            "automatic_registry_writes": False,
            "automatic_scf_writes": False,
            "candidates_require_human_review": True,
        },
        "candidates": candidates,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run a high-recall Serper pass and save every organic result for manual review."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".local" / "serper-one-off-review.json",
        help="Local output path (default: .local/serper-one-off-review.json)",
    )
    parser.add_argument(
        "--gl",
        default=None,
        help="Optional Google country/geolocation override; omitted by default",
    )
    parser.add_argument(
        "--hl",
        default=None,
        help="Optional Google interface-language override; omitted by default",
    )
    parser.add_argument(
        "--results-per-query",
        type=int,
        default=100,
        help="Maximum organic results per query (1-100, default: 100)",
    )
    parser.add_argument(
        "--max-pages-per-query",
        type=int,
        default=10,
        help="Maximum Serper result pages per query (1-100, default: 10)",
    )
    parser.add_argument(
        "--fetch-pages",
        action="store_true",
        help="Also fetch each unique result URL; failures remain in the review queue",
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
            max_pages_per_query=args.max_pages_per_query,
            fetch_pages=args.fetch_pages,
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
        "Serper discovery complete: "
        f"{report['query_count']} queries, "
        f"{report['organic_result_count']} organic results retained, "
        f"{report['candidate_count']} review rows; "
        f"{report['provider_stats']['unique_source_urls']} unique URLs; "
        f"{report['provider_stats']['requests_attempted']} API requests."
    )
    print(f"Local report: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
