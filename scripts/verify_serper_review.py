#!/usr/bin/env python3
"""Re-verify included Serper rows against primary pages and current DIO/ODI registries.

The verification pass preserves every input row and the original human decision.
It corrects a destination only when current structured evidence supports that
classification; incomplete or conflicting evidence is routed back to review.
"""
from __future__ import annotations

import argparse
import json
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import prepare_scf_discovery_candidates as discovery  # noqa: E402
from scripts import run_serper_one_off as serper  # noqa: E402


DESTINATIONS = {
    "author-corpus": "author-corpus",
    "independent-external-reception": "external-reception",
    "external-registry-or-application": "registry-or-application",
}


def processing_decision(row: dict[str, Any]) -> str:
    """Read the current decision, including legacy reviewed-report fields."""
    decision = row.get("processing_decision")
    if decision in {"include", "exclude", "review"}:
        return decision
    legacy = row.get("human_review_status")
    if legacy == "accepted":
        return "include"
    if legacy == "rejected":
        return "exclude"
    return "pending"


def _candidate_observation(
    candidate: dict[str, Any],
    *,
    profile: dict[str, Any],
    context: dict[str, Any],
    source_page: dict[str, Any] | None,
) -> dict[str, Any] | None:
    url = str(candidate.get("source_url") or candidate.get("source_page_url") or "")
    if not discovery.normalise_url(url):
        return None

    hit = candidate.get("search_observation")
    if not isinstance(hit, dict):
        hit = {}
    if isinstance(source_page, dict):
        result = source_page
        provider = "Primary source page"
    else:
        result = {
            "title": str(candidate.get("serp_title") or candidate.get("title") or ""),
            "url": url,
            "content": str(candidate.get("serp_snippet") or candidate.get("snippet") or ""),
            "published_date": candidate.get("published_date"),
        }
        provider = "Serper organic result"

    return discovery.resolve_result(
        result,
        provider=provider,
        query={
            "id": str(hit.get("query_id") or candidate.get("search_query_id") or "post-review"),
            "query": str(hit.get("query") or candidate.get("search_query") or ""),
            "group": str(hit.get("query_group") or candidate.get("search_query_group") or ""),
        },
        context=context,
        identity_phrases=profile.get("identity_phrases", []),
        concept_anchors=profile.get("concept_anchors", []),
    )


