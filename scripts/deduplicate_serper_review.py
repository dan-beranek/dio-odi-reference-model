#!/usr/bin/env python3
"""Deduplicate only Serper review rows explicitly accepted by a human reviewer.

This local second-stage tool groups accepted rows by the prospective
DOI/arXiv/URL key generated during discovery. It preserves every accepted
source row inside its group and never writes to canonical registries or SCF.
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


def build_deduplication_report(review_report: dict[str, Any]) -> dict[str, Any]:
    """Group only rows explicitly marked accepted; retain all source evidence."""
    rows = review_report.get("candidates")
    if not isinstance(rows, list):
        raise ValueError("Input report must contain a candidates array")

    accepted = 0
    rejected = 0
    pending = 0
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    unresolved: list[dict[str, Any]] = []

    for row in rows:
        if not isinstance(row, dict):
            continue
        decision = row.get("human_review_status", "pending")
        if decision == "rejected":
            rejected += 1
            continue
        if decision != "accepted":
            pending += 1
            continue

        accepted += 1
        key = row.get("post_review_deduplication_key")
        if not isinstance(key, str) or not key.strip():
            unresolved.append(row)
            continue
        # Keep distinct processing destinations apart: an author's own
        # publication/distribution must never be merged into External Reception.
        destination = str(row.get("destination_classification") or "unspecified")
        groups.setdefault((destination, key), []).append(row)

    output_groups: list[dict[str, Any]] = []
    for (destination, key), records in sorted(groups.items()):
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
            "deduplication_key": key,
            "destination_classification": destination,
            "representative_title": representative.get("title", ""),
            "candidate_count": len(records),
            "candidate_ids": candidate_ids,
            "source_urls": source_urls,
            # Keep full row-level provenance: query, rank, snippet, dates,
            # page-fetch status, source metadata, and the human decision.
            "records": records,
        })

    grouped_rows = sum(group["candidate_count"] for group in output_groups)
    return {
        "report_type": "serper-human-reviewed-deduplication",
        "report_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_report_generated_at": review_report.get("generated_at"),
        "source_report_type": review_report.get("report_type"),
        "review_policy": {
            "only_human_accepted_rows_deduplicated": True,
            "deduplication_separated_by_processing_destination": True,
            "author_corpus_never_merged_with_external_reception": True,
            "accepted_value": "accepted",
            "pending_and_rejected_rows_excluded_from_groups": True,
            "all_row_provenance_preserved_inside_groups": True,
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
        help="Human-reviewed input report",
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
        "Human-reviewed deduplication complete: "
        f"{report['counts']['accepted_rows']} accepted rows, "
        f"{report['counts']['unique_identity_groups']} groups, "
        f"{report['counts']['accepted_rows_without_deduplication_key']} unresolved."
    )
    print(f"Local report: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
