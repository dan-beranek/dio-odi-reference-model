"""SCF candidate triage CLI and Markdown report renderer."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.scf_triage_common import load_json, changed_paths
from scripts.scf_triage_discovery import triage_discovery
from scripts.scf_triage_pipeline import (
    build_report, merge_intake_reports, triage_external, triage_operational,
    triage_registry_change, pending_reception_records, deduplicate_candidates,
)


def render_markdown(report: dict[str, Any]) -> str:
    stats = report["stats"]
    lines = ["# SCF candidate triage", "", f"Generated: {report['generated_at']}", "",
             "> Deterministic triage of intake observations. This report does not write or publish SCF events.", "",
             f"Observations triaged: **{stats['triaged_observations']}**  ",
             f"Human review queue: **{stats['requires_human_review']}**  ",
             f"Automatically classified without SCF action: **{stats['auto_triaged_without_scf_action']}**", "", "## Review queue", ""]
    for row in report["review_queue"]:
        lines.extend([f"### [{row['priority'].upper()}] {row['title']}", "",
                      f"- Source pipeline: **{row['source']}**", f"- Disposition: **{row['triage_disposition']}**",
                      f"- Candidate: **{row.get('candidate_id') or row.get('external_reception_record_id') or 'registry record'}**",
                      f"- Evidence: {row.get('source_url') or 'not supplied'}", f"- Reason: {row['reason']}",
                      f"- Next action: {row['recommended_action']}"])
        if row.get("existing_event_ids"):
            lines.append(f"- Existing SCF event(s): {', '.join(row['existing_event_ids'])}")
        if row.get("changed_fields"):
            lines.append(f"- Changed fields: {', '.join(row['changed_fields'])}")
        if row.get("historical_report_count", 1) > 1:
            lines.append(f"- Observed in **{row['historical_report_count']}** historical intake reports")
        lines.append("")
    if not report["review_queue"]:
        lines.extend(["No unresolved items require human review.", ""])
    lines.extend(["## Automatic dispositions", ""])
    for row in (x for x in report["observations"] if not x.get("requires_human_review")):
        lines.append(f"- **{row['triage_disposition']}** — {row['title']} ({row['source']}; {row.get('source_url') or 'no URL'})")
    lines.extend(["", "## Source coverage and errors", ""])
    for key, value in report.get("input_reports", {}).items():
        lines.append(f"- {key}: {value if value is not None else 'not supplied'}")
    for error in report.get("source_errors", []):
        lines.append(f"- **Error ({error['source']})**: {error.get('error', error)}")
    if not report.get("source_errors"):
        lines.append("- No intake-source errors were recorded in the supplied reports.")
    lines.extend(["", "## Safety boundary", "",
                  "- Candidate triage is not an editorial decision that a new SCF event exists.",
                  "- Search-result pages, acronym collisions, author-corpus traces, routine deployments, and duplicate citations are not promoted to events.",
                  "- Existing-source updates remain reviewable even when their URL already appears in the feed.",
                  "- Historical intake reports are aggregated; the newest state for a recurring candidate is retained.",
                  "- No event IDs are allocated and no canonical registry or SCF file is modified.", ""])
    return "\n".join(lines)


def _merged(paths: list[str] | None) -> dict[str, Any]:
    reports = [load_json(path, required=True) for path in (paths or [])]
    return merge_intake_reports(reports)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discovery-report", action="append", default=[])
    parser.add_argument("--external-report", action="append", default=[])
    parser.add_argument("--operational-report", action="append", default=[])
    parser.add_argument("--review-report", action="append", default=[])
    parser.add_argument("--external-reception", default="metadata/external-reception.json")
    parser.add_argument("--output-dir", default="scf-triage-output")
    args = parser.parse_args()
    try:
        report = build_report(discovery=_merged(args.discovery_report), external=_merged(args.external_report),
                              operational=_merged(args.operational_report), review=_merged(args.review_report),
                              reception=load_json(args.external_reception, required=True))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    (output / "scf-candidate-triage.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "scf-candidate-triage.md").write_text(render_markdown(report), encoding="utf-8")
    print(f"Observations triaged: {report['stats']['triaged_observations']}")
    print(f"Human review queue: {report['stats']['requires_human_review']}")
    print(f"Automatic dispositions: {report['stats']['auto_triaged_without_scf_action']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
