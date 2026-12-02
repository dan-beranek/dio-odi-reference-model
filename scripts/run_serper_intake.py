#!/usr/bin/env python3
"""Run a complete, automated Serper intake without a per-result human gate.

Every search-result occurrence is retained. Each unique source URL is fetched
once by the verification stage, after which evidence is automatically routed
to verified destinations, provisional evidence buckets, or an audit-preserved
low-evidence exclusion. No canonical registry or SCF is modified.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import prepare_scf_discovery_candidates as discovery  # noqa: E402
from scripts import run_serper_one_off as serper  # noqa: E402
from scripts.deduplicate_serper_review import build_deduplication_report  # noqa: E402
from scripts.verify_serper_review import verify_review_report  # noqa: E402


def _has_evidence(value: dict[str, Any]) -> bool:
    """Return whether a candidate has a signal tied to DIO/ODI, not just any DOI."""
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
    signals = value.get("matched_signals", [])
    if isinstance(signals, list) and relevance_signals.intersection(signals):
        return True
    related_work_ids = value.get("related_work_ids", [])
    return isinstance(related_work_ids, list) and bool(related_work_ids)


def prepare_automatic_verification(report: dict[str, Any]) -> dict[str, Any]:
    """Send every non-excluded occurrence to source verification automatically."""
    prepared = deepcopy(report)
    rows = prepared.get("candidates")
    if not isinstance(rows, list):
        raise ValueError("Input report must contain a candidates array")

    for row in rows:
        if not isinstance(row, dict):
            continue
        decision = row.get("processing_decision")
        legacy_decision = row.get("human_review_status")
        explicitly_excluded = decision == "exclude" or legacy_decision == "rejected"

        if "automation_intake" not in row:
            row["automation_intake"] = {
                "mode": "automatic",
                "serp_evidence": {
                    field: deepcopy(row.get(field))
                    for field in (
                        "matched_signals",
                        "doi_values",
                        "referenced_doi_values",
                        "primary_arxiv_ids",
                        "referenced_arxiv_ids",
                        "relevance_score",
                    )
                },
                "previous_processing_decision": decision,
                "previous_human_review_status": legacy_decision,
            }

        if explicitly_excluded:
            row["processing_decision"] = "exclude"
        else:
            # This is consent to automated assessment, not confirmation of
            # External Reception or approval for a canonical registry write.
            row["processing_decision"] = "include"
            row["automation_intake"]["processing"] = "source-verification"

    prepared["automation_intake_policy"] = {
        "per_result_human_decision_required": False,
        "all_non_excluded_occurrences_sent_to_verification": True,
        "original_occurrences_and_search_provenance_preserved": True,
        "human_exclusions_preserved": True,
        "external_reception_not_inferred_from_inclusion": True,
        "canonical_registry_writes": False,
        "semantic_change_feed_writes": False,
    }
    return prepared


def _refresh_deduplication_key(
    row: dict[str, Any],
    verification: dict[str, Any],
) -> None:
    """Prefer identifiers extracted from the primary page over SERP metadata."""
    source_url = str(row.get("source_page_url") or row.get("source_url") or "")
    normalized_url = discovery.normalise_url(source_url)
    primary_dois = verification.get("primary_doi_values") or row.get("doi_values") or []
    primary_arxiv = verification.get("primary_arxiv_ids") or row.get("primary_arxiv_ids") or []
    observation = {
        "url": normalized_url or source_url,
        "doi_values": primary_dois if isinstance(primary_dois, list) else [],
        "primary_arxiv_ids": primary_arxiv if isinstance(primary_arxiv, list) else [],
    }
    row["post_review_deduplication_key"] = (
        discovery.candidate_key(observation) if normalized_url else None
    )


def apply_automatic_triage(report: dict[str, Any]) -> dict[str, Any]:
    """Route unresolved candidates without asking a human to click each row.

    A fetched page with no identity signal in either the page or the original
    SERP metadata is excluded from active processing but retained in the audit
    report. Other unresolved leads are preserved in distinct provisional
    destinations; they are not promoted to verified External Reception.
    """
    result = deepcopy(report)
    rows = result.get("candidates")
    if not isinstance(rows, list):
        raise ValueError("Verified report must contain a candidates array")

    counts = {
        "verified": 0,
        "auto_routed_author_corpus_leads": 0,
        "auto_routed_external_reception_leads": 0,
        "auto_routed_registry_application_leads": 0,
        "auto_routed_unattributed_leads": 0,
        "auto_routed_unverified_sources": 0,
        "auto_excluded_low_evidence": 0,
        "manual_exceptions": 0,
        "explicitly_excluded": 0,
    }

    for row in rows:
        if not isinstance(row, dict):
            continue
        verification = row.get("verification")
        if not isinstance(verification, dict):
            row["processing_decision"] = "review"
            counts["manual_exceptions"] += 1
            continue

        status = verification.get("status")
        if status in {"verified", "human-approved"}:
            row["processing_decision"] = "include"
            _refresh_deduplication_key(row, verification)
            counts["verified"] += 1
            continue
        if status == "human-excluded" or row.get("processing_decision") == "exclude":
            row["processing_decision"] = "exclude"
            counts["explicitly_excluded"] += 1
            continue
        if status != "needs-manual-review":
            counts["manual_exceptions"] += 1
            continue

        intake = row.get("automation_intake")
        intake = intake if isinstance(intake, dict) else {}
        initial_evidence = intake.get("serp_evidence")
        initial_evidence = initial_evidence if isinstance(initial_evidence, dict) else {}
        page_fetch_status = verification.get("page_fetch_status")

        if page_fetch_status == "fetched" and not (
            _has_evidence(verification) or _has_evidence(initial_evidence)
        ):
            new_status = "auto-excluded-low-evidence"
            destination = "excluded-low-evidence"
            decision = "exclude"
            reason = (
                "Primární stránka byla načtena a neposkytla identitní ani citační "
                "signál; stejný signál chybí i v původním výsledku vyhledávání. "
                "Záznam zůstává zachován v auditním reportu."
            )
            counts["auto_excluded_low_evidence"] += 1
        elif page_fetch_status != "fetched":
            new_status = "auto-routed-unverified-source"
            destination = "unverified-source"
            decision = "include"
            reason = (
                "Primární zdroj se nepodařilo načíst. Výskyt zůstává zachován jako "
                "neověřený podnět; není započítán jako External Reception."
            )
            counts["auto_routed_unverified_sources"] += 1
        else:
            category = verification.get("discovery_class") or row.get("discovery_class")
            if category == "author-corpus":
                new_status = "auto-routed-author-corpus-lead"
                destination = "author-corpus-provisional"
                counts["auto_routed_author_corpus_leads"] += 1
                reason = (
                    "Důkazy ukazují na autorský korpus, ale nesplňují práh automatického "
                    "ověření. Záznam je zachován odděleně od External Reception."
                )
            elif category == "independent-external-reception":
                new_status = "auto-routed-external-reception-lead"
                destination = "external-reception-lead"
                counts["auto_routed_external_reception_leads"] += 1
                reason = (
                    "Existuje externí autorský nebo tematický signál, ale důkazy zatím "
                    "nesplňují práh pro ověřenou External Reception."
                )
            elif category == "external-registry-or-application":
                new_status = "auto-routed-registry-application-lead"
                destination = "registry-or-application-lead"
                counts["auto_routed_registry_application_leads"] += 1
                reason = (
                    "Výsledek připomíná externí registr nebo aplikaci, ale zatím "
                    "nesplňuje práh automatického ověření."
                )
            else:
                new_status = "auto-routed-unattributed-lead"
                destination = "unattributed-or-ambiguous"
                counts["auto_routed_unattributed_leads"] += 1
                reason = (
                    "DIO/ODI nebo známá práce má v primárním zdroji doložitelnou stopu, "
                    "ale dostupná data neurčují spolehlivě autorství či typ vztahu."
                )
            decision = "include"

        verification["status"] = new_status
        verification["automatic_triage"] = {
            "decision": decision,
            "destination": destination,
            "reason": reason,
            "source_page_fetch_status": page_fetch_status,
            "serp_metadata_also_checked": True,
            "human_decision_required": False,
        }
        row["processing_decision"] = decision
        row["destination_classification"] = destination
        row["deduplication_status"] = (
            "excluded-but-retained-in-audit"
            if decision == "exclude"
            else "eligible-for-provisional-grouping"
        )
        _refresh_deduplication_key(row, verification)

    result["automation_summary"] = counts
    result["automation_policy"] = {
        "per_result_human_review_is_a_gate": False,
        "primary_source_fetch_once_per_normalized_url": True,
        "serp_metadata_retained_as_independent_discovery_context": True,
        "low_evidence_exclusions_remain_in_audit_report": True,
        "provisional_destinations_are_not_verified_reception": True,
        "all_deduplication_groups_separated_by_destination": True,
        "canonical_registry_writes": False,
        "semantic_change_feed_writes": False,
    }
    return result


def build_exception_report(report: dict[str, Any]) -> dict[str, Any]:
    """Export only cases the automation could not route safely."""
    rows = report.get("candidates", [])
    exceptions = [
        row for row in rows
        if isinstance(row, dict)
        and (
            row.get("processing_decision") == "review"
            or (
                isinstance(row.get("verification"), dict)
                and row["verification"].get("status") == "needs-manual-review"
            )
        )
    ]
    return {
        "report_type": "serper-automated-intake-exceptions",
        "report_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_report_generated_at": report.get("generated_at"),
        "exception_count": len(exceptions),
        "candidates": exceptions,
        "canonical_registry_writes": False,
        "semantic_change_feed_writes": False,
    }


def run_automated_intake(
    source_report: dict[str, Any],
    *,
    profile: dict[str, Any],
    context: dict[str, Any],
    fetch_page: Callable[[str], dict[str, Any] | None] | None = None,
    page_fetch_delay: float = 0.25,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Verify, route, and group one raw intake with no manual per-row stage."""
    if page_fetch_delay < 0:
        raise ValueError("page_fetch_delay must be non-negative")

    prepared = prepare_automatic_verification(source_report)
    actual_fetcher = fetch_page or discovery.fetch_primary_page

    def paced_fetch(url: str) -> dict[str, Any] | None:
        try:
            return actual_fetcher(url)
        finally:
            if page_fetch_delay:
                time.sleep(page_fetch_delay)

    verified = verify_review_report(
        prepared,
        profile=profile,
        context=context,
        fetch_page=paced_fetch,
    )
    routed = apply_automatic_triage(verified)
    deduplicated = build_deduplication_report(routed)
    exceptions = build_exception_report(routed)
    routed["deduplication_summary"] = deduplicated["counts"]
    routed["exception_summary"] = exceptions["exception_count"]
    return routed, deduplicated, exceptions