def verify_candidate(
    candidate: dict[str, Any],
    *,
    profile: dict[str, Any],
    context: dict[str, Any],
    source_page: dict[str, Any] | None,
    page_fetch_status: str,
    verified_at: str,
) -> dict[str, Any]:
    """Return a verified copy; keep original human decision and provenance intact."""
    row = deepcopy(candidate)
    previous_destination = (
        row.get("destination_classification")
        or row.get("discovery_class")
        or "unresolved"
    )
    observation = _candidate_observation(
        row, profile=profile, context=context, source_page=source_page
    )
    if observation and observation.get("url"):
        # Keep the canonical URL parsed from the primary page separately;
        # the original SERP URL remains unchanged for occurrence provenance.
        row["source_page_url"] = observation["url"]

    refreshed = deepcopy(row)
    if observation:
        for field in (
            "doi_values", "referenced_doi_values", "primary_arxiv_ids",
            "referenced_arxiv_ids", "matched_signals", "match_class",
            "relevance_score", "related_work_ids", "reference_status",
            "existing_event_ids", "evidence_urls",
        ):
            refreshed[field] = observation.get(field, [])
        refreshed["authorship_status"] = (
            observation.get("authorship_status")
            if observation.get("authorship_status") != "not-provided"
            else row.get("authorship_status", "not-provided")
        )

    classification = discovery.classify_candidate(refreshed, context)
    category = classification["category"]
    confidence = classification["confidence"]
    recommended_destination = DESTINATIONS.get(category)

    signals = observation.get("matched_signals", []) if observation else (
        row.get("matched_signals", []) or []
    )
    relevance_score = observation.get("relevance_score", 0) if observation else (
        row.get("relevance_score", 0) or 0
    )
    primary_ids = (
        (observation.get("doi_values", []) + observation.get("primary_arxiv_ids", []))
        if observation else
        (row.get("doi_values", []) + row.get("primary_arxiv_ids", []))
    )
    referenced_ids = (
        (observation.get("referenced_doi_values", []) + observation.get("referenced_arxiv_ids", []))
        if observation else
        (row.get("referenced_doi_values", []) + row.get("referenced_arxiv_ids", []))
    )

    # A successfully fetched page with no identity, title, or identifier signal
    # is not silently discarded: it is returned for a human relevance decision.
    relevance_signals = {
        "core-identity-phrase",
        "distinctive-identity-phrase",
        "distinctive-concept-anchor",
        "exact-known-work-title",
        "similar-known-work-title",
        "known-doi",
        "known-doi-reference",
        "known-arxiv-reference",
        "known-arxiv-identifier",
        "author-linked-identity",
        "identity-linked-concept",
        "identity-linked-identity",
    }
    has_identity_evidence = bool(
        relevance_signals.intersection(signals)
        or (observation and observation.get("related_work_ids"))
    )
    no_relevance_evidence = (
        page_fetch_status == "fetched"
        and observation is not None
        and not has_identity_evidence
    )

    if no_relevance_evidence:
        status = "needs-manual-review"
        reason = (
            "Primární stránka neposkytla rozpoznatelnou vazbu na DIO/ODI, "
            "známou práci ani její identifikátor. Může jít o falešně pozitivní výsledek."
        )
        verified_destination = "unresolved"
    elif category == "author-corpus" and confidence == "high":
        status = "verified"
        reason = "Aktuální registr nebo důkaz vlastnictví potvrzuje autorský korpus."
        verified_destination = "author-corpus"
    elif (
        category == "independent-external-reception"
        and confidence == "high"
        and page_fetch_status == "fetched"
    ):
        status = "verified"
        reason = "Strukturované údaje potvrzují externí autorství a vazbu na známou práci."
        verified_destination = "external-reception"
    elif (
        category == "external-registry-or-application"
        and confidence in {"medium", "high"}
        and page_fetch_status == "fetched"
        and (signals or primary_ids or referenced_ids or relevance_score)
    ):
        status = "verified"
        reason = "Pravidla rozpoznala externí registr nebo aplikaci a existuje také signál vazby na DIO/ODI; nejde o automatické potvrzení External Reception."
        verified_destination = "registry-or-application"
    else:
        status = "needs-manual-review"
        reason = (
            "Dostupné důkazy nerozlišují spolehlivě autorský korpus, nezávislou "
            "recepci, aplikaci ani nerelevantní výsledek."
        )
        verified_destination = "unresolved"

    prior_verification = row.get("verification")
    history = list(row.get("verification_history", []))
    if isinstance(prior_verification, dict):
        history.append(prior_verification)
    if history:
        row["verification_history"] = history

    corrected = (
        status == "verified"
        and previous_destination not in {"unresolved", verified_destination}
    )
    row["verification"] = {
        "status": status,
        "verified_at": verified_at,
        "page_fetch_status": page_fetch_status,
        "original_destination_classification": previous_destination,
        "verified_destination_classification": verified_destination,
        "recommended_destination": (
            recommended_destination or verified_destination
        ),
        "destination_corrected": corrected,
        "discovery_class": category,
        "discovery_subclass": classification["subcategory"],
        "confidence": confidence,
        "basis": classification["basis"],
        "authorship_status": (
            observation.get("authorship_status")
            if observation else row.get("authorship_status", "not-provided")
        ),
        "detected_authors": (
            observation.get("detected_authors", [])
            if observation else row.get("detected_authors", [])
        ),
        "match_class": observation.get("match_class") if observation else row.get("match_class"),
        "relevance_score": relevance_score,
        "matched_signals": signals,
        "primary_doi_values": observation.get("doi_values", []) if observation else row.get("doi_values", []),
        "referenced_doi_values": observation.get("referenced_doi_values", []) if observation else row.get("referenced_doi_values", []),
        "primary_arxiv_ids": observation.get("primary_arxiv_ids", []) if observation else row.get("primary_arxiv_ids", []),
        "referenced_arxiv_ids": observation.get("referenced_arxiv_ids", []) if observation else row.get("referenced_arxiv_ids", []),
        "reason": reason,
        "human_decision_preserved": row.get("human_review_status", "pending"),
    }

    if status == "verified":
        row["processing_decision"] = "include"
        row["destination_classification"] = verified_destination
    else:
        # Keep the human's original acceptance in review_decision_* and the
        # verification record, but prevent unresolved rows from being grouped.
        row["processing_decision"] = "review"
        row["destination_classification"] = "unresolved"

    row["deduplication_status"] = (
        "eligible-after-verification"
        if status == "verified"
        else "deferred-pending-post-review-verification"
    )
    return row


