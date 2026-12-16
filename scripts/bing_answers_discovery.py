#!/usr/bin/env python3
"""Bounded Bing Webmaster + Brave Answers pilot; outputs remain review-only."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import bing_webmaster_backlinks, brave_admin_usage, run_brave_answers  # noqa: E402
from scripts.prepare_scf_discovery_candidates import (  # noqa: E402
    canonical_link_targets,
    is_first_party_url,
    normalise_url,
)

QUESTIONS = [
    {"id": "dio-term", "question": 'Identify public academic and technical references to the exact term "Digital Identity Optimization" (DIO). Find publications, authors, dates, repositories, citations and stable identifiers. Distinguish this specific concept from unrelated uses of the acronym DIO. Provide source URLs and identify gaps in the available evidence.'},
    {"id": "odi-term", "question": 'Find public references to "Ontology of Digital Identity" (ODI), especially academic publications, ontology and vocabulary registries, repositories, datasets and technical catalogues. Provide exact record URLs, identifiers, versions and authors. Exclude unrelated ontologies of personal or digital identity.'},
    {"id": "independent-reception", "question": 'Which independent third-party sources discuss, cite, index, review or implement the Digital Identity Optimization (DIO) or Ontology of Digital Identity (ODI) work authored by Daniel Beránek? Exclude the author\'s own websites, repositories and publications. Classify each result as a citation, catalogue record, independent mention, review or implementation. Do not infer evidence where no source exists.'},
    {"id": "registries", "question": 'Which external registries and research catalogues currently contain records for the DIO/ODI Reference Model or its vocabulary? Check BARTOC, FAIRsharing, BioRegistry, Semantic Farm, TIB and other relevant registries. Return direct record URLs, identifiers, versions and current record status.'},
    {"id": "reference-model-doi", "question": 'Find external references to the DIO/ODI Reference Model, DOI 10.5281/zenodo.24085589. Identify citations, repository references, mirrors, catalogue records and other mentions outside the original Zenodo record. Distinguish the primary publication record from independent external reception.'},
    {"id": "semantic-connectome", "question": 'Is the term "Semantic Connectome" used in academic or technical literature in connection with digital identity, semantic relationships or the DIO/ODI framework? Find exact phrase matches and distinguish them from unrelated uses. Provide source URLs and evidence for each connection.'},
    {"id": "dio-mf", "question": 'Are there independent academic or technical references to the "DIO Measurement Framework" or "DIO-MF" authored by Daniel Beránek? Look for citations, methodological references, repository records and third-party mentions. Do not conflate this framework with generic uses of the acronym DIO.'},
    {"id": "multilingual", "question": 'Search for references to Digital Identity Optimization (DIO), Ontology of Digital Identity (ODI) and their related research artifacts in languages other than English, especially Czech and other Central European languages. Return original-language titles, source URLs and available evidence. Distinguish independent sources from author-controlled publications.'},
]
RELEVANCE_PHRASES = (
    "digital identity optimization", "ontology of digital identity",
    "semantic connectome", "dio measurement framework", "dio mf",
    "reconstruction failure", "semantic fragmentation", "identity collapse",
    "entity resolution crisis", "daniel beranek", "daniel beránek",
)


def is_relevant_bing_query(value: str) -> bool:
    folded = value.casefold()
    words = set(re.findall(r"[a-z0-9]+", folded))
    return any(term in folded for term in RELEVANCE_PHRASES) or bool(words & {"dio", "odi"})


def unwrap_bing(payload: Any) -> Any:
    return payload.get("d") if isinstance(payload, dict) and "d" in payload else payload


def collect_answers(api_key: str) -> list[dict[str, Any]]:
    """Use the existing, tested Answers client and retain per-question errors."""
    results: list[dict[str, Any]] = []
    last_request_at = None
    for index, item in enumerate(QUESTIONS):
        try:
            answer, last_request_at = run_brave_answers.request_answer(
                item["question"],
                api_key,
                country="ALL",
                last_request_at=last_request_at,
            )
            results.append({"id": item["id"], **answer, "status": "success"})
        except run_brave_answers.BraveAnswersError as exc:
            results.append({
                "id": item["id"],
                "question": item["question"],
                "status": "error",
                "error": str(exc),
                "citations": [],
            })
            # Preserve rate spacing if an answer request failed after reaching the API.
            last_request_at = time.monotonic()
            failure = str(exc).casefold()
            if any(marker in failure for marker in (
                "http 400", "http 401", "http 403", "quota has been exhausted",
                "spending or credit limit",
            )):
                for skipped in QUESTIONS[index + 1:]:
                    results.append({
                        "id": skipped["id"],
                        "question": skipped["question"],
                        "status": "not-attempted",
                        "error": "Stopped after a preceding authentication, plan, or quota error.",
                        "citations": [],
                    })
                break
    return results


def collect_bing_data(
    api_key: str,
    works: dict[str, Any],
    distributions: dict[str, Any],
    application_mappings: dict[str, Any],
) -> dict[str, Any]:
    sites = unwrap_bing(
        bing_webmaster_backlinks.fetch_bing_json("GetUserSites", {}, api_key)
    )
    if not isinstance(sites, list):
        raise bing_webmaster_backlinks.BingWebmasterError(
            "Bing Webmaster GetUserSites response is malformed"
        )
    verified = [
        item for item in sites
        if isinstance(item, dict)
        and item.get("IsVerified") is True
        and isinstance(item.get("Url"), str)
        and item["Url"].strip()
    ]
    targets = canonical_link_targets(works, distributions, application_mappings)
    targets = {
        normalise_url(url) for url in targets
        if is_first_party_url(url) and normalise_url(url)
    }
    relevant_sites = sorted({
        item["Url"].strip()
        for item in verified
        if any(
            bing_webmaster_backlinks._site_url_matches_target(
                item["Url"].strip(), target
            )
            for target in targets
        )
    })

    query_rows: list[dict[str, Any]] = []
    query_errors: list[str] = []
    for site_url in relevant_sites:
        try:
            rows = unwrap_bing(
                bing_webmaster_backlinks.fetch_bing_json(
                    "GetQueryStats", {"siteUrl": site_url}, api_key
                )
            )
            if not isinstance(rows, list):
                raise bing_webmaster_backlinks.BingWebmasterError(
                    "GetQueryStats response is malformed"
                )
            for row in rows:
                if isinstance(row, dict) and isinstance(row.get("Query"), str):
                    if is_relevant_bing_query(row["Query"]):
                        query_rows.append({
                            "site_url": site_url,
                            "query": row["Query"],
                            "date": row.get("Date"),
                            "impressions": row.get("Impressions"),
                            "clicks": row.get("Clicks"),
                            "average_impression_position": row.get("AvgImpressionPosition"),
                            "average_click_position": row.get("AvgClickPosition"),
                        })
        except bing_webmaster_backlinks.BingWebmasterError as exc:
            query_errors.append(f"{site_url}: {exc}")

    links, link_check = bing_webmaster_backlinks.collect_inbound_links(
        api_key, targets
    )
    safe_links = []
    for link in links:
        source = normalise_url(link.get("source_url", ""))
        target = normalise_url(link.get("target_url", ""))
        if source and target and not is_first_party_url(source):
            safe_links.append({
                "source_url": source,
                "target_url": target,
                "anchor_text": str(link.get("anchor_text") or "")[:300],
                "evidence_type": "bing-reported-inbound-link",
                "verified_html_href": False,
            })
    return {
        "properties_visible": len(sites),
        "properties_verified": len(verified),
        "relevant_verified_properties": relevant_sites,
        "query_stats_relevant_rows": query_rows,
        "query_stats_relevant_rows_count": len(query_rows),
        "query_stats_errors": query_errors,
        "inbound_links": safe_links,
        "inbound_links_count": len(safe_links),
        "inbound_links_check": link_check,
        "interpretation": (
            "GetQueryStats reports queries that generated traffic to verified "
            "first-party properties; it is not a general Bing web search. "
            "GetUrlLinks reports inbound links to canonical first-party pages. "
            "Neither proves independent reception until the source page and its "
            "context are reviewed."
        ),
    }


def render_markdown(report: dict[str, Any]) -> str:
    answers = report.get("answers", [])
    lines = [
        "# Bing Webmaster + Brave Answers pilot",
        "",
        f"Generated: {report['generated_at']}",
        "",
        "> Review-only output. Cited URLs and reported inbound links are leads, not verified independent reception, citations or adoption.",
        "",
        "## Brave Answers",
        "",
        f"- Requests attempted: {len(answers)} / {len(QUESTIONS)}",
        f"- Successful answers: {sum(item.get('status') == 'success' for item in answers)}",
        f"- Unique cited URLs: {len(report.get('unique_answer_citations', []))}",
        "",
    ]
    for item in answers:
        lines.extend([f"### {item['id']}", "", f"**Question:** {item.get('question', '')}", ""])
        if item.get("status") == "success":
            lines.extend([item.get("answer", "_No answer text returned._"), "", "Citations:"])
            for cite in item.get("citations", []):
                snippet = f" — {cite['snippet']}" if cite.get("snippet") else ""
                lines.append(f"- [{cite['url']}]({cite['url']}){snippet}")
            usage = item.get("usage", {})
            if usage:
                lines.extend(["", f"Usage: {json.dumps(usage, ensure_ascii=False, sort_keys=True)}"])
            lines.append("")
        else:
            lines.extend([f"**Request error:** {item.get('error', 'unknown')}", ""])
    bing = report.get("bing")
    lines.extend(["## Bing Webmaster", ""])
    if isinstance(bing, dict) and "error" not in bing:
        lines.extend([
            f"- Properties visible: {bing.get('properties_visible', 0)}",
            f"- Verified properties: {bing.get('properties_verified', 0)}",
            f"- Relevant verified properties queried: {len(bing.get('relevant_verified_properties', []))}",
            f"- Relevant query-stat rows: {bing.get('query_stats_relevant_rows_count', 0)}",
            f"- Inbound-link candidates: {bing.get('inbound_links_count', 0)}",
            "",
            "| Property | Query | Date | Impressions | Clicks | Average impression position |",
            "|---|---|---|---:|---:|---:|",
        ])
        for row in bing.get("query_stats_relevant_rows", []):
            lines.append(
                f"| {row['site_url']} | {row['query']} | {row.get('date')} | "
                f"{row.get('impressions')} | {row.get('clicks')} | "
                f"{row.get('average_impression_position')} |"
            )
        lines.append("")
        if bing.get("inbound_links"):
            lines.extend(["### Inbound-link candidates", ""])
            for link in bing["inbound_links"]:
                anchor = f" (anchor: {link['anchor_text']})" if link.get("anchor_text") else ""
                lines.append(f"- {link['source_url']} → {link['target_url']}{anchor}")
            lines.append("")
        for error in bing.get("query_stats_errors", []):
            lines.append(f"- Query-stat error: {error}")
        for error in bing.get("inbound_links_check", {}).get("errors", []):
            lines.append(f"- Inbound-link error: {error}")
        lines.extend(["", bing.get("interpretation", ""), ""])
    else:
        lines.extend([f"**Bing request error:** {bing.get('error') if isinstance(bing, dict) else 'not run'}", ""])

    admin = report.get("brave_admin_usage")
    if isinstance(admin, dict) and admin.get("usage_totals"):
        totals = admin["usage_totals"]
        lines.extend([
            "## Brave Admin usage telemetry",
            "",
            f"- Period: {admin.get('period_start')} to {admin.get('period_end')}",
            f"- Account-wide requests: {totals.get('requests')}",
            f"- Account-wide queries: {totals.get('queries')}",
            "- Scope: account/organisation-wide, not attributable to this pilot alone.",
            "",
        ])
    elif report.get("brave_admin_usage_error"):
        lines.extend(["## Brave Admin usage telemetry", "", report["brave_admin_usage_error"], ""])

    if report.get("errors"):
        lines.extend(["## Request errors", ""])
        for error in report["errors"]:
            lines.append(f"- **{error.get('provider')}** ({error.get('query_id', 'run')}): {error.get('error')}")
        lines.append("")
    lines.extend(["## Unique Answers citations", ""])
    for item in report.get("unique_answer_citations", []):
        lines.append(f"- {item['url']} (queries: {', '.join(item['query_ids'])})")
    return "\n".join(lines) + "\n"


def run_pilot(output_dir: Path) -> dict[str, Any]:
    report: dict[str, Any] = {
        "report_version": "0.1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "bing-webmaster-plus-brave-answers",
        "review_only": True,
        "answers": [],
        "bing": None,
        "errors": [],
    }
    answers_key = os.environ.get("BRAVE_SEARCH_API_KEY", "")
    bing_key = os.environ.get("BING_WEBMASTER_API_KEY", "")
    admin_key = os.environ.get("BRAVE_ADMIN_API_KEY", "")
    works = json.loads((ROOT / "metadata/works.json").read_text(encoding="utf-8"))
    distributions = json.loads((ROOT / "metadata/distributions.json").read_text(encoding="utf-8"))
    mappings = json.loads((ROOT / "metadata/application-mappings.json").read_text(encoding="utf-8"))

    if answers_key:
        report["answers"] = collect_answers(answers_key)
        for item in report["answers"]:
            if item.get("status") != "success":
                report["errors"].append({
                    "provider": "Brave Answers",
                    "query_id": item["id"],
                    "error": item.get("error", "unknown error"),
                })
    else:
        report["errors"].append({
            "provider": "Brave Answers",
            "error": "BRAVE_SEARCH_API_KEY is not configured",
        })

    if bing_key:
        try:
            report["bing"] = collect_bing_data(
                bing_key, works, distributions, mappings
            )
        except bing_webmaster_backlinks.BingWebmasterError as exc:
            report["bing"] = {"error": str(exc)}
            report["errors"].append({"provider": "Bing Webmaster", "error": str(exc)})
    else:
        report["errors"].append({
            "provider": "Bing Webmaster",
            "error": "BING_WEBMASTER_API_KEY is not configured",
        })

    if admin_key:
        try:
            report["brave_admin_usage"] = brave_admin_usage.fetch_monthly_usage(admin_key)
        except brave_admin_usage.BraveAdminUsageError as exc:
            report["brave_admin_usage_error"] = str(exc)

    citation_map: dict[str, dict[str, Any]] = {}
    for answer in report["answers"]:
        for citation in answer.get("citations", []):
            url = citation.get("url")
            if not isinstance(url, str):
                continue
            entry = citation_map.setdefault(url, {"url": url, "query_ids": [], "snippets": []})
            if answer["id"] not in entry["query_ids"]:
                entry["query_ids"].append(answer["id"])
            snippet = citation.get("snippet")
            if snippet and snippet not in entry["snippets"]:
                entry["snippets"].append(snippet)
    report["unique_answer_citations"] = list(citation_map.values())

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "bing-answers-discovery.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "bing-answers-discovery.md").write_text(
        render_markdown(report), encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="bing-answers-output")
    args = parser.parse_args()
    try:
        report = run_pilot(Path(args.output_dir))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Pilot failed: {exc}", file=sys.stderr)
        return 1
    success = sum(item.get("status") == "success" for item in report["answers"])
    bing = report.get("bing") or {}
    print(
        f"Answers: {success}/{len(QUESTIONS)} successful; "
        f"{len(report.get('unique_answer_citations', []))} unique citations"
    )
    print(
        f"Bing: {bing.get('properties_visible', 0)} visible properties; "
        f"{bing.get('query_stats_relevant_rows_count', 0)} relevant queries; "
        f"{bing.get('inbound_links_count', 0)} inbound-link candidates"
    )
    print(f"Review report: {args.output_dir}")
    return 0 if not report["errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