def combine_intake_reports(
    reports: list[dict[str, Any]],
) -> dict[str, Any]:
    """Combine raw intake reports while preserving each result occurrence."""
    if not reports:
        raise ValueError("At least one intake report is required")
    if len(reports) == 1:
        return deepcopy(reports[0])

    combined_rows: list[dict[str, Any]] = []
    source_metadata: list[dict[str, Any]] = []
    for report_index, report in enumerate(reports, start=1):
        rows = report.get("candidates")
        if not isinstance(rows, list):
            raise ValueError(f"Intake report {report_index} has no candidates array")

        source_metadata.append({
            "report_index": report_index,
            "report_type": report.get("report_type"),
            "generated_at": report.get("generated_at"),
            "query_count": report.get("query_count", 0),
            "candidate_count": len(rows),
            "provider_stats": deepcopy(report.get("provider_stats", {})),
        })

        for row_index, original in enumerate(rows, start=1):
            if not isinstance(original, dict):
                continue
            row = deepcopy(original)
            original_id = str(row.get("candidate_id") or f"row-{row_index}")
            row["source_candidate_id"] = original_id
            row["intake_source_report"] = {
                "report_index": report_index,
                "report_type": report.get("report_type"),
                "generated_at": report.get("generated_at"),
            }
            unique_identity = {
                "report_index": report_index,
                "report_generated_at": report.get("generated_at"),
                "row_index": row_index,
                "source_candidate_id": original_id,
            }
            row["candidate_id"] = (
                f"intake:{discovery.stable_fingerprint(unique_identity)[:20]}"
            )
            combined_rows.append(row)

    classification_keys = (
        "author-corpus",
        "independent-external-reception",
        "external-registry-or-application",
        "unattributed-or-ambiguous",
    )
    classification_counts = {
        key: sum(
            1 for row in combined_rows
            if row.get("discovery_class") == key
        )
        for key in classification_keys
    }
    request_fields = (
        "requests_attempted",
        "requests_succeeded",
        "requests_failed",
        "pages_with_results",
        "organic_results_seen",
        "source_pages_fetched",
        "source_pages_not_retrieved",
    )
    provider_stats = {
        key: sum(
            int((item.get("provider_stats") or {}).get(key, 0) or 0)
            for item in reports
        )
        for key in request_fields
    }
    normalized_urls = [
        discovery.normalise_url(str(row.get("source_url") or ""))
        for row in combined_rows
    ]
    unique_urls = {value for value in normalized_urls if value}
    provider_stats.update({
        "review_rows_retained": len(combined_rows),
        "unique_source_urls": len(unique_urls),
        "duplicate_url_occurrences_retained": (
            sum(1 for value in normalized_urls if value) - len(unique_urls)
        ),
        "source_reports": source_metadata,
    })

    return {
        "report_type": "serper-combined-intake-source",
        "report_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "search_provider": "Serper Google Search API",
        "query_count": sum(int(report.get("query_count", 0) or 0) for report in reports),
        "candidate_count": len(combined_rows),
        "organic_result_count": sum(
            int(report.get("organic_result_count", len(report.get("candidates", []))) or 0)
            for report in reports
        ),
        "source_reports": source_metadata,
        "provider_stats": provider_stats,
        "classification_counts": classification_counts,
        "review_policy": {
            "source_reports_combined_before_verification": True,
            "all_source_occurrences_preserved": True,
            "candidate_ids_unique_across_source_reports": True,
            "page_fetch_cache_shared_across_all_source_reports": True,
            "no_pre_verification_occurrence_deduplication": True,
            "canonical_registry_writes": False,
            "semantic_change_feed_writes": False,
        },
        "candidates": combined_rows,
    }


