#!/usr/bin/env python3
"""Group Serper intake rows without collapsing their source provenance.

The tool groups rows that were explicitly included for further processing.
Automated provisional routes are eligible for grouping only within their own
destination class; they are not promoted to verified External Reception.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.prepare_scf_discovery_candidates import stable_fingerprint  # noqa: E402


GROUPABLE_VERIFICATION_STATUSES = {
    "verified",
    "human-approved",
    "auto-routed-author-corpus-lead",
    "auto-routed-external-reception-lead",
    "auto-routed-registry-application-lead",
    "auto-routed-unattributed-lead",
    "auto-routed-unverified-source",
}


def build_deduplication_report(review_report: dict[str, Any]) -> dict[str, Any]:
    """Group included rows by destination and stable key; retain every occurrence."""
    rows = review_report.get("candidates")
    if not isinstance(rows, list):
        raise ValueError("Input report must contain a candidates array")

    accepted = 0
    rejected = 0
    pending = 0
    groups: dict[str, list[dict[str, Any]]] = {}
    unresolved: list[dict[str, Any]] = []

    for row in rows:
        if not isinstance(row, dict):
            continue
        decision = row.get("processing_decision")
        if decision is None:
            decision = "include" if row.get("human_review_status") == "accepted" else (
                "exclude" if row.get("human_review_status") == "rejected" else "pending"
            )
        if decision == "exclude":
            rejected += 1
            continue
        if decision != "include":
            pending += 1
            continue

        if (
            review_report.get("report_type") == "serper-one-off-post-review-verification"
            and not (
                isinstance(row.get("verification"), dict)
                and row["verification"].get("status") in GROUPABLE_VERIFICATION_STATUSES
            )
        ):
            pending += 1
            continue

        accepted += 1
        destination = str(row.get("destination_classification") or row.get("discovery_class") or "unresolved")
        key = row.get("post_review_deduplication_key")
        if not isinstance(key, str) or not key.strip():
            unresolved.append(row)
            continue
        group_key = f"{destination}::{key}"
        groups.setdefault(group_key, []).append(row)

    output_groups: list[dict[str, Any]] = []
    for key, records in sorted(groups.items()):
        source_urls = sorted({
            url
            for record in records
            for url in (
                record.get("source_urls", [])
                if isinstance(record.get("source_urls"), list)
                else [record.get("source_url", "")]
            )
            if isinstance(url, str) and url
        })
        candidate_ids = [
            record["candidate_id"]
            for record in records
            if isinstance(record.get("candidate_id"), str)
        ]
        representative = max(
            records,
            key=lambda record: int(record.get("relevance_score") or 0),
        )
        output_groups.append({
            "group_id": f"deduplicated:{stable_fingerprint(key)[:16]}",
            "deduplication_key": records[0].get("post_review_deduplication_key"),
            "destination_classification": records[0].get("destination_classification") or records[0].get("discovery_class") or "unresolved",
            "representative_title": representative.get("title", ""),
            "candidate_count": len(records),
            "candidate_ids": candidate_ids,
            "source_urls": source_urls,
            # Keep full row-level provenance: query, rank, snippet, dates,
            # fetch status, source metadata, verification and all decisions.
            "records": records,
        })

    grouped_rows = sum(group["candidate_count"] for group in output_groups)
    return {
        "report_type": "serper-intake-deduplication",
        "report_version": "1.1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_report_generated_at": review_report.get("generated_at"),
        "source_report_type": review_report.get("report_type"),
        "review_policy": {
            "only_rows_included_for_processing_are_grouped": True,
            "legacy_human_accepted_rows_supported": True,
            "automatically_routed_provisional_rows_supported": True,
            "groups_separated_by_destination_classification": True,
            "pending_and_excluded_rows_excluded_from_groups": True,
            "all_row_provenance_preserved_inside_groups": True,
            "grouping_is_not_confirmation_of_external_reception": True,
            "canonical_registry_writes": False,
            "semantic_change_feed_writes": False,
        },
        "counts": {
            "input_rows": len(rows),
            "accepted_rows": accepted,
            "rejected_rows": rejected,
            "pending_or_unreviewed_rows": pending,
            "accepted_rows_grouped": grouped_rows,
            "unique_identity_groups": len(output_groups),
            "accepted_rows_without_deduplication_key": len(unresolved),
        },
        "groups": output_groups,
        "accepted_rows_without_deduplication_key": unresolved,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=ROOT / ".local" / "serper-one-off-review.json",
        help="Serper report to group",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".local" / "serper-one-off-deduplicated.json",
        help="Local deduplicated output report",
    )
    args = parser.parse_args()

    try:
        review_report = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(review_report, dict):
            raise ValueError("Input report must be a JSON object")
        report = build_deduplication_report(review_report)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Deduplication failed: {exc}", file=sys.stderr)
        return 1

    print(
        "Serper intake grouping complete: "
        f"{report['counts']['accepted_rows']} included rows, "
        f"{report['counts']['unique_identity_groups']} groups, "
        f"{report['counts']['accepted_rows_without_deduplication_key']} without a grouping key."
    )
    print(f"Local report: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
