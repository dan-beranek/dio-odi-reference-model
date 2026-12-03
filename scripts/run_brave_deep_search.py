#!/usr/bin/env python3
"""Run a bounded, manual Brave Search deep scan and retain source-page metadata only."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import prepare_scf_discovery_candidates as discovery  # noqa: E402


def run_deep_search(
    query: str,
    api_key: str,
    context: dict[str, Any],
    identity_phrases: list[str],
    concept_anchors: list[str],
    *,
    pages: int = 10,
    count: int = 20,
    fetch_page: Callable[[str], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Fetch up to ten Brave pages, then resolve only independently fetched source pages."""
    query = query.strip() if isinstance(query, str) else ""
    if not query:
        raise ValueError("A non-empty search query is required")
    if pages < 1 or pages > 10:
        raise ValueError("pages must be between 1 and 10")
    if count < 1 or count > 20:
        raise ValueError("count must be between 1 and 20")

    provider_query = discovery.brave_search_query(query)
    if len(provider_query) > 400 or len(provider_query.split()) > 50:
        raise ValueError("The Brave query must fit its 400-character / 50-word limit after domain exclusion")

    fetcher = fetch_page or discovery.fetch_primary_page
    observations: list[dict[str, Any]] = []
    visited_urls: set[str] = set()
    canonical_urls: set[str] = set()
    page_checks: list[dict[str, Any]] = []
    counters = {
        "api_results_returned": 0,
        "unique_external_result_urls": 0,
        "duplicate_result_urls_skipped": 0,
        "invalid_result_urls_skipped": 0,
        "first_party_urls_excluded": 0,
        "primary_pages_fetched": 0,
        "primary_pages_not_retrieved": 0,
        "duplicate_canonical_pages_skipped": 0,
    }
    last_more_results_available: bool | None = None
    stop_reason = "page_limit_reached"

    for offset in range(pages):
        payload = discovery.fetch_json(
            discovery.BRAVE_SEARCH_ENDPOINT,
            method="POST",
            headers={"X-Subscription-Token": api_key},
            payload={
                "q": provider_query,
                "count": count,
                "offset": offset,
                "country": "ALL",
                "search_lang": "en",
                "spellcheck": False,
                "operators": True,
                "result_filter": "web",
            },
            timeout=20,
        )
        web_payload = payload.get("web") if isinstance(payload, dict) else None
        if not isinstance(web_payload, dict):
            raise discovery.DiscoveryError("Brave returned an invalid web-search response")
        results = web_payload.get("results", [])
        if not isinstance(results, list):
            raise discovery.DiscoveryError("Brave returned an invalid web-results collection")
        query_meta = payload.get("query") if isinstance(payload, dict) else None
        more_value = query_meta.get("more_results_available") if isinstance(query_meta, dict) else None
        last_more_results_available = more_value if isinstance(more_value, bool) else None
        counters["api_results_returned"] += len(results)
        page_checks.append({
            "offset": offset,
            "results_returned": len(results),
            "more_results_available": last_more_results_available,
        })

        for item in results:
            if not isinstance(item, dict):
                continue
            # The Brave title, description, rank, score and other fields are deliberately
            # ignored. Its URL is a transient locator for the original public source page.
            locator = item.get("url")
            if not isinstance(locator, str) or not locator.strip():
                counters["invalid_result_urls_skipped"] += 1
                continue
            normalized_locator = discovery.normalise_url(locator)
            if not normalized_locator:
                counters["invalid_result_urls_skipped"] += 1
                continue
            if discovery.is_first_party_url(normalized_locator):
                counters["first_party_urls_excluded"] += 1
                continue
            if normalized_locator in visited_urls:
                counters["duplicate_result_urls_skipped"] += 1
                continue

            visited_urls.add(normalized_locator)
            counters["unique_external_result_urls"] += 1
            page = fetcher(locator)
            if not page:
                counters["primary_pages_not_retrieved"] += 1
                time.sleep(0.1)
                continue
            counters["primary_pages_fetched"] += 1

            canonical_url = discovery.normalise_url(page.get("url") or locator)
            if canonical_url and canonical_url in canonical_urls:
                counters["duplicate_canonical_pages_skipped"] += 1
                time.sleep(0.1)
                continue
            if canonical_url:
                canonical_urls.add(canonical_url)

            observation = discovery.resolve_result(
                page,
                provider="Primary source page",
                query={"id": "", "query": "", "group": "manual-deep-search"},
                context=context,
                identity_phrases=identity_phrases,
                concept_anchors=concept_anchors,
            )
            if observation:
                observations.append(observation)
            time.sleep(0.1)

        if not results:
            stop_reason = "empty_page"
            break
        if last_more_results_available is False:
            stop_reason = "more_results_unavailable"
            break
        if last_more_results_available is None:
            stop_reason = "pagination_flag_missing"
            break
        if offset < pages - 1:
            time.sleep(0.25)

    merged = discovery.merge_observations(observations)
    candidates: list[dict[str, Any]] = []
    for item in merged:
        classification = discovery.classify_candidate(item, context)
        candidates.append({
            "candidate_id": item["candidate_id"],
            "title": item["title"],
            "source_url": item["source_url"],
            "source_urls": item["source_urls"],
            "published_date": item.get("published_date"),
            "source_description": item.get("snippet", ""),
            "doi_values": item.get("doi_values", []),
            "referenced_doi_values": item.get("referenced_doi_values", []),
            "primary_arxiv_ids": item.get("primary_arxiv_ids", []),
            "referenced_arxiv_ids": item.get("referenced_arxiv_ids", []),
            "authorship_status": item.get("authorship_status", "not-provided"),
            "matched_signals": item.get("matched_signals", []),
            "match_class": item.get("match_class"),
            "relevance_score": item.get("relevance_score", 0),
            "related_work_ids": item.get("related_work_ids", []),
            "reference_status": item.get("reference_status"),
            "existing_event_ids": item.get("existing_event_ids", []),
            "discovery_class": classification["category"],
            "discovery_subclass": classification["subcategory"],
            "classification_confidence": classification["confidence"],
            "classification_basis": classification["basis"],
        })

    return {
        "report_type": "brave-manual-deep-search",
        "report_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "query": query,
        "provider_query_policy": "The requested query is sent with NOT site:danielberanek.cz; provider result metadata is not retained.",
        "pagination": {
            "count_per_page": count,
            "pages_requested": pages,
            "pages_checked": len(page_checks),
            "offsets_checked": [item["offset"] for item in page_checks],
            "last_more_results_available": last_more_results_available,
            "stop_reason": stop_reason,
            "page_checks": page_checks,
        },
        "stats": {
            **counters,
            "unique_source_candidates": len(candidates),
            "review_required": sum(1 for item in candidates if item["reference_status"] == "review-required"),
            "already_registered": sum(1 for item in candidates if item["reference_status"] == "already-registered"),
            "already_cited": sum(1 for item in candidates if item["reference_status"] == "already-cited"),
        },
        "policy": {
            "brave_result_urls_are_transient_locators": True,
            "brave_titles_snippets_rankings_and_scores_retained": False,
            "source_page_metadata_is_used": True,
            "first_party_domain_excluded": discovery.FIRST_PARTY_DOMAIN,
            "source_page_fetch_uses_public_url_validation": True,
            "automatic_registry_or_scf_writes": False,
            "human_review_required": True,
        },
        "candidates": candidates,
    }