def _read_report(path: Path) -> dict[str, Any]:
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read input report: {type(exc).__name__}") from exc
    if not isinstance(report, dict):
        raise ValueError("Input report must be a JSON object")
    if not isinstance(report.get("candidates"), list):
        raise ValueError("Input report must contain a candidates array")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-report",
        type=Path,
        help="Process an existing raw Serper report without spending new search credits",
    )
    parser.add_argument(
        "--include-report",
        type=Path,
        action="append",
        default=[],
        help="Include an existing raw report in a fresh search-and-verification pass; may be repeated",
    )
    parser.add_argument("--output-dir", type=Path, default=ROOT / ".local")
    parser.add_argument("--run-id", default=None, help="Optional output filename suffix")
    parser.add_argument("--gl", default=None, help="Optional Serper country override")
    parser.add_argument("--hl", default=None, help="Optional Serper language override")
    parser.add_argument("--results-per-query", type=int, default=100)
    parser.add_argument("--max-pages-per-query", type=int, default=10)
    parser.add_argument("--page-fetch-delay", type=float, default=0.25)
    parser.add_argument(
        "--skip-page-fetch",
        action="store_true",
        help="Do not fetch source pages; unresolved rows remain explicitly unverified",
    )
    args = parser.parse_args()

    try:
        if args.input_report and args.include_report:
            parser.error("--input-report cannot be combined with --include-report")
        if args.input_report:
            source_report = _read_report(args.input_report)
            source_mode = "existing-report"
        else:
            api_key = os.environ.get("SERPER_API_KEY", "").strip()
            if not api_key:
                api_key = getpass.getpass("Serper API key (hidden input): ").strip()
            if not api_key:
                parser.error("No Serper API key supplied")
            fresh_report = serper.run_audit(
                api_key,
                gl=args.gl,
                hl=args.hl,
                results_per_query=args.results_per_query,
                max_pages_per_query=args.max_pages_per_query,
                fetch_pages=False,
            )
            if args.include_report:
                previous_reports = [_read_report(path) for path in args.include_report]
                source_report = combine_intake_reports(previous_reports + [fresh_report])
                source_mode = "combined-prior-reports-and-new-serper-search"
            else:
                source_report = fresh_report
                source_mode = "new-serper-search"

        profile, loaded = serper.load_canonical_context()
        fetch_page = (
            (lambda _url: None)
            if args.skip_page_fetch
            else discovery.fetch_primary_page
        )
        verified, deduplicated, exceptions = run_automated_intake(
            source_report,
            profile=profile,
            context=loaded["context"],
            fetch_page=fetch_page,
            page_fetch_delay=0 if args.skip_page_fetch else args.page_fetch_delay,
        )

        run_id = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        args.output_dir.mkdir(parents=True, exist_ok=True)
        prefix = args.output_dir / f"serper-intake-{run_id}"
        outputs = {
            "raw": prefix.with_name(prefix.name + "-raw.json"),
            "verified": prefix.with_name(prefix.name + "-verified.json"),
            "deduplicated": prefix.with_name(prefix.name + "-deduplicated.json"),
            "exceptions": prefix.with_name(prefix.name + "-exceptions.json"),
        }
        for key, value in (
            ("raw", source_report),
            ("verified", verified),
            ("deduplicated", deduplicated),
            ("exceptions", exceptions),
        ):
            outputs[key].write_text(
                json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
    except (discovery.DiscoveryError, OSError, ValueError) as exc:
        print(f"Automated Serper intake failed: {type(exc).__name__}", file=sys.stderr)
        return 1

    summary = verified.get("automation_summary", {})
    print(
        f"Automated Serper intake complete ({source_mode}): "
        f"{verified.get('candidate_count', len(verified.get('candidates', [])))} occurrences; "
        f"{verified.get('verification_summary', {}).get('page_fetches', 0)} unique source-page fetches; "
        f"{summary.get('verified', 0)} verified; "
        f"{sum(value for key, value in summary.items() if key.startswith('auto_routed_'))} "
        f"provisional leads routed automatically; "
        f"{summary.get('auto_excluded_low_evidence', 0)} low-evidence exclusions; "
        f"{summary.get('manual_exceptions', 0)} manual exceptions; "
        f"{deduplicated['counts']['unique_identity_groups']} evidence groups."
    )
    for key, path in outputs.items():
        print(f"{key}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