def verify_review_report(
    review_report: dict[str, Any],
    *,
    profile: dict[str, Any],
    context: dict[str, Any],
    fetch_page: Callable[[str], dict[str, Any] | None] | None = None,
    verified_at: str | None = None,
) -> dict[str, Any]:
    """Verify included rows, caching page fetches without collapsing occurrences."""
    rows = review_report.get("candidates")
    if not isinstance(rows, list):
        raise ValueError("Input report must contain a candidates array")

    fetcher = fetch_page or discovery.fetch_primary_page
    timestamp = verified_at or datetime.now(timezone.utc).isoformat()
    page_cache: dict[str, dict[str, Any] | None] = {}
    output_rows: list[dict[str, Any]] = []
    counts = {
        "input_rows": len(rows),
        "included_for_verification": 0,
        "verified": 0,
        "destinations_corrected": 0,
        "needs_manual_review": 0,
        "excluded_or_not_included": 0,
        "page_fetches": 0,
        "page_fetch_failures": 0,
    }

    for original in rows:
        if not isinstance(original, dict):
            output_rows.append(original)
            continue
        row = deepcopy(original)
        decision = processing_decision(row)

        if decision != "include":
            counts["excluded_or_not_included"] += 1
            if decision in {"exclude", "pending"}:
                row.setdefault("verification", {
                    "status": "not-included",
                    "verified_at": timestamp,
                    "reason": "Řádek nebyl přijat k dalšímu zpracování.",
                })
            output_rows.append(row)
            continue

        existing_verification = row.get("verification")
        if isinstance(existing_verification, dict) and existing_verification.get("status") in {"verified", "human-approved"}:
            output_rows.append(row)
            counts["verified"] += 1
            continue
        if isinstance(existing_verification, dict) and existing_verification.get("status") == "human-excluded":
            row["processing_decision"] = "exclude"
            output_rows.append(row)
            counts["excluded_or_not_included"] += 1
            continue

        counts["included_for_verification"] += 1
        source_url = str(row.get("source_url") or row.get("source_page_url") or "")
        normalized = discovery.normalise_url(source_url)
        page = None
        if normalized:
            if normalized not in page_cache:
                counts["page_fetches"] += 1
                try:
                    fetched = fetcher(source_url)
                    page_cache[normalized] = fetched if isinstance(fetched, dict) else None
                except (discovery.DiscoveryError, OSError, ValueError):
                    page_cache[normalized] = None
                if page_cache[normalized] is None:
                    counts["page_fetch_failures"] += 1
            page = page_cache[normalized]
            fetch_status = "fetched" if page is not None else "not-retrieved"
        else:
            fetch_status = "invalid-or-missing-url"

        verified = verify_candidate(
            row,
            profile=profile,
            context=context,
            source_page=page,
            page_fetch_status=fetch_status,
            verified_at=timestamp,
        )
        if verified["verification"]["status"] == "verified":
            counts["verified"] += 1
            if verified["verification"]["destination_corrected"]:
                counts["destinations_corrected"] += 1
        else:
            counts["needs_manual_review"] += 1
        output_rows.append(verified)

    result = deepcopy(review_report)
    result["report_type"] = "serper-one-off-post-review-verification"
    result["report_version"] = "1.0.0"
    result["verified_at"] = timestamp
    result["verification_policy"] = {
        "primary_pages_refetched_once_per_normalized_url": True,
        "original_search_occurrences_preserved": True,
        "original_human_decisions_preserved": True,
        "strong_classifications_may_correct_destination": True,
        "weak_or_conflicting_evidence_returns_to_manual_review": True,
        "no_automatic_exclusion_of_possible_false_positives": True,
        "registry_writes": False,
        "semantic_change_feed_writes": False,
    }
    result["verification_summary"] = counts
    result["candidates"] = output_rows
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=ROOT / ".local" / "serper-one-off-reviewed.json",
        help="Reviewed Serper report (default: .local/serper-one-off-reviewed.json)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".local" / "serper-one-off-verified.json",
        help="Verified report (default: .local/serper-one-off-verified.json)",
    )
    parser.add_argument(
        "--skip-page-fetch",
        action="store_true",
        help="Re-evaluate stored metadata without fetching primary pages",
    )
    args = parser.parse_args()

    try:
        report = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(report, dict):
            raise ValueError("Input report must be a JSON object")
        profile, loaded = serper.load_canonical_context()
        report = verify_review_report(
            report,
            profile=profile,
            context=loaded["context"],
            fetch_page=(lambda _url: None) if args.skip_page_fetch else None,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except (OSError, json.JSONDecodeError, discovery.DiscoveryError, ValueError) as exc:
        print(f"Post-review verification failed: {type(exc).__name__}", file=sys.stderr)
        return 1

    summary = report["verification_summary"]
    print(
        "Post-review verification complete: "
        f"{summary['verified']} verified, "
        f"{summary['destinations_corrected']} destinations corrected, "
        f"{summary['needs_manual_review']} returned to manual review."
    )
    print(f"Local report: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