def load_context() -> tuple[dict[str, Any], list[str], list[str]]:
    profile = discovery.read_json("discovery/query-profile.json")
    works = discovery.read_json("metadata/works.json")
    keywords = discovery.read_json("metadata/keywords.json")
    distributions = discovery.read_json("metadata/distributions.json")
    external_reception = discovery.read_json("metadata/external-reception.json")
    application_mappings = discovery.read_json("metadata/application-mappings.json")
    research_genealogy = discovery.read_json("metadata/research-genealogy.json")
    feed = discovery.read_json("semantic-change-feed/events.json")

    identity_phrases = profile.get("identity_phrases", [])
    concept_anchors = profile.get("concept_anchors", [])
    if not isinstance(identity_phrases, list) or not all(isinstance(item, str) for item in identity_phrases):
        raise discovery.DiscoveryError("identity_phrases must be an array of strings")
    if not isinstance(concept_anchors, list) or not all(isinstance(item, str) for item in concept_anchors):
        raise discovery.DiscoveryError("concept_anchors must be an array of strings")

    canonical_concepts = {
        discovery.normalise_text(term)
        for chunk in keywords.get("chunks", {}).values()
        if isinstance(chunk, dict)
        for term in chunk.get("terms", [])
        if isinstance(term, str)
    }
    invalid_anchors = [item for item in concept_anchors if discovery.normalise_text(item) not in canonical_concepts]
    if invalid_anchors:
        raise discovery.DiscoveryError("Non-canonical concept anchors: " + ", ".join(invalid_anchors))

    author = works.get("author", {}) if isinstance(works.get("author"), dict) else {}
    context = discovery.build_known_context(
        works, distributions, external_reception, application_mappings, feed,
        research_genealogy=research_genealogy,
    )
    context["orcid_values"] = [author["orcid"]] if author.get("orcid") else []
    context["author_names"] = [author["name"]] if author.get("name") else []
    return context, identity_phrases, concept_anchors


