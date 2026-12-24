"""Triage rules and report aggregation for non-discovery SCF inputs."""
from __future__ import annotations
from collections import Counter
from datetime import datetime, timezone
import json
from typing import Any
from scripts.scf_triage_common import changed_paths, make_row, reception_index
from scripts.scf_triage_discovery import triage_discovery


def merge_intake_reports(reports: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Merge a history of intake reports, keeping the newest state per stable candidate."""
    valid = [item for item in (reports or []) if isinstance(item, dict)]
    if not valid:
        return {}
    ordered = sorted(valid, key=lambda x: str(x.get("generated_at") or ""), reverse=False)
    merged: dict[str, dict[str, Any]] = {}
    seen: dict[str, list[str]] = {}
    errors: list[dict[str, Any]] = []
    for report in ordered:
        stamp = str(report.get("generated_at") or "unknown")
        for item in report.get("candidates", []):
            if not isinstance(item, dict):
                continue
            identity = str(item.get("candidate_key") or item.get("candidate_fingerprint") or item.get("candidate_id") or
                           item.get("change_fingerprint") or item.get("source_url") or
                           item.get("url") or json.dumps(item, sort_keys=True))
            prior = merged.get(identity)
            seen.setdefault(identity, []).append(stamp)
            if prior is None:
                merged[identity] = dict(item)
                continue
            updated = dict(prior)
            updated.update(item)
            if item.get("candidate_key") and ("before" in prior or "after" in prior):
                # For a source-record diff, retain the earliest baseline and the
                # newest snapshot. Repeated commits touching one record are one
                # pending review, not a separate ticket per commit.
                updated["before"] = prior.get("before")
                updated["after"] = item.get("after")
                baseline, current = updated.get("before"), updated.get("after")
                if baseline is None and current is not None:
                    updated["change_kind"] = "added"
                elif baseline is not None and current is None:
                    updated["change_kind"] = "removed"
                elif baseline == current:
                    updated["change_kind"] = "net-no-change"
                else:
                    updated["change_kind"] = "modified"
                history = list(prior.get("history_change_fingerprints") or [])
                for fingerprint in (prior.get("change_fingerprint"), item.get("change_fingerprint")):
                    if fingerprint:
                        history.append(fingerprint)
                updated["history_change_fingerprints"] = sorted(set(history))
            for field in ("observed_by", "source_urls", "matched_signals", "evidence_urls",
                          "existing_event_ids", "related_work_ids", "doi_values",
                          "referenced_doi_values", "primary_arxiv_ids",
                          "referenced_arxiv_ids"):
                values = list(prior.get(field) or []) + list(item.get(field) or [])
                if values:
                    updated[field] = sorted(set(values))
            for field in ("queries", "observations"):
                values = list(prior.get(field) or []) + list(item.get(field) or [])
                if values:
                    unique: dict[str, Any] = {}
                    for value in values:
                        unique[json.dumps(value, sort_keys=True, ensure_ascii=False)] = value
                    updated[field] = [unique[key] for key in sorted(unique)]
            merged[identity] = updated
        for error in report.get("errors", []):
            if isinstance(error, dict):
                errors.append(error)
            else:
                errors.append({"error": str(error)})
    for identity, item in merged.items():
        stamps = sorted(set(seen.get(identity, [])))
        item["historical_report_count"] = len(stamps)
        item["observed_in_reports"] = len(stamps)
        item["observed_report_dates"] = stamps
    latest = dict(ordered[-1])
    latest["candidates"] = sorted(
        merged.values(),
        key=lambda x: (str(x.get("candidate_id") or ""), str(x.get("source_url") or x.get("url") or "")),
    )
    latest["errors"] = list({json.dumps(x, sort_keys=True, ensure_ascii=False): x for x in errors}.values())
    latest["history_reports"] = [
        {"generated_at": x.get("generated_at"), "candidate_count": len(x.get("candidates", [])),
         "scan_complete": x.get("scan_complete"), "scan_status": x.get("scan_status")}
        for x in ordered
    ]
    latest["history_report_count"] = len(ordered)
    return latest


def triage_external(item: dict[str, Any]) -> dict[str, Any]:
    status = item.get("reference_status")
    ids = sorted(set(item.get("existing_event_ids") or []))
    before, after = item.get("before_record"), item.get("after_record")
    fields = changed_paths(before, after) if before is not None or after is not None else []
    if status == "previously-cited-source-updated" or (ids and fields):
        return make_row("external", item, "human-review-existing-event-delta", "high", "high", True,
                        "An already-cited external source changed; URL reuse does not establish that the delta is immaterial.",
                        "Compare the changed fields with the existing event; decide whether to update that event or record a distinct one.",
                        changed_fields=fields)
    if status in {"already-cited", "already-registered"}:
        return make_row("external", item, "already-covered-or-registered", "none", "high", False,
                        "The external observation is already represented and no new payload delta was identified.",
                        "Do not create a duplicate SCF event.", changed_fields=fields)
    return make_row("external", item, "human-review-new-external-source-observation", "medium", "medium", True,
                    "A new external registry/publication observation was detected; a timestamp or payload change is not proof of semantic significance.",
                    "Inspect the primary source, compare before/after content, and establish event date and materiality.",
                    changed_fields=fields)


def triage_operational(item: dict[str, Any]) -> dict[str, Any]:
    if item.get("kind") == "deployment":
        return make_row("operational", item, "deployment-observation-not-an-event-by-itself", "none", "high", False,
                        "A successful deployment workflow does not by itself prove a material public or semantic change.",
                        "Correlate with a material registry delta, public version change, or separately verified behavior change.",
                        repository=item.get("repository"), head_sha=item.get("head_sha"), run_id=item.get("run_id"))
    if item.get("kind") == "release":
        return make_row("operational", item, "human-review-release-publication", "medium", "high", True,
                        "A published release is a real milestone, but may be routine packaging rather than a material change.",
                        "Compare release notes, tag contents, and existing SCF coverage before deciding.",
                        repository=item.get("repository"), tag_name=item.get("tag_name"))
    return make_row("operational", item, "human-review-operational-observation", "low", "low", True,
                    "This operational observation type has no safe automatic exclusion rule.",
                    "Inspect its source and correlate it with a material change.")


def triage_registry_change(item: dict[str, Any]) -> dict[str, Any]:
    """Triage internal registry diffs without mistaking editorial status updates for events."""
    source_path = str(item.get("source_path") or "")
    record_id = str(item.get("source_record_id") or "")
    before, after = item.get("before"), item.get("after")
    if before is None and isinstance(after, dict):
        fields = sorted(str(key) for key in after)
    elif after is None and isinstance(before, dict):
        fields = sorted(str(key) for key in before)
    elif before is not None and after is not None:
        fields = changed_paths(before, after)
    else:
        fields = []
    context = {
        "changed_fields": fields,
        "source_path": source_path or None,
        "source_record_id": record_id or None,
        "change_kind": item.get("change_kind"),
        "source_change_fingerprints": item.get("history_change_fingerprints") or
                                      ([item["change_fingerprint"]] if item.get("change_fingerprint") else []),
    }

    # This file is the curator's own reception inventory. Actual items that
    # remain incomplete are surfaced from the current registry below; diffs
    # to the file must not create parallel SCF review entries.
    if source_path == "metadata/external-reception.json" and record_id != "__registry_metadata__":
        return make_row("source-registry-change", item, "author-maintained-reception-inventory-edit",
                        "none", "high", False,
                        "This is a change to the author's own External Reception curation file, not a change made by an external source. The current record's review_status is the authoritative review state.",
                        "Do not create a separate SCF item from this file diff. The current External Reception Registry is checked separately; link-only and partially-reviewed records remain in the human queue.",
                        **context)

    # Version/date/description changes to a registry envelope are maintenance.
    # Record-level changes in the other authoritative collections remain
    # reviewable because they can affect works, distributions, mappings or
    # public discovery infrastructure.
    if record_id == "__registry_metadata__":
        maintenance_fields = {
            "registry_version", "schema_version", "generated_on", "updated_at",
            "last_updated", "description", "title", "uri", "homepage", "frontend_uri",
        }
        if fields and all(field.split(".")[0] in maintenance_fields for field in fields):
            return make_row("source-registry-change", item, "registry-maintenance-metadata-only",
                            "none", "high", False,
                            "Only registry-envelope bookkeeping or descriptive metadata changed; no individual source record changed.",
                            "Do not create an SCF event for registry metadata maintenance.", **context)
        if source_path == "metadata/external-reception.json":
            return make_row("source-registry-change", item, "reception-registry-structure-change",
                            "none", "high", False,
                            "The change affects the author's own External Reception registry envelope or its target-work index, not an external source record.",
                            "Do not create a separate SCF item from this registry diff. Check the current reception records and their review_status instead.",
                            **context)
        return make_row("source-registry-change", item, "human-review-source-registry-envelope-delta",
                        "medium", "medium", True,
                        "A non-routine field changed in an authoritative source-registry envelope.",
                        "Review the registry-level before/after state and determine whether it reflects a material DIO/ODI system change.",
                        **context)

    if source_path in {
        "metadata/works.json",
        "metadata/distributions.json",
        "metadata/application-mappings.json",
        "discovery/catalog-source.json",
    }:
        if not fields:
            return make_row("source-registry-change", item, "human-review-source-registry-delta",
                            "low", "low", True,
                            "The authoritative source registry changed, but before/after field detail is unavailable.",
                            "Inspect the source record diff and decide whether the change is material to the SCF.",
                            **context)
        priority = "medium"
        if item.get("change_kind") in {"added", "removed"}:
            priority = "high"
        return make_row("source-registry-change", item, "human-review-source-registry-record-delta",
                        priority, "high", True,
                        "An individual record changed in an authoritative works, distributions, application-mappings, or discovery-catalog registry. These are candidate signals, not proof of an SCF event.",
                        "Review the changed fields and primary evidence; determine whether the update changes a publication, distribution, mapping, or public infrastructure state materially enough for the SCF.",
                        **context)

    return make_row("source-registry-change", item, "human-review-unknown-source-registry-delta", "low", "low", True,
                    "The review-intake candidate does not map to a known source-registry path, so its origin and relevance cannot be safely inferred.",
                    "Inspect the source path, record identifier, and before/after evidence before deciding whether this is an external event.",
                    **context)


def pending_reception_records(registry: dict[str, Any], exclude_ids: set[str] | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    exclude_ids = exclude_ids or set()
    for item in registry.get("entries", []):
        if not isinstance(item, dict) or item.get("review_status") == "reviewed" or str(item.get("id")) in exclude_ids:
            continue
        status, category = item.get("review_status"), str(item.get("category") or "")
        if status == "link-only":
            rows.append(make_row("external-reception-registry", item, "human-review-link-only-record", "medium", "high", True,
                                 "The External Reception record has only a URL and has not been substantively reviewed.",
                                 "Inspect the direct page and complete the source evidence, or keep the limitation explicit.",
                                 external_reception_record_id=item.get("id"), review_status=status))
        elif status == "partially-reviewed":
            support = category in {"ai-summary", "ai-explanation", "ai-presentation"}
            rows.append(make_row("external-reception-registry", item,
                                 "partial-supporting-representation-no-event" if support else "human-review-partial-record",
                                 "none" if support else "low", "medium", not support,
                                 "This AI-generated summary/explanation/presentation is a derivative representation, not by itself evidence of independent adoption." if support else
                                 "The existing reception record is only partially reviewed and its remaining source evidence is unresolved.",
                                 "Keep the derivative nature explicit; revisit only if a distinct independent use is verified." if support else
                                 "Complete the source review before changing its status or using it as SCF evidence.",
                                 external_reception_record_id=item.get("id"), review_status=status))
        else:
            rows.append(make_row("external-reception-registry", item, "human-review-unknown-record-status", "low", "low", True,
                                 f"Unrecognized review status: {status!r}.", "Inspect and normalize the status; do not infer that the record is reviewed.",
                                 external_reception_record_id=item.get("id"), review_status=status))
    return rows


def deduplicate_candidates(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        source = str(row.get("source"))
        identity = str(row.get("candidate_fingerprint") or row.get("candidate_id") or row.get("source_url") or row.get("title"))
        if source == "operational" and row.get("kind") == "deployment":
            identity = f"deployment:{row.get('repository')}:{row.get('head_sha')}"
        key = (source, identity)
        current = merged.get(key)
        if current is None:
            merged[key] = row
            continue
        ids = set(current.get("source_candidate_ids") or [current.get("candidate_id")])
        if row.get("candidate_id"):
            ids.add(row["candidate_id"])
        current["source_candidate_ids"] = sorted(x for x in ids if x)
        current["observed_in_reports"] = int(current.get("observed_in_reports", 1)) + 1
        if row.get("historical_report_count"):
            current["historical_report_count"] = max(int(current.get("historical_report_count", 1)), int(row["historical_report_count"]))
            current["observed_report_dates"] = sorted(set(current.get("observed_report_dates", [])) | set(row.get("observed_report_dates", [])))
    for row in merged.values():
        row.setdefault("source_candidate_ids", [row.get("candidate_id")] if row.get("candidate_id") else [])
        row.setdefault("observed_in_reports", 1)
    return sorted(merged.values(), key=lambda x: ({"high": 0, "medium": 1, "low": 2, "none": 3}.get(x.get("priority"), 4), x.get("source", ""), x.get("title", "")))


def build_report(*, discovery: dict[str, Any] | None = None, external: dict[str, Any] | None = None,
                 operational: dict[str, Any] | None = None, review: dict[str, Any] | None = None,
                 reception: dict[str, Any] | None = None, generated_at: str | None = None) -> dict[str, Any]:
    discovery, external, operational, review, reception = discovery or {}, external or {}, operational or {}, review or {}, reception or {}
    index = reception_index(reception)
    rows: list[dict[str, Any]] = []
    consumed: set[str] = set()
    for item in discovery.get("candidates", []):
        if isinstance(item, dict):
            row = triage_discovery(item, index)
            row["historical_report_count"] = int(item.get("historical_report_count", 1))
            row["observed_report_dates"] = item.get("observed_report_dates", [])
            rows.append(row)
            if row.get("external_reception_record_id"):
                consumed.add(str(row["external_reception_record_id"]))
    for report, fn in ((external, triage_external), (operational, triage_operational), (review, triage_registry_change)):
        for item in report.get("candidates", []):
            if isinstance(item, dict):
                rows.append(fn(item))
    rows.extend(pending_reception_records(reception, consumed))
    rows = deduplicate_candidates(rows)
    review_queue = [x for x in rows if x.get("requires_human_review")]
    source_errors = [{"source": name, **(e if isinstance(e, dict) else {"error": str(e)})}
                     for name, report in (("discovery", discovery), ("external", external), ("operational", operational))
                     for e in report.get("errors", [])]
    return {
        "report_version": "0.1.0", "generated_at": generated_at or datetime.now(timezone.utc).isoformat(),
        "policy": {"triage_mode": "deterministic-rules", "automatic_scf_writes": False,
                   "automatic_external_reception_writes": False,
                   "human_review_required_only_for_unresolved_or_high-value_evidence": True,
                   "source_reports_are_not_silently_treated_as_complete": True,
                   "historical_intake_reports_are_aggregated": True},
        "input_reports": {"discovery_generated_at": discovery.get("generated_at"),
                          "discovery_history_report_count": discovery.get("history_report_count", 1 if discovery else 0),
                          "discovery_scan_status": discovery.get("scan_status"),
                          "external_generated_at": external.get("generated_at"),
                          "external_history_report_count": external.get("history_report_count", 1 if external else 0),
                          "external_scan_complete": external.get("scan_complete"),
                          "operational_generated_at": operational.get("generated_at"),
                          "operational_history_report_count": operational.get("history_report_count", 1 if operational else 0),
                          "operational_scan_complete": operational.get("scan_complete"),
                          "review_generated_at": review.get("generated_at"),
                          "review_history_report_count": review.get("history_report_count", 1 if review else 0)},
        "stats": {"triaged_observations": len(rows), "requires_human_review": len(review_queue),
                  "auto_triaged_without_scf_action": len(rows) - len(review_queue),
                  "by_source": dict(sorted(Counter(x["source"] for x in rows).items())),
                  "by_disposition": dict(sorted(Counter(x["triage_disposition"] for x in rows).items()))},
        "source_errors": source_errors, "review_queue": review_queue, "observations": rows,
    }