def render_markdown(report: dict[str, Any]) -> str:
    pagination = report["pagination"]
    stats = report["stats"]
    lines = [
        "# Brave manual deep search",
        "",
        f"Generated: {report['generated_at']}",
        f"Query: `{report['query']}`",
        "",
        f"- Pages checked: **{pagination['pages_checked']}** / {pagination['pages_requested']}",
        f"- Results returned by API: **{stats['api_results_returned']}**",
        f"- Unique external result URLs: **{stats['unique_external_result_urls']}**",
        f"- Duplicate result URLs skipped: **{stats['duplicate_result_urls_skipped']}**",
        f"- First-party URLs excluded: **{stats['first_party_urls_excluded']}**",
        f"- Source pages fetched: **{stats['primary_pages_fetched']}**",
        f"- Source pages not retrieved: **{stats['primary_pages_not_retrieved']}**",
        f"- Unique source candidates: **{stats['unique_source_candidates']}**",
        f"- Review required: **{stats['review_required']}**",
        f"- Already registered: **{stats['already_registered']}**",
        f"- Already cited: **{stats['already_cited']}**",
        f"- Pagination stop reason: `{pagination['stop_reason']}`",
        "",
        "> Brave result titles, snippets, rankings and scores are not retained. Candidate metadata below is parsed from the original public source pages. Candidates are leads for human review, not confirmation of reception or adoption.",
        "",
        "## Candidates",
        "",
    ]
    if not report["candidates"]:
        lines.append("No source pages could be converted into candidates.")
    for item in report["candidates"]:
        lines.extend([
            f"### [{item['title']}]({item['source_url']})",
            "",
            f"- Discovery class: **{item['discovery_class']} / {item['discovery_subclass']}** ({item['classification_confidence']})",
            f"- Reference status: **{item['reference_status']}**",
            f"- Relevance: **{item['match_class']}** ({item['relevance_score']})",
            f"- Matched signals: {', '.join(item['matched_signals']) or 'none'}",
        ])
        if item.get("published_date"):
            lines.append(f"- Source-page date: {item['published_date']}")
        if item.get("source_description"):
            lines.append(f"- Source-page description: {item['source_description']}")
        if item.get("source_urls") and len(item["source_urls"]) > 1:
            lines.append(f"- Additional canonical URLs: {', '.join(item['source_urls'][1:])}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", required=True, help="One focused Brave Search query (max 400 characters / 50 words)")
    parser.add_argument("--pages", type=int, default=10, help="Maximum pages to request (1-10, default 10)")
    parser.add_argument("--count", type=int, default=20, help="Results per page (1-20, default 20)")
    parser.add_argument("--output-dir", type=Path, default=Path("brave-deep-search-output"))
    args = parser.parse_args()

    api_key = os.environ.get("BRAVE_SEARCH_API_KEY")
    if not api_key:
        print("BRAVE_SEARCH_API_KEY is not configured.", file=sys.stderr)
        return 2

    try:
        context, identity_phrases, concept_anchors = load_context()
        report = run_deep_search(
            args.query, api_key, context, identity_phrases, concept_anchors,
            pages=args.pages, count=args.count,
        )
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "brave-deep-search.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (args.output_dir / "brave-deep-search.md").write_text(
            render_markdown(report), encoding="utf-8"
        )
    except (discovery.DiscoveryError, OSError, ValueError) as exc:
        print(f"Brave deep search failed: {exc}", file=sys.stderr)
        return 1

    stats = report["stats"]
    print(
        f"Brave deep search complete: {stats['api_results_returned']} API results, "
        f"{stats['unique_source_candidates']} source candidates, "
        f"{stats['review_required']} requiring review."
    )
    print(f"Output directory: {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
